# Project Report & Technical Viva Guide
## Pick-to-Light (PTL) Warehouse Fulfillment System Using CAN Bus & PIC18F4580

---

## 1. Project Abstract & Executive Summary

The **Pick-to-Light (PTL)** system is an industrial automation solution designed to optimize order picking and assembly operations in modern distribution centers, warehouses, and automotive manufacturing shop floors. In traditional manual picking, human operators rely on paper pick lists or handheld RF terminals, which frequently lead to item selection errors, assembly line bottlenecks, and reduced throughput.

This project implements a decentralized, high-reliability Pick-to-Light architecture based on **Microchip PIC18F4580** microcontrollers communicating over an industrial **250 kbps Controller Area Network (CAN Bus)**. The system consists of:
1. **Central Dispatch Server Node (`PickTOlightServer`)**: Bridges warehouse inventory dispatch commands from a PC host terminal (UART @ 115200 baud or Python GUI) to the CAN network using a non-blocking dual-polling architecture, displays transaction status on a 16x2 Character LCD, and triggers a 150 ms audible buzzer upon pick confirmation.
2. **Client Bin Indicator Nodes (`Pick_to_Light_client`)**: Installed directly on storage shelves/bins. Each unit monitors CAN traffic, matches its unique Node ID stored in non-volatile internal EEPROM, illuminates an active **2 Hz blinking Pick Indicator LED (`RB7`)**, displays the required pick quantity on a 4-digit multiplexed Seven-Segment Display (SSD), allows operator quantity adjustments (`INC`/`DEC`), and transmits an acknowledgement frame back to the server upon pressing the confirmation key (`ACK`).
3. **Local Reconfiguration Engine**: Allows floor supervisors to toggle into Configuration Mode via an external interrupt switch (`RB0/INT0` with 250 ms debounce) to adjust the Node ID (`n-Id`) or submit stock count updates (`U-St`) directly from the bin module.

---

## 2. System Architecture & Block Diagram

```mermaid
flowchart TD
    subgraph Host_Layer ["Host Management Layer"]
        PC["PC Warehouse Dispatch Console (Python GUI / Terminal @ 115200 Baud)"]
    end

    subgraph Server_Node ["Server Controller Node (PIC18F4580)"]
        SUART["Hardware UART (RC6/TX, RC7/RX)"]
        SMCU["Server CPU (PIC18F4580 @ 20 MHz HS)"]
        SLCD["16x2 Character LCD (PORTD Data, RC0..RC2 / RE1..RE2 Ctrl)"]
        SBUZ["Audio Buzzer (RE0 Output)"]
        SCAN["ECAN Engine & MCP2551 Transceiver (RB2/CANTX, RB3/CANRX)"]

        SUART <--> SMCU
        SMCU --> SLCD
        SMCU --> SBUZ
        SMCU <--> SCAN
    end

    subgraph Bus_Layer ["Industrial Fieldbus"]
        CANBUS{{"Differential CAN Bus (250 kbps, 120 Ohm Termination)"}}
    end

    subgraph Client_Node ["Client Bin Node (PIC18F4580)"]
        CCAN["ECAN Engine & MCP2551 Transceiver (RB2/CANTX, RB3/CANRX)"]
        CMCU["Client CPU (PIC18F4580 @ 20 MHz HS)"]
        CSSD["4-Digit Multiplexed SSD (PORTD Segments, RA0..RA3 Digits)"]
        CLED["Pick Indicator LED (RB7 - 2 Hz Blink via Timer0)"]
        CKEY["Tactile Keys (RC0/INC, RC1/CF-DEC, RC2/ACK)"]
        CINT["Mode Toggle Switch (SW14 on RB0 / INT0)"]
        CEEP["Non-Volatile Internal EEPROM (Node ID Storage)"]

        CCAN <--> CMCU
        CMCU --> CSSD
        CMCU --> CLED
        CKEY --> CMCU
        CINT --> CMCU
        CMCU <--> CEEP
    end

    PC <-->|"RS-232 / TTL UART"| SUART
    SCAN <-->|"Differential Signaling"| CANBUS
    CANBUS <-->|"Differential Signaling"| CCAN
```

