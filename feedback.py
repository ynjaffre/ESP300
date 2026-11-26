"""UDP sender for Dewetron OXYGEN: little-endian float32 values."""
import socket
import struct


class UdpSender:
    def __init__(self, ip="127.0.0.1", port=5000):
        self.addr = (ip, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, values):
        pack4oxygen = struct.pack("<" + "f" * len(values), *values)
        self.sock.sendto(pack4oxygen, self.addr)

    def stop(self):
        self.sock.close()
