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
import re
import sys

import xbmcaddon
import xbmc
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

PARAMS = {}   # this call's parameters (add_items reads home= / seeall=)
CREATORS = {}  # tmdb id -> "created by" names (POV's series items carry no creator; patch_tv() collects them)
SMALL = re.compile(r"(image\.tmdb\.org/t/p/)[^/]+/")


def is_tv():
    return PARAMS.get("media") in ("tv", "tvshows") or PARAMS.get("mode") == "build_tvshow_list"


def patch_tv():
    """note each series' creators as POV builds its meta, for Home's "dir" (the map's up line is the creator)"""
    import menus.tvshows as tv
    meta = tv._sd_meta = getattr(tv, "_sd_meta", tv.tvshow_meta)

    def tvshow_meta(*a, **k):
        m = meta(*a, **k)
        try:
            if m and m.get("created_by") not in (None, "", "N/A"):
                CREATORS[str(m.get("tmdb_id"))] = m["created_by"]
        except Exception:
            pass
        return m
    tv.tvshow_meta = tvshow_meta


def add_items(handle, item_list):
    home = PARAMS.get("home") == "1"
    kind = "tvshows" if is_tv() else "movies"
    for pos, (url, listitem, _folder) in enumerate(item_list):
        poster = listitem.getArt("poster")
        if poster and "image.tmdb.org/t/p/" in poster:
            listitem.setArt({"gridposter": SMALL.sub(r"\1w342/", poster)})
        if home:
            # Six Degrees Custom's Home lines: the properties its start line, preview and boarding read
            tag = listitem.getVideoInfoTag()
            rating = tag.getRating()
            tmdb = listitem.getUniqueID("tmdb") or tag.getUniqueID("tmdb")
            directors = CREATORS.get(str(tmdb), "") if kind == "tvshows" else ", ".join(d for d in tag.getDirectors() if d)
            listitem.setProperties({
                "tmdb": tmdb,
                "year": str(tag.getYear() or ""),
                "dir": directors,
                "genre": ", ".join(tag.getGenres()),
                "file": url,
                "kind": kind,
                "why": f"★ {rating:.1f}" if rating else "",
                "pos": str(pos),   # its place in the line (Home keeps each line's place: sd.hpos.<line>)
            })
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
        import xbmcgui
        more = xbmcgui.ListItem("See all")
        more.setProperties({"terminus": "yes", "kind": kind})
        xbmcplugin.addDirectoryItem(handle, "plugin://plugin.video.ppgrid/?mode=noop", more, False)


def add_dir(handle, url_params, *args, **kwargs):
    if "new_page" in url_params:
        return  # one page per call: the grid pages itself
    return _add_dir(handle, url_params, *args, **kwargs)


_add_dir = kodi_utils._sd_add_dir = getattr(kodi_utils, "_sd_add_dir", kodi_utils.add_dir)
kodi_utils.add_items = add_items
kodi_utils.add_dir = add_dir
kodi_utils.set_view_mode = lambda *a, **k: None   # the skin's window, not a view to switch

LINE_MAX = 30


def pov_list(ids, id_type="tmdb_id"):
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


def series_items(menu):
    """POV's series items for a Menu: build_tvshow_results since POV 6.12.14, worker before that"""
    return (getattr(menu, "build_tvshow_results", None) or menu.worker)()


def build_ids(handle, ids, extra=None):
    """POV's own film (or series) items for these TMDb ids, in this order"""
    if is_tv():
        from menus.tvshows import Menu
        items = series_items(Menu({"mode": "build_tvshow_list", "action": "sd_map", "list": pov_list(ids)}))
    else:
        from menus.movies import Menu
        items = Menu({"mode": "build_movie_list", "action": "sd_map", "list": pov_list(ids)}).build_movies_results()
    if extra:
        for _u, li, _f in items:
            extra(li)
    add_items(handle, items)


def end(handle):
    xbmcplugin.setContent(handle, "tvshows" if is_tv() else "movies")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


