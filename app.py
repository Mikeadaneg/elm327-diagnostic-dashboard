"""
ELM327 OBD-II DTC Reader & Clearer - Web Interface
====================================================
Backend: FastAPI + pyserial
Talks to ELM327-USB adapter over serial, exposes REST endpoints.
Includes demo mode for testing without hardware.
"""

import argparse
import asyncio
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import serial
import serial.tools.list_ports
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("elm327")

# ---------------------------------------------------------------------------
# DTC Database (generic P0xxx codes)
# ---------------------------------------------------------------------------
DTC_DESCRIPTIONS: dict[str, str] = {
    # Fuel and Air Metering
    "P0100": "Mass or Volume Air Flow Circuit Malfunction",
    "P0101": "Mass or Volume Air Flow Circuit Range/Performance",
    "P0102": "Mass or Volume Air Flow Circuit Low Input",
    "P0103": "Mass or Volume Air Flow Circuit High Input",
    "P0104": "Mass or Volume Air Flow Circuit Intermittent",
    "P0105": "Manifold Absolute Pressure/Barometric Pressure Circuit",
    "P0106": "MAP/Barometric Pressure Circuit Range/Performance",
    "P0110": "Intake Air Temperature Circuit Malfunction",
    "P0112": "Intake Air Temperature Circuit Low Input",
    "P0113": "Intake Air Temperature Circuit High Input",
    "P0115": "Engine Coolant Temperature Circuit Malfunction",
    "P0116": "Engine Coolant Temperature Circuit Range/Performance",
    "P0117": "Engine Coolant Temperature Circuit Low Input",
    "P0118": "Engine Coolant Temperature Circuit High Input",
    "P0120": "Throttle/Pedal Position Sensor Circuit Malfunction",
    "P0121": "Throttle/Pedal Position Sensor Circuit Range/Performance",
    "P0122": "Throttle/Pedal Position Sensor Circuit Low Input",
    "P0123": "Throttle/Pedal Position Sensor Circuit High Input",
    "P0125": "Insufficient Coolant Temperature for Closed Loop Fuel Control",
    "P0128": "Coolant Thermostat (Coolant Temp Below Regulating Temp)",
    "P0130": "O2 Sensor Circuit Malfunction (Bank 1, Sensor 1)",
    "P0131": "O2 Sensor Circuit Low Voltage (Bank 1, Sensor 1)",
    "P0132": "O2 Sensor Circuit High Voltage (Bank 1, Sensor 1)",
    "P0133": "O2 Sensor Circuit Slow Response (Bank 1, Sensor 1)",
    "P0134": "O2 Sensor Circuit No Activity Detected (Bank 1, Sensor 1)",
    "P0135": "O2 Sensor Heater Circuit Malfunction (Bank 1, Sensor 1)",
    "P0136": "O2 Sensor Circuit Malfunction (Bank 1, Sensor 2)",
    "P0137": "O2 Sensor Circuit Low Voltage (Bank 1, Sensor 2)",
    "P0138": "O2 Sensor Circuit High Voltage (Bank 1, Sensor 2)",
    "P0140": "O2 Sensor Circuit No Activity Detected (Bank 1, Sensor 2)",
    "P0141": "O2 Sensor Heater Circuit Malfunction (Bank 1, Sensor 2)",
    "P0150": "O2 Sensor Circuit Malfunction (Bank 2, Sensor 1)",
    "P0151": "O2 Sensor Circuit Low Voltage (Bank 2, Sensor 1)",
    "P0152": "O2 Sensor Circuit High Voltage (Bank 2, Sensor 1)",
    "P0153": "O2 Sensor Circuit Slow Response (Bank 2, Sensor 1)",
    "P0154": "O2 Sensor Circuit No Activity Detected (Bank 2, Sensor 1)",
    "P0155": "O2 Sensor Heater Circuit Malfunction (Bank 2, Sensor 1)",
    "P0171": "System Too Lean (Bank 1)",
    "P0172": "System Too Rich (Bank 1)",
    "P0174": "System Too Lean (Bank 2)",
    "P0175": "System Too Rich (Bank 2)",
    # Ignition System / Misfire
    "P0300": "Random/Multiple Cylinder Misfire Detected",
    "P0301": "Cylinder 1 Misfire Detected",
    "P0302": "Cylinder 2 Misfire Detected",
    "P0303": "Cylinder 3 Misfire Detected",
    "P0304": "Cylinder 4 Misfire Detected",
    "P0305": "Cylinder 5 Misfire Detected",
    "P0306": "Cylinder 6 Misfire Detected",
    "P0307": "Cylinder 7 Misfire Detected",
    "P0308": "Cylinder 8 Misfire Detected",
    "P0325": "Knock Sensor 1 Circuit Malfunction (Bank 1)",
    "P0327": "Knock Sensor 1 Circuit Low Input (Bank 1)",
    "P0328": "Knock Sensor 1 Circuit High Input (Bank 1)",
    "P0335": "Crankshaft Position Sensor A Circuit Malfunction",
    "P0336": "Crankshaft Position Sensor A Circuit Range/Performance",
    "P0340": "Camshaft Position Sensor Circuit Malfunction (Bank 1)",
    "P0341": "Camshaft Position Sensor Circuit Range/Performance (Bank 1)",
    # Emission Controls
    "P0400": "Exhaust Gas Recirculation Flow Malfunction",
    "P0401": "Exhaust Gas Recirculation Flow Insufficient Detected",
    "P0402": "Exhaust Gas Recirculation Flow Excessive Detected",
    "P0410": "Secondary Air Injection System Malfunction",
    "P0411": "Secondary Air Injection System Incorrect Flow Detected",
    "P0420": "Catalyst System Efficiency Below Threshold (Bank 1)",
    "P0421": "Warm Up Catalyst Efficiency Below Threshold (Bank 1)",
    "P0430": "Catalyst System Efficiency Below Threshold (Bank 2)",
    "P0440": "Evaporative Emission Control System Malfunction",
    "P0441": "Evaporative Emission Control System Incorrect Purge Flow",
    "P0442": "Evaporative Emission Control System Leak Detected (small)",
    "P0443": "Evaporative Emission Control System Purge Control Valve Circuit",
    "P0446": "Evaporative Emission Control System Vent Control Circuit",
    "P0449": "Evaporative Emission Control System Vent Valve/Solenoid Circuit",
    "P0450": "Evaporative Emission Control System Pressure Sensor",
    "P0451": "Evaporative Emission Control System Pressure Sensor Range/Performance",
    "P0452": "Evaporative Emission Control System Pressure Sensor Low Input",
    "P0453": "Evaporative Emission Control System Pressure Sensor High Input",
    "P0455": "Evaporative Emission Control System Leak Detected (gross)",
    "P0456": "Evaporative Emission Control System Leak Detected (very small)",
    # Speed/Idle Control
    "P0500": "Vehicle Speed Sensor Malfunction",
    "P0501": "Vehicle Speed Sensor Range/Performance",
    "P0505": "Idle Control System Malfunction",
    "P0506": "Idle Control System RPM Lower Than Expected",
    "P0507": "Idle Control System RPM Higher Than Expected",
    # Transmission
    "P0700": "Transmission Control System Malfunction",
    "P0705": "Transmission Range Sensor Circuit Malfunction",
    "P0715": "Input/Turbine Speed Sensor Circuit Malfunction",
    "P0720": "Output Speed Sensor Circuit Malfunction",
    "P0725": "Engine Speed Input Circuit Malfunction",
    "P0730": "Incorrect Gear Ratio",
    "P0740": "Torque Converter Clutch Circuit Malfunction",
    "P0741": "Torque Converter Clutch Circuit Performance or Stuck Off",
    "P0750": "Shift Solenoid A Malfunction",
    "P0755": "Shift Solenoid B Malfunction",
    # Body / Chassis / Network
    "C0035": "Left Front Wheel Speed Circuit Malfunction",
    "C0040": "Right Front Wheel Speed Circuit Malfunction",
    "C0045": "Left Rear Wheel Speed Circuit Malfunction",
    "C0050": "Right Rear Wheel Speed Circuit Malfunction",
    "B0100": "Electronic Frontal Sensor 1 Malfunction",
    "U0100": "Lost Communication With ECM/PCM A",
    "U0101": "Lost Communication With TCM",
    "U0121": "Lost Communication With ABS Control Module",
    "U0140": "Lost Communication With Body Control Module",
    "U0155": "Lost Communication With Instrument Panel Cluster",
}


