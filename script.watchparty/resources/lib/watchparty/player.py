"""Kodi's player, for follow.py; and opening a title in the add-on that finds its copies."""
import json
import time

import xbmc
import xbmcaddon
import xbmcgui

from . import titles

HOME = xbmcgui.Window(10000)
POV = "plugin.video.pov"
HELPER = "plugin.video.themoviedb.helper"


def rpc(method, **params):
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))).get("result")
    except ValueError:
        return None


def yes(condition):
    return xbmc.getCondVisibility(condition)


class Player:
    def __init__(self):
        self.p, self.file, self.ids = xbmc.Player(), None, None

    def now(self):
        try:
            if not self.p.isPlayingVideo() or yes("VideoPlayer.Content(livetv)"):
                self.file = self.ids = None
                return None
            pos = self.p.getTime() * 1000
            at = time.monotonic()
            return pos, yes("Player.Paused"), at, yes("Player.Caching") or yes("Player.Seeking")
        except RuntimeError:            # it stopped in between
            return None

    def playing(self):
        try:
            return self.p.getPlayingFile()
        except RuntimeError:
            return None

    def item(self):
        """what plays: {type, ids, season, episode, title}; None until Kodi knows"""
        try:
            file = self.p.getPlayingFile()
            if file == self.file and self.ids:
                return self.ids
            tag = self.p.getVideoInfoTag()
            season, episode = tag.getSeason(), tag.getEpisode()
            series = tag.getMediaType() == "episode" or (episode > 0 and season >= 0)
            ids = {tag.getIMDBNumber(), *(tag.getUniqueID(k) for k in ("tvshow.imdb", "imdb"))}
            tmdb = {tag.getUniqueID(k) for k in ("tvshow.tmdb", "tmdb")}
            title = (tag.getTVShowTitle() if series else tag.getTitle()) or ""
        except RuntimeError:
            return None
        if not any(ids) and not any(tmdb):
            try:                        # an item without ids: some add-ons tell them here
                told = json.loads(HOME.getProperty("script.trakt.ids") or "{}")
                ids, tmdb = {str(told.get("imdb") or "")}, {str(told.get("tmdb") or "")}
            except ValueError:
                pass
        ids = {i for i in ids if str(i).startswith("tt")} | {"tmdb:" + t for t in tmdb if t}
        if not ids and not title:
            return None
        self.file, self.ids = file, {"type": "series" if series else "movie", "ids": ids, "season": season if series else None,
                                     "episode": episode if series else None, "title": title}
        return self.ids

    def matches(self, media):
        """is this the room's title? None while Kodi doesn't know yet"""
        k = self.item()
        if not k:
            return None
        series = str(media.get("meta_type")).lower() != "movie" and media.get("episode") is not None
        if series != (k["type"] == "series"):
            return False
        if series and (k["season"], k["episode"]) != (media.get("season"), media.get("episode")):
            return False
        same = lambda a, b: "".join(filter(str.isalnum, a.lower())) == "".join(filter(str.isalnum, b.lower()))
        if media.get("meta_id") in k["ids"]:
            return True
        # other kinds of id (Kitsu, TMDb), or a file without any: the name has to do
        alike = bool(k["title"]) and same(k["title"], media.get("title") or "")
        return alike and (not k["ids"] or not str(media.get("meta_id")).startswith("tt"))

    def play(self, on):
        rpc("Player.PlayPause", playerid=1, play=on)

    def seek(self, ms):
        s, ms = divmod(max(0, int(ms)), 1000)
        rpc("Player.Seek", playerid=1, value={"time": {"hours": s // 3600, "minutes": s // 60 % 60, "seconds": s % 60, "milliseconds": ms}})


def opener(media):
    """the address that opens a title's copies: the user's own (settings), POV's, or TMDb Helper's"""
    addon = xbmcaddon.Addon()
    series = media.get("episode") is not None
    mine = addon.getSetting("open_episode" if series else "open_movie").strip()
    imdb = str(media.get("meta_id") or "")
    kind = "series" if series else "movie"
    if not mine:
        if yes(f"System.HasAddon({POV})"):
            mine = f"plugin://{POV}/?mode=play_media&mediatype=" + (
                "episode&tmdb_id={tmdb}&season={season}&episode={episode}" if series else "movie&tmdb_id={tmdb}")
        elif yes(f"System.HasAddon({HELPER})"):
            mine = f"plugin://{HELPER}/?info=play&tmdb_type=" + (
                "tv&tmdb_id={tmdb}&season={season}&episode={episode}" if series else "movie&tmdb_id={tmdb}")
        else:
            return ""
    tmdb = imdb[5:] if imdb.startswith("tmdb:") else titles.tmdb_of(kind, imdb) if "{tmdb}" in mine else ""
    if "{tmdb}" in mine and not tmdb:
        return ""
    from urllib.parse import quote_plus
    for k, v in (("tmdb", tmdb), ("imdb", imdb), ("season", media.get("season")), ("episode", media.get("episode")),
                 ("title", quote_plus(str(media.get("title") or "")))):
        mine = mine.replace("{%s}" % k, "" if v is None else str(v))
    return mine
