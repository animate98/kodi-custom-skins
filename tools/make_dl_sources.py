#!/usr/bin/env python3
"""Generate POV's source picker, loading screen and Up Next card in Daylight's look (skin.daylight.custom).

POV opens these with xbmcgui.WindowXMLDialog("sources_results.xml" / "progress_media.xml" / "episodes.xml", <POV's
folder>): Kodi looks for a file of that name in the active skin first, so the skin's copies replace POV's. The ids and
window properties POV fills are listed in tools/make_pp_sources.py; the episode's number and name, and Up Next's still,
come from plugin.video.ppgrid/sd_pov_hooks.py (it runs inside POV whatever the skin).

Two soft cards on the mood's background: left the poster (where the info page has it, so it doesn't move) with the
title, right the sources - or, while POV looks for them, its progress and its questions. A source is one row: quality,
release name, badges (the same matching as Passe-partout's, make_pp_sources.BADGES), size; the focused one is an
accent row like every Daylight list.

POV closes one window a moment before it opens the next. Play sets dl.cover (Home / the info page), and Home and the
library draw the loading page over themselves until the film starts (DL_PovCover; Timers.xml dl_cover).

Run from the repo root, then tools/make_dl_4k.py (it draws the textures named here):
    python3 tools/make_dl_sources.py && python3 tools/make_dl_4k.py
"""
from __future__ import annotations

import struct
import sys
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape as X

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_pp_sources import BADGES  # noqa: E402

SKIN = Path(__file__).resolve().parent.parent / "skin.daylight.custom"
OUT = SKIN / "1080i"


def V(name: str) -> str:
    return f"$VAR[DL_{name}]"


# ---- text widths, from the font itself -----------------------------------------------------------------------------------
@lru_cache(None)
def advances(font: str) -> dict[str, float]:
    d = (SKIN / "fonts" / font).read_bytes()
    tables = {d[12 + i * 16:16 + i * 16]: struct.unpack(">I", d[20 + i * 16:24 + i * 16])[0]
              for i in range(struct.unpack(">H", d[4:6])[0])}

    def u16(o: int) -> int:
        return struct.unpack(">H", d[o:o + 2])[0]

    upm, count, hmtx, cmap = u16(tables[b"head"] + 18), u16(tables[b"hhea"] + 34), tables[b"hmtx"], tables[b"cmap"]
    subs = [cmap + struct.unpack(">I", d[cmap + 8 + i * 8:cmap + 12 + i * 8])[0] for i in range(u16(cmap + 2))]
    t = next(o for o in subs if u16(o) == 4)
    n = u16(t + 6) // 2
    out = {}
    for ch in range(32, 127):
        for i in range(n):
            if ch <= u16(t + 14 + i * 2):
                start, delta, ro = (u16(t + 16 + n * k + i * 2) for k in (2, 4, 6))
                if ch >= start:
                    g = (ch + delta) & 0xFFFF if not ro else u16(t + 16 + n * 6 + i * 2 + ro + (ch - start) * 2)
                    out[chr(ch)] = u16(hmtx + min(g, count - 1) * 4) / upm
                break
    return out


def width(text: str, size: int = 20, font: str = "Figtree-SemiBold.ttf") -> float:
    return sum(advances(font).get(c, .6) for c in text) * size


# ---- controls --------------------------------------------------------------------------------------------------------------
def label(x: int, y: int, w: int, h: int, font: str, colour: str, text: str, align: str = "left", extra: str = "") -> str:
    return (f'<control type="label"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height><align>{align}</align>'
            f'<aligny>center</aligny><font>{font}</font><textcolor>{V(colour)}</textcolor><label>{text}</label>{extra}</control>')


def image(x: int, y: int, w: int, h: int, tex: str, colour: str, extra: str = "") -> str:
    return (f'<control type="image"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height>'
            f'<texture colordiffuse="{V(colour)}">{tex}</texture>{extra}</control>')


def lines(items: list[str], tabs: int) -> str:
    return "\n".join("\t" * tabs + i for i in items)


CARD_L, CARD_R, TOP, H = 120, 512, 168, 848
WL, WR = 356, 1288
ROW_H, ROWS, LIST_TOP, LIST_X = 104, 7, 92, 24
ROW_W = WR - 2 * LIST_X
NAME_X, SIZE_W = 146, 220
BADGE_H, GAP = 30, 8


