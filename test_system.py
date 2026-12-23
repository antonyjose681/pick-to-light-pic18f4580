"""
Automated Verification Suite for the Pick-to-Light (PTL) System.

Validates:
  1. CAN 2.0A (SID 0x35E) & UART 8-byte ASCII protocol encoding/decoding
  2. Incremental Server UART confirmation parsing (including fragmented reads)
  3. Multi-node virtual CAN bus behavior & Emertxe specification compliance:
     - Blank idle screen, Node ID filtering, 2 Hz Pick Indicator LED control
     - Operator INC/DEC quantity modification & ACK confirmation
     - Concurrent multi-bin dispatch & unsolicited Config Mode U-St stock updates
     - Persistent EEPROM Node ID reconfiguration (n-Id) & unprogrammed 0xFF recovery
  4. 7-Segment common-cathode LUTs for both Emertxe and PICGenios boards
  5. Firmware C source register checks & Intel HEX integrity (when built locally)
"""

from __future__ import annotations

import pathlib
import unittest

from ptl_protocol import (
    CAN_DLC,
    CAN_SIDH_VAL,
    CAN_SIDL_VAL,
    CAN_STANDARD_ID,
    CanFrame,
    PickConfirmation,
    ServerUartParser,
    VirtualCanBus,
    VirtualClientNode,
    decode_can_frame,
    decode_standard_id,
    encode_can_frame,
    encode_ssd_text,
    encode_standard_id,
    encode_uart_order,
    format_node_id,
    format_quantity,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parent


class TestProtocolCodec(unittest.TestCase):
    def test_standard_id_register_mapping(self) -> None:
        sidh, sidl = encode_standard_id(CAN_STANDARD_ID)
        self.assertEqual((sidh, sidl), (CAN_SIDH_VAL, CAN_SIDL_VAL))
        self.assertEqual(decode_standard_id(sidh, sidl), CAN_STANDARD_ID)

    def test_node_id_and_quantity_validation(self) -> None:
        self.assertEqual(format_node_id(1), "0001")
        self.assertEqual(format_node_id("42"), "0042")
        self.assertEqual(format_node_id(9999), "9999")
        self.assertEqual(format_quantity(0), "0000")
        self.assertEqual(format_quantity("15"), "0015")
        self.assertEqual(format_quantity(9999), "9999")

        for bad_node in (0, -1, 10000, "0000", "10000", "ABCD", ""):
            with self.assertRaises(ValueError):
                format_node_id(bad_node)  # type: ignore[arg-type]

        for bad_qty in (-1, 10000, "99999", "12a", ""):
            with self.assertRaises(ValueError):
                format_quantity(bad_qty)  # type: ignore[arg-type]

    def test_can_frame_round_trip(self) -> None:
        frame = encode_can_frame("0001", 15)
        self.assertEqual(frame.sid, 0x35E)
        self.assertEqual(frame.dlc, 8)
        self.assertEqual(frame.data, b"00010015")
        self.assertEqual((frame.sidh, frame.sidl), (0x6B, 0xC0))
        self.assertEqual(decode_can_frame(frame), ("0001", 15))

    def test_decode_rejects_invalid_frames(self) -> None:
        with self.assertRaises(ValueError):
            decode_can_frame(CanFrame(sid=0x123, data=b"00010015", dlc=8))
        with self.assertRaises(ValueError):
            decode_can_frame(CanFrame(sid=0x35E, data=b"0001", dlc=4))
        with self.assertRaises(ValueError):
            decode_can_frame(CanFrame(sid=0x35E, data=b"0001XXXX", dlc=8))


class TestServerUartParser(unittest.TestCase):
    SAMPLE_BLOCK = (
        "\r\n****************************************\r\n"
        " >>> PICK CONFIRMED BY OPERATOR! <<<    \r\n"
        " Bin Node ID : 0001\r\n"
        " Picked Qty  : 0008\r\n"
        "****************************************\r\n> "
    )

    def test_parse_complete_block(self) -> None:
        parser = ServerUartParser()
        events = parser.feed(self.SAMPLE_BLOCK)
        self.assertEqual(events, [PickConfirmation(node_id="0001", quantity=8, raw_label="Picked Qty")])

    def test_parse_byte_by_byte_fragmented_stream(self) -> None:
        parser = ServerUartParser()
        collected = []
        for byte in self.SAMPLE_BLOCK.encode("ascii"):
            collected.extend(parser.feed(bytes([byte])))
        self.assertEqual(collected, [PickConfirmation(node_id="0001", quantity=8, raw_label="Picked Qty")])

    def test_parse_multiple_and_legacy_labels(self) -> None:
        parser = ServerUartParser()
        stream = (
            " Bin Node ID : 0002\r\n Picked Qty  : 0012\r\n"
            " Bin Node ID : 0003\r\n Operator ID : 0042\r\n"
        )
        events = parser.feed(stream)
        self.assertEqual(
            events,
            [
                PickConfirmation(node_id="0002", quantity=12, raw_label="Picked Qty"),
                PickConfirmation(node_id="0003", quantity=42, raw_label="Operator ID"),
            ],
        )


class TestEndToEndPickToLightWorkflow(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = ServerUartParser()
        self.received_confirmations = []
        self.bus = VirtualCanBus()
        self.bus.uart_output_callback = lambda txt: self.received_confirmations.extend(self.parser.feed(txt))
        self.bin1 = self.bus.add_client(1)
        self.bin2 = self.bus.add_client(2)

    def test_full_pick_cycle_with_dec_adjustment_and_ack(self) -> None:
        # Idle state: both displays blank and LEDs OFF
        self.assertEqual(self.bin1.display_text, "    ")
        self.assertFalse(self.bin1.indicator_flag)
        self.assertEqual(self.bin2.display_text, "    ")

        # Server dispatches order: Bin 0001, Qty 10
        self.bus.server.feed_uart(encode_uart_order(1, 10))
        self.assertEqual(len(self.bus.server.lcd_line1), 16)
        self.assertEqual(len(self.bus.server.lcd_line2), 16)
        self.assertEqual(self.bus.server.lcd_line2, "Bin:0001 Q:0010 ")

        # Only Bin 0001 illuminates and blinks at 2 Hz; Bin 0002 remains blank
        self.assertEqual(self.bin1.display_text, "0010")
        self.assertTrue(self.bin1.indicator_flag)
        self.assertEqual(self.bin2.display_text, "    ")
        self.assertFalse(self.bin2.indicator_flag)

        # Operator decrements twice (10 -> 8) and confirms with ACK
        self.bin1.press_dec_cf()
        self.bin1.press_dec_cf()
        self.assertEqual(self.bin1.display_text, "0008")
        self.bin1.press_ack()

        # Client clears display and stops blinking
        self.assertEqual(self.bin1.display_text, "    ")
        self.assertFalse(self.bin1.indicator_flag)

        # Server logs buzzer beep, exact 16-col LCD confirmation, and parseable UART output
        self.assertEqual(self.bus.server.buzzer_beeps, 1)
        self.assertEqual(self.bus.server.lcd_line1, "Pick Confirmed! ")
        self.assertEqual(self.bus.server.lcd_line2, "Bin:0001 Q:0008 ")
        self.assertEqual(
            self.received_confirmations,
            [PickConfirmation(node_id="0001", quantity=8, raw_label="Picked Qty")],
        )

    def test_concurrent_multi_bin_dispatch(self) -> None:
        self.bus.server.feed_uart(b"0001\r\n0015\r\n")
        self.bus.server.feed_uart(b"0002 0008\n")

        self.assertEqual(self.bin1.display_text, "0015")
        self.assertEqual(self.bin2.display_text, "0008")

        # Bin 2 confirms before Bin 1
        self.bin2.press_ack()
        self.bin1.press_ack()

        self.assertEqual(
            [(c.node_id, c.quantity) for c in self.received_confirmations],
            [("0002", 8), ("0001", 15)],
        )

    def test_server_uart_backspace_support(self) -> None:
        self.bus.server.feed_uart("0009\b10012")
        self.assertEqual(self.bin1.display_text, "0012")
        self.assertTrue(self.bin1.indicator_flag)

    def test_config_mode_stock_update_and_node_id_eeprom_persistence(self) -> None:
        # 1. Enter Config Mode -> U-St -> edit stock to 3 -> ACK
        self.bin1.press_mode()
        self.assertEqual(self.bin1.display_text, "U-St")
        self.bin1.press_inc()
        self.assertEqual(self.bin1.display_text, "0000")
        for _ in range(3):
            self.bin1.press_inc()
        self.assertEqual(self.bin1.display_text, "0003")
        self.bin1.press_ack()

        # Unsolicited stock update received by Server even without pending order
        self.assertEqual(self.bin1.display_text, "    ")
        self.assertEqual(self.received_confirmations[-1].node_id, "0001")
        self.assertEqual(self.received_confirmations[-1].quantity, 3)

        # 2. Enter Config Mode -> CF -> n-Id -> INC -> edit Node ID to 0005 -> ACK
        self.bin1.press_mode()
        self.bin1.press_dec_cf()
        self.assertEqual(self.bin1.display_text, "n-Id")
        self.bin1.press_inc()
        self.assertEqual(self.bin1.display_text, "0001")
        for _ in range(4):
            self.bin1.press_inc()
        self.assertEqual(self.bin1.display_text, "0005")
        self.bin1.press_ack()

        # Simulate power cycle using saved EEPROM bytes
        rebooted = VirtualClientNode(eeprom=self.bin1.eeprom)
        self.assertEqual(rebooted.node_id_str, "0005")

    def test_unprogrammed_eeprom_defaults_to_0001(self) -> None:
        fresh_chip = VirtualClientNode()
        self.assertEqual(fresh_chip.node_id_str, "0001")

    def test_indicator_restores_after_config_mode_during_active_pick(self) -> None:
        self.bus.server.feed_uart(encode_uart_order(1, 7))
        self.assertTrue(self.bin1.indicator_flag)

        self.bin1.press_mode()
        self.assertFalse(self.bin1.indicator_flag)

        self.bin1.press_mode()
        self.assertTrue(self.bin1.indicator_flag)
        self.assertEqual(self.bin1.display_text, "0007")


class TestSevenSegmentMappingsAndFirmwareSanity(unittest.TestCase):
    def test_emertxe_and_picgenios_ssd_luts(self) -> None:
        self.assertEqual(encode_ssd_text("U-St", "emertxe"), (0xE5, 0x08, 0x6E, 0xCC))
        self.assertEqual(encode_ssd_text("n-Id", "emertxe"), (0xA8, 0x08, 0x21, 0xE9))
        self.assertEqual(encode_ssd_text("U-St", "picgenios"), (0x3E, 0x40, 0x6D, 0x78))
        self.assertEqual(encode_ssd_text("n-Id", "picgenios"), (0x54, 0x40, 0x06, 0x5E))
        self.assertEqual(encode_ssd_text("    ", "emertxe"), (0x00, 0x00, 0x00, 0x00))

    def test_firmware_sources_contain_critical_fixes(self) -> None:
        for proj in ("PickTOlightServer", "Pick_to_Light_client"):
            pic_h = (REPO_ROOT / proj / "pic_specific.h").read_text(encoding="utf-8")
            can_c = (REPO_ROOT / proj / "can.c").read_text(encoding="utf-8")
            self.assertIn("OSC    = HS", pic_h, f"{proj} must use HS oscillator for 20 MHz crystal")
            self.assertIn("BRGCON1 = 0x41;", can_c)
            self.assertIn("BRGCON2 = 0xBE;", can_c)
            self.assertIn("BRGCON3 = 0x03;", can_c)
            self.assertIn("RXM0SIDH = 0xFF;", can_c)
            self.assertIn("RXM0SIDL = 0xE0;", can_c)

        client_isr = (REPO_ROOT / "Pick_to_Light_client" / "isr.c").read_text(encoding="utf-8")
        self.assertIn("volatile unsigned char flag", client_isr)

    def test_compiled_hex_files_valid_intel_hex_if_present(self) -> None:
        dist_dir = REPO_ROOT / "dist"
        if not dist_dir.exists():
            self.skipTest("No local dist/ directory (expected in CI without XC8)")

        hex_files = list(dist_dir.glob("*.hex"))
        if not hex_files:
            self.skipTest("No compiled .hex files present in dist/")

        for hex_path in hex_files:
            lines = [ln.strip() for ln in hex_path.read_text(encoding="ascii").splitlines() if ln.strip()]
            self.assertGreater(len(lines), 2, f"{hex_path.name} appears empty")
            self.assertEqual(lines[-1], ":00000001FF", f"{hex_path.name} missing Intel HEX EOF record")
            for lineno, rec in enumerate(lines, start=1):
                self.assertTrue(rec.startswith(":"), f"{hex_path.name}:{lineno} invalid record")
                raw = bytes.fromhex(rec[1:])
                self.assertEqual(sum(raw) & 0xFF, 0, f"{hex_path.name}:{lineno} checksum mismatch")


if __name__ == "__main__":
    unittest.main(verbosity=2)
