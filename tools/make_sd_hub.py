#!/usr/bin/env python3
"""Six Degrees Custom's Home tab: the user's collections (a Nuvio / Xperience "collections" export) as lines.

    Home · Movies · Series
    ●  Streaming                                  the active collection: its folders as landscape tiles
    ┃   [NETFLIX][PRIME][DISNEY+][HBO MAX][APPLE TV+] ...
    ┃   Netflix                                   ┌──────────────┐
    ┃   Movies · Series · Top 10 · Latest ...     │ hero + logo  │   (the folder in focus)
    ○  Recently Watched Movies                   └──────────────┘
    ○  Recently Watched Series

Inputs (tools/data/, made from the export without the add-on's id): xperience_collections.json (collections ->
folders -> catalogs + the CDN art; the focus GIFs are left out: Kodi showed them blank,
and decoded they are ~190 MB each) and xperience_catalog_names.json (the catalogs' generic names, for the tabs).
Outputs:
  plugin.video.ppgrid/resources/hub.json            the folders' keys and tabs [type, catalogId, label], for the helper
  skin.sixdegrees.custom/1080i/Includes_HomeHub.xml Home_HomePage (the lines), Hub_* variables, the grid's tab row
The tiles are static: they show at once, without a plugin call. OK on a tile opens the grid (Custom_1158) with the
folder's catalogs as tabs; each tab is one sd_cat route of the helper (TMDb / Trakt when hub_rules.native() maps it,
else the user's Xperience add-on). The ten "recently watched" folders are personal: their title, art and tab names
come from the helper's sd_hub route (once a session, after the Movies line has loaded: one Python at a time).

The building itself is plugin.video.ppgrid/hub_build.py: with the user's own link, the box builds this file again from
their Xperience layout (hub_live.py); this one is what Home shows without a link.

Run from the repo root:  python3 tools/make_sd_hub.py   (then make_sd_home.py, make_sd_grid.py, make_sd_4k.py, and
last  python3 tools/make_sd_hub.py fixes  -> resources/hub_fix.json: what the 4K pass did, for the box)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugin.video.ppgrid"))
import hub_build  # noqa: E402
from hub_build import COLOURS, build, tab_labels  # noqa: E402
from hub_rules import native  # noqa: E402

DATA = ROOT / "tools/data"
SKIN = ROOT / "skin.sixdegrees.custom/1080i"
OUT_JSON = ROOT / "plugin.video.ppgrid/resources/hub.json"
def load() -> list[dict[str, Any]]:
    cols = json.loads((DATA / "xperience_collections.json").read_text())
    names = json.loads((DATA / "xperience_catalog_names.json").read_text())
    for ci, c in enumerate(cols):
        c["colour"] = COLOURS[ci % len(COLOURS)]
        for fi, f in enumerate(c["folders"]):
            f["key"] = f"c{ci}f{fi}"
            f["personal"] = any(cat.startswith("recs_recent") for _t, cat in f["catalogs"])
            f["tabs"] = tab_labels(f, names)
    return cols


TIMERS = SKIN / "Timers.xml"
BEGIN, END = "\t<!-- BEGIN make_sd_hub.py -->\n", "\t<!-- END make_sd_hub.py -->\n"
TIMER = """\t<!-- Home's Continue Watching (tools/make_sd_hub.py): reload it once playback ends -->
\t<timer>
\t\t<name>sd_cw_refresh</name>
\t\t<start reset="true">Player.HasMedia</start>
\t\t<stop>!Player.HasMedia</stop>
\t\t<onstop>SetProperty(sd.cw.stamp,$INFO[System.Time(hh:mm:ss)],home)</onstop>
\t</timer>
\t<!-- Home opens on its Home tab (Startup.xml) before Continue Watching has loaded, so on its first row with titles;
\t     once Continue Watching arrives - and nothing's been pressed - Home starts there instead. Once a session. -->
\t<timer>
\t\t<name>sd_cw_first</name>
\t\t<start reset="true">Window.IsActive(home) + String.IsEqual(Window(Home).Property(sixdegrees.section),home) + String.IsEmpty(Window(Home).Property(sd.cw.firstdone)) + Integer.IsGreater(Container(9940).NumItems,0) + Control.HasFocus(9941) + Integer.IsEqual(Container(9941).CurrentItem,1) + System.IdleTime(1)</start>
\t\t<onstart>SetProperty(sd.cw.firstdone,1,home)</onstart>
\t\t<onstart>SetProperty(sd.hline.hub,0,home)</onstart>
\t\t<onstart>SetFocus(9940)</onstart>
\t\t<stop>!String.IsEmpty(Window(Home).Property(sd.cw.firstdone))</stop>
\t</timer>
\t<!-- Home's play cover (PovCover): gone once it plays, or once POV has shown no window for ~3 s (backed out / gave up);
\t     ~1 s once one of POV's windows has been up (sd.playcover.seen): its windows follow each other with no gap -->
\t<timer>
\t\t<name>sd_playcover_seen</name>
\t\t<start>!String.IsEmpty(Window(Home).Property(sd.playcover)) + String.IsEmpty(Window(Home).Property(sd.playcover.seen)) + [Window.IsVisible(progress_media.xml) | Window.IsVisible(sources_results.xml)]</start>
\t\t<onstart>SetProperty(sd.playcover.seen,1,home)</onstart>
\t\t<stop>!String.IsEmpty(Window(Home).Property(sd.playcover.seen))</stop>
\t</timer>
\t<timer>
\t\t<name>sd_playcover</name>
\t\t<start reset="true">!String.IsEmpty(Window(Home).Property(sd.playcover)) + [Player.HasMedia | ![Window.IsVisible(progress_media.xml) | Window.IsVisible(sources_results.xml)]]</start>
\t\t<stop>String.IsEmpty(Window(Home).Property(sd.playcover)) | Player.HasMedia | Window.IsVisible(progress_media.xml) | Window.IsVisible(sources_results.xml) | Integer.IsGreater(Skin.TimerElapsedSecs(sd_playcover),2) | [!String.IsEmpty(Window(Home).Property(sd.playcover.seen)) + Integer.IsGreater(Skin.TimerElapsedSecs(sd_playcover),0)]</stop>
\t\t<onstop condition="Player.HasMedia | Integer.IsGreater(Skin.TimerElapsedSecs(sd_playcover),2) | [!String.IsEmpty(Window(Home).Property(sd.playcover.seen)) + Integer.IsGreater(Skin.TimerElapsedSecs(sd_playcover),0)]">ClearProperty(sd.playcover,home)</onstop>
\t\t<onstop condition="Player.HasMedia | Integer.IsGreater(Skin.TimerElapsedSecs(sd_playcover),2) | [!String.IsEmpty(Window(Home).Property(sd.playcover.seen)) + Integer.IsGreater(Skin.TimerElapsedSecs(sd_playcover),0)]">ClearProperty(sd.playcover.seen,home)</onstop>
\t</timer>
"""


def art(cols: list[dict[str, Any]]) -> dict[str, Any]:
    """where Xperience keeps the art behind a cover: its own kind.name -> hero, logo; and each kind's usual two"""
    from collections import Counter
    cut = re.compile(r"/covers/([^/]+)/([a-z_]+)\.([A-Za-z0-9_-]+)\.")
    known, usual = {}, {}
    for c in cols:
        for f in c["folders"]:
            m = cut.search(f.get("coverImageUrl") or "")
            if not m:
                continue
            hero, logo = f.get("heroBackdropUrl") or "", f.get("titleLogoUrl") or ""
            known[f"{m.group(2)}.{m.group(3)}"] = [hero, logo]
            u = usual.setdefault(m.group(2), (Counter(), Counter()))
            for n, v in enumerate((hero, logo)):
                h = cut.search(v)
                if h:
                    u[n][h.group(1)] += 1
    return {"known": known, "usual": {k: [(c.most_common(1) or [("", 0)])[0][0] for c in v] for k, v in usual.items()}}