def badge_strip(left: int, top: int, on: bool) -> tuple[list[str], int]:
    """fixed columns (a list's items can't flow), each badge an outlined pill as wide as its text"""
    x, out = left, []
    for _name, _w, opts in BADGES:
        earlier = []
        for text, _logo, cond in opts:
            vis = " + ".join([f"[{cond}]"] + [f"![{c}]" for c in earlier])
            w = round(width(text)) + 22
            out.append(f'<control type="group"><left>{x}</left><top>{top}</top><width>{w}</width><height>{BADGE_H}</height><visible>{vis}</visible>'
                       + image(0, 0, w, BADGE_H, f"daylight/px/rect_outline_1_{w}x{BADGE_H}.png", "OnAccent" if on else "Line2")
                       + label(0, 0, w, BADGE_H, "small_20_semibold", "OnAccent" if on else "Ink2", X(text), "center") + "</control>")
            earlier.append(cond)
        x += max(round(width(t)) + 22 for t, _f, _c in opts) + GAP
    return out, x - GAP


FULL = "!String.IsEmpty(ListItem.Property(tikiskins.perform_full_search))"
P = "ListItem.Property(tikiskins.{})".format


def row(on: bool) -> str:
    ink, soft = ("OnAccent", "OnAccent") if on else ("Ink", "Ink2")
    badges, right = badge_strip(NAME_X, 58, on)
    size_x = ROW_W - SIZE_W - 24
    assert right <= size_x, (right, size_x)
    out = [image(0, 2, ROW_W, ROW_H - 4, f"daylight/px/card16_{ROW_W}x{ROW_H - 4}.png", "Accent")] if on else []
    out += [f'<control type="group"><visible>!{FULL}</visible>',
            label(24, 16, 116, 36, "ui_28_bold", ink, f"$INFO[{P('quality')}]"),
            label(24, 58, 116, 28, "small_20", soft, f"$INFO[{P('provider')}]"),
            label(NAME_X, 16, size_x - NAME_X - 20, 36, "ui_22", ink, f"$INFO[{P('name')}]"),
            label(size_x, 16, SIZE_W, 36, "ui_24_semibold", ink, f"$INFO[{P('size_label')}]", "right"),
            label(size_x, 58, SIZE_W, 28, "small_20", soft, f"$INFO[{P('source_site')}]", "right"),
            *badges, "</control>",
            label(24, 0, ROW_W - 48, ROW_H, "ui_26_semibold", ink, "Search every source", extra=f"<visible>{FULL}</visible>")]
    return lines(out, 6)


def results_list(lid: int, style: str) -> str:
    return f"""\t\t\t<control type="fixedlist" id="{lid}">
\t\t\t\t<left>{LIST_X}</left><top>{LIST_TOP}</top><width>{ROW_W}</width><height>{ROW_H * ROWS}</height>
\t\t\t\t<orientation>vertical</orientation>
\t\t\t\t<focusposition>0</focusposition><movement>{ROWS - 1}</movement>
\t\t\t\t<scrolltime tween="cubic" easing="out">220</scrolltime>
\t\t\t\t<visible>String.StartsWith(Window.Property(tikiskins.window_style),{style})</visible>
\t\t\t\t<itemlayout width="{ROW_W}" height="{ROW_H}">
{row(False)}
\t\t\t\t</itemlayout>
\t\t\t\t<focusedlayout width="{ROW_W}" height="{ROW_H}">
{row(True)}
\t\t\t\t</focusedlayout>
\t\t\t</control>"""


