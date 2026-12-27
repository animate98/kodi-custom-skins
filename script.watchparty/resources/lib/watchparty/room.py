"""One watch party room: who is in it, what it plays and where, and the messages that keep everyone together.
Follows NuvioMedia/NuvioTVSmart js/core/party/partyRepository.js (GPL-3.0). No Kodi in here (tested without it)."""
from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from . import rules
from .api import ApiError, Session
from .realtime import Channel

ALIVE = 120                 # s between two signs of life to the server
KEEP = 1.5                  # s after a change here before the server keeps it
CLOCKS = 4                  # how often the server's clock is asked
ERRORS = {"party_not_found": "notfound", "party_full": "full", "removed": "removed", "not_member": "removed", "party_ended": "ended",
          "rate_limited": "wait", "unavailable": "unavailable"}


def problem(error: str | ApiError) -> str:
    """an ApiError or the server's word, as one of ours"""
    if isinstance(error, ApiError):
        return {401: "signin", 429: "wait"}.get(error.status, "network")
    return ERRORS.get(error, "network")


class Room:
    """listener: changed(), notice(name, what, position_ms), over(reason), media_changed(media)"""

    def __init__(self, session: Session, snapshot: dict[str, Any], sent: float, listener: Any,
                 log: Callable[[str], None] = print) -> None:
        """snapshot: the server's answer to create or join, asked for at sent"""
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

    def start(self) -> Room:
        self.channel.start()
        threading.Thread(target=self.worker, daemon=True, name="watchparty-calls").start()
        return self

    # ---- the server's clock
    def sample(self, server: float, sent: float) -> None:
        now = time.monotonic()
        trip = (now - sent) * 1000
        if trip <= self.best:
            self.best, self.anchor = trip, (server + trip / 2, now)

    def now(self, mark: float | None = None) -> float:
        if not self.anchor:
            return time.time() * 1000
        return self.anchor[0] + ((time.monotonic() if mark is None else mark) - self.anchor[1]) * 1000

    def expected(self, mark: float | None = None) -> float:
        return rules.expected(self.play, self.now(mark))

    # ---- facts
    @property
    def is_host(self) -> bool:
        return self.host == self.me

    @property
    def can_control(self) -> bool:
        return self.is_host or not self.host_only

    def member(self, who: str) -> dict[str, str] | None:
        return next((m for m in self.members if m.get("id") == who), None)

    def name(self, who: str) -> str:
        return (self.member(who) or {}).get("display_name") or ""

    def status(self, who: str | None) -> dict[str, Any] | None:
        if who == self.me:
            return self.mine
        return self.presence.get(who)

    # ---- calls to the server, one after another, never on the thread that watches the player
    def worker(self) -> None:
        while True:
            job = self.work.get()
            if job is None:
                return
            try:
                job()
            except ApiError as e:
                self.log(f"room: {e}")
            except Exception as e:                      # (one bad answer must not end the calls)
                self.log(f"room: {type(e).__name__} {str(e)[:120]}")

    def call(self, name: str, then: Callable | None = None, **params: dict[str, Any] | None) -> None:
        def job() -> None:
            answer = self.session.party(name, self.id, **params) or {}
            if not self.over:
                self.snapshot(answer)
                if then:
                    then()
        self.work.put(job)

    def snapshot(self, answer: dict[str, Any]) -> None:
        """the room as the server has it"""
        error, info = answer.get("error"), answer.get("party")
        if error == "not_member":
            self.rejoin()
            return
        if error:
            if error == "party_ended":
                self.finish("ended")
            self.log(f"room: the server says {error}")
            return
        if not info:
            return
        with self.lock:
            self.members, self.host = answer.get("members") or [], info.get("host_member_id")
            self.host_only, self.seats = bool(info.get("host_only")), info.get("max_members") or self.seats
            ids = {m["id"] for m in self.members}
            self.presence = {k: v for k, v in self.presence.items() if k in ids}
        if rules.media_key(info["media"]) != self.key:
            self.set_media(info["media"], rules.playback(info.get("playback")))
        else:
            self.accept(rules.playback(info.get("playback")))
        self.listener.changed()

    def rejoin(self) -> None:
        """the server forgot us (a long break): back in with the same code, once"""
        answer = self.session.join(self.code) or {}
        if answer.get("error") or not answer.get("party") or answer.get("member_id") != self.me:
            self.finish("removed" if answer.get("error") == "removed" else "ended")
            return
        self.snapshot(answer)

    # ---- the live channel
    def tell_all(self) -> None:
        self.channel.tell("status", self.mine)
        if self.play:
            self.channel.tell("state", self.play)

    def link(self, on: bool) -> None:
        with self.lock:
            self.connected = on
            if not on:
                self.presence = {}
        self.log("room: connected" if on else "room: connection lost")
        if on:
            self.channel.track(self.mine)
            self.tell_all()
            self.channel.tell("state_request", {"member_id": self.me})
        self.listener.changed()

    def present(self, joins: dict[str, dict[str, str | None]], leaves: dict[str, Any]) -> None:
        left = [who for who in leaves if who != self.me and who not in joins]
        with self.lock:
            for who in left:
                self.presence.pop(who, None)
            for who, doing in joins.items():
                if who != self.me and who not in self.presence:
                    self.heard(who, {**doing, "member_id": who})
        if left:
            self.channel.tell("state_request", {"member_id": self.me})
        self.listener.changed()

    def heard(self, who: str, doing: dict[str, str | None]) -> None:
        """what a member is doing (call it with the lock)"""
        self.presence[who] = {**doing, "status": doing.get("status") or "browsing"}
        self.wait.status(who, self.presence[who]["status"])

    def event(self, name: str, message: dict[str, Any]) -> None:
        """a message on the channel"""
        handle = {"state": self.on_state, "state_request": self.on_state_request, "status": self.on_status,
                  "control": self.on_control, "member_joined": self.on_joined, "member_left": self.on_left,
                  "ended": self.on_ended, "media": self.on_media}.get(name)
        if handle:
            handle(message)

    def on_state(self, message: dict[str, Any]) -> None:
        self.accept(rules.playback(message))

    def on_state_request(self, message: dict[str, str]) -> None:
        if message.get("member_id") != self.me:
            self.tell_all()

    def on_status(self, message: dict[str, str | None]) -> None:
        who = message.get("member_id")
        if who and who != self.me:
            with self.lock:
                self.heard(who, message)
            self.listener.changed()

    def on_control(self, message: dict[str, bool | None]) -> None:
        host_only = message.get("host_only")
        if not isinstance(host_only, bool) or host_only == self.host_only:
            return
        self.host_only = host_only
        if not self.is_host:
            self.listener.notice(self.name(self.host), "hostonly" if host_only else "shared", 0)
        self.listener.changed()

    def on_joined(self, message: dict[str, str]) -> None:
        who = message.get("member_id")
        self.wait.joined[who] = time.monotonic()

        def welcome() -> None:
            if who != self.me and self.name(who):
                self.listener.notice(self.name(who), "joined", 0)
        self.call("heartbeat", then=welcome)            # (the answer has the new member's name)

    def on_left(self, message: dict[str, str | None]) -> None:
        self.left(message.get("member_id"), message.get("reason"), message.get("host_member_id"))

    def on_ended(self, _message: dict[str, Any]) -> None:
        self.finish("ended")

    def on_media(self, message: dict[str, Any]) -> None:
        if isinstance(message.get("media"), dict):
            self.set_media(message["media"], rules.playback(message.get("playback")))

    def left(self, who: str, reason: str | None, host: str | None) -> None:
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
    def set_media(self, media: dict[str, Any], play: dict[str, Any] | None) -> None:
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

    def accept(self, new: dict[str, Any] | None) -> None:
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

    def next_play(self, paused: bool, position: float, waiting: bool = False, rate: float = 1) -> dict[str, Any]:
        """this box's word on where the room is, after the last one (call it with the lock)"""
        return {"seq": (self.play["seq"] if self.play else 0) + 1, "member_id": self.me, "paused": paused,
                "position_ms": max(0, int(position)), "rate": rate, "at": int(self.now()), "media_key": self.key, "waiting": waiting}

    def publish(self, paused: bool, position: float, waiting: bool = False, rate: float = 1) -> bool:
        """this box moved the room"""
        with self.lock:
            if not self.can_control or self.over:
                return False
            old = self.play
            new = self.next_play(bool(paused), position, waiting, rate)
            self.wait.accepted(old, new, self.presence, self.key)
            self.play = new
            self.keep_at = time.monotonic() + KEEP
        self.channel.tell("state", new)
        self.held(old, new)
        return True

    def held(self, old: dict[str, Any] | None, new: dict[str, Any]) -> None:
        """paused for someone who's loading: say for whom"""
        if not new["waiting"] or old and old["waiting"]:
            return
        loading = self.wait.waiting({**self.presence, self.me: self.mine}, self.key, None)
        who = next((self.name(member) for member in loading if member != self.me), "")
        if who:
            self.listener.notice(who, "waiting", 0)

    def change_media(self, media: dict[str, Any], position: int = 0, paused: bool = False) -> None:
        """the host goes on to another title: the server tells the others"""
        if not self.is_host:
            return
        with self.lock:
            if rules.media_key(media) == self.key:
                return
            self.media, self.key = media, rules.media_key(media)
            self.wait.fresh()
            self.play = self.next_play(paused, position)
            self.keep_at = 0
            play = self.play
        self.call("update", p_media=media, p_playback=play)
        self.listener.changed()

    def report(self, status: str, behind: float | None = None) -> None:
        """what this box is doing: browsing, loading, buffering, ready or behind"""
        mine = {"member_id": self.me, "status": status}
        if status != "browsing":
            mine["media_key"] = self.key
        if behind:
            mine["behind_ms"] = max(5000, int((behind + 2500) // 5000 * 5000))
        if mine == self.mine:
            return
        self.mine = mine
        self.wait.status(self.me, status, me=True)
        self.channel.tell("status", mine)
        self.listener.changed()

    def ask_clock(self) -> None:
        try:
            sent = time.monotonic()
            self.sample(self.session.clock(), sent)
        finally:
            self.clocks, self.busy = self.clocks + 1, False

    def tick(self) -> None:
        """a few times a second, from the thread that watches the player; never waits for the network's answer"""
        if self.over:
            return
        t = time.monotonic()
        self.channel.keep_alive()
        if self.clocks < CLOCKS and t - self.clock_at > 0.4 and not self.busy:
            self.clock_at, self.busy = t, True
            self.work.put(self.ask_clock)
        if t - self.alive > ALIVE:
            self.alive = t
            self.call("heartbeat")
        if self.keep_at and t > self.keep_at:
            self.keep_at = 0.0
            self.call("update", p_playback=self.play)
        if t - self.beat > 0.5:
            self.beat = t
            self.hold()

    def hold(self) -> None:
        """pause everyone while a member loads (only the member who looks after it: the host, when online)"""
        play = self.play
        if not self.connected or not play or not self.can_control:
            return
        if rules.coordinator(self.me, self.host, self.host_only, self.members, self.presence) != self.me:
            self.wait.since = None
            return
        decision = self.wait.decide(play, {**self.presence, self.me: self.mine}, self.key, self.me)
        if decision == "pause":
            self.publish(True, self.expected(), waiting=True, rate=play["rate"])
        elif decision == "resume":
            self.publish(False, play["position_ms"], rate=play["rate"])

    # ---- the way out
    def finish(self, reason: str) -> None:
        if self.over:
            return
        self.over = True
        self.channel.close()
        self.work.put(None)
        self.listener.over(reason)

    def leave(self, end: bool = False) -> None:
        """out of the room; the server hears it in the background"""
        if self.over:
            return
        self.over = True
        self.channel.close()
        self.work.put(lambda: self.session.party("end" if end else "leave", self.id))
        self.work.put(None)
        self.listener.over("")
