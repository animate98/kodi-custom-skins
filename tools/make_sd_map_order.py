#!/usr/bin/env python3
"""Six Degrees Custom's map: the four lines show in order - up, right, down, left - an empty line skipped
(skin.sixdegrees.custom/1080i/Includes_Map.xml, edited in place; it is safe to run again).

The lines load one after another (each waits for sd.loaded of the one before, Map_Path*), but now that a line loads in
a tenth of a second they arrived close together and showed as each came in, in no clear order. Now a line shows only
once every line before it has loaded (Map_LineOn_*: Map_Done_* of the earlier lines): never before them, with its own
animation as before, and an empty or missing line doesn't hold the next one back.

Run from the repo root:  python3 tools/make_sd_map_order.py   (then tools/make_sd_4k.py)
"""
from __future__ import annotations

import re
from pathlib import Path

MAP = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i/Includes_Map.xml"
ORDER = ["up", "right", "down", "left"]
MARK = "<!-- order: tools/make_sd_map_order.py -->"


def done(k: str) -> str:
    return f"String.IsEqual(Window(Home).Property(sd.loaded.{k}),Window(Home).Property(sixdegrees.c.tmdb))"


def main() -> None:
    s = MAP.read_text()
    if MARK in s:
        print("the map's lines are already in order")
        return
    exprs = "".join(f'\t<expression name="Map_Done_{k}">{done(k)}</expression>\n' for k in ORDER)
    for i, k in enumerate(ORDER):
        old = re.search(r'(<expression name="Map_LineOn_%s">)(.*?)(</expression>)' % k, s)
        extra = "".join(f" + $EXP[Map_Done_{b}]" for b in ORDER[:i])
        s = s[:old.start()] + old.group(1) + old.group(2) + extra + old.group(3) + s[old.end():]
    first = s.index('\t<expression name="Map_LineOn_up">')
    s = s[:first] + f"\t{MARK}\n" + exprs + s[first:]
    MAP.write_text(s)
    print("the map's lines in order")


if __name__ == "__main__":
    main()
