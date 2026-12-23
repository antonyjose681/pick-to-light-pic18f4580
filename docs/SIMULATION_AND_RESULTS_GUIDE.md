# Pick-to-Light (PTL) System: Simulation & Verification Guide

**Project Title:** Pick-to-Light (PTL) Warehouse Order Fulfillment System  
**Target Hardware:** Microchip PIC18F4580 (20 MHz HS Crystal, ECAN @ 250 kbps)  
**Compiler:** Microchip MPLAB XC8 v4.00 (ISO C99 Mode, 0 warnings)  
**IDE / Simulators:** MPLAB X IDE + PICSimLab (PICGenios) + Python Host Controller (`ptl_host_app.py`)

---

## Table of Contents
1. [System Architecture & Overview](#1-system-architecture--overview)
2. [Firmware Compilation & Memory Summary](#2-firmware-compilation--memory-summary)
3. [Phase 1: Automated Verification Suite (`test_system.py`)](#3-phase-1-automated-verification-suite-test_systempy)
4. [Phase 2: MPLAB X Simulator (Code-Level Logic & Registers)](#4-phase-2-mplab-x-simulator-code-level-logic--registers)
5. [Phase 3: PICSimLab Server Simulation (16x2 LCD Display)](#5-phase-3-picsimlab-server-simulation-16x2-lcd-display)
6. [Phase 4: PICSimLab Client Simulation (7-Segment & Buttons)](#6-phase-4-picsimlab-client-simulation-7-segment--buttons)
7. [Phase 5: End-to-End Host GUI Simulation (`ptl_host_app.py`)](#7-phase-5-end-to-end-host-gui-simulation-ptl_host_apppy)
8. [Summary of Engineering Fixes](#8-summary-of-engineering-fixes)

---

## 1. System Architecture & Overview

The Pick-to-Light system comprises:
1. **Server Node (`PickTOlightServer`):** Connects to the Host PC via UART (115200 baud, 8N1). Dispatches pick orders over the 250 kbps CAN bus (`SID = 0x35E`), displays status on a 16x2 HD44780 LCD, and sounds a 150 ms buzzer beep (`RE0`) on pick confirmation.
2. **Client Bin Nodes (`Pick_to_Light_client`):** Each node filters incoming CAN frames against its EEPROM-stored 4-digit Node ID. On match, it displays the pick count on its 4-digit 7-segment display, blinks the Pick Indicator LED (`RB7`) at 2 Hz via Timer0, allows `INC`/`DEC` adjustments, and sends a CAN confirmation frame upon pressing `ACK`.
3. **Host PC Controller (`ptl_host_app.py`):** Provides both live USB-to-UART hardware control and an offline multi-node CAN simulation dashboard with CSV audit export.

---

## 2. Firmware Compilation & Memory Summary

Both Server and Client firmware build cleanly with **Microchip XC8 v4.00** (`-std=c99 -mwarn=-3`) targeting the **PIC18F4580**.

### Command-Line Build (Windows PowerShell / Batch)
```powershell
# Default build targeting Emertxe schematic & real CAN hardware
.\build.ps1

# Build Client with PICSimLab PICGenios 7-segment & button pinout (-DBOARD_PICGENIOS)
.\build.ps1 -Board picgenios
```

Output production Intel HEX binaries are placed in `dist/`:
- `dist/PickTOlightServer.hex`
- `dist/Pick_to_Light_client.hex` (Emertxe default)
- `dist/Pick_to_Light_client_picgenios.hex` (PICSimLab PICGenios)

### Resource Utilization (XC8 v4.00, `-O0`, 0 warnings)

| Metric | `PickTOlightServer` | `Pick_to_Light_client` (Emertxe) | `Pick_to_Light_client` (PICGenios) | PIC18F4580 Capacity |
| :--- | :---: | :---: | :---: | :---: |
| **Program Memory (Flash)** | 2,900 bytes (**8.9%**) | 3,925 bytes (**12.0%**) | 3,975 bytes (**12.1%**) | 32,768 bytes |
| **Data Memory (SRAM)** | 62 bytes (**4.0%**) | 60 bytes (**3.9%**) | 60 bytes (**3.9%**) | 1,536 bytes |
| **Configuration Bits** | 4 words | 4 words | 4 words | 7 words |
| **Oscillator Config** | 20.0 MHz (`HS`) | 20.0 MHz (`HS`) | 20.0 MHz (`HS`) | Up to 40 MHz |
| **CAN Bit Rate** | 250 kbps (exact) | 250 kbps (exact) | — (PICGenios sim) | Up to 1 Mbps |

---

## 3. Phase 1: Automated Verification Suite (`test_system.py`)

Run the zero-dependency Python verification suite from the repository root:

```powershell
python test_system.py
```

This validates:
- CAN Standard ID `0x35E` (`SIDH = 0x6B`, `SIDL = 0xC0`) encoding/decoding and strict Node ID / Quantity bounds.
- Byte-by-byte fragmented Server UART stream parsing (`Bin Node ID : XXXX` / `Picked Qty  : YYYY`).
- End-to-end multi-node pick workflow (`INC`/`DEC`/`ACK`), concurrent multi-bin dispatch, Config Mode `U-St` stock updates, persistent EEPROM `n-Id` reconfiguration, and 2 Hz indicator restoration after exiting Config Mode.
- 7-segment LUTs for both Emertxe and PICGenios pinouts, critical C firmware register checks, and Intel HEX checksum verification (when `dist/*.hex` is present).

---

## 4. Phase 2: MPLAB X Simulator (Code-Level Logic & Registers)

1. Open `PickTOlightServer` and `Pick_to_Light_client` in **MPLAB X IDE**.
2. Right-click `Pick_to_Light_client` -> **Properties** -> set **Connected Hardware Tool** to **Simulator** and **Compiler Toolchain** to **XC8**.
3. Set `Pick_to_Light_client` as the Main Project and start **Debug Main Project**.
4. Add watches for `flag`, `indicator_flag`, and `can_payload` to verify idle boot state (`flag = 0`, `indicator_flag = 0`) and interrupt transitions.

![MPLAB X Simulator Watch Window](../screenshots/01_mplabx_simulator_watches.png)

---

## 5. Phase 3: PICSimLab Server Simulation (16x2 LCD Display)

1. Launch **PICSimLab** and configure:
   - **Board:** `PICGenios`
   - **Microcontroller:** `PIC18F4580`
   - **Clock:** `20.0 MHz`
2. Enable LCD DIP switches on the left DIP block (`LCD`, `RE1`, `RE2` UP/ON).
3. Load **`dist/PickTOlightServer.hex`** via **File -> Load Hex** and press **RESET**.
4. Verify the 16x2 LCD displays:

```text
+----------------+
| PICK TO LIGHT  |
| Server Ready   |
+----------------+
```

![PICSimLab Server 16x2 LCD](../screenshots/02_picsimlab_server_lcd.png)

---

## 6. Phase 4: PICSimLab Client Simulation (7-Segment & Buttons)

> [!NOTE]
> The **Emertxe schematic** (`RD0=b, RD1=a, RD2=f, RD3=g, RD4=dp, RD5=c, RD6=d, RD7=e`, digits on `RA0..RA3`) and the **PICSimLab PICGenios board** (`RD0=a..RD6=g, RD7=dp`, digits on `RA2..RA5`) wire the 7-segment display in different bit orders. For accurate `U-St` / `n-Id` / numeric rendering in PICSimLab, build and load **`dist/Pick_to_Light_client_picgenios.hex`** (`.\build.ps1 -Board picgenios`).

1. In **PICSimLab (PICGenios / PIC18F4580 / 20 MHz)**, turn **ON** `DISP1`, `DISP2`, `DISP3`, and `DISP4` on the right DIP switch bank:

   ![PICSimLab DIP Switches](../screenshots/04_picsimlab_dip_switches.png)

2. Load **`dist/Pick_to_Light_client_picgenios.hex`** via **File -> Load Hex** and click **RESET**.
3. Verify Operation & Configuration Mode interactively:
   - **Idle Standby:** All 4 digits remain blank.
   - **Press `RB0/INT` (MODE):** Display switches to **`U - S t`** (Update Stock).
   - **Press `RB2/INT2` (CF):** Display toggles between **`U - S t`** and **`n - I d`** (Set Node ID).
   - **Press `RB1/INT1` (INC):** Enters numeric edit mode (`0000` for stock or stored Node ID `0001`). Use `RB1` (INC), `RB2` (DEC), and `RB3` (ACK) to save/confirm and return to Operation Mode.

*(Historical capture below shows the board setup running PICSimLab with the original Emertxe bit-order binary prior to adding the dedicated `-Board picgenios` LUT):*

![PICSimLab Client Board Setup](../screenshots/03_picsimlab_client_7segment.png)

---

## 7. Phase 5: End-to-End Host GUI Simulation (`ptl_host_app.py`)

1. Launch the desktop controller:
   ```powershell
   python ptl_host_app.py
   ```
2. Check **Simulation Mode** and click **Connect to Server**.
   - Leave **Auto-Confirm (3s)** unchecked to interact manually as the warehouse operator, or check it for automated demo picks.
3. Dispatch orders (e.g., Bin `0001` Qty `15`, Bin `0002` Qty `8`):
   - Targeted bin cards switch to **`PICKING ACTIVE`** with a **2 Hz blinking LED indicator** and 4-digit digital counter.
   - Use **`-` (DEC)** / **`+` (INC)** to adjust picked quantity and click **`Confirm Pick (ACK)`** to transmit the confirmation through the virtual CAN bus and Server UART parser.
   - Click **`U-St`** on any idle bin card to simulate an unsolicited Configuration Mode stock update.
   - Observe the live **Server 16x2 LCD Monitor** and export the timestamped audit trail with **Export CSV**.

![Warehouse Host Application Audit Log](../screenshots/05_warehouse_gui_audit_log.png)

---

## 8. Summary of Engineering Fixes

| Area | Defect in Original Project | Fix Implemented |
| :--- | :--- | :--- |
| **Oscillator Config** | `#pragma config OSC = XT` used with a 20 MHz crystal (`XT` supports <= 4 MHz). | Changed to `#pragma config OSC = HS` in both Server & Client. |
| **CAN Bit Timing & Mask** | `BRGCON1=0xE1` (`BRP=33`) and `BRGCON2=0x1B` (`SEG2PHTS=0`) did not produce 250 kbps; `RXM0` mask was left uninitialized. | Configured exact **250 kbps @ 20 MHz** (`0x41`, `0xBE`, `0x03`, 80% sample point), explicit `RXM0 = 0xFF/0xE0`, and `TXREQ` guard. |
| **RMW & Compiler Warnings** | Direct `PORTx` bit writes (`RC0..2`, `RE0..2`, `RB7`) caused RMW risk and dozens of XC8 v4.00 warnings. | Migrated all outputs to `LATx` latches and bitfield structs — **0 warnings** at `-mwarn=-3`. |
| **Server Blocking & LCD Clip** | Blocking `getch()` prevented multi-bin dispatch and unsolicited `U-St` stock frames; `"Bin:XXXX Qty:YYYY"` overflowed 16 LCD columns (17 chars). | Rewrote Server as non-blocking UART + CAN polling loop with `OERR` recovery and exact 16-column `"Bin:XXXX Q:YYYY "` format. |
| **Client Pin & ISR Bugs** | `flag` was non-`volatile`; `digital_keypad.c` read `RB2` (`CANTX`!) as `SWITCH2` and masked `RC3` (I2C SCL); `indicator_flag` stayed OFF after returning from Config Mode. | Made `flag` `volatile unsigned char` with 250 ms MODE debounce, isolated `BOARD_PICGENIOS` buttons/LUTs, narrowed keypad mask to `0x07`, and restored `indicator_flag`. |
| **Host UART Parser & UI** | `ptl_host_app.py` searched only for `"Operator ID :"` (Server sends `"Picked Qty  :"`), truncated partial serial reads, and lacked interactive `+`/`-`/`ACK` controls. | Built shared `ptl_protocol.py` with incremental line-buffered `ServerUartParser`, full input validation, and interactive Virtual CAN Bus GUI controls. |
| **Build Scripts & Repo Hygiene** | `build.ps1`/`build.bat` failed with XC8 v4.00 (`-mdfp` missing, C90 flag); repo contained 12.6 MB of stale `build/`/`dist/`/`nbproject/private/` and machine-specific drive paths. | Replaced with portable `build.ps1`/`build.bat` (auto-detecting XC8 & DFP), clean `.gitignore`, MIT `LICENSE`, `requirements.txt`, and GitHub Actions CI. |