def left_card(title: str, poster: str, sub: str, facts: str) -> str:
    """poster (the info page's place) and, under it, the title; sub: an episode's number and name"""
    sub_label = "" if not sub else f'<control type="textbox"><width>276</width><height min="0" max="84">auto</height><font>ui_22</font><textcolor>{V("Ink")}</textcolor><label>{sub}</label><visible>!String.IsEmpty({sub.split("[")[1].split("]")[0].split(",")[0]})</visible></control>'
    return f"""\t\t<control type="group">
\t\t\t<left>{CARD_L}</left><top>{TOP}</top><width>{WL}</width><height>{H}</height>
\t\t\t<include>DL_Card</include>
\t\t\t<control type="group">
\t\t\t\t<left>48</left><top>65</top><width>260</width><height>390</height>
\t\t\t\t<control type="image"><left>0</left><top>0</top><width>260</width><height>390</height><texture diffuse="daylight/mask_poster_info.png" colordiffuse="{V('Raised')}">common/white.png</texture></control>
\t\t\t\t<control type="image"><left>0</left><top>0</top><width>260</width><height>390</height><aspectratio scalediffuse="false">scale</aspectratio><fadetime>0</fadetime><texture background="true" diffuse="daylight/mask_poster_info.png" colordiffuse="{V('ArtDim')}">{poster}</texture></control>
\t\t\t</control>
\t\t\t<control type="grouplist">
\t\t\t\t<left>40</left><top>484</top><width>276</width><height>330</height>
\t\t\t\t<orientation>vertical</orientation><itemgap>12</itemgap>
\t\t\t\t<control type="textbox"><width>276</width><height min="0" max="156">auto</height><font>serif_34</font><textcolor>{V('Ink')}</textcolor><label>{title}</label></control>
\t\t\t\t{sub_label}
\t\t\t\t<control type="textbox"><width>276</width><height min="0" max="60">auto</height><font>ui_22</font><textcolor>{V('Ink2')}</textcolor><label>{facts}</label></control>
\t\t\t</control>
\t\t</control>"""


def heading(text: str, right: str = "") -> str:
    out = [label(48, 24, 760, 52, "serif_32", "Ink", text)]
    if right:
        out.append(label(WR - 48 - 420, 24, 420, 52, "ui_22", "Ink2", right, "right"))
    return lines(out, 3)


def open_card() -> str:
    return f"""\t\t<control type="group">
\t\t\t<left>{CARD_R}</left><top>{TOP}</top><width>{WR}</width><height>{H}</height>
\t\t\t<include>DL_Card</include>"""


PAGE = "\t\t<include>DL_Background</include>\n\t\t<include>DL_MoodLine</include>\n\t\t<include>DL_ClockOnly</include>"
HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_dl_sources.py - edit that script, not this file. {} -->
"""
W = "Window.Property(tikiskins.{})".format
S = "Window.Property(tikiskins.source_progress.{})".format
C = "Window(Home).Property(dl.cover.{})".format
BAR_X, BAR_W = 48, WR - 96
TRACK = f"daylight/px/track_12_{BAR_W}x12.png"


def results() -> str:
    return HEAD.format("POV's source picker (Kodi uses the skin's copy over POV's)") + f"""<window>
\t<defaultcontrol always="true">2000</defaultcontrol>
\t<controls>
{PAGE}
{left_card(f"$INFO[{W('title')}]", f"$INFO[{W('poster')}]", f"$INFO[{W('sd.episode')},,  ·  ]$INFO[{W('sd.epname')}]",
           f"$INFO[{W('total_results')},, sources]$INFO[{W('scrape_time')}, in , s]")}
{open_card()}
{heading("Choose a source", "$INFO[Container(2000).CurrentItem]$INFO[Container(2000).NumItems, of ]")}
{results_list(2000, "list")}
{results_list(2001, "infolist")}
{results_list(2002, "widelist")}
\t\t</control>
\t</controls>
</window>
"""


def button(bid: int, text: str, x: int) -> str:
    other = 10 if bid == 11 else 11
    return f"""\t\t\t\t<include content="DL_ButtonSecondary">
\t\t\t\t\t<param name="id" value="{bid}"/><param name="left" value="{x}"/><param name="width" value="280"/>
\t\t\t\t\t<param name="label" value="{text}"/><param name="onleft" value="{other}"/><param name="onright" value="{other}"/>
\t\t\t\t</include>"""


def progress() -> str:
    asks = f"String.IsEqual({S('buttons')},true)"
    return HEAD.format("POV's loading screen and its questions (resume, ...)") + f"""<window>
