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
from __future__ import annotations

import colorsys
import datetime
import html
import inspect
import io
import json
import os
import urllib.request
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import xbmc

from shared import DATA, HOME, NETWORK_ERRORS, POV_PLUGIN, Item, log, read_json, tmdb_image

if TYPE_CHECKING:
    from PIL import Image

Colour = tuple[float, float, float]     # red, green, blue, 0 to 1
Start = tuple[Any, ...]                 # the page's first button: its word, season, episode, title, what is left of it

TINTS = os.path.join(DATA, "tints.json")
CAST_MAX = 15
PLAY = POV_PLUGIN + "mode=play_media&mediatype=episode&tmdb_id={}&season={}&episode={}"


# ---- the show's colour -----------------------------------------------------------------------------------------
def _hex(rgb: tuple[float, float, float], alpha: str = "FF") -> str:
    return alpha + "".join(f"{max(0, min(255, round(c * 255))):02X}" for c in rgb)


def _tones(rgb: list[int]) -> tuple[Colour, Colour]:
    """the backdrop's colour as two grounds: dark for night, light for day; same hue, calm saturation"""
    h, _light, s = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
    night = colorsys.hls_to_rgb(h, 0.15, min(s, 0.55) * 0.9)
    day = colorsys.hls_to_rgb(h, 0.87, min(s, 0.5) * 0.8)
    return night, day


def _main_colour(img: Image.Image) -> tuple[int, ...]:
    """the colour that says most about the picture: frequent, and coloured rather than grey"""
    small = img.convert("RGB").resize((96, 54))
    reduced = small.quantize(colors=8, method=1)
    palette = reduced.getpalette()
    best, best_score = (90, 90, 90), -1
    for count, idx in sorted(reduced.getcolors(), reverse=True):
        rgb = tuple(palette[idx * 3: idx * 3 + 3])
        _hue, light, saturation = colorsys.rgb_to_hls(*[c / 255 for c in rgb])
        if light < 0.08 or light > 0.94:
            continue
        score = count * (0.1 + saturation) ** 2 * (1 - abs(light - 0.5))
        if score > best_score:
            best, best_score = rgb, score
    return best


def tint(tmdb: str, backdrop_path: str) -> dict[str, str]:
    """{tint.n, tint.d, tint.n.veil, tint.d.veil} for the show, cached on disk (the picture doesn't change)"""
    cache = read_json(TINTS) or {}
    rgb = cache.get(str(tmdb))
    if rgb is None and backdrop_path:
        try:
            from PIL import Image
            with urllib.request.urlopen(tmdb_image(backdrop_path, "w300"), timeout=10) as r:
                rgb = list(_main_colour(Image.open(io.BytesIO(r.read()))))
            cache[str(tmdb)] = rgb
            os.makedirs(DATA, exist_ok=True)
            with open(TINTS, "w", encoding="utf-8") as f:
                json.dump(cache, f)
        except (ImportError, *NETWORK_ERRORS) as e:     # no Pillow, or no picture: the theme's own ground
            log(f"no colour for the series page ({type(e).__name__})", xbmc.LOGDEBUG)
    if not rgb:
        return {}
    night, day = _tones(rgb)
    return {"tint.n": _hex(night), "tint.d": _hex(day), "tint.n.veil": _hex(night, "DB"), "tint.d.veil": _hex(day, "DB")}


# ---- where to start ----------------------------------------------------------------------------------------------
def _minutes_left(runtime: Any, progress: Any) -> str:
    try:
        left = round(int(runtime) * (100 - float(progress)) / 100)
    except (TypeError, ValueError):             # (either of them isn't known)
        return ""
    return f"{left} min left" if left > 0 else ""


def _next_from_mdblist(tmdb: str, data: dict[str, Any], lang: str, start: tuple[str, int, int, str, str]) -> Start:
    import mdbl
    try:
        button = mdbl.button(tmdb, lang)
    except Exception as e:                      # (POV's own code runs in there: anything can come out)
        mdbl.log(f"series page ({e})")
        return start
    if not button:
        return start
    if button[0] == "resume":
        _how, season, episode, title, runtime, progress = button
        return "Resume", season, episode, title, _minutes_left(runtime or _usual_runtime(data), progress)
    if button[0] == "next":
        _how, season, episode, title = button
        return "Next up", season, episode, title, ""
    return "Watch again", *start[1:]


