"""Six Degrees Custom's Home collections: the catalogs behind each folder, the hybrid way.

resources/hub.json (tools/make_sd_hub.py, from a Nuvio "collections" export) lists the collections, their folders
and each folder's catalogs [type, catalogId]. A catalog that maps cleanly onto TMDb / Trakt is built here from POV's
own TMDb / Trakt calls (native(): trending, streaming services, studios, decades, genres, directors, collections ...);
the rest (curated Top 10s, release trackers, themes, MDBList and IMDb lists, the personal "recently watched"
recommendations) come from the user's Xperience catalog add-on, a Stremio-style service whose address is in
addon_data/plugin.video.ppgrid/xperience.url on the box only (it carries a token: never logged, never in the repo).
Without that file, Xperience-only catalogs are left out.

Routes (grid.py):
    ?mode=sd_cat&t=movie|series&c=<catalogId>[&new_page=N]   one page (20) of a catalog, as POV items
    ?mode=sd_hub                                               the personal folders' names, art and tab names,
                                                               the streaming folders' logos, and whether
                                                               Xperience is set up -> Window(Home)
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import time
import urllib.request
from functools import lru_cache
from typing import TYPE_CHECKING, Any

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from hub_rules import LOGO_NETWORK, folder_service, native
from shared import ADDON_ID, DATA, HOME, POV_PLUGIN, Item, log, read_json, tmdb_image

if TYPE_CHECKING:
    from PIL import Image, ImageFont

HUB = os.path.join(xbmcvfs.translatePath(f"special://home/addons/{ADDON_ID}/"), "resources", "hub.json")
PAGE = 20


def hub() -> dict[str, Any]:
    """Home's collections: the user's own layout (hub_live.py), else what the skin ships with"""
    layout = read_json(os.path.join(DATA, "layout.json"))
    if isinstance(layout, dict) and "lines" in layout:
        return {"live": True, "collections": [line for line in layout["lines"] if line.get("folders")]}
    with open(HUB, encoding="utf-8") as f:
        return json.load(f)


# ---- Xperience -----------------------------------------------------------------------------------------------------
def xp_link() -> str:
    """the add-on's link: the setting (Configure on this add-on), else the older xperience.url file"""
    try:
        url = xbmcaddon.Addon(ADDON_ID).getSetting("xperience_url")
    except RuntimeError:                        # (Kodi doesn't know the add-on for a moment, while it is updated)
        url = ""
    if not url.strip():
        try:
            with open(os.path.join(DATA, "xperience.url")) as f:
                url = f.read()
        except OSError:
            url = ""
    url = url.strip().replace("stremio://", "https://", 1)
    return url if url.startswith("https://") else ""


def xp_base() -> str:
    url = xp_link()
    return url[: -len("/manifest.json")] if url.endswith("/manifest.json") else url.rstrip("/")


