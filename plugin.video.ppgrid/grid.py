"""Passe-partout grid helper: one page of a POV list, with small posters.

    plugin://plugin.video.ppgrid/?mode=build_movie_list&action=tmdb_movies_trending&new_page=2

The parameters are POV's own. POV's list code runs here, in this add-on's Python - not as a second plugin call:
Kodi 22 RC's Python crashes when two add-on interpreters start or stop together, and asking POV for the list
would be exactly that. Every title gets art "gridposter" = the TMDb poster at w342 (POV's "poster" stays as it
is, full size, for the info page). POV's "Next page" item is left out, and the play links stay POV's.

Six Degrees Custom's map (skin.sixdegrees.custom) also comes from here, as POV-built films:

    ?mode=sd_station&tmdb_id=N             the centre film, with director.0(.id), cast.0-3.name(.id), genre.0(.id)
    ?mode=sd_line&kind=dir|cast|yg&...     a line: a person's films (id=person) or year + genre (year=, genre=),
                                           most popular first, without the centre film (exclude=); when done it
                                           sets Window(Home).Property(sd.loaded.<tag>) = exclude, so the skin can
                                           load the next line only then (Kodi 22 RC: one Python at a time)
    ?mode=sd_surprise                      a few random films from a random Trending / Popular page
    ?mode=sd_series / sd_seasons / sd_episodes   the series page (series.py)

Every sd_ route takes media=tvshows for series instead (the creator in place of the director, TV credits, first-air
year + genre); Home's lines and the See all station carry kind=movies|tvshows.
"""
from __future__ import annotations

import datetime
import random
import re
import sys
from collections.abc import Callable
from importlib import import_module
from types import ModuleType
from typing import Any

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

POV = "plugin.video.pov"

# POV's code asks Kodi "which add-on am I?" through xbmcaddon.Addon(); here that would be this helper
# (Kodi keeps this add-on's Python between calls - reuselanguageinvoker - so every patch below is put on the original,
# kept on its module the first time, never on the patch of a call before)
_Addon = xbmcaddon._sd_real = getattr(xbmcaddon, "_sd_real", xbmcaddon.Addon)
xbmcaddon.Addon = lambda id="", *a, **k: _Addon(id or POV)

sys.path.insert(0, xbmcvfs.translatePath(f"special://home/addons/{POV}/resources/lib"))
sys.path.insert(0, xbmcvfs.translatePath("special://home/addons/plugin.video.ppgrid/"))   # hub.py

from urllib.parse import parse_qsl  # noqa: E402
from modules import kodi_utils  # noqa: E402
from shared import (HOME, NOOP, PLUGIN, POV_PLUGIN, Item, Params, end_list, log, log_error, tmdb_id_of,
                    tmdb_image)  # noqa: E402

PARAMS = {}   # this call's parameters (add_items reads home= / seeall=)
CREATORS = {}  # tmdb id -> "created by" names (POV's series items carry no creator; patch_tv() collects them)
SMALL = re.compile(r"(image\.tmdb\.org/t/p/)[^/]+/")
POV_MENUS = {"build_movie_list": "menus.movies", "build_tvshow_list": "menus.tvshows"}


def pov_menu(mode: str) -> ModuleType:
    """POV's module that builds this kind of list"""
    return import_module(POV_MENUS[mode])


def is_tv() -> bool:
    return PARAMS.get("media") in ("tv", "tvshows") or PARAMS.get("mode") == "build_tvshow_list"


def patch_tv() -> None:
    """note each series' creators as POV builds its meta, for Home's "dir" (the map's up line is the creator)"""
    import menus.tvshows as tv
    meta = tv._sd_meta = getattr(tv, "_sd_meta", tv.tvshow_meta)

    def tvshow_meta(*args: Any, **kwargs: Any) -> dict[str, Any]:
        show = meta(*args, **kwargs)
        if isinstance(show, dict) and show.get("created_by") not in (None, "", "N/A"):
            CREATORS[str(show.get("tmdb_id"))] = show["created_by"]
        return show
    tv.tvshow_meta = tvshow_meta


def home_properties(url: str, listitem: xbmcgui.ListItem, pos: int, kind: str) -> dict[str, str]:
    """what Six Degrees Custom's Home lines read from a title: its start line, preview and boarding"""
    tag = listitem.getVideoInfoTag()
    rating = tag.getRating()
    tmdb = tmdb_id_of(listitem)
    directors = CREATORS.get(str(tmdb), "") if kind == "tvshows" else ", ".join(d for d in tag.getDirectors() if d)
    return {
        "tmdb": tmdb,
        "year": str(tag.getYear() or ""),
        "dir": directors,
        "genre": ", ".join(tag.getGenres()),
        "file": url,
        "kind": kind,
        "why": f"★ {rating:.1f}" if rating else "",
        "pos": str(pos),   # its place in the line (Home keeps each line's place: sd.hpos.<line>)
    }


