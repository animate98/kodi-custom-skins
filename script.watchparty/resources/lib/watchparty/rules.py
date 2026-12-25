"""The room's rules, as every Nuvio app applies them (NuvioMedia/NuvioTVSmart js/core/party/partySync.js, GPL-3.0).
Pure functions: times in milliseconds of the server's clock, marks in seconds of this box's."""
import time

ALPHABET = set("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
CODE = 6
SEEK_NOTICE = 2000          # a change of place worth telling
JOIN_GRACE, REARM, SELF_WAIT = 10, 10, 5
SLOW_TIMES, SLOW_WINDOW = 2, 60
RESUME_GRACE, WAIT_LIMIT = 3, 15


def clean_code(text):
    """what was typed (or an invitation's link) as a room code"""
    text = str(text or "").strip()
    if "/party/" in text:
        text = text.split("/party/", 1)[1].split("?")[0]
    return "".join(c for c in text.upper() if c in ALPHABET)


def media_key(m):
    part = lambda v: "" if v is None else str(v)
    return "|".join((part(m.get("meta_type")).lower(), part(m.get("meta_id")), part(m.get("season")), part(m.get("episode"))))


def playback(p):
    """a playback message, checked; None if it isn't one"""
    try:
        rate = float(p.get("rate") or 1)
        if not 0 < rate < 100 or not isinstance(p["paused"], bool):
            return None
        return {"seq": int(p["seq"]), "member_id": p.get("member_id"), "paused": p["paused"], "position_ms": max(0, int(p["position_ms"])),
                "rate": rate, "at": int(p["at"]), "media_key": p.get("media_key"), "waiting": bool(p.get("waiting"))}
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def expected(p, now):
    return p["position_ms"] + (0 if p["paused"] else max(0, now - p["at"]) * p["rate"])


def newer(new, old):
    return not old or (new["seq"], new["member_id"] or "") > (old["seq"], old["member_id"] or "")


def action(old, new):
    """what a change means to people: paused, resumed, moved or None"""
    if not old or old["waiting"] or new["waiting"] or old["media_key"] != new["media_key"]:
        return None
    if old["paused"] != new["paused"]:
        return "paused" if new["paused"] else "resumed"
    return "moved" if abs(new["position_ms"] - expected(old, new["at"])) > SEEK_NOTICE else None


def coordinator(me, host, host_only, members, online):
    """who holds the room while someone buffers"""
    online = set(online) | {me}
    if host in online or host_only:
        return host
    return next((m["id"] for m in members if m["id"] in online), me)


class Waiting:
    """pauses the room for a member who is still loading, and goes on when they're ready or after 15 seconds"""

    def __init__(self, clock=time.monotonic):
        self.clock, self.joined, self.ready, self.stalls = clock, {}, {}, {}
        self.fresh()

    def fresh(self):
        self.ignored, self.since, self.resumed, self.self_since = set(), None, None, None

    def status(self, member, status, me=False):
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

    def forget(self, member):
        self.ignored.discard(member)
        for d in (self.joined, self.ready, self.stalls):
            d.pop(member, None)

    def waiting(self, presence, key, me):
        now, out = self.clock(), []
        for m, p in presence.items():
            if p.get("media_key") != key or p.get("status") not in ("loading", "buffering") or m in self.ignored:
                continue
            if m == me:
                if self.self_since is None or now - self.self_since < SELF_WAIT:
                    continue
            elif now - self.joined.get(m, -1e9) < JOIN_GRACE:
                continue
            out.append(m)
        return out

    def accepted(self, old, new, presence, key):
        if old and old["paused"] and not new["paused"]:
            self.resumed = self.clock()
            if old["waiting"] and not new["waiting"]:
                self.ignored.update(self.waiting(presence, key, None))
        if not new["waiting"]:
            self.since = None

    def decide(self, play, presence, key, me):
        """pause | resume | None; only the coordinator asks"""
        now = self.clock()
        for m in list(self.ignored):
            if now - self.ready.get(m, now) >= REARM:
                self.ignored.discard(m)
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