def xp_get(path: str, ttl: float) -> Any:
    """GET base/path as JSON, cached on disk for ttl seconds (keyed by a hash: the address stays out of file names)"""
    base = xp_base()
    if not base:
        return None
    folder = os.path.join(DATA, "xpcache")
    os.makedirs(folder, exist_ok=True)
    cached = os.path.join(folder, hashlib.sha1(path.encode()).hexdigest() + ".json")

    def from_cache() -> Any:
        with open(cached, encoding="utf-8") as f:
            return json.load(f)

    if os.path.exists(cached) and time.time() - os.path.getmtime(cached) < ttl:
        return from_cache()
    try:
        req = urllib.request.Request(f"{base}/{path}", headers={"User-Agent": "Kodi"})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:                      # (only its kind: the text can hold the user's link)
        log(f"no answer from Xperience ({type(e).__name__})")
        return from_cache() if os.path.exists(cached) else None         # stale beats nothing
    with open(cached, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def xp_names(ttl: float = 6 * 3600) -> dict[str, str]:
    """what Xperience calls its catalogs: {"<catalogId>|<type>": name}"""
    manifest = xp_get("manifest.json", ttl) or {}
    return {f'{c["id"]}|{c["type"]}': c.get("name", "") for c in manifest.get("catalogs", [])}


def xp_metas(typ: str, cat: str, page: int) -> list[dict[str, Any]]:
    """one page's titles. Xperience sends whole blocks (50 as a rule) and mixes the order inside each block, so a block
    has to be read whole and cut here: asking from the middle of one brings titles of the page before again"""
    def block(skip: int) -> list[dict[str, Any]]:
        where = f"catalog/{typ}/{cat}" + (f"/skip={skip}" if skip else "") + ".json"
        return (xp_get(where, 3 * 3600) or {}).get("metas", [])
    first = block(0)
    size, at = len(first), (page - 1) * PAGE
    if not size:
        return []
    titles = []
    while len(titles) < PAGE:
        start = at // size * size
        rows = first if start == 0 else block(start)
        part = rows[at - start:][:PAGE - len(titles)]
        if not part:
            break
        titles += part
        at += len(part)
        if len(rows) < size and at >= start + len(rows):
            break
    return titles


def xp_ids(typ: str, cat: str, page: int) -> list[tuple[str, str]]:
    out = []
    for m in xp_metas(typ, cat, page):
        given_id = str(m.get("imdb_id") or m.get("id") or "")
        if given_id.startswith("tt"):
            out.append(("imdb_id", given_id))
        elif given_id.startswith("tmdb:"):
            out.append(("tmdb_id", given_id[5:]))
    return out


def director_ids(person_id: int, page: int) -> list[int]:
    from indexers import tmdb_api
    person = tmdb_api.tmdb_people_full_info(person_id) or {}
    films = [c for c in person.get("combined_credits", {}).get("crew", [])
             if c.get("job") == "Director" and c.get("media_type") == "movie" and c.get("poster_path")]
    films.sort(key=lambda c: c.get("popularity") or 0, reverse=True)
    ids = list(dict.fromkeys(c["id"] for c in films))
    return ids[(page - 1) * PAGE: page * PAGE]


def collection_ids(name: str | None, page: int) -> list[int]:
    """the films of a franchise, oldest first: its own collection ("Alien Collection", not "Alien Sharks Collection")"""
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    if page > 1:
        return []
    found = (tmdb_api.tmdb_movies_search_collections(name, 1) or {}).get("results", [])
    want = name.lower()
    pick = next((r for r in found if (r.get("name") or "").lower() == f"{want} collection"), None) or \
        next((r for r in found if (r.get("name") or "").lower().startswith(want)), None)
    if not pick:
        return []
    collection = cache_object(tmdb_api.get_tmdb, f"sd_collection_{pick['id']}",
                              f"/3/collection/{pick['id']}?language=en-US", expiration=168) or {}
    films = sorted(collection.get("parts", []), key=lambda p: p.get("release_date") or "9999")
    return [p["id"] for p in films if p.get("poster_path")]


def native_ids(how: tuple[Any, ...], page: int) -> list[tuple[str, str]]:
    """how: hub_rules.native's answer"""
    kind, what = how[0], how[1]
    if kind == "tmdb":
        from indexers import tmdb_api
        data = tmdb_api.tmdb_media_discover(what, page) or {}
        ids = [r["id"] for r in data.get("results", []) if r.get("poster_path")]
    elif kind == "director":
        ids = director_ids(what, page)
    elif kind == "collection":
        ids = collection_ids(what, page)
    else:
        ids = []
    return [("tmdb_id", str(i)) for i in ids]


def ids_for(typ: str, cat: str, page: int) -> tuple[None, list[tuple[str, str]]]:
    """the page's ids, every list as Xperience has it; TMDb / Trakt (native) without a link or when it doesn't answer.
    -> (how, ids): how = ("pov", ...) when POV has to build the list itself"""
    if xp_base():
        ids = xp_ids(typ, cat, page)
        if ids or page > 1:
            return None, ids
    how = native(typ, cat)
    if how and how[0] != "pov":
        try:
            return how, native_ids(how, page)
        except Exception as e:                  # (POV's own code runs in there; its text can hold a key)
            log(f"list {cat} not read ({type(e).__name__})")
    return how, []


# ---- the personal folders -----------------------------------------------------------------------------------------
def personal_title(name: str | None) -> str:
    """'More Like Casino Royale' -> 'Casino Royale'"""
    m = re.match(r"(?:More Like|Same Director as|Same Creator as|Same Writer as)\s+(.*)$", name or "")
    return m.group(1).strip() if m else ""


# ---- the streaming services' logos (the grid's header) -------------------------------------------------------------
LOGOS = os.path.join(DATA, "logos")
# the skin's grounds (colors/defaults.xml: ground, n_ground) and the contrast a logo's every part needs on them
GROUNDS = {"day": (0xF4, 0xF4, 0xF1), "night": (0x16, 0x17, 0x1B)}
CONTRAST = 3.0


def _luminance(rgb: tuple[int, int, int]) -> float:
    def linear(v: float) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2])