def _next_from_trakt(tmdb: int | str, imdb: str | None, data: dict[str, Any], start: Start) -> Start:
    from hub import _trakt_cached
    from indexers import trakt_api
    for paused in trakt_api.trakt_playback_progress() or []:
        if paused.get("type") == "episode" and str(paused.get("show", {}).get("ids", {}).get("tmdb")) == str(tmdb):
            episode = paused.get("episode", {})
            return ("Resume", episode.get("season"), episode.get("number"), episode.get("title") or "",
                    _minutes_left(episode.get("runtime") or _usual_runtime(data), paused.get("progress") or 0))
    show_id = imdb
    if not show_id:
        found = _trakt_cached(f"/search/tmdb/{tmdb}", {"type": "show"}, f"sd_trakt_find_{tmdb}", 720) or []
        show_id = found[0].get("show", {}).get("ids", {}).get("trakt") if found else None
    if not show_id:
        return start
    progress = trakt_api.call_trakt(f"/shows/{show_id}/progress/watched",
                                    {"hidden": "false", "specials": "false", "count_specials": "false"}) or {}
    following, completed = progress.get("next_episode") or {}, progress.get("completed")
    if following.get("season") and following.get("number"):
        return "Next up" if completed else start[0], following["season"], following["number"], following.get("title") or "", ""
    if completed and completed >= (progress.get("aired") or 1):
        return "Watch again", *start[1:]
    return start


def _usual_runtime(data: dict[str, Any]) -> int:
    return (data.get("episode_run_time") or [0])[0]


def next_up(tmdb: str, imdb: str, data: dict[str, Any], lang: str) -> tuple[str, int, int, str, str]:
    """(label, season, episode, title, sub) for the hero's button, from the service POV uses (MDBList or Trakt):
    a paused episode, else the next one, else the first one"""
    import mdbl
    from modules import settings
    first = next((s for s in sorted(data.get("seasons", []), key=lambda s: s.get("season_number", 0))
                  if s.get("season_number") and s.get("episode_count")), None)
    start = ("Start watching", first["season_number"] if first else 1, 1, "", "")
    if mdbl.active():
        return _next_from_mdblist(tmdb, data, lang, start)
    if settings.watched_indicators() != 1:      # (POV's setting: 1 = Trakt)
        return start
    try:
        return _next_from_trakt(tmdb, imdb, data, start)
    except Exception as e:                      # (POV's own code runs in there: anything can come out)
        log(f"series page, no Trakt progress ({e})")
        return start


# ---- the show ---------------------------------------------------------------------------------------------------
def _years(data: dict[str, Any]) -> str:
    first, last = (data.get("first_air_date") or "")[:4], (data.get("last_air_date") or "")[:4]
    if not first:
        return ""
    if data.get("in_production") or data.get("status") in ("Returning Series", "In Production"):
        return f"{first} – now"
    return first if first == last or not last else f"{first} – {last}"


def _language(code: str) -> str:
    return xbmc.convertLanguage(code, xbmc.ENGLISH_NAME) or code.upper()


