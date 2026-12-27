"""Majan Custom's rows (skin.majan.custom, tools/make_mj_rows.py; grid.py's mj_row and mj_list routes).

    home     spot  the spotlight's five: well rated, unwatched, new ones each day (daylight.pool)
             cont  Continue watching: films and episodes (hub.continue_items)
             x1..  the user's Xperience layout, in its order (hub_live.py's layout.json; without a link, the collections
                   the helper ships with, as far as TMDb / Trakt can fill them): folders, or a list's titles
    movies   mspot tonight's surprise: twenty from the day's random draw from Trending / Popular (grid.py's surprise), unwatched
             m1..  POV's own Movies menu, one row per entry, in its order (with the user's changes to that menu)
    tv       tspot the same, series
             t1..  POV's own TV Shows menu; t18 Recently watched episodes
             (what was started, Next up and In progress, is only in Home's Continue watching)
    folder   f1..  one Xperience folder (Window(Home) mj.folder = its key): a row per list in it

One row loads at a time (Kodi 22 RC crashes when several add-on Pythons start together). The skin's timer takes the row
named in mj.next.<section>, sets mj.busy and the row's mj.key.<row>; begin() names the row after it, done() lets go.
On Window(Home), per row:  mj.r.<row>.title / .sub / .kind (folders | titles) / .no (01, 02 ...)   mj.n.<row> = how many
titles it got; a row with 0 is hidden by the skin.
"""
from __future__ import annotations

import datetime
import io
import os
import re
import struct
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode

import xbmc
import xbmcgui
import xbmcvfs

import daylight
from hub_rules import LOGO_NETWORK, native, streaming_service
from shared import HOME, NOOP, PLUGIN, POV_PLUGIN, Item, Params, log, tmdb_id_of, tmdb_image

SPOTLIGHT, SURPRISE, ROW, SEE_ALL_FROM = 5, 20, 20, 12
SLOTS = {"home": ("x", 24), "movies": ("m", 18), "tv": ("t", 18), "folder": ("f", 12)}     # as tools/make_mj_rows.py has them
HEROES = {"spot": "home", "mspot": "movies", "tspot": "tv"}
UNNAMED = (*HEROES, "cont")              # not one of the rows with a number and a name
FIRST = {**HEROES, "f1": "folder"}
SOURCES = {"trakt": "Trakt", "tmdb": "TMDb", "mdblist": "MDBList"}
NAMES = {"Up Coming": "Upcoming", "Because You Watched...": "Because you watched"}
LAST_EPISODES = "t18"
ROWS_AT = {"x": 9300, "m": 9410, "t": 9510, "f": 9610}      # tools/make_mj_rows.py: a row's list is that plus its number
CONTINUE, SHOW_SEASONS, SHOW_EPISODES, FILM_EPISODES = 9120, 9310, 9320, 9322      # other lists of the skin
shown = {"titles": 0}           # how many titles this call's row got: finish() and folder_items() add, done() tells the skin


def get(name: str) -> str:
    return HOME.getProperty(f"mj.{name}")


def put(name: str, value: str) -> None:
    if value:
        HOME.setProperty(f"mj.{name}", value)
    else:
        HOME.clearProperty(f"mj.{name}")


# ---- the rows of a section --------------------------------------------------------------------------------------------
def section(row: str) -> str:
    if row in UNNAMED:
        return HEROES.get(row, "home")
    return next((s for s, (letter, _n) in SLOTS.items() if re.fullmatch(letter + r"\d+", row)), "home")


def order(sec: str) -> list[str]:
    letter, last = SLOTS[sec]
    heroes = [hero for hero, its_section in HEROES.items() if its_section == sec]
    return [*heroes, *(["cont"] if sec == "home" else []), *(f"{letter}{n}" for n in range(1, last + 1))]


def used(row: str) -> bool:
    return row in UNNAMED or bool(get(f"r.{row}.title"))


def cat_row(title: str, typ: str, cat: str) -> dict[str, Any]:
    tv = typ == "series"
    which = urlencode({"t": typ, "c": cat})
    return {"title": title, "kind": "titles", "tv": tv, "list": which,
            "open": f"{PLUGIN}mode=mj_list&{which}&name={quote(title)}" + ("&media=tvshows" if tv else "")}


