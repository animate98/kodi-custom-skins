"""Keeps this box's player and the room together: follows the room, and tells it what this box's remote did.

Kodi can't play a little faster or slower while the sound goes out untouched (TrueHD, DTS-HD), as Nuvio's apps do to
close a small gap. So it learns how long this box takes to start and to jump, and allows for it.  No Kodi in here."""
import time

NEAR, NEAR_PAUSED = 1000, 500         # ms: the gap that's left alone
OPENING, SETTLE = 2.5, 2.5            # s
STARTING = 8                          # s after opening: a jump is the player going to its resume point, not the remote


class Follow:
    """player: playing() -> which file; now() -> (position ms, paused, taken at, buffering) or None; matches(media); play(on); seek(ms)"""

    def __init__(self, room, player, lags=None, log=print, mark=time.monotonic):
        self.room, self.player, self.log, self.mark = room, player, log, mark
        self.lags = lags if lags is not None else {}
        self.lags.setdefault("start", 700)
        self.lags.setdefault("seek", 1200)
        self.reset()

    def reset(self):
        self.last, self.quiet, self.opened, self.right = None, 0.0, 0.0, None
        self.learn, self.mine_at, self.stall, self.apart, self.seen = None, 0.0, 0.0, False, None
        self.file, self.maybe = None, 0.0

    def tick(self):
        room, t = self.room, self.mark()
        k = self.player.now()
        if not k:
            if self.last or self.opened:
                self.reset()
            return room.report("browsing")
        pos, paused, at, buffering = k
        file = self.player.playing()
        if file != self.file:                               # the next one, straight after the last
            self.reset()
            self.file = file
        if not self.opened or self.seen != room.key:
            self.right = self.player.matches(room.media)
            if self.right is None:                          # not known yet what this is
                return
            if not self.right:
                self.last, self.opened = None, 0.0
                return room.report("browsing")
            fresh = not self.opened
            self.opened, self.seen = self.opened or t, room.key
            if fresh:
                self.quiet = t + OPENING
                room.report("loading")
        if buffering:
            self.stall = self.stall or t
            if t - self.stall > 0.7:
                room.report("buffering" if t - self.opened > OPENING + 1 else "loading")
            self.quiet = max(self.quiet, t + 0.6)
            return
        self.stall = 0.0
        if t < self.quiet:              # self.last stays: what the remote did meanwhile shows once it's quiet
            return
        last, self.last = self.last, (pos, paused, at)
        if not last:
            return
        if not self.apart:
            room.report("ready")
        play = room.play
        if not play:
            if room.is_host:                                # a new room starts paused, where this box is
                self.player.play(False)
                self.last, self.quiet = (pos, True, at), t + 0.8
                room.publish(True, pos)
                room.listener.notice("", "first", 0)
            return
        since = (at - last[2]) * 1000
        moved = pos - last[0] - (0 if last[1] else since)
        jumped = (moved > 2000 or moved < -2000 - since) and t - self.opened > STARTING      # further back than a stall explains
        if self.apart:
            if not paused:
                self.apart = False                          # playing again: back to the others
            else:
                return room.report("behind", max(0, room.expected(at) - pos))
        elif jumped and paused == last[1] and not self.maybe:
            self.maybe, self.last = t, last                 # the clock jumps for a moment between two files: look again
            return
        elif jumped and paused == last[1] and t - self.maybe < 0.45:
            self.last = last
            return
        elif paused != last[1] or jumped:                   # this box's remote
            if self.gesture(pos, paused, moved, t, paused != last[1]):
                return
        self.maybe = 0.0
        self.obey(pos, paused, at, t)

    def gesture(self, pos, paused, moved, t, toggled):
        self.maybe = 0.0
        if self.room.can_control:
            self.log("follow: this box %s" % ("paused" if toggled and paused else "played" if toggled else "moved"))
            self.room.publish(paused, pos)
            self.learn, self.mine_at, self.quiet = None, 0.0 if paused else t + SETTLE, t + 0.8
            return True
        if toggled and paused:                              # the host decides: a pause here is this box's own
            self.apart = True
            return True
        return False                                        # a jump: obey() takes it back

    def obey(self, pos, paused, at, t):
        room, play = self.room, self.room.play
        want = room.expected(at)
        gap = pos - want
        if play["paused"] != paused:
            self.mine_at = 0.0
            if play["paused"]:
                self.player.play(False)
                self.last, self.quiet, self.learn = (pos, True, at), t + 0.8, None
                return
            if abs(gap) > 1500 + self.lags["start"]:        # it goes on from somewhere else: there first
                self.jump(want + self.lags["seek"], t)
                self.learn = None                           # start and jump together say nothing about either
            else:
                self.learn, self.quiet = ("start", pos - play["position_ms"], play["seq"]), t + SETTLE
            self.player.play(True)
            if self.learn:
                self.last = (pos, False, at)
            return
        if paused:
            ahead = 0 if play["member_id"] == room.me else self.lags["start"]       # so that it starts together
            if abs(gap - ahead) > NEAR_PAUSED:
                self.player.seek(play["position_ms"] + ahead)
                self.last, self.quiet = (play["position_ms"] + ahead, True, self.mark()), t + 1.5
                self.learn = None
            return
        if self.learn:                                      # how late it was, for the next time
            what, before, seq = self.learn
            late = before - gap
            if -500 < late < 6000 and seq == play["seq"]:
                self.lags[what] = int(max(0, min(4000, self.lags[what] + 0.6 * (late - self.lags[what]))))
            self.log(f"follow: {gap:+.0f} ms after a {what} ({what} takes {self.lags[what]} ms)")
            self.learn = None
        if self.mine_at and t > self.mine_at:               # this box led: tell the others where it really is
            self.mine_at = 0.0
            if play["member_id"] == room.me and 250 < abs(gap) < 6000:
                room.publish(False, pos + (self.mark() - at) * 1000)
                return
        if abs(gap) > NEAR:
            if play["member_id"] == room.me and abs(gap) < 6000 and room.can_control:
                room.publish(False, pos + (self.mark() - at) * 1000)
                return
            self.jump(room.expected() + self.lags["seek"], t)

    def jump(self, to, t, paused=False):
        self.log(f"follow: jumps to {to / 1000:.1f} s")
        self.player.seek(to)
        self.last, self.quiet = (to, paused, self.mark()), t + SETTLE
        self.learn = None if paused else ("seek", self.lags["seek"], self.room.play["seq"])

    def catch_up(self):
        self.apart, self.quiet = False, 0.0
        k = self.player.now()
        if k and self.room.play and self.right:
            self.jump(self.room.expected() + (0 if k[1] else self.lags["seek"]), self.mark(), k[1])
