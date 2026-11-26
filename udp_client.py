"""Test listener: prints the floats sent by the GUI (actual, target per axis).

Usage: python udp_client.py [port]
"""
import socket
import struct
import sys

port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", port))
while True:
    data, _ = sock.recvfrom(1024)
    print(struct.unpack("<" + "f" * (len(data) // 4), data))
