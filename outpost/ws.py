"""A tiny WebSocket client: enough to ask Home Assistant questions, with no extra packages."""
import base64
import json
import os
import socket
import ssl
import struct
from urllib.parse import urlsplit

MAX_MESSAGE = 64 * 1024 * 1024


class WsError(Exception):
    pass


class WebSocket:
    def __init__(self, url, timeout=20):
        parts = urlsplit(url)
        secure = parts.scheme in ("https", "wss")
        port = parts.port or (443 if secure else 80)
        self.sock = socket.create_connection((parts.hostname, port), timeout)
        try:
            if secure:
                self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=parts.hostname)
            key = base64.b64encode(os.urandom(16)).decode()
            host = parts.netloc.rsplit("@", 1)[-1]
            self.sock.sendall((
                "GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (parts.path or "/", host, key)
            ).encode())
            self.buffer = b""
            while b"\r\n\r\n" not in self.buffer:
                chunk = self.sock.recv(4096)
                if not chunk or len(self.buffer) > 65536:
                    raise WsError("Home Assistant closed the connection")
                self.buffer += chunk
            head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
            if b" 101 " not in head.split(b"\r\n", 1)[0] + b" ":
                raise WsError("That address did not answer like Home Assistant")
        except BaseException:
            self.sock.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.sock.close()

    def _read(self, count):
        while len(self.buffer) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WsError("Home Assistant closed the connection")
            self.buffer += chunk
        out, self.buffer = self.buffer[:count], self.buffer[count:]
        return out

    def _send(self, opcode, payload):
        size = len(payload)
        if size < 126:
            head = struct.pack("!BB", 0x80 | opcode, 0x80 | size)
        elif size < 65536:
            head = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, size)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, size)
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send(self, message):
        self._send(1, json.dumps(message).encode("utf-8"))

    def receive(self):
        message = b""
        while True:
            first, second = self._read(2)
            size = second & 127
            if size == 126:
                size = struct.unpack("!H", self._read(2))[0]
            elif size == 127:
                size = struct.unpack("!Q", self._read(8))[0]
            if size + len(message) > MAX_MESSAGE:
                raise WsError("Reply too large")
            payload = self._read(size)
            opcode = first & 15
            if opcode == 8:
                raise WsError("Home Assistant closed the connection")
            if opcode == 9:
                self._send(10, payload)
            elif opcode in (0, 1, 2):
                message += payload
                if first & 0x80:
                    return json.loads(message.decode("utf-8"))