def _fit(img: Image.Image, ground: tuple[int, int, int]) -> Image.Image:
    """the logo for this ground: parts it can't be read on get the theme's ink (grey / black / white parts) or move
    toward it (coloured ones) just far enough; parts already readable keep the brand's colour"""
    ground_light = _luminance(ground)
    ink = (0xE3, 0xE2, 0xDF) if ground_light < 0.5 else (0x15, 0x16, 0x1A)

    def readable(rgb: tuple[int, int, int]) -> bool:
        light = _luminance(rgb)
        return (max(light, ground_light) + 0.05) / (min(light, ground_light) + 0.05) >= CONTRAST

    @lru_cache(maxsize=None)
    def fitted(rgb: tuple[int, int, int]) -> tuple[int, ...]:
        if readable(rgb):
            return rgb
        brightest, darkest = max(rgb), min(rgb)
        if brightest == 0 or (brightest - darkest) / brightest < 0.25:
            return ink
        moved = rgb
        for step in range(1, 11):
            moved = tuple(round(v + (i - v) * (step / 10)) for v, i in zip(rgb, ink))
            if readable(moved):
                break
        return moved

    pixels = img.load()
    width, height = img.size
    for y in range(height):
        for x in range(width):
            r, g, b, alpha = pixels[x, y]
            if alpha:
                pixels[x, y] = fitted((r, g, b)) + (alpha,)
    return img


def service_logo(svc: str) -> str:
    """logos/<svc>_day.png and _night.png (TMDb's network logo, fitted to each ground); their shared prefix, or ''.
    Made once; a failed try isn't repeated this Kodi session. '' (no Pillow, or TMDb failed): the grid falls back to
    Xperience's white logo for the service (its tile's xplogo), tinted to the theme"""
    base = os.path.join(LOGOS, svc)
    if os.path.exists(base + "_night.png") and os.path.exists(base + "_day.png"):
        return base
    if svc not in LOGO_NETWORK or HOME.getProperty(f"sd.logo.tried.{svc}"):
        return ""
    HOME.setProperty(f"sd.logo.tried.{svc}", "1")
    try:
        from PIL import Image
    except ImportError:
        # Kodi without Pillow (Android, Windows, macOS...): the grid shows Xperience's white logo instead, tinted
        if not HOME.getProperty("sd.logo.nopil"):
            HOME.setProperty("sd.logo.nopil", "1")
            log("no Pillow here, the streaming folders use Xperience's logos", xbmc.LOGINFO)
        return ""
    try:
        from indexers import tmdb_api
        import io
        network = tmdb_api.get_tmdb(f"/3/network/{LOGO_NETWORK[svc]}") or {}
        path = network.get("logo_path")
        if not path:
            return ""
        with urllib.request.urlopen(tmdb_image(path, "w500"), timeout=15) as r:
            raw = r.read()
        os.makedirs(LOGOS, exist_ok=True)
        src = Image.open(io.BytesIO(raw)).convert("RGBA")
        bbox = src.getbbox()
        if bbox:
            src = src.crop(bbox)
        for name, ground in GROUNDS.items():
            _fit(src.copy(), ground).save(f"{base}_{name}.png")
        return base
    except Exception as e:
        log(f"no logo for {svc} ({e})")
        return ""


def _backdrop_of(typ: str, title: str) -> str:
    """TMDb's backdrop for a film or series known by its name only; "" when there is none"""
    from indexers import tmdb_api
    try:
        found = tmdb_api.tmdb_movies_search(title, 1) if typ == "movie" else tmdb_api.tmdb_tv_search(title, 1)
    except Exception as e:                      # (POV's own code: anything can come out)
        log(f"no backdrop for a personal folder ({type(e).__name__})")
        return ""
    hit = next((r for r in (found or {}).get("results", []) if r.get("backdrop_path")), None)
    return tmdb_image(hit["backdrop_path"], "w780") if hit else ""


