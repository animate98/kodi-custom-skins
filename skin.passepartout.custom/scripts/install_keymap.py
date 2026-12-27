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


# ---- TMDb Helper's paper colour fade --------------------------------------------------------------------------
# Its set_prop_colorgradient() steps with whole-number increments ((end - start) // 20): channels that differ by
# fewer than 20 don't move (or overshoot, rounding down below zero) and jump at the end. Replace the stepping with
# fractions of the way, rounded each step and eased, so the last step lands on the target. TMDb Helper's updates
# replace the file, so this re-applies each session; the change takes effect when its service next starts.
TMDBH = "special://home/addons/plugin.video.themoviedb.helper/resources/tmdbhelper/lib/monitor/images.py"
OLD = """        inc_r = (rgb_z[0] - rgb_a[0]) // steps
        inc_g = (rgb_z[1] - rgb_a[1]) // steps
        inc_b = (rgb_z[2] - rgb_a[2]) // steps

        val_r = rgb_a[0]
        val_g = rgb_a[1]
        val_b = rgb_a[2]

        for i in range(steps):
            if self.get_property(checkprop) != start_hex:
                return
            hex_value = self.rgb_to_hex(val_r, val_g, val_b)
            self.get_property(propname, set_property=hex_value)
            val_r = val_r + inc_r
            val_g = val_g + inc_g
            val_b = val_b + inc_b
            Monitor().waitForAbort(0.05)
"""
NEW = """        # skin.passepartout.custom: eased fractional steps (the original's // left channels unmoved, then jumping)
        import math
        for i in range(1, steps + 1):
            if self.get_property(checkprop) != start_hex:
                return
            t = (1 - math.cos(math.pi * i / steps)) / 2
            hex_value = self.rgb_to_hex(*[int(round(a + (z - a) * t)) for a, z in zip(rgb_a, rgb_z)])
            self.get_property(propname, set_property=hex_value)
            Monitor().waitForAbort(0.05)
"""


def patch_colour_fade() -> None:
    code = text_of(TMDBH)
    if OLD in code:
        with xbmcvfs.File(TMDBH, "w") as f:
            f.write(code.replace(OLD, NEW))
        log("patched TMDb Helper's colour fade")
    elif code and NEW not in code:
        log("TMDb Helper's colour fade changed upstream, not patched", xbmc.LOGWARNING)


main()
patch_colour_fade()