def add_items(handle: int, item_list: list[Item]) -> None:
    home = PARAMS.get("home") == "1"
    kind = "tvshows" if is_tv() else "movies"
    for pos, (url, listitem, _folder) in enumerate(item_list):
        poster = listitem.getArt("poster")
        if poster and "image.tmdb.org/t/p/" in poster:
            listitem.setArt({"gridposter": SMALL.sub(r"\1w342/", poster)})
        if home:
            listitem.setProperties(home_properties(url, listitem, pos, kind))
            listitem.setArt({"icon": listitem.getArt("gridposter") or poster})
    if str(PARAMS.get("mode")).startswith("mj_") or PARAMS.get("mode") == "sd_episodes":
        import fit
        fit.clips(item_list)
    if PARAMS.get("mode") == "mj_row":              # Majan Custom's rows: the first titles, then See all
        import majan
        if PARAMS.get("row") == majan.LAST_EPISODES:
            majan.tidy_episodes(item_list)
        import moments
        if moments.on():
            moments.seen(item_list, is_tv())
        item_list = majan.finish(PARAMS.get("row", ""), item_list)
    xbmcplugin.addDirectoryItems(handle, item_list)
    if home and PARAMS.get("seeall") == "1" and item_list:
        more = xbmcgui.ListItem("See all")
        more.setProperties({"terminus": "yes", "kind": kind})
        xbmcplugin.addDirectoryItem(handle, NOOP, more, False)


def add_dir(handle: int, url_params: dict[str, str], *args: Any, **kwargs: Any) -> None:
    if "new_page" in url_params:
        return  # one page per call: the grid pages itself
    return _add_dir(handle, url_params, *args, **kwargs)


_add_dir = kodi_utils._sd_add_dir = getattr(kodi_utils, "_sd_add_dir", kodi_utils.add_dir)
kodi_utils.add_items = add_items
kodi_utils.add_dir = add_dir
kodi_utils.set_view_mode = lambda *a, **k: None   # the skin's window, not a view to switch

LINE_MAX = 30


def pov_list(ids: list[int | str], id_type: str = "tmdb_id") -> list[dict[str, Any]]:
    """the "list" POV's Menu builds from: since POV 6.12.04 one record per title ({"id": tmdb} or {"movie" / "show":
    {"ids": {"imdb": ...}}}), before that the bare ids (with id_type)"""
    import inspect
    from indexers import metadata
    if next(iter(inspect.signature(metadata.movie_meta).parameters), "") != "media_obj":
        return ids
    if id_type == "tmdb_id":
        return [{"id": i} for i in ids]
    key = "show" if is_tv() else "movie"
    return [{key: {"ids": {id_type.split("_")[0]: i}}} for i in ids]


def series_items(menu: Any) -> list[Item]:
    """POV's series items for a Menu: build_tvshow_results since POV 6.12.14, worker before that"""
    return (getattr(menu, "build_tvshow_results", None) or menu.worker)()


def pov_items(ids: list[int | str]) -> list[Item]:
    """POV's own films (or series) for these TMDb ids, in this order, not yet in a directory"""
    return built_by_pov({"list": pov_list(ids)})


def built_by_pov(more: dict[str, Any]) -> list[Item]:
    mode = "build_tvshow_list" if is_tv() else "build_movie_list"
    menu = pov_menu(mode).Menu({"mode": mode, "action": "sd_map", **more})
    return series_items(menu) if is_tv() else menu.build_movies_results()


def build_ids(handle: int, ids: list[int | str], extra: Callable | None = None) -> None:
    items = pov_items(ids)
    if extra:
        for _path, li, _folder in items:
            extra(li)
    add_items(handle, items)


def end(handle: int) -> None:
    end_list(handle, "tvshows" if is_tv() else "movies")


def loaded(params: dict[str, str], stamp: str = "1") -> None:
    """the list with this tag is in: the skin may load the next one"""
    if params.get("tag"):
        HOME.setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", str(stamp)))


def sd_station(handle: int, params: dict[str, str]) -> None:
    from links import details
    tmdb_id = params.get("tmdb_id")
    data = details(tmdb_id, is_tv())
    if is_tv():
        directors = [c for c in data.get("created_by", []) if c.get("name")]
        year = (data.get("first_air_date") or "")[:4]
    else:
        directors = [c for c in data.get("credits", {}).get("crew", []) if c.get("job") == "Director"]
        year = (data.get("release_date") or "")[:4]
    cast = [c for c in data.get("credits", {}).get("cast", []) if c.get("name")]
    genres = data.get("genres", [])
    props = {"sd.tmdb": str(tmdb_id), "year": year}
    if directors:
        props.update({"director.0": directors[0]["name"], "director.0.id": str(directors[0]["id"])})
    for n, actor in enumerate(cast[:4]):
        props.update({f"cast.{n}.name": actor["name"], f"cast.{n}.id": str(actor["id"])})
    if genres:
        props.update({"genre.0": genres[0]["name"], "genre.0.id": str(genres[0]["id"])})
    build_ids(handle, [tmdb_id], lambda li: li.setProperties(props))
    end(handle)
    loaded(params, tmdb_id)