def fixes() -> None:
    """the 4K pass's changes to Includes_HomeHub.xml, line by line (see hub_build.fixed)"""
    a, b = build(load()).split("\n"), (SKIN / "Includes_HomeHub.xml").read_text().split("\n")
    assert len(a) == len(b), "the 4K pass changed the number of lines"
    out, focused = {"f": {}, "n": {}}, False
    for x, y in zip(a, b):
        if "<focusedlayout" in x and "<focusedlayout width=\"1\"" not in x:
            focused = True
        if x != y:
            d = out["f" if focused else "n"]
            assert d.setdefault(x, y) == y, x
        if "</focusedlayout>" in x:
            focused = False
    assert hub_build.fixed("\n".join(a), out) == "\n".join(b)
    (OUT_JSON.parent / "hub_fix.json").write_text(json.dumps(out, indent=1))
    print("wrote hub_fix.json:", len(out["f"]) + len(out["n"]), "lines")


def main() -> None:
    if sys.argv[1:] == ["fixes"]:
        return fixes()
    cols = load()
    OUT_JSON.parent.mkdir(exist_ok=True)
    OUT_JSON.write_text(json.dumps({"art": art(cols), "collections": [{"title": c["title"], "folders": [
        {"key": f["key"], "title": f["title"], "personal": f["personal"], "tabs": f["tabs"]} for f in c["folders"]]}
        for c in cols]}, indent=1, ensure_ascii=False))
    (SKIN / "Includes_HomeHub.xml").write_text(build(cols))
    import sd_pill
    sd_pill.write()
    t = TIMERS.read_text()
    if BEGIN in t:
        t = t[:t.index(BEGIN)] + t[t.index(END) + len(END):]
    TIMERS.write_text(t.replace("</timers>", BEGIN + TIMER + END + "</timers>"))
    native_n = sum(1 for c in cols for f in c["folders"] for t, cat, _l in f["tabs"] if native(t, cat))
    total = sum(len(f["tabs"]) for c in cols for f in c["folders"])
    print(f"wrote hub.json and Includes_HomeHub.xml: {len(cols)} collections, "
          f"{sum(len(c['folders']) for c in cols)} folders, {total} catalogs ({native_n} native, {total - native_n} Xperience)")


if __name__ == "__main__":
    main()
