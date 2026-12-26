"""Continue watching and the show pages' play button when POV's Watched Status Provider is MDBList.

Everything goes through POV: its MDBList sign-in, its calls (indexers.mdblist_api) and its own copy of what you have watched
and paused (mdblcache.db, the one it resumes from). No sign-in or key of the helper's own.

    active()                  POV is set to MDBList
    sync()                    brings POV's copy up to date first: POV itself looks only every half hour or so, and not at all
                              for something marked unwatched on another device
    paused()                  the paused films and episodes, newest first
    watched()                 {show's TMDb id: {(season, episode): when}}, without the shows you dropped
    next_episode(id, eps)     the episode after the one watched last, as Nuvio picks it, when it has aired
"""
import datetime
import json
import os
import time

import xbmc
import xbmcvfs

ME = "plugin.video.ppgrid"
STATE = os.path.join(xbmcvfs.translatePath(f"special://profile/addon_data/{ME}/"), "mdblist.json")
MDBLIST = 2     # POV's watched_indicators: 0 POV, 1 Trakt, 2 MDBList
MAX_SEASONS = 3     # how many seasons to look through for the next episode


def log(text, level=xbmc.LOGWARNING):
    xbmc.log(f"Grid helper: MDBList, {text}", level)


def active():
    from modules import settings
    return settings.watched_indicators() == MDBLIST


# ---- POV's copy -------------------------------------------------------------------------------------------------
def _seen():
    try:
        with open(STATE) as f:
            return json.load(f).get("journal") or ""
    except Exception:
        return ""


def _saw(journal):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w") as f:
            json.dump({"journal": journal}, f)
    except Exception as e:
        log(f"state not saved ({e})")


def _cached_activity():
    """MDBList's change times as POV last synced them"""
    from caches import mdbl_cache
    try:
        with mdbl_cache.MDBLCache() as mc:
            mc.dbcur.execute(mdbl_cache.MC_BASE_GET, ("mdbl_get_activity",))
            row = mc.dbcur.fetchone()
        return json.loads(row[0]) if row else {}
    except Exception:
        return {}


def sync():
    """one small call when nothing has changed. Offline, POV's copy stays as it is (POV's own sync would empty it)"""
    from indexers import mdblist_api as api
    try:
        now = api.mdbl_get_activity()
        if not (isinstance(now, dict) and "journal_at" in now):
            return log("no answer, using POV's copy")
        had = _cached_activity()
        watched = ("watched_at", "episode_watched_at")
        if any(now.get(k) != had.get(k) for k in watched + ("paused_at", "episode_paused_at", "dropped_at")):
            api.mdbl_sync_activities()
        journal = now.get("journal_at") or ""
        if journal != _seen():      # something was unwatched, perhaps: that moves only the journal's time
            if all(now.get(k) == had.get(k) for k in watched):
                api.mdbl_indicators_movies()
                api.mdbl_indicators_tv()
            _saw(journal)
    except Exception as e:
        log(f"sync ({e})")


def paused():
    """[{"type", "tmdb", "season", "episode", "progress", "paused_at", "title"}], newest first"""
    from caches import watched_cache as ws
    out = []
    for kind in ("movie", "episode"):
        for r in (ws.get_bookmarks(MDBLIST, kind) or {}).values():
            try:
                out.append({"type": kind, "tmdb": str(r[1]), "season": int(r[2] or 0), "episode": int(r[3] or 0),
                            "progress": float(r[4]), "paused_at": r[6] or "", "title": r[8] or ""})
            except Exception:
                continue
    return sorted(out, key=lambda p: p["paused_at"], reverse=True)


def watched():
    from caches import watched_cache as ws
    dropped = {str(i) for i in ws.get_dropped_info_tv(MDBLIST)}
    out = {}
    for tmdb, rows in ws.get_watched_info_tv(MDBLIST).items():
        if str(tmdb) not in dropped:
            eps = {(int(r[3]), int(r[4])): r[2] or "" for r in rows if int(r[3] or 0) > 0}
            if eps:
                out[str(tmdb)] = eps
    return out


# ---- the next episode -------------------------------------------------------------------------------------------
def season(tmdb, number, lang):
    """the season's episodes (TMDb), cached half a day: [{"episode_number", "name", "air_date", "runtime", "still_path"}]"""
    from caches.main_cache import cache_object
    from indexers import tmdb_api
    try:
        data = cache_object(tmdb_api.season_episodes_details, f"sd_mdbl_season_{tmdb}_{number}_{lang}",
                            [tmdb, number, lang], expiration=12) or {}
        return data.get("episodes") or []
    except Exception:
        return []


def episode(tmdb, number, ep, lang):
    return next((e for e in season(tmdb, number, lang) if e.get("episode_number") == ep), {})


def last_watched(eps):
    """(season, episode), when: the one watched last; of a season marked in one go, its last"""
    key = max(eps, key=lambda k: (eps[k], k))
    return key, eps[key]


def next_episode(tmdb, eps, lang, today=None, seasons=season):
    """(season, TMDb's episode) after the one watched last, or None. An episode watched before that one counts as
    unwatched (a second time through the show), as Nuvio has it"""
    today = today or datetime.date.today().isoformat()
    (s, e), when = last_watched(eps)
    for number in range(s, s + MAX_SEASONS):
        found = seasons(tmdb, number, lang)
        if not found and number > s:
            return None
        for ep in found:
            n = ep.get("episode_number") or 0
            if (number, n) <= (s, e) or eps.get((number, n), "") >= when:
                continue
            aired = ep.get("air_date")
            return (number, ep) if aired and aired <= today else None
    return None


def entries(days):
    """what hub.continue_items lists, newest first: (when, "paused" | "next", the same shape Trakt's rows have)"""
    from modules import settings
    lang = settings.get_language()
    out = []
    for p in paused():
        if p["type"] == "movie":
            d = {"type": "movie", "movie": {"ids": {"tmdb": p["tmdb"]}, "title": p["title"]}}
        else:
            ep = episode(p["tmdb"], p["season"], p["episode"], lang)
            d = {"type": "episode", "show": {"ids": {"tmdb": p["tmdb"]}, "title": p["title"]},
                 "episode": {"season": p["season"], "number": p["episode"], "title": ep.get("name") or "",
                             "runtime": ep.get("runtime")}}
        out.append((p["paused_at"], "paused", dict(d, progress=p["progress"])))
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days * 86400))
    for tmdb, eps in watched().items():
        when = last_watched(eps)[1]
        if when >= since:
            out.append((when, "next", {"show": {"ids": {"tmdb": tmdb}, "title": ""}, "watched": eps}))
    return out


def button(tmdb, lang):
    """the show page's play button: ("resume", season, episode, title, runtime, progress), ("next", season, episode, title),
    ("done",) with nothing aired left, or None: never watched"""
    p = next((p for p in paused() if p["type"] == "episode" and p["tmdb"] == str(tmdb)), None)
    if p:
        ep = episode(tmdb, p["season"], p["episode"], lang)
        return ("resume", p["season"], p["episode"], ep.get("name") or "", ep.get("runtime"), p["progress"])
    eps = watched().get(str(tmdb))
    if not eps:
        return None
    nxt = next_episode(tmdb, eps, lang)
    return ("next", nxt[0], nxt[1]["episode_number"], nxt[1].get("name") or "") if nxt else ("done",)