\t<defaultcontrol always="true">10</defaultcontrol>
\t<controls>
{PAGE}
{left_card(f"$INFO[{S('title')}]", f"$INFO[{S('poster')}]", f"$INFO[{S('sd.episode')},,  ·  ]$INFO[{S('sd.epname')}]", f"$INFO[{S('year')}]")}
{open_card()}
\t\t\t<control type="group">
\t\t\t\t<visible>!{asks}</visible>
{heading("Looking for sources")}
\t\t\t\t{image(BAR_X, 104, BAR_W, 12, TRACK, "Line")}
\t\t\t</control>
\t\t\t<control type="group">
\t\t\t\t<visible>{asks}</visible>
{heading("Before it starts")}
\t\t\t</control>
\t\t\t<control type="progress" id="5000">
\t\t\t\t<left>{BAR_X}</left><top>104</top><width>{BAR_W}</width><height>12</height>
\t\t\t\t<texturebg colordiffuse="00ffffff">{TRACK}</texturebg>
\t\t\t\t<midtexture colordiffuse="{V('Accent')}">{TRACK}</midtexture>
\t\t\t\t<reveal>true</reveal>
\t\t\t\t<visible>!{asks}</visible>
\t\t\t</control>
\t\t\t<!-- POV's own text (totals by quality, who is still looking; or its question) -->
\t\t\t<control type="textbox" id="2000">
\t\t\t\t<left>{BAR_X}</left><top>148</top><width>{BAR_W}</width><height>{H - 148 - 48}</height>
\t\t\t\t<font>body_26</font><textcolor>{V('Body')}</textcolor>
\t\t\t</control>
\t\t\t<control type="group">
\t\t\t\t<left>{BAR_X}</left><top>224</top><width>{BAR_W}</width><height>56</height>
\t\t\t\t<visible>{asks}</visible>
{button(10, f"$INFO[{S('true_button')}]", 0)}
{button(11, f"$INFO[{S('false_button')}]", 300)}
\t\t\t</control>
\t\t</control>
\t</controls>
</window>
"""


UP = "String.IsEqual(Window.Property(tikiskins.nextep_function),{})".format


def upnext() -> str:
    def pill(bid: int, text: str, extra: str = "") -> str:
        return f"""\t\t\t\t<control type="button" id="{bid}">
\t\t\t\t\t<width>176</width><height>44</height>
\t\t\t\t\t<font>ui_22_semibold</font><textcolor>{V('Ink')}</textcolor><focusedcolor>{V('OnAccent')}</focusedcolor><align>center</align><textoffsetx>0</textoffsetx>
\t\t\t\t\t<texturefocus colordiffuse="{V('Accent')}">daylight/px/pill_44_176x44.png</texturefocus>
\t\t\t\t\t<texturenofocus colordiffuse="{V('Raised')}">daylight/px/pill_44_176x44.png</texturenofocus>
\t\t\t\t\t<label>{text}</label>{extra}
\t\t\t\t</control>"""
    return HEAD.format("POV's Up Next card, and its Skip intro / Still watching questions (same window)") + f"""<!-- POV's buttons: next_ep 11 play / 12 cancel / 10 close; the questions 11 yes / 10 no. Back hides it: sd_pov_hooks.py. -->
