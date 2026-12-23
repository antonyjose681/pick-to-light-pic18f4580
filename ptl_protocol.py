"""
Pick-to-Light (PTL) Protocol Codec, UART Parser, and Virtual Bus Simulator.

Implements the exact CAN 2.0A (SID 0x35E, 8-byte ASCII payload) and Server UART
(115200 8N1) protocols shared by the PIC18F4580 Server and Client firmware,
compliant with the Emertxe Pick-to-Light Requirements & Design Document.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

# CAN Protocol Constants (matching can.h in Server and Client firmware)
CAN_STANDARD_ID = 0x35E
CAN_SIDH_VAL = 0x6B
CAN_SIDL_VAL = 0xC0
CAN_DLC = 8

MIN_NODE_ID = 1
MAX_NODE_ID = 9999
MIN_QUANTITY = 0
MAX_QUANTITY = 9999

# 7-Segment Common-Cathode Lookup Tables (matching ssd_display.h)
EMERTXE_SSD_DIGITS: Tuple[int, ...] = (
    0xE7, 0x21, 0xCB, 0x6B, 0x2D, 0x6E, 0xEE, 0x23, 0xEF, 0x6F
)
EMERTXE_SSD_CHARS: Dict[str, int] = {
    " ": 0x00,
    "U": 0xE5,
    "-": 0x08,
    "S": 0x6E,
    "t": 0xCC,
    "n": 0xA8,
    "I": 0x21,
    "d": 0xE9,
}

PICGENIOS_SSD_DIGITS: Tuple[int, ...] = (
    0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F
)
PICGENIOS_SSD_CHARS: Dict[str, int] = {
    " ": 0x00,
    "U": 0x3E,
    "-": 0x40,
    "S": 0x6D,
    "t": 0x78,
    "n": 0x54,
    "I": 0x06,
    "d": 0x5E,
}


def encode_standard_id(sid: int) -> Tuple[int, int]:
    """Encode an 11-bit CAN standard identifier into PIC18 (SIDH, SIDL) registers."""
    if not (0 <= sid <= 0x7FF):
        raise ValueError(f"Standard CAN ID out of 11-bit range: {sid:#x}")
    sidh = (sid >> 3) & 0xFF
    sidl = (sid & 0x07) << 5
    return sidh, sidl


def decode_standard_id(sidh: int, sidl: int) -> int:
    """Decode PIC18 (SIDH, SIDL) registers into an 11-bit CAN standard identifier."""
    return ((sidh & 0xFF) << 3) | ((sidl & 0xE0) >> 5)


def format_node_id(node_id: int | str) -> str:
    """Validate and format a Bin Node ID as a 4-digit zero-padded ASCII string."""
    if isinstance(node_id, str):
        raw = node_id.strip()
        if not raw.isdigit():
            raise ValueError(f"Node ID must be numeric digits, got {node_id!r}")
        value = int(raw)
    elif isinstance(node_id, int) and not isinstance(node_id, bool):
        value = node_id
    else:
        raise ValueError(f"Invalid Node ID type: {type(node_id).__name__}")

    if not (MIN_NODE_ID <= value <= MAX_NODE_ID):
        raise ValueError(f"Node ID must be in range {MIN_NODE_ID:04d}..{MAX_NODE_ID:04d}, got {value}")
    return f"{value:04d}"


def format_quantity(quantity: int | str) -> str:
    """Validate and format a pick/stock quantity as a 4-digit zero-padded ASCII string."""
    if isinstance(quantity, str):
        raw = quantity.strip()
        if not raw.isdigit():
            raise ValueError(f"Quantity must be numeric digits, got {quantity!r}")
        value = int(raw)
    elif isinstance(quantity, int) and not isinstance(quantity, bool):
        value = quantity
    else:
        raise ValueError(f"Invalid quantity type: {type(quantity).__name__}")

    if not (MIN_QUANTITY <= value <= MAX_QUANTITY):
        raise ValueError(f"Quantity must be in range {MIN_QUANTITY}..{MAX_QUANTITY}, got {value}")
    return f"{value:04d}"


@dataclass(frozen=True)
class CanFrame:
    """Represents a standard CAN 2.0A data frame."""

    sid: int
    data: bytes
    dlc: int = CAN_DLC

    def __post_init__(self) -> None:
        if not (0 <= self.sid <= 0x7FF):
            raise ValueError(f"Invalid 11-bit CAN SID: {self.sid:#x}")
        if not (0 <= self.dlc <= 8):
            raise ValueError(f"Invalid CAN DLC: {self.dlc}")
        if len(self.data) != self.dlc:
            raise ValueError(f"Data length {len(self.data)} does not match DLC {self.dlc}")

    @property
    def sidh(self) -> int:
        return encode_standard_id(self.sid)[0]

    @property
    def sidl(self) -> int:
        return encode_standard_id(self.sid)[1]


@dataclass(frozen=True)
class PickConfirmation:
    """Confirmation or stock update parsed from the Server UART output."""

    node_id: str
    quantity: int
    raw_label: str = "Picked Qty"


def encode_uart_order(node_id: int | str, quantity: int | str) -> bytes:
    """Encode a pick order into the 8-byte ASCII UART stream expected by PickTOlightServer."""
    return (format_node_id(node_id) + format_quantity(quantity)).encode("ascii")


def encode_can_frame(node_id: int | str, quantity: int | str, sid: int = CAN_STANDARD_ID) -> CanFrame:
    """Build an 8-byte CAN frame carrying [NodeID(4 ASCII)][Quantity(4 ASCII)]."""
    payload = encode_uart_order(node_id, quantity)
    return CanFrame(sid=sid, data=payload, dlc=CAN_DLC)


def decode_can_frame(frame: CanFrame) -> Tuple[str, int]:
    """Decode and validate an 8-byte PTL CAN frame into (node_id_str, quantity_int)."""
    if frame.sid != CAN_STANDARD_ID:
        raise ValueError(f"Unexpected CAN SID {frame.sid:#x} (expected {CAN_STANDARD_ID:#x})")
    if frame.dlc != CAN_DLC or len(frame.data) != CAN_DLC:
        raise ValueError(f"Expected 8-byte CAN frame, got DLC={frame.dlc}")

    text = frame.data.decode("ascii")
    if not text.isdigit():
        raise ValueError(f"CAN payload must be 8 ASCII digits, got {text!r}")

    node_str = text[:4]
    qty_val = int(text[4:8])
    return node_str, qty_val


def encode_ssd_text(text: str, board: str = "emertxe") -> Tuple[int, int, int, int]:
    """Map a 4-character display string ('    ', 'U-St', 'n-Id', '0015') to 7-segment bytes."""
    if len(text) != 4:
        raise ValueError(f"7-segment display requires exactly 4 characters, got {text!r}")

    if board == "emertxe":
        digits, chars = EMERTXE_SSD_DIGITS, EMERTXE_SSD_CHARS
    elif board == "picgenios":
        digits, chars = PICGENIOS_SSD_DIGITS, PICGENIOS_SSD_CHARS
    else:
        raise ValueError(f"Unknown board type: {board!r}")

    out: List[int] = []
    for ch in text:
        if "0" <= ch <= "9":
            out.append(digits[int(ch)])
        elif ch in chars:
            out.append(chars[ch])
        else:
            raise ValueError(f"Unsupported 7-segment character: {ch!r}")
    return (out[0], out[1], out[2], out[3])


class ServerUartParser:
    """
    Incremental line-buffered parser for PickTOlightServer UART text output.

    Safely handles arbitrary serial read chunk boundaries and recognizes:
        Bin Node ID : 0001
        Picked Qty  : 0008
    (Also accepts legacy 'Stock Qty :' and 'Operator ID :' labels.)
    """

    def __init__(self) -> None:
        self._buf = ""
        self._pending_node: Optional[str] = None

    def reset(self) -> None:
        self._buf = ""
        self._pending_node = None

    def feed(self, chunk: bytes | str) -> List[PickConfirmation]:
        """Feed incoming UART bytes/text and return any complete PickConfirmation events."""
        if isinstance(chunk, (bytes, bytearray)):
            text = chunk.decode("ascii", errors="ignore")
        else:
            text = chunk

        self._buf += text
        events: List[PickConfirmation] = []

        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            line = line.strip("\r ")

            if "Bin Node ID :" in line:
                candidate = line.split("Bin Node ID :", 1)[1].strip()
                if len(candidate) >= 4 and candidate[:4].isdigit():
                    self._pending_node = candidate[:4]
                continue

            for label in ("Picked Qty", "Stock Qty", "Operator ID"):
                if label in line and ":" in line:
                    candidate = line.split(":", 1)[1].strip()
                    if self._pending_node and len(candidate) >= 4 and candidate[:4].isdigit():
                        events.append(
                            PickConfirmation(
                                node_id=self._pending_node,
                                quantity=int(candidate[:4]),
                                raw_label=label,
                            )
                        )
                        self._pending_node = None
                    break

        return events


class VirtualClientNode:
    """
    Software behavioral model of the PIC18F4580 Client Bin firmware.

    Mirrors Pick_to_Light_client/main.c:
      - 256-byte internal EEPROM with automatic default '0001' initialization
      - Operation Mode: blank idle screen, CAN Node ID match, 2 Hz indicator flag,
        INC/DEC modification, ACK transmission
      - Config Mode (MODE key): U-St (Update Stock) & n-Id (Set Node ID)
    """

    def __init__(self, initial_node_id: Optional[int] = None, eeprom: Optional[bytearray] = None) -> None:
        self.eeprom = bytearray(eeprom) if eeprom is not None else bytearray([0xFF] * 256)
        self.flag_config_mode: bool = False
        self.indicator_flag: bool = False
        self.pick_active: bool = False
        self.pick_count: int = 0
        self.cfg_subscreen: int = 0  # 0: U-St, 1: n-Id, 2: edit stock, 3: edit node
        self.edit_stock_val: int = 0
        self.edit_node_val: int = 1
        self._tx_callback: Optional[Callable[[CanFrame], None]] = None

        if initial_node_id is not None:
            self._save_node_id_to_eeprom(initial_node_id)
        else:
            self._validate_or_init_eeprom()

    def attach_tx(self, callback: Callable[[CanFrame], None]) -> None:
        self._tx_callback = callback

    def _validate_or_init_eeprom(self) -> None:
        digits = [self.eeprom[0x01], self.eeprom[0x02], self.eeprom[0x03], self.eeprom[0x04]]
        if any(d > 9 for d in digits) or self.stored_node_id == 0:
            self._save_node_id_to_eeprom(1)

    def _save_node_id_to_eeprom(self, node_id: int) -> None:
        val = int(format_node_id(node_id))
        self.eeprom[0x04] = (val // 1000) % 10
        self.eeprom[0x03] = (val // 100) % 10
        self.eeprom[0x02] = (val // 10) % 10
        self.eeprom[0x01] = val % 10

    @property
    def stored_node_id(self) -> int:
        return (
            (self.eeprom[0x04] % 10) * 1000
            + (self.eeprom[0x03] % 10) * 100
            + (self.eeprom[0x02] % 10) * 10
            + (self.eeprom[0x01] % 10)
        )

    @property
    def node_id_str(self) -> str:
        return f"{self.stored_node_id:04d}"

    @property
    def display_text(self) -> str:
        if self.flag_config_mode:
            if self.cfg_subscreen == 0:
                return "U-St"
            if self.cfg_subscreen == 1:
                return "n-Id"
            if self.cfg_subscreen == 2:
                return f"{self.edit_stock_val:04d}"
            return f"{self.edit_node_val:04d}"

        if self.pick_active:
            return f"{self.pick_count:04d}"
        return "    "

    def ssd_bytes(self, board: str = "emertxe") -> Tuple[int, int, int, int]:
        return encode_ssd_text(self.display_text, board=board)

    def receive_can(self, frame: CanFrame) -> bool:
        """Process an incoming CAN frame in Operation Mode; returns True if matched."""
        if self.flag_config_mode:
            return False
        try:
            rx_node, rx_qty = decode_can_frame(frame)
        except ValueError:
            return False

        if rx_node == self.node_id_str:
            self.pick_count = rx_qty
            self.pick_active = True
            self.indicator_flag = True
            return True
        return False

    def press_mode(self) -> None:
        """Simulate SW14 (RB0/INT0) MODE key press."""
        self.flag_config_mode = not self.flag_config_mode
        if self.flag_config_mode:
            self.indicator_flag = False
        else:
            self.cfg_subscreen = 0
            self.indicator_flag = self.pick_active

    def press_inc(self) -> None:
        """Simulate SW15 (RC0) INC key press."""
        if self.flag_config_mode:
            if self.cfg_subscreen == 0:
                self.cfg_subscreen = 2
                self.edit_stock_val = 0
            elif self.cfg_subscreen == 1:
                self.cfg_subscreen = 3
                self.edit_node_val = self.stored_node_id
            elif self.cfg_subscreen == 2:
                self.edit_stock_val = (self.edit_stock_val + 1) if self.edit_stock_val < 9999 else 0
            elif self.cfg_subscreen == 3:
                self.edit_node_val = (self.edit_node_val + 1) if self.edit_node_val < 9999 else 1
        elif self.pick_active:
            if self.pick_count < 9999:
                self.pick_count += 1

    def press_dec_cf(self) -> None:
        """Simulate SW16 (RC1) CF / DEC key press."""
        if self.flag_config_mode:
            if self.cfg_subscreen == 0:
                self.cfg_subscreen = 1
            elif self.cfg_subscreen == 1:
                self.cfg_subscreen = 0
            elif self.cfg_subscreen == 2:
                self.edit_stock_val = (self.edit_stock_val - 1) if self.edit_stock_val > 0 else 9999
            elif self.cfg_subscreen == 3:
                self.edit_node_val = (self.edit_node_val - 1) if self.edit_node_val > 1 else 9999
        elif self.pick_active:
            if self.pick_count > 0:
                self.pick_count -= 1

    def press_ack(self) -> Optional[CanFrame]:
        """Simulate SW17 (RC2) ACK key press; returns transmitted CanFrame if any."""
        tx_frame: Optional[CanFrame] = None

        if self.flag_config_mode:
            if self.cfg_subscreen == 2:
                tx_frame = encode_can_frame(self.stored_node_id, self.edit_stock_val)
                self.flag_config_mode = False
                self.cfg_subscreen = 0
                self.indicator_flag = self.pick_active
            elif self.cfg_subscreen == 3:
                self._save_node_id_to_eeprom(self.edit_node_val)
                self.flag_config_mode = False
                self.cfg_subscreen = 0
                self.indicator_flag = self.pick_active
        elif self.pick_active:
            tx_frame = encode_can_frame(self.stored_node_id, self.pick_count)
            self.indicator_flag = False
            self.pick_active = False

        if tx_frame is not None and self._tx_callback is not None:
            self._tx_callback(tx_frame)
        return tx_frame


class VirtualServerNode:
    """
    Software behavioral model of the PIC18F4580 Server firmware.

    Mirrors PickTOlightServer/main.c:
      - Non-blocking UART digit ingestion (ignores CR/LF/spaces, supports backspace)
      - Exact 16-column HD44780 LCD state
      - CAN transmission & confirmation reception with 150 ms buzzer log
    """

    def __init__(self) -> None:
        self.lcd_line1: str = "PICK TO LIGHT   "
        self.lcd_line2: str = "Server Ready    "
        self.uart_tx_log: str = ""
        self.buzzer_beeps: int = 0
        self._rx_digits: List[str] = []
        self._tx_callback: Optional[Callable[[CanFrame], None]] = None

    def attach_tx(self, callback: Callable[[CanFrame], None]) -> None:
        self._tx_callback = callback

    @staticmethod
    def _format_lcd_line2(nid: str, qty: str) -> str:
        return f"Bin:{nid} Q:{qty} "

    def feed_uart(self, data: bytes | str) -> List[CanFrame]:
        """Feed UART bytes from host PC; dispatches CAN frames every 8 ASCII digits."""
        if isinstance(data, (bytes, bytearray)):
            text = data.decode("ascii", errors="ignore")
        else:
            text = data

        dispatched: List[CanFrame] = []
        for ch in text:
            if ch in ("\b", "\x7f"):
                if self._rx_digits:
                    self._rx_digits.pop()
            elif ch in ("\r", "\n", " ", "\t"):
                continue
            elif "0" <= ch <= "9":
                self._rx_digits.append(ch)
                if len(self._rx_digits) == 8:
                    raw = "".join(self._rx_digits)
                    self._rx_digits.clear()
                    nid, qty = raw[:4], raw[4:8]
                    frame = CanFrame(sid=CAN_STANDARD_ID, data=raw.encode("ascii"), dlc=CAN_DLC)
                    self.lcd_line1 = "Dispatched:     "
                    self.lcd_line2 = self._format_lcd_line2(nid, qty)
                    self.uart_tx_log += f"\r\n[CAN] Order Dispatched -> Bin {nid} | Qty {qty}\r\n> "
                    dispatched.append(frame)
                    if self._tx_callback is not None:
                        self._tx_callback(frame)
        return dispatched

    def receive_can(self, frame: CanFrame) -> Optional[str]:
        """Process an incoming Client CAN confirmation/stock frame and return UART output."""
        try:
            nid, qty = decode_can_frame(frame)
        except ValueError:
            return None

        qty_str = f"{qty:04d}"
        output = (
            "\r\n****************************************\r\n"
            " >>> PICK CONFIRMED BY OPERATOR! <<<    \r\n"
            f" Bin Node ID : {nid}\r\n"
            f" Picked Qty  : {qty_str}\r\n"
            "****************************************\r\n> "
        )
        self.uart_tx_log += output
        self.buzzer_beeps += 1
        self.lcd_line1 = "Pick Confirmed! "
        self.lcd_line2 = self._format_lcd_line2(nid, qty_str)
        return output


@dataclass
class VirtualCanBus:
    """In-memory multi-node CAN bus connecting one Server and N Client bin nodes."""

    server: VirtualServerNode = field(default_factory=VirtualServerNode)
    clients: Dict[str, VirtualClientNode] = field(default_factory=dict)
    frame_history: List[Tuple[str, CanFrame]] = field(default_factory=list)
    uart_output_callback: Optional[Callable[[str], None]] = None

    def __post_init__(self) -> None:
        self.server.attach_tx(self._on_server_tx)

    def add_client(self, node_id: int) -> VirtualClientNode:
        client = VirtualClientNode(initial_node_id=node_id)
        client.attach_tx(lambda frame, c=client: self._on_client_tx(c, frame))
        self.clients[client.node_id_str] = client
        return client

    def _on_server_tx(self, frame: CanFrame) -> None:
        self.frame_history.append(("SERVER->BUS", frame))
        for client in list(self.clients.values()):
            client.receive_can(frame)

    def _on_client_tx(self, client: VirtualClientNode, frame: CanFrame) -> None:
        self.frame_history.append((f"CLIENT({client.node_id_str})->BUS", frame))
        uart_out = self.server.receive_can(frame)
        if uart_out and self.uart_output_callback is not None:
            self.uart_output_callback(uart_out)
