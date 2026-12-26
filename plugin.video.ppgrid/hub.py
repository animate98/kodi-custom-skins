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
import hashlib
import json
import os
import re
import time
import urllib.request

import xbmcaddon
import xbmcgui
import xbmcvfs

ME = "plugin.video.ppgrid"
DATA = xbmcvfs.translatePath(f"special://profile/addon_data/{ME}/")
HUB = os.path.join(xbmcvfs.translatePath(f"special://home/addons/{ME}/"), "resources", "hub.json")
PAGE = 20
HOME = xbmcgui.Window(10000)


def hub():
    """Home's collections: the user's own layout (hub_live.py), else what the skin ships with"""
    try:
        with open(os.path.join(DATA, "layout.json"), encoding="utf-8") as f:
            return {"live": True, "collections": [ln for ln in json.load(f)["lines"] if ln.get("folders")]}
    except Exception:
        pass
    with open(HUB, encoding="utf-8") as f:
        return json.load(f)


def folder(key):
    for c in hub()["collections"]:
        for fo in c["folders"]:
            if fo["key"] == key:
                return fo
    return None


# ---- Xperience -----------------------------------------------------------------------------------------------------
def xp_link():
    """the add-on's link: the setting (Configure on this add-on), else the older xperience.url file"""
    url = ""
    try:
        url = xbmcaddon.Addon(ME).getSetting("xperience_url")
    except Exception:
        pass
    if not url.strip():
        try:
            with open(os.path.join(DATA, "xperience.url")) as f:
                url = f.read()
        except OSError:
            url = ""
    url = url.strip().replace("stremio://", "https://", 1)
    return url if url.startswith("https://") else ""


def xp_base():
    url = xp_link()
    return url[: -len("/manifest.json")] if url.endswith("/manifest.json") else url.rstrip("/")


