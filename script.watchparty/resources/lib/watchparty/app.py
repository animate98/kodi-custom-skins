"""Watch Party's one long-running part. Windows open on Kodi's side of the service (App.main), the room is kept in step
by a thread of its own (App.engine) that sleeps while there's no room.

Skins and keymaps ask for things with NotifyAll(script.watchparty,<what>): open, player, create, leave. It all happens
in this one interpreter on purpose: Kodi 22 RC can crash when several add-ons' Pythons start together."""
import json
import os
import threading
import time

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
STATUS = {"browsing": 32040, "loading": 32041, "buffering": 32042, "ready": 32043, "behind": 32044}


def log(text, level=xbmc.LOGINFO):
    xbmc.log(f"Watch Party: {text}", level)


class App(xbmc.Monitor):
    def __init__(self):
        xbmc.Monitor.__init__(self)
        self.addon = xbmcaddon.Addon(ID)
        self.path = self.addon.getAddonInfo("path")
        self.data = xbmcvfs.translatePath(self.addon.getAddonInfo("profile"))
        os.makedirs(self.data, exist_ok=True)
        self.session, self.state = api.Session(self.data), self.read("state.json", {})
        self.asked, self.window, self.room, self.follow = [], None, None, None
        self.player, self.wake, self.sign, self.pics = Player(), threading.Event(), {}, {}
        self.changing, self.pending = False, None

    # ---- small things
    def t(self, n, *a):
        s = self.addon.getLocalizedString(n)
        return s.format(*a) if a else s

    def read(self, name, default):
        try:
            with open(os.path.join(self.data, name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def keep(self):
        try:
            with open(os.path.join(self.data, "state.json"), "w", encoding="utf-8") as f:
                json.dump(self.state, f)
        except OSError as e:
            log(f"not kept ({e})")

    def toast(self, text, title=None, icon="", ms=3500):
        xbmcgui.Dialog().notification(title or self.t(32000), text, icon or os.path.join(self.path, "icon.png"), ms, False)

    def picture(self, address, name):
        """the address's QR code, made once"""
        if self.pics.get(name, ("",))[0] != address:
            for old in os.listdir(self.data):
                if old.startswith(name + "_"):
                    os.remove(os.path.join(self.data, old))
            try:                                    # a new file each time: Kodi keeps pictures by their name
                self.pics[name] = address, qr.png(address, os.path.join(self.data, f"{name}_{int(time.time())}.png"))
            except Exception as e:
                log(f"no QR code ({type(e).__name__})")
                self.pics[name] = address, ""
        return self.pics[name][1]

    # ---- asked from outside
    def onNotification(self, sender, method, data):
        if sender == ID:
            what = method.split(".", 1)[-1].lower()
            if what == "leave":                     # at once, also behind an open window
                return self.do_leave()
            self.asked.append(what)
            if self.window:                         # asked again while one is open: that one goes
                self.window.close()

    def main(self):
        HOME.setProperty("watchparty.ready", "1")
        self.publish()
        threading.Thread(target=self.engine, daemon=True, name="watchparty-engine").start()
        try:
            while not self.waitForAbort(0.2 if self.asked or self.room else 0.5):
                while self.asked:
                    what = self.asked.pop(0)
                    try:
                        getattr(self, "do_" + what, lambda: None)()
                    except Exception as e:
                        import traceback
                        log(f"{what}: {traceback.format_exc()[-900:]}", xbmc.LOGERROR)
                        self.toast(self.t(32060))
                    self.window = None
        finally:
            for p in ("ready", "active", "code", "online", "value", "pick"):
                HOME.clearProperty("watchparty." + p)
            room = self.room
            if room:
                room.leave()
                time.sleep(0.8)                     # so that the others see it at once

    def show(self, cls, xml, **more):
        """one window, until it closes; its result"""
        w = cls(xml, self.path, "Default", "1080i").setup(self, **more)
        self.window, open_ = w, threading.Event()

        def watch():
            """Kodi, a skin or another add-on can close a window (Dialog.Close(all)) without Python hearing of it, and
            doModal() would wait for ever"""
            gone = 0
            while not open_.wait(0.7):
                gone = gone + 1 if w.ready and not yes(f"Window.IsVisible({xml})") else 0
                if gone > 2 or self.abortRequested():
                    return w.close()
        threading.Thread(target=watch, daemon=True, name="watchparty-window").start()
        try:
            w.doModal()
        finally:
            open_.set()
            self.window = None
        return w.result

    def busy(self, job):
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

    def explain(self, why):
        n = {"notfound": 32061, "full": 32062, "removed": 32063, "ended": 32064, "wait": 32065, "unavailable": 32066, "signin": 32067}
        xbmcgui.Dialog().ok(self.t(32000), self.t(n.get(why, 32060)))

    # ---- the account
    def signed_in(self):
        return self.session.signed_in or self.sign_in()

    def sign_in(self):
        self.sign = {}
        done = threading.Event()

        def ask():
            while not done.is_set():
                try:
                    self.sign = s = self.session.start_sign_in()
                    s["qr"] = self.picture(s["full"], "signin")
                    self.refresh()
                    while not done.wait(s["every"]):
                        said = self.session.check_sign_in(s)
                        if said == "approved":
                            self.sign["ok"] = True
                            w = self.window
                            if isinstance(w, windows.SignIn):
                                w.close()
                            return
                        if said != "pending":       # ran out: another code
                            break
                except api.ApiError as e:
                    log(str(e))
                    self.sign = {"problem": self.t(32060)}
                    self.refresh()
                    if done.wait(8):
                        return
        threading.Thread(target=ask, daemon=True, name="watchparty-signin").start()
        self.show(windows.SignIn, "wp_signin.xml")
        done.set()
        if self.sign.get("ok"):
            self.choose_profile()
        self.sign = {}
        return self.session.signed_in

    def sign_in_facts(self):
        s, code = self.sign, self.sign.get("code", "")
        return {"code": code, "qr": s.get("qr", ""), "url": s.get("url", "").replace("https://", ""),
                "status": s.get("problem") or (self.t(32012) if code else self.t(32013))}

    def choose_profile(self):
        got, why = self.busy(self.session.profiles)
        if not got:
            return
        at = 0
        if len(got) > 1:
            items = []
            for p in got:
                i = xbmcgui.ListItem(p["name"], self.t(32015, p["index"]))
                i.setArt({"icon": p["avatar"], "thumb": p["avatar"]})
                items.append(i)
            now = [p["index"] for p in got]
            at = xbmcgui.Dialog().select(self.t(32014), items, useDetails=True,
                                         preselect=now.index(self.session.profile.get("index")) if self.session.profile.get("index") in now else 0)
        if at >= 0 or not self.session.profile:
            self.session.choose(got[max(0, at)])

    def account(self):
        if not self.session.signed_in:
            return self.sign_in()
        at = xbmcgui.Dialog().select(self.t(32010), [self.t(32014), self.t(32016)])
        if at == 0:
            self.choose_profile()
        elif at == 1 and xbmcgui.Dialog().yesno(self.t(32016), self.t(32017)):
            if self.room:
                self.room.leave()
            self.session.sign_out()

    def account_facts(self):
        p = self.session.profile
        on = self.session.signed_in
        return {"signed": "1" if on else "", "name": p.get("name", "") if on else "", "avatar": p.get("avatar", "") if on else "",
                "account": p.get("name") or self.t(32010) if on else self.t(32011)}

    # ---- rooms: into one, out of one
    def do_open(self):
        if yes("Player.HasVideo") and yes("Window.IsVisible(fullscreenvideo)"):
            return self.do_player()
        while not self.abortRequested():
            if self.room:
                return self.room_page()
            HOME.clearProperty("watchparty.search")
            did = self.show(windows.Home, "wp_home.xml")
            if not did:
                return
            if did[0] == "account":
                self.account()
            elif self.signed_in():
                if did[0] == "title":
                    where = HOME.getProperty("watchparty.search")
                    m = self.find_in_skin(where) if where else self.find_title()
                    made = m and self.create(m)
                    if m and where:                 # only now: an OK pressed meanwhile would play something on Home
                        xbmc.executebuiltin("Dialog.Close(movieinformation,true)")
                        xbmc.executebuiltin("ActivateWindow(home)")
                    if made:
                        return self.room_page()
                    if self.asked:                  # something else was asked for meanwhile
                        return
                else:
                    code = did[1] if did[0] == "room" else rules.clean_code(xbmcgui.Dialog().input(self.t(32021)))
                    if code and self.join(code, recent=did[0] == "room"):
                        return self.room_page()

    def do_player(self):
        if self.room:
            self.show(windows.PlayerPanel, "wp_player.xml", mode="player")
        elif self.signed_in():                      # a room for what's playing
            k = self.player.item()
            imdb = next((i for i in (k or {}).get("ids", ()) if i.startswith("tt")), "")
            if not imdb:
                return self.toast(self.t(32068))
            if xbmcgui.Dialog().yesno(self.t(32000), self.t(32023, k["title"])):
                m, _ = self.busy(lambda: titles.media(k["type"], imdb, k["season"], k["episode"], k["title"]))
                if m and self.create(m):
                    self.show(windows.PlayerPanel, "wp_player.xml", mode="player")

    def do_create(self):
        """a title's page asks for a room"""
        m = self.title_asked()
        if m and self.create(m):
            self.room_page()

    def title_asked(self):
        """the title in Window(Home) watchparty.new.type / imdb / tmdb / title / season / episode"""
        new = {k: HOME.getProperty("watchparty.new." + k) for k in ("type", "imdb", "tmdb", "title", "season", "episode")}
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
            return self.toast(self.t(32068))
        if kind == "series" and not new["episode"]:
            return self.pick_episode(new["imdb"], new["title"])
        return self.busy(lambda: titles.media(kind, new["imdb"], new["season"] or None, new["episode"] or None, new["title"]))[0]

    def do_leave(self):
        if self.room:
            self.room.leave()

    def find_in_skin(self, where):
        """the skin's own search page: its wp_home.xml names it (Window(Home) watchparty.search: its number, then those of
        the pages it opens). While
        watchparty.pick is set, OK there (and on the show page it opens) asks for "create" with the title in watchparty.new.*;
        None once the person has gone back"""
        HOME.setProperty("watchparty.pick", "1")
        xbmc.executebuiltin(f"ActivateWindow({where.split()[0]})")
        try:
            gone = -15                              # it may take a moment to open
            while not self.waitForAbort(0.2):
                if self.asked:
                    if self.asked[0] != "create":
                        return None
                    self.asked.pop(0)
                    m = self.title_asked()
                    if m:
                        return m
                here = any(yes(f"Window.IsVisible({w})") for w in where.split()) or yes("Player.HasVideo")
                gone = 0 if here else gone + 1
                if gone > 3:
                    return None
        finally:
            HOME.clearProperty("watchparty.pick")
        return None

    def find_title(self):
        text = xbmcgui.Dialog().input(self.t(32022)).strip()
        if not text:
            return None
        found, why = self.busy(lambda: titles.search(text))
        if not found:
            self.toast(self.t(32069 if found is not None else 32060))
            return None
        items = []
        for f in found:
            i = xbmcgui.ListItem(f["title"], "  ·  ".join(x for x in (self.t(32024 if f["type"] == "movie" else 32025), f["year"]) if x))
            i.setArt({"icon": f["poster"], "thumb": f["poster"], "poster": f["poster"]})
            items.append(i)
        at = xbmcgui.Dialog().select(self.t(32020), items, useDetails=True)
        if at < 0:
            return None
        f = found[at]
        if f["type"] == "series":
            return self.pick_episode(f["id"], f["title"])
        return self.busy(lambda: titles.media("movie", f["id"], title=f["title"]))[0]

    def pick_episode(self, imdb, title):
        got, _ = self.busy(lambda: titles.seasons(imdb))
        if not got:
            self.toast(self.t(32069))
            return None
        while True:
            names = list(got)
            at = 0 if len(names) == 1 else xbmcgui.Dialog().select(title, [self.t(32026, s) if s else self.t(32027) for s in names])
            if at < 0:
                return None
            s = names[at]
            e = xbmcgui.Dialog().select(self.t(32026, s) if s else self.t(32027), [f"{n}  ·  {name}" for n, name in got[s]])
            if e >= 0:
                return self.busy(lambda: titles.media("series", imdb, s, got[s][e][0], title))[0]
            if len(names) == 1:
                return None

    def create(self, media):
        if self.room and not self.room.over:
            if rules.media_key(media) == self.room.key:
                return True
            if self.room.is_host:
                if not xbmcgui.Dialog().yesno(self.t(32000), self.t(32028, media["title"])):
                    return False
                self.room.change_media(media, 0, True)
                self.remember()
                return True
            if not xbmcgui.Dialog().yesno(self.t(32000), self.t(32029)):
                return False
            self.room.leave()
        return self.enter(lambda: self.session.create(media))

    def join(self, code, recent=False):
        if len(code) != rules.CODE:
            self.explain("notfound")
            return False
        got, why = self.busy(lambda: self.session.preview(code))
        why = why or (got or {}).get("error") and problem(got["error"])
        if why or not (got or {}).get("media"):
            if recent and why in ("notfound", "ended"):
                self.forget(code)
            self.explain(why or "network")
            return False
        if self.show(windows.RoomPage, "wp_room.xml", mode="preview", preview=got, code=code) != "join":
            return False
        return self.enter(lambda: self.session.join(code))

    def enter(self, call):
        def go():
            sent = time.monotonic()
            return call(), sent
        got, why = self.busy(go)
        if not why and got[0].get("error"):
            why = problem(got[0]["error"])
        if not why and not (got[0].get("party") and got[0].get("member_id")):
            why = "network"
        if why == "signin":
            return self.sign_in() and self.enter(call)
        if why:
            self.explain(why)
            return False
        self.room = Room(self.session, got[0], got[1], self, log)
        self.follow = Follow(self.room, self.player, self.state.setdefault("lags", {}), log)
        self.room.start()
        self.remember()
        self.publish()
        self.wake.set()
        log("in a room")
        return True

    def remember(self):
        r = self.room
        now = {"code": r.code, "title": r.media.get("title", ""), "poster": r.media.get("poster", ""), "facts": self.episode(r.media), "at": int(time.time())}
        self.state["recent"] = [now] + [x for x in self.state.get("recent", []) if x["code"] != r.code][:RECENT - 1]
        self.keep()

    def forget(self, code):
        self.state["recent"] = [r for r in self.state.get("recent", []) if r["code"] != code]
        self.keep()

    def recent_rows(self):
        return [{"label": r["title"], "label2": rules_code(r["code"]), "code": r["code"], "facts": r.get("facts", ""),
                 "when": time.strftime("%d %b", time.localtime(r["at"])).lstrip("0"), "art": {"poster": r.get("poster"), "icon": r.get("poster")}}
                for r in self.state.get("recent", []) if time.time() - r["at"] < KEPT]

    def room_page(self):
        self.show(windows.RoomPage, "wp_room.xml", mode="room")

    # ---- what the room's windows show and do
    @staticmethod
    def episode(m):
        if m.get("episode") is None:
            return ""
        return f"S{m.get('season') or 0} E{m['episode']}" + (f"  ·  {m['episode_title']}" if m.get("episode_title") else "")

    def hint(self, w):
        """a film's room has a line to spare: what to do next"""
        r = self.room
        if w.mode != "room" or not r:
            return self.t(32095) if w.mode == "preview" else ""
        if r.play and not r.play["paused"]:
            return "" if self.follow and self.follow.right else self.t(32096)
        return self.t(32009)

    def room_facts(self, w):
        if w.mode == "preview":
            p, r = w.preview, None
            m, host, count, seats, code = p["media"], (p.get("host") or {}).get("display_name"), p.get("members", 0), p.get("max_members", 0), w.code
        else:
            r = self.room
            if not r or r.over:
                return None
            m, host, count, seats, code = r.media, r.name(r.host), len(r.members), r.seats, r.code
        facts = {"mode": w.mode, "title": m.get("title"), "facts": self.episode(m) or self.hint(w), "plot": m.get("description"), "poster": m.get("poster"),
                 "fanart": m.get("background"), "logo": m.get("logo"), "host": self.t(32030, host or "?"),
                 "seats": self.t(32031, count, seats) if seats else str(count), "count": count, "code": rules_code(code),
                 "heading": self.t(32032 if w.mode == "preview" else 32000), "invite": (api.INVITE + code).replace("https://", ""),
                 "qr": self.picture(api.INVITE + code, "room") if r else ""}
        for i, c in enumerate(code):
            facts[f"code.{i + 1}"] = c
        if r:
            facts["status"] = self.t(32033) if not r.connected else ""
            p = r.play
            facts["playback"] = self.t(32045) if p and p["waiting"] else self.t(32046) if not p or p["paused"] else self.t(32047)
        return facts

    def member_rows(self, w):
        if w.mode == "preview":
            h = w.preview.get("host") or {}
            return [{"label": h.get("display_name", ""), "label2": self.t(32034), "host": "1", "initial": (h.get("display_name") or "?")[:1].upper(),
                     "art": {"thumb": safe(h.get("avatar_url"))}}]
        r = self.room
        if not r:
            return []
        out = []
        for m in r.members:
            who, st = m["id"], r.status(m["id"])
            text = self.t(STATUS.get((st or {}).get("status"), 32040)) if st else self.t(32048)
            if st and st.get("status") == "ready":
                text = self.t(32043 if not r.play else 32046 if r.play["paused"] else 32047)
            out.append({"label": m.get("display_name", ""), "label2": text, "host": "1" if who == r.host else "", "me": "1" if who == r.me else "",
                        "id": who, "do": "member", "initial": (m.get("display_name") or "?")[:1].upper(), "art": {"thumb": safe(m.get("avatar_url"))}})
        return out

    def action_rows(self, w):
        row = lambda do, n, more, icon, value="": {"label": self.t(n), "label2": self.t(more), "do": do, "icon": icon, "value": value}
        if w.mode == "preview":
            return [row("join", 32070, 32071, "join"), row("back", 32072, 32073, "back")]
        r = self.room
        if not r:
            return []
        onoff = self.t(32074 if r.host_only else 32075)
        out = []
        right = bool(self.follow and self.follow.right and self.follow.opened)
        if w.mode == "player":
            if right:
                out.append(row("catchup", 32076, 32077, "catchup"))
            else:
                out.append(row("source", 32078, 32079, "source"))
        else:
            out.append(row("return", 32080, 32081, "source") if right else row("source", 32078, 32079, "source"))
        if r.is_host:
            out.append(row("control", 32082, 32083, "control", onoff))
        out.append(row("leave", 32084, 32085, "leave"))
        if r.is_host:
            out.append(row("end", 32086, 32087, "end"))
        return out

    def act(self, w, row):
        do, r = row.get("do"), self.room
        if do == "join":
            w.result = "join"
            return w.close()
        if do == "back":
            return w.close()
        if not r or r.over:
            return w.close()
        if do == "source":
            w.close()
            self.asked.append("source")
        elif do == "return":
            w.close()
            xbmc.executebuiltin("ActivateWindow(fullscreenvideo)")
        elif do == "catchup":
            w.close()
            self.follow.catch_up()
        elif do == "control":
            r.call("set_host_only", p_host_only=not r.host_only)
        elif do == "leave":
            w.close()
            r.leave()
        elif do == "end":
            if xbmcgui.Dialog().yesno(self.t(32086), self.t(32088)):
                w.close()
                self.forget(r.code)
                r.leave(end=True)
        elif do == "member" and r.is_host and not row.get("me"):
            if xbmcgui.Dialog().yesno(self.t(32089), self.t(32090, row["label"])):
                r.call("remove_member", p_member_id=row["id"])

    def do_source(self):
        """the room's title in the add-on that finds its copies. RunPlugin, not PlayMedia: Kodi 22 RC crashes when an
        add-on that starts the film itself is opened as one"""
        r = self.room
        if not r:
            return
        xbmc.executebuiltin("Dialog.Close(movieinformation,true)")
        url, _ = self.busy(lambda: opener(r.media))
        if not url:
            return xbmcgui.Dialog().ok(self.t(32078), self.t(32091))
        xbmc.executebuiltin(f"RunPlugin({url})")

    # ---- what the room tells (from its own threads)
    def refresh(self):
        w = self.window
        if w:
            w.refresh()

    def changed(self):
        self.publish()
        self.refresh()

    def notice(self, name, what, position):
        if self.addon.getSetting("notices") == "false":
            return
        s = int(position / 1000)
        at = f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"
        n = {"paused": 32050, "resumed": 32051, "moved": 32052, "joined": 32053, "left": 32054, "hostonly": 32055, "shared": 32056, "first": 32058, "waiting": 32059}[what]
        self.toast(self.t(n, at) if what == "moved" else self.t(n), title=name or None)

    def media_changed(self, media):
        self.remember()
        self.toast(self.t(32057, " ".join(x for x in (media.get("title"), self.episode(media).split("  ")[0]) if x)), ms=6000)

    def over(self, reason):
        if reason == "ended" and self.room:
            self.forget(self.room.code)
        self.room = None
        if self.follow:
            self.follow = None
            self.keep()
        self.publish()
        w = self.window
        if isinstance(w, windows.RoomPage) and w.mode != "preview":
            try:
                w.close()
            except RuntimeError:
                pass
        if reason:
            self.toast(self.t({"removed": 32063}.get(reason, 32064)), ms=6000)
        log("out of the room")

    def publish(self):
        r = self.room
        for k, v in (("active", "1" if r else ""), ("code", rules_code(r.code) if r else ""), ("online", str(len(r.members)) if r else ""),
                     ("value", (self.t(32092) if len(r.members) == 1 else self.t(32093, len(r.members))) if r else self.t(32094))):
            if HOME.getProperty("watchparty." + k) != v:
                HOME.setProperty("watchparty." + k, v)

    # ---- the engine
    def engine(self):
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
            except Exception as e:
                import traceback
                log(f"engine: {traceback.format_exc()[-700:]}", xbmc.LOGERROR)
                time.sleep(2)
            time.sleep(0.25)

    def next_episode(self, room):
        """the host's player went on to another episode of the room's series: the room goes along. Another film is this
        box's own business"""
        k, m = self.player.item(), room.media
        if not k or k["type"] != "series" or m.get("episode") is None or m.get("meta_id") not in k["ids"]:
            return
        self.changing = True

        def go():
            try:
                new = titles.media("series", m["meta_id"], k["season"], k["episode"], m.get("title", ""))
                now = self.player.now()
                if now and self.room is room:
                    room.change_media(new, now[0], now[1])
                    self.remember()
            finally:
                self.changing = False
        room.work.put(go)


def rules_code(code):
    return f"{code[:3]} {code[3:]}" if len(code) == 6 else code


def safe(url):
    """a member's picture: only from Nuvio's own storage"""
    return url if str(url or "").startswith(f"https://{api.HOST}/storage/v1/object/") else ""