def decode_dtc(byte1: int, byte2: int) -> Optional[str]:
    """Decode two raw bytes into a DTC string like P0301."""
    category_bits = (byte1 >> 6) & 0x03
    category = {0: "P", 1: "C", 2: "B", 3: "U"}[category_bits]
    numeric = ((byte1 & 0x3F) << 8) | byte2
    if numeric == 0:
        return None
    return f"{category}{numeric:04d}"


def lookup_dtc(code: str) -> str:
    """Look up description for a DTC code."""
    if code in DTC_DESCRIPTIONS:
        return DTC_DESCRIPTIONS[code]
    # Categorize unknown codes
    if code.startswith("P0"):
        return "Generic powertrain code (SAE defined, description not in local DB)"
    elif code.startswith("P1"):
        return "Manufacturer-specific powertrain code"
    elif code.startswith("P2"):
        return "Generic powertrain code (SAE defined, description not in local DB)"
    elif code.startswith("P3"):
        return "Generic/manufacturer-specific powertrain code"
    elif code.startswith("C"):
        return "Chassis code (description not in local DB)"
    elif code.startswith("B"):
        return "Body code (description not in local DB)"
    elif code.startswith("U"):
        return "Network communication code (description not in local DB)"
    return "Unknown code category"


# ---------------------------------------------------------------------------
# ELM327 Serial Interface
# ---------------------------------------------------------------------------
class ELM327:
    """Low-level ELM327 serial communication."""

    def __init__(self, port: str, baudrate: int = 38400, timeout: float = 2.0):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.serial: Optional[serial.Serial] = None
        self.protocol_name: str = "Unknown"
        self.elm_version: str = "Unknown"

    def connect(self) -> dict:
        """Open serial port and initialize ELM327."""
        log.info(f"Connecting to {self.port} at {self.baudrate} baud...")
        self.serial = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            timeout=self.timeout,
            write_timeout=self.timeout,
        )
        time.sleep(0.5)

        # Reset
        resp = self._send_command("ATZ", delay=1.5)
        log.info(f"ATZ response: {resp}")
        for line in resp:
            if "ELM" in line.upper():
                self.elm_version = line.strip()

        # Echo off
        self._send_command("ATE0")
        # Linefeeds off
        self._send_command("ATL0")
        # Spaces off (easier parsing)
        self._send_command("ATS0")
        # Headers off
        self._send_command("ATH0")
        # Auto protocol detection
        resp = self._send_command("ATSP0")
        log.info(f"ATSP0 response: {resp}")

        # Trigger protocol detection with a simple Mode 01 PID 00 query
        resp = self._send_command("0100", delay=3.0)
        log.info(f"0100 (protocol probe) response: {resp}")

        # Read detected protocol name
        resp = self._send_command("ATDPN")
        if resp:
            proto_num = resp[0].strip().lstrip("A")
            proto_map = {
                "0": "Auto",
                "1": "SAE J1850 PWM",
                "2": "SAE J1850 VPW",
                "3": "ISO 9141-2",
                "4": "ISO 14230-4 KWP (5-baud init)",
                "5": "ISO 14230-4 KWP (fast init)",
                "6": "ISO 15765-4 CAN (11-bit, 500kbaud)",
                "7": "ISO 15765-4 CAN (29-bit, 500kbaud)",
                "8": "ISO 15765-4 CAN (11-bit, 250kbaud)",
                "9": "ISO 15765-4 CAN (29-bit, 250kbaud)",
                "A": "SAE J1939 CAN (29-bit, 250kbaud)",
                "B": "USER1 CAN (11-bit, 125kbaud)",
                "C": "USER2 CAN (11-bit, 50kbaud)",
            }
            self.protocol_name = proto_map.get(proto_num, f"Protocol {proto_num}")

        return {
            "status": "connected",
            "port": self.port,
            "elm_version": self.elm_version,
            "protocol": self.protocol_name,
        }

    def disconnect(self):
        """Close serial port."""
        if self.serial and self.serial.is_open:
            try:
                self._send_command("ATZ", delay=0.5)
            except Exception:
                pass
            self.serial.close()
            log.info("Disconnected.")
        self.serial = None

    def read_dtcs(self) -> list[dict]:
        """Send Service 03, parse and return DTCs."""
        if not self.serial or not self.serial.is_open:
            raise RuntimeError("Not connected")

        resp = self._send_command("03", delay=2.0)
        log.info(f"Service 03 raw response: {resp}")
        return self._parse_dtc_response(resp, service_byte=0x43)

    def read_pending_dtcs(self) -> list[dict]:
        """Send Service 07, parse and return pending DTCs."""
        if not self.serial or not self.serial.is_open:
            raise RuntimeError("Not connected")

        resp = self._send_command("07", delay=2.0)
        log.info(f"Service 07 raw response: {resp}")
        return self._parse_dtc_response(resp, service_byte=0x47)

    def clear_dtcs(self) -> dict:
        """Send Service 04 to clear all DTCs and turn off MIL."""
        if not self.serial or not self.serial.is_open:
            raise RuntimeError("Not connected")

        resp = self._send_command("04", delay=3.0)
        log.info(f"Service 04 raw response: {resp}")

        for line in resp:
            cleaned = line.strip().replace(" ", "")
            if cleaned.startswith("44"):
                return {"status": "success", "message": "DTCs cleared, MIL lamp turned off"}

        # Some adapters just return "OK"
        for line in resp:
            if "OK" in line.upper():
                return {"status": "success", "message": "DTCs cleared"}

        return {"status": "unknown", "message": f"Unexpected response: {resp}"}

    # -- internal helpers --

    def _send_command(self, cmd: str, delay: float = 0.5) -> list[str]:
        """Send AT/OBD command, return response lines."""
        assert self.serial is not None
        self.serial.flushInput()
        self.serial.write((cmd + "\r").encode("ascii"))
        time.sleep(delay)
        raw = b""
        while self.serial.in_waiting:
            raw += self.serial.read(self.serial.in_waiting)
            time.sleep(0.1)
        text = raw.decode("ascii", errors="replace")
        lines = [l.strip() for l in text.split("\r") if l.strip() and l.strip() != ">"]
        return lines

    def _parse_dtc_response(self, lines: list[str], service_byte: int) -> list[dict]:
        """Parse raw ELM327 lines from Service 03 or 07 into DTC dicts."""
        dtcs = []
        hex_prefix = f"{service_byte:02X}"

        for line in lines:
            cleaned = line.strip().replace(" ", "").upper()
            if not cleaned.startswith(hex_prefix):
                continue
            # Strip the service byte (first 2 hex chars)
            data = cleaned[2:]
            # Each DTC is 4 hex chars (2 bytes)
            while len(data) >= 4:
                chunk = data[:4]
                data = data[4:]
                try:
                    b1 = int(chunk[0:2], 16)
                    b2 = int(chunk[2:4], 16)
                except ValueError:
                    continue
                code = decode_dtc(b1, b2)
                if code:
                    dtcs.append({
                        "code": code,
                        "description": lookup_dtc(code),
                        "raw": chunk,
                    })
        return dtcs


