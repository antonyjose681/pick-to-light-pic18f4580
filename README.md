# Pick-to-Light (PTL) Warehouse Order Fulfillment System

[![Target MCU](https://img.shields.io/badge/MCU-PIC18F4580-blue.svg)](https://www.microchip.com/en-us/product/PIC18F4580)
[![Fieldbus](https://img.shields.io/badge/Fieldbus-CAN%202.0A%20(250%20kbps)-orange.svg)](#3-can-bus--uart-protocol-specification)
[![Compiler](https://img.shields.io/badge/Compiler-MPLAB%20XC8%20C99-green.svg)](#5-how-to-build--run)
[![Python](https://img.shields.io/badge/Host%20GUI-Python%203.10%2B-yellow.svg)](#52-launching-the-python-host-controller)
[![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey.svg)](LICENSE)

A dual-node **Pick-to-Light (PTL)** industrial warehouse fulfillment system built on **Microchip PIC18F4580** microcontrollers communicating over a **250 kbps CAN Bus (MCP2551)**, paired with a **Python/Tkinter Host Dispatch Console** and an automated protocol & state-machine verification suite.

Designed in full conformance with the Emertxe Pick-to-Light specification ([`docs/pick-to-light.pdf`](docs/pick-to-light.pdf)).

---

## 1. Key Features

- **Central Server Node (`PickTOlightServer`)**:
  - Non-blocking dual polling of **UART (115200 baud, 8N1)** and **ECAN (250 kbps)** — supports concurrent multi-bin order dispatch and unsolicited client stock updates without deadlocking.
  - Real-time status on a **16x2 HD44780 Character LCD** and **150 ms audible buzzer** confirmation.
  - Hardware UART overrun (`OERR`) recovery, input sanitization, and RMW-safe `LATx` register I/O.
- **Client Bin Nodes (`Pick_to_Light_client`)**:
  - Blank 4-digit multiplexed **7-Segment Display** in idle Operation Mode.
  - **2 Hz blinking Pick Indicator LED (`RB7`)** driven non-blockingly by Timer0 (250 ms ISR).
  - Operator pick count adjustment via **`INC` (`RC0`)** and **`DEC` (`RC1`)**, with confirmation via **`ACK` (`RC2`)**.
  - Interrupt-driven **Configuration Mode (`RB0/INT0` with 250 ms debounce)** supporting **`U-St`** (Update Stock to Server) and **`n-Id`** (persistent EEPROM Node ID configuration).
  - Compile-time board selection supporting both the **Emertxe PTL schematic** (default) and **PICSimLab PICGenios** (`-Board picgenios`).
- **Host PC Dispatch Controller (`ptl_host_app.py`) & Verification Suite (`test_system.py`)**:
  - Live UART serial communication **and** a faithful offline **Simulation Mode** with 2 Hz blinking bin indicators, interactive `+`/`-`/`Confirm Pick (ACK)` controls, `U-St` stock updates, live 16x2 Server LCD monitor, and CSV audit export.
  - Zero-dependency `unittest` suite validating CAN/UART framing, fragmented serial parsing, multi-node filtering, EEPROM persistence, and Intel HEX integrity.

---

## 2. System Architecture

```text
+-----------------------------------------------------------------+
|                PC / Host Warehouse Console                      |
|      Python Tkinter GUI (ptl_host_app.py) or Serial @ 115200    |
+-------------------------------+---------------------------------+
                                | UART (RC6/TX, RC7/RX, 115200 8N1)
                                v
+-----------------------------------------------------------------+
|                 SERVER CONTROLLER (PIC18F4580)                  |
|   20 MHz HS Crystal | 16x2 LCD (PORTD, RC0..RC2 / RE1..RE2)     |
|   Audible Buzzer (RE0) | ECAN Controller (RB2/CANTX, RB3/CANRX) |
+-------------------------------+---------------------------------+
                                | Differential CAN Bus (250 kbps, 120 Ohm)
                                v
+-----------------------------------------------------------------+
|                  CLIENT BIN NODES (PIC18F4580)                  |
|   20 MHz HS Crystal | 4-Digit Multiplexed 7-Segment (PORTD/A)   |
|   2 Hz Pick Indicator LED (RB7 via Timer0) | Internal EEPROM    |
|   Keys: MODE (RB0/INT0), INC (RC0), CF/DEC (RC1), ACK (RC2)     |
+-----------------------------------------------------------------+
```

---

## 3. CAN Bus & UART Protocol Specification

### CAN 2.0A Frame Format
- **Standard Identifier:** `0x35E` (`SIDH = 0x6B`, `SIDL = 0xC0`, Acceptance Mask `RXM0 = 0xFF / 0xE0`)
- **Bit Rate:** **250 kbps** @ `Fosc = 20 MHz` (`BRGCON1 = 0x41`, `BRGCON2 = 0xBE`, `BRGCON3 = 0x03`, 20 TQ/bit, 80% sample point)
- **Data Length Code (DLC):** `8` bytes (ASCII digits)

| Frame Direction & Purpose | Bytes `D0..D3` (ASCII) | Bytes `D4..D7` (ASCII) | Example Payload |
| :--- | :--- | :--- | :--- |
| **Server -> Client: Order Dispatch** | Target Bin Node ID (`0001`–`9999`) | Pick Quantity (`0000`–`9999`) | `"00010015"` |
| **Client -> Server: Pick Confirmation (`ACK`)** | Responding Bin Node ID | Actual Confirmed Quantity Picked | `"00010013"` |
| **Client -> Server: Stock Update (`U-St`)** | Reporting Bin Node ID | Updated Physical Stock Count | `"00010050"` |

### Host <-> Server UART Format (115200 baud, 8N1)
- **Host -> Server:** Send 8 ASCII digits `[NodeID(4)][Qty(4)]` (e.g. `00010015`; CR/LF/spaces are ignored cleanly for interactive serial terminals).
- **Server -> Host:** Emits a structured confirmation block containing `Bin Node ID : XXXX` and `Picked Qty  : YYYY`, parsed incrementally by `ServerUartParser` in [`ptl_protocol.py`](ptl_protocol.py).

---

## 4. Hardware Pin Mappings

### Server Module (`PickTOlightServer`)
| Peripheral | Emertxe Pin(s) | PICGenios Pin(s) | Notes |
| :--- | :--- | :--- | :--- |
| **CAN Bus (MCP2551)** | `RB2` (CANTX), `RB3` (CANRX) | — | 250 kbps, 120 Ohm bus termination |
| **UART Serial** | `RC6` (TX), `RC7` (RX) | `RC6` (TX), `RC7` (RX) | 115200 baud, 8N1 |
| **16x2 LCD Data** | `RD0..RD7` (`LATD`) | `RD0..RD7` (`LATD`) | 8-bit parallel interface |
| **16x2 LCD Control** | `RC0` (RW), `RC1` (RS), `RC2` (EN) | `RE2` (RS), `RE1` (EN) | Driven simultaneously |
| **Buzzer** | `RE0` (`LATE0`) | `RE0` | 150 ms active-high beep on confirmation |
| **Oscillator** | `OSC1`, `OSC2` | `OSC1`, `OSC2` | 20 MHz crystal (`#pragma config OSC = HS`) |

### Client Module (`Pick_to_Light_client`)
| Peripheral | Emertxe Default (`-Board emertxe`) | PICGenios Simulation (`-Board picgenios`) |
| :--- | :--- | :--- |
| **CAN Bus (MCP2551)** | `RB2` (CANTX), `RB3` (CANRX) | Disabled so `RB2`/`RB3` buttons work without conflict |
| **7-Segment Data** | `RD0..RD7` (`b,a,f,g,dp,c,d,e`) | `RD0..RD7` (`a,b,c,d,e,f,g,dp`) |
| **7-Segment Digits** | `RA0..RA3` (`LATA`) | `RA2..RA5` (`LATA`) |
| **Pick Indicator LED** | `RB7` (`LATB7`, 2 Hz via Timer0) | `RB7` (`LATB7`, 2 Hz via Timer0) |
| **MODE Switch (`SW14`)** | `RB0` (`INT0`, falling edge) | `RB0/INT` |
| **INC Key (`SW15`)** | `RC0` (active-low) | `RC0` or `RB1/INT1` |
| **CF / DEC Key (`SW16`)** | `RC1` (active-low) | `RC1` or `RB2/INT2` |
| **ACK Key (`SW17`)** | `RC2` (active-low) | `RC2` or `RB3` |

---

## 5. How to Build & Run

### 5.1 Compiling the PIC18F4580 Firmware
Requires **Microchip MPLAB XC8** (v2.x–v4.x) and `PIC18Fxxxx_DFP` (included with MPLAB X IDE).

```powershell
# Default build (Emertxe schematic / real CAN hardware)
.\build.ps1

# Optional build for PICSimLab PICGenios board simulation
.\build.ps1 -Board picgenios
```

You can also double-click `build.bat` on Windows or open `PickTOlightServer` and `Pick_to_Light_client` directly in **MPLAB X IDE**. Compiled production binaries are placed in `dist/`:
- `dist/PickTOlightServer.hex`
- `dist/Pick_to_Light_client.hex` (or `dist/Pick_to_Light_client_picgenios.hex`)

### 5.2 Launching the Python Host Controller
```powershell
# Optional: only needed for physical USB-UART hardware connection
pip install -r requirements.txt

# Launch the GUI (works immediately offline in Simulation Mode)
python ptl_host_app.py
```

### 5.3 Running the Automated Verification Suite
```powershell
python test_system.py
```

---

## 6. Operating Procedure

### Operation Mode (Default)
1. Power up Server and Client nodes. Server LCD displays `PICK TO LIGHT / Server Ready`; Client 7-segment display stays **blank**.
2. Dispatch an order from the Host GUI or serial terminal (e.g., Bin `0001`, Quantity `0010`).
3. Client `0001` displays `0010` and blinks its **Pick Indicator LED (`RB7`) at 2 Hz**. Other bins remain blank.
4. Operator can adjust the count if stock differs using **`INC` (`RC0`)** or **`DEC` (`RC1`)**, then press **`ACK` (`RC2`)**.
5. Client clears its display, stops blinking, and sends a CAN confirmation frame back to the Server.
6. Server sounds a 150 ms buzzer beep, displays `Pick Confirmed! / Bin:0001 Q:0010 `, and logs the event to the Host GUI.

### Configuration Mode (`MODE` / `RB0`)
1. Press **`MODE` (`RB0/INT0`)** to toggle into Configuration Mode. The display shows **`U-St`** (Update Stock).
2. Press **`CF` (`RC1`)** to toggle between **`U-St`** and **`n-Id`** (Set Node ID).
3. Press **`INC` (`RC0`)** to enter the numeric editor:
   - In **`U-St`**: Adjust physical stock with **`INC`/`DEC`** and press **`ACK` (`RC2`)** to transmit the stock update over CAN and return to Operation Mode.
   - In **`n-Id`**: Adjust the Bin Node ID (`0001`–`9999`) with **`INC`/`DEC`** and press **`ACK` (`RC2`)** to save persistently into internal EEPROM and return to Operation Mode.

---

## 7. Repository Structure

```text
.
├── PickTOlightServer/              # PIC18F4580 Server firmware (MPLAB X project)
├── Pick_to_Light_client/           # PIC18F4580 Client firmware (MPLAB X project)
├── ptl_protocol.py                 # Shared CAN/UART codec, streaming parser & virtual bus
├── ptl_host_app.py                 # Tkinter Warehouse Dispatch & Floor Monitor GUI
├── test_system.py                  # Automated unittest verification suite
├── build.ps1 / build.bat           # Portable XC8 firmware build scripts
├── requirements.txt                # Optional pyserial dependency
├── docs/
│   ├── pick-to-light.pdf           # Official Emertxe Requirements & Design Specification
│   ├── SIMULATION_AND_RESULTS_GUIDE.md
│   └── PROJECT_REPORT_AND_VIVA_QA.md
├── screenshots/                    # MPLAB X, PICSimLab & Host GUI screenshots
└── .github/workflows/ci.yml        # GitHub Actions CI workflow
```

---

## 8. Verification Screenshots & Documentation

| Server 16x2 LCD (PICSimLab) | MPLAB X Simulator Watches |
| :---: | :---: |
| ![Server LCD](screenshots/02_picsimlab_server_lcd.png) | ![MPLAB X Watches](screenshots/01_mplabx_simulator_watches.png) |

For step-by-step simulation guides, memory reports, register math, and technical viva Q&A, see:
- [`docs/SIMULATION_AND_RESULTS_GUIDE.md`](docs/SIMULATION_AND_RESULTS_GUIDE.md)
- [`docs/PROJECT_REPORT_AND_VIVA_QA.md`](docs/PROJECT_REPORT_AND_VIVA_QA.md)
- [`docs/pick-to-light.pdf`](docs/pick-to-light.pdf)