---

## 3. Hardware Specifications & Pin Mapping

### 3.1 Server Controller Node
| Peripheral | Pin(s) | Electrical Interface | Description |
| :--- | :--- | :--- | :--- |
| **CPU Core** | Pin 13, 14 | 20 MHz Crystal + 22 pF Caps (`OSC = HS`) | High-speed primary oscillator ($F_{cy} = 5\text{ MHz}$) |
| **CAN Bus** | `RB2` (CANTX), `RB3` (CANRX) | TTL to MCP2551 Transceiver | 250 kbps differential fieldbus |
| **UART Serial** | `RC6` (TX), `RC7` (RX) | TTL / RS-232 (115200 Baud, 8N1) | Interface to host dispatch workstation |
| **16x2 HD44780 LCD** | `RD0..RD7` (`LATD`)<br>`RC0` (RW), `RC1` (RS), `RC2` (EN)<br>Alt PICGenios: `RE2` (RS), `RE1` (EN) | 8-bit Parallel Bus | Visual order dispatch & confirmation readout |
| **Audible Buzzer** | `RE0` (`LATE0`) | NPN Transistor Driver | 150 ms sound alert on pick confirmation |

### 3.2 Client Bin Indicator Node (Emertxe Schematic)
| Peripheral | Pin(s) | Electrical Interface | Description |
| :--- | :--- | :--- | :--- |
| **CPU Core** | Pin 13, 14 | 20 MHz Crystal + 22 pF Caps (`OSC = HS`) | Primary oscillator |
| **CAN Bus** | `RB2` (CANTX), `RB3` (CANRX) | MCP2551 CAN Transceiver | Connected to shared 250 kbps fieldbus |
| **7-Segment Display** | `RD0..RD7` (`LATD`: `b,a,f,g,dp,c,d,e`)<br>`RA0..RA3` (`LATA` Digit Select) | Common Cathode Multiplexed | 4-digit numeric & alphanumeric display (compile with `-DBOARD_PICGENIOS` for PICGenios `a..g,dp` & `RA2..RA5`) |
| **Pick Indicator LED** | `RB7` (`LATB7`) | Active-High Output | Blinks at 2 Hz during active order retrieval |
| **Tactile Keypad** | `RC0` (SW15 / INC)<br>`RC1` (SW16 / CF / DEC)<br>`RC2` (SW17 / ACK) | Active-Low with Pull-ups | Operator adjustment & pick confirmation (`RC3`/`RC4` left untouched for I2C) |
| **Mode Switch** | `RB0` (SW14 / INT0) | External Interrupt Falling Edge | Toggles between Operation & Config modes (250 ms debounce) |
| **Persistent Storage** | Internal EEPROM | Microchip Data Memory (`EECON1`/`EECON2`) | Preserves Bin Node ID (`0001`–`9999`) across power loss |

---

## 4. CAN Protocol Engineering & Frame Structure

The system uses standard CAN 2.0A frames with an 11-bit identifier (`SID = 0x35E`, represented in PIC18 registers as `SIDH = 0x6B`, `SIDL = 0xC0`):

$$\text{Standard CAN ID: } 0110\ 1011\ 110_2 = \text{0x35E}$$

### 8-Byte Payload Format
```text
+---------------+---------------+---------------+---------------+---------------+---------------+---------------+---------------+
| Byte 0 (D0)   | Byte 1 (D1)   | Byte 2 (D2)   | Byte 3 (D3)   | Byte 4 (D4)   | Byte 5 (D5)   | Byte 6 (D6)   | Byte 7 (D7)   |
+---------------+---------------+---------------+---------------+---------------+---------------+---------------+---------------+
|            Bin Node ID (ASCII, 4 Digits)                      |         Pick / Stock Quantity (ASCII, 4 Digits)               |
+---------------------------------------------------------------+---------------------------------------------------------------+
```