def today() -> str:
    return datetime.date.today().isoformat()


def is_out(date: str) -> bool:
    """released by today (a TMDb date; none yet = announced only): a line offers what can be watched"""
    return bool(date) and date <= today()


def person_line(person_id: str, kind: str, exclude: str) -> list[int]:
    """a person's films or series as director / creator (kind=dir) or in the cast, most popular first"""
    from indexers import tmdb_api
    media = "tv" if is_tv() else "movie"
    credits = (tmdb_api.tmdb_people_full_info(person_id) or {}).get("combined_credits", {})
    if kind == "dir":
        jobs = ("Creator", "Executive Producer") if media == "tv" else ("Director",)
        pool = [c for c in credits.get("crew", []) if c.get("job") in jobs]
        if media == "tv" and any(c.get("job") == "Creator" and c.get("media_type") == "tv" for c in pool):
            pool = [c for c in pool if c.get("job") == "Creator"]
    else:
        # no documentaries, talk shows, news or reality; no appearances as themselves
        skip = {99, 10763, 10764, 10767}
        pool = [c for c in credits.get("cast", [])
                if not skip & set(c.get("genre_ids", [])) and "self" not in (c.get("character") or "").lower()
                and (c.get("episode_count") or 2) > 1]
    pool = [c for c in pool if c.get("media_type") == media and c.get("poster_path")
            and is_out(c.get("first_air_date" if media == "tv" else "release_date"))]
    pool.sort(key=lambda c: c.get("popularity") or 0, reverse=True)
    return [i for i in dict.fromkeys(c["id"] for c in pool) if str(i) != exclude]


def genre_line(year: str, genre: str, exclude: str) -> list[int]:
    """what came out that year in that genre, most popular first"""
    from indexers import tmdb_api
    if is_tv():
        what = f"discover/tv?first_air_date_year={year}&with_genres={genre}&first_air_date.lte={today()}"
    else:
        what = f"discover/movie?primary_release_year={year}&with_genres={genre}&primary_release_date.lte={today()}"
    data = tmdb_api.tmdb_media_discover(what + "&sort_by=popularity.desc&include_adult=false&page=%s", 1) or {}
    return [r["id"] for r in data.get("results", []) if str(r["id"]) != exclude and r.get("poster_path")]


def sd_line(handle: int, params: dict[str, str]) -> None:
    kind, exclude = params.get("kind"), str(params.get("exclude", ""))
    ids = []
    if kind in ("dir", "cast") and params.get("id"):
        ids = person_line(params["id"], kind, exclude)
    elif kind == "yg" and params.get("year") and params.get("genre"):
        ids = genre_line(params["year"], params["genre"], exclude)
    if ids:
        build_ids(handle, ids[:LINE_MAX])
    end(handle)
    loaded(params, exclude)


def surprise(count: int = 20, out_only: bool = False, further: int = 0) -> list[int]:
    """tonight's surprise: ids from a random Trending / Popular page, the same all day (Six Degrees' line; Majan's heroes,
    which have a Play button: only what is out). further: the draw from that many pages on"""
    draw = random.Random(f"{datetime.date.today()}|{'tvshows' if is_tv() else 'movies'}")
    from indexers import tmdb_api
    if is_tv():
        fetch = draw.choice([tmdb_api.tmdb_tv_trending, tmdb_api.tmdb_tv_popular])
    else:
        fetch = draw.choice([tmdb_api.tmdb_movies_trending, tmdb_api.tmdb_movies_popular])
    data = fetch((draw.randint(1, 5) - 1 + further) % 5 + 1) or {}
    ids = [r["id"] for r in data.get("results", []) if r.get("poster_path") and (r.get("backdrop_path") or not out_only)]
    draw.shuffle(ids)
    if out_only:
        out = {r["id"] for r in data.get("results", []) if is_out(r.get("first_air_date" if is_tv() else "release_date"))}
        ids = [i for i in ids if i in out]
    return ids[:count]


def sd_surprise(handle: int, params: dict[str, str]) -> None:
    build_ids(handle, surprise(int(params.get("count", 6))))
    end(handle)
    loaded(params)