# ---------------------------------------------------------------------------
# Demo / Simulation Mode
# ---------------------------------------------------------------------------
class ELM327Demo:
    """Simulated ELM327 for UI testing without hardware."""

    def __init__(self):
        self.protocol_name = "ISO 15765-4 CAN (11-bit, 500kbaud)"
        self.elm_version = "ELM327 v2.1 [DEMO MODE]"
        self._dtcs_present = True

    def connect(self) -> dict:
        return {
            "status": "connected",
            "port": "DEMO",
            "elm_version": self.elm_version,
            "protocol": self.protocol_name,
        }

    def disconnect(self):
        pass

    def read_dtcs(self) -> list[dict]:
        if not self._dtcs_present:
            return []
        codes = ["P0301", "P0420", "P0171", "P0442", "U0100"]
        return [{"code": c, "description": lookup_dtc(c), "raw": "DEMO"} for c in codes]

    def read_pending_dtcs(self) -> list[dict]:
        if not self._dtcs_present:
            return []
        codes = ["P0128", "P0507"]
        return [{"code": c, "description": lookup_dtc(c), "raw": "DEMO"} for c in codes]

    def clear_dtcs(self) -> dict:
        self._dtcs_present = False
        return {"status": "success", "message": "DTCs cleared, MIL lamp turned off [DEMO]"}


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------
adapter: Optional[ELM327 | ELM327Demo] = None
demo_mode: bool = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    global adapter
    if adapter:
        adapter.disconnect()
        adapter = None


