#!/usr/bin/env python3
"""Six Degrees Custom's route bar (the map's journey, top left): skin.sixdegrees.custom/1080i/Includes_Route.xml.

    Start  ··· ─○─────────○─────────○───── ( ◉ current )
                5th        6th       7th

Start (a pill) is pinned left. Three slots for earlier stations sit 260 px apart (names above their dots); the
current station follows 145 px after the last one as a pill (ring in its line's colour, white centre, name inline).
Each station's dot and the line into it take the colour of the line ridden to it.

Up from the top line selects the current station (outlined pill; OK returns to the centre, history unchanged).
Left from it selects the previous station: the pill moves there (centred on its slot, kept 80 px from the
neighbouring dots, cut with "…" beyond) and the current station becomes a dot one slot further on. Left / Right
move the selection; the window of three only scrolls one stop when the selection passes its edge (like the side
lines). "···" replaces the line after Start when older stations are hidden, and before the current station when
the stations just before it are hidden. OK on an earlier station starts a fresh journey from it (the stations
after it are dropped); Start (selected: brighter, white text, ink outline) goes home. Right from the current station
goes to Options.

State: Window(Home) properties sd.rsel (the selected earlier station: 1 = r1, the previous one) and sd.rwin (the
newest station in the window). One invisible button (7300) takes the keys; Start is button 7301. Kodi evaluates
an action list's conditions before running it, so each key's actions are written per value (no arithmetic).

Run from the repo root:  python3 tools/make_sd_route.py
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i/Includes_Route.xml"
F = ["dbid", "title", "year", "poster", "dir", "genre", "tmdb", "file", "col"]
LY = 88                        # the line's centre: level with Options, Index and the clock (their centre, y 88)
D = [None, 251, 512, 772, 1032]  # slot dots (D4: the current station while selecting)
REGION = {1: (216, 420), 2: (343, 680), 3: (604, 940)}   # where a selected slot's pill may sit (80 px clear)
START = (69, 136)
GAP_CUR = 145                  # last earlier dot -> current station's pill
CUR_MAX_RIGHT = 1420           # Options starts at 1452
COLS = {"dir": "l_dir", "lead": "l_lead", "co": "l_co", "yg": "l_yg"}


def P(k: str, f: str) -> str:
    return f"Window(Home).Property(sixdegrees.{k}.{f})"


def ex(k: int) -> str:
    return f"!String.IsEmpty({P(f'r{k}', 'tmdb')})"


def mcond(m: int) -> str:
    if m == 3:
        return ex(3)
    if m == 0:
        return f"!{ex(1)}"
    return f"{ex(m)} + !{ex(m + 1)}"


BAR = "[Control.HasFocus(7300) | Control.HasFocus(7301)]"
SEL = "Window(Home).Property(sd.rsel)"
WIN = "Window(Home).Property(sd.rwin)"


def weff(w: int) -> str:
    """the window's newest station is r<w> (at rest: always the newest, r1)"""
    if w == 1:
        return f"[String.IsEqual({WIN},1) | String.IsEmpty({WIN}) | !{BAR}]"
    return f"[String.IsEqual({WIN},{w}) + {BAR}]"


def slot_is(i: int, k: int) -> str:
    """slot i shows r<k>: slot 1 is the oldest shown, r<w+m-1>"""
    parts = []
    for m in (1, 2, 3):
        if i > m:
            continue
        w = k - m + i
        if w < 1 or (m < 3 and w != 1):
            continue
        parts.append(f"[{mcond(m)} + {weff(w)}]" if m == 3 else f"[{mcond(m)}]")
    return " | ".join(parts) if parts else "false"


def col_values(prop_of: Callable, exp_of: Callable) -> str:
    out = []
    for k in range(1, 9):
        for key, c in COLS.items():
            out.append(f'\t\t<value condition="$EXP[{exp_of(k)}] + String.IsEqual({prop_of(k)},{key})">$VAR[C_{c}]</value>')
    out.append("\t\t<value>$VAR[C_l_route]</value>")
    return "\n".join(out)


