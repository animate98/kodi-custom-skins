"""One watch party room: who is in it, what it plays and where, and the messages that keep everyone together.
Follows NuvioMedia/NuvioTVSmart js/core/party/partyRepository.js (GPL-3.0). No Kodi in here (tested without it)."""
import queue
import threading
import time

from . import rules
from .api import ApiError
from .realtime import Channel

ALIVE, KEEP, CLOCKS = 120, 1.5, 4
ERRORS = {"party_not_found": "notfound", "party_full": "full", "removed": "removed", "not_member": "removed", "party_ended": "ended",
          "rate_limited": "wait", "unavailable": "unavailable"}


def problem(e):
    """an ApiError or the server's word, as one of ours"""
    if isinstance(e, ApiError):
        return "signin" if e.status == 401 else "wait" if e.status == 429 else "network"
    return ERRORS.get(e, "network")


class Room:
    """listener: changed(), notice(name, what, position_ms), over(reason), media_changed(media)"""

    def __init__(self, session, snapshot, sent, listener, log=print):
        self.session, self.listener, self.log = session, listener, log
        info = snapshot["party"]
        self.id, self.code, self.me = info["id"], info["code"], snapshot["member_id"]
        self.host, self.host_only = info.get("host_member_id"), bool(info.get("host_only"))
        self.seats, self.media, self.key = info.get("max_members") or 0, info["media"], rules.media_key(info["media"])
        self.members, self.presence = snapshot.get("members") or [], {}
        self.play, self.connected, self.over = None, False, False
        self.lock, self.work = threading.RLock(), queue.Queue()
        self.best, self.anchor, self.clocks, self.clock_at = 9e9, None, 0, 0.0
        if snapshot.get("server_time_ms"):
            self.sample(snapshot["server_time_ms"], sent)
        self.wait = rules.Waiting()
        self.alive, self.keep_at, self.kept, self.beat, self.busy = time.monotonic(), 0.0, None, 0.0, False
        self.mine = {"member_id": self.me, "status": "browsing"}
        self.accept(rules.playback(info.get("playback")))
        self.channel = Channel(self.id, self.me, session.token, self.event, self.present, self.link, log)

    def start(self):
        self.channel.start()
        threading.Thread(target=self.worker, daemon=True, name="watchparty-calls").start()
        return self

    # ---- the server's clock
    def sample(self, server, sent):
        now = time.monotonic()
        trip = (now - sent) * 1000
        if trip <= self.best:
            self.best, self.anchor = trip, (server + trip / 2, now)

    def now(self, mark=None):
        if not self.anchor:
            return time.time() * 1000
        return self.anchor[0] + ((time.monotonic() if mark is None else mark) - self.anchor[1]) * 1000

    def expected(self, mark=None):
        return rules.expected(self.play, self.now(mark))

    # ---- facts
    @property
    def is_host(self):
        return self.host == self.me

    @property
    def can_control(self):
        return self.is_host or not self.host_only

    def member(self, who):
        return next((m for m in self.members if m.get("id") == who), None)

    def name(self, who):
        return (self.member(who) or {}).get("display_name") or ""

    def status(self, who):
        if who == self.me:
            return self.mine
        return self.presence.get(who)

    # ---- calls to the server, one after another, never on the thread that watches the player
    def worker(self):
        while True:
            job = self.work.get()
            if job is None:
                return
            try:
                job()
            except ApiError as e:
                self.log(f"room: {e}")
            except Exception as e:
                self.log(f"room: {type(e).__name__} {str(e)[:120]}")

    def call(self, name, then=None, **params):
        def job():
            snap = self.session.party(name, self.id, **params) or {}
            if not self.over:
                self.snapshot(snap)
                if then:
                    then()
        self.work.put(job)

    def snapshot(self, s):
        if s.get("error"):
            if s["error"] == "not_member":
                return self.rejoin()
            if s["error"] == "party_ended":
                self.finish("ended")
            return self.log(f"room: the server says {s['error']}")
        info = s.get("party")
        if not info:
            return
        with self.lock:
            self.members, self.host = s.get("members") or [], info.get("host_member_id")
            self.host_only, self.seats = bool(info.get("host_only")), info.get("max_members") or self.seats
            ids = {m["id"] for m in self.members}
            self.presence = {k: v for k, v in self.presence.items() if k in ids}
        if rules.media_key(info["media"]) != self.key:
            self.set_media(info["media"], rules.playback(info.get("playback")))
        else:
            self.accept(rules.playback(info.get("playback")))
        self.listener.changed()

    def rejoin(self):
        """the server forgot us (a long break): back in with the same code, once"""
        s = self.session.join(self.code) or {}
        if s.get("error") or not s.get("party") or s.get("member_id") != self.me:
            return self.finish("removed" if s.get("error") == "removed" else "ended")
        self.snapshot(s)

    # ---- the live channel
    def link(self, on):
        with self.lock:
            self.connected = on
            if not on:
                self.presence = {}
        self.log("room: connected" if on else "room: connection lost")
        if on:
            self.channel.track(self.mine)
            self.channel.tell("status", self.mine)
            if self.play:
                self.channel.tell("state", self.play)
            self.channel.tell("state_request", {"member_id": self.me})
        self.listener.changed()

    def present(self, joins, leaves):
        left = [k for k in leaves if k != self.me and k not in joins]
        with self.lock:
            for k in left:
                self.presence.pop(k, None)
            for k, v in joins.items():
                if k != self.me and k not in self.presence:
                    self.presence[k] = {**v, "member_id": k, "status": v.get("status") or "browsing"}
                    self.wait.status(k, self.presence[k]["status"])
        if left:
            self.channel.tell("state_request", {"member_id": self.me})
        self.listener.changed()

    def event(self, name, p):
        who = p.get("member_id")
        if name == "state":
            self.accept(rules.playback(p))
        elif name == "state_request":
            if who != self.me:
                self.channel.tell("status", self.mine)
                if self.play:
                    self.channel.tell("state", self.play)
        elif name == "status":
            if who and who != self.me:
                with self.lock:
                    self.presence[who] = {**p, "status": p.get("status") or "browsing"}
                    self.wait.status(who, self.presence[who]["status"])
                self.listener.changed()
        elif name == "control":
            if isinstance(p.get("host_only"), bool) and p["host_only"] != self.host_only:
                self.host_only = p["host_only"]
                if not self.is_host:
                    self.listener.notice(self.name(self.host), "hostonly" if self.host_only else "shared", 0)
                self.listener.changed()
        elif name == "member_joined":
            self.wait.joined[who] = time.monotonic()
            self.call("heartbeat", then=lambda: who != self.me and self.name(who) and self.listener.notice(self.name(who), "joined", 0))
        elif name == "member_left":
            self.left(who, p.get("reason"), p.get("host_member_id"))
        elif name == "ended":
            self.finish("ended")
        elif name == "media" and isinstance(p.get("media"), dict):
            self.set_media(p["media"], rules.playback(p.get("playback")))

    def left(self, who, reason, host):
        if who == self.me:
            if reason == "removed":
                self.finish("removed")
            else:
                self.work.put(self.rejoin)
            return
        name = self.name(who)
        with self.lock:
            self.members = [m for m in self.members if m.get("id") != who]
            self.presence.pop(who, None)
            self.wait.forget(who)
            self.host = host or self.host
        if name:
            self.listener.notice(name, "left", 0)
        self.listener.changed()

    # ---- what plays
    def set_media(self, media, play):
        key = rules.media_key(media)
        with self.lock:
            changed = key != self.key
            self.media, self.key = media, key
            if changed:
                self.play = None
                self.wait.fresh()
        self.accept(play)
        if changed:
            self.listener.media_changed(media)
        self.listener.changed()

    def accept(self, new):
        with self.lock:
            if not new or (new["media_key"] and new["media_key"] != self.key):
                return
            if self.host_only and new["member_id"] != self.host:
                return
            old = self.play
            if not rules.newer(new, old):
                return
            self.wait.accepted(old, new, self.presence, self.key)
            self.play = new
        self.held(old, new)
        what = rules.action(old, new)
        if new["member_id"] != self.me and what and self.name(new["member_id"]):
            self.listener.notice(self.name(new["member_id"]), what, new["position_ms"])

    def publish(self, paused, position, waiting=False, rate=1):
        """this box moved the room"""
        with self.lock:
            if not self.can_control or self.over:
                return False
            old = self.play
            new = {"seq": (old or {"seq": 0})["seq"] + 1, "member_id": self.me, "paused": bool(paused), "position_ms": max(0, int(position)),
                   "rate": rate, "at": int(self.now()), "media_key": self.key, "waiting": waiting}
            self.wait.accepted(old, new, self.presence, self.key)
            self.play = new
            self.keep_at = time.monotonic() + KEEP
        self.channel.tell("state", new)
        self.held(old, new)
        return True

    def held(self, old, new):
        """paused for someone who's loading: say for whom"""
        if new["waiting"] and not (old and old["waiting"]):
            who = [self.name(m) for m in self.wait.waiting({**self.presence, self.me: self.mine}, self.key, None) if m != self.me]
            if who and who[0]:
                self.listener.notice(who[0], "waiting", 0)

    def change_media(self, media, position=0, paused=False):
        """the host goes on to another title: the server tells the others"""
        if not self.is_host:
            return
        with self.lock:
            if rules.media_key(media) == self.key:
                return
            seq = (self.play or {"seq": 0})["seq"] + 1
            self.media, self.key = media, rules.media_key(media)
            self.wait.fresh()
            self.play = {"seq": seq, "member_id": self.me, "paused": paused, "position_ms": max(0, int(position)), "rate": 1,
                         "at": int(self.now()), "media_key": self.key, "waiting": False}
            self.keep_at = 0
            play = self.play
        self.call("update", p_media=media, p_playback=play)
        self.listener.changed()

    def report(self, status, behind=None):
        """what this box is doing: browsing, loading, buffering, ready or behind"""
        mine = {"member_id": self.me, "status": status}
        if status != "browsing":
            mine["media_key"] = self.key
        if behind:
            mine["behind_ms"] = max(5000, int((behind + 2500) // 5000 * 5000))
        if mine != self.mine:
            self.mine = mine
            self.wait.status(self.me, status, me=True)
            self.channel.tell("status", mine)
            self.listener.changed()

    def tick(self):
        """a few times a second, from the thread that watches the player; never waits for the network's answer"""
        if self.over:
            return
        t = time.monotonic()
        self.channel.keep_alive()
        if self.clocks < CLOCKS and t - self.clock_at > 0.4 and not self.busy:
            self.clock_at, self.busy = t, True

            def ask():
                try:
                    sent = time.monotonic()
                    self.sample(self.session.clock(), sent)
                finally:
                    self.clocks, self.busy = self.clocks + 1, False
            self.work.put(ask)
        if t - self.alive > ALIVE:
            self.alive = t
            self.call("heartbeat")
        if self.keep_at and t > self.keep_at:
            self.keep_at = 0.0
            self.call("update", p_playback=self.play)
        if t - self.beat > 0.5:
            self.beat = t
            self.hold()

    def hold(self):
        """pause everyone while a member loads (only the member who looks after it: the host, when online)"""
        play = self.play
        if not self.connected or not play or not self.can_control:
            return
        presence = {**self.presence, self.me: self.mine}
        if rules.coordinator(self.me, self.host, self.host_only, self.members, self.presence) != self.me:
            self.wait.since = None
            return
        do = self.wait.decide(play, presence, self.key, self.me)
        if do == "pause":
            self.publish(True, self.expected(), waiting=True, rate=play["rate"])
        elif do == "resume":
            self.publish(False, play["position_ms"], rate=play["rate"])

    # ---- the way out
    def finish(self, reason):
        if self.over:
            return
        self.over = True
        self.channel.close()
        self.work.put(None)
        self.listener.over(reason)

    def leave(self, end=False):
        """out of the room; the server hears it in the background"""
        if self.over:
            return
        self.over = True
        self.channel.close()
        self.work.put(lambda: self.session.party("end" if end else "leave", self.id))
        self.work.put(None)
        self.listener.over("")
