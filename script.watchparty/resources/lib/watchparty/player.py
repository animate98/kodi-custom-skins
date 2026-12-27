"""Kodi's player, for follow.py; and opening a title in the add-on that finds its copies."""
from __future__ import annotations

import json
import time
from typing import Any
from urllib.parse import quote_plus

import xbmc
import xbmcaddon
import xbmcgui

from . import titles

HOME = xbmcgui.Window(10000)
POV = "plugin.video.pov"
HELPER = "plugin.video.themoviedb.helper"
EPISODE, FILM = "tmdb_id={tmdb}&season={season}&episode={episode}", "tmdb_id={tmdb}"


def rpc(method: str, **params: Any) -> Any:
    answer = xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
    return json.loads(answer).get("result")


def yes(condition: str) -> bool:
    return xbmc.getCondVisibility(condition)


def told_ids() -> tuple[set[str], set[str]]:
    """an item without ids: some add-ons tell them here ({imdb}, {tmdb})"""
    try:
        told = json.loads(HOME.getProperty("script.trakt.ids") or "{}")
    except ValueError:
        told = {}
    return {str(told.get("imdb") or "")}, {str(told.get("tmdb") or "")}


def same_name(a: str, b: str) -> bool:
    """the same but for spaces, punctuation and capitals"""
    return "".join(filter(str.isalnum, a.lower())) == "".join(filter(str.isalnum, b.lower()))


class Player:
    def __init__(self) -> None:
        self.kodi, self.file, self.known = xbmc.Player(), None, None

    def now(self) -> tuple[float, bool, float, bool] | None:
        try:
            if not self.kodi.isPlayingVideo() or yes("VideoPlayer.Content(livetv)"):
                self.file = self.known = None
                return None
            pos = self.kodi.getTime() * 1000
            at = time.monotonic()
            return pos, yes("Player.Paused"), at, yes("Player.Caching") or yes("Player.Seeking")
        except RuntimeError:            # it stopped in between
            return None

    def playing(self) -> str | None:
        try:
            return self.kodi.getPlayingFile()
        except RuntimeError:
            return None

    def item(self) -> dict[str, Any] | None:
        """what plays: {type, ids, season, episode, title}; None until Kodi knows"""
        try:
            file = self.kodi.getPlayingFile()
            if file == self.file and self.known:
                return self.known
            tag = self.kodi.getVideoInfoTag()
            season, episode = tag.getSeason(), tag.getEpisode()
            series = tag.getMediaType() == "episode" or (episode > 0 and season >= 0)
            ids = {tag.getIMDBNumber(), *(tag.getUniqueID(k) for k in ("tvshow.imdb", "imdb"))}
            tmdb = {tag.getUniqueID(k) for k in ("tvshow.tmdb", "tmdb")}
            title = (tag.getTVShowTitle() if series else tag.getTitle()) or ""
        except RuntimeError:
            return None
        if not any(ids) and not any(tmdb):
            ids, tmdb = told_ids()
        ids = {i for i in ids if str(i).startswith("tt")} | {"tmdb:" + t for t in tmdb if t}
        if not ids and not title:
            return None
        self.file = file
        self.known = {"type": "series" if series else "movie", "ids": ids, "season": season if series else None,
                      "episode": episode if series else None, "title": title}
        return self.known

    def matches(self, media: dict[str, Any]) -> bool | None:
        """is this the room's title? None while Kodi doesn't know yet"""
        item = self.item()
        if not item:
            return None
        series = str(media.get("meta_type")).lower() != "movie" and media.get("episode") is not None
        if series != (item["type"] == "series"):
            return False
        if series and (item["season"], item["episode"]) != (media.get("season"), media.get("episode")):
            return False
        if media.get("meta_id") in item["ids"]:
            return True
        # other kinds of id (Kitsu, TMDb), or a file without any: the name has to do
        alike = bool(item["title"]) and same_name(item["title"], media.get("title") or "")
        return alike and (not item["ids"] or not str(media.get("meta_id")).startswith("tt"))

    def play(self, on: bool) -> None:
        rpc("Player.PlayPause", playerid=1, play=on)

    def seek(self, ms: float) -> None:
        seconds, ms = divmod(max(0, int(ms)), 1000)
        rpc("Player.Seek", playerid=1, value={"time": {"hours": seconds // 3600, "minutes": seconds // 60 % 60,
                                                       "seconds": seconds % 60, "milliseconds": ms}})


def default_opener(series: bool) -> str:
    if yes(f"System.HasAddon({POV})"):
        return f"plugin://{POV}/?mode=play_media&mediatype=" + (f"episode&{EPISODE}" if series else f"movie&{FILM}")
    if yes(f"System.HasAddon({HELPER})"):
        return f"plugin://{HELPER}/?info=play&tmdb_type=" + (f"tv&{EPISODE}" if series else f"movie&{FILM}")
    return ""


def opener(media: dict[str, Any]) -> str:
    """the address that opens a title's copies: the user's own (settings), POV's, or TMDb Helper's; "" for none"""
    series = media.get("episode") is not None
    address = xbmcaddon.Addon().getSetting("open_episode" if series else "open_movie").strip() or default_opener(series)
    imdb, tmdb = str(media.get("meta_id") or ""), ""
    if imdb.startswith("tmdb:"):
        tmdb = imdb[len("tmdb:"):]
    elif "{tmdb}" in address:
        tmdb = titles.tmdb_of("series" if series else "movie", imdb)
    if "{tmdb}" in address and not tmdb:
        return ""
    for name, value in (("tmdb", tmdb), ("imdb", imdb), ("season", media.get("season")), ("episode", media.get("episode")),
                        ("title", quote_plus(str(media.get("title") or "")))):
        address = address.replace(f"{{{name}}}", "" if value is None else str(value))
    return address