def build_typed(handle: int, typed: list[tuple[str, str]]) -> None:
    """POV items for [(id_type, id), ...] (tmdb_id / imdb_id mixed), in this order"""
    # each built item back to its id (POV numbers its items from 1, and drops one it can't build): by the item's own
    # TMDb / IMDb id, else by POV's position (pov_sort_order, 1-based)
    built = {}
    for id_type in ("tmdb_id", "imdb_id"):
        sub = [i for t, i in typed if t == id_type]
        if not sub:
            continue
        uid = "tmdb" if id_type == "tmdb_id" else "imdb"
        for item in built_by_pov({"list": pov_list(sub, id_type), "id_type": id_type}):
            li = item[1]
            own_id = li.getUniqueID(uid) or li.getVideoInfoTag().getUniqueID(uid)
            if own_id:
                built[(id_type, str(own_id))] = item
                continue
            try:
                pos = int(li.getProperty("pov_sort_order"))
                built.setdefault((id_type, sub[pos - 1]), item)
            except (ValueError, IndexError):
                log("a title of a list has neither an id nor a place, left out", xbmc.LOGDEBUG)
    order = [built[(t, str(i))] for t, i in typed if (t, str(i)) in built]
    add_items(handle, order)


def catalog(handle: int, typ: str, cat: str, page: int) -> bool:
    """one page of a Home collection's catalog (hub.py: Xperience, else TMDb / Trakt) into the directory; True when POV built and ended it itself"""
    import hub
    how, ids = hub.ids_for(typ, cat, page)
    if how and how[0] == "pov":
        more = {"new_page": str(page)} if page > 1 else {}
        pov_menu(how[1]).Menu({"mode": how[1], "action": how[2], **more}).run()
        return True
    if ids:
        build_typed(handle, ids)
    PARAMS["more"] = len(ids) >= hub.PAGE
    return False


def sd_cat(handle: int, params: dict[str, str]) -> None:
    typ = params.get("t", "movie")
    PARAMS["media"] = "tvshows" if typ == "series" else "movies"
    if not catalog(handle, typ, params.get("c", ""), int(params.get("new_page", "1") or 1)):
        end(handle)


def sd_search(handle: int, params: dict[str, str]) -> None:
    try:
        search(handle, params)
    finally:
        if params.get("tell"):
            HOME.setProperty(params["tell"], f"query={params.get('query', '')}&sort={params.get('sort', '')}")


def search(handle: int, params: dict[str, str]) -> None:
    """Search (Custom_1150_Search.xml): TMDb's matches for the query, films or series (media=tvshows), best match
    first (TMDb's order), up to 2 pages; titles without a poster left out. Six Degrees sorts them itself (Newest ...);
    Majan (tools/make_mj_search.py) asks for them sorted: sort=year / votes / rating. tell=<property>: name of the
    Window(Home) property that gets this query and sort once done: the skin's next row starts from it."""
    from urllib.parse import quote
    from indexers import tmdb_api
    query = (params.get("query") or "").strip().strip('"').strip()
    ids, facts = [], {}
    if query:
        fetch = tmdb_api.tmdb_tv_search if is_tv() else tmdb_api.tmdb_movies_search
        for page in (1, 2):
            data = fetch(quote(query), page) or {}
            for r in data.get("results", []):
                if r.get("poster_path") and r["id"] not in facts:
                    ids.append(r["id"])
                    facts[r["id"]] = {"year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
                                      "votes": r.get("vote_count") or 0, "rating": r.get("vote_average") or 0}
            if page >= (data.get("total_pages") or 1):
                break
    ids, by = ids[:40], params.get("sort")
    if by in ("year", "votes", "rating"):
        ids.sort(key=lambda i: facts[i][by], reverse=True)
    if ids:
        build_ids(handle, ids)
    end(handle)


def sd_hub(handle: int, params: Params) -> None:
    import hub
    hub.sd_hub()
    end_list(handle)


def sd_continue(handle: int, params: dict[str, str]) -> None:
    """Home's Continue Watching line: what is paused and Next Up, from POV's MDBList or Trakt (hub.continue_items); marks sd.loaded.continue"""
    import hub
    try:
        items = hub.continue_items()
    except Exception as e:                          # (POV's own code runs in there: anything can come out)
        log_error("Continue Watching", e)
        items = []
    xbmcplugin.addDirectoryItems(handle, items)
    end_list(handle, "videos")
    HOME.setProperty("sd.loaded.continue", params.get("s", "1"))


def sd_series(handle: int, params: dict[str, str]) -> None:
    """the series page's show (series.py; the page passes media=tvshows): POV's item with its colour, where to start, cast and details"""
    import series
    tmdb = params.get("tmdb_id")
    try:
        props = series.show_props(tmdb)
    except Exception as e:
        log_error("series page", e)
        props = {"sd.tmdb": str(tmdb)}

    def more(li: xbmcgui.ListItem) -> None:
        import links
        li.setProperties(props)
        links.plots([(None, li, True)])
    build_ids(handle, [tmdb], more)
    end(handle)
    series.mark(params)


def sd_seasons(handle: int, params: dict[str, str]) -> None:
    import series
    series.seasons(handle, params, kodi_utils.add_items)
    end_list(handle, "seasons")
    series.mark(params)


def sd_episodes(handle: int, params: dict[str, str]) -> None:
    import series
    series.episodes(handle, params, kodi_utils.add_items)
    end_list(handle, "episodes")
    series.mark(params)


