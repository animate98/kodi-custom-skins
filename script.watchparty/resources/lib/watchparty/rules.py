"""The room's rules, as every Nuvio app applies them (NuvioMedia/NuvioTVSmart js/core/party/partySync.js, GPL-3.0).
Pure functions: times in milliseconds of the server's clock, marks in seconds of this box's."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

ALPHABET = set("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
CODE = 6
SEEK_NOTICE = 2000          # a change of place worth telling
JOIN_GRACE, REARM, SELF_WAIT = 10, 10, 5
SLOW_TIMES, SLOW_WINDOW = 2, 60
RESUME_GRACE, WAIT_LIMIT = 3, 15


def clean_code(text: str) -> str:
    """what was typed (or an invitation's link) as a room code"""
    text = str(text or "").strip()
    if "/party/" in text:
        text = text.split("/party/", 1)[1].split("?")[0]
    return "".join(c for c in text.upper() if c in ALPHABET)


def media_key(media: dict[str, Any]) -> str:
    kind, *rest = ("" if media.get(name) is None else str(media[name]) for name in ("meta_type", "meta_id", "season", "episode"))
    return "|".join((kind.lower(), *rest))


def playback(p: dict[str, Any] | None) -> dict[str, Any] | None:
    """a playback message, checked; None if it isn't one"""
    try:
        rate = float(p.get("rate") or 1)
        if not 0 < rate < 100 or not isinstance(p["paused"], bool):
            return None
        return {"seq": int(p["seq"]), "member_id": p.get("member_id"), "paused": p["paused"],
                "position_ms": max(0, int(p["position_ms"])), "rate": rate, "at": int(p["at"]), "media_key": p.get("media_key"), "waiting": bool(p.get("waiting"))}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def expected(play: dict[str, Any], now: float) -> float:
    """where the room is"""
    return play["position_ms"] + (0 if play["paused"] else max(0, now - play["at"]) * play["rate"])


def newer(new: dict[str, Any], old: dict[str, Any] | None) -> bool:
    return not old or (new["seq"], new["member_id"] or "") > (old["seq"], old["member_id"] or "")


def action(old: dict[str, Any] | None, new: dict[str, Any]) -> str | None:
    """what a change means to people: paused, resumed, moved or None"""
    if not old or old["waiting"] or new["waiting"] or old["media_key"] != new["media_key"]:
        return None
    if old["paused"] != new["paused"]:
        return "paused" if new["paused"] else "resumed"
    return "moved" if abs(new["position_ms"] - expected(old, new["at"])) > SEEK_NOTICE else None


def coordinator(me: str, host: str, host_only: bool, members: list[dict[str, str]], online: dict[str, dict[str, str]]) -> str:
    """who holds the room while someone buffers"""
    online = set(online) | {me}
    if host in online or host_only:
        return host
    return next((m["id"] for m in members if m["id"] in online), me)


class Waiting:
    """pauses the room for a member who is still loading, and goes on when they're ready or after 15 seconds"""

    def __init__(self, clock: Callable = time.monotonic) -> None:
        self.clock, self.joined, self.ready, self.stalls = clock, {}, {}, {}
        self.fresh()

    def fresh(self) -> None:
        self.ignored, self.since, self.resumed, self.self_since = set(), None, None, None

    def status(self, member: str, status: str, me: bool = False) -> None:
        now = self.clock()
        if status == "ready":
            self.ready.setdefault(member, now)
        else:
            self.ready.pop(member, None)
        if me:
            self.self_since = (self.self_since or now) if status == "buffering" else None
        elif status == "buffering":
            marks = [t for t in self.stalls.get(member, []) if now - t <= SLOW_WINDOW]
            if not marks or now - marks[-1] >= 2:
                marks.append(now)
            self.stalls[member] = marks
            if len(marks) >= SLOW_TIMES:            # a slow line isn't mended by pausing everyone, again and again
                self.ignored.add(member)

    def forget(self, member: str) -> None:
        self.ignored.discard(member)
        for known in (self.joined, self.ready, self.stalls):
            known.pop(member, None)

    def waiting(self, presence: dict[str, dict[str, str]], key: str, me: str | None) -> list[str]:
        """the members the room waits for"""
        now, out = self.clock(), []
        for member, doing in presence.items():
            if doing.get("media_key") != key or doing.get("status") not in ("loading", "buffering") or member in self.ignored:
                continue
            if member == me:
                too_soon = self.self_since is None or now - self.self_since < SELF_WAIT
            else:
                too_soon = now - self.joined.get(member, -1e9) < JOIN_GRACE
            if not too_soon:
                out.append(member)
        return out

    def accepted(self, old: dict[str, Any] | None, new: dict[str, Any], presence: dict[str, dict[str, str]], key: str) -> None:
        if old and old["paused"] and not new["paused"]:
            self.resumed = self.clock()
            if old["waiting"] and not new["waiting"]:
                self.ignored.update(self.waiting(presence, key, None))
        if not new["waiting"]:
            self.since = None

    def decide(self, play: dict[str, Any], presence: dict[str, dict[str, str]], key: str, me: str) -> str | None:
        """pause | resume | None; only the coordinator asks"""
        now = self.clock()
        self.ignored.difference_update([m for m in tuple(self.ignored) if now - self.ready.get(m, now) >= REARM])
        who = self.waiting(presence, key, me)
        if not play["paused"]:
            if who and (self.resumed is None or now - self.resumed > RESUME_GRACE):
                self.since = now
                return "pause"
        elif play["waiting"]:
            self.since = self.since if self.since is not None else now
            if not who or now - self.since > WAIT_LIMIT:
                self.ignored.update(who)
                return "resume"
        return None