def _show_personal(folder: dict[str, Any], names: dict[str, str]) -> None:
    """a personal folder's title, backdrop and tab names on Window(Home)"""
    key = folder["key"]
    typ, cat = folder["tabs"][0][0], folder["tabs"][0][1]
    title = personal_title(names.get(f"{cat}|{typ}", ""))
    HOME.setProperty(f"sd.hub.{key}.label", title)
    HOME.setProperty(f"sd.hub.{key}.art", _backdrop_of(typ, title) if title else "")
    # the tab names are the short ones (More like this / Same director ...): the tile names the film; a tab
    # shows only while Xperience has that list (it names it after the film)
    for n, (tab_type, tab_cat, label) in enumerate(folder["tabs"]):
        there = personal_title(names.get(f"{tab_cat}|{tab_type}", ""))
        HOME.setProperty(f"sd.hub.{key}.tab{n}", label if there else "")


def sd_hub() -> None:
    """the folders' logos, and the personal ones' (recently watched #n) title and backdrop, as Window(Home) sd.hub.<key>.*"""
    names = xp_names() if xp_base() else {}
    data = hub()
    for collection in data["collections"]:
        for folder in collection["folders"]:
            if not folder.get("personal"):
                service = folder_service(folder["tabs"])
                HOME.setProperty(f"sd.hub.{folder['key']}.logo", service_logo(service) if service else "")
            elif not data.get("live"):          # hub_live.show() has the live ones
                _show_personal(folder, names)
    HOME.setProperty("sd.hub.xp", "1" if xp_base() else "")
    HOME.setProperty("sd.hub.stamp", HOME.getProperty("sd.hub.stamp") or "0")
    HOME.setProperty("sd.hub.loaded", time.strftime("%H:%M:%S"))


def xp_check() -> None:
    """the settings' "Check the link" button: fetch the manifest afresh, say what came back, refresh Home's lines"""
    import shutil
    shutil.rmtree(os.path.join(DATA, "xpcache"), ignore_errors=True)
    if not xp_base():
        given = xbmcaddon.Addon(ADDON_ID).getSetting("xperience_url").strip()
        message = "That doesn't look like an https link" if given else "No link set"
    else:
        catalogs = len((xp_get("manifest.json", 0) or {}).get("catalogs", []))
        message = f"Connected: {catalogs} catalogs" if catalogs else "Couldn't reach Xperience with that link"
    xbmcgui.Dialog().notification("Six Degrees Home", message, xbmcgui.NOTIFICATION_INFO, 5000)
    # sd_hub runs again the next time Home's tab shows (a new stamp, so Kodi doesn't reuse the old listing)
    HOME.clearProperty("sd.hub.loaded")
    HOME.setProperty("sd.hub.stamp", str(int(HOME.getProperty("sd.hub.stamp") or 0) + 1))


# ---- continue watching ------------------------------------------------------------------------------------------
def minutes_left(runtime: int, progress: float) -> str:
    """'1h 05m left' / '5m left' from a runtime in minutes and a progress %"""
    if not runtime:
        return ""
    left = max(1, round(runtime * (100 - float(progress or 0)) / 100))
    return f"{left // 60}h {left % 60:02d}m left" if left >= 60 else f"{left}m left"


NEXT_UP_DAYS = 60   # a show watched within this many days gets its next episode on Continue Watching
# Continue Watching's pill (tools/make_sd_hub.py, continue_tile): the text in the skin's semi_18, PILL_PAD skin units each
# side, its width rounded up to PILL_STEP within PILL_MIN..PILL_MAX (the skin has a sharp pill for each of those widths)
PILL_PAD, PILL_STEP, PILL_MIN, PILL_MAX = 32, 4, 96, 240
PILL_LETTER = 9.6   # a letter's width without the font, about


@lru_cache(maxsize=None)
def _pill_font() -> ImageFont.FreeTypeFont | None:
    """the skin's font (Pillow), or None: no Pillow here, or no such skin"""
    try:
        from PIL import ImageFont
        return ImageFont.truetype(
            xbmcvfs.translatePath("special://home/addons/skin.sixdegrees.custom/fonts/SixDegreesText-SemiBold.ttf"), 18)
    except (ImportError, OSError) as e:
        log(f"pill widths are estimated ({type(e).__name__})", xbmc.LOGDEBUG)
        return None


