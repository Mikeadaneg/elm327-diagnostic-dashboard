# ELM327 Diagnostic Dashboard

A self-hosted web dashboard for reading and clearing vehicle OBD-II trouble codes via an ELM327-USB adapter. Built with Python (FastAPI + pyserial) and a zero-dependency frontend. Includes a demo mode for testing without hardware.

## Architecture

```
Browser  <--HTTP-->  FastAPI (Python)  <--Serial/UART-->  ELM327-USB  <--OBD-II-->  Vehicle ECU
```

- **Backend**: Python + FastAPI + pyserial. Handles all serial communication, AT command sequencing, and DTC byte decoding.
- **Frontend**: Single-page HTML/CSS/JS served by the backend. Dark-themed diagnostic UI with no build step or dependencies.
- **Demo mode**: Built-in simulation that returns sample DTCs, so you can test the full UI flow without any hardware.

## Setup

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/elm327-diagnostic-dashboard.git
cd elm327-diagnostic-dashboard

# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate      # Linux / macOS
# venv\Scripts\activate       # Windows

# Install dependencies
pip install -r requirements.txt

# Plug in your ELM327-USB adapter (or skip this step to use demo mode)

# Run the server
python app.py

# Open your browser to http://localhost:8080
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
2. **Set baud rate**: Default is auto-detect. 38400 works for most genuine ELM327 adapters. Some clones use 115200.
3. **Connect**: Sends ATZ, ATE0, ATSP0, and probes the vehicle protocol automatically.
4. **Read DTCs**: Sends OBD-II Service 03 (stored) and Service 07 (pending). Decodes the raw bytes into standard DTC format (P0301, etc.) and looks up descriptions from the built-in database.
5. **Clear DTCs**: Sends OBD-II Service 04. This erases all stored/pending codes and turns off the Check Engine light (MIL). Readiness monitors will reset, so you may need several drive cycles before they all pass again.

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

Each DTC is encoded as 2 bytes. The first two bits of byte 1 determine the category:

| Bits | Category       |
|------|----------------|
| `00` | P (Powertrain) |
| `01` | C (Chassis)    |
| `10` | B (Body)       |
| `11` | U (Network)    |

The remaining 14 bits form the numeric code. The built-in lookup table covers 100+ common generic (P0xxx) codes. Manufacturer-specific codes (P1xxx) will still be read and displayed, but the description will note they are manufacturer-specific.

## Compatibility

- Works with any OBD-II compliant vehicle (US: 1996+ gasoline, 2008+ diesel)
- Supports all OBD-II protocols via ELM327 auto-detection (CAN, ISO 9141, KWP2000, J1850)
- Tested with genuine ELM327 v1.5/v2.1 adapters. Cheap clones usually work but may have quirks with baud rate or protocol detection.

## Troubleshooting

- **"No ports found"**: Make sure the adapter is plugged in and the USB-serial driver (FTDI, CH340, CP2102) is installed.
- **Connection timeout**: Try a specific baud rate (38400 or 115200) instead of auto-detect. Ensure the ignition is ON (engine can be off, but the key must be in the ON/RUN position).
- **"NO DATA" or empty DTCs**: The vehicle has no stored codes, or the protocol was not detected. Try setting `ATSP6` (force CAN 500k) instead of `ATSP0` (auto).
- **Permission denied on Linux**: Add your user to the `dialout` group (see setup section above).

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.