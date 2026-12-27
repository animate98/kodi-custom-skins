"""Six Degrees Custom's player panels: the season's episodes, and the other copies (a switch that stays in the player).

Runs inside POV's own Python while POV plays (sd_pov_hooks.py: run() starts a Watch; Kodi 22 RC doesn't like a second
add-on Python next to it). The OSD's buttons (1080i/VideoOSD.xml) set Window(Home) sd.osd.cmd = episodes | sources; the
Watch opens the panel (1080i/sd_episodes.xml, sd_sources.xml; tools/make_sd_player.py). Window(Home) sd.osd.episodes /
sd.osd.sources say which buttons to show.

Episodes: OK on one queues it in POV (Sources.nextep_params), stops this one (POV saves the place) and POV goes on to
its copies. Sources: OK on a copy prepares it while this one keeps playing, then plays it from the same second in the
same player; POV's loop is held meanwhile (state["swap"]), so it doesn't take the change for a stop. A copy that can't
be prepared leaves this one playing; one that doesn't start gives way to the old one again.
"""
from __future__ import annotations

import glob
import hashlib
import os
import re
import shutil
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from contextlib import closing
from typing import Any

import xbmc
import xbmcgui
import xbmcvfs

HOME = xbmcgui.Window(10000)
START_WAIT = 30      # seconds a new copy has to start playing


def log(msg: str, level: int = xbmc.LOGINFO) -> None:
    xbmc.log(f"Six Degrees Custom: player: {msg}", level)


def clear() -> None:
    for name in ("sd.osd.cmd", "sd.osd.panel", "sd.osd.episodes", "sd.osd.sources"):
        HOME.clearProperty(name)
    chapters()