def sd_station(handle, params):
    from indexers import tmdb_api
    from modules import settings
    tmdb_id = params.get("tmdb_id")
    lang = settings.get_language()
    from caches.main_cache import cache_object
    if is_tv():
        data = cache_object(tmdb_api.tvshow_details, f"sd_station_tv_{tmdb_id}_{lang}", [tmdb_id, lang], expiration=168) or {}
        directors = [c for c in data.get("created_by", []) if c.get("name")]
        year = (data.get("first_air_date") or "")[:4]
    else:
        data = cache_object(tmdb_api.movie_details, f"sd_station_{tmdb_id}_{lang}", [tmdb_id, lang], expiration=168) or {}
        directors = [c for c in data.get("credits", {}).get("crew", []) if c.get("job") == "Director"]
        year = (data.get("release_date") or "")[:4]
    cast = [c for c in data.get("credits", {}).get("cast", []) if c.get("name")]
    genres = data.get("genres", [])
    props = {"sd.tmdb": str(tmdb_id), "year": year}
    if directors:
        props.update({"director.0": directors[0]["name"], "director.0.id": str(directors[0]["id"])})
    for n, c in enumerate(cast[:4]):
        props.update({f"cast.{n}.name": c["name"], f"cast.{n}.id": str(c["id"])})
    if genres:
        props.update({"genre.0": genres[0]["name"], "genre.0.id": str(genres[0]["id"])})
    build_ids(handle, [tmdb_id], lambda li: [li.setProperty(k, v) for k, v in props.items()])
    end(handle)
    if params.get("tag"):
        import xbmcgui
        xbmcgui.Window(10000).setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", str(tmdb_id)))


def is_out(date):
    """released by today (a TMDb date; none yet = announced only): a line offers what can be watched"""
    from datetime import date as day
    return bool(date) and date <= day.today().isoformat()


def sd_line(handle, params):
    from datetime import date as day
    from indexers import tmdb_api
    kind, exclude = params.get("kind"), str(params.get("exclude", ""))
    media = "tv" if is_tv() else "movie"
    ids = []
    if kind in ("dir", "cast") and params.get("id"):
        person = tmdb_api.tmdb_people_full_info(params["id"]) or {}
        credits = person.get("combined_credits", {})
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
        for c in pool:
            if str(c["id"]) != exclude and c["id"] not in ids:
                ids.append(c["id"])
    elif kind == "yg" and params.get("year") and params.get("genre"):
        if media == "tv":
            query = (f"discover/tv?first_air_date_year={params['year']}&with_genres={params['genre']}"
                     f"&first_air_date.lte={day.today().isoformat()}"
                     "&sort_by=popularity.desc&include_adult=false&page=%s")
        else:
            query = (f"discover/movie?primary_release_year={params['year']}&with_genres={params['genre']}"
                     f"&primary_release_date.lte={day.today().isoformat()}"
                     "&sort_by=popularity.desc&include_adult=false&page=%s")
        data = tmdb_api.tmdb_media_discover(query, 1) or {}
        ids = [r["id"] for r in data.get("results", []) if str(r["id"]) != exclude and r.get("poster_path")]
    if ids:
        build_ids(handle, ids[:LINE_MAX])
    end(handle)
    if params.get("tag"):
        import xbmcgui
        xbmcgui.Window(10000).setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", exclude))


def surprise(count=20, out_only=False, further=0):
    """tonight's surprise: ids from a random Trending / Popular page, the same all day (Six Degrees' line; Majan's heroes,
    which have a Play button: only what is out). further: the draw from that many pages on"""
    import datetime
    import random as _random
    random = _random.Random(f"{datetime.date.today()}|{'tvshows' if is_tv() else 'movies'}")
    from indexers import tmdb_api
    if is_tv():
        fn = random.choice([tmdb_api.tmdb_tv_trending, tmdb_api.tmdb_tv_popular])
    else:
        fn = random.choice([tmdb_api.tmdb_movies_trending, tmdb_api.tmdb_movies_popular])
    data = fn((random.randint(1, 5) - 1 + further) % 5 + 1) or {}
    ids = [r["id"] for r in data.get("results", []) if r.get("poster_path") and (r.get("backdrop_path") or not out_only)]
    random.shuffle(ids)
    if out_only:
        out = {r["id"] for r in data.get("results", []) if is_out(r.get("first_air_date" if is_tv() else "release_date"))}
        ids = [i for i in ids if i in out]
    return ids[:count]


def sd_surprise(handle, params):
    build_ids(handle, surprise(int(params.get("count", 6))))
    end(handle)
    if params.get("tag"):
        import xbmcgui
        xbmcgui.Window(10000).setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", "1"))


