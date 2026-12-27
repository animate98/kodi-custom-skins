"""Keeps the skin's keymaps installed: an add-on from a repository can't place files in userdata/keymaps, so Timers.xml
runs this once per Kodi session (after a while idle: Kodi 22 RC's Python crashes when several scripts start together).

The same file in each of the four custom skins (Passe-partout's does one thing more at its end)."""
from __future__ import annotations

import xbmc
import xbmcaddon
import xbmcvfs

SKINS = "special://skin/keymaps/"
INSTALLED = "special://profile/keymaps/"
# the custom skins' keymaps. Only the active skin's stay: the others' OK routers open windows this skin doesn't have, and
# each skin puts its own back when it is active again
KEYMAPS = ("nocturne_ok.xml", "sixdegrees_home.xml", "daylight_ok.xml", "majan_ok.xml")


def log(text: str, level: int = xbmc.LOGINFO) -> None:
    xbmc.log(f"{xbmcaddon.Addon(xbmc.getSkinDir()).getAddonInfo('name')}: {text}", level)


def text_of(path: str) -> str:
    """the file's text; "" when it isn't there"""
    if not xbmcvfs.exists(path):
        return ""
    with xbmcvfs.File(path) as f:
        return f.read()


def remove_others(own: list[str]) -> bool:
    """True when one was there"""
    removed = [name for name in KEYMAPS if name not in own and xbmcvfs.exists(INSTALLED + name)]
    for name in removed:
        xbmcvfs.delete(INSTALLED + name)
        log(f"removed another skin's keymap {name}")
    return bool(removed)


def install(own: list[str]) -> bool:
    """True when one was new or different"""
    if not xbmcvfs.exists(INSTALLED):
        xbmcvfs.mkdirs(INSTALLED)
    changed = False
    for name in own:
        text = text_of(SKINS + name)
        if text == text_of(INSTALLED + name):
            continue
        with xbmcvfs.File(INSTALLED + name, "w") as f:
            f.write(text)
        log(f"installed keymap {name}")
        changed = True
    return changed


def main() -> None:
    own = [name for name in xbmcvfs.listdir(SKINS)[1] if name.endswith(".xml")]
    changed = [remove_others(own), install(own)]        # (both, whatever the first says)
    if any(changed):
        xbmc.executebuiltin("Action(reloadkeymaps)")


main()
