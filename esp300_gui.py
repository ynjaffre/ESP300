"""Tkinter interface to drive a Newport ESP300 and stream feedback over UDP."""
import json
import os
import socket
import struct
import tkinter as tk
from tkinter import messagebox, ttk

from esp300 import BAUDRATE, ESP300, PORT

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
DEFAULT_CONFIG = {
    "axis_names": ["X", "Y", "Z"],
    "udp_ip": "127.0.0.1",
    "udp_port": 5000,
    "period_ms": 500,
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


class AxisFrame(ttk.LabelFrame):
    def __init__(self, master, app, axis, name):
        super().__init__(master, text=f"Axis {axis}")
        self.app = app
        self.axis = axis
        self.name = tk.StringVar(value=name)
        self.enabled = tk.BooleanVar(value=True)
        self.pos = tk.StringVar(value="---")
        self.target = tk.StringVar(value="0")
        self.vel = tk.StringVar(value="1")

        ttk.Label(self, text="Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.name, width=12).grid(row=0, column=1)
        ttk.Checkbutton(self, text="Enabled", variable=self.enabled).grid(row=0, column=2)
        ttk.Label(self, text="Position (mm)").grid(row=0, column=3)
        ttk.Label(self, textvariable=self.pos, width=12, relief="sunken").grid(row=0, column=4)

        ttk.Label(self, text="Value (mm)").grid(row=1, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.target, width=12).grid(row=1, column=1)
        ttk.Button(self, text="Move abs", command=lambda: self.cmd("move_abs", self.target)).grid(row=1, column=2)
        ttk.Button(self, text="Move rel", command=lambda: self.cmd("move_rel", self.target)).grid(row=1, column=3)
        ttk.Button(self, text="Home", command=lambda: self.cmd("home")).grid(row=1, column=4)

        ttk.Label(self, text="Velocity (mm/s)").grid(row=2, column=0, sticky="w")
        ttk.Entry(self, textvariable=self.vel, width=12).grid(row=2, column=1)
        ttk.Button(self, text="Set vel", command=lambda: self.cmd("set_velocity", self.vel)).grid(row=2, column=2)
        ttk.Button(self, text="Motor ON", command=lambda: self.cmd("motor_on")).grid(row=2, column=3)
        ttk.Button(self, text="Motor OFF", command=lambda: self.cmd("motor_off")).grid(row=2, column=4)
        ttk.Button(self, text="STOP", command=lambda: self.cmd("stop")).grid(row=1, column=5, rowspan=2, sticky="ns")

        for child in self.winfo_children():
            child.grid_configure(padx=3, pady=2)

    def cmd(self, method, var=None):
        if not self.app.dev:
            messagebox.showwarning("ESP300", "Not connected")
            return
        try:
            if method in ("move_abs", "move_rel", "set_velocity", "home", "motor_on"):
                self.app.dev.require_mm(self.axis)
            args = [self.axis]
            if var is not None:
                args.append(float(var.get()))
            getattr(self.app.dev, method)(*args)
        except Exception as e:
            messagebox.showerror("ESP300", str(e))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ESP300 control")
        self.cfg = load_config()
        self.dev = None
        self.server = None

        # serial connection
        top = ttk.LabelFrame(self, text="Serial")
        top.pack(fill="x", padx=5, pady=5)
        self.port = tk.StringVar(value=PORT)
        self.baud = tk.StringVar(value=str(BAUDRATE))
        ttk.Label(top, text="Port").pack(side="left")
        ttk.Entry(top, textvariable=self.port, width=8).pack(side="left")
        ttk.Label(top, text="Baud").pack(side="left")
        ttk.Entry(top, textvariable=self.baud, width=8).pack(side="left")
        self.btn_connect = ttk.Button(top, text="Connect", command=self.toggle_connect)
        self.btn_connect.pack(side="left", padx=5)
        ttk.Button(top, text="STOP ALL", command=self.stop_all).pack(side="left")
        self.status = tk.StringVar(value="Disconnected")
        ttk.Label(top, textvariable=self.status).pack(side="left", padx=10)

        # axes
        self.axes = []
        for i, name in enumerate(self.cfg["axis_names"][:3]):
            f = AxisFrame(self, self, i + 1, name)
            f.pack(fill="x", padx=5, pady=3)
            self.axes.append(f)

        # udp feedback
        bot = ttk.LabelFrame(self, text="UDP feedback (actual, target) per axis")
        bot.pack(fill="x", padx=5, pady=5)
        self.host = tk.StringVar(value=self.cfg["udp_ip"])
        self.udp_port = tk.StringVar(value=str(self.cfg["udp_port"]))
        self.period = tk.StringVar(value=str(self.cfg["period_ms"]))
        ttk.Label(bot, text="IP").pack(side="left")
        ttk.Entry(bot, textvariable=self.host, width=14).pack(side="left")
        ttk.Label(bot, text="Port").pack(side="left")
        ttk.Entry(bot, textvariable=self.udp_port, width=6).pack(side="left")
        ttk.Label(bot, text="Period (ms)").pack(side="left")
        ttk.Entry(bot, textvariable=self.period, width=6).pack(side="left")
        self.btn_udp = ttk.Button(bot, text="Start", command=self.toggle_udp)
        self.btn_udp.pack(side="left", padx=5)
        self.udp_status = tk.StringVar(value="Stopped")
        ttk.Label(bot, textvariable=self.udp_status).pack(side="left")

        ttk.Button(self, text="Save settings", command=self.save_config).pack(pady=5)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(500, self.poll)

    # --- serial ----------------------------------------------------------
    def toggle_connect(self):
        if self.dev:
            self.dev.close()
            self.dev = None
            self.btn_connect.config(text="Connect")
            self.status.set("Disconnected")
            return
        try:
            self.dev = ESP300(self.port.get(), int(self.baud.get()))
            self.status.set("Connected - " + (self.dev.version() or "no answer"))
            self.btn_connect.config(text="Disconnect")
        except Exception as e:
            self.dev = None
            messagebox.showerror("ESP300", str(e))

    def stop_all(self):
        if self.dev:
            self.dev.stop_all()

    # --- udp -------------------------------------------------------------
    def toggle_udp(self):
        if self.server:
            self.server.close()
            self.server = None
            self.btn_udp.config(text="Start")
            self.udp_status.set("Stopped")
            return
        try:
            self.udp_addr = (self.host.get(), int(self.udp_port.get()))
            self.server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.btn_udp.config(text="Stop")
            self.udp_status.set(f"Sending to {self.host.get()}:{self.udp_port.get()}")
        except Exception as e:
            self.server = None
            messagebox.showerror("UDP", str(e))

    # --- periodic read + feedback ---------------------------------------
    def poll(self):
        values = []
        read_failed = False
        for ax in self.axes:
            if not (self.dev and ax.enabled.get()):
                continue
            try:
                self.dev.require_mm(ax.axis)
                actual_pos = self.dev.position(ax.axis)
                target_pos = self.dev.target_position(ax.axis)
                ax.pos.set(f"{actual_pos:.4f}")
                values += [actual_pos, target_pos]
            except Exception:
                ax.pos.set("error")
                read_failed = True

        if self.server and values and not read_failed:
            self.server.sendto(struct.pack("<" + "f" * len(values), *values), self.udp_addr)

        try:
            period = max(50, int(self.period.get()))
        except ValueError:
            period = 500
        self.after(period, self.poll)

    # --- config ----------------------------------------------------------
    def save_config(self):
        self.cfg.update({
            "axis_names": [ax.name.get() for ax in self.axes],
            "udp_ip": self.host.get(),
            "udp_port": int(self.udp_port.get()),
            "period_ms": int(self.period.get()),
        })
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.cfg, f, indent=2)

    def on_close(self):
        if self.server:
            self.server.close()
        if self.dev:
            self.dev.close()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