def lines() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Home's rows as Xperience has them, or the collections the helper ships with"""
    import hub
    import hub_live
    layout = hub_live.load() if hub.xp_base() else None
    if layout:
        return layout["lines"], layout.get("personal", {})
    return hub.hub()["collections"], None


def folders(line: dict[str, Any], personal: dict[str, Any]) -> list[tuple[dict[str, Any], str, str, list[list[Any]]]]:
    """a line's folders, with the lists that can be filled: [(folder, its name, its picture, its lists)]"""
    out = []
    for f in line.get("folders", []):
        name, art, tabs = f["title"], f.get("coverImageUrl") or "", f["tabs"]
        if f["personal"]:                       # follows what was watched: named by Xperience, or not there
            now = (personal or {}).get(f["key"])
            if not now or not now.get("label"):
                continue
            name, art = now["label"], now.get("art", "")
            tabs = [t for t, kind in zip(tabs, ("", "director", "writer")) if kind in now["tabs"]]
        elif personal is None:                  # no link
            tabs = [t for t in tabs if native(t[0], t[1])]
        if tabs:
            out.append((f, name, art, tabs))
    return out


def home_rows() -> list[dict[str, Any]]:
    rows, (all_lines, personal) = [], lines()
    for n, line in enumerate(all_lines):
        if line.get("row"):
            rows.append(cat_row(line["title"], *line["row"]))
            continue
        filled = folders(line, personal)
        if filled:
            rows.append({"title": line["title"], "kind": "folders", "sub": str(len(filled)), "list": f"line={n}"})
    return rows


def folder_rows() -> list[dict[str, str]]:
    all_lines, personal = lines()
    for line in all_lines:
        for f, _name, _art, tabs in folders(line, personal):
            if f["key"] != get("folder"):
                continue
            for name, value in logo(f, make=True).items():
                put(f"folder.{name}", value)
            return [{**cat_row(label, typ, cat), "sub": "TV shows" if typ == "series" else "Movies"} for typ, cat, label in tabs]
    return []