def jump(n: int) -> list[str]:
    a = [f"SetProperty(sixdegrees.c.{f},$ESCINFO[{P(f'r{n}', f)}],home)" for f in F]
    for j in range(1, 9):
        for f in F:
            a.append(f"SetProperty(sixdegrees.r{j}.{f},$ESCINFO[{P(f'r{j + n}', f)}],home)" if j + n <= 8
                     else f"ClearProperty(sixdegrees.r{j}.{f},home)")
    a += ["SetProperty(sd.rwin,1,home)", "SetProperty(sixdegrees.flip,$VAR[Map_FlipNext],home)",
          "SetProperty(sixdegrees.from,back,home)", "SetFocus(700)"]
    return a


def includes() -> tuple[list[str], list[str]]:
    exps, varz = [], []
    for i in (1, 2, 3):
        for k in range(1, 9):
            exps.append(f'\t<expression name="Route_S{i}_is{k}">{slot_is(i, k)}</expression>')
        exps.append(f'\t<expression name="Route_S{i}_sel">Control.HasFocus(7300) + ['
                    + " | ".join(f"[$EXP[Route_S{i}_is{k}] + String.IsEqual({SEL},{k})]" for k in range(1, 9)) + "]</expression>")
        varz.append(f'\t<variable name="Route_S{i}_title">\n'
                    + "\n".join(f'\t\t<value condition="$EXP[Route_S{i}_is{k}]">$INFO[{P(f"r{k}", "title")}]</value>' for k in range(1, 9))
                    + "\n\t</variable>")
        varz.append(f'\t<variable name="Route_S{i}_col">\n' + col_values(lambda k: P(f"r{k}", "col"), lambda k: f"Route_S{i}_is{k}") + "\n\t</variable>")
    # the pill's centre dot: white by day, the night ink (light grey, not pure white) at night
    varz.append('\t<variable name="Route_Centre"><value condition="Skin.HasSetting(sd.night)">$VAR[C_ink]</value><value>$VAR[C_card]</value></variable>')
    varz.append('\t<variable name="Route_Cur_col">\n'
                + "\n".join(f'\t\t<value condition="String.IsEqual({P("c", "col")},{key})">$VAR[C_{c}]</value>' for key, c in COLS.items())
                + "\n\t\t<value>$VAR[C_l_route]</value>\n\t</variable>")
    exps.append(f'\t<expression name="Route_OlderHidden">{ex(3)} + [' + " | ".join(f"[{weff(w)} + {ex(w + 3)}]" for w in range(1, 6)) + "]</expression>")
    exps.append(f'\t<expression name="Route_NewerHidden">{ex(3)} + !{weff(1)}</expression>')
    return exps, varz


def line(x1: int, x2: int, col: str, vis: str) -> str:
    return (f'\t\t<control type="image"><left>{x1}</left><top>{LY - 4}</top><width>{x2 - x1}</width><height>8</height>'
            f'<texture colordiffuse="{col}">common/white.png</texture><visible>{vis}</visible></control>')


def dot(x: int, col: str, vis: str) -> str:
    return (f'\t\t<control type="group"><visible>{vis}</visible>'
            f'<control type="image"><left>{x - 16}</left><top>{LY - 16}</top><width>32</width><height>32</height><texture colordiffuse="$VAR[C_card]">sd/disc_26.png</texture></control>'
            f'<control type="image"><left>{x - 16}</left><top>{LY - 16}</top><width>32</width><height>32</height><texture colordiffuse="{col}">sd/ring_26_7.png</texture></control></control>')


def above(x: int, label: str, vis: str) -> str:
    return (f'\t\t<control type="label"><left>{x - 120}</left><top>{LY - 46}</top><width>240</width><height>26</height>'
            f'<align>center</align><aligny>center</aligny><font>semi_18</font><textcolor>$VAR[C_ink2]</textcolor>'
            f'<label>{label}</label><visible>{vis}</visible></control>')


