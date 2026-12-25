# Keeps the skin's keymap installed: an add-on from a repository can't place files in userdata/keymaps,
# so Timers.xml runs this once per Kodi session (after 90 s idle, when the POV lists have loaded; Kodi 22 RC's
# Python crashes when several scripts start together). Copies keymaps/*.xml to the profile when they differ.
import xbmc
import xbmcvfs

SRC = "special://skin/keymaps/"
DST = "special://profile/keymaps/"

# another skin's keymaps (Six Degrees Custom's Play-opens-info on Home): only the active skin's stay; that skin's
# own installer puts them back when it is active again
OTHERS = ("sixdegrees_home.xml", "daylight_ok.xml", "majan_ok.xml")

changed = False
for name in OTHERS:
    if xbmcvfs.exists(DST + name):
        xbmcvfs.delete(DST + name)
        changed = True
        xbmc.log(f"Nocturne Custom: removed another skin's keymap {name}", xbmc.LOGINFO)
_, files = xbmcvfs.listdir(SRC)
if not xbmcvfs.exists(DST):
    xbmcvfs.mkdirs(DST)
for name in files:
    if not name.endswith(".xml"):
        continue
    with xbmcvfs.File(SRC + name) as f:
        new = f.read()
    old = ""
    if xbmcvfs.exists(DST + name):
        with xbmcvfs.File(DST + name) as f:
            old = f.read()
    if new != old:
        with xbmcvfs.File(DST + name, "w") as f:
            f.write(new)
        changed = True
        xbmc.log(f"Nocturne Custom: installed keymap {name}", xbmc.LOGINFO)
if changed:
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
if xbmcvfs.exists(TMDBH):
    with xbmcvfs.File(TMDBH) as f:
        code = f.read()
    if OLD in code:
        with xbmcvfs.File(TMDBH, "w") as f:
            f.write(code.replace(OLD, NEW))
        xbmc.log("Passe-partout Custom: patched TMDb Helper's colour fade", xbmc.LOGINFO)
    elif NEW not in code:
        xbmc.log("Passe-partout Custom: TMDb Helper's colour fade changed upstream, not patched", xbmc.LOGWARNING)