def build_typed(handle, typed):
    """POV items for [(id_type, id), ...] (tmdb_id / imdb_id mixed), in this order"""
    if is_tv():
        from menus.tvshows import Menu
        mode = "build_tvshow_list"
    else:
        from menus.movies import Menu
        mode = "build_movie_list"
    # each built item back to its id (POV numbers its items from 1, and drops one it can't build): by the item's own
    # TMDb / IMDb id, else by POV's position (pov_sort_order, 1-based)
    built = {}
    for id_type in ("tmdb_id", "imdb_id"):
        sub = [i for t, i in typed if t == id_type]
        if not sub:
            continue
        menu = Menu({"mode": mode, "action": "sd_map", "list": pov_list(sub, id_type), "id_type": id_type})
        items = series_items(menu) if is_tv() else menu.build_movies_results()
        uid = "tmdb" if id_type == "tmdb_id" else "imdb"
        for item in items:
            li = item[1]
            got = li.getUniqueID(uid) or li.getVideoInfoTag().getUniqueID(uid)
            if got:
                built[(id_type, str(got))] = item
            else:
                try:
                    pos = int(li.getProperty("pov_sort_order"))
                    built.setdefault((id_type, sub[pos - 1]), item)
                except (ValueError, IndexError):
                    pass
    order = [built[(t, str(i))] for t, i in typed if (t, str(i)) in built]
    add_items(handle, order)


def sd_cat(handle, params):
    """one page of a Home collection's catalog (hub.py: native TMDb / Trakt, else Xperience)"""
    import hub
    typ, cat = params.get("t", "movie"), params.get("c", "")
    page = int(params.get("new_page", "1") or 1)
    PARAMS["media"] = "tvshows" if typ == "series" else "movies"
    how, ids = hub.ids_for(typ, cat, page)
    if how and how[0] == "pov":
        module = __import__("menus.tvshows" if how[1] == "build_tvshow_list" else "menus.movies", fromlist=["Menu"])
        p = {"mode": how[1], "action": how[2]}
        if page > 1:
            p["new_page"] = str(page)
        module.Menu(p).run()
        return
    if ids:
        build_typed(handle, ids)
    end(handle)


def sd_search(handle, params):
    try:
        search(handle, params)
    finally:
        if params.get("tell"):
            import xbmcgui
            xbmcgui.Window(10000).setProperty(params["tell"], f"query={params.get('query', '')}&sort={params.get('sort', '')}")


def search(handle, params):
    """Search (Custom_1150_Search.xml): TMDb's matches for the query, films or series (media=tvshows), best match
    first (TMDb's order), up to 2 pages; titles without a poster left out. Six Degrees sorts them itself (Newest ...);
    Majan (tools/make_mj_search.py) asks for them sorted: sort=year / votes / rating. tell=<property>: name of the
    Window(Home) property that gets this query and sort once done: the skin's next row starts from it."""
    from urllib.parse import quote
    from indexers import tmdb_api
    q = (params.get("query") or "").strip().strip('"').strip()
    ids, facts = [], {}
    if q:
        fn = tmdb_api.tmdb_tv_search if is_tv() else tmdb_api.tmdb_movies_search
        for page in (1, 2):
            data = fn(quote(q), page) or {}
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


def sd_hub(handle, params):
    import hub
    hub.sd_hub()
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


def sd_continue(handle, params):
    """Home's Continue Watching line: what is paused and Next Up, from POV's MDBList or Trakt (hub.continue_items); marks sd.loaded.continue"""
    import hub
    import xbmcgui
    try:
        items = hub.continue_items()
    except Exception:
        items = []
    xbmcplugin.addDirectoryItems(handle, items)
    xbmcplugin.setContent(handle, "videos")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    xbmcgui.Window(10000).setProperty("sd.loaded.continue", params.get("s", "1"))


def sd_series(handle, params):
    """the series page's show (series.py; the page passes media=tvshows): POV's item with its colour, where to start, cast and details"""
    import series
    tmdb = params.get("tmdb_id")
    try:
        props = series.show_props(tmdb)
    except Exception as e:
        xbmc.log(f"Grid helper: series page ({e})", xbmc.LOGWARNING)
        props = {"sd.tmdb": str(tmdb)}
    def more(li):
        import links
        li.setProperties(props)
        links.plots([(None, li, True)])
    build_ids(handle, [tmdb], more)
    end(handle)
    series.mark(params)


def sd_seasons(handle, params):
    import series
    series.seasons(handle, params, kodi_utils.add_items)
    xbmcplugin.setContent(handle, "seasons")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    series.mark(params)