def sd_go(_handle: int, params: Params) -> None:
    """OK on a title in one of Home's rows (id=<movie|series>.<tt... or tmdb:...>): a film's map, a series' page"""
    from indexers import tmdb_api
    typ, _, given_id = params.get("id", "").partition(".")
    tv = typ == "series"
    if given_id.startswith("tmdb:"):
        tmdb = given_id[5:]
    else:
        found = (tmdb_api.tvshow_external_id if tv else tmdb_api.movie_external_id)("imdb_id", given_id)
        tmdb = str((found or {}).get("id") or "")
    if not tmdb:
        xbmcgui.Dialog().notification("Six Degrees Home", "That title isn't on TMDb", xbmcgui.NOTIFICATION_INFO, 4000)
        return
    if tv:
        go_to_series(tmdb, tmdb_api.tvshow_details(tmdb, "en-US") or {})
    else:
        go_to_film(tmdb, tmdb_api.movie_details(tmdb, "en-US") or {})


def go_to_series(tmdb: str, show: dict[str, Any]) -> None:
    for name, value in {"tmdb": tmdb, "title": show.get("name", ""), "logo": "",
                        "nseasons": str(show.get("number_of_seasons") or ""),
                        "fanart": tmdb_image(show.get("backdrop_path"), "w1280")}.items():
        HOME.setProperty(f"sd.series.{name}", value)
    for name in ("away", "nextkey.s", "nextkey.e"):
        HOME.clearProperty(f"sd.series.{name}")
    xbmc.executebuiltin("ActivateWindow(1161)")


def go_to_film(tmdb: str, film: dict[str, Any]) -> None:
    """the film as the map's centre; the lines of the map before it are cleared"""
    for line in range(1, 9):
        for name in ("dbid", "title", "year", "poster", "dir", "genre", "tmdb", "file", "col"):
            HOME.clearProperty(f"sixdegrees.r{line}.{name}")
    crew = (film.get("credits") or {}).get("crew") or []
    for name, value in {"dbid": "", "title": film.get("title", ""), "year": (film.get("release_date") or "")[:4], "tmdb": tmdb,
                        "poster": tmdb_image(film.get("poster_path"), "w780"),
                        "dir": next((c["name"] for c in crew if c.get("job") == "Director"), ""),
                        "genre": next((g["name"] for g in film.get("genres") or []), ""), "col": "route",
                        "file": f"{POV_PLUGIN}mode=play_media&mediatype=movie&tmdb_id={tmdb}"}.items():
        HOME.setProperty(f"sixdegrees.c.{name}", value)
    HOME.setProperty("sixdegrees.kind", "movies")
    HOME.setProperty("sixdegrees.media", "movies")
    HOME.setProperty("sixdegrees.from", "start")
    # (sixdegrees.flip, the map's poster slot, is set by the tile's own onclick: $VAR works only in the skin)
    xbmc.executebuiltin("ActivateWindow(1160)")


def sd_xp_check(handle: int, params: Params) -> None:
    """the settings' "Check the link" button (RunPlugin; closes cleanly if opened as a folder instead)"""
    import hub
    hub.xp_check()
    import hub_live
    hub_live.sync()
    if handle >= 0:
        end_list(handle)


def dl_row(handle: int, params: dict[str, str]) -> None:
    """one of Daylight Custom's Home rows (daylight.py): hero, a, b (Continue watching), c; when it is done, the next row's
    key is set, so the skin loads them one at a time (Kodi 22 RC)"""
    import daylight
    row, key = params.get("row", "hero"), params.get("key", "")
    try:
        if row == "b":
            xbmcplugin.addDirectoryItems(handle, daylight.watching())
        else:
            ids, count = daylight.films(row, key)
            items = [i for i in (pov_items(ids) if ids else []) if not i[1].getVideoInfoTag().getPlayCount()]
            longest = daylight.limit(row, key) * 60
            if longest:
                items = [i for i in items if i[1].getVideoInfoTag().getDuration() <= longest]
            if row == "hero":
                items = [i for i in items if i[1].getArt("fanart")]
            add_items(handle, items[:count])
    except Exception as e:
        log_error(f"Daylight's row {row}", e)
    end_list(handle, "videos" if row == "b" else "movies")
    after = {"hero": "a", "a": "b", "b": "c"}.get(row)
    if after:
        HOME.setProperty(f"dl.key.{after}", key.partition("~")[0])


