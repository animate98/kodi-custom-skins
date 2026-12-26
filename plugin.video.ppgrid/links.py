"""What Majan Custom's film, show and person pages lead to (the skin's tools/make_mj_pages.py). Everything comes from POV: its
TMDb calls and its copy of what you have watched.

    title_item(params)      the film or episode itself, POV's item (its resume point, watched mark and length as they are now)
    crew_and_cast(...)      the people of a film or show: directors (creators) and writers first, then the cast
    series_ids(...)         the films of its series (TMDb's collection), oldest first
    like_ids(...)           more like it
    person(...)             a person's facts and titles; person_page(...) a page of 20 of them
    people(query)           Search's people
"""
import datetime
import html
import re

import fit
import xbmcgui

HOME = xbmcgui.Window(10000)
IMG = "https://image.tmdb.org/t/p/"
FACE = IMG + "h632{}"
WRITERS = ("Writer", "Screenplay", "Story", "Novel", "Characters", "Teleplay", "Original Story")
CREW = 4                        # directors, and writers, at the front of the row
ROW = 20
ACTING = "Acting"
NOT_ROLES = re.compile(r"\b(self|himself|herself|themselves|archive footage)\b", re.I)


def put(name, value=""):
    HOME.setProperty(f"mj.{name}", str(value)) if value not in ("", None) else HOME.clearProperty(f"mj.{name}")


def details(tmdb, tv):
    """TMDb's details with credits, kept for a week, as the show page's (series.py) and the map's are"""
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    from modules import settings
    lang = settings.get_language()
    fn, kind = (tmdb_api.tvshow_details, "tv") if tv else (tmdb_api.movie_details, "movie")
    return cache_object(fn, f"sd_station_{kind}_{tmdb}_{lang}", [tmdb, lang], expiration=168) or {}


def person_item(who, line, credit, pos, noun=""):
    li = xbmcgui.ListItem(who["name"], line)
    if who.get("profile_path"):
        face = FACE.format(who["profile_path"])
        li.setArt({"thumb": face, "icon": face, "poster": face})
    li.setProperties({"person": str(who["id"]), "credit": credit, "i": str(pos), "initial": who["name"][:1].upper()})
    return ("plugin://plugin.video.ppgrid/?mode=noop", li, False)


def crew_and_cast(tmdb, tv, title):
    data = details(tmdb, tv)
    credits = data.get("credits") or {}
    rows, seen = [], set()

    def add(who, line, credit):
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
    return [person_item(*r[:3], n) for n, r in enumerate(rows)]


def numbered(items):
    for n, (_u, li, _f) in enumerate(items):
        li.setProperty("i", str(n))
    return items


# ---- a film's series, and more like it --------------------------------------------------------------------------------
def series_ids(tmdb):
    """(name, ids) of the films of its series that have a poster, oldest first; one that isn't out yet comes last"""
    from indexers import tmdb_api
    col = details(tmdb, False).get("belongs_to_collection") or {}
    if not col.get("id"):
        return "", []
    data = tmdb_api.tmdb_movies_collection(col["id"]) or {}
    parts = sorted((p for p in data.get("parts") or [] if p.get("poster_path")), key=lambda p: p.get("release_date") or "9999")
    name = re.sub(r"\s*[-–(\[]?\s*(the )?collection\)?$", "", data.get("name") or col.get("name") or "", flags=re.I)
    return (name, [p["id"] for p in parts]) if len(parts) > 1 else ("", [])


def like_ids(tmdb, tv, without=()):
    """TMDb's recommendations; its "similar" (by keywords) only where there are few"""
    from indexers import tmdb_api as t
    out = []
    for fn in ((t.tmdb_tv_recommendations, t.tmdb_tv_similar) if tv else (t.tmdb_movies_recommendations, t.tmdb_movies_similar)):
        if len(out) >= 6:
            break
        for r in (fn(tmdb, 1) or {}).get("results") or []:
            if r.get("poster_path") and r["id"] not in out and r["id"] not in without and str(r["id"]) != str(tmdb):
                out.append(r["id"])
    return out[:ROW]


# ---- a person ---------------------------------------------------------------------------------------------------------
def info(person):
    from indexers import tmdb_api
    return tmdb_api.tmdb_people_full_info(person) or {}


def titles(data, tv):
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
    out, seen = [], set()
    for c in sorted(found, key=lambda c: (c.get("vote_count") or 0, c.get("popularity") or 0), reverse=True):
        if c.get("poster_path") and c["id"] not in seen:
            seen.add(c["id"])
            out.append(c["id"])
    return out


def seen(ids, tv):
    """how many of them you have watched (a show: at least one episode)"""
    from caches import watched_cache as ws
    from modules import settings
    where = settings.watched_indicators()
    got = {str(k) for k in (ws.get_watched_info_tv(where) if tv else ws.get_watched_info_movie(where))}
    return sum(str(i) in got for i in ids)


def date(text):
    try:
        d = datetime.date.fromisoformat(text)
        return d, f"{d.day} {d:%b} {d.year}"
    except (TypeError, ValueError):
        return None, ""


def plots(items):
    """the story as it fits on the page (make_mj_pages.py, text_column)"""
    for _url, li, _folder in items:
        plot = li.getVideoInfoTag().getPlot()
        li.setProperties({"plot6": fit.clip(plot, 1144, 6, 26), "plot5": fit.clip(plot, 1144, 5, 26)})


def person_facts(data):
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
    put("p.photo", FACE.format(data["profile_path"]) if data.get("profile_path") else HOME.getProperty("mj.p.photo"))
    put("p.born", born_text)
    put("p.died", died_text)
    put("p.age", age)
    put("p.place", ", ".join([place[0], place[-1]] if len(place) > 1 else place))
    bio = re.sub(r"\n{3,}", "\n\n", bio)
    bio = bio or "There's no biography of them yet."
    put("p.bio", bio)
    for lines in (8, 6):        # with a name of one line, and of two
        put(f"p.bio{lines}", fit.clip(bio, 1144, lines, 26))


def person_ids(person, tv):
    return titles(info(person), tv)


def seen_line(ids, tv):
    n = seen(ids, tv)
    return f"You've seen {n} of {len(ids)}" if n else ""


def people(query):
    """TMDb's people for the query: those with a face and a known title"""
    from urllib.parse import quote
    from indexers import tmdb_api
    found = [p for p in tmdb_api.tmdb_people_info(quote(query)) or [] if p.get("profile_path") and p.get("known_for")]
    found.sort(key=lambda p: p.get("popularity") or 0, reverse=True)
    out = []
    for n, p in enumerate(found[:12]):
        known = [k.get("title") or k.get("name") for k in p["known_for"] if k.get("title") or k.get("name")]
        out.append(person_item(p, known[0] if known else "", f"Known for {' and '.join(known[:2])}" if known else "", n))
    return out