class Watch(threading.Thread):
    """waits for the OSD's buttons while one playback runs"""
    def __init__(self, player: Any, state: dict[str, Any], link: str, filename: str) -> None:
        super().__init__(daemon=True)
        self.player, self.state, self.link, self.done = player, state, link, False
        self.results = [r for r in state.get("results") or [] if isinstance(r, dict)]
        self.current = playing_item(self.results, state.get("resolved"), filename)
        self.named = (None, "")
        self.pictures = None            # Chapters & bookmarks' pictures being made

    def name_release(self) -> None:
        """the stats page's release name (a debrid link plays as an opaque id): pp.nowfile, for the title in pp.nowfor"""
        name, title = (self.current or {}).get("name") or "", xbmc.getInfoLabel("VideoPlayer.Title")
        if name and title and self.named != (name, title):      # an episode's title can change once it plays
            HOME.setProperty("pp.nowfile", name)
            HOME.setProperty("pp.nowfor", title)
            self.named = (name, title)

    def show_buttons(self) -> None:
        chapters()
        if getattr(self.player, "mediatype", "") == "episode":
            HOME.setProperty("sd.osd.episodes", "1")
        copies = len(self.copies())
        if copies > 1:
            HOME.setProperty("sd.osd.sources", str(copies))

    def make_pictures(self) -> None:
        """Chapters & bookmarks opened: its pictures, once per opening"""
        if xbmc.getCondVisibility("Window.IsVisible(videobookmarks)"):
            if self.pictures is None:
                self.pictures = ChapterPictures(self)
                self.pictures.start()
        elif self.pictures is not None and not self.pictures.is_alive():
            self.pictures = None

    def obey(self, command: str) -> None:
        """one of the OSD's buttons was pressed"""
        HOME.clearProperty("sd.osd.cmd")
        try:
            {"episodes": self.episodes, "sources": self.sources}[command]()
        except Exception as e:                          # (POV's own code runs in there: the film must go on)
            log(f"{command} failed ({e})", xbmc.LOGWARNING)
            self.state["swap"] = False
        finally:
            HOME.clearProperty("sd.osd.cmd")            # pressed again while it opened
            HOME.clearProperty("sd.osd.panel")

    def run(self) -> None:
        clear()
        monitor, shown = xbmc.Monitor(), False
        try:
            while not self.done and not monitor.abortRequested():
                if not shown and getattr(self.player, "playback_event", None) is True:
                    shown = True
                    self.show_buttons()
                if shown:
                    self.name_release()
                self.make_pictures()
                command = HOME.getProperty("sd.osd.cmd")
                if command:
                    self.obey(command)
                monitor.waitForAbort(0.15)
        finally:
            clear()

    # --- episodes ---------------------------------------------------------------------------------------------
    def season_episodes(self, meta: dict[str, Any], season: int) -> list[dict[str, Any]]:
        from indexers.metadata import season_episodes_meta, tvshow_meta
        from modules import settings
        from modules.utils import get_datetime
        user = settings.metadata_user_info()
        try:        # POV 6.12.04 and later: one record; before that the id type and id
            show = tvshow_meta({"id": meta["tmdb_id"]}, user, get_datetime())
        except TypeError:
            show = tvshow_meta("tmdb_id", meta["tmdb_id"], user, get_datetime())
        today = get_datetime().isoformat()[:10]
        return [e for e in season_episodes_meta(season, show or meta, user) or []
                if "" < str(e.get("premiered") or "")[:10] <= today]

    def episodes(self) -> None:
        meta = self.player.meta
        season, playing = int(meta["season"]), int(meta["episode"])
        aired = self.season_episodes(meta, season)
        watched = watched_set(meta["tmdb_id"], season)
        items, at = [], 0
        for episode in aired:
            number, minutes = int(episode.get("episode") or 0), int(episode.get("duration") or 0) // 60
            if number == playing:
                at = len(items)
            li = xbmcgui.ListItem(episode.get("title") or "", offscreen=True)
            li.setArt({"thumb": episode.get("thumb") or ""})
            li.setProperties({"facts": f"E{number}" + (f"  ·  {minutes} min" if minutes else ""), "episode": str(number),
                              "now": "1" if number == playing else "",
                              "watched": "1" if number in watched and number != playing else ""})
            items.append(li)
        if not items:
            return
        panel = open_panel("sd_episodes.xml", items, at, {"sd.title": f"Season {season}", "sd.count": str(len(items))})
        show_panel(panel)
        picked = panel.picked
        del panel
        if picked is None or self.done:
            return
        number = int(items[picked].getProperty("episode"))
        if number != playing:
            self.play_episode(meta, season, number, items[picked])

    def play_episode(self, meta: dict[str, Any], season: int, number: int, item: xbmcgui.ListItem) -> None:
        from modules.sources import Sources
        xbmc.executebuiltin("Dialog.Close(videoosd,true)")
        params = {"mode": "play_media", "mediatype": "episode", "tmdb_id": meta["tmdb_id"], "season": str(season),
                  "episode": str(number)}
        # the picked one, and nothing POV had lined up after this one
        self.state.update(nextep_play=True, picked=params)
        Sources.nextep_params.clear()
        Sources.nextep_params.insert(0, params)
        # the skin's hand-off cover while this one closes and the copies are looked for
        HOME.setProperty("sd.cw.title", meta.get("title") or "")
        HOME.setProperty("sd.cw.poster", meta.get("poster") or "")
        HOME.setProperty("sd.cw.facts", f"S{season} E{number}  ·  {item.getLabel()}")
        HOME.clearProperty("sd.pov.back")
        HOME.setProperty("sd.playcover", "1")
        self.player.stop()

    # --- sources ----------------------------------------------------------------------------------------------
    def copies(self) -> list[dict[str, Any]]:
        return [r for r in self.results if "Uncached" not in (r.get("cache_provider") or "")]

    def copy_item(self, copy: dict[str, Any]) -> xbmcgui.ListItem:
        name = (copy.get("display_name") or copy.get("name") or "").replace(".", " ").strip()
        li = xbmcgui.ListItem(name, offscreen=True)
        where = copy.get("debrid") or (copy.get("source") if copy.get("scrape_provider") != "external" else "") or ""
        extra = strip_tags(copy.get("extraInfo") or "").strip(" |").replace(" | ", "  ·  ")
        li.setProperties({"quality": str(copy.get("quality") or "SD"),
                          "facts": "  ·  ".join(x for x in (copy.get("size_label") or "", str(where), extra) if x),
                          "now": "1" if copy is self.current else ""})
        return li

    def sources(self) -> None:
        copies = self.copies()
        if not copies:
            return
        items = [self.copy_item(copy) for copy in copies]
        at = next((n for n, copy in enumerate(copies) if copy is self.current), 0)

        def choose(panel: Panel, picked: int) -> bool:
            """prepare the copy with the panel up; True closes it"""
            item = copies[picked]
            if item is self.current:
                return True
            panel.say("Preparing this source…")
            link = self.resolve(item)
            if link and not answers(link):
                link = None
            if self.done or panel.closing:
                return True
            if not link:
                panel.say("Source failed. Pick another.")
                xbmcgui.Dialog().notification("Source failed", "Still playing the one you had", xbmcgui.NOTIFICATION_INFO, 4000)
                return False
            panel.link, panel.item = link, item
            return True
        panel = open_panel("sd_sources.xml", items, at, {"sd.title": "Sources", "sd.count": str(len(items))}, choose)
        show_panel(panel)
        link, item, closing = panel.link, panel.item, panel.closing
        del panel
        if link and not closing and not self.done:
            self.swap(link, item)

    def resolve(self, item: dict[str, Any]) -> str | None:
        if "unrestricted_link" in item:
            return item["unrestricted_link"]
        from modules.debrid import Source
        try:
            return Source(item, self.player.meta).resolve_sources()
        except Exception as e:
            log(f"copy not resolved ({e})", xbmc.LOGWARNING)
            return None

    def swap(self, link: str, item: dict[str, Any]) -> None:
        player, state = self.player, self.state
        try:
            at = player.getTime()
        except RuntimeError as e:               # (it ended meanwhile)
            log(f"copy not switched ({e})")
            return
        old = self.link
        xbmc.executebuiltin("Dialog.Close(videoosd,true)")
        state["swap"] = True
        try:
            if self.begin(link, at):
                self.link, self.current = link, item
                chapters()
                player.meta["url"] = link
                player.subs_searched = False     # subtitles for the new copy
                log(f"switched copy at {int(at)} s")
            else:
                log("the new copy didn't start, back to the old one", xbmc.LOGWARNING)
                xbmcgui.Dialog().notification("Source failed", "Back to the one you were watching",
                                              xbmcgui.NOTIFICATION_INFO, 4000)
                self.begin(old, at)
        finally:
            state["swap"] = False

    def begin(self, link: str, at: float) -> bool:
        """play link from second at in this player; True once it plays"""
        player, state = self.player, self.state
        state.update(av=False, swap_error=False)
        li = player.make_listitem()
        li.setContentLookup(False)
        li.setLabel(player.title)
        try:
            from indexers.metadata import art_infodict
            from modules.settings import metadata_user_info
            li.setArt(art_infodict(player.meta, player.art_provider, metadata_user_info()))
        except Exception as e:                  # (POV's own code: the film plays without its pictures)
            log(f"no pictures for the new copy ({e})", xbmc.LOGDEBUG)
        li.setPath(link)
        li.setProperty("StartOffset", str(max(0, at - 1)))
        player.play(link, li)
        if not self.started():
            return False
        try:     # in case the offset wasn't taken
            if abs(player.getTime() - at) > 8:
                player.seekTime(max(0, at - 1))
        except RuntimeError as e:
            log(f"the new copy's place not checked ({e})")
        return True

    def started(self) -> bool:
        """does the new copy play? Waits for it (START_WAIT), or until Kodi gave up on it"""
        state, monitor, idle = self.state, xbmc.Monitor(), 0
        for n in range(START_WAIT * 5):
            if state["av"]:
                return True
            if state["swap_error"] or monitor.waitForAbort(0.2):
                return False
            # nothing playing and nothing opening for 2 s: Kodi gave up on it
            busy = xbmc.getCondVisibility("Player.HasMedia | Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)")
            idle = 0 if busy else idle + 1
            if n > 10 and idle > 10:
                return False
        return state["av"]