<window>
\t<defaultcontrol always="true">11</defaultcontrol>
\t<controls>
\t\t<control type="group">
\t\t\t<left>920</left><top>752</top><width>880</width><height>264</height>
\t\t\t<animation type="WindowOpen" reversible="false"><effect type="fade" start="0" end="100" time="260" tween="cubic" easing="out"/><effect type="slide" start="0,32" end="0,0" time="260" tween="cubic" easing="out"/></animation>
\t\t\t<animation type="WindowClose" reversible="false"><effect type="fade" start="100" end="0" time="180"/></animation>
\t\t\t<include>DL_Card</include>
\t\t\t<control type="image"><left>24</left><top>24</top><width>384</width><height>216</height><texture colordiffuse="{V('Raised')}">daylight/px/card16_384x216.png</texture></control>
\t\t\t<control type="image"><left>24</left><top>24</top><width>384</width><height>216</height><aspectratio scalediffuse="false">scale</aspectratio><fadetime>200</fadetime><texture background="true" diffuse="daylight/px/card16_384x216.png">$INFO[Window.Property(tikiskins.thumb)]</texture></control>
\t\t\t{label(440, 24, 408, 30, "small_20_semibold", "AccentText", "$VAR[DL_UpNext_Kicker]")}
\t\t\t<control type="textbox"><left>440</left><top>56</top><width>408</width><height>72</height><font>serif_30</font><textcolor>{V('Ink')}</textcolor><label>$VAR[DL_UpNext_Title]</label></control>
\t\t\t{label(440, 130, 408, 30, "small_20", "Ink2", "$VAR[DL_UpNext_Sub]")}
\t\t\t{image(440, 172, 408, 8, "daylight/px/track_8_408x8.png", "Line")}
\t\t\t<control type="progress" id="5000">
\t\t\t\t<left>440</left><top>172</top><width>408</width><height>8</height>
\t\t\t\t<texturebg colordiffuse="00ffffff">daylight/px/track_8_408x8.png</texturebg><midtexture colordiffuse="{V('Accent')}">daylight/px/track_8_408x8.png</midtexture><reveal>true</reveal>
\t\t\t</control>
\t\t\t<control type="grouplist">
\t\t\t\t<left>440</left><top>196</top><width>408</width><height>44</height>
\t\t\t\t<orientation>horizontal</orientation><itemgap>16</itemgap>
{pill(11, "$VAR[DL_UpNext_Yes]")}
{pill(12, "Stop", f"<visible>{UP('next_ep')}</visible><onclick>SetProperty(sd.go.home,1,home)</onclick><onclick>PlayerControl(Stop)</onclick>")}
{pill(10, "$VAR[DL_UpNext_No]", f"<visible>!{UP('next_ep')}</visible>")}
\t\t\t</control>
\t\t</control>
\t</controls>
</window>
"""


def includes() -> str:
    intro, still = UP("skip_intro"), UP("confirm")

    def var(name: str, *values: tuple[str, str]) -> str:
        return f'\t<variable name="DL_UpNext_{name}">\n' + "".join(
            f'\t\t<value{f" condition={chr(34)}{c}{chr(34)}" if c else ""}>{v}</value>\n' for c, v in values) + "\t</variable>"
    T = "Window.Property(tikiskins.{})".format
    shown = ("!String.IsEmpty(Window(Home).Property(dl.cover)) + !Player.HasMedia + String.IsEmpty(Window(Home).Property(sd.pov.back))")
    return HEAD.format("Texts of POV's Up Next card, and the cover between POV's windows") + f"""<includes>
{var("Kicker", (intro, "Intro"), (still, "Next up"), ("", "Up next in $INFO[Player.TimeRemaining(mm:ss)]"))}
{var("Title", (intro, "Skip the intro?"), (still, "Still watching?"), (f"!String.IsEmpty({T('ep_name')})", f"$INFO[{T('ep_name')}]"), ("", f"$INFO[{T('title')}]"))}
{var("Sub", (f"!String.IsEmpty({T('show')})", f"$INFO[{T('show')}]  ·  $INFO[{T('nextep_episode')}]"), ("", f"$INFO[{T('nextep_episode')}]"))}
{var("Yes", (intro, "Skip intro"), (still, "Keep going"), ("", "Play now"))}
{var("No", (intro, "Not now"), ("", "Stop here"))}
\t<!-- the loading page, over Home and the library while POV changes windows (dl.cover, Timers.xml) -->
\t<include name="DL_PovCover">
\t\t<control type="group">
\t\t<visible>{shown}</visible>
{PAGE}
{left_card(f"$INFO[{C('title')}]", f"$INFO[{C('poster')}]", "", f"$INFO[{C('facts')}]")}
{open_card()}
{heading("Looking for sources")}
\t\t\t{image(BAR_X, 104, BAR_W, 12, TRACK, "Line")}
\t\t</control>
\t\t</control>
\t</include>
</includes>
"""


def main() -> None:
    for name, text in (("sources_results.xml", results()), ("progress_media.xml", progress()), ("episodes.xml", upnext()),
                       ("Includes_Pov.xml", includes())):
        (OUT / name).write_text(text)
    print("wrote sources_results.xml, progress_media.xml, episodes.xml, Includes_Pov.xml - now run tools/make_dl_4k.py")


if __name__ == "__main__":
    main()