def logo(f: dict[str, Any], make: bool = False) -> dict[str, str]:
    """a streaming service's logo for the pages' header, as on Six Degrees: TMDb's, fitted to a dark page (hub.service_logo; make:
    fetch it when it isn't there yet), else Xperience's white one. logow = how wide it may be, so that a long, flat one and a
    square one look as big as each other: the skin has a place for each step of 20"""
    import hub
    service = streaming_service(f["tabs"])
    if not service:
        return {"logo": "", "logow": "", "xplogo": ""}
    path = os.path.join(hub.LOGOS, service + "_night.png")
    if make and service in LOGO_NETWORK:
        hub.service_logo(service)
    try:
        with open(path, "rb") as png:
            head = png.read(24)
        width, height = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        wide = min((5600 * width / height) ** 0.5, 48 * width / height)
        return {"logo": path, "logow": str(max(60, min(240, int(-(-wide // 20) * 20)))), "xplogo": ""}
    except (OSError, ZeroDivisionError):
        return {"logo": "", "logow": "", "xplogo": f.get("titleLogoUrl") or ""}


def words(name: str) -> str:
    """POV's menu names, written as the skin writes: Latest Releases -> Latest releases"""
    name = NAMES.get(name, name)
    return (name[:1] + name[1:].lower()).replace("tv shows", "TV shows")


def pov_rows(tv: bool) -> list[dict[str, str]]:
    from caches.navigator_cache import navigator_cache
    from modules.kodi_utils import local_string
    from modules.menu_lists import main_menus
    menu = "TVShowList" if tv else "MovieList"
    standard = {str(i.get("name")) for i in main_menus.get(menu, [])}
    rows, last = [], None
    for item in navigator_cache.currently_used_list(menu) or []:
        mode, name = item.get("mode", ""), local_string(item.get("name", ""))
        if str(item.get("name")) in standard:          # (a renamed one keeps its name)
            name = words(name)
        params = {k: v for k, v in item.items() if k not in ("iconImage", "isFolder")}
        row = {"title": name, "kind": "titles", "tv": tv, "open": POV_PLUGIN + urlencode({**params, "name": name}),
               "list": urlencode({k: v for k, v in params.items() if k != "name"})}
        if item.get("action") in ("in_progress_movies", "in_progress_tvshows"):      # Home's Continue watching has these
            continue
        if mode in ("build_movie_list", "build_tvshow_list"):
            row["tv"] = mode == "build_tvshow_list"
            row["sub"] = SOURCES.get(str(item.get("action", "")).split("_")[0], "Your history")
        elif mode == "navigator.because_you_watched":
            row.update(sub="Your history", open="")
        elif mode == "build_last_episode":
            last = {**row, "sub": "Your history"}
            continue
        else:                                   # (genres, years, networks: no titles. Next up, episodes in progress: Continue watching)
            continue
        rows.append(row)
    if not tv:
        return rows
    before_last = SLOTS["tv"][1] - 1
    return rows[:before_last] + [{}] * (before_last - len(rows)) + ([last] if last else [])


def publish(sec: str) -> None:
    """a section starts afresh: its rows' names, none of them loaded yet"""
    make = {"home": home_rows, "movies": lambda: pov_rows(False), "tv": lambda: pov_rows(True), "folder": folder_rows}
    rows = make[sec]()
    slots = [r for r in order(sec) if r not in UNNAMED]
    for n, slot in enumerate(slots):
        row = rows[n] if n < len(rows) else {}
        for name in ("title", "sub", "kind", "list", "open"):
            put(f"r.{slot}.{name}", row.get(name, ""))
        put(f"r.{slot}.tv", "1" if row.get("tv") else "")
    for slot in order(sec):
        put(f"n.{slot}", "")
    number(sec)


def number(sec: str) -> None:
    n = 0
    for row in order(sec):
        if row not in UNNAMED and used(row) and get(f"n.{row}") != "0":
            n += 1
            put(f"r.{row}.no", f"{n:02d}")


# ---- one after another -------------------------------------------------------------------------------------------------
def begin(row: str, key: str) -> None:
    shown["titles"] = 0
    if key != get(f"key.{row}"):
        return
    if row in FIRST and get(f"new.{FIRST[row]}"):       # (set by the skin: a new day, or a page just opened)
        put(f"new.{FIRST[row]}", "")
        publish(FIRST[row])
    sec = section(row)
    rows = order(sec)
    if get("busy") not in (row, ""):            # still at it from before a skin reload: another row has the turn now
        return
    first = next(r for r, s in FIRST.items() if s == sec)
    if get(f"new.{sec}"):                       # a row left over from before the section starts afresh: from the top
        put(f"next.{sec}", first)
        return
    after = rows[rows.index(row) + 1:] if row in rows else []
    # (the skin clears the keys of a section that starts afresh; its lists are empty then, whatever n.<row> still says)
    put(f"next.{sec}", next((r for r in after if used(r) and not (get(f"n.{r}") and get(f"key.{r}"))), ""))


def done(row: str, key: str) -> None:
    now = get(f"key.{row}")
    if key != now:                              # Home was loaded again meanwhile: the queue belongs to the row's next request
        if not now and get("busy") == row:      # (there is none yet: only the page it was on has gone)
            put("busy", "")
        return
    sec = section(row)
    put(f"n.{row}", str(shown["titles"]))
    number(sec)
    if sec == "folder" and shown["titles"]:
        place_folder_focus(str(ROWS_AT["f"] + int(row[1:])))
    if not get(f"next.{sec}"):                  # most of them empty (no internet?): again when Home opens next
        counts = [get(f"n.{r}") for r in order(sec) if used(r)]
        if sec != "folder" and counts.count("0") * 2 > len(counts):
            put("day", "")
    if get("busy") not in (row, ""):
        return
    if get(f"next.{sec}") == row:               # begin() failed: not the same row again and again
        put(f"next.{sec}", "")
    if get("again.row") and not get("next.home"):
        put("next.home", get("again.row"))
        put("again.row", "")
    if get("busy") in (row, ""):
        put("busy", "")


def place_folder_focus(control: str) -> None:
    """a folder's row is in: the page puts its focus there if you were in it before, or on the first row that has titles"""
    back = get("folder.back")
    if back != control and (back or get("folder.placed")):
        return
    put("folder.placed", "1")
    put("folder.at", str(max(0, int(get("folder.pos") or 1) - 1)) if back == control else "0")
    put("folder.ready", control)


def row_of(control: int) -> str:
    """the row whose list has this number; "" for a page's list"""
    if control == CONTINUE:
        return "cont"
    last = dict(SLOTS.values())
    return next((f"{letter}{control - at}" for letter, at in ROWS_AT.items() if 0 < control - at <= last[letter]), "")


def marked(control: str, typ: str, tmdb: str) -> None:
    """a title in that list was marked (the skin's long press): the list again, Continue watching too"""
    now = datetime.datetime.now().strftime("%H%M%S")
    cid = int(control) if control.isdigit() else 0
    if cid in (SHOW_SEASONS, SHOW_EPISODES):    # the show page: from the top, back to the same place (as after playing something)
        for name, label in (("s", f"Container({SHOW_SEASONS}).CurrentItem"), ("season", f"Container({SHOW_EPISODES}).ListItem.Season"),
                            ("e", f"Container({SHOW_EPISODES}).CurrentItem")):
            HOME.setProperty(f"sd.series.back.{name}", xbmc.getInfoLabel(label))
        HOME.setProperty("sd.series.focus", str(cid))
        HOME.setProperty("sd.series.stamp", f"{tmdb}.{now}")
        put("played", "1")
        return
    row = row_of(cid)
    if not row:                                 # a page's list; Home's Continue watching when Home opens next
        put(f"again.{cid}", now)
        if typ in ("movie", "episode") and cid == FILM_EPISODES:
            put("again.9300", now)
        put("played", "1")
        return
    if row != "cont" and typ != "tvshow":
        put("again.row", "cont")                # (after this one: done)
    put(f"next.{section(row)}", row)


PICK = "Press OK and the row runs, slows down and stops at one of its titles."


def finish(row: str, items: list[Item]) -> list[Item]:
    """what a row shows of a list: its first titles, then See all"""
    items = list(items)[:ROW]
    shown["titles"] += len(items)
    url = get(f"r.{row}.open")
    if url and len(items) >= SEE_ALL_FROM:
        li = xbmcgui.ListItem("See all")
        li.setProperties({"terminus": "yes", "open": url})
        whole_list(li, row, url)
        items.append((NOOP, li, False))
        import moments
        if row != LAST_EPISODES and moments.on():
            li = xbmcgui.ListItem("Pick one for me")
            li.setProperties({"terminus": "yes", "pick": "yes", "plotline": PICK})
            li.getVideoInfoTag().setPlot(PICK)
            items.append((NOOP + "&pick=1", li, False))
    return items


# ---- the whole list: See all, a genre, a folder with one list (the skin's Custom_1160_Grid.xml) ------------------------
PAGE = 20
lengths = {}                    # list -> how many titles each of its own pages has (this Python is kept between calls)


def whole_list(li: xbmcgui.ListItem, row: str, url: str, title: str = "", kicker: str = "") -> None:
    """what the skin needs to open it as pages of 20; nothing for POV's other menus (they open in Kodi's own window)"""
    params = dict(parse_qsl(url.partition("?")[2]))
    mode = params.pop("mode", "")
    if mode == "mj_list":
        tv = params.get("t") == "series"
        base = {"t": params.get("t"), "c": params.get("c")}
    elif mode in ("build_movie_list", "build_tvshow_list") and params.get("action"):
        tv = mode == "build_tvshow_list"
        base = {**{k: v for k, v in params.items() if k not in ("name", "iconImage", "new_page")}, "run": mode}
    else:
        return
    if tv:
        base["media"] = "tvshows"
    kind = "TV shows" if tv else "Movies"
    in_folder = bool(row) and section(row) == "folder"
    sub = get(f"r.{row}.sub") if row and not in_folder else ""
    title = title or get(f"r.{row}.title")
    sub = kind if kicker or in_folder else sub
    li.setProperties({"grid": PLUGIN + "mode=mj_page&" + urlencode(base), "gridtitle": title,
                      "gridkicker": kicker or (get("folder.title") if in_folder else "") or kind,
                      "gridsub": "" if sub.lower() in title.lower() else sub})
    if in_folder:
        li.setProperties({f"grid{k}": get(f"folder.{k}") for k in ("logo", "logow", "xplogo")})


def person_list(li: xbmcgui.ListItem, person: str, name: str, tv: bool) -> None:
    """See all of someone's films or shows"""
    base = {"person": person}
    if tv:
        base["media"] = "tvshows"
    li.setProperties({"grid": PLUGIN + "mode=mj_page&" + urlencode(base), "gridtitle": name, "gridkicker": "",
                      "gridsub": "TV shows" if tv else "Movies"})


def cut(key: str, page: int, fetch: Callable) -> tuple[list[dict[str, Any]], bool, int]:
    """page n, 20 titles, of a list whose own pages are of any length (POV: 20 from TMDb, up to 250 from Trakt, the user's
    own number for the personal ones). fetch(n) -> (titles, is there a page after it). -> (titles, more, how many in all or 0)"""
    known = lengths.setdefault(key, [])
    if page == 1:
        known.clear()
    start, out, more = (page - 1) * PAGE, [], True
    n = at = 0                  # POV's page n, and how many titles come before it
    while more and len(out) < PAGE:
        n += 1
        if n < len(known) and at + known[n - 1] <= start:       # (not the last one known: what follows it isn't known)
            at += known[n - 1]
            continue
        titles, more = fetch(n)
        if not titles:
            more = False
        known[n - 1:n] = [len(titles)]
        out += titles[max(0, start - at):]
        at += len(titles)
    return out[:PAGE], more or len(out) > PAGE, 0 if more else at


def page_done(slot: str, page: int, more: bool, total: int, pages: int) -> None:
    """tell the skin: this panel has page n, is there one before and after it, how many in all (when that is known)"""
    panel = int(slot)
    if get(f"g.p.{panel}") != str(page):        # turned on in the meantime
        return
    put(f"g.next.{panel}", str(page + 1) if more else "")
    put(f"g.prev.{panel}", str(page - 1) if page > 1 else "")
    if total:
        pages = -(-total // PAGE)
        if pages <= 99:                         # ("20,001 titles", as TMDb counts a whole genre, helps nobody)
            put("g.total", str(total))
    if pages and pages <= 99:
        put("g.pages", str(max(pages, page + 1 if more else page)))
    put(f"g.at.{panel}", str(page))
    if more and page == 1 and get("g.cur") == str(panel):       # as the list opens: page 2 after page 1, not beside it
        put(f"g.p.{(panel + 1) % 3}", "2")


# ---- what goes in them ------------------------------------------------------------------------------------------------
def spec(row: str) -> dict[str, str]:
    return dict(parse_qsl(get(f"r.{row}.list")))


def spotlight() -> list[int]:
    """more than it shows: watched ones and those without a picture drop out"""
    return daylight.pool("majan spotlight", 14, shortest=60, longest=None)


def folder_items(n: int) -> list[Item]:
    all_lines, personal = lines()
    out = []
    for f, name, art, tabs in folders(all_lines[n], personal):
        li = xbmcgui.ListItem(name)
        li.setArt({"thumb": art, "icon": art})
        if len(tabs) == 1:                      # one list: straight to it
            li.setProperty("open", cat_row(name, tabs[0][0], tabs[0][1])["open"])
            whole_list(li, "", li.getProperty("open"), name)
            li.setProperties({f"grid{k}": v for k, v in logo(f).items()})
        else:
            li.setProperty("folder", f["key"])
            li.setProperties(logo(f))
        out.append((NOOP + "&key=" + f["key"], li, False))
    shown["titles"] += len(out)
    return out


def because_watched(params: Params, build: Callable[[list[str]], list[Item]]) -> list[Item]:
    """POV's Because you watched as those titles (build(ids) = POV's items), each opening what POV suggests from it"""
    from menus import navigator
    offered, real = [], navigator.add_item
    navigator.add_item = lambda _handle, url, _li, folder=True: offered.append(url) if folder else None
    try:
        nav = navigator.Navigator(dict(params))
        nav._end_directory = lambda: None
        nav.because_you_watched()
    finally:
        navigator.add_item = real
    urls = {}
    for url in offered:
        tmdb = dict(parse_qsl(url.partition("?")[2])).get("tmdb_id")
        if tmdb and len(urls) < ROW:
            urls.setdefault(str(tmdb), url)
    items = build(list(urls))
    for _path, li, _folder in items:
        li.setProperty("open", urls.get(str(tmdb_id_of(li)), ""))
        whole_list(li, "", li.getProperty("open"), li.getLabel(), "Because you watched")
    return items


LOGO_BOX = (672, 270)           # twice the skin's 336 x 135: sharp in 4K
LOGO_DIR = "special://profile/addon_data/plugin.video.ppgrid/titles/"
TITLE_FONT = "special://home/addons/skin.majan.custom/fonts/MajanDisplay-ExtraBold.ttf"
TITLE_SIZE, TITLE_WIDTH = 64, 704 * 0.98        # the skin's display_64 and spot_text_w (a little to spare)
widths = {}                     # character -> its width at that size


def read_widths() -> None:
    """the title font's own widths: its cmap (format 4) and hmtx tables"""
    with open(xbmcvfs.translatePath(TITLE_FONT), "rb") as f:
        font = f.read()

    def u16(at: int) -> int:
        return struct.unpack_from(">H", font, at)[0]

    def u16s(at: int, n: int) -> tuple[int, ...]:
        return struct.unpack_from(f">{n}H", font, at)

    def u32(at: int) -> int:
        return struct.unpack_from(">I", font, at)[0]

    tables = {font[at:at + 4]: u32(at + 8) for at in range(12, 12 + 16 * u16(4), 16)}
    em, metrics, hmtx = u16(tables[b"head"] + 18), u16(tables[b"hhea"] + 34), tables[b"hmtx"]
    cmap = tables[b"cmap"]
    subtables = [cmap + u32(cmap + 8 + 8 * i) for i in range(u16(cmap + 2))]
    sub = next(at for at in subtables if u16(at) == 4)
    n = u16(sub + 6) // 2                       # its segments: runs of characters, each with a way to its glyphs
    ends, starts = u16s(sub + 14, n), u16s(sub + 16 + 2 * n, n)
    deltas, offsets = u16s(sub + 16 + 4 * n, n), u16s(sub + 16 + 6 * n, n)
    for i in range(n):
        for c in range(starts[i], min(ends[i], 0xFFFE) + 1):
            glyph = c
            if offsets[i]:
                glyph = u16(sub + 16 + 6 * n + 2 * i + offsets[i] + 2 * (c - starts[i]))
                if not glyph:
                    continue
            glyph = (glyph + deltas[i]) & 0xFFFF
            widths[chr(c)] = u16(hmtx + 4 * min(glyph, metrics - 1)) * TITLE_SIZE / em


def two_lines(title: str) -> str:
    """a spotlight's title, cut to two lines with a "…" when it needs more (Kodi's text boxes only cut)"""
    if not widths:
        read_widths()

    def fits(text: str) -> bool:
        lines, at = 1, 0.0
        for word in text.split():
            wide = sum(widths.get(c, TITLE_SIZE) for c in word)
            space = widths.get(" ", 0) if at else 0
            if at and at + space + wide > TITLE_WIDTH:
                lines, at, space = lines + 1, 0.0, 0
            at += space + wide
        return lines <= 2

    if fits(title):
        return title
    parts = title.split()
    while len(parts) > 1 and not fits(" ".join(parts).rstrip(" ,;:-–—&") + "…"):
        parts.pop()
    return " ".join(parts).rstrip(" ,;:-–—&") + "…"


def short_titles(items: list[Item]) -> None:
    for _path, li, _folder in items:
        try:
            li.setProperty("shorttitle", two_lines(li.getVideoInfoTag().getTitle() or li.getLabel()))
        except (OSError, KeyError, StopIteration, struct.error) as e:   # (another font, or none: the skin shows the whole title)
            log(f"the title font can't be measured ({type(e).__name__})")
            return


def find_logo(kind: str, tmdb: str, lang: str) -> dict[str, str]:
    """TMDb's drawing of a title's name, as on its poster: in your language, else English, else one without a language"""
    from indexers.tmdb_api import get_tmdb
    data = get_tmdb(f"/3/{kind}/{tmdb}/images?include_image_language={lang},en,null")
    if not isinstance(data, dict):
        raise RuntimeError("no answer")                                # (so that it isn't kept)
    logos = [x for x in data.get("logos") or [] if x.get("file_path")]
    order = [lang, "en", None]
    logos.sort(key=lambda x: order.index(x.get("iso_639_1")) if x.get("iso_639_1") in order else 3)       # (best voted first within one)
    return {"path": logos[0]["file_path"] if logos else ""}


def fit_logo(path: str) -> str:
    """a logo without the empty space around it (it would sit too far from the edges) and as large as it is shown: small, so that it
    changes together with the picture. Made once, in LOGO_DIR. No Pillow (Android, Windows ...): TMDb's own"""
    path = re.sub(r"\.svg$", ".png", path)
    name = path.strip("/")
    mine = xbmcvfs.translatePath(LOGO_DIR + name)
    if os.path.exists(mine):
        os.utime(mine)                                                  # (still in use: tidy_logos)
        return LOGO_DIR + name
    try:
        from PIL import Image
        with urllib.request.urlopen(tmdb_image(path, "original"), timeout=8) as answer:
            img = Image.open(io.BytesIO(answer.read())).convert("RGBA")
        drawn = img.getchannel("A").point(lambda a: 255 if a > 128 else 0).getbbox()    # (None when it is empty: all of it)
        img = img.crop(drawn)
        img.thumbnail(LOGO_BOX, Image.LANCZOS)
        os.makedirs(os.path.dirname(mine), exist_ok=True)
        img.save(mine + ".new", "PNG")
        os.replace(mine + ".new", mine)
        return LOGO_DIR + name
    except Exception as e:                      # (no Pillow, no answer, a picture it can't read)
        log(f"a title's lettering is TMDb's own ({type(e).__name__})", xbmc.LOGDEBUG)
        return tmdb_image(path, "w500")


def tidy_logos(days: int = 30) -> None:
    """throw away the ones not shown for a month"""
    folder = xbmcvfs.translatePath(LOGO_DIR)
    try:
        for name in os.listdir(folder):
            if time.time() - os.path.getmtime(folder + name) > days * 86400:
                os.remove(folder + name)
    except FileNotFoundError:                   # (none made yet, or another call was first)
        return
    except OSError as e:
        log(f"old letterings not removed ({e})")


def title_logos(items: list[Item], tv: bool) -> None:
    """the spotlights' titles in their own lettering (art clearlogo), for the bottom corner of the picture; which one is kept for a week"""
    from caches.main_cache import cache_object
    from modules import settings
    kind, lang = "tv" if tv else "movie", settings.get_language().split("-")[0]

    def one(item: tuple[str, xbmcgui.ListItem, bool]) -> None:
        li = item[1]
        try:
            tmdb = tmdb_id_of(li)
            path = cache_object(find_logo, f"mj_logo_{kind}_{tmdb}_{lang}", [kind, tmdb, lang], expiration=168)["path"]
            if path:
                li.setArt({"clearlogo": fit_logo(path)})
        except Exception as e:                                          # (the title is beside the picture anyway)
            log(f"no lettering for a title ({type(e).__name__})", xbmc.LOGDEBUG)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, items))
    tidy_logos()


def tidy_episodes(items: list[Item]) -> None:
    """POV writes "SHOW: 1x02 - Title" as an episode's title; the cards have the show and the number already"""
    for _path, li, _folder in items:
        tag = li.getVideoInfoTag()
        title = re.sub(r"^.*?\d+x\d+ - ", "", re.sub(r"\[/?[A-Z]+[^\]]*\]", "", tag.getTitle()))
        tag.setTitle(title)
        li.setLabel(title)
