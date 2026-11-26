"""Tiny TCP server pushing JSON lines to every connected client."""
import json
import socket
import threading


class FeedbackServer:
    def __init__(self, host="127.0.0.1", port=5000):
        self.host = host
        self.port = port
        self.clients = []
        self.lock = threading.Lock()
        self.sock = None
        self.running = False

    def start(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((self.host, self.port))
        self.sock.listen(5)
        self.running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self):
        while self.running:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                break
            with self.lock:
                self.clients.append(conn)

    def send(self, data):
        line = (json.dumps(data) + "\n").encode("utf-8")
        with self.lock:
            for c in self.clients[:]:
                try:
                    c.sendall(line)
                except OSError:
                    self.clients.remove(c)
                    c.close()

    def client_count(self):
        with self.lock:
            return len(self.clients)

    def stop(self):
        self.running = False
        if self.sock:
            self.sock.close()
        with self.lock:
            for c in self.clients:
                c.close()
            self.clients.clear()
