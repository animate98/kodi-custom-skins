"""Keeps this box's player and the room together: follows the room, and tells it what this box's remote did.

Kodi can't play a little faster or slower while the sound goes out untouched (TrueHD, DTS-HD), as Nuvio's apps do to
close a small gap. So it learns how long this box takes to start and to jump, and allows for it.  No Kodi in here."""
from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .player import Player
    from .room import Room

NEAR, NEAR_PAUSED = 1000, 500         # ms: the gap that's left alone
OPENING, SETTLE = 2.5, 2.5            # s
STARTING = 8                          # s after opening: a jump is the player going to its resume point, not the remote


class Follow:
    """player: playing() -> which file; now() -> (position ms, paused, taken at, buffering) or None; matches(media);
    play(on); seek(ms)"""

    def __init__(self, room: Room, player: Player, lags: dict[str, float] | None = None,
                 log: Callable[[str], None] = print, mark: Callable[[], float] = time.monotonic) -> None:
        self.room, self.player, self.log, self.mark = room, player, log, mark
        self.lags = lags if lags is not None else {}
        self.lags.setdefault("start", 700)
        self.lags.setdefault("seek", 1200)
        self.reset()

    def reset(self) -> None:
        self.file, self.seen = None, None       # the file playing, and the room's title it was compared with
        self.right = None                       # is it the room's title? None: not known yet
        self.opened = 0.0                       # when it opened (0: nothing of the room's plays)
        self.last = None                        # (position, paused, taken at) of the look before
        self.quiet = 0.0                        # until then the player is settling: nothing is read into what it does
        self.stall = 0.0                        # since when it buffers
        self.maybe = 0.0                        # when the clock jumped: the remote, or a moment between two files
        self.apart = False                      # paused by itself, where only the host may pause the room
        self.learn = None                       # what was asked of the player: how late it is shows at the next look
        self.mine_at = 0.0                      # when to tell the others where this box, which led, really is

    def tick(self) -> None:
        room, t = self.room, self.mark()
        now = self.player.now()
        if not now:
            if self.last or self.opened:
                self.reset()
            room.report("browsing")
            return
        pos, paused, at, buffering = now
        file = self.player.playing()
        if file != self.file:                               # the next one, straight after the last
            self.reset()
            self.file = file
        if not self.is_rooms_title(t):
            return
        if buffering:
            self.stalled(t)
            return
        self.stall = 0.0
        if t < self.quiet:              # self.last stays: what the remote did meanwhile shows once it's quiet
            return
        last, self.last = self.last, (pos, paused, at)
        if not last:
            return
        if not self.apart:
            room.report("ready")
        if not room.play:
            if room.is_host:                                # a new room starts paused, where this box is
                self.player.play(False)
                self.last, self.quiet = (pos, True, at), t + 0.8
                room.publish(True, pos)
                room.listener.notice("", "first", 0)
            return
        if self.remote_used(last, pos, paused, at, t):
            return
        self.maybe = 0.0
        self.obey(pos, paused, at, t)

    def is_rooms_title(self, t: float) -> bool:
        room = self.room
        if self.opened and self.seen == room.key:
            return True
        self.right = self.player.matches(room.media)
        if self.right is None:                              # not known yet what this is
            return False
        if not self.right:
            self.last, self.opened = None, 0.0
            room.report("browsing")
            return False
        just_opened = not self.opened
        self.opened, self.seen = self.opened or t, room.key
        if just_opened:
            self.quiet = t + OPENING
            room.report("loading")
        return True

    def stalled(self, t: float) -> None:
        self.stall = self.stall or t
        if t - self.stall > 0.7:
            self.room.report("buffering" if t - self.opened > OPENING + 1 else "loading")
        self.quiet = max(self.quiet, t + 0.6)

    def remote_used(self, last: tuple[float, bool, float], pos: float, paused: bool, at: float, t: float) -> bool:
        """did this box's remote do something since the last look? True when that settles it for now"""
        since = (at - last[2]) * 1000
        moved = pos - last[0] - (0 if last[1] else since)
        jumped = (moved > 2000 or moved < -2000 - since) and t - self.opened > STARTING      # further back than a stall explains
        toggled = paused != last[1]
        if self.apart:
            if paused:
                self.room.report("behind", max(0, self.room.expected(at) - pos))
                return True
            self.apart = False                              # playing again: back to the others
            return False
        if jumped and not toggled:
            if not self.maybe:
                self.maybe, self.last = t, last             # the clock jumps for a moment between two files: look again
                return True
            if t - self.maybe < 0.45:
                self.last = last
                return True
        return (toggled or jumped) and self.gesture(pos, paused, t, toggled)

    def gesture(self, pos: float, paused: bool, t: float, toggled: bool) -> bool:
        self.maybe = 0.0
        if self.room.can_control:
            did = "moved" if not toggled else "paused" if paused else "played"
            self.log(f"follow: this box {did}")
            self.room.publish(paused, pos)
            self.learn, self.mine_at, self.quiet = None, 0.0 if paused else t + SETTLE, t + 0.8
            return True
        if toggled and paused:                              # the host decides: a pause here is this box's own
            self.apart = True
            return True
        return False                                        # a jump: obey() takes it back

    def obey(self, pos: float, paused: bool, at: float, t: float) -> None:
        """this box to where the room is"""
        room, play = self.room, self.room.play
        want = room.expected(at)
        gap = pos - want
        if play["paused"] != paused:
            self.mine_at = 0.0
            if play["paused"]:
                self.player.play(False)
                self.last, self.quiet, self.learn = (pos, True, at), t + 0.8, None
            else:
                self.go_on(pos, at, t, want)
            return
        if paused:
            self.wait_in_place(gap, t)
            return
        if self.learn:
            self.learn_from(gap)
        if self.mine_at and t > self.mine_at:               # this box led: tell the others where it really is
            self.mine_at = 0.0
            if play["member_id"] == room.me and 250 < abs(gap) < 6000:
                room.publish(False, pos + (self.mark() - at) * 1000)
                return
        if abs(gap) <= NEAR:
            return
        if play["member_id"] == room.me and abs(gap) < 6000 and room.can_control:
            room.publish(False, pos + (self.mark() - at) * 1000)
            return
        self.jump(room.expected() + self.lags["seek"], t)

    def go_on(self, pos: float, at: float, t: float, want: float) -> None:
        """the room plays again, this box doesn't yet"""
        play = self.room.play
        if abs(pos - want) > 1500 + self.lags["start"]:     # it goes on from somewhere else: there first
            self.jump(want + self.lags["seek"], t)
            self.learn = None                               # start and jump together say nothing about either
        else:
            self.learn, self.quiet = ("start", pos - play["position_ms"], play["seq"]), t + SETTLE
        self.player.play(True)
        if self.learn:
            self.last = (pos, False, at)

    def wait_in_place(self, gap: float, t: float) -> None:
        """all paused: this box exactly where the room is, or a little ahead so that it starts together"""
        play = self.room.play
        ahead = 0 if play["member_id"] == self.room.me else self.lags["start"]
        if abs(gap - ahead) <= NEAR_PAUSED:
            return
        self.player.seek(play["position_ms"] + ahead)
        self.last, self.quiet = (play["position_ms"] + ahead, True, self.mark()), t + 1.5
        self.learn = None

    def learn_from(self, gap: float) -> None:
        """how late the player was, for the next time"""
        what, before, seq = self.learn
        late = before - gap
        if -500 < late < 6000 and seq == self.room.play["seq"]:
            self.lags[what] = int(max(0, min(4000, self.lags[what] + 0.6 * (late - self.lags[what]))))
        self.log(f"follow: {gap:+.0f} ms after a {what} ({what} takes {self.lags[what]} ms)")
        self.learn = None

    def jump(self, to: float, t: float, paused: bool = False) -> None:
        self.log(f"follow: jumps to {to / 1000:.1f} s")
        self.player.seek(to)
        self.last, self.quiet = (to, paused, self.mark()), t + SETTLE
        self.learn = None if paused else ("seek", self.lags["seek"], self.room.play["seq"])

    def catch_up(self) -> None:
        self.apart, self.quiet = False, 0.0
        now = self.player.now()
        if now and self.room.play and self.right:
            paused = now[1]
            self.jump(self.room.expected() + (0 if paused else self.lags["seek"]), self.mark(), paused)
