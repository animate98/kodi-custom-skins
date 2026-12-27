"""Films and series by name, from Cinemeta (Stremio's open catalogue: no key, IMDb ids as Nuvio's rooms use them)."""
from __future__ import annotations

import itertools
import json
import time
import urllib.parse
import urllib.request
from typing import Any

BASE = "https://v3-cinemeta.strem.io/"
FOUND_MAX = 15                  # of each kind


def get(path: str) -> dict[str, Any]:
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Kodi", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.load(r)


def search_kind(kind: str, text: str) -> list[dict[str, str]]:
    try:
        rows = get(f"catalog/{kind}/top/search={urllib.parse.quote(text, safe='')}.json").get("metas") or []
    except (OSError, ValueError):               # (the other kind may answer)
        return []
    return [{"type": kind, "id": m["id"], "title": m.get("name") or "", "year": str(m.get("releaseInfo") or ""),
             "poster": m.get("poster") or ""} for m in rows if str(m.get("id", "")).startswith("tt")][:FOUND_MAX]


def search(text: str) -> list[dict[str, str]]:
    """[{type, id, title, year, poster}], films and series by turns"""
    pairs = itertools.zip_longest(search_kind("movie", text), search_kind("series", text))
    return [title for pair in pairs for title in pair if title]


def details(kind: str, imdb: str) -> dict[str, Any]:
    return get(f"meta/{kind}/{imdb}.json").get("meta") or {}


def imdb_of(kind: str, tmdb: int | str, title: str) -> str:
    """for a page that only knows the TMDb id"""
    if not tmdb:
        return ""
    for found in [m for m in search(title) if m["type"] == kind][:5]:
        if tmdb_of(kind, found["id"]) == str(tmdb):
            return found["id"]
    return ""


def large(poster: str) -> str:
    return poster.replace("/poster/small/", "/poster/large/").replace("/poster/medium/", "/poster/large/")


def media(kind: str, imdb: str, season: int | str | None = None, episode: int | str | None = None,
          title: str = "") -> dict[str, Any]:
    """a title the way a room describes it"""
    try:
        about = details(kind, imdb)
    except (OSError, ValueError):               # (its name will do)
        about = {}
    out = {"type": kind, "meta_id": imdb, "meta_type": kind, "video_id": imdb, "title": about.get("name") or title or imdb,
           "description": (about.get("description") or "")[:900], "poster": large(about.get("poster") or ""),
           "background": about.get("background"), "logo": about.get("logo")}
    if kind == "series" and season is not None and episode is not None:
        season, episode = int(season), int(episode)
        out.update(season=season, episode=episode, video_id=f"{imdb}:{season}:{episode}")
        for video in about.get("videos") or []:
            if video.get("season") == season and (video.get("episode") or video.get("number")) == episode:
                out["episode_title"] = video.get("name") or video.get("title")
                out["description"] = (video.get("overview") or video.get("description") or out["description"])[:900]
                break
    return {name: value for name, value in out.items() if value not in (None, "")}


def seasons(imdb: str) -> dict[int, list[tuple[int, str]]]:
    """{season: [(number, name)]}, aired ones, specials last"""
    today, out = time.strftime("%Y-%m-%d"), {}
    for video in details("series", imdb).get("videos") or []:
        number = video.get("episode") or video.get("number")
        aired = str(video.get("released") or video.get("firstAired") or "")[:10]
        if number and video.get("season") is not None and (not aired or aired <= today):
            out.setdefault(int(video["season"]), []).append((int(number), video.get("name") or video.get("title") or ""))
    return {s: sorted(out[s]) for s in sorted(out, key=lambda s: (s == 0, s))}


def tmdb_of(kind: str, imdb: str) -> str:
    """the TMDb id; "" when it isn't known"""
    try:
        return str(details(kind, imdb).get("moviedb_id") or "")
    except (OSError, ValueError):
        return ""