def sd_episodes(handle, params):
    import series
    series.episodes(handle, params, kodi_utils.add_items)
    xbmcplugin.setContent(handle, "episodes")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    series.mark(params)


def sd_go(handle, params):
    """OK on a title in one of Home's rows (id=<movie|series>.<tt... or tmdb:...>): a film's map, a series' page"""
    import xbmcgui
    from indexers import tmdb_api
    H = xbmcgui.Window(10000)
    typ, _, i = params.get("id", "").partition(".")
    tv = typ == "series"
    if i.startswith("tmdb:"):
        tmdb = i[5:]
    else:
        tmdb = (tmdb_api.tvshow_external_id if tv else tmdb_api.movie_external_id)("imdb_id", i)
        tmdb = str((tmdb or {}).get("id") or "")
    if not tmdb:
        xbmcgui.Dialog().notification("Six Degrees Home", "That title isn't on TMDb", xbmcgui.NOTIFICATION_INFO, 4000)
        return
    if tv:
        d = tmdb_api.tvshow_details(tmdb, "en-US") or {}
        fanart = d.get("backdrop_path")
        for k, v in {"tmdb": tmdb, "title": d.get("name", ""), "logo": "", "nseasons": str(d.get("number_of_seasons") or ""),
                     "fanart": f"https://image.tmdb.org/t/p/w1280{fanart}" if fanart else ""}.items():
            H.setProperty(f"sd.series.{k}", v)
        for k in ("away", "nextkey.s", "nextkey.e"):
            H.clearProperty(f"sd.series.{k}")
        xbmc.executebuiltin("ActivateWindow(1161)")
        return
    d = tmdb_api.movie_details(tmdb, "en-US") or {}
    for r in range(1, 9):
        for f in ("dbid", "title", "year", "poster", "dir", "genre", "tmdb", "file", "col"):
            H.clearProperty(f"sixdegrees.r{r}.{f}")
    crew = (d.get("credits") or {}).get("crew") or []
    poster = d.get("poster_path")
    for k, v in {"dbid": "", "title": d.get("title", ""), "year": (d.get("release_date") or "")[:4], "tmdb": tmdb,
                 "poster": f"https://image.tmdb.org/t/p/w780{poster}" if poster else "",
                 "dir": next((c["name"] for c in crew if c.get("job") == "Director"), ""),
                 "genre": next((g["name"] for g in d.get("genres") or []), ""), "col": "route",
                 "file": f"plugin://plugin.video.pov/?mode=play_media&mediatype=movie&tmdb_id={tmdb}"}.items():
        H.setProperty(f"sixdegrees.c.{k}", v)
    H.setProperty("sixdegrees.kind", "movies")
    H.setProperty("sixdegrees.media", "movies")
    H.setProperty("sixdegrees.from", "start")
    # (sixdegrees.flip, the map's poster slot, is set by the tile's own onclick: $VAR works only in the skin)
    xbmc.executebuiltin("ActivateWindow(1160)")


def sd_xp_check(handle, params):
    """the settings' "Check the link" button (RunPlugin; closes cleanly if opened as a folder instead)"""
    import hub
    hub.xp_check()
    import hub_live
    hub_live.sync()
    if handle >= 0:
        xbmcplugin.endOfDirectory(handle, cacheToDisc=False)


