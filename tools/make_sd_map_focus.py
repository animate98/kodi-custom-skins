#!/usr/bin/env python3
"""Six Degrees Custom's map: riding a line, the focused film is the one that stands out
(skin.sixdegrees.custom/1080i/Includes_Map.xml and Custom_1160_Map.xml, edited in place; it is safe to run again).

1. The focused stop gets the ink (white at night) frame the centre has at rest, on all four lines.
2. The centre film and the other three lines step back behind a veil in the ground's own colour. A veil, not a fade on
   the controls: a faded poster would let the line behind it show through. The rectangles of one line's veil never
   overlap, so everything dims evenly.
3. The side lines' focused film gets its title, year and running time under its card, as the top and bottom lines'
   already do; the line's name moves down to make room.
4. In turn, never over each other: riding a line, its name moves out of the way first, then the title fades in where it
   was (on the bottom line the card waits a moment too: the name rises past its corner). Leaving, the title goes at
   once and the name moves back. Only on the way in: from film to film along a line nothing waits.

Run from the repo root:  python3 tools/make_sd_map_focus.py   (then tools/make_sd_4k.py)
"""
from __future__ import annotations

import re
from pathlib import Path

XML = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i"
MAP = XML / "Includes_Map.xml"
WINDOW = XML / "Custom_1160_Map.xml"
START, END = "\t<!-- focus: tools/make_sd_map_focus.py -->\n", "\t<!-- /focus -->\n"
FRAME = "sd/frame_o4_118x173_2x.png"
STILL = "Skin.HasSetting(sixdegrees.reducemotion)"
NAME_MS = 260        # the line's name moving (sine in-out, so it is as smooth on the way back)
TITLE_DELAY = 200    # the title waits until the name has cleared it (the left line needs the longest: 84 % of its way)
CARD_DELAY = 200     # the bottom line's card: the name has risen past its corner
VEIL = 62        # % of ground over what steps back
NAME_DROP = {702: 86, 704: 62}   # the side lines' name, below the caption (the left one above the centre's title)

# what steps back while a line is ridden: x, y, width, height
VEILS = {
    701: [(795, 325, 330, 597), (0, 520, 795, 402), (1125, 345, 795, 577), (1030, 922, 890, 158)],    # up
    702: [(0, 205, 1125, 717), (1125, 835, 795, 87), (1030, 922, 890, 158)],                           # right
    703: [(0, 205, 1125, 600), (0, 805, 1030, 117), (1125, 345, 795, 285)],                            # down
    704: [(0, 205, 795, 305), (795, 205, 330, 717), (464, 822, 331, 100), (1125, 345, 795, 577),       # left
          (1030, 922, 890, 158)],
}
# the caption under each of a side line's four places: left, width, align (towards the side with room)
CAPTIONS = {
    702: (612, 592, [(1143, 712, "left"), (1283, 572, "left"), (1424, 432, "left"), (1144, 560, "right")]),
    704: (614, 736, [(70, 636, "right"), (70, 494, "right"), (282, 500, "left"), (140, 560, "left")]),
}


def veil() -> str:
    out = ['\t<include name="Map_FocusVeil">\n']
    for button, rects in VEILS.items():
        out.append(f'''\t\t<control type="group">
\t\t\t<visible>Control.HasFocus({button})</visible>
\t\t\t<animation type="Conditional" condition="true"><effect type="fade" start="{VEIL}" end="{VEIL}" time="0"/></animation>
\t\t\t<animation type="Visible" condition="!{STILL}"><effect type="fade" start="0" end="100" time="200"/></animation>
\t\t\t<animation type="Hidden" condition="!{STILL}"><effect type="fade" start="100" end="0" time="200"/></animation>
''')
        for x, y, w, h in rects:
            out.append(f'\t\t\t<control type="image"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height>'
                       '<texture colordiffuse="$VAR[C_ground]">common/white.png</texture></control>\n')
        out.append("\t\t</control>\n")
    return "".join(out) + "\t</include>\n"


def caption() -> str:
    out = ['\t<include name="Map_FocusCaption">\n']
    for button, (box, top, places) in CAPTIONS.items():
        item = f"Container({box}).ListItem"
        hours = f"Integer.IsGreater({item}.Duration(h),0)"
        for n, (x, w, align) in enumerate(places):
            def label(y: int, h: int, font: str, color: str, text: str, visible: str = "") -> str:
                return (f'\t\t\t<control type="label"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height>'
                        f'<font>{font}</font><textcolor>$VAR[{color}]</textcolor><align>{align}</align>'
                        f'<aligny>center</aligny><label>{text}</label>{visible}</control>\n')
            out.append(f'''\t\t<control type="group">
\t\t\t<visible>Control.HasFocus({button}) + Container({box}).Position({n})</visible>
\t\t\t<animation type="Visible" condition="!{STILL}"><effect type="fade" start="0" end="100" time="200"/></animation>
''')
            out.append(wait(button, TITLE_DELAY, 160))
            out.append(label(top, 40, "xb_30", "C_ink", f"$INFO[{item}.Title]"))
            out.append(label(top + 38, 30, "reg_21", "C_ink2",
                             f"$INFO[{item}.Year]$INFO[{item}.Duration(h), · , h ]$INFO[{item}.Duration(mm)]",
                             f"<visible>{hours}</visible>"))
            out.append(label(top + 38, 30, "reg_21", "C_ink2", f"$INFO[{item}.Year]$INFO[{item}.Duration(m), · , min]",
                             f"<visible>!{hours}</visible>"))
            out.append("\t\t</control>\n")
    return "".join(out) + "\t</include>\n"


