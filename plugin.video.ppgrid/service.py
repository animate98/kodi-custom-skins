"""Two quiet jobs, for as long as Kodi runs:
- Six Degrees Custom's fixes go back into POV after it updates itself (pov_inject.py), within a few seconds and before
  anything can be played: an update replaces POV's router.py. Checking is one small file read.
- Home's collections are kept in step with Xperience (hub_live.py): at startup, every 3 hours, and when the link changes.
"""
from __future__ import annotations

import time
from collections.abc import Callable

import xbmc

import hub
import hub_live
import pov_inject
from shared import log

SYNC_EVERY = 3 * 3600           # seconds
FIRST_SYNC_AFTER = 15           # looks: Home has loaded its lines by then
QUICK_LOOKS = 60                # the first ones, 2 s apart; after them every 10 s


class Monitor(xbmc.Monitor):
    changed = False

    def onSettingsChanged(self) -> None:
        self.changed = True


def attempt(job: Callable[[], None], problem: str) -> bool:
    """one of the jobs; whatever goes wrong in it must not end the service. (Only the kind of error is logged: its text can
    hold the user's link)"""
    try:
        job()
        return True
    except Exception as e:
        log(f"{problem} ({type(e).__name__})")
        return False


def put_fixes_back() -> None:
    for done in pov_inject.patch():
        log(f"POV {done}", xbmc.LOGINFO)


def sync() -> None:
    log(f"Xperience: {hub_live.sync()}", xbmc.LOGINFO)


def follow_new_link() -> None:
    hub.xp_check()
    sync()


def main() -> None:
    monitor, looks, synced, link = Monitor(), 0, 0.0, hub.xp_link()
    attempt(hub_live.start, "live collections not shown")
    while True:
        attempt(put_fixes_back, "POV's fixes not loaded")
        looks += 1
        if monitor.changed:                 # another link was pasted: Home follows it at once
            monitor.changed = False
            if hub.xp_link() != link:
                link = hub.xp_link()
                if attempt(follow_new_link, "new link not read"):
                    synced = time.time()
        if looks > FIRST_SYNC_AFTER and time.time() - synced > SYNC_EVERY and not xbmc.getCondVisibility("Player.HasVideo"):
            synced = time.time()
            attempt(sync, "Xperience not read")
        attempt(hub_live.reload, "skin not reloaded")
        if monitor.waitForAbort(2 if looks < QUICK_LOOKS else 10):
            break


main()