def hero_items(row: str) -> list[Item]:
    """the films or series of one of Majan Custom's heroes: unwatched ones that have a backdrop"""
    import majan

    def fresh(ids: list[int]) -> list[Item]:
        return [i for i in pov_items(ids) if not i[1].getVideoInfoTag().getPlayCount() and i[1].getArt("fanart")]

    if row == "spot":
        items = fresh(majan.spotlight())[:majan.SPOTLIGHT]
    else:
        ids = surprise(out_only=True)
        items = fresh(ids)
        if len(items) < majan.SURPRISE:         # some aren't out yet, or were watched: the rest from the next page
            items += fresh([i for i in surprise(out_only=True, further=1) if i not in ids])
        items = items[:majan.SURPRISE]
    majan.short_titles(items)
    majan.title_logos(items, row == "tspot")
    for _path, li, _folder in items:            # who directs and leads: one name once, then the next actor
        tag = li.getVideoInfoTag()
        cast = tag.getActors()
        if len(cast) > 1 and cast[0].getName() in tag.getDirectors():
            tag.setCast(cast[1:])
    return items


def fill_mj_row(handle: int, row: str, how: dict[str, str]) -> bool:
    """the row's titles into the directory (how: majan.spec). True when POV has ended the directory itself"""
    import majan
    if row in majan.HEROES:
        add_items(handle, hero_items(row))
    elif row == "cont":
        import daylight
        import fit
        items = daylight.watching()
        fit.clips(items)
        xbmcplugin.addDirectoryItems(handle, majan.finish(row, items))
    elif "line" in how:
        import moments
        items = majan.folder_items(int(how["line"]))
        if moments.on():
            moments.glows(items)
        xbmcplugin.addDirectoryItems(handle, items)
    elif "c" in how:
        return catalog(handle, how["t"], how["c"], 1)
    elif how.get("mode", "").startswith("navigator."):
        add_items(handle, majan.because_watched(how, pov_items))
    elif how.get("mode"):
        import_module(POV_MENUS.get(how["mode"], "menus.episodes")).Menu(how).run()
        return True
    return False


def mj_row(handle: int, params: dict[str, str]) -> None:
    """one of Majan Custom's rows (majan.py): on Home, in the Movies and TV Shows tabs, on a folder's page"""
    import majan
    row, key = params.get("row", "spot"), params.get("key", "")
    content = "movies"
    try:
        majan.begin(row, key)
        how = majan.spec(row)
        PARAMS["media"] = "tvshows" if row == "tspot" or majan.get(f"r.{row}.tv") else "movies"
        if row == "tspot":
            content = "tvshows"
        elif row == "cont" or "line" in how:
            content = "videos"
        if fill_mj_row(handle, row, how):
            majan.done(row, key)
            return
        if "c" in how and is_tv():
            content = "tvshows"
    except Exception as e:                          # (POV's own code runs in there: anything can come out)
        log_error(f"Majan's row {row}", e)
    end_list(handle, content)
    majan.done(row, key)


def mj_page(handle: int, params: dict[str, str]) -> None:
    """a page of 20 of a whole list (the skin's Custom_1160_Grid.xml): run= one of POV's lists, person= someone's titles,
    or t= c= one of Xperience's"""
    import hub
    import majan
    page, slot = int(params.get("p") or 1), params.get("k", "1")
    more, total, pages = False, 0, 0
    try:
        run = params.get("run")
        list_params = {k: v for k, v in params.items() if k not in ("mode", "run", "media", "p", "k", "at")}
        if params.get("person"):                # a person's films or shows (links.py)
            import links
            ids = links.person_ids(params["person"], is_tv())
            total, more = len(ids), len(ids) > page * majan.PAGE
            add_items(handle, pov_items(ids[(page - 1) * majan.PAGE:page * majan.PAGE]))
        elif not run:
            how, ids = hub.ids_for(params.get("t", "movie"), params.get("c", ""), page)
            if how and how[0] == "pov":
                run, list_params = how[1], {"action": how[2]}
            else:
                if ids:
                    build_typed(handle, ids)
                more = len(ids) >= hub.PAGE
                total = 0 if more else (page - 1) * hub.PAGE + len(ids)
        if run:
            items, more, total, pages = pov_page(run, list_params, page)
            add_items(handle, items)
    except Exception as e:                      # (POV's own code runs in there: anything can come out)
        log_error(f"page {page} of a list", e)
    end(handle)
    majan.page_done(slot, page, more, total, pages)