def wait(button: int, delay: int, time: int) -> str:
    """a fade that runs once, when the line gets focus (not again from film to film)"""
    return (f'\t\t\t<!-- in turn --><animation type="Conditional" condition="Control.HasFocus({button}) + !{STILL}" '
            f'reversible="false"><effect type="fade" start="0" end="100" delay="{delay}" time="{time}"/></animation>\n')


def in_turn(s: str) -> str:
    s = re.sub(r"\t\t\t<!-- in turn -->[^\n]*\n", "", s)
    s, n = re.subn(r'(Control\.HasFocus\(70[1-4]\)" reversible="true"><effect type="slide" start="0,0" end="0,-?\d+" time=")'
                   r'[1-9]\d*(" tween="sine" easing="inout")', r"\g<1>%d\2" % NAME_MS, s)
    assert n == 4, n
    for side, button in (("up", 701), ("down", 703)):
        for i in range(3):
            shown = f"\t\t\t<visible>$EXP[Map_SF_{side}{i}]</visible>\n"
            group = '\t\t<control type="group">\n' + shown
            a = s.index(f"<description>{side} station {i}</description>")
            card = s.index(group, a) + len(group)
            title = s.index(group, card) + len(group)     # the station's second focused group: title, year, time
            s = s[:title] + wait(button, TITLE_DELAY, 160) + s[title:]
            if side == "down":
                s = s[:card] + wait(button, CARD_DELAY, 160) + s[card:]
    return s


def frames(s: str) -> str:
    # top and bottom lines: the card is only drawn while focused, so its frame is simply ink
    s = re.sub(r'(<description>(up|down) station \d</description>.*?colordiffuse="\$VAR\[)C_l_(?:dir|yg)(\]">%s)'
               % re.escape(FRAME), r"\1C_ink\3", s, flags=re.S)
    # side lines: an ink frame over the card's own, inside the group that grows with focus
    for side, button in (("right", 702), ("left", 704)):
        for n in range(4):
            a = s.index(f"<description>{side} station {n}</description>")
            focus = f"$EXP[Map_SF_{side}{n}]"
            tail = s.index("</control>", s.index(f'colordiffuse="$VAR[C_hair_strong]">{FRAME}', a)) + len("</control>\n")
            x, y = re.findall(r"<left>(\d+)</left><top>(\d+)</top><width>118</width><height>173</height>", s[a:tail])[-1]
            new = (f'\t\t<control type="image"><!-- focus frame --><left>{x}</left><top>{y}</top><width>118</width>'
                   f'<height>173</height><texture colordiffuse="$VAR[C_ink]">{FRAME}</texture>'
                   f"<visible>{focus}</visible></control>\n")
            if not s[tail:].startswith("\t\t<control type=\"image\"><!-- focus frame -->"):
                s = s[:tail] + new + s[tail:]
    return s


def main() -> None:
    s = MAP.read_text()
    if START in s:
        s = s[:s.index(START)] + s[s.index(END) + len(END):]
    s = in_turn(s)
    at = s.index('\t<include name="Map_NextStop">')
    s = s[:at] + START + veil() + caption() + END + s[at:]
    s = frames(s)
    for button, drop in NAME_DROP.items():
        s, n = re.subn(r'(Control\.HasFocus\(%d\)" reversible="true"><effect type="slide" start="0,0" end="0,)\d+"' % button,
                       r'\g<1>%d"' % drop, s)
        assert n == 2, n
    s = s.replace("the left line's original drop (28 px), on both side lines",
                  "drops below the focused film's title, on both side lines")
    MAP.write_text(s)

    w = WINDOW.read_text()
    if "Map_FocusVeil" not in w:
        centre = "\t\t<include>Map_Centre</include>\n"
        assert centre in w
        w = w.replace(centre, centre + "\t\t<include>Map_FocusVeil</include>\n\t\t<include>Map_FocusCaption</include>\n")
        WINDOW.write_text(w)
    print("the map's focused film stands out")


if __name__ == "__main__":
    main()
