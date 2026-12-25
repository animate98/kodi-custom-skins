"""One room's live channel: a small WebSocket client speaking Supabase Realtime (Phoenix v1), standard library only.
Messages from NuvioMedia/NuvioTVSmart js/core/network/realtimeClient.js (GPL-3.0)."""
import base64
import json
import os
import socket
import ssl
import struct
import threading
import time

from .api import HOST, KEY

RETRY, BEAT, STALE = 3, 15, 45


class Socket:
    def __init__(self, path):
        raw = socket.create_connection((HOST, 443), 15)
        try:
            self.s = ssl.create_default_context().wrap_socket(raw, server_hostname=HOST)
        except Exception:
            raw.close()
            raise
        self.lock, self.buf = threading.Lock(), b""
        try:
            key = base64.b64encode(os.urandom(16)).decode()
            self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: {HOST}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            while b"\r\n\r\n" not in self.buf:
                self.more()
            head, self.buf = self.buf.split(b"\r\n\r\n", 1)
            if b" 101 " not in head.split(b"\r\n")[0] + b" ":
                raise OSError("no live connection: " + head.split(b"\r\n")[0].decode("latin-1")[:60])
            self.s.settimeout(STALE)            # heartbeats are answered every 15 s: silence means it's gone
        except Exception:
            self.close()
            raise

    def more(self):
        got = self.s.recv(65536)
        if not got:
            raise OSError("closed")
        self.buf += got

    def take(self, n):
        while len(self.buf) < n:
            self.more()
        got, self.buf = self.buf[:n], self.buf[n:]
        return got

    def frame(self, op, data):
        n, mask = len(data), os.urandom(4)
        size = (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n))
        with self.lock:
            self.s.sendall(bytes([0x80 | op]) + size + mask + bytes(b ^ mask[i & 3] for i, b in enumerate(data)))

    def recv(self):
        text = b""
        while True:
            a, b = self.take(2)
            n = b & 127
            if n == 126:
                n = struct.unpack(">H", self.take(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self.take(8))[0]
            if n > 4 << 20:
                raise OSError("message too long")
            data, op = self.take(n), a & 15
            if op == 8:
                raise OSError("closed by the server")
            if op == 9:
                self.frame(10, data)
            elif op in (0, 1, 2):
                text += data
                if a & 128:
                    return text.decode("utf-8", "replace")

    def close(self):
        for shut in (lambda: self.s.shutdown(socket.SHUT_RDWR), self.s.close):
            try:
                shut()
            except OSError:
                pass


def states(p):
    out = {}
    for key, v in (p or {}).items():
        metas = (v or {}).get("metas") if isinstance(v, dict) else None
        if metas:
            out[key] = {k: x for k, x in metas[0].items() if not k.startswith("phx_ref")}
    return out


class Channel(threading.Thread):
    """stays connected until close(); on_event(name, payload), on_presence(joins, leaves), on_link(connected)"""

    def __init__(self, party, member, token, on_event, on_presence, on_link, log):
        threading.Thread.__init__(self, daemon=True, name="watchparty-live")
        self.topic, self.member, self.token = f"realtime:watch-party:{party}", member, token
        self.on_event, self.on_presence, self.on_link, self.log = on_event, on_presence, on_link, log
        self.ws, self.joined, self.done, self.ref, self.join_ref = None, False, False, 0, None
        self.gone, self.beat, self.sent_token, self.reflock = threading.Event(), 0.0, None, threading.Lock()

    def push(self, event, payload, topic=None):
        ws = self.ws
        if not ws:
            raise OSError("not connected")
        with self.reflock:
            self.ref += 1
            ref = str(self.ref)
        if event == "phx_join":
            self.join_ref = ref
        m = {"topic": topic or self.topic, "event": event, "payload": payload, "ref": ref}
        if not topic:
            m["join_ref"] = self.join_ref
        ws.frame(1, json.dumps(m).encode("utf-8"))

    def tell(self, event, payload):
        if self.joined:
            try:
                self.push("broadcast", {"type": "broadcast", "event": event, "payload": payload})
                return True
            except OSError:
                pass
        return False

    def track(self, state):
        if self.joined:
            try:
                self.push("presence", {"type": "presence", "event": "track", "payload": state})
            except OSError:
                pass

    def keep_alive(self):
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

    def run(self):
        while not self.done:
            try:
                self.sent_token = self.token()
                self.ws = Socket(f"/realtime/v1/websocket?nuvio_realtime=1&apikey={KEY}&vsn=1.0.0")
                if self.done:
                    break
                self.push("phx_join", {"config": {"broadcast": {"ack": False, "self": False},
                                                  "presence": {"key": self.member, "enabled": True},
                                                  "postgres_changes": [], "private": True}, "access_token": self.sent_token})
                while not self.done:
                    self.message(json.loads(self.ws.recv()))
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
        if self.ws:
            self.ws.close()

    def message(self, m):
        event, p = m.get("event"), m.get("payload") or {}
        if m.get("topic") != self.topic:
            return
        if event == "phx_reply":
            if m.get("ref") == self.join_ref:
                if p.get("status") != "ok":
                    raise OSError("the room's channel refused")
                self.joined, self.beat = True, time.monotonic()
                self.on_link(True)
        elif event in ("phx_error", "phx_close"):
            if not m.get("join_ref") or m["join_ref"] == self.join_ref:
                raise OSError("channel closed")
        elif event == "broadcast":
            body = p.get("payload")
            self.on_event(str(p.get("event") or ""), body if isinstance(body, dict) else {})
        elif event == "presence_state":
            self.on_presence(states(p), {})
        elif event == "presence_diff":
            self.on_presence(states(p.get("joins")), states(p.get("leaves")))

    def close(self):
        self.done = True
        self.gone.set()
        if self.joined:
            try:
                self.push("phx_leave", {})
            except OSError:
                pass
        self.joined = False
        if self.ws:
            self.ws.close()
