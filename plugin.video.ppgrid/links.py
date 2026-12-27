"""What Majan Custom's film, show and person pages lead to (the skin's tools/make_mj_pages.py). Everything comes from POV: its
TMDb calls and its copy of what you have watched.

    crew_and_cast(...)      the people of a film or show: directors (creators) and writers first, then the cast
    series_ids(...)         the films of its series (TMDb's collection), oldest first
    like_ids(...)           more like it
    person_facts(...)       a person's facts, on Window(Home); titles(...) their films or shows, the best known first
    people(query)           Search's people
"""
from __future__ import annotations

import datetime
import html
import re
from typing import Any
from urllib.parse import quote

import xbmcgui

import fit
from shared import HOME, NOOP, Item, tmdb_image

FACE = "h632"                   # TMDb's size for a person's picture
TEXT_WIDTH, TEXT_SIZE = 1144, 26        # the pages' text column (make_mj_pages.py, text_column)
WRITERS = ("Writer", "Screenplay", "Story", "Novel", "Characters", "Teleplay", "Original Story")
CREW = 4                        # directors, and writers, at the front of the row
ROW = 20
ACTING = "Acting"
NOT_ROLES = re.compile(r"\b(self|himself|herself|themselves|archive footage)\b", re.I)


def put(name: str, value: str = "") -> None:
    if value in ("", None):
        HOME.clearProperty(f"mj.{name}")
    else:
        HOME.setProperty(f"mj.{name}", str(value))


def details(tmdb: str, tv: bool) -> dict[str, Any]:
    """TMDb's details with credits, kept for a week, as the show page's (series.py) and the map's are"""
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    from modules import settings
    lang = settings.get_language()
    fetch, kind = (tmdb_api.tvshow_details, "tv") if tv else (tmdb_api.movie_details, "movie")
    return cache_object(fetch, f"sd_station_{kind}_{tmdb}_{lang}", [tmdb, lang], expiration=168) or {}


def person_item(who: dict[str, Any], line: str, credit: str, pos: int) -> tuple[str, xbmcgui.ListItem, bool]:
    li = xbmcgui.ListItem(who["name"], line)
    if who.get("profile_path"):
        face = tmdb_image(who["profile_path"], FACE)
        li.setArt({"thumb": face, "icon": face, "poster": face})
    li.setProperties({"person": str(who["id"]), "credit": credit, "i": str(pos), "initial": who["name"][:1].upper()})
    return NOOP, li, False


def crew_and_cast(tmdb: str, tv: bool, title: str) -> list[Item]:
    data = details(tmdb, tv)
    credits = data.get("credits") or {}
    rows, seen = [], set()

    def add(who: dict[str, Any], line: str, credit: str) -> None:
        if who.get("id") and who.get("name") and who["id"] not in seen:
            seen.add(who["id"])
            rows.append((who, line, credit))

    crew = credits.get("crew") or []
    if tv:
        for c in (data.get("created_by") or [])[:CREW]:
            add(c, "Creator", f"Creator of {title}")
    jobs = {}
    for c in crew:
        jobs.setdefault(c.get("id"), []).append(c.get("job"))
    for c in [c for c in crew if c.get("job") == "Director"][:CREW]:
        both = any(j in WRITERS for j in jobs[c["id"]])
        add(c, "Director, writer" if both else "Director", f"Director of {title}")
    for c in [c for c in crew if c.get("job") in WRITERS][:CREW]:
        add(c, "Writer", f"Writer of {title}")
    for c in credits.get("cast") or []:
        role = (c.get("character") or "").strip()
        add(c, role, f"{role} in {title}" if role and not NOT_ROLES.search(role) else f"In {title}")
    return [person_item(*r, n) for n, r in enumerate(rows)]


def numbered(items: list[Item]) -> list[Item]:
    for n, (_path, li, _folder) in enumerate(items):
        li.setProperty("i", str(n))
    return items


# ---- a film's series, and more like it --------------------------------------------------------------------------------
def series_ids(tmdb: str) -> tuple[str, list[int]]:
    """(name, ids) of the films of its series that have a poster, oldest first; one that isn't out yet comes last"""
    from indexers import tmdb_api
    collection = details(tmdb, False).get("belongs_to_collection") or {}
    if not collection.get("id"):
        return "", []
    data = tmdb_api.tmdb_movies_collection(collection["id"]) or {}
    parts = sorted((p for p in data.get("parts") or [] if p.get("poster_path")), key=lambda p: p.get("release_date") or "9999")
    name = re.sub(r"\s*[-–(\[]?\s*(the )?collection\)?$", "", data.get("name") or collection.get("name") or "", flags=re.I)
    return (name, [p["id"] for p in parts]) if len(parts) > 1 else ("", [])


def like_ids(tmdb: str, tv: bool, without: list[Any] = ()) -> list[int]:
    """TMDb's recommendations; its "similar" (by keywords) only where there are few"""
    from indexers import tmdb_api
    if tv:
        sources = (tmdb_api.tmdb_tv_recommendations, tmdb_api.tmdb_tv_similar)
    else:
        sources = (tmdb_api.tmdb_movies_recommendations, tmdb_api.tmdb_movies_similar)
    out = []
    for fetch in sources:
        if len(out) >= 6:
            break
        for r in (fetch(tmdb, 1) or {}).get("results") or []:
            if r.get("poster_path") and r["id"] not in out and r["id"] not in without and str(r["id"]) != str(tmdb):
                out.append(r["id"])
    return out[:ROW]


