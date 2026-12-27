"""Starts the grid helper (grid.py) once POV is there to run it.

POV updates itself while Kodi starts: for a moment Kodi doesn't know it ("Unknown addon id 'plugin.video.pov'"), and a
list asked for right then failed - with Home's lines loading one after another, the rest of Home stayed empty. So: wait
for POV, and when a run fails because POV went away under it, wait again and run it once more from the start. A run
that fails for good still marks its list as done (sd.loaded.<tag>), so the lines after it load.
"""
from __future__ import annotations

import os
import sys
from importlib.machinery import SourceFileLoader
from urllib.parse import parse_qsl

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

POV = "plugin.video.pov"
HERE = xbmcvfs.translatePath("special://home/addons/plugin.video.ppgrid/")
WAIT = 20   # seconds


def pov_ready() -> bool:
    return xbmc.getCondVisibility(f"System.AddonIsEnabled({POV})")


def wait_for_pov() -> bool:
    monitor, waited = xbmc.Monitor(), 0.0
    while not pov_ready() and waited < WAIT:
        if monitor.waitForAbort(0.25):
            return False
        waited += 0.25
    return pov_ready()


def about_pov(error: Exception) -> bool:
    """did it fail because POV was missing (or half there) for a moment?"""
    return not pov_ready() or POV in str(error) or isinstance(error, (ImportError, FileNotFoundError))


def forget_pov() -> None:
    """POV's modules loaded so far, and grid.py's own patches, go: the next run starts clean"""
    root = xbmcvfs.translatePath(f"special://home/addons/{POV}/")
    for name, mod in list(sys.modules.items()):
        if (getattr(mod, "__file__", None) or "").startswith(root) or name in ("hub", "series"):
            sys.modules.pop(name, None)


def add_libraries() -> None:
    """POV's libraries (script.module.*): Kodi lists them for this run only if POV was there when it started"""
    home = xbmcvfs.translatePath("special://home/addons/")
    for name in sorted(os.listdir(home)):
        lib = os.path.join(home, name, "lib")
        if name.startswith("script.module.") and os.path.isdir(lib) and lib not in sys.path:
            sys.path.append(lib)


def main() -> None:
    addon, path = getattr(xbmcaddon, "_sd_real", xbmcaddon.Addon), os.path.join(HERE, "grid.py")   # (grid.py patches it)
    code = SourceFileLoader("grid", path).get_code("grid")      # (compiled once, kept in __pycache__)
    for attempt in (1, 2, 3):
        wait_for_pov()
        xbmcaddon.Addon = addon
        try:
            exec(code, {"__name__": "__main__", "__file__": path})
            return
        except Exception as e:
            if attempt == 3 or not about_pov(e):
                fail()
                raise
            xbmc.log(f"Grid helper: POV wasn't there ({e}), trying again", xbmc.LOGWARNING)
            forget_pov()
            add_libraries()
            xbmc.sleep(1000)


def fail() -> None:
    """the skin goes on without this list: it counts as loaded, and as empty"""
    params = dict(parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    if params.get("tag"):
        stamp = params.get("stamp") or params.get("exclude") or params.get("tmdb_id") or "1"
        xbmcgui.Window(10000).setProperty(f"sd.loaded.{params['tag']}", stamp)
    if params.get("mode") == "mj_row":          # Majan Custom's rows start afresh when Home opens next (majan.py)
        xbmcgui.Window(10000).clearProperty("mj.busy")
        xbmcgui.Window(10000).clearProperty("mj.day")
    try:
        xbmcplugin.endOfDirectory(int(sys.argv[1]), succeeded=False)
    except (IndexError, ValueError) as e:       # (called without a list to fill)
        xbmc.log(f"Grid helper: no list to end ({e})", xbmc.LOGDEBUG)


if "mode=mj_pick" in sys.argv[2]:       # Majan's "Pick one for me": nothing of POV's
    import moments
    moments.pick(dict(parse_qsl(sys.argv[2][1:])).get("id", ""))
else:
    main()
