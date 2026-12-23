"""
Pick-to-Light (PTL) Warehouse Management System - Host PC Application.

Built with Python 3 & Tkinter. Communicates with the PIC18F4580 Server node
over UART/RS-232 (115200 baud, 8N1) or runs a faithful offline CAN-bus
simulation backed by `ptl_protocol.py`.
"""

from __future__ import annotations

import csv
import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Dict, Optional

from ptl_protocol import (
    PickConfirmation,
    ServerUartParser,
    VirtualCanBus,
    encode_uart_order,
    format_node_id,
    format_quantity,
)

# Optional pyserial dependency for live PIC18F4580 hardware UART connection
try:
    import serial
    import serial.tools.list_ports

    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False


DEFAULT_BINS = ("0001", "0002", "0003")
BLINK_INTERVAL_MS = 250  # 250 ms toggle = exact 2 Hz Pick Indicator rate


class PTLHostApp(tk.Tk):
    """Desktop dispatcher & real-time floor monitor for Pick-to-Light bins."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Pick-to-Light (PTL) Warehouse Dispatch Controller")
        self.geometry("1040x700")
        self.minsize(880, 580)

        self.ser = None
        self.rx_thread: Optional[threading.Thread] = None
        self.running: bool = False
        self._closing: bool = False
        self._blink_phase: bool = False
        self._blink_after_id: Optional[str] = None

        self.uart_parser = ServerUartParser()
        self.virtual_bus = self._create_virtual_bus()

        # Track requested quantities per active bin for accurate audit logging
        self.pending_orders: Dict[str, int] = {}
        self.bin_widgets: Dict[str, dict] = {}
        self._reset_timers: Dict[str, str] = {}
        self._auto_confirm_timers: Dict[str, str] = {}

        self.sim_var = tk.BooleanVar(value=not HAS_SERIAL)
        self.auto_confirm_var = tk.BooleanVar(value=False)

        self.setup_ui()
        self.refresh_com_ports()
        self.on_sim_toggle()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._schedule_led_blink()

    def _create_virtual_bus(self) -> VirtualCanBus:
        bus = VirtualCanBus()
        for bid in DEFAULT_BINS:
            bus.add_client(int(bid))
        bus.uart_output_callback = self._on_virtual_uart_output
        return bus

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def setup_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        # Top Bar: Connection Configuration
        conn_frame = ttk.LabelFrame(self, text=" Hardware Connection (UART / RS-232) ", padding=10)
        conn_frame.pack(fill=tk.X, padx=12, pady=8)

        ttk.Label(conn_frame, text="Port:").grid(row=0, column=0, padx=4, sticky=tk.W)
        self.port_combobox = ttk.Combobox(conn_frame, width=14, state="readonly")
        self.port_combobox.grid(row=0, column=1, padx=4)

        ttk.Label(conn_frame, text="Baud:").grid(row=0, column=2, padx=4, sticky=tk.W)
        self.baud_combobox = ttk.Combobox(
            conn_frame, width=9, state="readonly", values=["9600", "19200", "57600", "115200"]
        )
        self.baud_combobox.set("115200")
        self.baud_combobox.grid(row=0, column=3, padx=4)

        self.btn_refresh = ttk.Button(conn_frame, text="Refresh", command=self.refresh_com_ports)
        self.btn_refresh.grid(row=0, column=4, padx=4)

        self.btn_connect = ttk.Button(conn_frame, text="Connect to Server", command=self.toggle_connection)
        self.btn_connect.grid(row=0, column=5, padx=6)

        self.sim_check = ttk.Checkbutton(
            conn_frame,
            text="Simulation Mode",
            variable=self.sim_var,
            command=self.on_sim_toggle,
        )
        self.sim_check.grid(row=0, column=6, padx=6)

        self.auto_confirm_check = ttk.Checkbutton(
            conn_frame,
            text="Auto-Confirm (3s)",
            variable=self.auto_confirm_var,
        )
        self.auto_confirm_check.grid(row=0, column=7, padx=6)

        self.status_indicator = tk.Label(
            conn_frame,
            text="DISCONNECTED",
            bg="#d9534f",
            fg="white",
            font=("Arial", 9, "bold"),
            padx=10,
            pady=3,
            relief="groove",
        )
        self.status_indicator.grid(row=0, column=8, padx=(8, 2))

        # Middle Content: Dispatch + Server LCD (left) | Real-Time Bin Cards (right)
        middle_pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        middle_pane.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        left_col = ttk.Frame(middle_pane)
        middle_pane.add(left_col, weight=1)

        dispatch_frame = ttk.LabelFrame(left_col, text=" Create & Dispatch Pick Order ", padding=12)
        dispatch_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(dispatch_frame, text="Target Bin / Node ID (0001 - 9999):", font=("Arial", 10, "bold")).pack(
            anchor=tk.W, pady=(0, 2)
        )
        self.node_id_entry = ttk.Entry(dispatch_frame, font=("Consolas", 12))
        self.node_id_entry.insert(0, "0001")
        self.node_id_entry.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(dispatch_frame, text="Quick Bin Presets:").pack(anchor=tk.W)
        preset_box = ttk.Frame(dispatch_frame)
        preset_box.pack(fill=tk.X, pady=(2, 10))
        for bid in DEFAULT_BINS:
            ttk.Button(preset_box, text=f"Bin {bid}", command=lambda b=bid: self.set_preset(b)).pack(
                side=tk.LEFT, padx=2
            )

        ttk.Label(dispatch_frame, text="Pick Quantity (0 - 9999):", font=("Arial", 10, "bold")).pack(
            anchor=tk.W, pady=(4, 2)
        )
        self.qty_spinbox = ttk.Spinbox(dispatch_frame, from_=1, to=9999, font=("Consolas", 12))
        self.qty_spinbox.set("10")
        self.qty_spinbox.pack(fill=tk.X, pady=(0, 12))

        self.btn_dispatch = tk.Button(
            dispatch_frame,
            text="DISPATCH PICK ORDER",
            font=("Arial", 11, "bold"),
            bg="#0275d8",
            fg="white",
            activebackground="#025aa5",
            activeforeground="white",
            relief="raised",
            pady=8,
            command=self.dispatch_order,
        )
        self.btn_dispatch.pack(fill=tk.X, pady=(4, 2))

        # Server 16x2 HD44780 LCD Mirror
        lcd_frame = ttk.LabelFrame(left_col, text=" Server 16x2 LCD Monitor ", padding=10)
        lcd_frame.pack(fill=tk.X)
        self.lcd_label = tk.Label(
            lcd_frame,
            text="PICK TO LIGHT   \nServer Ready    ",
            font=("Consolas", 13, "bold"),
            bg="#1b4d1e",
            fg="#b7ff5e",
            justify=tk.LEFT,
            padx=12,
            pady=8,
            relief="sunken",
            bd=3,
        )
        self.lcd_label.pack(fill=tk.X)

        # Right Side: Active Bin Cards
        status_frame = ttk.LabelFrame(middle_pane, text=" Real-Time Bin Floor Status ", padding=10)
        middle_pane.add(status_frame, weight=2)

        self.bin_cards_frame = ttk.Frame(status_frame)
        self.bin_cards_frame.pack(fill=tk.BOTH, expand=True)

        for bid in DEFAULT_BINS:
            self._ensure_bin_card(bid)

        # Bottom Frame: Audit Log
        bottom_frame = ttk.LabelFrame(self, text=" Dispatch & Pick Audit Log ", padding=10)
        bottom_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 10))

        log_tools = ttk.Frame(bottom_frame)
        log_tools.pack(fill=tk.X, pady=(0, 5))
        ttk.Button(log_tools, text="Clear Log", command=self.clear_log).pack(side=tk.LEFT, padx=2)
        ttk.Button(log_tools, text="Export CSV", command=self.export_csv).pack(side=tk.LEFT, padx=2)

        columns = ("time", "event", "node", "req_qty", "conf_qty", "details")
        self.tree = ttk.Treeview(bottom_frame, columns=columns, show="headings", height=6)
        self.tree.heading("time", text="Timestamp")
        self.tree.heading("event", text="Event Type")
        self.tree.heading("node", text="Bin Node")
        self.tree.heading("req_qty", text="Requested")
        self.tree.heading("conf_qty", text="Confirmed")
        self.tree.heading("details", text="Details")

        self.tree.column("time", width=150, anchor=tk.CENTER)
        self.tree.column("event", width=145, anchor=tk.CENTER)
        self.tree.column("node", width=85, anchor=tk.CENTER)
        self.tree.column("req_qty", width=85, anchor=tk.CENTER)
        self.tree.column("conf_qty", width=85, anchor=tk.CENTER)
        self.tree.column("details", width=320, anchor=tk.W)

        scrollbar = ttk.Scrollbar(bottom_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _ensure_bin_card(self, bid: str) -> dict:
        """Return existing bin card widgets or dynamically construct one for a new Node ID."""
        if bid in self.bin_widgets:
            return self.bin_widgets[bid]

        if bid not in self.virtual_bus.clients:
            self.virtual_bus.add_client(int(bid))

        card = tk.LabelFrame(self.bin_cards_frame, text=f" Bin Node {bid} ", font=("Arial", 9, "bold"), padx=8, pady=6)
        card.pack(fill=tk.X, pady=4)

        led_canvas = tk.Canvas(card, width=18, height=18, highlightthickness=0)
        led_canvas.pack(side=tk.LEFT, padx=(2, 6))
        led_oval = led_canvas.create_oval(2, 2, 16, 16, fill="#444444", outline="#222222")

        state_lbl = tk.Label(
            card, text="IDLE / READY", bg="#5cb85c", fg="white", font=("Arial", 9, "bold"), width=15
        )
        state_lbl.pack(side=tk.LEFT, padx=4)

        ssd_lbl = tk.Label(
            card,
            text="----",
            font=("Consolas", 13, "bold"),
            bg="#1a1a1a",
            fg="#ff3b30",
            width=6,
            relief="sunken",
            bd=2,
        )
        ssd_lbl.pack(side=tk.LEFT, padx=8)

        btn_dec = ttk.Button(card, text="-", width=3, state=tk.DISABLED, command=lambda b=bid: self._sim_dec(b))
        btn_dec.pack(side=tk.LEFT, padx=2)

        btn_inc = ttk.Button(card, text="+", width=3, state=tk.DISABLED, command=lambda b=bid: self._sim_inc(b))
        btn_inc.pack(side=tk.LEFT, padx=2)

        btn_ack = ttk.Button(
            card, text="Confirm Pick (ACK)", state=tk.DISABLED, command=lambda b=bid: self._sim_ack(b)
        )
        btn_ack.pack(side=tk.LEFT, padx=4)

        btn_ust = ttk.Button(
            card, text="U-St", width=5, state=tk.DISABLED, command=lambda b=bid: self._sim_stock_update(b)
        )
        btn_ust.pack(side=tk.RIGHT, padx=2)

        last_lbl = tk.Label(card, text="Last Qty: --", font=("Arial", 9), fg="#555555")
        last_lbl.pack(side=tk.RIGHT, padx=6)

        widgets = {
            "card": card,
            "led_canvas": led_canvas,
            "led_oval": led_oval,
            "state": state_lbl,
            "ssd": ssd_lbl,
            "btn_dec": btn_dec,
            "btn_inc": btn_inc,
            "btn_ack": btn_ack,
            "btn_ust": btn_ust,
            "last": last_lbl,
            "picking": False,
        }
        self.bin_widgets[bid] = widgets
        self._update_sim_card_buttons(bid)
        return widgets

    # ------------------------------------------------------------------
    # Connection & Port Management
    # ------------------------------------------------------------------
    def refresh_com_ports(self) -> None:
        if HAS_SERIAL:
            ports = [p.device for p in serial.tools.list_ports.comports()]
            if not ports:
                ports = ["COM1", "COM2", "COM3"]
            self.port_combobox["values"] = ports
            self.port_combobox.set(ports[0])
        else:
            self.port_combobox["values"] = ["SIMULATED_PORT"]
            self.port_combobox.set("SIMULATED_PORT")

    def on_sim_toggle(self) -> None:
        if self.running:
            return
        if self.sim_var.get():
            self.status_indicator.config(text="SIMULATION READY", bg="#f0ad4e")
            self.auto_confirm_check.config(state=tk.NORMAL)
        else:
            self.status_indicator.config(text="DISCONNECTED", bg="#d9534f")
            self.auto_confirm_check.config(state=tk.DISABLED)

    def set_preset(self, node_id: str) -> None:
        self.node_id_entry.delete(0, tk.END)
        self.node_id_entry.insert(0, node_id)

    def toggle_connection(self) -> None:
        if self.running:
            self.disconnect()
        else:
            self.connect()

    def connect(self) -> None:
        self.uart_parser.reset()

        if self.sim_var.get():
            self.running = True
            self.virtual_bus = self._create_virtual_bus()
            for bid in list(self.bin_widgets.keys()):
                if bid not in self.virtual_bus.clients:
                    self.virtual_bus.add_client(int(bid))
                self._reset_bin_card(bid)
                self._update_sim_card_buttons(bid)
            self._refresh_lcd_monitor()
            self.btn_connect.config(text="Disconnect")
            self.sim_check.config(state=tk.DISABLED)
            self.status_indicator.config(text="SIMULATION ONLINE", bg="#5cb85c")
            self.log_event("SYS_CONNECT", "--", "--", "--", "Offline CAN Simulation Online")
            return

        if not HAS_SERIAL:
            messagebox.showerror("PySerial Not Found", "Please install pyserial:\n  pip install -r requirements.txt")
            return

        port = self.port_combobox.get()
        baud = int(self.baud_combobox.get())

        try:
            self.ser = serial.Serial(port, baud, timeout=0.25)
            self.running = True
            self.btn_connect.config(text="Disconnect")
            self.sim_check.config(state=tk.DISABLED)
            self.status_indicator.config(text=f"CONNECTED ({port})", bg="#5cb85c")
            self.rx_thread = threading.Thread(target=self.serial_reader, daemon=True)
            self.rx_thread.start()
            self.log_event("SYS_CONNECT", "--", "--", "--", f"UART Connected ({port} @ {baud} baud)")
        except Exception as exc:
            messagebox.showerror("Connection Error", f"Failed to open {port}:\n{exc}")

    def disconnect(self) -> None:
        self.running = False
        for timer_id in list(self._auto_confirm_timers.values()):
            try:
                self.after_cancel(timer_id)
            except tk.TclError:
                pass
        self._auto_confirm_timers.clear()

        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

        self.btn_connect.config(text="Connect to Server")
        self.sim_check.config(state=tk.NORMAL)
        for bid in self.bin_widgets:
            self._update_sim_card_buttons(bid)
        self.on_sim_toggle()
        self.log_event("SYS_DISCONNECT", "--", "--", "--", "Host Disconnected")

    # ------------------------------------------------------------------
    # Dispatch & Confirmation Flow
    # ------------------------------------------------------------------
    def dispatch_order(self) -> None:
        if not self.running:
            messagebox.showwarning("Not Connected", "Please click 'Connect to Server' first.")
            return

        try:
            node_str = format_node_id(self.node_id_entry.get())
            qty_str = format_quantity(self.qty_spinbox.get())
        except ValueError as exc:
            messagebox.showwarning("Input Error", str(exc))
            return

        payload = encode_uart_order(node_str, qty_str)

        if not self.sim_var.get():
            if not self.ser or not self.ser.is_open:
                messagebox.showwarning("Not Connected", "Serial port is not open.")
                return
            try:
                self.ser.write(payload)
            except Exception as exc:
                messagebox.showerror("Transmission Error", str(exc))
                return

        # Cancel any stale reset/auto-confirm timer for this bin
        self._cancel_timer(self._reset_timers, node_str)
        self._cancel_timer(self._auto_confirm_timers, node_str)

        self.pending_orders[node_str] = int(qty_str)
        widgets = self._ensure_bin_card(node_str)
        widgets["picking"] = True
        widgets["state"].config(text="PICKING ACTIVE", bg="#f0ad4e")
        widgets["ssd"].config(text=qty_str)

        self.log_event("ORDER_DISPATCHED", node_str, qty_str, "--", "Awaiting Bin Confirmation (ACK)")

        if self.sim_var.get():
            self.virtual_bus.server.feed_uart(payload)
            self._refresh_lcd_monitor()
            self._update_sim_card_buttons(node_str)

            if self.auto_confirm_var.get():
                timer_id = self.after(3000, lambda b=node_str: self._sim_ack(b))
                self._auto_confirm_timers[node_str] = timer_id
        else:
            self.lcd_label.config(text=f"Dispatched:     \nBin:{node_str} Q:{qty_str} ")

    def _sim_inc(self, bid: str) -> None:
        if not (self.running and self.sim_var.get()):
            return
        client = self.virtual_bus.clients.get(bid)
        if client and client.pick_active:
            client.press_inc()
            self.bin_widgets[bid]["ssd"].config(text=client.display_text)

    def _sim_dec(self, bid: str) -> None:
        if not (self.running and self.sim_var.get()):
            return
        client = self.virtual_bus.clients.get(bid)
        if client and client.pick_active:
            client.press_dec_cf()
            self.bin_widgets[bid]["ssd"].config(text=client.display_text)

    def _sim_ack(self, bid: str) -> None:
        self._cancel_timer(self._auto_confirm_timers, bid)
        if not (self.running and self.sim_var.get()):
            return
        client = self.virtual_bus.clients.get(bid)
        if client and client.pick_active:
            client.press_ack()
            self._refresh_lcd_monitor()

    def _sim_stock_update(self, bid: str) -> None:
        """Simulate Config Mode -> U-St (Update Stock to Server) from a bin node."""
        if not (self.running and self.sim_var.get()):
            return
        qty = simpledialog.askinteger(
            f"Bin {bid} — Update Stock (U-St)",
            f"Enter physical stock count reported by Bin {bid} (0-9999):",
            minvalue=0,
            maxvalue=9999,
            parent=self,
        )
        if qty is None:
            return
        client = self.virtual_bus.clients[bid]
        # Drive exact firmware Config Mode key sequence: MODE -> INC -> set qty -> ACK
        client.press_mode()
        client.press_inc()
        client.edit_stock_val = qty
        client.press_ack()
        self._refresh_lcd_monitor()

    def _on_virtual_uart_output(self, uart_text: str) -> None:
        """Parse virtual Server UART text through the exact same parser used for hardware."""
        for event in self.uart_parser.feed(uart_text):
            if not self._closing:
                self.after(0, lambda ev=event: self.handle_confirmation(ev))

    def serial_reader(self) -> None:
        while self.running and self.ser and self.ser.is_open and not self._closing:
            try:
                data = self.ser.read(self.ser.in_waiting or 1)
                if data:
                    for event in self.uart_parser.feed(data):
                        if not self._closing:
                            self.after(0, lambda ev=event: self.handle_confirmation(ev))
            except Exception:
                break

    def handle_confirmation(self, event: PickConfirmation) -> None:
        if self._closing:
            return

        node_str = event.node_id
        qty_str = f"{event.quantity:04d}"
        widgets = self._ensure_bin_card(node_str)

        was_picking = node_str in self.pending_orders
        req_qty = self.pending_orders.pop(node_str, None)
        req_str = f"{req_qty:04d}" if req_qty is not None else "--"

        widgets["picking"] = False
        widgets["state"].config(text="PICK CONFIRMED" if was_picking else "STOCK UPDATED", bg="#0275d8")
        widgets["ssd"].config(text="----")
        widgets["last"].config(text=f"Last Qty: {qty_str}")
        self._update_sim_card_buttons(node_str)

        if not self.sim_var.get():
            self.lcd_label.config(text=f"Pick Confirmed! \nBin:{node_str} Q:{qty_str} ")

        if was_picking:
            delta_note = (
                "Exact quantity picked"
                if req_qty == event.quantity
                else f"Adjusted from {req_str} to {qty_str} via INC/DEC"
            )
            self.log_event("PICK_CONFIRMED", node_str, req_str, qty_str, delta_note)
        else:
            self.log_event("STOCK_UPDATED", node_str, "--", qty_str, "Unsolicited U-St stock update from bin")

        self._cancel_timer(self._reset_timers, node_str)
        self._reset_timers[node_str] = self.after(2500, lambda b=node_str: self._reset_bin_card(b))

    def _reset_bin_card(self, bid: str) -> None:
        self._reset_timers.pop(bid, None)
        widgets = self.bin_widgets.get(bid)
        if widgets and not widgets["picking"]:
            widgets["state"].config(text="IDLE / READY", bg="#5cb85c")
            widgets["ssd"].config(text="----")
            widgets["led_canvas"].itemconfig(widgets["led_oval"], fill="#444444")

    def _update_sim_card_buttons(self, bid: str) -> None:
        widgets = self.bin_widgets[bid]
        sim_online = self.running and self.sim_var.get()
        picking = widgets["picking"]
        pick_state = tk.NORMAL if (sim_online and picking) else tk.DISABLED
        ust_state = tk.NORMAL if (sim_online and not picking) else tk.DISABLED

        widgets["btn_dec"].config(state=pick_state)
        widgets["btn_inc"].config(state=pick_state)
        widgets["btn_ack"].config(state=pick_state)
        widgets["btn_ust"].config(state=ust_state)

    def _refresh_lcd_monitor(self) -> None:
        srv = self.virtual_bus.server
        self.lcd_label.config(text=f"{srv.lcd_line1}\n{srv.lcd_line2}")

    def _schedule_led_blink(self) -> None:
        if self._closing:
            return
        self._blink_phase = not self._blink_phase
        for widgets in self.bin_widgets.values():
            if widgets["picking"]:
                color = "#ffc107" if self._blink_phase else "#5c4800"
            else:
                color = "#444444"
            widgets["led_canvas"].itemconfig(widgets["led_oval"], fill=color)
        self._blink_after_id = self.after(BLINK_INTERVAL_MS, self._schedule_led_blink)

    def _cancel_timer(self, timer_map: Dict[str, str], key: str) -> None:
        timer_id = timer_map.pop(key, None)
        if timer_id is not None:
            try:
                self.after_cancel(timer_id)
            except tk.TclError:
                pass

    # ------------------------------------------------------------------
    # Audit Logging & Shutdown
    # ------------------------------------------------------------------
    def log_event(self, event_type: str, node: str, req_qty: str, conf_qty: str, details: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.tree.insert("", 0, values=(timestamp, event_type, node, req_qty, conf_qty, details))

    def clear_log(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

    def export_csv(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV files", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["Timestamp", "Event", "Node_ID", "Requested_Qty", "Confirmed_Qty", "Details"])
                for row_id in self.tree.get_children():
                    writer.writerow(self.tree.item(row_id)["values"])
            messagebox.showinfo("Export Success", f"Audit log saved to:\n{path}")
        except Exception as exc:
            messagebox.showerror("Export Error", str(exc))

    def on_close(self) -> None:
        self._closing = True
        if self._blink_after_id is not None:
            try:
                self.after_cancel(self._blink_after_id)
            except tk.TclError:
                pass
        for timer_map in (self._reset_timers, self._auto_confirm_timers):
            for timer_id in list(timer_map.values()):
                try:
                    self.after_cancel(timer_id)
                except tk.TclError:
                    pass
            timer_map.clear()
        if self.running:
            self.running = False
            if self.ser and self.ser.is_open:
                try:
                    self.ser.close()
                except Exception:
                    pass
        self.destroy()


if __name__ == "__main__":
    app = PTLHostApp()
    app.mainloop()