def pov_page(run: str, params: dict[str, str], page: int) -> tuple[list[Item], bool, int, int]:
    """20 titles of one of POV's lists: POV fetches its own pages (Menu.run, without building or showing anything), the 20
    are cut from them, and only those are built. -> (items, more, how many in all or 0, how many pages or 0)"""
    import majan
    tv = run == "build_tvshow_list"
    module = pov_menu("build_tvshow_list" if tv else "build_movie_list")
    worker = "build_tvshow_results" if tv else "build_movies_results"
    last, said = {}, {}         # the menu of the page fetched last; what POV's answer says of the list's length
    real_import = module._mj_import = getattr(module, "_mj_import", module.manual_function_import)

    def importing(*names: str) -> Callable:
        """(POV's own answer says how long the list is; Menu keeps that to itself)"""
        function = real_import(*names)

        def call(*args: Any, **kwargs: Any) -> dict[str, Any]:
            data = function(*args, **kwargs)
            if isinstance(data, dict):
                said.update(total=int(data.get("total_results") or 0), pages=int(data.get("total_pages") or 0))
            elif isinstance(data, tuple) and len(data) == 2 and isinstance(data[1], int):
                said.update(total=0, pages=data[1])
            return data
        return call

    quiet = ("add_items", "add_dir", "set_category", "set_sort_method", "set_content", "end_directory", "set_view_mode")
    kept = {n: getattr(kodi_utils, n) for n in quiet}

    def fetch(n: int) -> tuple[list[dict[str, Any]], bool]:
        menu = module.Menu(dict(params, mode=run, new_page=str(n)))
        menu.list = []
        setattr(menu, worker, lambda: [])
        module.manual_function_import = importing
        for name in quiet:
            setattr(kodi_utils, name, lambda *a, **k: None)
        try:
            menu.run()
        finally:
            module.manual_function_import = real_import
            for name, f in kept.items():
                setattr(kodi_utils, name, f)
        last["menu"] = menu
        fetched = list(menu.list or [])
        said.setdefault("first", len(fetched) if n == 1 else 0)
        return fetched, bool(menu.new_page)

    titles, more, total = majan.cut(run + repr(sorted(params.items())), page, fetch)
    menu = last["menu"]
    delattr(menu, worker)
    menu.list = titles
    items = list(getattr(menu, worker)() or []) if titles else []
    pages = 0
    if not total and said.get("total"):
        total = min(said["total"], said["pages"] * 20)
    elif not total and said.get("pages") and said.get("first") == 20:
        pages = said["pages"]
    return items, more, total, pages


def mj_list(handle: int, params: dict[str, str]) -> None:
    """See all, and a folder with one list: the whole list in the library's views, page by page"""
    from urllib.parse import urlencode
    page = int(params.get("new_page", "1") or 1)
    kodi_utils.add_dir = _add_dir                   # (POV's own Next page, when POV builds it)
    if catalog(handle, params.get("t", "movie"), params.get("c", ""), page):
        return
    if PARAMS.get("more"):
        li = xbmcgui.ListItem(f"Next page ({page + 1})")
        icon = kodi_utils.media_path("item_next.png")
        li.setArt({"icon": icon, "poster": icon, "thumb": icon})
        again = {k: v for k, v in params.items() if k != "new_page"}
        xbmcplugin.addDirectoryItem(handle, PLUGIN + urlencode({**again, "new_page": page + 1}), li, True)
    xbmcplugin.setPluginCategory(handle, params.get("name", ""))
    end(handle)


def mj_title(handle: int, params: dict[str, str]) -> None:
    """the film or episode of Majan's film page (tools/make_mj_pages.py): POV's own item, as it is now"""
    import links
    import series
    try:
        if params.get("type") == "episode":
            from menus.seasons import Episodes
            season, tmdb = params.get("season") or "1", params["tmdb_id"]
            items = series.pov_items(Episodes({"mode": "build_episode_list", "tmdb_id": tmdb, "season": season}),
                                     {"tmdb_id": tmdb, "season": int(season)})
            items = [i for i in items if str(i[1].getVideoInfoTag().getEpisode()) == str(params.get("episode"))]
            data = links.details(tmdb, True)
            for _path, li, _folder in items:
                if data.get("poster_path"):
                    li.setArt({"poster": tmdb_image(data["poster_path"], "w500")})
                li.setProperties({"seasons": str(data.get("number_of_seasons") or ""), "show": data.get("name") or ""})
        else:
            items = pov_items([params["tmdb_id"]])
        links.plots(items)
        add_items(handle, items)
    except Exception as e:
        log_error("film page", e)
    end_list(handle, "episodes" if params.get("type") == "episode" else "movies")
    series.mark(params)


def mj_show(handle: int, params: Params) -> None:
    """one show (media=tvshows), POV's item"""
    import series
    try:
        add_items(handle, pov_items([params["tmdb_id"]]))
    except Exception as e:
        log_error("a show", e)
    end(handle)
    series.mark(params)


def mj_mark(_handle: int, params: Params) -> None:
    """what=watched|unwatched|clear on a film, episode, season or show, through POV: its own copy, and MDBList or Trakt. Then the
    list it was in again (from= its control in the skin), and nothing else: POV would have every list on screen load at once"""
    import majan
    from caches import watched_cache
    for name in ("widget_refresh", "container_refresh"):
        setattr(kodi_utils, name, lambda *a, **k: None)
    what, typ = params.get("what"), params.get("type")
    if typ in ("season", "tvshow") and what != "clear":         # many episodes at once: only after a yes (No has the focus)
        whole = "this whole season" if typ == "season" else "this whole show"
        heading = params.get("title", "").strip('"') or f"Mark as {what}"
        if not xbmcgui.Dialog().yesno(heading, f"Mark {whole} as {what}?", nolabel="No", yeslabel="Mark all"):
            return
    try:
        tmdb = params["tmdb_id"]
        if what == "clear":
            season, episode = (params.get("season", ""), params.get("episode", "")) if typ == "episode" else ("", "")
            watched_cache.erase_bookmark(typ, tmdb, season, episode, "false")
        else:
            about = {k: v for k, v in params.items() if k not in ("mode", "what", "type", "from")}
            getattr(watched_cache, f"mark_{typ}")({**about, "action": f"mark_as_{what}", "refresh": "false"})
        majan.marked(params.get("from", ""), typ, tmdb)
    except Exception as e:
        log_error("marking a title", e)


