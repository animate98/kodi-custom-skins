"""Home, laid out as the user's Xperience is: its rows, folders, tabs and covers, in its order, below Continue Watching.

The layout is in Xperience's feed for the Fusion app, at the user's own link (fusion/widgets.json beside manifest.json):
  collection.row   a collection: its folders, each with a cover and its catalogs in tab order
  row.classic      a plain row of titles
It has no backdrops or logos for the folders: those come from the same place as the cover (hub.json "art").

sync() (service.py: at startup, every 3 hours, and when the link changes) reads it and keeps:
  addon_data/.../layout.json             what Home shows; hub.hub() reads it in place of resources/hub.json
  the skin's Includes_HomeHub.xml        built again by hub_build.py, as the skin's own tools build it (only when the
                                         layout changed, or an update put the shipped one back)
  Window(Home) sd.row.* / sd.hub.*       what changes often: the rows' titles, the "recently watched" folders
A new Includes_HomeHub.xml shows once the skin reloads: reload() does that when nobody is using Home.
Without a link, or when Xperience can't be reached, Home stays as it is.
Majan Custom reads layout.json itself (majan.py): it is kept without Six Degrees too, and Majan's rows start afresh when
Home opens next.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

import xbmc
import xbmcvfs

import hub
import hub_build
from shared import DATA, HOME, NETWORK_ERRORS, log, read_json, write_whole

LAYOUT = os.path.join(DATA, "layout.json")
SKIN = "skin.sixdegrees.custom"
XML = xbmcvfs.translatePath(f"special://home/addons/{SKIN}/1080i/Includes_HomeHub.xml")
SHIPPED = os.path.join(DATA, "hub_shipped.xml")     # the skin's own, for when the link is taken out
FIX = os.path.join(os.path.dirname(hub.HUB), "hub_fix.json")
COVER = re.compile(r"^(https://cdn\.xperience-app\.com/covers/)([^/]+)/([a-z_]+)\.([A-Za-z0-9_-]+)\.(webp|png|jpg)")
RECENT = re.compile(r"recs_recent_(\d+)_(?:(director|writer)_)?(movies|series)$")
PERSONAL, LINES = 10, 40
TYPES = {"movie": "Movies", "series": "Series"}
OURS = "built on this device"       # in the skin's file once it is made here
PERSONAL_KINDS = ("", "director", "writer")     # a personal folder's tabs, in order
pending = False             # a new Includes_HomeHub.xml waits for the skin to reload


def feed() -> list[dict[str, Any]] | None:
    """Xperience's layout, or None. The answer carries the link in every row: it isn't kept on disk as it came"""
    try:
        req = urllib.request.Request(f"{hub.xp_base()}/fusion/widgets.json", headers={"User-Agent": "Kodi"})
        with urllib.request.urlopen(req, timeout=30) as r:
            answer = json.loads(r.read().decode("utf-8"))
        return answer.get("widgets") or None
    except (AttributeError, *NETWORK_ERRORS) as e:      # (only its kind: the text can hold the user's link)
        log(f"no layout from Xperience ({type(e).__name__})")
        return None


def exists(url: str, memo: dict[str, bool]) -> bool:
    """is there a picture at this address? Kept in memo, unless there was no answer: then it is asked again next time"""
    if url in memo:
        return memo[url]
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Kodi"})
        with urllib.request.urlopen(req, timeout=8) as r:
            memo[url] = r.status == 200
    except urllib.error.HTTPError as e:
        if e.code not in (403, 404):
            return False
        memo[url] = False
    except NETWORK_ERRORS as e:
        log(f"a cover's picture not looked up ({type(e).__name__})", xbmc.LOGDEBUG)
        return False
    return memo[url]


def art(cover: str, shipped: dict[str, Any], memo: dict[str, bool]) -> tuple[str, str]:
    """(backdrop, logo) for a folder's cover"""
    m = COVER.match(cover or "")
    if not m:
        return cover, ""
    base, _style, kind, name, _ext = m.groups()
    known = shipped["art"]["known"].get(f"{kind}.{name}")
    if known:
        return known[0] or cover, known[1]
    styles = shipped["art"]["usual"].get(kind, ["default", "default"])

    def first_there(style: str, what: str, otherwise: str) -> str:
        urls = (f"{base}{s}/{kind}.{name}.{what}.webp" for s in dict.fromkeys([style, "default"]) if s)
        return next((url for url in urls if exists(url, memo)), otherwise)
    return first_there(styles[0], "backdrop", cover), first_there(styles[1], "logo", "")


def catalog_of(data_source: dict[str, Any]) -> list[str] | None:
    """[type, catalogId] of one of the feed's catalogs, or None"""
    if data_source.get("kind") != "addonCatalog":
        return None
    payload = data_source.get("payload") or {}
    typ, _, cat = str(payload.get("catalogId", "")).rpartition("::")
    typ = typ or payload.get("type")
    return [typ, cat] if typ in TYPES and re.fullmatch(r"[A-Za-z0-9_.\-]+", cat) else None


