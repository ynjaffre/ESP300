"""Example client: prints the feedback sent by the GUI.

Usage: python tcp_client.py [host] [port]
"""
import json
import socket
import sys

host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
port = int(sys.argv[2]) if len(sys.argv) > 2 else 5000

with socket.create_connection((host, port)) as s:
    for line in s.makefile("r", encoding="utf-8"):
        data = json.loads(line)
        print(data["time"], " | ".join(
            f"{a['name']}: {a['position']}" + (" (moving)" if a["moving"] else "")
            for a in data["axes"]))
