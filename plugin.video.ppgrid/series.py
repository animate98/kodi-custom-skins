"""Six Degrees Custom's series page (skin.sixdegrees.custom, window 1161; tools/make_sd_series.py).

Routes (grid.py), loaded one after another by the page (each marks Window(Home).Property(sd.loaded.<tag>) = stamp):
    ?mode=sd_series&tmdb_id=N&tag=sr&stamp=S     the show, as POV's item, with:
            tint.n / tint.d          its colour: the backdrop's own hue, dark (night) and light (day), FFrrggbb
            tint.n.veil / .d.veil    the same at 86 % (the page past the hero)
            next.label / next.path   the hero's button: Resume / Next up / Start watching, POV's play link
            next.season / next.episode / next.title / next.poster
            seasons                  aired seasons (specials aside)
            cast.N.name / .role / .thumb   up to CAST_MAX people, TMDb's order
            d.status / d.years / d.runtime / d.network / d.creator / d.country / d.language / d.episodes
    ?mode=sd_seasons&tmdb_id=N&next=S              POV's seasons; sd.series.spos = where to put the list (_place)
    ?mode=sd_episodes&tmdb_id=N&season=S&next=S2&nexte=E   POV's episodes of S; sd.series.epos (_place)
"""
import colorsys
import datetime
import json
import os
import urllib.request

import xbmc
import xbmcgui
import xbmcvfs

ME = "plugin.video.ppgrid"
DATA = xbmcvfs.translatePath(f"special://profile/addon_data/{ME}/")
TINTS = os.path.join(DATA, "tints.json")
HOME = xbmcgui.Window(10000)
IMG = "https://image.tmdb.org/t/p/"
CAST_MAX = 15
PLAY = "plugin://plugin.video.pov/?mode=play_media&mediatype=episode&tmdb_id={}&season={}&episode={}"


# ---- the show's colour -----------------------------------------------------------------------------------------
def _hex(rgb, alpha="FF"):
    return alpha + "".join(f"{max(0, min(255, round(c * 255))):02X}" for c in rgb)


def _tones(rgb):
    """the backdrop's colour as two grounds: dark for night, light for day; same hue, calm saturation"""
    h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
    night = colorsys.hls_to_rgb(h, 0.15, min(s, 0.55) * 0.9)
    day = colorsys.hls_to_rgb(h, 0.87, min(s, 0.5) * 0.8)
    return night, day


def _pick(img):
    """the colour that says most about the picture: frequent, and coloured rather than grey"""
    small = img.convert("RGB").resize((96, 54))
    pal = small.quantize(colors=8, method=1)
    counts = sorted(pal.getcolors(), reverse=True)
    palette = pal.getpalette()
    best, score = (90, 90, 90), -1
    for count, idx in counts:
        rgb = tuple(palette[idx * 3: idx * 3 + 3])
        h, l, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
        if l < 0.08 or l > 0.94:
            continue
        sc = count * (0.1 + s) ** 2 * (1 - abs(l - 0.5))
        if sc > score:
            best, score = rgb, sc
    return best


def tint(tmdb, backdrop_path):
    """{tint.n, tint.d, tint.n.veil, tint.d.veil} for the show, cached on disk (the picture doesn't change)"""
    try:
        with open(TINTS) as f:
            cache = json.load(f)
    except Exception:
        cache = {}
    rgb = cache.get(str(tmdb))
    if rgb is None and backdrop_path:
        try:
            from PIL import Image
            import io
            with urllib.request.urlopen(f"{IMG}w300{backdrop_path}", timeout=10) as r:
                rgb = list(_pick(Image.open(io.BytesIO(r.read()))))
            cache[str(tmdb)] = rgb
            os.makedirs(DATA, exist_ok=True)
            with open(TINTS, "w") as f:
                json.dump(cache, f)
        except Exception:
            rgb = None   # no Pillow, or no picture: the theme's own ground
    if not rgb:
        return {}
    night, day = _tones(rgb)
    return {"tint.n": _hex(night), "tint.d": _hex(day), "tint.n.veil": _hex(night, "DB"), "tint.d.veil": _hex(day, "DB")}


# ---- where to start ----------------------------------------------------------------------------------------------
def _minutes_left(runtime, progress):
    try:
        left = round(int(runtime) * (100 - float(progress)) / 100)
        return f"{left} min left" if left > 0 else ""
    except Exception:
        return ""


