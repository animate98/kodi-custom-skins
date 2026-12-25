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
import hashlib
import json
import os
import re
import urllib.request

import xbmc
import xbmcvfs

import hub
import hub_build

LAYOUT = os.path.join(hub.DATA, "layout.json")
SKIN = "skin.sixdegrees.custom"
XML = xbmcvfs.translatePath(f"special://home/addons/{SKIN}/1080i/Includes_HomeHub.xml")
SHIPPED = os.path.join(hub.DATA, "hub_shipped.xml")     # the skin's own, for when the link is taken out
FIX = os.path.join(os.path.dirname(hub.HUB), "hub_fix.json")
COVER = re.compile(r"^(https://cdn\.xperience-app\.com/covers/)([^/]+)/([a-z_]+)\.([A-Za-z0-9_-]+)\.(webp|png|jpg)")
RECENT = re.compile(r"recs_recent_(\d+)_(?:(director|writer)_)?(movies|series)$")
PERSONAL, LINES = 10, 40
TYPES = {"movie": "Movies", "series": "Series"}
pending = False             # a new Includes_HomeHub.xml waits for the skin to reload


def feed():
    """Xperience's layout, or None. The answer carries the link in every row: it isn't kept on disk as it came"""
    try:
        req = urllib.request.Request(f"{hub.xp_base()}/fusion/widgets.json", headers={"User-Agent": "Kodi"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
        return d["widgets"] if d.get("widgets") else None
    except Exception:
        return None


def exists(url, memo):
    if url not in memo:
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Kodi"})
            with urllib.request.urlopen(req, timeout=8) as r:
                memo[url] = r.status == 200
        except Exception as e:
            if getattr(e, "code", 0) not in (403, 404):
                return False                # no answer: try again next time
            memo[url] = False
    return memo[url]


def art(cover, shipped, memo):
    """(backdrop, logo) for a folder's cover"""
    m = COVER.match(cover or "")
    if not m:
        return cover, ""
    base, _style, kind, name, _ext = m.groups()
    known = shipped["art"]["known"].get(f"{kind}.{name}")
    if known:
        return known[0] or cover, known[1]
    styles = shipped["art"]["usual"].get(kind, ["default", "default"])
    hero = [f"{base}{s}/{kind}.{name}.backdrop.webp" for s in dict.fromkeys([styles[0], "default"]) if s]
    logo = [f"{base}{s}/{kind}.{name}.logo.webp" for s in dict.fromkeys([styles[1], "default"]) if s]
    return (next((u for u in hero if exists(u, memo)), cover), next((u for u in logo if exists(u, memo)), ""))


def source(s):
    """[type, catalogId] of one of the feed's catalogs, or None"""
    p = s.get("payload") or {}
    if s.get("kind") != "addonCatalog":
        return None
    typ, _, cat = str(p.get("catalogId", "")).rpartition("::")
    typ = typ or p.get("type")
    return [typ, cat] if typ in TYPES and re.fullmatch(r"[A-Za-z0-9_.\-]+", cat) else None


def lines_of(widgets, names, shipped, memo):
    """the feed as Home's lines (hub_build.py), and the personal folders' words and art"""
    lines, personal = [], {}
    for w in widgets:
        ds, title = w.get("dataSource") or {}, (w.get("title") or "").strip()
        n = len(lines) + 1                  # Continue Watching is line 0
        line = {"title": title, "colour": hub_build.COLOURS[(n - 1) % len(hub_build.COLOURS)]}
        if w.get("type") == "collection.row":
            folders, recent = [], None
            for it in (ds.get("payload") or {}).get("items") or []:
                cats = [c for c in map(source, it.get("dataSources") or []) if c][:hub_build.TABS_MAX]
                if not cats:
                    continue
                m = RECENT.match(cats[0][1])
                if m:
                    recent = cats[0][0]
                    k = f"c{n - 1}f{int(m.group(1)) - 1}"
                    personal[k] = {"label": it.get("title") or "", "art": it.get("imageURL") or "",
                                   "tabs": [(RECENT.match(c[1]) or m).group(2) or "" for c in cats]}
                    continue
                fo = {"title": (it.get("title") or "").strip(), "catalogs": cats, "personal": False,
                      "coverImageUrl": it.get("imageURL") or ""}
                fo["heroBackdropUrl"], fo["titleLogoUrl"] = art(fo["coverImageUrl"], shipped, memo)
                fo["tabs"] = hub_build.tab_labels(fo, names)
                folders.append(fo)
            if recent:                      # always the ten: which of them show is up to personal (no reload)
                kind = "movies" if recent == "movie" else "series"
                for i in range(PERSONAL):
                    fo = {"title": "", "personal": True, "key": f"c{n - 1}f{i}",
                          "catalogs": [[recent, f"recs_recent_{i + 1}_{x}{kind}"] for x in ("", "director_", "writer_")]}
                    fo["tabs"] = hub_build.tab_labels(fo, names)
                    folders.insert(i, fo)
            for i, fo in enumerate(folders):
                fo.setdefault("key", f"c{n - 1}f{i}")
                fo.pop("catalogs")
            if not folders:
                continue
            line["folders"] = folders
        elif w.get("type") == "row.classic" and source(ds):
            line["row"] = source(ds)
        else:
            continue
        lines.append(line)
    seen = [ln["title"] for ln in lines]
    for ln in lines:                        # "For You" twice: For You Movies, For You Series
        if ln.get("row") and seen.count(ln["title"]) > 1:
            ln["title"] += f" {TYPES[ln['row'][0]]}"
    return lines[:LINES], personal


def load():
    try:
        with open(LAYOUT, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def show(d):
    """what doesn't need a reload: the personal folders and the rows' titles, on Window(Home)"""
    H = hub.HOME

    def put(k, v):
        H.setProperty(k, v) if v else H.clearProperty(k)
    for n, ln in enumerate(d["lines"], 1):
        for fo in ln.get("folders", []):
            if fo["personal"]:
                p = d["personal"].get(fo["key"], {})
                put(f"sd.hub.{fo['key']}.label", p.get("label", ""))
                put(f"sd.hub.{fo['key']}.art", p.get("art", ""))
                for t, kind in enumerate(("", "director", "writer")):
                    put(f"sd.hub.{fo['key']}.tab{t}", fo["tabs"][t][2] if p and kind in p["tabs"] else "")
        if ln.get("row"):
            typ, cat = ln["row"]
            rows = d.get("titles", {}).get(f"{typ}|{cat}", [])
            for i in range(hub_build.ROW):
                r = rows[i] if i < len(rows) else {}
                for k in ("label", "art", "logo", "year", "facts", "go"):
                    put(f"sd.row.{n}.{i}.{k}", r.get(k, ""))


def titles(typ, cat):
    out = []
    for m in hub.xp_metas(typ, cat, 1):
        i = str(m.get("imdb_id") or m.get("id") or "")
        if not m.get("name") or not re.fullmatch(r"tt\d+|tmdb:\d+", i):
            continue
        year = str(m.get("releaseInfo") or "")[:4]
        rating = str(m.get("imdbRating") or "")
        facts = [year, f"★ {rating}" if rating else "", ", ".join((m.get("genres") or [])[:3])]
        small = lambda u: (u or "").replace("/t/p/original/", "/t/p/w1280/")
        out.append({"label": m["name"], "art": small(m.get("background") or m.get("poster")), "logo": (m.get("logo") or "").replace("/t/p/original/", "/t/p/w500/"),
                    "year": year, "facts": "  ·  ".join(x for x in facts if x), "go": f"{typ}.{i}"})
    return out


def write(text):
    """the skin's file, whole or not at all; True when it changed"""
    global pending
    import xml.etree.ElementTree as ET
    ET.fromstring(text.encode("utf-8"))
    with open(XML, encoding="utf-8") as f:
        now = f.read()
    if now == text:
        return False
    if "built on this device" not in now:
        with open(SHIPPED, "w", encoding="utf-8") as f:
            f.write(now)
    with open(XML + ".new", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(XML + ".new", XML)
    pending = True
    return True


def build(d):
    with open(FIX, encoding="utf-8") as f:
        fixes = json.load(f)
    return hub_build.fixed(hub_build.build(d["lines"]), fixes).replace(
        "<includes>", "<!-- built on this device from the user's Xperience layout (plugin.video.ppgrid/hub_live.py) -->\n<includes>", 1)


def restore():
    """no link: the skin's own Home again"""
    if os.path.exists(LAYOUT):
        os.remove(LAYOUT)
    if os.path.exists(XML) and os.path.exists(SHIPPED):
        with open(XML, encoding="utf-8") as f:
            mine = "built on this device" in f.read()
        if mine:
            with open(SHIPPED, encoding="utf-8") as f:
                write(f.read())


def start():
    """at startup: what was known last time, at once"""
    hub.HOME.setProperty("sd.hub.xp", "1" if hub.xp_base() else "")     # Skin settings: Set / Not set
    d = load()
    if not hub.xp_base():
        restore()
    elif d:
        show(d)
        if os.path.exists(XML):
            write(build(d))


def sync():
    """Home as Xperience has it now; a line on what happened, for the log"""
    hub.HOME.setProperty("sd.hub.xp", "1" if hub.xp_base() else "")     # Skin settings: Set / Not set
    if not hub.xp_base():
        restore()
        return "no link"
    here = os.path.exists(XML)
    widgets = feed()
    if not widgets:
        return "layout not reached"
    with open(hub.HUB, encoding="utf-8") as f:
        shipped = json.load(f)
    manifest = hub.xp_get("manifest.json", 0) or {}
    names = {f'{c["id"]}|{c["type"]}': c.get("name", "") for c in manifest.get("catalogs", [])}
    d = before = load() or {}
    memo = d.get("memo", {})
    lines, personal = lines_of(widgets, names, shipped, memo)
    if not lines:
        return "layout empty"
    text = {f"{ln['row'][0]}|{ln['row'][1]}": titles(*ln["row"]) for ln in lines if ln.get("row")} if here else {}
    old = d.get("titles", {})
    d = {"lines": lines, "personal": personal, "titles": {k: v or old.get(k, []) for k, v in text.items()}, "memo": memo}
    new = build(d) if here else None
    if json.loads(json.dumps([lines, personal])) != [before.get("lines"), before.get("personal")]:
        hub.HOME.clearProperty("mj.day")
    with open(LAYOUT + ".new", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(LAYOUT + ".new", LAYOUT)
    changed = False
    if here:
        show(d)
        changed = write(new)
    return f"{len(lines)} rows, {sum(len(x.get('folders', [])) for x in lines)} folders{', Home rebuilt' if changed else ''}"


def reload():
    """the skin reloads (a second) for a new Home: on Home, remote untouched, nothing playing or loading"""
    global pending
    c = xbmc.getCondVisibility
    if not pending or xbmc.getSkinDir() != SKIN:
        return
    if c("Window.IsActive(home) + System.IdleTime(8) + !Player.HasMedia + !System.HasActiveModalDialog + "
         "String.IsEmpty(Window(Home).Property(sd.pov.busy)) + !String.IsEmpty(Window(Home).Property(sd.hub.loaded)) + "
         "!Container(9940).IsUpdating"):
        pending = False
        hub.HOME.setProperty("sd.hline.hub", "0")
        hub.HOME.clearProperty("sd.cw.firstdone")       # Home starts on Continue Watching again (Timers.xml: sd_cw_first)
        xbmc.log("Grid helper: Home has a new layout, the skin reloads", xbmc.LOGINFO)
        xbmc.executebuiltin("ReloadSkin()")
