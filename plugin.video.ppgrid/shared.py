"""What the helper's modules share: Kodi's Home window, the log, TMDb's picture addresses, reading and ending lists.

Not for hub_rules.py, hub_build.py and fit.py: the skins' generators (tools/) use those too, without Kodi."""
from __future__ import annotations

import http.client
import json
import os
from typing import Any

import xbmc
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON_ID = "plugin.video.ppgrid"
PLUGIN = f"plugin://{ADDON_ID}/?"
NOOP = PLUGIN + "mode=noop"         # an item the skin handles itself
POV_PLUGIN = "plugin://plugin.video.pov/?"
DATA = xbmcvfs.translatePath(f"special://profile/addon_data/{ADDON_ID}/")
HOME = xbmcgui.Window(10000)
TMDB_IMAGES = "https://image.tmdb.org/t/p/"

NETWORK_ERRORS = (OSError, ValueError, http.client.HTTPException)      # no connection, a bad answer, one cut off

Item = tuple[str, xbmcgui.ListItem, bool]       # as xbmcplugin.addDirectoryItems takes them: path, item, is it a folder
Params = dict[str, str]                         # a plugin address's parameters


def log(text: str, level: int = xbmc.LOGWARNING) -> None:
    xbmc.log(f"Grid helper: {text}", level)


def log_error(what: str, error: BaseException, level: int = xbmc.LOGWARNING) -> None:
    log(f"{what} ({type(error).__name__}: {error})", level)


def tmdb_image(path: str | None, size: str) -> str:
    """the address of one of TMDb's pictures; "" when there is none"""
    return f"{TMDB_IMAGES}{size}{path}" if path else ""


def tmdb_id_of(li: xbmcgui.ListItem) -> str:
    return li.getUniqueID("tmdb") or li.getVideoInfoTag().getUniqueID("tmdb")


def read_json(path: str) -> Any:
    """what the file holds; None when it isn't there or can't be read"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        log_error(f"{os.path.basename(path)} not read", e)
        return None


def write_whole(path: str, text: str) -> None:
    """the file changes at once or not at all: Kodi may read it, or be switched off, meanwhile"""
    with open(path + ".new", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".new", path)


def end_list(handle: int, content: str = "") -> None:
    """the list is complete; never kept by Kodi (cacheToDisc), as what was watched changes"""
    if content:
        xbmcplugin.setContent(handle, content)
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
