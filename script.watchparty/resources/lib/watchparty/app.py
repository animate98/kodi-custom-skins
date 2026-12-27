"""Watch Party's one long-running part. Windows open on Kodi's side of the service (App.main), the room is kept in step
by a thread of its own (App.engine) that sleeps while there's no room.

Skins and keymaps ask for things with NotifyAll(script.watchparty,<what>): open, player, create, leave. It all happens
in this one interpreter on purpose: Kodi 22 RC can crash when several add-ons' Pythons start together."""
from __future__ import annotations

import contextlib
import json
import os
import threading
import time
import traceback
from collections.abc import Callable
from typing import Any

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from . import api, qr, rules, titles, windows
from .follow import Follow
from .player import HOME, Player, opener, yes
from .room import Room, problem

ID = "script.watchparty"
RECENT, KEPT = 12, 3 * 86400            # recent rooms: how many, and for how long (s)
# the add-on's texts (resources/language) for ...
STATUS = {"browsing": 32040, "loading": 32041, "buffering": 32042, "ready": 32043, "behind": 32044}
PROBLEM = {"notfound": 32061, "full": 32062, "removed": 32063, "ended": 32064, "wait": 32065, "unavailable": 32066, "signin": 32067}
NOTICE = {"paused": 32050, "resumed": 32051, "moved": 32052, "joined": 32053, "left": 32054, "hostonly": 32055, "shared": 32056,
          "first": 32058, "waiting": 32059}
SOMETHING_WRONG = 32060
NEW = ("type", "imdb", "tmdb", "title", "season", "episode")        # Window(Home) watchparty.new.*: a title a skin asks a room for


def log(text: str, level: int = xbmc.LOGINFO) -> None:
    xbmc.log(f"Watch Party: {text}", level)


