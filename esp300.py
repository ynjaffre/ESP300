"""Minimal Newport ESP300 driver using plain pyserial."""
import threading

import serial

PORT = "COM14"
BAUDRATE = 19200


class ESP300:
    def __init__(self, port=PORT, baudrate=BAUDRATE, timeout=1.0):
        # ESP300 RS-232: 8 data bits, no parity, 1 stop bit, RTS/CTS handshake
        self.ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=timeout,
            rtscts=True,
        )
        self.lock = threading.Lock()
        self.synchronized = True

    def close(self):
        if self.ser.is_open:
            self.ser.close()

    # --- low level -------------------------------------------------------
    def write(self, cmd):
        with self.lock:
            self.ser.write((cmd + "\r").encode("ascii"))

    def query(self, cmd):
        with self.lock:
            if not self.synchronized:
                raise ValueError("Serial response timed out; disconnect and reconnect.")
            try:
                self.ser.reset_input_buffer()
                self.ser.write((cmd + "\r").encode("ascii"))
                response = self.ser.readline().decode("ascii", errors="ignore").strip()
            except (serial.SerialException, OSError):
                self.synchronized = False
                raise
            if not response:
                self.synchronized = False
            return response

    # --- commands --------------------------------------------------------
    def version(self):
        return self.query("VE?")

    def error(self):
        return self.query("TB?")

    def require_mm(self, axis):
        response = self.query(f"{axis}SN?")
        try:
            is_mm = int(response) == 2
        except ValueError:
            is_mm = False
        if not is_mm:
            raise ValueError(f"Axis {axis}: SN?={response!r}; millimeters required.")

    def motor_on(self, axis):
        self.write(f"{axis}MO")

    def motor_off(self, axis):
        self.write(f"{axis}MF")

    def home(self, axis):
        self.write(f"{axis}OR")

    def move_abs(self, axis, pos):
        self.write(f"{axis}PA{pos}")

    def move_rel(self, axis, step):
        self.write(f"{axis}PR{step}")

    def set_velocity(self, axis, vel):
        self.write(f"{axis}VA{vel}")

    def stop(self, axis):
        self.write(f"{axis}ST")

    def stop_all(self):
        self.write("ST")

    def position(self, axis):
        return float(self.query(f"{axis}TP"))

    def target_position(self, axis):
        return float(self.query(f"{axis}DP?"))

    def is_moving(self, axis):
        # MD? returns 1 when motion is done, 0 while moving
        return self.query(f"{axis}MD?") == "0"