def next_up(tmdb, imdb, data, lang):
    """(label, season, episode, title, sub) for the hero's button, from the service POV uses (MDBList or Trakt):
    a paused episode, else the next one, else the first one"""
    import mdbl
    from hub import _trakt_cached
    from indexers import trakt_api
    from modules import settings
    first = next((s for s in sorted(data.get("seasons", []), key=lambda s: s.get("season_number", 0))
                  if s.get("season_number") and s.get("episode_count")), None)
    start = ("Start watching", first["season_number"] if first else 1, 1, "", "")
    if mdbl.active():
        try:
            b = mdbl.button(tmdb, lang)
        except Exception as e:
            mdbl.log(f"series page ({e})")
            b = None
        if not b:
            return start
        if b[0] == "resume":
            return ("Resume", b[1], b[2], b[3], _minutes_left(b[4] or (data.get("episode_run_time") or [0])[0], b[5]))
        return ("Next up",) + b[1:] + ("",) if b[0] == "next" else ("Watch again",) + start[1:]
    if settings.watched_indicators() != 1:
        return start
    try:
        for p in trakt_api.trakt_playback_progress() or []:
            if p.get("type") == "episode" and str(p.get("show", {}).get("ids", {}).get("tmdb")) == str(tmdb):
                ep = p.get("episode", {})
                runtime = ep.get("runtime") or (data.get("episode_run_time") or [0])[0]
                return ("Resume", ep.get("season"), ep.get("number"), ep.get("title") or "",
                        _minutes_left(runtime, p.get("progress") or 0))
        show_id = imdb
        if not show_id:
            found = _trakt_cached(f"/search/tmdb/{tmdb}", {"type": "show"}, f"sd_trakt_find_{tmdb}", 720) or []
            show_id = (found[0].get("show", {}).get("ids", {}).get("trakt") if found else None)
        if not show_id:
            return start
        prog = trakt_api.call_trakt(f"/shows/{show_id}/progress/watched",
                                    {"hidden": "false", "specials": "false", "count_specials": "false"}) or {}
        nxt = prog.get("next_episode") or {}
        if nxt.get("season") and nxt.get("number"):
            if not prog.get("completed"):
                return start[:1] + (nxt["season"], nxt["number"], nxt.get("title") or "", "")
            return ("Next up", nxt["season"], nxt["number"], nxt.get("title") or "", "")
        if prog.get("completed") and prog.get("completed") >= (prog.get("aired") or 1):
            return ("Watch again",) + start[1:]
    except Exception as e:
        import xbmc
        xbmc.log(f"Grid helper: series page, no Trakt progress ({e})", xbmc.LOGWARNING)
    return start


# ---- the show ---------------------------------------------------------------------------------------------------
def _years(data):
    a, b = (data.get("first_air_date") or "")[:4], (data.get("last_air_date") or "")[:4]
    if not a:
        return ""
    if data.get("in_production") or data.get("status") in ("Returning Series", "In Production"):
        return f"{a} – now"
    return a if a == b or not b else f"{a} – {b}"


def _language(code):
    try:
        import xbmc
        return xbmc.convertLanguage(code, xbmc.ENGLISH_NAME) or code.upper()
    except Exception:
        return code.upper()


def show_props(tmdb):
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    from modules import settings
    lang = settings.get_language()
    data = cache_object(tmdb_api.tvshow_details, f"sd_station_tv_{tmdb}_{lang}", [tmdb, lang], expiration=168) or {}
    today = datetime.date.today().isoformat()
    seasons = [s for s in data.get("seasons", []) if s.get("season_number") and s.get("episode_count")
               and (s.get("air_date") or "9999") <= today]
    imdb = (data.get("external_ids") or {}).get("imdb_id") or ""
    # TMDb has stopped filling episode_run_time for many shows: the latest episode's length instead
    runtime = (data.get("episode_run_time") or [0])[0] or (data.get("last_episode_to_air") or {}).get("runtime") or 0
    label, s, e, title, sub = next_up(tmdb, imdb, data, lang)
    season_poster = next((x.get("poster_path") for x in data.get("seasons", []) if x.get("season_number") == s), None)
    poster = season_poster or data.get("poster_path")
    props = {
        "sd.tmdb": str(tmdb), "seasons": str(len(seasons)),
        "next.label": f"{label}  ·  S{s} E{e}", "next.season": str(s), "next.episode": str(e),
        "next.title": title, "next.sub": sub, "next.path": PLAY.format(tmdb, s, e),
        "next.poster": f"{IMG}w500{poster}" if poster else "",
        "d.status": {"Returning Series": "Still running", "Ended": "Ended", "Canceled": "Cancelled",
                     "In Production": "In production"}.get(data.get("status"), data.get("status") or ""),
        "d.years": _years(data),
        "d.runtime": f"{runtime} min" if runtime else "",
        "d.network": ", ".join(n.get("name", "") for n in data.get("networks", [])[:3]),
        "d.creator": ", ".join(c.get("name", "") for c in data.get("created_by", [])[:3]),
        "d.country": ", ".join(data.get("origin_country", [])[:3]),
        "d.language": _language(data.get("original_language") or ""),
        "d.episodes": str(data.get("number_of_episodes") or ""),
    }
    for n, c in enumerate([c for c in data.get("credits", {}).get("cast", []) if c.get("name")][:CAST_MAX]):
        props.update({f"cast.{n}.name": c["name"], f"cast.{n}.role": c.get("character") or "",
                      f"cast.{n}.thumb": f"{IMG}w470_and_h470_face{c['profile_path']}" if c.get("profile_path") else ""})
    tints = tint(tmdb, data.get("backdrop_path"))
    props.update(tints)
    for k, v in tints.items():   # the page's colour while it reloads (Includes_Series.xml: Series_Tint)
        HOME.setProperty(f"sd.series.{k}", v)
    HOME.setProperty("sd.series.tint.tmdb", str(tmdb) if tints else "")
    if data.get("backdrop_path"):
        props["backdrop"] = f"{IMG}original{data['backdrop_path']}"
    return props


