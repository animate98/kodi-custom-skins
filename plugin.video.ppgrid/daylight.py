"""Daylight Custom's Home rows (skin.daylight.custom; grid.py's dl_row route).

The skin says which slot of the day it is, and how long is left before bedtime: key = <slot>_<HH:MM:SS> (slot: fits, night,
morning, sunday, long, afternoon, evening - Includes_Daylight.xml DL_Slot). The films come from TMDb's discover with a
running time to match, unwatched ones only (POV's watched marks), a fresh pick each day and the same one all day.

    hero   5 picks          a   12 more from the same pool
    b      Continue watching: the paused films / episodes and Next Up, from POV's MDBList or Trakt (hub.continue_items)
    c      Just released (digital, last month) - or, with a weather add-on set in Kodi, something for rain / snow
"""
import datetime
import random

import xbmc
import xbmcgui

HOME = xbmcgui.Window(10000)
RAIN = {1, 2, 3, 4, 6, 8, 9, 10, 11, 12, 17, 18, 35, 37, 38, 39, 40, 45, 47}      # Weather.FanartCode, as the skin has it
SNOW = {5, 7, 13, 14, 15, 16, 41, 42, 43, 46}
SHORT = 99                  # "under 100 minutes"
HERO, ROW = 5, 12
HERO_FROM = 10              # the pool's first ones are the hero's (some drop out: watched, no backdrop)


def discover(shortest, longest, page, rating=7, votes=500, genre=""):
    from indexers import tmdb_api
    q = (f"discover/movie?language=en-US&include_adult=false&sort_by=popularity.desc&vote_average.gte={rating}"
         f"&vote_count.gte={votes}&with_runtime.gte={shortest}" + (f"&with_runtime.lte={longest}" if longest else "")
         + (f"&with_genres={genre}" if genre else "") + "&page=%s")
    return tmdb_api.tmdb_media_discover(q, page) or {}


def pool(name, count, **how):
    """count films for a slot, drawn from the 10 most popular pages that fit it: the same all day"""
    draw = random.Random(f"{datetime.date.today()}|{name}")
    pages = min(discover(page=1, **how).get("total_pages") or 1, 10)
    ids = []
    for page in draw.sample(range(1, pages + 1), min(3, pages)):
        found = [r["id"] for r in discover(page=page, **how).get("results", []) if r.get("poster_path") and r.get("backdrop_path")]
        ids += [i for i in found if i not in ids]
    draw.shuffle(ids)
    return ids[:count]


def minutes(hms):
    try:
        h, m, _s = hms.split(":")
        return int(h) * 60 + int(m)
    except ValueError:
        return 0


def limit(row, key):
    """the longest film the row may show, in minutes (0: any). Checked on the film itself too: discover's running times are
    a little behind TMDb's own details"""
    slot, _, left = key.partition("_")
    if row not in ("hero", "a"):
        return 0
    return minutes(left) if slot == "fits" else SHORT if slot in ("night", "morning") else 0


def slot_films(key):
    slot, _, left = key.partition("_")
    left = minutes(left)
    how = {"shortest": 60, "longest": None}
    if slot == "fits" and left:
        how["shortest"], how["longest"] = min(60, left - 15), left
    elif slot in ("night", "morning"):
        how["longest"] = SHORT
    elif slot == "sunday":
        how.update(longest=130, genre="99", votes=100)
    elif slot == "long":
        how.update(shortest=140)
    return pool(key, HERO_FROM + 22, **how)


def weather():
    """rain / rainshort (late) / snow, or nothing: no weather add-on, dry, or switched off in Skin settings"""
    if not xbmc.getInfoLabel("Weather.Plugin") or not xbmc.getCondVisibility("Weather.IsFetched") \
            or xbmc.getCondVisibility("Skin.HasSetting(daylight.noweather)"):
        return ""
    code = xbmc.getInfoLabel("Weather.FanartCode")
    code = int(code) if code.isdigit() else -1
    if code in SNOW:
        return "snow"
    if code in RAIN:
        return "rainshort" if xbmc.getCondVisibility("System.Time(22:00,05:00)") else "rain"
    return ""


def films(row, key):
    """(TMDb ids, how many the row shows); more ids than it shows, as watched ones drop out"""
    if row == "hero":
        return slot_films(key)[:HERO_FROM], HERO
    if row == "a":
        return slot_films(key)[HERO_FROM:], ROW
    sky = weather()
    HOME.setProperty("dl.weather", sky)      # the row's title
    if sky:
        how = {"shortest": 60, "longest": 95} if sky == "rainshort" else {"shortest": 150, "longest": None}
        return pool(sky, 24, **how), ROW
    from indexers import tmdb_api
    return [r["id"] for r in (tmdb_api.tmdb_movies_latest_releases(1) or {}).get("results", []) if r.get("poster_path")], ROW


def watching():
    """Continue watching with what the skin's cards and info page read from the item itself"""
    import hub
    items = hub.continue_items(ROW)
    for _path, li, _folder in items:
        tag, get = li.getVideoInfoTag(), li.getProperty
        episode = get("kind") == "episode"
        tag.setMediaType("episode" if episode else "movie")
        tag.setPlot(get("plot"))
        if get("tmdb"):
            tag.setUniqueID(get("tmdb"), "tmdb")
        if episode:
            tag.setTvShowTitle(li.getLabel())
            tag.setTitle(get("eptitle") or li.getLabel())
            s, _, e = get("sxe").replace("S", "").partition(" E")
            if s.isdigit() and e.isdigit():
                tag.setSeason(int(s))
                tag.setEpisode(int(e))
        else:
            tag.setTitle(li.getLabel())
            if get("year").isdigit():
                tag.setYear(int(get("year")))
        total = float(get("mins") or 0) * 60
        if total:
            tag.setDuration(int(total))
        if get("progress"):
            tag.setResumePoint((total or 100) * float(get("progress")) / 100, total or 100.0)
        li.setArt({"poster": get("poster")})
    return items