class App(xbmc.Monitor):
    def __init__(self) -> None:
        super().__init__()
        self.addon = xbmcaddon.Addon(ID)
        self.path = self.addon.getAddonInfo("path")
        self.data = xbmcvfs.translatePath(self.addon.getAddonInfo("profile"))
        os.makedirs(self.data, exist_ok=True)
        self.session, self.state = api.Session(self.data), self.read("state.json", {})
        self.player = Player()
        self.asked, self.window = [], None      # what's asked from outside; the window that is open
        self.room, self.follow = None, None
        self.wake = threading.Event()           # there's a room: the engine starts
        self.sign = {}                          # the sign-in under way (Session.start_sign_in), for its window
        self.codes = {}                         # the QR pictures made: {name: (address, file)}
        self.changing = False                   # the room is being taken to the next episode

    # ---- small things
    def text(self, number: int, *values: int | str) -> str:
        """one of the add-on's texts (resources/language)"""
        text = self.addon.getLocalizedString(number)
        return text.format(*values) if values else text

    def read(self, name: str, default: dict[str, Any]) -> Any:
        try:
            with open(os.path.join(self.data, name), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default
        except (OSError, ValueError) as e:
            log(f"{name} not read ({type(e).__name__})", xbmc.LOGWARNING)
            return default

    def keep(self) -> None:
        try:
            with open(os.path.join(self.data, "state.json"), "w", encoding="utf-8") as f:
                json.dump(self.state, f)
        except OSError as e:
            log(f"not kept ({e})")

    def toast(self, text: str, title: str | None = None, icon: str = "", ms: int = 3500) -> None:
        xbmcgui.Dialog().notification(title or self.text(32000), text, icon or os.path.join(self.path, "icon.png"), ms, False)

    def picture(self, address: str, name: str) -> str:
        """the address's QR code, made once"""
        made_for, file = self.codes.get(name, ("", ""))
        if made_for == address:
            return file
        for old in os.listdir(self.data):
            if old.startswith(name + "_"):
                os.remove(os.path.join(self.data, old))
        try:                                        # a new file each time: Kodi keeps pictures by their name
            file = qr.png(address, os.path.join(self.data, f"{name}_{int(time.time())}.png"))
        except Exception as e:                      # (Kodi's QR module: anything can come out; the address is there in words)
            log(f"no QR code ({type(e).__name__})")
            file = ""
        self.codes[name] = address, file
        return file

    # ---- asked from outside
    def onNotification(self, sender: str, method: str, data: str) -> None:
        if sender != ID:
            return
        what = method.split(".", 1)[-1].lower()
        if what == "leave":                         # at once, also behind an open window
            self.do_leave()
            return
        self.asked.append(what)
        if self.window:                             # asked again while one is open: that one goes
            self.window.close()

    def answer(self, what: str) -> None:
        try:
            getattr(self, "do_" + what, lambda: None)()
        except Exception:                           # (whatever went wrong, the service has to go on)
            log(f"{what}: {traceback.format_exc()[-900:]}", xbmc.LOGERROR)
            self.toast(self.text(SOMETHING_WRONG))
        self.window = None

    def main(self) -> None:
        HOME.setProperty("watchparty.ready", "1")
        self.publish()
        threading.Thread(target=self.engine, daemon=True, name="watchparty-engine").start()
        try:
            while not self.waitForAbort(0.2 if self.asked or self.room else 0.5):
                while self.asked:
                    self.answer(self.asked.pop(0))
        finally:
            for name in ("ready", "active", "code", "online", "value", "pick"):
                HOME.clearProperty("watchparty." + name)
            room = self.room
            if room:
                room.leave()
                time.sleep(0.8)                     # so that the others see it at once

    def show(self, cls, xml: str, **more: Any) -> Any:
        """one window, until it closes; its result"""
        window = cls(xml, self.path, "Default", "1080i").setup(self, **more)
        self.window, closed = window, threading.Event()

        def watch() -> None:
            """Kodi, a skin or another add-on can close a window (Dialog.Close(all)) without Python hearing of it, and
            doModal() would wait for ever"""
            gone = 0
            while not closed.wait(0.7):
                gone = gone + 1 if window.ready and not yes(f"Window.IsVisible({xml})") else 0
                if gone > 2 or self.abortRequested():
                    window.close()
                    return
        threading.Thread(target=watch, daemon=True, name="watchparty-window").start()
        try:
            window.doModal()
        finally:
            closed.set()
            self.window = None
        return window.result

    def busy(self, job: Callable) -> tuple[Any, str | None]:
        """the network, with Kodi's spinner; (answer, None) or (None, our word for the problem)"""
        xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
        try:
            return job(), None
        except api.ApiError as e:
            log(str(e))
            return None, problem(e)
        except (OSError, ValueError) as e:
            log(type(e).__name__)
            return None, "network"
        finally:
            xbmc.executebuiltin("Dialog.Close(busydialognocancel)")

    def explain(self, why: str) -> None:
        xbmcgui.Dialog().ok(self.text(32000), self.text(PROBLEM.get(why, SOMETHING_WRONG)))

    # ---- the account
    def signed_in(self) -> bool:
        return self.session.signed_in or self.sign_in()

    def sign_in(self) -> bool:
        self.sign = {}
        done = threading.Event()
        threading.Thread(target=self.ask_sign_in, args=(done,), daemon=True, name="watchparty-signin").start()
        self.show(windows.SignIn, "wp_signin.xml")
        done.set()
        if self.sign.get("ok"):
            self.choose_profile()
        self.sign = {}
        return self.session.signed_in

    def ask_sign_in(self, done: threading.Event) -> None:
        """codes for the sign-in's window, one after another, until one is approved on a phone or the window is closed (done)"""
        while not done.is_set():
            try:
                if self.wait_for_approval(done):
                    self.sign["ok"] = True
                    window = self.window
                    if isinstance(window, windows.SignIn):
                        window.close()
                    return
            except api.ApiError as e:
                log(str(e))
                self.sign = {"problem": self.text(SOMETHING_WRONG)}
                self.refresh()
                if done.wait(8):
                    return

    def wait_for_approval(self, done: threading.Event) -> bool:
        """one code: True once it's approved, False when it ran out"""
        self.sign = started = self.session.start_sign_in()
        started["qr"] = self.picture(started["full"], "signin")
        self.refresh()
        while not done.wait(started["every"]):
            status = self.session.check_sign_in(started)
            if status != "pending":
                return status == "approved"
        return False

    def sign_in_facts(self) -> dict[str, str]:
        sign, code = self.sign, self.sign.get("code", "")
        return {"code": code, "qr": sign.get("qr", ""), "url": sign.get("url", "").replace("https://", ""),
                "status": sign.get("problem") or (self.text(32012) if code else self.text(32013))}

    def choose_profile(self) -> None:
        profiles, _ = self.busy(self.session.profiles)
        if not profiles:
            return
        at = 0
        if len(profiles) > 1:
            items = [detailed(p["name"], self.text(32015, p["index"]), {"icon": p["avatar"], "thumb": p["avatar"]}) for p in profiles]
            chosen = self.session.profile.get("index")
            now = next((n for n, p in enumerate(profiles) if p["index"] == chosen), 0)
            at = xbmcgui.Dialog().select(self.text(32014), items, useDetails=True, preselect=now)
        if at >= 0 or not self.session.profile:
            self.session.choose(profiles[max(0, at)])

    def account(self) -> None:
        if not self.session.signed_in:
            self.sign_in()
            return
        at = xbmcgui.Dialog().select(self.text(32010), [self.text(32014), self.text(32016)])
        if at == 0:
            self.choose_profile()
        elif at == 1 and xbmcgui.Dialog().yesno(self.text(32016), self.text(32017)):
            if self.room:
                self.room.leave()
            self.session.sign_out()

    def account_facts(self) -> dict[str, str]:
        if not self.session.signed_in:
            return {"signed": "", "name": "", "avatar": "", "account": self.text(32011)}
        profile = self.session.profile
        return {"signed": "1", "name": profile.get("name", ""), "avatar": profile.get("avatar", ""),
                "account": profile.get("name") or self.text(32010)}

    # ---- rooms: into one, out of one
    def do_open(self) -> None:
        if yes("Player.HasVideo") and yes("Window.IsVisible(fullscreenvideo)"):
            self.do_player()
            return
        while not self.abortRequested():
            if self.room:
                self.room_page()
                return
            HOME.clearProperty("watchparty.search")
            did = self.show(windows.Home, "wp_home.xml")
            if not did:
                return
            if did[0] == "account":
                self.account()
                continue
            if not self.signed_in():
                continue
            if did[0] == "title":
                in_room = self.create_from_search()
                if not in_room and self.asked:      # something else was asked for meanwhile
                    return
            else:
                recent = did[0] == "room"
                code = did[1] if recent else rules.clean_code(xbmcgui.Dialog().input(self.text(32021)))
                in_room = bool(code) and self.join(code, recent=recent)
            if in_room:
                self.room_page()
                return

    def create_from_search(self) -> bool:
        """a room for a title looked up in the skin's search, or in our own; True when there is one"""
        where = HOME.getProperty("watchparty.search")
        media = self.find_in_skin(where) if where else self.find_title()
        if not media:
            return False
        made = self.create(media)
        if where:                                   # only now: an OK pressed meanwhile would play something on Home
            xbmc.executebuiltin("Dialog.Close(movieinformation,true)")
            xbmc.executebuiltin("ActivateWindow(home)")
        return made

    def do_player(self) -> None:
        if self.room or self.signed_in() and self.create_from_player():
            self.show(windows.PlayerPanel, "wp_player.xml", mode="player")

    def create_from_player(self) -> bool:
        """a room for what's playing; True when there is one"""
        item = self.player.item()
        imdb = next((i for i in item["ids"] if i.startswith("tt")), "") if item else ""
        if not imdb:
            self.toast(self.text(32068))
            return False
        if not xbmcgui.Dialog().yesno(self.text(32000), self.text(32023, item["title"])):
            return False
        media, _ = self.busy(lambda: titles.media(item["type"], imdb, item["season"], item["episode"], item["title"]))
        return bool(media) and self.create(media)

    def do_create(self) -> None:
        """a title's page asks for a room"""
        media = self.title_asked()
        if media and self.create(media):
            self.room_page()

    def title_asked(self) -> dict[str, Any] | None:
        """the title in Window(Home) watchparty.new.type / imdb / tmdb / title / season / episode"""
        new = {name: HOME.getProperty("watchparty.new." + name) for name in NEW}
        kind = "movie" if new["type"].startswith("movie") else "series"
        if new["type"] == "tvshow":
            new["season"] = new["episode"] = ""
        if not self.signed_in():
            return None
        if kind == "series" and new["imdb"].startswith("tt"):      # an episode's own id says nothing here
            known, _ = self.busy(lambda: titles.details(kind, new["imdb"]))
            new["imdb"] = new["imdb"] if known else ""
        if not new["imdb"].startswith("tt"):
            new["imdb"], _ = self.busy(lambda: titles.imdb_of(kind, new["tmdb"], new["title"]))
        if not new["imdb"]:
            self.toast(self.text(32068))
            return None
        if kind == "series" and not new["episode"]:
            return self.pick_episode(new["imdb"], new["title"])
        season, episode = new["season"] or None, new["episode"] or None
        return self.busy(lambda: titles.media(kind, new["imdb"], season, episode, new["title"]))[0]

    def do_leave(self) -> None:
        if self.room:
            self.room.leave()

    def find_in_skin(self, where: str) -> Any:
        """the skin's own search page: its wp_home.xml names it (Window(Home) watchparty.search: its number, then those of
        the pages it opens). While watchparty.pick is set, OK there (and on the show page it opens) asks for "create" with
        the title in watchparty.new.*; None once the person has gone back"""
        pages = where.split()
        HOME.setProperty("watchparty.pick", "1")
        xbmc.executebuiltin(f"ActivateWindow({pages[0]})")
        try:
            gone = -15                              # it may take a moment to open
            while not self.waitForAbort(0.2):
                if self.asked:
                    if self.asked[0] != "create":
                        return None
                    self.asked.pop(0)
                    media = self.title_asked()
                    if media:
                        return media
                here = any(yes(f"Window.IsVisible({page})") for page in pages) or yes("Player.HasVideo")
                gone = 0 if here else gone + 1
                if gone > 3:
                    return None
        finally:
            HOME.clearProperty("watchparty.pick")
        return None

    def find_title(self) -> dict[str, Any] | None:
        text = xbmcgui.Dialog().input(self.text(32022)).strip()
        if not text:
            return None
        found, _ = self.busy(lambda: titles.search(text))
        if not found:
            self.toast(self.text(32069 if found is not None else 32060))
            return None
        items = []
        for title in found:
            kind, poster = self.text(32024 if title["type"] == "movie" else 32025), title["poster"]
            items.append(detailed(title["title"], "  ·  ".join(x for x in (kind, title["year"]) if x),
                                  {"icon": poster, "thumb": poster, "poster": poster}))
        at = xbmcgui.Dialog().select(self.text(32020), items, useDetails=True)
        if at < 0:
            return None
        picked = found[at]
        if picked["type"] == "series":
            return self.pick_episode(picked["id"], picked["title"])
        return self.busy(lambda: titles.media("movie", picked["id"], title=picked["title"]))[0]

    def pick_episode(self, imdb: str, title: str) -> dict[str, Any] | None:
        episodes, _ = self.busy(lambda: titles.seasons(imdb))
        if not episodes:
            self.toast(self.text(32069))
            return None
        numbers = list(episodes)
        names = [self.text(32026, number) if number else self.text(32027) for number in numbers]
        while True:
            at = 0 if len(numbers) == 1 else xbmcgui.Dialog().select(title, names)
            if at < 0:
                return None
            season = numbers[at]
            picked = xbmcgui.Dialog().select(names[at], [f"{number}  ·  {name}" for number, name in episodes[season]])
            if picked >= 0:
                return self.busy(lambda: titles.media("series", imdb, season, episodes[season][picked][0], title))[0]
            if len(numbers) == 1:
                return None

    def create(self, media: dict[str, Any]) -> bool:
        """a room for this title, or the one we're in goes on to it; False when it didn't work out"""
        if self.room and not self.room.over:
            if rules.media_key(media) == self.room.key:
                return True
            if self.room.is_host:
                if not xbmcgui.Dialog().yesno(self.text(32000), self.text(32028, media["title"])):
                    return False
                self.room.change_media(media, 0, True)
                self.remember()
                return True
            if not xbmcgui.Dialog().yesno(self.text(32000), self.text(32029)):
                return False
            self.room.leave()
        return self.enter(lambda: self.session.create(media))

    def join(self, code: str, recent: bool = False) -> bool:
        if len(code) != rules.CODE:
            self.explain("notfound")
            return False
        preview, why = self.busy(lambda: self.session.preview(code))
        preview = preview or {}
        if preview.get("error"):
            why = problem(preview["error"])
        if why or not preview.get("media"):
            if recent and why in ("notfound", "ended"):
                self.forget(code)
            self.explain(why or "network")
            return False
        if self.show(windows.RoomPage, "wp_room.xml", mode="preview", preview=preview, code=code) != "join":
            return False
        return self.enter(lambda: self.session.join(code))

    def enter(self, call: Callable) -> bool:
        """into the room that call (create or join) answers with"""
        def ask() -> tuple[Any, float]:
            sent = time.monotonic()
            return call(), sent
        asked, why = self.busy(ask)
        snapshot, sent = asked or ({}, 0.0)
        if snapshot.get("error"):
            why = problem(snapshot["error"])
        elif not why and not (snapshot.get("party") and snapshot.get("member_id")):
            why = "network"
        if why == "signin":
            return self.sign_in() and self.enter(call)
        if why:
            self.explain(why)
            return False
        self.room = Room(self.session, snapshot, sent, self, log)
        self.follow = Follow(self.room, self.player, self.state.setdefault("lags", {}), log)
        self.room.start()
        self.remember()
        self.publish()
        self.wake.set()
        log("in a room")
        return True

    def remember(self) -> None:
        code, media = self.room.code, self.room.media
        now = {"code": code, "title": media.get("title", ""), "poster": media.get("poster", ""), "facts": self.episode(media),
               "at": int(time.time())}
        self.state["recent"] = [now] + [r for r in self.state.get("recent", []) if r["code"] != code][:RECENT - 1]
        self.keep()

    def forget(self, code: str) -> None:
        self.state["recent"] = [r for r in self.state.get("recent", []) if r["code"] != code]
        self.keep()

    def recent_rows(self) -> list[dict[str, Any]]:
        return [{"label": r["title"], "label2": spaced(r["code"]), "code": r["code"], "facts": r.get("facts", ""),
                 "when": time.strftime("%d %b", time.localtime(r["at"])).lstrip("0"),
                 "art": {"poster": r.get("poster"), "icon": r.get("poster")}}
                for r in self.state.get("recent", []) if time.time() - r["at"] < KEPT]

    def room_page(self) -> None:
        self.show(windows.RoomPage, "wp_room.xml", mode="room")

    # ---- what the room's windows show and do
    @staticmethod
    def episode(media: dict[str, Any]) -> str:
        if media.get("episode") is None:
            return ""
        name = f"  ·  {media['episode_title']}" if media.get("episode_title") else ""
        return f"S{media.get('season') or 0} E{media['episode']}{name}"

    def hint(self, window: windows.RoomPage) -> str:
        """a film's room has a line to spare: what to do next"""
        if window.mode == "preview":
            return self.text(32095)
        if window.mode != "room" or not self.room:
            return ""
        play = self.room.play
        if not play or play["paused"]:
            return self.text(32009)
        return "" if self.follow and self.follow.right else self.text(32096)

    def room_facts(self, window: windows.RoomPage) -> dict[str, Any] | None:
        """what a room's window shows, by property (wp.*); None when there is no room any more"""
        preview, room = window.mode == "preview", self.room
        if preview:
            about, code, media = window.preview, window.code, window.preview["media"]
            host, count, seats = (about.get("host") or {}).get("display_name"), about.get("members", 0), about.get("max_members", 0)
        elif room and not room.over:
            code, media = room.code, room.media
            host, count, seats = room.name(room.host), len(room.members), room.seats
        else:
            return None
        invitation = api.INVITE + code
        facts = {"mode": window.mode, "title": media.get("title"), "facts": self.episode(media) or self.hint(window),
                 "plot": media.get("description"), "poster": media.get("poster"), "fanart": media.get("background"),
                 "logo": media.get("logo"), "host": self.text(32030, host or "?"),
                 "seats": self.text(32031, count, seats) if seats else str(count), "count": count, "code": spaced(code),
                 "heading": self.text(32032 if preview else 32000), "invite": invitation.replace("https://", ""),
                 "qr": "" if preview else self.picture(invitation, "room"),
                 **{f"code.{n}": letter for n, letter in enumerate(code, 1)}}
        if not preview:
            facts["status"] = "" if room.connected else self.text(32033)
            facts["playback"] = self.text(32045 if room.play and room.play["waiting"] else playing_text(room.play))
        return facts

    def member_rows(self, window: windows.RoomPage) -> list[dict[str, Any]]:
        if window.mode == "preview":
            host = window.preview.get("host") or {}
            return [{"label": host.get("display_name", ""), "label2": self.text(32034), "host": "1", "initial": initial(host),
                     "art": {"thumb": safe(host.get("avatar_url"))}}]
        room = self.room
        if not room:
            return []
        return [{"label": member.get("display_name", ""), "label2": self.text(self.member_text(room, member["id"])),
                 "host": "1" if member["id"] == room.host else "", "me": "1" if member["id"] == room.me else "",
                 "id": member["id"], "do": "member", "initial": initial(member), "art": {"thumb": safe(member.get("avatar_url"))}}
                for member in room.members]

    @staticmethod
    def member_text(room: Room, who: str) -> int:
        """what a member is doing, as the number of its text"""
        doing = room.status(who)
        if not doing:
            return 32048
        if doing.get("status") == "ready" and room.play:
            return playing_text(room.play)
        return STATUS.get(doing.get("status"), STATUS["browsing"])

    def action_rows(self, window: windows.RoomPage) -> list[dict[str, str]]:
        def row(do: str, label: int, more: int, icon: str, value: str = "") -> dict[str, str]:
            return {"label": self.text(label), "label2": self.text(more), "do": do, "icon": icon, "value": value}
        if window.mode == "preview":
            return [row("join", 32070, 32071, "join"), row("back", 32072, 32073, "back")]
        room = self.room
        if not room:
            return []
        if not (self.follow and self.follow.right and self.follow.opened):      # this box doesn't play the room's title
            first = row("source", 32078, 32079, "source")
        elif window.mode == "player":
            first = row("catchup", 32076, 32077, "catchup")
        else:
            first = row("return", 32080, 32081, "source")
        if not room.is_host:
            return [first, row("leave", 32084, 32085, "leave")]
        return [first, row("control", 32082, 32083, "control", self.text(32074 if room.host_only else 32075)),
                row("leave", 32084, 32085, "leave"), row("end", 32086, 32087, "end")]

    def act(self, window: windows.RoomPage, row: dict[str, Any]) -> None:
        """OK on a row of a room's window"""
        do, room = row.get("do"), self.room
        if do == "join":
            window.result = "join"
        if do in ("join", "back") or not room or room.over:
            window.close()
        elif do == "source":
            window.close()
            self.asked.append("source")
        elif do == "return":
            window.close()
            xbmc.executebuiltin("ActivateWindow(fullscreenvideo)")
        elif do == "catchup":
            window.close()
            self.follow.catch_up()
        elif do == "control":
            room.call("set_host_only", p_host_only=not room.host_only)
        elif do == "leave":
            window.close()
            room.leave()
        elif do == "end":
            self.end_room(window, room)
        elif do == "member" and room.is_host and not row.get("me"):
            if xbmcgui.Dialog().yesno(self.text(32089), self.text(32090, row["label"])):
                room.call("remove_member", p_member_id=row["id"])

    def end_room(self, window: windows.RoomPage, room: Room) -> None:
        if xbmcgui.Dialog().yesno(self.text(32086), self.text(32088)):
            window.close()
            self.forget(room.code)
            room.leave(end=True)

    def do_source(self) -> None:
        """the room's title in the add-on that finds its copies. RunPlugin, not PlayMedia: Kodi 22 RC crashes when an
        add-on that starts the film itself is opened as one"""
        room = self.room
        if not room:
            return
        xbmc.executebuiltin("Dialog.Close(movieinformation,true)")
        url, _ = self.busy(lambda: opener(room.media))
        if not url:
            xbmcgui.Dialog().ok(self.text(32078), self.text(32091))
            return
        xbmc.executebuiltin(f"RunPlugin({url})")

    # ---- what the room tells (from its own threads)
    def refresh(self) -> None:
        window = self.window
        if window:
            window.refresh()

    def changed(self) -> None:
        self.publish()
        self.refresh()

    def notice(self, name: str, what: str, position: int) -> None:
        if self.addon.getSetting("notices") == "false":
            return
        seconds = int(position / 1000)
        place = (f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}",) if what == "moved" else ()
        self.toast(self.text(NOTICE[what], *place), title=name or None)

    def media_changed(self, media: dict[str, Any]) -> None:
        self.remember()
        name = " ".join(x for x in (media.get("title"), self.episode(media).split("  ")[0]) if x)
        self.toast(self.text(32057, name), ms=6000)

    def over(self, reason: str) -> None:
        if reason == "ended" and self.room:
            self.forget(self.room.code)
        self.room = None
        if self.follow:
            self.follow = None
            self.keep()
        self.publish()
        window = self.window
        if isinstance(window, windows.RoomPage) and window.mode != "preview":
            with contextlib.suppress(RuntimeError):         # (it is closing)
                window.close()
        if reason:
            self.toast(self.text(PROBLEM["removed" if reason == "removed" else "ended"]), ms=6000)
        log("out of the room")

    def publish(self) -> None:
        """the room, for the skin: Window(Home) watchparty.*"""
        room = self.room
        if room:
            online = len(room.members)
            facts = {"active": "1", "code": spaced(room.code), "online": str(online),
                     "value": self.text(32092) if online == 1 else self.text(32093, online)}
        else:
            facts = {"active": "", "code": "", "online": "", "value": self.text(32094)}
        for name, value in facts.items():
            if HOME.getProperty("watchparty." + name) != value:
                HOME.setProperty("watchparty." + name, value)

    # ---- the engine
    def engine(self) -> None:
        while not self.abortRequested():
            room, follow = self.room, self.follow
            if not room or not follow:
                self.wake.clear()
                self.wake.wait(5)
                continue
            try:
                room.tick()
                was = follow.right
                follow.tick()
                if follow.right is not was:
                    self.refresh()
                if follow.right is False and room.is_host and not self.changing:
                    self.next_episode(room)
            except Exception:                       # (one bad moment must not end the room)
                log(f"engine: {traceback.format_exc()[-700:]}", xbmc.LOGERROR)
                time.sleep(2)
            time.sleep(0.25)

    def next_episode(self, room: Room) -> None:
        """the host's player went on to another episode of the room's series: the room goes along. Another film is this
        box's own business"""
        item, media = self.player.item(), room.media
        if not item or item["type"] != "series" or media.get("episode") is None or media.get("meta_id") not in item["ids"]:
            return
        self.changing = True

        def go() -> None:
            try:
                new = titles.media("series", media["meta_id"], item["season"], item["episode"], media.get("title", ""))
                now = self.player.now()
                if now and self.room is room:
                    room.change_media(new, now[0], now[1])
                    self.remember()
            finally:
                self.changing = False
        room.work.put(go)


def spaced(code: str) -> str:
    """a room's code as people read it: ABC DEF"""
    return f"{code[:3]} {code[3:]}" if len(code) == 6 else code


def playing_text(play: dict[str, bool] | None) -> int:
    """paused or playing, as the number of its text"""
    return 32046 if not play or play["paused"] else 32047


def initial(member: dict[str, str | None]) -> str:
    return (member.get("display_name") or "?")[:1].upper()


def detailed(label: str, label2: str, art: dict[str, str]) -> xbmcgui.ListItem:
    """a row of one of Kodi's own lists, with a picture"""
    li = xbmcgui.ListItem(label, label2)
    li.setArt(art)
    return li


def safe(url: str | None) -> str:
    """a member's picture: only from Nuvio's own storage"""
    return url if str(url or "").startswith(f"https://{api.HOST}/storage/v1/object/") else ""