def pill_width(text: str) -> int:
    """the pill's width for this text: measured with the skin's font (Pillow), else estimated"""
    font = _pill_font()
    text_width = font.getlength(text) if font else len(text) * PILL_LETTER
    width = int(text_width + 2 * PILL_PAD + PILL_STEP - 1) // PILL_STEP * PILL_STEP
    return max(PILL_MIN, min(PILL_MAX, width))


def _trakt_cached(path: str, params: dict[str, Any], key: str, hours: int) -> Any:
    from caches.main_cache import cache_object
    from indexers.trakt_api import call_trakt
    return cache_object(call_trakt, key, [path, params], expiration=hours)


def _episode_still(tmdb: str, season: int, episode: int, lang: str) -> str:
    """the episode's still (TMDb), cached a week"""
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    try:
        details = cache_object(tmdb_api.get_tmdb, f"sd_still_{tmdb}_{season}_{episode}",
                               f"/3/tv/{tmdb}/season/{season}/episode/{episode}?language={lang}", expiration=168) or {}
        return details.get("still_path") or ""
    except Exception as e:                      # (POV's own code: anything can come out)
        log(f"no still for an episode ({type(e).__name__})")
        return ""


def _trakt_entries() -> list[tuple[str, str, dict[str, Any]]]:
    """Trakt's paused playback and the shows watched lately, less those hidden from progress: (when, "paused" | "next", row)"""
    from indexers import trakt_api
    entries = [((row.get("paused_at") or ""), "paused", row) for row in (trakt_api.trakt_playback_progress() or [])]
    try:
        since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=NEXT_UP_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
        watched = trakt_api.call_trakt("/sync/watched/shows", {"extended": "noseasons"}) or []
        hidden = _trakt_cached("/users/hidden/progress_watched", {"type": "show", "limit": 1000},
                               "sd_trakt_hidden_progress", 6) or []
        hidden_ids = {(h.get("show") or {}).get("ids", {}).get("trakt") for h in hidden}
        for row in watched:
            when = row.get("last_watched_at") or ""
            if when >= since and row.get("show", {}).get("ids", {}).get("trakt") not in hidden_ids:
                entries.append((when, "next", row))
    except Exception as e:                      # (what is paused shows all the same)
        log(f"no Next Up ({e})")
    return entries


def _next_episode(row: dict[str, Any], when: str, lang: str) -> dict[str, Any]:
    """a watched show's next aired, unwatched episode as {"season", "number", "title"}, or {}"""
    import mdbl
    ids = row["show"]["ids"]
    if "watched" in row:                        # MDBList: worked out from the episodes watched
        found = mdbl.next_episode(ids["tmdb"], row["watched"], lang)
        return {"season": found[0], "number": found[1]["episode_number"], "title": found[1].get("name")} if found else {}
    # Trakt's progress for the show, cached until you watch more
    progress = _trakt_cached(f"/shows/{ids['trakt']}/progress/watched",
                             {"hidden": "false", "specials": "false", "count_specials": "false"},
                             f"sd_trakt_progress_{ids['trakt']}_{when}", 168) or {}
    return progress.get("next_episode") or {}


def _first_runtime(details: dict[str, Any]) -> int:
    return (details.get("episode_run_time") or [0])[0]


def _film_tile(row: dict[str, Any], tmdb: str, lang: str) -> dict[str, Any]:
    """what a paused film's tile is made of (see _tile), from its row in continue_items' entries"""
    from indexers import tmdb_api
    about, details = row["movie"], tmdb_api.movie_details(tmdb, lang) or {}
    return {"details": details, "title": details.get("title") or about.get("title", ""), "still": "",
            "runtime": details.get("runtime") or about.get("runtime"), "progress": float(row.get("progress") or 0),
            "path": f"{POV_PLUGIN}mode=play_media&mediatype=movie&tmdb_id={tmdb}",
            "props": {"kind": "movie", "sxe": "", "eptitle": "",
                      "year": str(about.get("year") or (details.get("release_date") or "")[:4])}}