1. **Order Dispatch Frame (Server -> Client)**:
   - `D0..D3`: Targeted Bin Node ID (e.g., `"0001"`).
   - `D4..D7`: Quantity to pick (e.g., `"0010"` = 10 units).
2. **Pick Confirmation Frame (Client -> Server)**:
   - `D0..D3`: Responding Bin Node ID (e.g., `"0001"`).
   - `D4..D7`: Actual confirmed quantity picked by operator (e.g., `"0008"` after `DEC`).
3. **Stock Update Frame (`U-St`, Client -> Server)**:
   - `D0..D3`: Reporting Bin Node ID.
   - `D4..D7`: Updated physical inventory count reported from Configuration Mode.

### ECAN Register Configuration & Exact 250 kbps Bit Timing Math
- Primary Oscillator Frequency: $F_{osc} = 20\text{ MHz}$
- Target CAN Bit Rate: $250\text{ kbps}$ ($T_{bit} = 4.0\ \mu\text{s}$)
- Baud Rate Prescaler: $BRP = 1$
  $$T_Q = \frac{2 \times (BRP + 1)}{F_{osc}} = \frac{2 \times 2}{20\text{ MHz}} = 0.2\ \mu\text{s}$$
- Bit Segment Allocation ($20\ T_Q$ per bit):
  - `BRGCON1 = 0x41` (`0100 0001`): $SJW = 2\ T_Q$, $BRP = 1$.
  - `BRGCON2 = 0xBE` (`1011 1110`): `SEG2PHTS = 1` (freely programmable), `SAM = 0` (sampled once), $Phase\_Seg1 = 8\ T_Q$, $Prop\_Seg = 7\ T_Q$.
  - `BRGCON3 = 0x03` (`0000 0011`): $Phase\_Seg2 = 4\ T_Q$.
- Total Bit Time:
  $$T_{bit} = (1 + 7 + 8 + 4) \times 0.2\ \mu\text{s} = 20 \times 0.2\ \mu\text{s} = 4.0\ \mu\text{s} \implies \mathbf{250.000\text{ kbps}\ (0.00\%\text{ error})}$$
- Sample Point: $(1 + 7 + 8) / 20 = \mathbf{80.0\%}$ (ideal for industrial CAN).
- Acceptance Filter & Mask: `RXF0SIDH = 0x6B`, `RXF0SIDL = 0xC0` with explicit full 11-bit mask `RXM0SIDH = 0xFF`, `RXM0SIDL = 0xE0` and `RXB0CON = 0x20`.

> [!IMPORTANT]
> **Register Safety Rule**: On the PIC18F4580, `CANSTAT` is a **Read-Only** register indicating the active mode. Requesting Configuration Mode requires writing to `CANCON` and polling `CANSTAT` with a bounded timeout for simulator safety:
> ```c
> CANCON = (CANCON & 0x1F) | 0x80;
> while (((CANSTAT & 0xE0) != 0x80) && --timeout);
> ```

---

## 5. Firmware Mathematics & Interrupt Timing

### 5.1 Timer0 Math for the 2 Hz Blinking Pick Indicator
To achieve a clear visual alert, the Pick Indicator LED toggles every $250\text{ ms}$ ($500\text{ ms}$ period = $2\text{ Hz}$).

$$F_{cy} = \frac{F_{osc}}{4} = \frac{20\text{ MHz}}{4} = 5\text{ MHz}, \quad T_{cy} = 0.2\ \mu\text{s}$$

With Timer0 in 16-bit mode and $1:256$ prescaler (`T0CON = 0x87`):
$$\text{Tick Period} = 256 \times 0.2\ \mu\text{s} = 51.2\ \mu\text{s}$$

$$\text{Ticks for } 250\text{ ms} = \frac{250{,}000\ \mu\text{s}}{51.2\ \mu\text{s}} = 4882.81 \approx 4883\text{ ticks}$$

$$\text{Preload} = 65{,}536 - 4883 = 60{,}653 = \text{0xECD5} \implies \texttt{TMR0H = 0xEC},\ \texttt{TMR0L = 0xD5}$$

