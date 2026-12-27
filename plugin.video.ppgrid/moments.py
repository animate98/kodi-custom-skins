"""Majan's "Moments" (the skin's tools/make_mj_moments.py): what its rows know besides POV's own facts.

on       whether the skin has them (its Moments_On): without, nothing here runs
seen     a watched title: when that was, in words ("You watched this in October"), from the service POV is set to
glow     a folder's card: its colours as a soft light, for the page behind it (made once, in GLOW_DIR)
pick     "Pick one for me": the row runs, slows down and stops at one of its titles
"""
from __future__ import annotations

import datetime
import glob
import hashlib
import io
import os
import random
import sqlite3
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import xbmc
import xbmcgui
import xbmcvfs

from shared import HOME, Item, log

GLOW_DIR = "special://profile/addon_data/plugin.video.ppgrid/glows/"
MONTHS = "January February March April May June July August September October November December".split()


def on() -> bool:
    return xbmc.getCondVisibility("Skin.HasSetting(majan.moments) + !Skin.HasSetting(majan.reducemotion)")


def read_only(database: str) -> closing[sqlite3.Connection]:
    """a connection to one of Kodi's or POV's databases, closed when the with block ends"""
    return closing(sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=2))


def words(day: datetime.date, today: datetime.date | None = None) -> str:
    """a date as you would say it"""
    today = today or datetime.date.today()
    ago = (today - day).days
    if ago < 0:
        return ""
    if ago < 2:
        return ("today", "yesterday")[ago]
    if ago < 7:
        return "on " + day.strftime("%A")
    if (day.year, day.month) == (today.year, today.month):
        return f"on {day.day} {MONTHS[day.month - 1]}"
    return f"in {MONTHS[day.month - 1]}" + (f" {day.year}" if day.year != today.year else "")


def seen(items: list[Item], tv: bool) -> None:
    """POV's own copy of what was watched: a film's date, a series' last episode"""
    from modules import kodi_utils, settings
    path = xbmcvfs.translatePath(kodi_utils.get_database(settings.watched_indicators()))
    kind = "episode" if tv else "movie"
    try:
        with read_only(path) as db:
            days = {str(i): when for i, when in db.execute(
                "SELECT media_id, MAX(last_played) FROM watched_status WHERE db_type = ? GROUP BY media_id", (kind,))}
    except sqlite3.Error as e:
        log(f"when titles were watched isn't known ({e})")
        return
    for _path, li, _folder in items:
        tag = li.getVideoInfoTag()
        when = days.get(str(li.getUniqueID("tmdb") or tag.getUniqueID("tmdb")))
        if not when or not tv and not tag.getPlayCount():
            continue
        try:
            said = words(datetime.date.fromisoformat(when[:10]))
        except ValueError:
            continue
        if said:
            li.setProperty("seen", f"You last watched this {said}" if tv else f"You watched this {said}")


def kodis_copy(url: str) -> None:
    """the picture as Kodi keeps it (JPEG or PNG, whatever it came as: this Pillow may not read WebP). None before it was first shown"""
    found = glob.glob(xbmcvfs.translatePath("special://database/Textures*.db"))
    if not found:
        return None
    try:
        with read_only(max(found, key=os.path.getmtime)) as db:
            row = db.execute("SELECT cachedurl FROM texture WHERE url = ?", (url,)).fetchone()
    except sqlite3.Error as e:
        log(f"Kodi's pictures not looked up ({e})", xbmc.LOGDEBUG)
        return None
    path = row and xbmcvfs.translatePath("special://thumbnails/" + row[0])
    return path if path and os.path.exists(path) else None


def make_glow(url: str) -> str:
    """the picture's strongest colours, far out of focus. Without Pillow: none, and the page stays dark"""
    name = hashlib.md5(url.encode()).hexdigest() + "-1.jpg"
    mine = xbmcvfs.translatePath(GLOW_DIR + name)
    if os.path.exists(mine):
        return GLOW_DIR + name
    from PIL import Image, ImageChops, ImageFilter
    kept = kodis_copy(url)
    if kept:
        img = Image.open(kept).convert("RGB")
    else:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Kodi"}), timeout=6) as answer:
            img = Image.open(io.BytesIO(answer.read())).convert("RGB")
    img = img.resize((96, 54), Image.LANCZOS)
    chroma = img.convert("HSV").getchannel("S").point(lambda s: 60 + s * 195 // 255)      # (greys count less: letters, black)
    img = ImageChops.multiply(img, Image.merge("RGB", (chroma,) * 3))
    img = img.filter(ImageFilter.GaussianBlur(14))
    top = max(hi for _lo, hi in img.getextrema()) or 1
    img = img.point(lambda v: min(255, int(v * 180 / top)))
    img = img.resize((960, 540), Image.BICUBIC).filter(ImageFilter.GaussianBlur(48))
    grain = Image.effect_noise(img.size, 3).point(lambda v: min(4, max(0, v - 126)))        # (no steps in the dark parts)
    img = ImageChops.add(img, Image.merge("RGB", (grain,) * 3))
    os.makedirs(os.path.dirname(mine), exist_ok=True)
    img.save(mine + ".new", "JPEG", quality=95)
    os.replace(mine + ".new", mine)
    return GLOW_DIR + name


def glows(items: list[Item]) -> None:
    def one(item: tuple[str, xbmcgui.ListItem, bool]) -> None:
        li = item[1]
        art = li.getArt("thumb")
        if not art.startswith("http"):
            return
        try:
            li.setProperty("glow", make_glow(art))
        except Exception as e:                  # (no Pillow, no answer, a picture it can't read: the page stays dark)
            log(f"no light for a folder ({type(e).__name__})", xbmc.LOGDEBUG)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, items))


def pick(cid: str) -> None:
    """over the row to its first title, then forward and ever slower to the one it stops at. Any key ends it"""
    monitor = xbmc.Monitor()

    def number(what: str) -> int:
        return int(xbmc.getInfoLabel(f"Container({cid}).{what}") or 0)

    def has_focus() -> bool:
        return xbmc.getCondVisibility(f"Control.HasFocus({cid})")

    if not cid.isdigit() or HOME.getProperty("mj.busy") or HOME.getProperty("mj.pick") or not has_focus():
        return
    count = number("NumItems") - 2              # (without See all and this card itself)
    if count < 2:
        return
    last = HOME.getProperty(f"mj.picked.{cid}")
    stop = random.choice([i for i in range(1, count + 1) if str(i) != last])
    HOME.setProperty(f"mj.picked.{cid}", str(stop))
    at = number("CurrentItem")
    if stop > 6:                                # back to the first one, then forward to it
        way = [*range(at - 1, 0, -1), *range(2, stop + 1)]
    else:
        way = list(range(at - 1, stop - 1, -1))
    slowing = (0.09, 0.11, 0.15, 0.2, 0.28, 0.38)       # seconds on each of the last ones
    HOME.setProperty("mj.pick", "1")                    # (the page waits with its scene until the row stands)
    try:
        for n, place in enumerate(way):
            xbmc.executebuiltin(f"Control.Move({cid},{place - at})", True)
            left = len(way) - 1 - n
            if monitor.waitForAbort(slowing[-1 - left] if left < len(slowing) else 0.05):
                return
            at = number("CurrentItem")
            if at != place or not has_focus():
                return
    finally:
        HOME.clearProperty("mj.pick")