def show_props(tmdb: str) -> dict[str, str]:
    from links import details
    from modules import settings
    data = details(tmdb, True)
    today = datetime.date.today().isoformat()
    seasons = [s for s in data.get("seasons", []) if s.get("season_number") and s.get("episode_count")
               and (s.get("air_date") or "9999") <= today]
    imdb = (data.get("external_ids") or {}).get("imdb_id") or ""
    # TMDb has stopped filling episode_run_time for many shows: the latest episode's length instead
    runtime = _usual_runtime(data) or (data.get("last_episode_to_air") or {}).get("runtime") or 0
    label, season, episode, title, sub = next_up(tmdb, imdb, data, settings.get_language())
    season_poster = next((s.get("poster_path") for s in data.get("seasons", []) if s.get("season_number") == season), None)
    props = {
        "sd.tmdb": str(tmdb), "seasons": str(len(seasons)),
        "next.label": f"{label}  ·  S{season} E{episode}", "next.season": str(season), "next.episode": str(episode),
        "next.title": title, "next.sub": sub, "next.path": PLAY.format(tmdb, season, episode),
        "next.poster": tmdb_image(season_poster or data.get("poster_path"), "w500"),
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
    for n, actor in enumerate([c for c in data.get("credits", {}).get("cast", []) if c.get("name")][:CAST_MAX]):
        props.update({f"cast.{n}.name": actor["name"], f"cast.{n}.role": actor.get("character") or "",
                      f"cast.{n}.thumb": tmdb_image(actor.get("profile_path"), "w470_and_h470_face")})
    tints = tint(tmdb, data.get("backdrop_path"))
    props.update(tints)
    for k, v in tints.items():   # the page's colour while it reloads (Includes_Series.xml: Series_Tint)
        HOME.setProperty(f"sd.series.{k}", v)
    HOME.setProperty("sd.series.tint.tmdb", str(tmdb) if tints else "")
    if data.get("backdrop_path"):
        props["backdrop"] = tmdb_image(data["backdrop_path"], "original")
    return props


def mark(params: dict[str, str]) -> None:
    if params.get("tag"):
        HOME.clearProperty("mj.pbusy")          # (before the next one starts)
        HOME.setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", params.get("tmdb_id", "1")))


def _place(place: int, kind: str, key: str | None, back_ok: Callable = lambda: True) -> int:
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
            log(f"no place to go back to in the {kind} list", xbmc.LOGDEBUG)
    HOME.clearProperty(f"sd.series.back.{kind}")
    return target


def pov_items(menu: Any, args: dict[str, Any]) -> list[Item]:
    """what POV's Seasons / Episodes builds: since POV 6.12.14 build_season_list(position, args) fills menu.items, before that
    build_season_list(args) returned them"""
    if "position" in inspect.signature(menu.build_season_list).parameters:
        menu.build_season_list(None, args)
        return menu.items
    return menu.build_season_list(args)


def seasons(handle: int, params: dict[str, str], add_items: Callable) -> None:
    from menus.seasons import Seasons
    items = pov_items(Seasons({"mode": "build_season_list", "tmdb_id": params["tmdb_id"]}), {"tmdb_id": params["tmdb_id"]})
    want, place = str(params.get("next", "")), 0
    for n, (_path, li, _folder) in enumerate(items):
        number = str(li.getVideoInfoTag().getSeason())
        li.setProperty("season", number)
        if number == want:
            place = n
    add_items(handle, items)
    HOME.setProperty("sd.series.spos", str(_place(place, "s", want)))


def episodes(handle: int, params: dict[str, str], add_items: Callable) -> None:
    from menus.seasons import Episodes
    season = params.get("season") or "1"
    items = pov_items(
        Episodes({"mode": "build_episode_list", "tmdb_id": params["tmdb_id"], "season": season}),
        {"tmdb_id": params["tmdb_id"], "season": int(season) if season.isdigit() else season})
    place, starts_here = 0, str(params.get("next")) == str(season)
    if starts_here:
        for n, (_path, li, _folder) in enumerate(items):
            if str(li.getVideoInfoTag().getEpisode()) == str(params.get("nexte")):
                place = n
    from hub import minutes_left, pill_width
    for _path, li, _folder in items:
        tag = li.getVideoInfoTag()
        tag.setPlot(html.unescape(tag.getPlot()))   # TMDb's text arrives with HTML entities (Schmidt &amp; Cece)
        li.setLabel(html.unescape(li.getLabel()))
        li.setProperty("sxe", f"S{tag.getSeason()} E{tag.getEpisode()}")
        # the state pill (the skin's SD_StatePill, as on Continue Watching): watched, or how long is left
        left, progress = "", li.getProperty("watchedprogress")
        watched = tag.getPlayCount() > 0
        if not watched and progress not in ("", "0"):
            try:
                left = minutes_left(tag.getDuration() // 60, float(progress))
            except ValueError:
                log("an episode's progress isn't a number", xbmc.LOGDEBUG)
        li.setProperties({"left": left, "pillw": str(pill_width(left)) if left else "", "watched": "1" if watched else ""})
    add_items(handle, items)
    key = f"{season}x{params.get('nexte')}" if starts_here else None
    HOME.setProperty("sd.series.epos", str(_place(
        place, "e", key, back_ok=lambda: HOME.getProperty("sd.series.back.season") == str(season))))