CHAPTERS_MAX = 99            # the skin knows this many (Includes_OSD.xml: OSD_BookmarkThumb)
MEMORY_FLOOR_MB = 450        # a picture is a full frame decoded in software: start one only with this much free
PICTURE_WAIT = 40            # seconds one picture may take before it's given up
KEEP = 600                   # chapter pictures kept on disk, the oldest go (each about 60 KB)


def kodi_encode(address: str) -> str:
    """the address as Kodi writes it in an image:// path (CURL::Encode): letters, digits and -_.!() as they are,
    everything else %xx in lower case. The same string is the picture's key in Kodi's texture cache."""
    out = []
    for byte in address.encode("utf-8"):
        c = chr(byte)
        out.append(c if c.isascii() and (c.isalnum() or c in "-_.!()") else f"%{byte:02x}")
    return "".join(out)


def chapter_base() -> str:
    """image://video@<the copy as dav / davs>/ or "" (a local file: Kodi's own pictures work; a link with headers:
    dav can't send them). Kodi makes a chapter's picture with its own decoder, but not from a web address
    (CDVDFileInfo::CanExtract turns http / https away as internet streams); as dav / davs, Kodi's web file system, the
    same file is opened as a file."""
    path = xbmc.getInfoLabel("Player.FilenameAndPath")
    scheme, _, rest = path.partition("://")
    if scheme.lower() not in ("http", "https") or "|" in path:
        return ""
    return "image://video@" + kodi_encode(("davs" if scheme.lower() == "https" else "dav") + "://" + rest) + "/"


def chapters() -> None:
    """a new copy plays: no pictures yet (Window(Home) sd.chap.<n>, set as each one is made)"""
    for n in range(1, CHAPTERS_MAX + 1):
        HOME.clearProperty(f"sd.chap.{n}")


