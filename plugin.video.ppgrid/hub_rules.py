"""Six Degrees Custom's Home collections: which catalogs map onto TMDb / Trakt (no Kodi imports: the skin's
generator, tools/make_sd_hub.py, uses it too). native(type, catalogId) -> how to build it here, or None for the
user's Xperience add-on."""
from __future__ import annotations

import re
import time

Source = tuple[str, ...]        # how a list is built here (native())

# ---- native: TMDb / Trakt through POV ----------------------------------------------------------------------------
# streaming services: TMDb watch providers (US) and, for "originals", the network
# (checked against the user's Xperience lists, page 1 by title: median overlap 0.8. Left to Xperience where TMDb
# disagreed: Paramount+'s provider, Disney Animation, studios' series, airing today, K-drama / Bollywood /
# adventure / documentary series)
PROVIDER = {"netflix": 8, "prime": 9, "disney": 337, "hbo": 1899, "apple": 350, "hulu": 15, "peacock": 386,
            "shudder": 99, "crunchyroll": 283}
NETWORK = {"netflix": 213, "prime": 1024, "disney": 2739, "hbo": 3186, "apple": 2552, "paramount": 4330, "hulu": 453,
           "peacock": 3353}
# the streaming services' TMDb networks, for the grid's header logo (hub.service_logo); Shudder has none on TMDb
LOGO_NETWORK = {**NETWORK, "crunchyroll": 1112, "mgm": 6219, "discovery": 4353}


def streaming_service(tabs: list[list[str]]) -> str:
    """'netflix' for a folder whose catalogs ([type, catalogId, label], ...) are a streaming service's
    (streaming_netflix_movies, ...); '' otherwise"""
    for tab in tabs:
        m = re.match(r"streaming_([a-z]+?)_(?:latest_|toprated_|originals_)?(?:movies|series)$", tab[1])
        if m:
            return m.group(1)
    return ""


def folder_service(tabs: list[list[str]]) -> str:
    """the streaming service, when TMDb has its logo (LOGO_NETWORK); '' otherwise"""
    service = streaming_service(tabs)
    return service if service in LOGO_NETWORK else ""


COMPANY = {"a24": 41077, "pixar": 3, "ghibli": 10342, "lucasfilm": 1, "warner": 174,
           "blumhouse": 3172, "universal": 33, "sony": 34, "paramount": 4, "marvel": 420}
MOVIE_GENRE = {"action": 28, "comedy": 35, "drama": 18, "scifi": 878, "horror": 27, "crime": 80, "fantasy": 14,
               "mystery": 9648, "romance": 10749, "thriller": 53, "documentary": 99, "animation": 16, "westerns": 37,
               "war": 10752, "adventure": 12, "family": 10751, "history": 36, "musicals": 10402,
               "romantic_comedy": "10749,35"}
TV_GENRE = {"action": 10759, "comedy": 35, "drama": 18, "scifi": 10765, "crime": 80, "fantasy": 10765,
            "mystery": 9648, "animation": 16, "westerns": 37, "war": 10768, "family": 10751}
LANGUAGE = {"bollywood": "with_original_language=hi", "kdrama": "with_original_language=ko",
            "anime": "with_genres=16&with_original_language=ja"}
DIRECTOR = {"tarantino": 138, "nolan": 525, "spielberg": 488, "scorsese": 1032, "fincher": 7467,
            "villeneuve": 137427, "kubrick": 240, "hitchcock": 2636, "anderson": 5655, "burton": 510, "coen": 1223,
            "del_toro": 10828}
COLLECTION = {"harry_potter": "Harry Potter", "lord_of_the_rings": "The Lord of the Rings", "star_wars": "Star Wars",
              "hobbit": "The Hobbit", "bond": "James Bond", "mission_impossible": "Mission: Impossible",
              "indiana_jones": "Indiana Jones", "jurassic_park": "Jurassic Park", "fast_furious": "The Fast and the Furious",
              "john_wick": "John Wick", "matrix": "The Matrix", "alien": "Alien", "terminator": "The Terminator",
              "dune": "Dune", "avatar": "Avatar"}