app = FastAPI(title="ELM327 OBD-II DTC Tool", lifespan=lifespan)


@app.get("/")
async def index():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/api/ports")
async def list_ports():
    """List available serial ports."""
    ports = []
    for p in serial.tools.list_ports.comports():
        ports.append({
            "device": p.device,
            "description": p.description,
            "hwid": p.hwid,
        })
    return {"ports": ports, "demo_available": True}


@app.post("/api/connect")
async def connect(body: dict = {}):
    """Connect to ELM327 adapter or start demo mode."""
    global adapter, demo_mode

    if adapter:
        adapter.disconnect()
        adapter = None

    port = body.get("port", "")
    baudrate = body.get("baudrate", 38400)

    if port == "DEMO":
        demo_mode = True
        adapter = ELM327Demo()
        result = adapter.connect()
        return result

    if not port:
        raise HTTPException(status_code=400, detail="No port specified")

    demo_mode = False
    adapter = ELM327(port=port, baudrate=baudrate)
    try:
        result = adapter.connect()
        return result
    except Exception as e:
        adapter = None
        log.error(f"Connection failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/disconnect")
async def disconnect():
    """Disconnect from adapter."""
    global adapter
    if adapter:
        adapter.disconnect()
        adapter = None
    return {"status": "disconnected"}


@app.get("/api/dtcs")
async def get_dtcs():
    """Read stored DTCs (Service 03)."""
    if not adapter:
        raise HTTPException(status_code=400, detail="Not connected to adapter")
    try:
        stored = adapter.read_dtcs()
        pending = adapter.read_pending_dtcs()
        return {"stored": stored, "pending": pending}
    except Exception as e:
        log.error(f"DTC read failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/clear")
async def clear_dtcs():
    """Clear all DTCs (Service 04)."""
    if not adapter:
        raise HTTPException(status_code=400, detail="Not connected to adapter")
    try:
        result = adapter.clear_dtcs()
        return result
    except Exception as e:
        log.error(f"DTC clear failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/status")
async def status():
    """Current connection status."""
    if adapter:
        return {
            "connected": True,
            "elm_version": getattr(adapter, "elm_version", "Unknown"),
            "protocol": getattr(adapter, "protocol_name", "Unknown"),
            "demo": demo_mode,
        }
    return {"connected": False}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    parser = argparse.ArgumentParser(description="ELM327 OBD-II DTC Web Tool")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address")
    parser.add_argument("--port", type=int, default=8080, help="HTTP port")
    args = parser.parse_args()

    uvicorn.run(app, host=args.host, port=args.port)
