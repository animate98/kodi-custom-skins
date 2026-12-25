"""Films and series by name, from Cinemeta (Stremio's open catalogue: no key, IMDb ids as Nuvio's rooms use them)."""
import json
import urllib.parse
import urllib.request

BASE = "https://v3-cinemeta.strem.io/"


def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Kodi", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.load(r)


def search(text):
    """[{type, id, title, year, poster}], films and series by turns"""
    found = []
    for kind in ("movie", "series"):
        try:
            rows = get(f"catalog/{kind}/top/search={urllib.parse.quote(text, safe='')}.json").get("metas") or []
        except (OSError, ValueError):
            rows = []
        found.append([{"type": kind, "id": m["id"], "title": m.get("name") or "", "year": str(m.get("releaseInfo") or ""),
                       "poster": m.get("poster") or ""} for m in rows if str(m.get("id", "")).startswith("tt")][:15])
    out = []
    for i in range(15):
        out += [f[i] for f in found if i < len(f)]
    return out


def details(kind, imdb):
    return get(f"meta/{kind}/{imdb}.json").get("meta") or {}


def imdb_of(kind, tmdb, title):
    """a page that only knows the TMDb id"""
    for m in [m for m in search(title) if m["type"] == kind][:5]:
        try:
            if str(details(kind, m["id"]).get("moviedb_id")) == str(tmdb):
                return m["id"]
        except (OSError, ValueError):
            pass
    return ""


def media(kind, imdb, season=None, episode=None, title="", art=None):
    """a title the way a room describes it"""
    try:
        d = details(kind, imdb)
    except (OSError, ValueError):
        d = {}
    art = art or {}
    m = {"type": kind, "meta_id": imdb, "meta_type": kind, "video_id": imdb, "title": d.get("name") or title or imdb,
         "description": (d.get("description") or "")[:900], "poster": (d.get("poster") or "").replace("/poster/small/", "/poster/large/").replace("/poster/medium/", "/poster/large/") or art.get("poster"),
         "background": d.get("background") or art.get("fanart"), "logo": d.get("logo")}
    if kind == "series" and season is not None and episode is not None:
        season, episode = int(season), int(episode)
        m.update(season=season, episode=episode, video_id=f"{imdb}:{season}:{episode}")
        for v in d.get("videos") or []:
            if v.get("season") == season and (v.get("episode") or v.get("number")) == episode:
                m["episode_title"] = v.get("name") or v.get("title")
                m["description"] = (v.get("overview") or v.get("description") or m["description"])[:900]
                break
    return {k: v for k, v in m.items() if v not in (None, "")}


def seasons(imdb):
    """{season: [(number, name)]}, aired ones, specials last"""
    import time
    today, out = time.strftime("%Y-%m-%d"), {}
    for v in details("series", imdb).get("videos") or []:
        n = v.get("episode") or v.get("number")
        aired = str(v.get("released") or v.get("firstAired") or "")[:10]
        if n and v.get("season") is not None and (not aired or aired <= today):
            out.setdefault(int(v["season"]), []).append((int(n), v.get("name") or v.get("title") or ""))
    return {s: sorted(out[s]) for s in sorted(out, key=lambda s: (s == 0, s))}


def tmdb_of(kind, imdb):
    try:
        return str(details(kind, imdb).get("moviedb_id") or "")
    except (OSError, ValueError):
        return ""