def chip(left: int, width: int, align: str, label: str, col: str, vis: str, outline: str | None = None) -> str:
    """the pill: fill + name, then the ring and the white centre at its left end (three identical auto-width
    buttons, so they line up)"""
    def layer(tex: str, text_col: str) -> str:
        return (f'\t\t\t<control type="grouplist"><left>{left}</left><top>{LY - 18}</top><width>{width}</width><height>36</height>'
                f'<orientation>horizontal</orientation><align>{align}</align><usecontrolcoords>true</usecontrolcoords>'
                f'<control type="button"><width max="{width}">auto</width><height>36</height><font>semi_20</font>'
                f'<textcolor>{text_col}</textcolor><disabledcolor>{text_col}</disabledcolor><textoffsetx>14</textoffsetx><aligny>center</aligny>'
                f'{tex}<label>      {label}</label><enable>false</enable></control></control>')
    fill = '<texturenofocus border="18" colordiffuse="$VAR[C_wash_strong]">sd/pill_40.png</texturenofocus><texturefocus border="18" colordiffuse="$VAR[C_wash_strong]">sd/pill_40.png</texturefocus>'
    ring = f'<texturenofocus border="36,0,36,0" colordiffuse="{col}">sd/chip_ring.png</texturenofocus><texturefocus border="36,0,36,0" colordiffuse="{col}">sd/chip_ring.png</texturefocus>'
    cen = '<texturenofocus border="36,0,36,0" colordiffuse="$VAR[Route_Centre]">sd/chip_dot.png</texturenofocus><texturefocus border="36,0,36,0" colordiffuse="$VAR[Route_Centre]">sd/chip_dot.png</texturefocus>'
    # the selection outline: 3 px outside the pill (42 px tall, 3 px wider each side, same centre / left edge)
    edge = ('<texturenofocus border="21" colordiffuse="$VAR[C_ink]">sd/chip_outline.png</texturenofocus>'
            '<texturefocus border="21" colordiffuse="$VAR[C_ink]">sd/chip_outline.png</texturefocus>')
    outer = (f'\t\t\t\t<control type="grouplist"><left>{left - 3}</left><top>{LY - 21}</top><width>{width + 6}</width><height>42</height>'
             f'<orientation>horizontal</orientation><align>{align}</align><usecontrolcoords>true</usecontrolcoords>'
             f'<control type="button"><width max="{width + 6}">auto</width><height>42</height><font>semi_20</font>'
             f'<textcolor>clear</textcolor><disabledcolor>clear</disabledcolor><textoffsetx>17</textoffsetx><aligny>center</aligny>'
             f'{edge}<label>      {label}</label><enable>false</enable></control></control>')
    lined = (f'\n\t\t\t<control type="group"><visible>{outline}</visible>\n{outer}\n\t\t\t</control>' if outline else "")
    return (f'\t\t<control type="group"><visible>{vis}</visible>\n'
            f'{layer(fill, "$VAR[C_ink]")}\n{layer(ring, "clear")}\n{layer(cen, "clear")}{lined}\n\t\t</control>')


def dashes(x: int, vis: str) -> str:
    sq = "".join(f'<control type="image"><left>{x + 1 + 11 * n}</left><top>{LY - 4}</top><width>8</width><height>8</height><texture colordiffuse="$VAR[C_ink3]">common/white.png</texture></control>' for n in range(3))
    return (f'\t\t<control type="group"><visible>{vis}</visible><control type="image"><left>{x - 2}</left><top>{LY - 7}</top><width>36</width><height>14</height>'
            f'<texture colordiffuse="$VAR[C_ground]">common/white.png</texture></control>{sq}</control>')


def cur_left(m: int) -> int:
    return START[1] + 80 if m == 0 else D[m] + GAP_CUR