def free_mb() -> int:
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except FileNotFoundError:
        log("free memory isn't known", xbmc.LOGDEBUG)
    return 10 ** 6       # not Linux: no way to tell, don't hold it back


def kodis_picture(url: str) -> str:
    """the name of Kodi's own copy of a picture, from its texture database; "" when it has none"""
    databases = sorted(glob.glob(xbmcvfs.translatePath("special://database/Textures*.db")))
    if not databases:
        return ""
    try:
        with closing(sqlite3.connect(f"file:{databases[-1]}?mode=ro", uri=True, timeout=2)) as db:
            row = db.execute("select cachedurl from texture where url=?", (url,)).fetchone()
    except sqlite3.Error as e:
        log(f"Kodi's pictures not looked up ({e})", xbmc.LOGDEBUG)
        return ""
    return row[0] or "" if row else ""


class ChapterPictures(threading.Thread):
    """the chapters' pictures for Chapters & bookmarks, as Nuvio makes them: one after another, from the chapter playing
    outwards, each shown as soon as it's made (sd.chap.<n>) and kept by Kodi, so the view opens with them next time.
    Kodi makes one when an image asks for it: a 1-pixel image on the video window asks, one at a time. The skin shows
    only finished ones - several asked for at once (the panel's every tile) ran the box out of memory."""
    def __init__(self, watch: Watch) -> None:
        super().__init__(daemon=True)
        self.watch = watch

    def open(self) -> bool:
        return xbmc.getCondVisibility("Window.IsVisible(videobookmarks)") and not self.watch.done

    def kept(self, n: int) -> str:
        """our own copy of chapter n's picture for this release: Kodi keys its copy by the link, and a debrid link is
        new every time the film is played"""
        release = (self.watch.current or {}).get("name") or ""
        tmdb = (getattr(self.watch.player, "meta", None) or {}).get("tmdb_id", "")
        if not release:
            return ""
        key = hashlib.sha1(f"{tmdb}|{release}".encode("utf-8")).hexdigest()[:16]
        return xbmcvfs.translatePath(f"special://profile/addon_data/plugin.video.ppgrid/chapters/{key}_{n}.jpg")

    def keep(self, url: str, n: int) -> str:
        """Kodi's picture, copied to our own (kept()); the oldest go past KEEP pictures"""
        dest = self.kept(n)
        cached = kodis_picture(url) if dest else ""
        if not cached:
            return url
        try:
            folder = os.path.dirname(dest)
            os.makedirs(folder, exist_ok=True)
            shutil.copyfile(xbmcvfs.translatePath("special://thumbnails/" + cached), dest)
            for old in sorted((os.path.join(folder, f) for f in os.listdir(folder)), key=os.path.getmtime)[:-KEEP]:
                os.remove(old)
        except OSError as e:
            log(f"chapter picture not kept ({e})", xbmc.LOGDEBUG)
            return url
        return dest

    def made_before(self, url: str, n: int) -> str:
        """the picture of chapter n from an earlier time: this release's, or this link's; "" when there is none"""
        mine = self.kept(n)
        if mine and os.path.exists(mine):
            return mine
        return self.keep(url, n) if kodis_picture(url) else ""

    def memory_free(self, monitor: xbmc.Monitor) -> bool:
        """is there enough of it for one more picture? Waits up to 20 s for it"""
        waited = 0
        while free_mb() < MEMORY_FLOOR_MB and self.open() and waited < 20:
            monitor.waitForAbort(1)
            waited += 1
        return free_mb() >= MEMORY_FLOOR_MB

    def make(self, url: str, monitor: xbmc.Monitor) -> bool | None:
        """Kodi makes the picture, as an image on the video window asks for it. True when it did, False when it didn't in
        PICTURE_WAIT, None when the film ended meanwhile"""
        window, asking = xbmcgui.Window(12005), xbmcgui.ControlImage(-10, -10, 1, 1, url)
        started = time.time()
        try:
            window.addControl(asking)
            while time.time() - started < PICTURE_WAIT and not kodis_picture(url):
                if monitor.waitForAbort(0.5) or self.watch.done:
                    return None
        finally:
            try:
                window.removeControl(asking)
            except RuntimeError as e:           # (the window went first)
                log(f"the asking image was gone ({e})", xbmc.LOGDEBUG)
        return bool(kodis_picture(url))

    def run(self) -> None:
        base = chapter_base()
        count = min(int(xbmc.getInfoLabel("Player.ChapterCount") or 0), CHAPTERS_MAX)
        if not base or count < 2:
            return
        now = int(xbmc.getInfoLabel("Player.Chapter") or 1)
        monitor, fails, made = xbmc.Monitor(), 0, 0
        for n in sorted(range(1, count + 1), key=lambda n: (n < now, abs(n - now))):
            if not self.open() or fails >= 3:
                break
            if HOME.getProperty(f"sd.chap.{n}"):
                continue
            url = f"{base}?chapter={n}"
            picture = self.made_before(url, n)
            if picture:
                HOME.setProperty(f"sd.chap.{n}", picture)
                continue
            if not self.memory_free(monitor):
                log(f"chapter pictures paused: {free_mb()} MB free")
                break
            done = self.make(url, monitor)
            if done is None:
                return
            if done:
                HOME.setProperty(f"sd.chap.{n}", self.keep(url, n))
                made, fails = made + 1, 0
            else:
                fails += 1
            monitor.waitForAbort(0.3)
        if made:
            log(f"chapter pictures: {made} made")