POV_LIST = {"trakt_trending_movies": ("build_movie_list", "trakt_movies_trending"),
            "trakt_trending_series": ("build_tvshow_list", "trakt_tv_trending"),
            "trending_movies": ("build_movie_list", "tmdb_movies_trending"),
            "trending_series": ("build_tvshow_list", "tmdb_tv_trending"),
            "tmdb_popular_movies": ("build_movie_list", "tmdb_movies_popular"),
            "tmdb_popular_series": ("build_tvshow_list", "tmdb_tv_popular")}
ENDPOINT = {"now_playing_movies": "movie/now_playing?region=US&page=%s", "upcoming_movies": "movie/upcoming?region=US&page=%s",
            "on_the_air_series": "tv/on_the_air?page=%s"}


def today() -> str:
    return time.strftime("%Y-%m-%d")


def released(kind: str) -> str:
    """TMDb's name for the day a film / a series came out"""
    return "primary_release_date" if kind == "movie" else "first_air_date"


def discover(kind: str, filters: str, variant: str | None) -> Source:
    """TMDb's discover (page = %s) for movie / tv: plain = popular, latest = newest released, toprated = best voted"""
    date = released(kind)
    if variant == "latest":
        order = f"sort_by={date}.desc&{date}.lte={today()}&vote_count.gte=10"
    elif variant == "toprated":
        order = f"sort_by=vote_average.desc&vote_count.gte={800 if kind == 'movie' else 200}"
    else:
        order = "sort_by=popularity.desc"
    return "tmdb", f"discover/{kind}?{filters}&{order}&include_adult=false&page=%s"


def streaming(m: re.Match[str], kind: str) -> Source | None:
    service, variant, newest_of, _type = m.groups()
    if newest_of:
        service, variant = newest_of, "latest"
    if variant == "originals":
        return discover("tv", f"with_networks={NETWORK[service]}", "") if service in NETWORK and kind == "tv" else None
    if service not in PROVIDER:
        return None
    return discover(kind, f"with_watch_providers={PROVIDER[service]}&watch_region=US", variant)


def studio(m: re.Match[str], kind: str) -> Source | None:
    if m.group(1) not in COMPANY or kind != "movie":
        return None
    return discover(kind, f"with_companies={COMPANY[m.group(1)]}", m.group(2))


def decade(m: re.Match[str], kind: str) -> Source:
    first, date = int(m.group(1)), released(kind)
    until = f"{date}.lte={first + 9}-12-31"
    return discover(kind, until if m.group(2) else f"{date}.gte={first}-01-01&{until}", m.group(3))


def genre(m: re.Match[str], kind: str) -> Source | None:
    name, variant = m.group(1), m.group(2) if m.group(2) != "popular" else ""
    if name in LANGUAGE and (name == "anime" or kind == "movie"):
        return discover(kind, LANGUAGE[name], variant)
    table = MOVIE_GENRE if kind == "movie" else TV_GENRE
    return discover(kind, f"with_genres={table[name]}", variant) if name in table else None


def director(m: re.Match[str], _kind: str) -> Source | None:
    return ("director", DIRECTOR[m.group(1)]) if m.group(1) in DIRECTOR else None


def collection(m: re.Match[str], _kind: str) -> Source | None:
    return ("collection", COLLECTION[m.group(1)]) if m.group(1) in COLLECTION else None


RULES = ((r"(?:streaming_(\w+?)(?:_(latest|toprated|originals))?|snoak_latest_(\w+?))_(movies|series)", streaming),
         (r"studio_(\w+?)(?:_(latest|toprated))?_(movies|series)", studio),
         (r"decade_(\d{4})s(_and_before)?(?:_(toprated))?_(movies|series)", decade),
         (r"genre_(\w+?)(?:_(latest|toprated|popular))?_(movies|series)", genre),
         (r"director_(\w+)_movies", director),
         (r"collection_(\w+)", collection))


def native(typ: str, cat: str) -> Source | None:
    """("pov", mode, action) | ("tmdb", query) | ("director", id) | ("collection", name) | None (Xperience)"""
    if cat in POV_LIST:
        return ("pov", *POV_LIST[cat])
    if cat in ENDPOINT:
        return "tmdb", ENDPOINT[cat]
    for pattern, rule in RULES:
        m = re.fullmatch(pattern, cat)
        if m:
            return rule(m, "movie" if typ == "movie" else "tv")
    return None