def dl_row(handle, params):
    """one of Daylight Custom's Home rows (daylight.py): hero, a, b (Continue watching), c; when it is done, the next row's
    key is set, so the skin loads them one at a time (Kodi 22 RC)"""
    import daylight
    import xbmcgui
    row, key = params.get("row", "hero"), params.get("key", "")
    try:
        if row == "b":
            xbmcplugin.addDirectoryItems(handle, daylight.watching())
        else:
            ids, count = daylight.films(row, key)
            items = []
            if ids:
                from menus.movies import Menu
                items = Menu({"mode": "build_movie_list", "action": "sd_map", "list": pov_list(ids)}).build_movies_results()
            items = [i for i in items if not i[1].getVideoInfoTag().getPlayCount()]
            longest = daylight.limit(row, key) * 60
            if longest:
                items = [i for i in items if i[1].getVideoInfoTag().getDuration() <= longest]
            if row == "hero":
                items = [i for i in items if i[1].getArt("fanart")]
            add_items(handle, items[:count])
    except Exception as e:
        xbmc.log(f"Grid helper: Daylight's row {row} ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    xbmcplugin.setContent(handle, "videos" if row == "b" else "movies")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    after = {"hero": "a", "a": "b", "b": "c"}.get(row)
    if after:
        xbmcgui.Window(10000).setProperty(f"dl.key.{after}", key.partition("~")[0])


def pov_items(ids):
    """POV's own items for these TMDb ids, not yet in a directory"""
    if is_tv():
        from menus.tvshows import Menu
        return series_items(Menu({"mode": "build_tvshow_list", "action": "sd_map", "list": pov_list(ids)}))
    from menus.movies import Menu
    return Menu({"mode": "build_movie_list", "action": "sd_map", "list": pov_list(ids)}).build_movies_results()


def mj_row(handle, params):
    """one of Majan Custom's rows (majan.py): on Home, in the Movies and TV Shows tabs, on a folder's page"""
    import daylight
    import fit
    import majan
    import moments
    row = params.get("row", "spot")
    content = "movies"
    try:
        majan.begin(row)
        how = majan.spec(row)
        PARAMS["media"] = "tvshows" if majan.get(f"r.{row}.tv") else "movies"
        if row in majan.HEROES:
            if row == "tspot":
                PARAMS["media"], content = "tvshows", "tvshows"
            def fresh(ids):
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
            for i in items:                              # who directs and leads: one name once, then the next actor
                tag = i[1].getVideoInfoTag()
                cast = tag.getActors()
                if len(cast) > 1 and cast[0].getName() in tag.getDirectors():
                    tag.setCast(cast[1:])
            add_items(handle, items)
        elif row == "cont":
            content = "videos"
            items = daylight.watching()
            fit.clips(items)
            xbmcplugin.addDirectoryItems(handle, majan.finish(row, items))
        elif "line" in how:
            content = "videos"
            items = majan.folder_items(int(how["line"]))
            if moments.on():
                moments.glows(items)
            xbmcplugin.addDirectoryItems(handle, items)
        elif "c" in how:
            if mj_cat(handle, how["t"], how["c"], 1):
                majan.done(row)
                return
            content = "tvshows" if is_tv() else "movies"
        elif how.get("mode", "").startswith("navigator."):
            add_items(handle, majan.because_watched(how, pov_items))
        elif how.get("mode"):
            module = {"build_movie_list": "menus.movies", "build_tvshow_list": "menus.tvshows"}.get(how["mode"], "menus.episodes")
            getattr(__import__(module, fromlist=["Menu"]), "Menu")(how).run()       # (it ends the directory itself)
            majan.done(row)
            return
    except Exception as e:
        xbmc.log(f"Grid helper: Majan's row {row} ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    xbmcplugin.setContent(handle, content)
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    majan.done(row)


def mj_cat(handle, typ, cat, page):
    """a page of an Xperience list into the directory; True when POV built and ended it itself"""
    import hub
    how, ids = hub.ids_for(typ, cat, page)
    if how and how[0] == "pov":
        module = __import__("menus.tvshows" if how[1] == "build_tvshow_list" else "menus.movies", fromlist=["Menu"])
        module.Menu(dict({"mode": how[1], "action": how[2]}, **({"new_page": str(page)} if page > 1 else {}))).run()
        return True
    if ids:
        build_typed(handle, ids)
    PARAMS["more"] = len(ids or []) >= hub.PAGE
    return False


def mj_page(handle, params):
    """a page of 20 of a whole list (the skin's Custom_1160_Grid.xml): run= one of POV's lists, or t= c= one of Xperience's"""
    import hub
    import majan
    page, slot = int(params.get("p") or 1), params.get("k", "1")
    more, total, pages = False, 0, 0
    try:
        run, how = params.get("run"), None
        q = {k: v for k, v in params.items() if k not in ("mode", "run", "media", "p", "k", "at")}
        if params.get("person"):                # a person's films or shows (links.py)
            import links
            ids = links.person_ids(params["person"], is_tv())
            total, more = len(ids), len(ids) > page * majan.PAGE
            add_items(handle, pov_items(ids[(page - 1) * majan.PAGE:page * majan.PAGE]))
        elif not run:
            how, ids = hub.ids_for(params.get("t", "movie"), params.get("c", ""), page)
            if how and how[0] == "pov":
                run, q = how[1], {"action": how[2]}
            else:
                if ids:
                    build_typed(handle, ids)
                more = len(ids or []) >= hub.PAGE
                total = 0 if more else (page - 1) * hub.PAGE + len(ids or [])
        if run:
            items, more, total, pages = pov_page(run, q, page)
            add_items(handle, items)
    except Exception as e:
        xbmc.log(f"Grid helper: page {page} of a list ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    end(handle)
    majan.page_done(slot, page, more, total, pages)


def pov_page(run, params, page):
    """20 titles of one of POV's lists: POV fetches its own pages (Menu.run, without building or showing anything), the 20
    are cut from them, and only those are built. -> (items, more, how many in all or 0, how many pages or 0)"""
    import majan
    tv = run == "build_tvshow_list"
    module = __import__("menus.tvshows" if tv else "menus.movies", fromlist=["Menu"])
    worker = "build_tvshow_results" if tv else "build_movies_results"
    last, said = {}, {}
    real_import = module._mj_import = getattr(module, "_mj_import", module.manual_function_import)

    def importing(*a):
        """(POV's own answer says how long the list is; Menu keeps that to itself)"""
        function = real_import(*a)

        def call(*b, **k):
            data = function(*b, **k)
            if isinstance(data, dict):
                said.update(total=int(data.get("total_results") or 0), pages=int(data.get("total_pages") or 0))
            elif isinstance(data, tuple) and len(data) == 2 and isinstance(data[1], int):
                said.update(total=0, pages=data[1])
            return data
        return call

    quiet = ("add_items", "add_dir", "set_category", "set_sort_method", "set_content", "end_directory", "set_view_mode")
    kept = {n: getattr(kodi_utils, n) for n in quiet}

    def fetch(n):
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
        got = list(menu.list or [])
        said.setdefault("first", len(got) if n == 1 else 0)
        return got, bool(menu.new_page)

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


def mj_list(handle, params):
    """See all, and a folder with one list: the whole list in the library's views, page by page"""
    from urllib.parse import urlencode
    page = int(params.get("new_page", "1") or 1)
    kodi_utils.add_dir = _add_dir                   # (POV's own Next page, when POV builds it)
    if mj_cat(handle, params.get("t", "movie"), params.get("c", ""), page):
        return
    if PARAMS.get("more"):
        import xbmcgui
        li = xbmcgui.ListItem(f"Next page ({page + 1})")
        icon = kodi_utils.media_path("item_next.png")
        li.setArt({"icon": icon, "poster": icon, "thumb": icon})
        again = {k: v for k, v in params.items() if k != "new_page"}
        xbmcplugin.addDirectoryItem(handle, "plugin://plugin.video.ppgrid/?" + urlencode(dict(again, new_page=page + 1)), li, True)
    xbmcplugin.setPluginCategory(handle, params.get("name", ""))
    end(handle)


def mj_title(handle, params):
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
            for _u, li, _f in items:
                li.setArt({"poster": f"{links.IMG}w500{data['poster_path']}"} if data.get("poster_path") else {})
                li.setProperties({"seasons": str(data.get("number_of_seasons") or ""), "show": data.get("name") or ""})
        else:
            items = pov_items([params["tmdb_id"]])
        links.plots(items)
        add_items(handle, items)
    except Exception as e:
        xbmc.log(f"Grid helper: film page ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    xbmcplugin.setContent(handle, "episodes" if params.get("type") == "episode" else "movies")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    series.mark(params)


def mj_show(handle, params):
    """one show (media=tvshows), POV's item"""
    import series
    try:
        add_items(handle, pov_items([params["tmdb_id"]]))
    except Exception as e:
        xbmc.log(f"Grid helper: a show ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    end(handle)
    series.mark(params)


def mj_mark(_handle, params):
    """what=watched|unwatched|clear on a film, episode, season or show, through POV: its own copy, and MDBList or Trakt. Then the
    list it was in again (from= its control in the skin), and nothing else: POV would have every list on screen load at once"""
    import majan
    from caches import watched_cache
    for name in ("widget_refresh", "container_refresh"):
        setattr(kodi_utils, name, lambda *a, **k: None)
    what, typ = params.get("what"), params.get("type")
    if typ in ("season", "tvshow") and what != "clear":         # many episodes at once: only after a yes (No has the focus)
        import xbmcgui
        whole = "this whole season" if typ == "season" else "this whole show"
        if not xbmcgui.Dialog().yesno(params.get("title", "").strip('"') or f"Mark as {what}", f"Mark {whole} as {what}?", nolabel="No", yeslabel="Mark all"):
            return
    try:
        if what == "clear":
            watched_cache.erase_bookmark(typ, params["tmdb_id"], params.get("season", "") if typ == "episode" else "", params.get("episode", "") if typ == "episode" else "", "false")
        else:
            getattr(watched_cache, f"mark_{typ}")(dict({k: v for k, v in params.items() if k not in ("mode", "what", "type", "from")}, action=f"mark_as_{what}", refresh="false"))
        majan.marked(params.get("from", ""), typ, params["tmdb_id"])
    except Exception as e:
        xbmc.log(f"Grid helper: marking a title ({type(e).__name__}: {e})", xbmc.LOGWARNING)


def mj_people(handle, params):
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
        xbmc.log(f"Grid helper: people ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    xbmcplugin.addDirectoryItems(handle, items)
    xbmcplugin.setContent(handle, "actors")
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    if params.get("tag"):
        links.put(f"n.{params['tag']}", str(len(items)))
    series.mark(params)


def mj_related(handle, params):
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
        for _u, li, _f in items:
            if (li.getUniqueID("tmdb") or li.getVideoInfoTag().getUniqueID("tmdb")) == str(params["tmdb_id"]):
                li.setProperty("here", "1")
        add_items(handle, items)
    except Exception as e:
        xbmc.log(f"Grid helper: related titles ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    end(handle)
    links.put(f"n.{tag}", str(len(items)))
    series.mark(params)


def mj_person(handle, params):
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
            import xbmcgui
            li = xbmcgui.ListItem("See all")
            li.setProperties({"terminus": "yes", "i": str(len(items))})
            majan.person_list(li, params["person"], data.get("name") or "", is_tv())
            items.append((majan.ME + "mode=noop", li, False))
        add_items(handle, items)
    except Exception as e:
        xbmc.log(f"Grid helper: person page ({type(e).__name__}: {e})", xbmc.LOGWARNING)
    end(handle)
    links.put(f"n.{tag}", str(len(items)))
    series.mark(params)


SD_ROUTES = {"dl_row": dl_row, "mj_row": mj_row, "mj_list": mj_list, "mj_page": mj_page, "mj_title": mj_title, "mj_show": mj_show, "mj_mark": mj_mark, "mj_people": mj_people, "mj_related": mj_related,
             "mj_person": mj_person, "sd_station": sd_station, "sd_line": sd_line, "sd_surprise": sd_surprise, "sd_cat": sd_cat,
             "sd_hub": sd_hub, "sd_xp_check": sd_xp_check, "sd_go": sd_go,
             "sd_continue": sd_continue, "sd_search": sd_search,
             "sd_series": sd_series, "sd_seasons": sd_seasons, "sd_episodes": sd_episodes}

ROUTES = {
    "build_movie_list": ("menus.movies", "Menu"),
    "build_tvshow_list": ("menus.tvshows", "Menu"),
}

params = dict(parse_qsl(sys.argv[2][1:]))
PARAMS.update(params)
try:   # Six Degrees Custom's fixes to POV: POV loads them from sd_pov_hooks.py; after a POV update, add that again
    import pov_inject
    for done in pov_inject.patch():
        xbmc.log(f"Grid helper: POV {done}", xbmc.LOGINFO)
except Exception as e:
    xbmc.log(f"Grid helper: POV's fixes not loaded ({e})", xbmc.LOGWARNING)
if is_tv():
    patch_tv()
if params.get("query"):   # Six Degrees Custom's search passes its URL-encoded query in JSON quotes
    params["query"] = params["query"].strip().strip('"')
route = ROUTES.get(params.get("mode"))
if params.get("mode") in SD_ROUTES:
    if params.get("tag"):       # a list of a page (Majan's make_mj_pages.py): another page waits for it
        import xbmcgui
        xbmcgui.Window(10000).setProperty("mj.pbusy", "1")
    SD_ROUTES[params["mode"]](int(sys.argv[1]), params)
elif route:
    module = __import__(route[0], fromlist=[route[1]])
    getattr(module, route[1])(params).run()
    if params.get("tag"):   # Six Degrees Custom's Home loads its lists one at a time (see sd_line)
        import xbmcgui
        xbmcgui.Window(10000).setProperty(f"sd.loaded.{params['tag']}", params.get("stamp", "1"))
else:
    xbmcplugin.endOfDirectory(int(sys.argv[1]), succeeded=False)