### 5.2 UART Baud Rate Generator Math (Server Node)
For $115{,}200\text{ baud}$ with $F_{osc} = 20\text{ MHz}$, `BRGH = 1`, `BRG16 = 0`:

$$\text{Baud Rate} = \frac{F_{osc}}{16 \times (SPBRG + 1)}$$

$$SPBRG = 10 \implies \frac{20{,}000{,}000}{16 \times 11} = 113{,}636\text{ bps}\ (-1.36\%\text{ error, well within }\pm 2\%\text{ UART tolerance})$$

---

## 6. Comprehensive Technical Viva & Interview Q&A

### Category 1: Domain & System Architecture

#### Q1: What is a Pick-to-Light (PTL) system, and where is it used?
**Answer:** Pick-to-Light is a light-directed automated order fulfillment technology used in warehouses, retail distribution centers, and automotive assembly lines. Digital displays and lights guide warehouse operators to the exact bin location and display the pick quantity, reducing picking errors and increasing throughput compared to paper pick lists.

#### Q2: Why choose CAN Bus over I2C, SPI, or RS-485 for this system?
**Answer:**
- **I2C / SPI**: Short-range board-level synchronous buses ($<30\text{ cm}$) without differential noise immunity.
- **RS-485**: Differential and long-range, but requires software-defined master/slave arbitration and framing.
- **CAN Bus**: Multi-master asynchronous differential fieldbus with hardware non-destructive bitwise arbitration, CRC-15 error detection, automatic retransmission, and high electromagnetic noise immunity across warehouse aisles.

#### Q3: What is the purpose of the 120-Ohm termination resistors on the CAN bus?
**Answer:** High-speed differential signals reflect off unterminated cable ends, corrupting bit edges. Placing a $120\ \Omega$ resistor at each end of the twisted-pair bus matches its characteristic impedance and absorbs reflections.

---

### Category 2: CAN Protocol & PIC18 ECAN Registers

#### Q4: How does CAN bitwise arbitration work?
**Answer:** Dominant (`0`) overwrites recessive (`1`) on the physical bus. While transmitting the 11-bit identifier, each node monitors the bus bit-by-bit. A node transmitting `1` that reads `0` immediately yields to the higher-priority (lower numeric ID) message without corrupting it and retries automatically when the bus is idle.

#### Q5: Why must `RXM0SIDH` and `RXM0SIDL` be initialized explicitly on PIC18F4580?
**Answer:** Acceptance mask registers have undefined power-on reset values on the PIC18F4580. Explicitly setting `RXM0SIDH = 0xFF` and `RXM0SIDL = 0xE0` guarantees exact 11-bit standard identifier matching for `0x35E`.

#### Q6: Explain the difference between `CANCON` and `CANSTAT` on the PIC18F4580.
**Answer:** `CANCON` is read/write and requests mode changes via `REQOP<2:0>`. `CANSTAT` is read-only and reports the active hardware mode via `OPMODE<2:0>`. Firmware writes `CANCON` and waits for `CANSTAT` to reflect the transition.

#### Q7: Why use `LATx` instead of `PORTx` when writing to output pins on PIC18?
**Answer:** Bit-manipulation instructions (`BSF`/`BCF`) on `PORTx` perform a Read-Modify-Write on the physical pin voltages. Under capacitive load or rapid consecutive writes, a pin still transitioning can read back its old state and get overwritten. Writing to `LATx` reads and modifies the internal output latch instead, eliminating RMW glitches.

---

### Category 3: Peripheral Interfaces & Firmware Engineering

#### Q8: Why must shared ISR variables like `flag` and `indicator_flag` be declared `volatile`?
**Answer:** Without `volatile`, an optimizing compiler may cache the variable in a CPU register inside `main()` and never observe changes written asynchronously by the `isr()`. Using `volatile unsigned char` ensures every access reads RAM atomically on the 8-bit PIC18 core.

