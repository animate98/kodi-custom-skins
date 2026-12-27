from __future__ import annotations

# Loads Six Degrees Custom's fixes to POV (sd_pov_hooks.py, next to this file) into POV: one import at the top of
# POV's resources/lib/router.py, which doesn't depend on POV's version. The fixes wrap POV's functions by name while it
# runs; one a POV update no longer has is skipped and logged. An update replaces router.py, so the grid
# helper's service checks for the line every few seconds (service.py), the helper on every call (grid.py), and deploy.sh.
# The first time, it also undoes the line edits the skin's old scripts/pov_patch.py made (OLD_BACK_EDITS, OLD_UP_NEXT_EDITS), where present.
try:
    import xbmcvfs
    POV = xbmcvfs.translatePath("special://home/addons/plugin.video.pov/resources/lib/")
except ImportError:   # run by deploy.sh, outside Kodi
    POV = "/storage/.kodi/addons/plugin.video.pov/resources/lib/"
HOOK_MARK = "# sixdegrees: hooks"
# the old edits' marks
MARK = "# sixdegrees: back to the list"
MARK2 = "# sixdegrees: up next"
HOOK = (HOOK_MARK + " (added by plugin.video.ppgrid/pov_inject.py; the fixes are in its sd_pov_hooks.py)\n"
        "try:\n"
        "\timport sys, xbmcvfs\n"
        "\t_sd = xbmcvfs.translatePath('special://home/addons/plugin.video.ppgrid')\n"
        "\tif _sd not in sys.path: sys.path.append(_sd)\n"
        "\timport sd_pov_hooks\n"
        "except Exception: pass\n")

# the line edits of earlier versions (the original text, the edited text), undone where found
OLD_BACK_EDITS = {
    "modules/player.py": [
        ("\t\t\tif bookmark == 'cancel': return progress_media() if callable(progress_media) else None\n",
         "\t\t\tif bookmark == 'cancel': return (progress_media() if callable(progress_media) else None) or 'cancel'  %s\n" % MARK),
    ],
    "modules/sources.py": [
        ("\tdef display_results(self, results):\n",
         "\tdef display_results(self, results, focus=None):  %s\n" % MARK),
        ("\t\t\tresults=results,\n\t\t\tmeta=self.meta,\n",
         "\t\t\tresults=results,\n\t\t\tfocus=focus,\n\t\t\tmeta=self.meta,\n"),
        ("\t\t\treturn POVPlayer().run(link, item.get('name'), self.meta, progress_media)\n",
         "\t\t\tplayed = POVPlayer().run(link, item.get('name'), self.meta, progress_media)  %s\n"
         "\t\t\tif played == 'cancel' and source is not None and item in results:\n"
         "\t\t\t\treturn self.display_results(results, results.index(item))\n"
         "\t\t\treturn played\n" % MARK),
    ],
    "windows/sources.py": [
        ("\t\tself.prescrape = kwargs.get('prescrape')\n",
         "\t\tself.prescrape = kwargs.get('prescrape')\n\t\tself.focus = kwargs.get('focus')  %s\n" % MARK),
        ("\t\tself.win.addItems(self.item_list)\n\t\tself.setFocusId(self.window_id)\n",
         "\t\tself.win.addItems(self.item_list)\n"
         "\t\tif self.focus is not None:\n"
         "\t\t\tfor i in range(self.win.size()):\n"
         "\t\t\t\tif self.win.getListItem(i).getProperty('source') == str(self.focus + 1): self.win.selectItem(i); break\n"
         "\t\tself.setFocusId(self.window_id)\n"),
    ],
}