def xp_get(path, ttl):
    """GET base/path as JSON, cached on disk for ttl seconds (keyed by a hash: the address stays out of file names)"""
    base = xp_base()
    if not base:
        return None
    cache = os.path.join(DATA, "xpcache")
    os.makedirs(cache, exist_ok=True)
    fn = os.path.join(cache, hashlib.sha1(path.encode()).hexdigest() + ".json")
    if os.path.exists(fn) and time.time() - os.path.getmtime(fn) < ttl:
        with open(fn, encoding="utf-8") as f:
            return json.load(f)
    try:
        req = urllib.request.Request(f"{base}/{path}", headers={"User-Agent": "Kodi"})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        if os.path.exists(fn):                      # stale beats nothing
            with open(fn, encoding="utf-8") as f:
                return json.load(f)
        return None
    with open(fn, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def xp_names():
    m = xp_get("manifest.json", 6 * 3600) or {}
    return {f'{c["id"]}|{c["type"]}': c.get("name", "") for c in m.get("catalogs", [])}


def xp_metas(typ, cat, page):
    """one page's titles. Xperience sends whole blocks (50 as a rule) and mixes the order inside each block, so a block
    has to be read whole and cut here: asking from the middle of one brings titles of the page before again"""
    def block(skip):
        return (xp_get(f"catalog/{typ}/{cat}" + (f"/skip={skip}" if skip else "") + ".json", 3 * 3600) or {}).get("metas", [])
    first = block(0)
    size, start = len(first), (page - 1) * PAGE
    if not size:
        return []
    out, at = [], start
    while len(out) < PAGE:
        k = at // size
        rows = first if k == 0 else block(k * size)
        part = rows[at - k * size:][:PAGE - len(out)]
        if not part:
            break
        out += part
        at += len(part)
        if len(rows) < size and at >= k * size + len(rows):
            break
    return out


def xp_ids(typ, cat, page):
    out = []
    for m in xp_metas(typ, cat, page):
        i = str(m.get("imdb_id") or m.get("id") or "")
        if i.startswith("tt"):
            out.append(("imdb_id", i))
        elif i.startswith("tmdb:"):
            out.append(("tmdb_id", i[5:]))
    return out


from hub_rules import folder_service, native  # noqa: E402  (the TMDb / Trakt mapping; streaming services)


def available(typ, cat):
    return bool(native(typ, cat)) or bool(xp_base())


def native_ids(how, page):
    from indexers import tmdb_api
    from caches.main_cache import cache_object
    if how[0] == "tmdb":
        data = tmdb_api.tmdb_media_discover(how[1], page) or {}
        return [("tmdb_id", str(r["id"])) for r in data.get("results", []) if r.get("poster_path")]
    if how[0] == "director":
        person = tmdb_api.tmdb_people_full_info(how[1]) or {}
        crew = [c for c in person.get("combined_credits", {}).get("crew", [])
                if c.get("job") == "Director" and c.get("media_type") == "movie" and c.get("poster_path")]
        crew.sort(key=lambda c: c.get("popularity") or 0, reverse=True)
        seen, ids = set(), []
        for c in crew:
            if c["id"] not in seen:
                seen.add(c["id"])
                ids.append(("tmdb_id", str(c["id"])))
        return ids[(page - 1) * PAGE: page * PAGE]
    if how[0] == "collection":
        if page > 1:
            return []
        found = tmdb_api.tmdb_movies_search_collections(how[1], 1) or {}
        res = found.get("results", [])
        # the franchise's own collection ("Alien Collection", not "Alien Sharks Collection")
        want = how[1].lower()
        pick = next((r for r in res if (r.get("name") or "").lower() == f"{want} collection"), None) or \
            next((r for r in res if (r.get("name") or "").lower().startswith(want)), None)
        if not pick:
            return []
        col = cache_object(tmdb_api.get_tmdb, f"sd_collection_{pick['id']}", f"/3/collection/{pick['id']}?language=en-US",
                           expiration=168) or {}
        parts = sorted(col.get("parts", []), key=lambda p: p.get("release_date") or "9999")
        return [("tmdb_id", str(p["id"])) for p in parts if p.get("poster_path")]
    return []


def ids_for(typ, cat, page):
    """the page's ids: Xperience when it is set up, else TMDb / Trakt (native)"""
    how = native(typ, cat)
    ids = []
    if xp_base():       # every list as Xperience has it; TMDb / Trakt only when it doesn't answer (or without a link)
        ids = xp_ids(typ, cat, page)
        if ids or page > 1:
            return None, ids
    if how and how[0] != "pov":
        try:
            ids = native_ids(how, page)
        except Exception:
            ids = []
    if not ids and not how:
        ids = xp_ids(typ, cat, page)
    elif not ids and how and how[0] != "pov" and page == 1:
        ids = xp_ids(typ, cat, page)
    return how, ids


# ---- the personal folders -----------------------------------------------------------------------------------------
def personal_title(name):
    """'More Like Casino Royale' -> 'Casino Royale'"""
    m = re.match(r"(?:More Like|Same Director as|Same Creator as|Same Writer as)\s+(.*)$", name or "")
    return m.group(1).strip() if m else ""


# ---- the streaming services' logos (the grid's header) -------------------------------------------------------------
LOGOS = os.path.join(DATA, "logos")
# the skin's grounds (colors/defaults.xml: ground, n_ground) and the contrast a logo's every part needs on them
GROUNDS = {"day": (0xF4, 0xF4, 0xF1), "night": (0x16, 0x17, 0x1B)}
CONTRAST = 3.0


def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def _fit(img, ground):
    """the logo for this ground: parts it can't be read on get the theme's ink (grey / black / white parts) or move
    toward it (coloured ones) just far enough; parts already readable keep the brand's colour"""
    lg = _lum(ground)
    dark = lg < 0.5
    ink = (0xE3, 0xE2, 0xDF) if dark else (0x15, 0x16, 0x1A)

    def ok(c):
        a, b = _lum(c), lg
        return (max(a, b) + 0.05) / (min(a, b) + 0.05) >= CONTRAST
    memo = {}

    def fix(c):
        if c in memo:
            return memo[c]
        out = c
        if not ok(c):
            hi, lo = max(c), min(c)
            if hi == 0 or (hi - lo) / hi < 0.25:
                out = ink
            else:
                for n in range(1, 11):
                    t = n / 10
                    out = tuple(round(v + (i - v) * t) for v, i in zip(c, ink))
                    if ok(out):
                        break
        memo[c] = out
        return out
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a:
                px[x, y] = fix((r, g, b)) + (a,)
    return img


def service_logo(svc):
    """logos/<svc>_day.png and _night.png (TMDb's network logo, fitted to each ground); their shared prefix, or ''.
    Made once; a failed try isn't repeated this Kodi session. '' (no Pillow, or TMDb failed): the grid falls back to
    Xperience's white logo for the service (its tile's xplogo), tinted to the theme"""
    from hub_rules import LOGO_NETWORK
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
            import xbmc
            xbmc.log("Grid helper: no Pillow here, the streaming folders use Xperience's logos", xbmc.LOGINFO)
        return ""
    try:
        from indexers import tmdb_api
        import io
        net = tmdb_api.get_tmdb(f"/3/network/{LOGO_NETWORK[svc]}") or {}
        path = net.get("logo_path")
        if not path:
            return ""
        with urllib.request.urlopen(f"https://image.tmdb.org/t/p/w500{path}", timeout=15) as r:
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
        import xbmc
        xbmc.log(f"Grid helper: no logo for {svc} ({e})", xbmc.LOGWARNING)
        return ""


def sd_hub():
    """the personal folders (recently watched #n): their title and a backdrop, as Window(Home) sd.hub.<key>.*"""
    from indexers import tmdb_api
    names = xp_names() if xp_base() else {}
    data = hub()
    for c in data["collections"]:
        for fo in c["folders"]:
            if not fo.get("personal"):
                svc = folder_service(fo["tabs"])
                HOME.setProperty(f"sd.hub.{fo['key']}.logo", service_logo(svc) if svc else "")
                continue
            if data.get("live"):        # hub_live.show() has these
                continue
            typ, cat = fo["tabs"][0][0], fo["tabs"][0][1]
            title = personal_title(names.get(f"{cat}|{typ}", ""))
            HOME.setProperty(f"sd.hub.{fo['key']}.label", title)
            art = ""
            if title:
                try:
                    find = tmdb_api.tmdb_movies_search(title, 1) if typ == "movie" else tmdb_api.tmdb_tv_search(title, 1)
                    hit = next((r for r in (find or {}).get("results", []) if r.get("backdrop_path")), None)
                    if hit:
                        art = f"https://image.tmdb.org/t/p/w780{hit['backdrop_path']}"
                except Exception:
                    pass
            HOME.setProperty(f"sd.hub.{fo['key']}.art", art)
            # the tab names are the short ones (More like this / Same director ...): the tile names the film; a tab
            # shows only while Xperience has that list (it names it after the film)
            for n, (t, c, label) in enumerate(fo["tabs"]):
                live = names.get(f"{c}|{t}", "")
                HOME.setProperty(f"sd.hub.{fo['key']}.tab{n}", label if personal_title(live) else "")
    HOME.setProperty("sd.hub.xp", "1" if xp_base() else "")
    HOME.setProperty("sd.hub.stamp", HOME.getProperty("sd.hub.stamp") or "0")
    HOME.setProperty("sd.hub.loaded", time.strftime("%H:%M:%S"))


def xp_check():
    """the settings' "Check the link" button: fetch the manifest afresh, say what came back, refresh Home's lines"""
    import shutil
    shutil.rmtree(os.path.join(DATA, "xpcache"), ignore_errors=True)
    if not xp_base():
        msg = "No link set" if not xbmcaddon.Addon(ME).getSetting("xperience_url").strip() else "That doesn't look like an https link"
    else:
        m = xp_get("manifest.json", 0) or {}
        n = len(m.get("catalogs", []))
        msg = f"Connected: {n} catalogs" if n else "Couldn't reach Xperience with that link"
    xbmcgui.Dialog().notification("Six Degrees Home", msg, xbmcgui.NOTIFICATION_INFO, 5000)
    # sd_hub runs again the next time Home's tab shows (a new stamp, so Kodi doesn't reuse the old listing)
    HOME.clearProperty("sd.hub.loaded")
    HOME.setProperty("sd.hub.stamp", str(int(HOME.getProperty("sd.hub.stamp") or 0) + 1))


# ---- continue watching ------------------------------------------------------------------------------------------
def minutes_left(runtime, progress):
    """'1h 05m left' / '5m left' from a runtime in minutes and a progress %"""
    if not runtime:
        return ""
    m = max(1, round(runtime * (100 - float(progress or 0)) / 100))
    return f"{m // 60}h {m % 60:02d}m left" if m >= 60 else f"{m}m left"


NEXT_UP_DAYS = 60   # a show watched within this many days gets its next episode on Continue Watching
# Continue Watching's pill (tools/make_sd_hub.py, continue_tile): the text in the skin's semi_18, PILL_PAD skin units each
# side, its width rounded up to PILL_STEP within PILL_MIN..PILL_MAX (the skin has a sharp pill for each of those widths)
PILL_PAD, PILL_STEP, PILL_MIN, PILL_MAX = 32, 4, 96, 240
_PILL_FONT = []


def pill_width(text):
    """the pill's width for this text: measured with the skin's font (Pillow), else estimated"""
    if not _PILL_FONT:
        try:
            from PIL import ImageFont
            skin = xbmcvfs.translatePath("special://home/addons/skin.sixdegrees.custom/fonts/SixDegreesText-SemiBold.ttf")
            _PILL_FONT.append(ImageFont.truetype(skin, 18))
        except Exception:
            _PILL_FONT.append(None)
    font = _PILL_FONT[0]
    try:
        tw = font.getlength(text) if font else len(text) * 9.6
    except Exception:
        tw = len(text) * 9.6
    w = int(tw + 2 * PILL_PAD + PILL_STEP - 1) // PILL_STEP * PILL_STEP
    return max(PILL_MIN, min(PILL_MAX, w))


def _trakt_cached(path, params, key, hours):
    from caches.main_cache import cache_object
    from indexers.trakt_api import call_trakt
    return cache_object(call_trakt, key, [path, params], expiration=hours)


def _episode_still(tmdb, season, episode, lang):
    """the episode's still (TMDb), cached a week"""
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    try:
        ep = cache_object(tmdb_api.get_tmdb, f"sd_still_{tmdb}_{season}_{episode}",
                          f"/3/tv/{tmdb}/season/{season}/episode/{episode}?language={lang}", expiration=168) or {}
        return ep.get("still_path") or ""
    except Exception:
        return ""


def _trakt_entries():
    """Trakt's paused playback and the shows watched lately, less those hidden from progress: (when, "paused" | "next", row)"""
    import datetime
    from indexers import trakt_api
    entries = [((d.get("paused_at") or ""), "paused", d) for d in (trakt_api.trakt_playback_progress() or [])]
    try:
        since = (datetime.datetime.utcnow() - datetime.timedelta(days=NEXT_UP_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
        watched = trakt_api.call_trakt("/sync/watched/shows", {"extended": "noseasons"}) or []
        hidden = _trakt_cached("/users/hidden/progress_watched", {"type": "show", "limit": 1000},
                               "sd_trakt_hidden_progress", 6) or []
        hidden_ids = {(h.get("show") or {}).get("ids", {}).get("trakt") for h in hidden}
        for w in watched:
            when = w.get("last_watched_at") or ""
            if when >= since and w.get("show", {}).get("ids", {}).get("trakt") not in hidden_ids:
                entries.append((when, "next", w))
    except Exception as e:
        import xbmc
        xbmc.log(f"Grid helper: no Next Up ({e})", xbmc.LOGWARNING)
    return entries


def continue_items(limit=20):
    """Home's Continue Watching, newest first, one entry per film / show, from the service POV itself uses (its Watched
    Status Provider): MDBList (mdbl.py) or Trakt, always with POV's own sign-in:
    - Trakt's paused playback (POV saves it when you stop between 5 and 80 %; Nuvio and other Trakt players too): the
      film or episode, how much is left, POV's play link (POV resumes from it);
    - Next Up: each show watched in the last NEXT_UP_DAYS days (Trakt's history; not one hidden from progress on Trakt)
      whose next aired episode is unwatched (Trakt's own progress): that episode, from its start.
    A show's newest entry wins (a paused episode watched past, a next episode paused in). Finished films drop off:
    POV clears their paused entry when it marks them watched (80 %).
    [(path, ListItem, False)] with the backdrop / the episode's still and the tile's properties."""
    import mdbl
    import xbmcgui
    from indexers import tmdb_api
    from modules import settings
    lang = settings.get_language()
    if mdbl.active():
        mdbl.sync()
        entries = mdbl.entries(NEXT_UP_DAYS)
    else:
        entries = _trakt_entries()
    entries.sort(key=lambda e: e[0], reverse=True)
    out, seen = [], set()
    for when, how, d in entries:
        try:
            if how == "paused" and d.get("type") == "movie":
                tmdb = d["movie"]["ids"].get("tmdb")
                if not tmdb or ("m", tmdb) in seen:
                    continue
                seen.add(("m", tmdb))
                meta = tmdb_api.movie_details(tmdb, lang) or {}
                title = meta.get("title") or d["movie"].get("title", "")
                runtime = meta.get("runtime") or d["movie"].get("runtime")
                path = f"plugin://plugin.video.pov/?mode=play_media&mediatype=movie&tmdb_id={tmdb}"
                props = {"kind": "movie", "sxe": "", "eptitle": "", "year": str(d["movie"].get("year") or (meta.get("release_date") or "")[:4])}
                progress, still = float(d.get("progress") or 0), ""
            elif how == "paused" and d.get("type") == "episode":
                tmdb = d["show"]["ids"].get("tmdb")
                if not tmdb or ("s", tmdb) in seen:
                    continue
                ep = d["episode"]
                s, e = ep.get("season"), ep.get("number")
                if not s:
                    continue
                seen.add(("s", tmdb))
                meta = tmdb_api.tvshow_details(tmdb, lang) or {}
                runtime = ep.get("runtime") or (meta.get("episode_run_time") or [0])[0] or 0
                title = meta.get("name") or d["show"].get("title", "")
                path = f"plugin://plugin.video.pov/?mode=play_media&mediatype=episode&tmdb_id={tmdb}&season={s}&episode={e}"
                props = {"kind": "episode", "sxe": f"S{s} E{e}", "eptitle": ep.get("title") or "", "year": ""}
                progress, still = float(d.get("progress") or 0), _episode_still(tmdb, s, e, lang)
            elif how == "next":
                ids = d["show"]["ids"]
                tmdb = ids.get("tmdb")
                if not tmdb or ("s", tmdb) in seen:
                    continue
                if "watched" in d:      # MDBList: worked out from the episodes watched
                    found = mdbl.next_episode(tmdb, d["watched"], lang)
                    nxt = {"season": found[0], "number": found[1]["episode_number"], "title": found[1].get("name")} if found else {}
                else:   # Trakt's progress for the show (its next aired, unwatched episode), cached until you watch more
                    prog = _trakt_cached(f"/shows/{ids['trakt']}/progress/watched",
                                         {"hidden": "false", "specials": "false", "count_specials": "false"},
                                         f"sd_trakt_progress_{ids['trakt']}_{when}", 168) or {}
                    nxt = prog.get("next_episode") or {}
                s, e = nxt.get("season"), nxt.get("number")
                if not s or not e:
                    continue
                seen.add(("s", tmdb))
                meta = tmdb_api.tvshow_details(tmdb, lang) or {}
                runtime = 0
                title = meta.get("name") or d["show"].get("title", "")
                path = f"plugin://plugin.video.pov/?mode=play_media&mediatype=episode&tmdb_id={tmdb}&season={s}&episode={e}"
                props = {"kind": "episode", "sxe": f"S{s} E{e}", "eptitle": nxt.get("title") or "", "year": ""}
                progress, still = 0.0, _episode_still(tmdb, s, e, lang)
            else:
                continue
        except Exception:
            continue
        backdrop, poster = meta.get("backdrop_path"), meta.get("poster_path")
        if still:
            art = f"https://image.tmdb.org/t/p/w780{still}"
        else:
            art = f"https://image.tmdb.org/t/p/w780{backdrop}" if backdrop else (f"https://image.tmdb.org/t/p/w500{poster}" if poster else "")
        li = xbmcgui.ListItem(title)
        li.setArt({"thumb": art, "icon": art, "fanart": f"https://image.tmdb.org/t/p/w1280{backdrop}" if backdrop else ""})
        nextup = how == "next"
        left = "Next Up" if nextup else minutes_left(runtime, progress)
        details = "  ·  ".join(x for x in (props["sxe"], props["eptitle"], "next episode" if nextup else left) if x)
        props["poster"] = f"https://image.tmdb.org/t/p/w500{poster}" if poster else ""
        props["plot"] = meta.get("overview") or ""
        props["mins"] = str(runtime or meta.get("runtime") or (meta.get("episode_run_time") or [0])[0]
                            or (meta.get("last_episode_to_air") or {}).get("runtime") or "")
        props["facts"] = "  ·  ".join(x for x in (props["sxe"], props["eptitle"], props["year"]) if x)
        props.update({"tmdb": str(tmdb), "left": left, "pillw": str(pill_width(left)) if left else "",
                      "path": path, "tabs": details, "nextup": "1" if nextup else "",
                      "progress": "" if nextup else str(int(progress)),
                      "p20": "" if nextup else str(max(1, min(20, round(progress / 5)))),
                      "hero": f"https://image.tmdb.org/t/p/w1280{backdrop}" if backdrop else ""})
        li.setProperties(props)
        out.append((path, li, False))
        if len(out) >= limit:
            break
    return out