#### Q9: How does the Server handle UART overrun errors (`OERR`)?
**Answer:** On PIC18 EUSART, if a third byte arrives before `RCREG` is read, `RCSTAbits.OERR` latches high and blocks all further UART reception until software toggles `RCSTAbits.CREN = 0; RCSTAbits.CREN = 1;`. The Server's `uart_data_ready()` checks and recovers from `OERR` automatically before polling `RCIF`.

#### Q10: Why is `#pragma config OSC = HS` required instead of `XT` for a 20 MHz crystal?
**Answer:** Per the PIC18F4580 datasheet, `XT` crystal mode provides medium gain suitable only up to 4 MHz. A 20 MHz crystal requires `HS` (High-Speed) oscillator mode to guarantee reliable crystal startup and oscillation.

#### Q11: How does the Client protect against blank/unprogrammed EEPROM on first boot?
**Answer:** Unprogrammed PIC EEPROM cells read `0xFF`. At startup, `init_config()` verifies all four Node ID bytes (`0x01`–`0x04`) are in `0..9` and non-zero; otherwise it initializes the default Node ID `0001`.

---

## 7. Troubleshooting Guide & Common Pitfalls

| Symptom | Probable Cause | Corrective Action |
| :--- | :--- | :--- |
| **CAN nodes do not communicate** | Missing $120\ \Omega$ termination, swapped `CANH`/`CANL`, or bit-rate mismatch. | Verify $250\text{ kbps}$ (`BRGCON1=0x41, BRGCON2=0xBE, BRGCON3=0x03`) and $60\ \Omega$ measured across unpowered bus. |
| **20 MHz crystal fails to oscillate on PCB** | `#pragma config OSC = XT` used instead of `HS`. | Confirm `#pragma config OSC = HS` in `pic_specific.h`. |
| **7-Segment shows garbled characters on PICSimLab** | Emertxe board bit-order (`b,a,f,g,dp,c,d,e`) flashed onto PICGenios (`a..g,dp`). | Build with `.\build.ps1 -Board picgenios` and load `dist/Pick_to_Light_client_picgenios.hex`. |
| **UART stops receiving after rapid bursts** | Hardware EUSART overrun (`OERR`) latched. | Handled automatically in `uart_data_ready()` via `CREN` toggle; verify baud rate is 115200 8N1. |
| **Node ID resets to invalid value on reboot** | Unprogrammed EEPROM (`0xFF`) read without bounds check. | Verified at boot in `init_config()`: invalid bytes default safely to `0001`. |

---

## 8. Verification Results Summary

1. **XC8 v4.00 Compilation (`-std=c99 -mwarn=-3`)**:
   - **Server (`PickTOlightServer`)**: 2,900 bytes Flash (8.9%), 62 bytes RAM (4.0%) — **0 warnings, 0 errors**.
   - **Client Emertxe (`Pick_to_Light_client`)**: 3,925 bytes Flash (12.0%), 60 bytes RAM (3.9%) — **0 warnings, 0 errors**.
   - **Client PICGenios (`Pick_to_Light_client_picgenios`)**: 3,975 bytes Flash (12.1%), 60 bytes RAM (3.9%) — **0 warnings, 0 errors**.
2. **MPLAB X Simulator & PICSimLab Board Verification**:
   - MPLAB X Watch Window proof: [`../screenshots/01_mplabx_simulator_watches.png`](../screenshots/01_mplabx_simulator_watches.png)
   - PICSimLab Server 16x2 LCD proof: [`../screenshots/02_picsimlab_server_lcd.png`](../screenshots/02_picsimlab_server_lcd.png)
3. **Automated Python Test Suite (`test_system.py`) & Host GUI (`ptl_host_app.py`)**:
   - Full protocol codec, byte-fragmented UART parser, multi-bin CAN bus simulation, Config Mode `U-St`/`n-Id`, EEPROM persistence, and Intel HEX checksum tests verified via `python test_system.py`.

*For complete reproduction steps, refer to [`SIMULATION_AND_RESULTS_GUIDE.md`](SIMULATION_AND_RESULTS_GUIDE.md).*