# ---- a person ---------------------------------------------------------------------------------------------------------
def info(person: str) -> dict[str, Any]:
    from indexers import tmdb_api
    return tmdb_api.tmdb_people_full_info(person) or {}


def titles(data: dict[str, Any], tv: bool) -> list[int]:
    """their films or shows, the best known first. What they are known for decides: an actor's roles, a director's films;
    someone with none of those (an actor's one film as a director is no filmography): whatever there is"""
    credits = data.get("combined_credits") or {}
    kind = "tv" if tv else "movie"
    acts = (data.get("known_for_department") or ACTING) == ACTING
    cast = [c for c in credits.get("cast") or [] if c.get("media_type") == kind]
    crew = [c for c in credits.get("crew") or [] if c.get("media_type") == kind]
    own = [c for c in crew if c.get("department") == data.get("known_for_department")]
    # (a talk show's guest is not one of its cast)
    roles = [c for c in cast if not (tv and NOT_ROLES.search(c.get("character") or "") and (c.get("episode_count") or 0) < 5)]
    found = (roles or cast) if acts else (own or crew or cast)
    found = sorted(found, key=lambda c: (c.get("vote_count") or 0, c.get("popularity") or 0), reverse=True)
    return list(dict.fromkeys(c["id"] for c in found if c.get("poster_path")))


def seen(ids: list[int], tv: bool) -> int:
    """how many of them you have watched (a show: at least one episode)"""
    from caches import watched_cache as ws
    from modules import settings
    where = settings.watched_indicators()
    watched = {str(k) for k in (ws.get_watched_info_tv(where) if tv else ws.get_watched_info_movie(where))}
    return sum(str(i) in watched for i in ids)


def date(text: str | None) -> tuple[datetime.date | None, str]:
    try:
        day = datetime.date.fromisoformat(text)
        return day, f"{day.day} {day:%b} {day.year}"
    except (TypeError, ValueError):
        return None, ""


def plots(items: list[tuple[str | None, xbmcgui.ListItem, bool]]) -> None:
    """the story as it fits on the page (make_mj_pages.py, text_column)"""
    for _url, li, _folder in items:
        plot = li.getVideoInfoTag().getPlot()
        li.setProperties({"plot6": fit.clip(plot, TEXT_WIDTH, 6, TEXT_SIZE),
                          "plot5": fit.clip(plot, TEXT_WIDTH, 5, TEXT_SIZE)})


def person_facts(data: dict[str, Any]) -> None:
    born, born_text = date(data.get("birthday"))
    died, died_text = date(data.get("deathday"))
    age = ""
    if born:
        end = died or datetime.date.today()
        age = str(end.year - born.year - ((end.month, end.day) < (born.month, born.day)))
    place = [p.strip() for p in (data.get("place_of_birth") or "").split(",") if p.strip()]
    bio = html.unescape(data.get("biography") or "").replace("\xa0", " ").strip()
    bio = re.sub(r" ?/[^/\n]{2,60}/;?", lambda m: "" if re.search("[ˈˌəɛɪʊɔːæʃʒθðŋɑ]", m[0]) else m[0], bio)     # how the name is said
    bio = re.sub(r"\( ", "(", bio)
    put("p.name", data.get("name"))
    put("p.photo", tmdb_image(data.get("profile_path"), FACE) or HOME.getProperty("mj.p.photo"))
    put("p.born", born_text)
    put("p.died", died_text)
    put("p.age", age)
    put("p.place", ", ".join([place[0], place[-1]] if len(place) > 1 else place))
    bio = re.sub(r"\n{3,}", "\n\n", bio)
    bio = bio or "There's no biography of them yet."
    put("p.bio", bio)
    for lines in (8, 6):        # with a name of one line, and of two
        put(f"p.bio{lines}", fit.clip(bio, TEXT_WIDTH, lines, TEXT_SIZE))


def person_ids(person: str, tv: bool) -> list[int]:
    return titles(info(person), tv)


def seen_line(ids: list[int], tv: bool) -> str:
    n = seen(ids, tv)
    return f"You've seen {n} of {len(ids)}" if n else ""


def people(query: str) -> list[Item]:
    """TMDb's people for the query: those with a face and a known title"""
    from indexers import tmdb_api
    found = [p for p in tmdb_api.tmdb_people_info(quote(query)) or [] if p.get("profile_path") and p.get("known_for")]
    found.sort(key=lambda p: p.get("popularity") or 0, reverse=True)
    out = []
    for n, p in enumerate(found[:12]):
        known = [k.get("title") or k.get("name") for k in p["known_for"] if k.get("title") or k.get("name")]
        out.append(person_item(p, known[0] if known else "", f"Known for {' and '.join(known[:2])}" if known else "", n))
    return out