def answers(link: str) -> bool:
    """does the link's server send something? Kodi freezes while it opens one that doesn't, so this is asked first,
    with the old copy still playing"""
    url, _, options = str(link).partition("|")
    if not url.startswith("http"):
        return True
    headers = {"User-Agent": "Kodi", "Range": "bytes=0-1023", **dict(urllib.parse.parse_qsl(options))}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=8) as r:
            if (r.headers.get("Content-Type") or "").startswith("text/html"):
                raise ValueError("a web page")
            return bool(r.read(256))
    except Exception as e:
        log(f"the new copy's link doesn't answer ({type(e).__name__})", xbmc.LOGWARNING)
        return False


def playing_item(results: list[dict[str, Any]], resolved: dict[str, Any] | None, filename: str) -> dict[str, Any] | None:
    same = [r for r in results if r.get("name") == filename]
    for r in same:
        if r is resolved:
            return r
    return same[0] if same else None


def strip_tags(text: str) -> str:
    return re.sub(r"\[/?(?:B|I|COLOR)[^\]]*\]", "", text)


def watched_set(tmdb_id: int | str, season: int) -> set[int]:
    """the season's watched episodes, as POV has them"""
    try:
        from caches import watched_cache as ws
        from modules import settings
        info = ws.get_watched_info_tv(settings.watched_indicators())
        return {n for n in range(1, 100) if ws.get_watched_status_episode(info, str(tmdb_id), season, n)[0]}
    except Exception as e:
        log(f"no watched marks ({e})", xbmc.LOGDEBUG)
        return set()


def open_panel(xml: str, items: list[xbmcgui.ListItem], at: int, props: dict[str, str],
               choose: Callable[[Panel, int], bool] | None = None) -> Panel:
    from windows import location
    panel = Panel(xml, location)
    panel.setup(items, at, choose)
    for name, value in props.items():
        panel.setProperty(name, value)
    return panel


def show_panel(panel: Panel) -> None:
    """the panel over the player's controls, which hide but stay open (sd.osd.panel): Back lands on its button again"""
    HOME.setProperty("sd.osd.panel", "1")
    try:
        panel.doModal()
    finally:
        HOME.clearProperty("sd.osd.panel")


class Panel(xbmcgui.WindowXMLDialog):
    """a list at the right of the picture; OK picks, Back closes"""
    CLOSE = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP, xbmcgui.ACTION_PARENT_DIR)
    LIST = 2000

    def setup(self, items: list[xbmcgui.ListItem], at: int, choose: Callable[[Panel, int], bool] | None) -> None:
        self.items, self.at, self.choose = items, at, choose
        self.picked = self.link = self.item = None
        self.closing = self.busy = False

    def onInit(self) -> None:
        rows = self.getControl(self.LIST)
        rows.reset()
        rows.addItems(self.items)
        rows.selectItem(self.at)
        self.setFocusId(self.LIST)

    def say(self, text: str) -> None:
        self.setProperty("sd.status", text)

    def onAction(self, action: xbmcgui.Action) -> None:
        if action.getId() in self.CLOSE:
            self.closing = True
            self.close()
            if action.getId() == xbmcgui.ACTION_STOP:
                xbmc.executebuiltin("PlayerControl(Stop)")

    def onClick(self, control: int) -> None:
        if control != self.LIST or self.busy:
            return
        picked = self.getControl(self.LIST).getSelectedPosition()
        if self.choose is None:
            self.picked = picked
            self.close()
            return
        self.busy = True

        def work() -> None:
            done = True
            try:
                done = self.choose(self, picked)
            finally:
                self.busy = False
            if done:
                self.close()
        threading.Thread(target=work, daemon=True).start()