def bar() -> str:
    out = ['\t<include name="Map_Route">',
           '\t\t<control type="label"><left>1500</left><top>64</top><width>356</width><height>48</height><font>xb_30</font><textcolor>$VAR[C_ink]</textcolor><align>right</align><label>$INFO[System.Time]</label></control>']
    cur_sel = f"Control.HasFocus(7300) + String.IsEqual({SEL},0)"
    rest = f"[!{BAR} | [{cur_sel}]]"
    picking = f"[{BAR} + ![{cur_sel}]]"
    # lines: Start -> slots -> current, each in the colour of the line ridden into the station it reaches
    for m in range(0, 4):
        mc = mcond(m)
        if m == 0:
            out.append(line(START[1], cur_left(0), "$VAR[Route_Cur_col]", f"{mc} + {rest}"))
            out.append(line(START[1], D[1], "$VAR[Route_Cur_col]", f"{mc} + {picking}"))
            continue
        out.append(line(START[1], D[1], "$VAR[Route_S1_col]", mc))
        for i in range(1, m):
            out.append(line(D[i], D[i + 1], f"$VAR[Route_S{i + 1}_col]", mc))
        out.append(line(D[m], cur_left(m), "$VAR[Route_Cur_col]", f"{mc} + {rest}"))
        out.append(line(D[m], D[m + 1], "$VAR[Route_Cur_col]", f"{mc} + {picking}"))
    out.append(dashes(START[1] + 6, "$EXP[Route_OlderHidden]"))
    out.append(dashes(int((D[3] + D[3] + GAP_CUR) / 2) - 16, f"$EXP[Route_NewerHidden] + {rest}"))
    out.append(dashes(int((D[3] + D[4]) / 2) - 16, f"$EXP[Route_NewerHidden] + {picking}"))
    # Start
    out.append(f'''\t\t<control type="group">
\t\t\t<control type="image"><left>{START[0]}</left><top>{LY - 18}</top><width>{START[1] - START[0]}</width><height>36</height><texture border="18" colordiffuse="$VAR[C_wash_strong]">sd/pill_40.png</texture><visible>!Control.HasFocus(7301)</visible></control>
\t\t\t<control type="image"><left>{START[0]}</left><top>{LY - 18}</top><width>{START[1] - START[0]}</width><height>36</height><texture border="18" colordiffuse="$VAR[C_hair_strong]">sd/pill_40.png</texture><visible>Control.HasFocus(7301)</visible></control>
\t\t\t<control type="image"><left>{START[0] - 3}</left><top>{LY - 21}</top><width>{START[1] - START[0] + 6}</width><height>42</height><texture border="21" colordiffuse="$VAR[C_ink]">sd/pill_48_o3.png</texture><visible>Control.HasFocus(7301)</visible></control>
\t\t\t<control type="label"><left>{START[0]}</left><top>{LY - 18}</top><width>{START[1] - START[0]}</width><height>36</height><align>center</align><aligny>center</aligny><font>semi_18</font><textcolor>$VAR[C_ink2]</textcolor><label>$LOCALIZE[31256]</label><visible>!Control.HasFocus(7301)</visible></control>
\t\t\t<control type="label"><left>{START[0]}</left><top>{LY - 18}</top><width>{START[1] - START[0]}</width><height>36</height><align>center</align><aligny>center</aligny><font>xb_16</font><textcolor>$VAR[C_ink]</textcolor><label>$LOCALIZE[31256]</label><visible>Control.HasFocus(7301)</visible></control>
\t\t</control>''')
    # earlier stations: dot + name above, or the pill when selected
    for i in (1, 2, 3):
        shown = " | ".join(f"$EXP[Route_S{i}_is{k}]" for k in range(1, 9))
        out.append(dot(D[i], f"$VAR[Route_S{i}_col]", f"[{shown}] + !$EXP[Route_S{i}_sel]"))
        out.append(above(D[i], f"$VAR[Route_S{i}_title]", f"[{shown}] + !$EXP[Route_S{i}_sel]"))
        lo, hi = REGION[i]
        out.append(chip(lo, hi - lo, "center", f"$VAR[Route_S{i}_title]", f"$VAR[Route_S{i}_col]", f"$EXP[Route_S{i}_sel]", outline="true"))
    # the current station: the pill at rest, a dot one slot on while selecting
    for m in range(0, 4):
        mc = mcond(m)
        out.append(chip(cur_left(m), CUR_MAX_RIGHT - cur_left(m), "left", f"$INFO[{P('c', 'title')}]", "$VAR[Route_Cur_col]", f"{mc} + {rest}", outline=cur_sel))
        out.append(dot(D[m + 1], "$VAR[Route_Cur_col]", f"{mc} + {picking}"))
        out.append(above(D[m + 1], f"$INFO[{P('c', 'title')}]", f"{mc} + {picking}"))
    out.append(buttons())
    out.append("\t</include>")
    return "\n".join(out)