def mark(params):
    if params.get("tag"):
        HOME.clearProperty("mj.pbusy")          # (before the next one starts)
        HOME.setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", params.get("tmdb_id", "1")))


def _place(place, kind, key, back_ok=lambda: True):
    """where the page puts its list once these items are in (0-based; -1: leave it):
    - place, the season / episode to start at, when that has changed since the page last put it there
      (sd.series.nextkey.<kind>): on opening the page (it clears the keys), and after you've watched something;
    - else where you were when you pressed OK (sd.series.back.<kind>, 1-based, set by the page): the reload after
      watching empties the lists.
    key None: this load has nothing to do with where to start (another season)."""
    target = -1
    if key is not None and HOME.getProperty(f"sd.series.nextkey.{kind}") != str(key):
        HOME.setProperty(f"sd.series.nextkey.{kind}", str(key))
        target = place
    elif HOME.getProperty(f"sd.series.back.{kind}") and back_ok():
        try:
            target = int(HOME.getProperty(f"sd.series.back.{kind}")) - 1
        except ValueError:
            pass
    HOME.clearProperty(f"sd.series.back.{kind}")
    return target


def pov_items(menu, args):
    """what POV's Seasons / Episodes builds: since POV 6.12.14 build_season_list(position, args) fills menu.items, before that
    build_season_list(args) returned them"""
    import inspect
    if "position" in inspect.signature(menu.build_season_list).parameters:
        menu.build_season_list(None, args)
        return menu.items
    return menu.build_season_list(args)


def seasons(handle, params, add_items):
    from menus.seasons import Seasons
    items = pov_items(Seasons({"mode": "build_season_list", "tmdb_id": params["tmdb_id"]}), {"tmdb_id": params["tmdb_id"]})
    want, place = str(params.get("next", "")), 0
    for n, (_u, li, _f) in enumerate(items):
        num = str(li.getVideoInfoTag().getSeason())
        li.setProperty("season", num)
        if num == want:
            place = n
    add_items(handle, items)
    HOME.setProperty("sd.series.spos", str(_place(place, "s", want)))


def episodes(handle, params, add_items):
    from menus.seasons import Episodes
    season = params.get("season") or "1"
    items = pov_items(
        Episodes({"mode": "build_episode_list", "tmdb_id": params["tmdb_id"], "season": season}),
        {"tmdb_id": params["tmdb_id"], "season": int(season) if season.isdigit() else season})
    place = 0
    if str(params.get("next")) == str(season):
        for n, (_u, li, _f) in enumerate(items):
            if str(li.getVideoInfoTag().getEpisode()) == str(params.get("nexte")):
                place = n
    import html
    from hub import minutes_left, pill_width
    for _u, li, _f in items:
        tag = li.getVideoInfoTag()
        tag.setPlot(html.unescape(tag.getPlot()))   # TMDb's text arrives with HTML entities (Schmidt &amp; Cece)
        li.setLabel(html.unescape(li.getLabel()))
        li.setProperty("sxe", f"S{tag.getSeason()} E{tag.getEpisode()}")
        # the state pill (the skin's SD_StatePill, as on Continue Watching): watched, or how long is left
        left, prog = "", li.getProperty("watchedprogress")
        watched = tag.getPlayCount() > 0
        if not watched and prog not in ("", "0"):
            try:
                left = minutes_left(tag.getDuration() // 60, float(prog))
            except ValueError:
                left = ""
        li.setProperties({"left": left, "pillw": str(pill_width(left)) if left else "", "watched": "1" if watched else ""})
    add_items(handle, items)
    key = f"{season}x{params.get('nexte')}" if str(params.get("next")) == str(season) else None
    HOME.setProperty("sd.series.epos", str(_place(place, "e", key, back_ok=lambda: HOME.getProperty("sd.series.back.season") == str(season))))