def _episode_tile(row: dict[str, Any], tmdb: str, lang: str, when: str, next_up: bool) -> dict[str, Any]:
    """the same for a paused episode, or a show's next one; None when there is none"""
    from indexers import tmdb_api
    episode = _next_episode(row, when, lang) if next_up else row["episode"]
    season, number = episode.get("season"), episode.get("number")
    if not season or next_up and not number:
        return None
    details = tmdb_api.tvshow_details(tmdb, lang) or {}
    return {"details": details, "title": details.get("name") or row["show"].get("title", ""),
            "still": _episode_still(tmdb, season, number, lang),
            "runtime": 0 if next_up else episode.get("runtime") or _first_runtime(details) or 0,
            "progress": 0.0 if next_up else float(row.get("progress") or 0),
            "path": f"{POV_PLUGIN}mode=play_media&mediatype=episode&tmdb_id={tmdb}&season={season}&episode={number}",
            "props": {"kind": "episode", "sxe": f"S{season} E{number}", "eptitle": episode.get("title") or "", "year": ""}}


def _tile(tmdb: str, next_up: bool, about: dict[str, Any]) -> tuple[str, xbmcgui.ListItem, bool]:
    """(path, ListItem, False) with the backdrop / the episode's still and the tile's properties"""
    details, props, runtime, progress = about["details"], about["props"], about["runtime"], about["progress"]
    backdrop, poster = details.get("backdrop_path"), details.get("poster_path")
    art = tmdb_image(about["still"] or backdrop, "w780") or tmdb_image(poster, "w500")
    hero = tmdb_image(backdrop, "w1280")
    li = xbmcgui.ListItem(about["title"])
    li.setArt({"thumb": art, "icon": art, "fanart": hero})
    left = "Next Up" if next_up else minutes_left(runtime, progress)
    minutes = runtime or details.get("runtime") or _first_runtime(details) \
        or (details.get("last_episode_to_air") or {}).get("runtime") or ""
    li.setProperties({
        **props, "poster": tmdb_image(poster, "w500"), "plot": details.get("overview") or "", "mins": str(minutes),
        "facts": "  ·  ".join(x for x in (props["sxe"], props["eptitle"], props["year"]) if x),
        "tabs": "  ·  ".join(x for x in (props["sxe"], props["eptitle"], "next episode" if next_up else left) if x),
        "tmdb": str(tmdb), "left": left, "pillw": str(pill_width(left)) if left else "", "path": about["path"], "hero": hero,
        "nextup": "1" if next_up else "", "progress": "" if next_up else str(int(progress)),
        "p20": "" if next_up else str(max(1, min(20, round(progress / 5))))})
    return about["path"], li, False


def continue_items(limit: int = 20) -> list[Item]:
    """Home's Continue Watching, newest first, one entry per film / show, from the service POV itself uses (its Watched
    Status Provider): MDBList (mdbl.py) or Trakt, always with POV's own sign-in:
    - Trakt's paused playback (POV saves it when you stop between 5 and 80 %; Nuvio and other Trakt players too): the
      film or episode, how much is left, POV's play link (POV resumes from it);
    - Next Up: each show watched in the last NEXT_UP_DAYS days (Trakt's history; not one hidden from progress on Trakt)
      whose next aired episode is unwatched (Trakt's own progress): that episode, from its start.
    A show's newest entry wins (a paused episode watched past, a next episode paused in). Finished films drop off:
    POV clears their paused entry when it marks them watched (80 %)."""
    import mdbl
    from modules import settings
    lang = settings.get_language()
    if mdbl.active():
        mdbl.sync()
        entries = mdbl.entries(NEXT_UP_DAYS)
    else:
        entries = _trakt_entries()
    entries.sort(key=lambda e: e[0], reverse=True)
    items, seen = [], set()
    for when, how, row in entries:
        next_up = how == "next"
        film = not next_up and row.get("type") == "movie"
        if not (film or next_up or row.get("type") == "episode"):
            continue
        try:
            tmdb = row["movie" if film else "show"]["ids"].get("tmdb")
            if not tmdb or (film, tmdb) in seen:
                continue
            about = _film_tile(row, tmdb, lang) if film else _episode_tile(row, tmdb, lang, when, next_up)
        except Exception as e:                  # (one title the service or TMDb has wrong: the others show)
            log(f"a title of Continue Watching left out ({type(e).__name__})")
            continue
        if not about:
            continue
        seen.add((film, tmdb))
        items.append(_tile(tmdb, next_up, about))
        if len(items) >= limit:
            break
    return items
