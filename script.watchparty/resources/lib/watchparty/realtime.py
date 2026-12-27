"""One room's live channel: a small WebSocket client speaking Supabase Realtime (Phoenix v1), standard library only.
Messages from NuvioMedia/NuvioTVSmart js/core/network/realtimeClient.js (GPL-3.0)."""
from __future__ import annotations

import base64
import contextlib
import json
import os
import socket
import ssl
import struct
import threading
import time
from collections.abc import Callable
from typing import Any

from .api import HOST, KEY

RETRY, BEAT, STALE = 3, 15, 45          # s
TEXT, CLOSE, PING, PONG = 1, 8, 9, 10   # kinds of WebSocket frames


class Socket:
    def __init__(self, path: str) -> None:
        raw = socket.create_connection((HOST, 443), 15)
        try:
            self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=HOST)
        except Exception:
            raw.close()
            raise
        self.lock, self.buf = threading.Lock(), b""
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {HOST}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            while b"\r\n\r\n" not in self.buf:
                self.more()
            head, self.buf = self.buf.split(b"\r\n\r\n", 1)
            if b" 101 " not in head.split(b"\r\n")[0] + b" ":
                raise OSError("no live connection: " + head.split(b"\r\n")[0].decode("latin-1")[:60])
            self.sock.settimeout(STALE)            # heartbeats are answered every 15 s: silence means it's gone
        except Exception:
            self.close()
            raise

    def more(self) -> None:
        got = self.sock.recv(65536)
        if not got:
            raise OSError("closed")
        self.buf += got

    def take(self, n: int) -> bytes:
        while len(self.buf) < n:
            self.more()
        got, self.buf = self.buf[:n], self.buf[n:]
        return got

    def frame(self, op: int, data: bytes) -> None:
        n, mask = len(data), os.urandom(4)
        if n < 126:
            size = bytes([0x80 | n])
        elif n < 65536:
            size = b"\xfe" + struct.pack(">H", n)
        else:
            size = b"\xff" + struct.pack(">Q", n)
        with self.lock:
            self.sock.sendall(bytes([0x80 | op]) + size + mask + bytes(b ^ mask[i & 3] for i, b in enumerate(data)))

    def recv(self) -> str:
        """the next message, whole; pings are answered on the way"""
        text = b""
        while True:
            kind, size = self.take(2)
            n = size & 127
            if n == 126:
                n = struct.unpack(">H", self.take(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self.take(8))[0]
            if n > 4 << 20:
                raise OSError("message too long")
            data, op, last = self.take(n), kind & 15, kind & 128
            if op == CLOSE:
                raise OSError("closed by the server")
            if op == PING:
                self.frame(PONG, data)
            elif op in (0, TEXT, 2):
                text += data
                if last:
                    return text.decode("utf-8", "replace")

    def close(self) -> None:
        with contextlib.suppress(OSError):      # (it may be gone already)
            self.sock.shutdown(socket.SHUT_RDWR)
        with contextlib.suppress(OSError):
            self.sock.close()


def states(presence: dict[str, Any] | None) -> dict[str, Any]:
    """{member: what they said they're doing}"""
    out = {}
    for member, there in (presence or {}).items():
        metas = there.get("metas") if isinstance(there, dict) else None
        if metas:
            out[member] = {name: value for name, value in metas[0].items() if not name.startswith("phx_ref")}
    return out


class Channel(threading.Thread):
    """stays connected until close(); on_event(name, payload), on_presence(joins, leaves), on_link(connected)"""

    def __init__(self, party: str, member: str, token: Callable[[], str],
                 on_event: Callable[[str, dict[str, Any]], None],
                 on_presence: Callable[[dict[str, Any], dict[str, Any]], None], on_link: Callable[[bool], None],
                 log: Callable[[str], None]) -> None:
        super().__init__(daemon=True, name="watchparty-live")
        self.topic, self.member, self.token = f"realtime:watch-party:{party}", member, token
        self.on_event, self.on_presence, self.on_link, self.log = on_event, on_presence, on_link, log
        self.ws, self.joined, self.done, self.ref, self.join_ref = None, False, False, 0, None
        self.gone, self.beat, self.sent_token, self.reflock = threading.Event(), 0.0, None, threading.Lock()

    def push(self, event: str, payload: dict[str, Any], topic: str | None = None) -> None:
        ws = self.ws
        if not ws:
            raise OSError("not connected")
        with self.reflock:
            self.ref += 1
            ref = str(self.ref)
        if event == "phx_join":
            self.join_ref = ref
        message = {"topic": topic or self.topic, "event": event, "payload": payload, "ref": ref}
        if not topic:
            message["join_ref"] = self.join_ref
        ws.frame(TEXT, json.dumps(message).encode("utf-8"))

    def tell(self, event: str, payload: dict[str, Any]) -> bool:
        """to everyone in the room; False when there is no connection (run() makes a new one, and room.link() tells it all then)"""
        if not self.joined:
            return False
        try:
            self.push("broadcast", {"type": "broadcast", "event": event, "payload": payload})
        except OSError:
            return False
        return True

    def track(self, state: dict[str, Any]) -> None:
        if self.joined:
            with contextlib.suppress(OSError):          # (as in tell())
                self.push("presence", {"type": "presence", "event": "track", "payload": state})

    def keep_alive(self) -> None:
        """called often by the room; sends the heartbeat, and a renewed sign-in"""
        if self.joined and time.monotonic() - self.beat > BEAT:
            self.beat = time.monotonic()
            try:
                self.push("heartbeat", {}, "phoenix")
                token = self.token()
                if token != self.sent_token:
                    self.sent_token = token
                    self.push("access_token", {"access_token": token})
            except Exception as e:
                self.log(f"live channel: {type(e).__name__}")

    def run(self) -> None:
        while not self.done:
            try:
                self.listen()
            except Exception as e:
                if not self.done:
                    self.log(f"live channel lost ({type(e).__name__}: {str(e)[:80]})")
            if self.ws:
                self.ws.close()
            self.ws = None
            if self.joined:
                self.joined = False
                if not self.done:
                    self.on_link(False)
            self.gone.wait(RETRY)

    def listen(self) -> None:
        """one connection, from joining the room's channel to its end"""
        self.sent_token = self.token()
        self.ws = Socket(f"/realtime/v1/websocket?nuvio_realtime=1&apikey={KEY}&vsn=1.0.0")
        if self.done:
            return
        self.push("phx_join", {"config": {"broadcast": {"ack": False, "self": False},
                                          "presence": {"key": self.member, "enabled": True},
                                          "postgres_changes": [], "private": True}, "access_token": self.sent_token})
        while not self.done:
            self.message(json.loads(self.ws.recv()))

    def message(self, message: dict[str, Any]) -> None:
        if message.get("topic") != self.topic:
            return
        event, payload = message.get("event"), message.get("payload") or {}
        if event == "phx_reply":
            if message.get("ref") != self.join_ref:
                return
            if payload.get("status") != "ok":
                raise OSError("the room's channel refused")
            self.joined, self.beat = True, time.monotonic()
            self.on_link(True)
        elif event in ("phx_error", "phx_close"):
            if not message.get("join_ref") or message["join_ref"] == self.join_ref:
                raise OSError("channel closed")
        elif event == "broadcast":
            body = payload.get("payload")
            self.on_event(str(payload.get("event") or ""), body if isinstance(body, dict) else {})
        elif event == "presence_state":
            self.on_presence(states(payload), {})
        elif event == "presence_diff":
            self.on_presence(states(payload.get("joins")), states(payload.get("leaves")))

    def close(self) -> None:
        self.done = True
        self.gone.set()
        if self.joined:
            with contextlib.suppress(OSError):
                self.push("phx_leave", {})
        self.joined = False
        if self.ws:
            self.ws.close()