def buttons() -> str:
    acts = []
    # Left (older): select k+1, scrolling the window when it passes the oldest shown
    for k in range(1, 9):
        s = f"String.IsEqual({SEL},{k})"
        if k < 8:
            # k+1 falls off the window's oldest end (w + 2) when w == k - 1: the window moves to k - 1 + 1 - 2 + 1
            acts.append(f'<onleft condition="{s} + {ex(k + 1)} + String.IsEqual({WIN},{k - 2})">SetProperty(sd.rwin,{k - 1},home)</onleft>' if k >= 3 else "")
            acts.append(f'<onleft condition="{s} + {ex(k + 1)}">SetProperty(sd.rsel,{k + 1},home)</onleft>')
            acts.append(f'<onleft condition="{s} + !{ex(k + 1)}">SetFocus(7301)</onleft>')
        else:
            acts.append(f'<onleft condition="{s}">SetFocus(7301)</onleft>')
        # Right (newer): select k-1, scrolling back when it passes the newest shown; from r1, Options
        if k == 1:
            acts.append(f'<onright condition="{s}">SetProperty(sd.rsel,0,home)</onright>')
        else:
            acts.append(f'<onright condition="{s} + String.IsEqual({WIN},{k})">SetProperty(sd.rwin,{k - 1},home)</onright>')
            acts.append(f'<onright condition="{s}">SetProperty(sd.rsel,{k - 1},home)</onright>')
        for a in jump(k):
            acts.append(f'<onclick condition="{s}">{a}</onclick>')
    # the current station (0): Left into the history (or Start), Right to Options, OK back to the centre
    s0 = f"String.IsEqual({SEL},0)"
    acts += [f'<onleft condition="{s0} + {ex(1)}">SetProperty(sd.rsel,1,home)</onleft>',
             f'<onleft condition="{s0} + !{ex(1)}">SetFocus(7301)</onleft>',
             f'<onright condition="{s0}">SetFocus(9832)</onright>',
             f'<onclick condition="{s0}">SetProperty(sd.rwin,1,home)</onclick>',
             f'<onclick condition="{s0}">SetFocus(700)</onclick>']
    # Start's Right: the oldest station shown (the current one when there is no history)
    start_right = [f'<onright condition="!{ex(1)}">SetProperty(sd.rsel,0,home)</onright>']
    for m in (1, 2):
        start_right.append(f'<onright condition="{mcond(m)}">SetProperty(sd.rsel,{m},home)</onright>')
    for w in range(1, 7):
        start_right.append(f'<onright condition="{ex(3)} + [String.IsEqual({WIN},{w})' + (f' | String.IsEmpty({WIN})' if w == 1 else "") + f']">SetProperty(sd.rsel,{w + 2},home)</onright>')
    start_right.append('<onright>SetFocus(7300)</onright>')
    leave = "SetProperty(sd.rwin,1,home)"
    acts = [a for a in acts if a]
    return f'''\t\t<control type="button" id="7300">
\t\t\t<description>the route bar's keys (the selection is drawn from sd.rsel / sd.rwin)</description>
\t\t\t<left>0</left><top>0</top><width>1</width><height>1</height><texturefocus/><texturenofocus/><label></label>
\t\t\t''' + "\n\t\t\t".join(acts) + f'''
\t\t\t<onup>noop</onup>
\t\t\t<ondown>{leave}</ondown><ondown>SetFocus(700)</ondown>
\t\t\t<onback>{leave}</onback><onback>SetFocus(700)</onback>
\t\t</control>
\t\t<control type="button" id="7301">
\t\t\t<description>Start</description>
\t\t\t<left>0</left><top>0</top><width>1</width><height>1</height><texturefocus/><texturenofocus/><label></label>
\t\t\t<onclick>ActivateWindow(Home)</onclick>
\t\t\t''' + "\n\t\t\t".join(start_right) + f'''
\t\t\t<onleft>noop</onleft><onup>noop</onup>
\t\t\t<ondown>{leave}</ondown><ondown>SetFocus(700)</ondown>
\t\t\t<onback>{leave}</onback><onback>SetFocus(700)</onback>
\t\t</control>'''


def main() -> None:
    exps, varz = includes()
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!-- GENERATED by tools/make_sd_route.py - edit that script, not this file.\n'
           '     The map\'s route bar (see the script\'s docstring). -->\n<includes>\n'
           + "\n".join(exps) + "\n" + "\n".join(varz) + "\n" + bar() + "\n</includes>\n")
    OUT.write_text(xml)
    print("wrote", OUT.name)


if __name__ == "__main__":
    main()