def folders_of(items: list[dict[str, Any]], line_no: int, names: dict[str, str], shipped: dict[str, Any],
               memo: dict[str, bool]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """a collection's folders, and what is known of its personal ones: {key: {"label", "art", "tabs"}}"""
    folders, personal, recent = [], {}, None
    for it in items:
        catalogs = [c for c in map(catalog_of, it.get("dataSources") or []) if c][:hub_build.TABS_MAX]
        if not catalogs:
            continue
        followed = RECENT.match(catalogs[0][1])
        if followed:                        # follows what was watched: these are made below
            recent = catalogs[0][0]
            personal[f"c{line_no}f{int(followed.group(1)) - 1}"] = {
                "label": it.get("title") or "", "art": it.get("imageURL") or "",
                "tabs": [(RECENT.match(c[1]) or followed).group(2) or "" for c in catalogs]}
            continue
        folder = {"title": (it.get("title") or "").strip(), "catalogs": catalogs, "personal": False,
                  "coverImageUrl": it.get("imageURL") or ""}
        folder["heroBackdropUrl"], folder["titleLogoUrl"] = art(folder["coverImageUrl"], shipped, memo)
        folder["tabs"] = hub_build.tab_labels(folder, names)
        folders.append(folder)
    if recent:                              # always the ten: which of them show is up to personal (no reload)
        kind = "movies" if recent == "movie" else "series"
        for i in range(PERSONAL):
            folder = {"title": "", "personal": True, "key": f"c{line_no}f{i}",
                      "catalogs": [[recent, f"recs_recent_{i + 1}_{x}{kind}"] for x in ("", "director_", "writer_")]}
            folder["tabs"] = hub_build.tab_labels(folder, names)
            folders.insert(i, folder)
    for i, folder in enumerate(folders):
        folder.setdefault("key", f"c{line_no}f{i}")
        folder.pop("catalogs")
    return folders, personal


def lines_of(widgets: list[dict[str, Any]], names: dict[str, str], shipped: dict[str, Any],
             memo: dict[str, bool]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """the feed as Home's lines (hub_build.py), and the personal folders' words and art"""
    lines, personal = [], {}
    for widget in widgets:
        data_source = widget.get("dataSource") or {}
        line = {"title": (widget.get("title") or "").strip(), "colour": hub_build.COLOURS[len(lines) % len(hub_build.COLOURS)]}
        if widget.get("type") == "collection.row":
            items = (data_source.get("payload") or {}).get("items") or []
            folders, followed = folders_of(items, len(lines), names, shipped, memo)
            personal.update(followed)
            if not folders:
                continue
            line["folders"] = folders
        elif widget.get("type") == "row.classic" and catalog_of(data_source):
            line["row"] = catalog_of(data_source)
        else:
            continue
        lines.append(line)
    seen = [line["title"] for line in lines]
    for line in lines:                      # "For You" twice: For You Movies, For You Series
        if line.get("row") and seen.count(line["title"]) > 1:
            line["title"] += f" {TYPES[line['row'][0]]}"
    return lines[:LINES], personal


def load() -> Any:
    return read_json(LAYOUT)


def put(name: str, value: str) -> None:
    if value:
        HOME.setProperty(name, value)
    else:
        HOME.clearProperty(name)


def show(layout: dict[str, Any]) -> None:
    """what doesn't need a reload: the personal folders and the rows' titles, on Window(Home)"""
    for n, line in enumerate(layout["lines"], 1):       # (Continue Watching is line 0)
        for folder in line.get("folders", []):
            if not folder["personal"]:
                continue
            key, now = folder["key"], layout["personal"].get(folder["key"], {})
            put(f"sd.hub.{key}.label", now.get("label", ""))
            put(f"sd.hub.{key}.art", now.get("art", ""))
            for t, kind in enumerate(PERSONAL_KINDS):
                put(f"sd.hub.{key}.tab{t}", folder["tabs"][t][2] if now and kind in now["tabs"] else "")
        if line.get("row"):
            typ, cat = line["row"]
            rows = layout.get("titles", {}).get(f"{typ}|{cat}", [])
            for i in range(hub_build.ROW):
                title = rows[i] if i < len(rows) else {}
                for name in ("label", "art", "logo", "year", "facts", "go"):
                    put(f"sd.row.{n}.{i}.{name}", title.get(name, ""))


def titles(typ: str, cat: str) -> list[dict[str, str]]:
    """a row's titles as Home shows them, from Xperience's own facts"""
    out = []
    for m in hub.xp_metas(typ, cat, 1):
        given_id = str(m.get("imdb_id") or m.get("id") or "")
        if not m.get("name") or not re.fullmatch(r"tt\d+|tmdb:\d+", given_id):
            continue
        year = str(m.get("releaseInfo") or "")[:4]
        rating = str(m.get("imdbRating") or "")
        facts = [year, f"★ {rating}" if rating else "", ", ".join((m.get("genres") or [])[:3])]
        picture = m.get("background") or m.get("poster") or ""
        out.append({"label": m["name"], "art": picture.replace("/t/p/original/", "/t/p/w1280/"),
                    "logo": (m.get("logo") or "").replace("/t/p/original/", "/t/p/w500/"),
                    "year": year, "facts": "  ·  ".join(x for x in facts if x), "go": f"{typ}.{given_id}"})
    return out


def write(text: str) -> bool:
    """the skin's file, whole or not at all; True when it changed"""
    global pending
    ET.fromstring(text.encode("utf-8"))         # (raises when it isn't well-formed: Home would stay empty)
    with open(XML, encoding="utf-8") as f:
        now = f.read()
    if now == text:
        return False
    if OURS not in now:
        with open(SHIPPED, "w", encoding="utf-8") as f:
            f.write(now)
    write_whole(XML, text)
    pending = True
    return True


def build(layout: dict[str, Any]) -> str:
    with open(FIX, encoding="utf-8") as f:
        fixes = json.load(f)
    return hub_build.fixed(hub_build.build(layout["lines"]), fixes).replace(
        "<includes>", f"<!-- {OURS} from the user's Xperience layout (plugin.video.ppgrid/hub_live.py) -->\n<includes>", 1)


def restore() -> None:
    """no link: the skin's own Home again"""
    if os.path.exists(LAYOUT):
        os.remove(LAYOUT)
    if os.path.exists(XML) and os.path.exists(SHIPPED):
        with open(XML, encoding="utf-8") as f:
            mine = OURS in f.read()
        if mine:
            with open(SHIPPED, encoding="utf-8") as f:
                write(f.read())


def start() -> None:
    """at startup: what was known last time, at once"""
    HOME.setProperty("sd.hub.xp", "1" if hub.xp_base() else "")     # Skin settings: Set / Not set
    layout = load()
    if not hub.xp_base():
        restore()
    elif layout:
        show(layout)
        if os.path.exists(XML):
            write(build(layout))


def sync() -> str:
    """Home as Xperience has it now; a line on what happened, for the log"""
    HOME.setProperty("sd.hub.xp", "1" if hub.xp_base() else "")     # Skin settings: Set / Not set
    if not hub.xp_base():
        restore()
        return "no link"
    six_degrees = os.path.exists(XML)
    widgets = feed()
    if not widgets:
        return "layout not reached"
    with open(hub.HUB, encoding="utf-8") as f:
        shipped = json.load(f)
    names = hub.xp_names(0)
    before = load() or {}
    memo = before.get("memo", {})
    lines, personal = lines_of(widgets, names, shipped, memo)
    if not lines:
        return "layout empty"
    rows = {}                                   # only Six Degrees reads them from here
    if six_degrees:
        rows = {"|".join(line["row"]): titles(*line["row"]) for line in lines if line.get("row")}
    old = before.get("titles", {})
    layout = {"lines": lines, "personal": personal, "titles": {k: v or old.get(k, []) for k, v in rows.items()}, "memo": memo}
    new = build(layout) if six_degrees else ""
    if json.loads(json.dumps([lines, personal])) != [before.get("lines"), before.get("personal")]:
        HOME.clearProperty("mj.day")            # Majan's rows start afresh
    write_whole(LAYOUT, json.dumps(layout))
    changed = False
    if six_degrees:
        show(layout)
        changed = write(new)
    folders = sum(len(line.get("folders", [])) for line in lines)
    return f"{len(lines)} rows, {folders} folders{', Home rebuilt' if changed else ''}"


def reload() -> None:
    """the skin reloads (a second) for a new Home: on Home, remote untouched, nothing playing or loading"""
    global pending
    if not pending or xbmc.getSkinDir() != SKIN:
        return
    if xbmc.getCondVisibility(
         "Window.IsActive(home) + System.IdleTime(8) + !Player.HasMedia + !System.HasActiveModalDialog + "
         "String.IsEmpty(Window(Home).Property(sd.pov.busy)) + !String.IsEmpty(Window(Home).Property(sd.hub.loaded)) + "
         "!Container(9940).IsUpdating"):
        pending = False
        HOME.setProperty("sd.hline.hub", "0")
        HOME.clearProperty("sd.cw.firstdone")       # Home starts on Continue Watching again (Timers.xml: sd_cw_first)
        log("Home has a new layout, the skin reloads", xbmc.LOGINFO)
        xbmc.executebuiltin("ReloadSkin()")
