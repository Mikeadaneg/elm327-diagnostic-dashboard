# OBD-II Diagnostic Tool (ELM327-USB Web Interface)

A self-hosted web application for reading and clearing vehicle DTCs (Diagnostic Trouble Codes) through an ELM327-USB adapter.

## Architecture

```
Browser  <--HTTP-->  FastAPI (Python)  <--Serial/UART-->  ELM327-USB  <--OBD-II-->  Vehicle ECU
```

- **Backend**: Python + FastAPI + pyserial. Handles all serial communication, AT command sequencing, and DTC byte decoding.
- **Frontend**: Single-page HTML/CSS/JS. Talks to the backend via REST endpoints. Dark-themed diagnostic UI.
- **Demo mode**: Built-in simulation that returns sample DTCs, so you can test the full UI flow without any hardware.

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Plug in your ELM327-USB adapter

# 3. Run the server
python app.py

# 4. Open browser
#    http://localhost:8080
```

### Command-line options

```
python app.py --host 0.0.0.0 --port 8080
```

### Linux serial permissions

If your ELM327 shows up as `/dev/ttyUSB0` but you get a permission error:

```bash
sudo usermod -aG dialout $USER
# Then log out and back in
```

## Usage

1. **Select port**: The dropdown lists all detected serial ports plus a DEMO option.
2. **Set baud rate**: Default 38400 works for most genuine ELM327 adapters. Some clones use 115200.
3. **Connect**: Sends ATZ, ATE0, ATSP0, and probes the vehicle protocol automatically.
4. **Read DTCs**: Sends OBD-II Service 03 (stored) and Service 07 (pending). Decodes the raw bytes into standard DTC format (P0301, etc.) and looks up descriptions from the built-in database.
5. **Clear DTCs**: Sends OBD-II Service 04. This erases all stored/pending codes and turns off the MIL (Check Engine light). Readiness monitors will reset, so you may need several drive cycles before they all pass again.

## API Endpoints

| Method | Path             | Description                       |
|--------|------------------|-----------------------------------|
| GET    | `/api/ports`     | List available serial ports       |
| POST   | `/api/connect`   | Connect to adapter                |
| POST   | `/api/disconnect`| Disconnect                        |
| GET    | `/api/dtcs`      | Read stored + pending DTCs        |
| POST   | `/api/clear`     | Clear all DTCs (Service 04)       |
| GET    | `/api/status`    | Current connection info           |

## DTC Decoding

Each DTC is 2 bytes. The first two bits of byte 1 encode the category:

- `00` = P (Powertrain)
- `01` = C (Chassis)
- `10` = B (Body)
- `11` = U (Network)

The remaining 14 bits form the numeric code. The built-in lookup table covers ~100+ common generic (P0xxx) codes. Manufacturer-specific codes (P1xxx) will still be read and displayed, but the description will note they are manufacturer-specific.

## Compatibility

- Works with any OBD-II compliant vehicle (US: 1996+ gasoline, 2008+ diesel)
- Supports all OBD-II protocols via ELM327 auto-detection (CAN, ISO 9141, KWP2000, J1850)
- Tested with genuine ELM327 v1.5/v2.1 adapters. Cheap clones usually work but may have quirks with baud rate or protocol detection.

## Troubleshooting

- **"No ports found"**: Make sure the adapter is plugged in and the USB-serial driver (FTDI, CH340, CP2102) is installed.
- **Connection timeout**: Try a different baud rate (38400 or 115200). Ensure the ignition is ON (engine can be off, but key must be in the ON/RUN position).
- **"NO DATA" or empty DTCs**: The vehicle has no stored codes, or the protocol was not detected. Try `ATSP6` (force CAN 500k) instead of `ATSP0` (auto).
- **Permission denied on Linux**: Add your user to the `dialout` group (see above).

python3 -m venv venv
source venv/bin/activate      # on Linux/Mac
# venv\Scripts\activate       # on Windows
pip install -r requirements.txt
python app.py