OLD_UP_NEXT_EDITS = {
    "indexers/segments.py": [
        ("\t\t\tif outro_start is not None:\n\t\t\t\tresult['credits'] = int(outro_start)\n",
         "\t\t\tif outro_start:  %s\n\t\t\t\tresult['credits'] = int(outro_start)\n" % MARK2),
        ("\t\t\t\tif outro_start is not None:\n\t\t\t\t\tresult['credits'] = int(outro_start / 1000)\n",
         "\t\t\t\tif outro_start:\n\t\t\t\t\tresult['credits'] = int(outro_start / 1000)\n"),
        ("if intro_start is not None and intro_end is not None:\n\t\t\t\tresult['intro'] = (int(intro_start), ",
         "if intro_start is not None and intro_end:\n\t\t\t\tresult['intro'] = (int(intro_start), "),
        ("if intro_start is not None and intro_end is not None:\n\t\t\t\t\tresult['intro'] = (int(intro_start / 1000), ",
         "if intro_start is not None and intro_end:\n\t\t\t\t\tresult['intro'] = (int(intro_start / 1000), "),
    ],
    "modules/player.py": [
        ("\tdef onPlayBackStopped(self):\n\t\tself.playback_event = None\n",
         "\tdef onPlayBackStopped(self):\n\t\tself.playback_event = None\n\t\tself.user_stopped = True  %s\n" % MARK2),
        ("\t\t\tif self.credits is not None and self.credits <= self.getTotalTime():\n",
         "\t\t\tif self.credits and self.getTotalTime() / 2 < self.credits <= self.getTotalTime():\n"),
        ("\t\t\twhile self.isPlayingVideo(): self.check_playback_events()\n",
         "\t\t\twhile self.isPlayingVideo(): self.check_playback_events()\n"
         "\t\t\tkodi_utils.sleep(300)\n"
         "\t\t\tif getattr(self, 'user_stopped', False) and not getattr(self, 'nextep_play', False):\n"
         "\t\t\t\tfrom modules.sources import Sources\n"
         "\t\t\t\tSources.nextep_params.clear()\n"
         "\t\t\t\tkodi_utils.clear_property('pov_total_autoplays')\n"),
    ],
    "modules/episode_tools.py": [
        ("\tSources.nextep_callback(nextep_params)\n",
         "\tif getattr(player, 'user_stopped', False): return  %s\n\tSources.nextep_callback(nextep_params)\n" % MARK2),
        ("\tif action == 'play': player.stop()\n",
         "\tif action == 'play':\n\t\tplayer.nextep_play = True\n\t\tplayer.stop()\n"),
        ("'ep_name': ep_data['title'], 'plot': ep_data['plot']\n",
         "'ep_name': ep_data['title'], 'plot': ep_data['plot'], 'ep_thumb': ep_data.get('thumb') or ''\n"),
    ],
    "windows/episodes.py": [
        ("\t\tself.setProperty('tikiskins.nextep_function', self.function)\n",
         "\t\tself.setProperty('tikiskins.nextep_function', self.function)\n"
         "\t\tself.setProperty('tikiskins.thumb', self.meta.get('ep_thumb') or self.fanart)  %s\n"
         "\t\tself.setProperty('tikiskins.ep_name', self.meta.get('ep_name') or '')\n"
         "\t\tself.setProperty('tikiskins.show', self.meta.get('title') or '')\n" % MARK2),
    ],
}


def undo(edits_by_file: dict[str, list[tuple[str, str]]]) -> list[str]:
    done = []
    for file, edits in edits_by_file.items():
        path = POV + file
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        new_text = text
        for original, edited in edits:
            new_text = new_text.replace(edited, original)
        if new_text != text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_text)
            done.append(file + " (old edit undone)")
    return done


def patch() -> list[str]:
    """[] when POV already loads the hooks (the usual case: one small read)"""
    path = POV + "router.py"
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return []
    if HOOK_MARK in text:
        return []
    done = undo(OLD_UP_NEXT_EDITS) + undo(OLD_BACK_EDITS)
    with open(path, "w", encoding="utf-8") as f:
        f.write(HOOK + text)
    return done + ["router.py (hooks loaded)"]


if __name__ == "__main__":
    print(patch())