def mj_people(handle: int, params: dict[str, str]) -> None:
    """the people of a film or show, or the ones Search finds (query=)"""
    import links
    import series
    items = []
    try:
        if "tmdb_id" in params:
            items = links.crew_and_cast(params["tmdb_id"], is_tv(), params.get("title") or "")
        elif params.get("query"):
            items = links.people(params["query"].strip())
    except Exception as e:
        log_error("people", e)
    xbmcplugin.addDirectoryItems(handle, items)
    end_list(handle, "actors")
    if params.get("tag"):
        links.put(f"n.{params['tag']}", str(len(items)))
    series.mark(params)


def mj_related(handle: int, params: dict[str, str]) -> None:
    """a film's series (what=series) or more like it (what=like)"""
    import links
    import series
    items, tag = [], params.get("tag", "")
    try:
        if params.get("what") == "series":
            name, ids = links.series_ids(params["tmdb_id"])
            links.put("f.series", name)
            links.put("f.seriesseen", links.seen_line(ids, False))
        else:
            same = [] if is_tv() else links.series_ids(params["tmdb_id"])[1]
            ids = links.like_ids(params["tmdb_id"], is_tv(), same)
        items = links.numbered(pov_items(ids)) if ids else []
        for _path, li, _folder in items:
            if tmdb_id_of(li) == str(params["tmdb_id"]):
                li.setProperty("here", "1")
        add_items(handle, items)
    except Exception as e:
        log_error("related titles", e)
    end(handle)
    links.put(f"n.{tag}", str(len(items)))
    series.mark(params)


def mj_person(handle: int, params: dict[str, str]) -> None:
    """a person's films (or shows: media=tvshows): the 20 best known, then See all; with the films, their facts too"""
    import links
    import majan
    import series
    items, tag = [], params.get("tag", "")
    try:
        data = links.info(params["person"])
        if not is_tv():
            links.person_facts(data)
        ids = links.titles(data, is_tv())
        links.put(f"p.count.{tag}", str(len(ids)))
        links.put(f"p.seen.{tag}", links.seen_line(ids, is_tv()))
        items = links.numbered(pov_items(ids[:links.ROW])) if ids else []
        if len(ids) > links.ROW:
            li = xbmcgui.ListItem("See all")
            li.setProperties({"terminus": "yes", "i": str(len(items))})
            majan.person_list(li, params["person"], data.get("name") or "", is_tv())
            items.append((NOOP, li, False))
        add_items(handle, items)
    except Exception as e:
        log_error("person page", e)
    end(handle)
    links.put(f"n.{tag}", str(len(items)))
    series.mark(params)


OURS = {f.__name__: f for f in (
    dl_row, mj_row, mj_list, mj_page, mj_title, mj_show, mj_mark, mj_people, mj_related, mj_person,
    sd_station, sd_line, sd_surprise, sd_cat, sd_hub, sd_xp_check, sd_go, sd_continue, sd_search, sd_series, sd_seasons, sd_episodes)}


def main() -> None:
    params = dict(parse_qsl(sys.argv[2][1:]))
    PARAMS.update(params)
    try:   # Six Degrees Custom's fixes to POV: POV loads them from sd_pov_hooks.py; after a POV update, add that again
        import pov_inject
        for done in pov_inject.patch():
            log(f"POV {done}", xbmc.LOGINFO)
    except Exception as e:      # (the list matters more than the fixes)
        log_error("POV's fixes not loaded", e)
    if is_tv():
        patch_tv()
    if params.get("query"):   # Six Degrees Custom's search passes its URL-encoded query in JSON quotes
        params["query"] = params["query"].strip().strip('"')
    mode = params.get("mode")
    if mode in OURS:
        if params.get("tag"):       # a list of a page (Majan's make_mj_pages.py): another page waits for it
            HOME.setProperty("mj.pbusy", "1")
        OURS[mode](int(sys.argv[1]), params)
    elif mode in POV_MENUS:
        pov_menu(mode).Menu(params).run()
        loaded(params)          # Six Degrees Custom's Home loads its lists one at a time (see sd_line)
    else:
        xbmcplugin.endOfDirectory(int(sys.argv[1]), succeeded=False)


main()
