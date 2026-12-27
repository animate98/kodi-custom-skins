#!/usr/bin/env python3
"""Generate POV's source picker, loading screen and Up Next card in Majan's look (skin.majan.custom).

How POV's windows are replaced, and which ids and properties it fills: tools/make_dl_sources.py and make_pp_sources.py.
The page is the info page's: poster at the left where the info page has it (it doesn't move), type and hairlines at the
right. A source is one row between two hairlines: quality, release name, badges as the media flags are drawn, size;
the focused one has Majan's accent frame.

POV closes one window a moment before it opens the next. Play sets mj.cover (Home / the info page), and Home and the
library draw the loading page over themselves until the film starts (MJ_PovCover; Timers.xml mj_cover).

Run from the repo root, then tools/make_mj_4k.py (it draws the textures named here):
    python3 tools/make_mj_sources.py && python3 tools/make_mj_4k.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape as X

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_dl_sources as dl  # noqa: E402
from make_dl_sources import lines  # noqa: E402
from make_pp_sources import BADGES  # noqa: E402

SKIN = Path(__file__).resolve().parent.parent / "skin.majan.custom"
OUT = SKIN / "1080i"
dl.SKIN = SKIN

ACCENT, CAPTION, RULE = "$VAR[ColorAccent]", "$VAR[ColorCaption]", "$VAR[ColorRuleStrong]"
COL, WR = 680, 1144            # the info page's text column
ROW_H, ROWS, LIST_TOP = 96, 7, 330
PAD = 14                       # the list is this much wider than the column on both sides: room for the focus frame
NAME_X, SIZE_W = 118, 210
BADGE_H, GAP = 26, 8


def width(text: str) -> int:
    return round(dl.width(text.upper(), 14, "MajanMono-Regular.ttf")) + 18


def label(x: int, y: int, w: int, h: int, font: str, colour: str, text: str, align: str = "left", extra: str = "") -> str:
    return (f'<control type="label"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height><align>{align}</align>'
            f'<aligny>center</aligny><font>{font}</font><textcolor>{colour}</textcolor><label>{text}</label>{extra}</control>')


def image(x: int, y: int, w: int, h: int, colour: str, tex: str = "common/white.png", extra: str = "") -> str:
    return (f'<control type="image"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height>'
            f'<texture colordiffuse="{colour}">{tex}</texture>{extra}</control>')


def badge_strip(left: int, top: int) -> tuple[list[str], int]:
    """fixed columns (a list's items can't flow), each badge outlined, as wide as its text"""
    x, out = left, []
    for _name, _w, opts in BADGES:
        earlier = []
        for text, _logo, cond in opts:
            vis = " + ".join([f"[{cond}]"] + [f"![{c}]" for c in earlier])
            w = width(text)
            out.append(f'<control type="group"><left>{x}</left><top>{top}</top><width>{w}</width><height>{BADGE_H}</height><visible>{vis}</visible>'
                       + image(0, 0, w, BADGE_H, "border_button", f"px/rect_outline_1_{w}x{BADGE_H}.png")
                       + label(0, 0, w, BADGE_H, "mono_14", "text_secondary", X(text), "center") + "</control>")
            earlier.append(cond)
        x += max(width(t) for t, _f, _c in opts) + GAP
    return out, x - GAP


FULL = "!String.IsEmpty(ListItem.Property(tikiskins.perform_full_search))"
P = "ListItem.Property(tikiskins.{})".format


def row(on: bool) -> str:
    badges, right = badge_strip(NAME_X, 54)
    size_x = WR - SIZE_W - 12
    assert right <= size_x, (right, size_x)
    out = [f'<control type="group"><left>{PAD}</left><top>0</top><width>{WR}</width><height>{ROW_H}</height>']
    if on:
        out.append(image(-6, 2, WR + 12, ROW_H - 3, "bg_raised"))
    out += [image(0, ROW_H - 1, WR, 1, RULE),
            f'<control type="group"><visible>!{FULL}</visible>',
            label(12, 12, 100, 36, "stat_30", "text_primary", f"$INFO[{P('quality')}]"),
            label(12, 54, 100, BADGE_H, "mono_14", ACCENT, f"$INFO[{P('provider')}]"),
            label(NAME_X, 12, size_x - NAME_X - 20, 36, "credits_22", "text_primary" if on else "text_body", f"$INFO[{P('name')}]"),
            label(size_x, 12, SIZE_W, 36, "title_28_semibold", "text_primary", f"$INFO[{P('size_label')}]", "right"),
            label(size_x, 54, SIZE_W, BADGE_H, "mono_14", "text_tertiary", f"$INFO[{P('source_site')}]", "right"),
            *badges, "</control>",
            label(12, 0, WR - 24, ROW_H, "title_28_semibold", "text_primary", "Search every source", extra=f"<visible>{FULL}</visible>")]
    if on:
        out.append(f'<control type="group"><left>-6</left><top>2</top><width>{WR + 12}</width><height>{ROW_H - 3}</height>'
                   + "".join(f'<control type="image"><{a}>0</{a}><{b}>0</{b}><{c}>0</{c}><{d}>2</{d}><texture colordiffuse="{ACCENT}">common/white.png</texture></control>'
                             for a, b, c, d in (("left", "right", "top", "height"), ("left", "right", "bottom", "height"),
                                                ("top", "bottom", "left", "width"), ("top", "bottom", "right", "width"))) + "</control>")
    return lines(out + ["</control>"], 4)


def results_list(lid: int, style: str) -> str:
    return f"""\t\t<control type="fixedlist" id="{lid}">
\t\t\t<left>{COL - PAD}</left><top>{LIST_TOP}</top><width>{WR + 2 * PAD}</width><height>{ROW_H * ROWS}</height>
\t\t\t<orientation>vertical</orientation>
\t\t\t<focusposition>0</focusposition><movement>{ROWS - 1}</movement>
\t\t\t<scrolltime tween="cubic" easing="out">200</scrolltime>
\t\t\t<visible>String.StartsWith(Window.Property(tikiskins.window_style),{style})</visible>
\t\t\t<itemlayout width="{WR + 2 * PAD}" height="{ROW_H}">
{row(False)}
\t\t\t</itemlayout>
\t\t\t<focusedlayout width="{WR + 2 * PAD}" height="{ROW_H}">
{row(True)}
\t\t\t</focusedlayout>
\t\t</control>"""


HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_mj_sources.py - edit that script, not this file. {} -->
"""
W = "Window.Property(tikiskins.{})".format
S = "Window.Property(tikiskins.source_progress.{})".format
C = "Window(Home).Property(mj.cover.{})".format


def page(head: str, poster: str, kicker: str, title: str, sub: str) -> str:
    """the info page's frame: header, poster, then kicker, title and one line under it, over a rule"""
    return f"""\t\t<include>Majan_Background</include>
\t\t<include content="Majan_TopBar"><param name="index_on" value="false"/><param name="title" value="{head}"/></include>
\t\t<control type="group">
\t\t\t<left>page_margin</left><top>content_top</top><width>vidview_hero_w</width><height>vidview_hero_h</height>
\t\t\t<include content="VidView_ArtFallback"><param name="mask" value="px/pic_520x780.png"/><param name="label_visible" value="false"/></include>
\t\t\t<include content="VidView_ArtImage"><param name="art" value="{poster}"/><param name="mask" value="px/pic_520x780.png"/><param name="fade" value="0"/></include>
\t\t</control>
\t\t{label(COL, 168, WR, 22, "mono_15", ACCENT, kicker)}
\t\t{label(COL, 196, WR, 74, "display_64", "text_primary", title)}
\t\t{label(COL, 280, WR, 26, "mono_17", "text_secondary", sub)}
\t\t{image(COL, LIST_TOP - 1, WR, 1, RULE)}"""


def results() -> str:
    return HEAD.format("POV's source picker (Kodi uses the skin's copy over POV's)") + f"""<window>
\t<defaultcontrol always="true">2000</defaultcontrol>
\t<controls>
{page("Choose a source", f"$INFO[{W('poster')}]", f"$INFO[{W('total_results')},, sources]$INFO[{W('scrape_time')}, in , s]", f"$INFO[{W('title')}]",
      f"$INFO[{W('sd.episode')},,  ·  ]$INFO[{W('sd.epname')}]")}
\t\t{label(COL, 168, WR, 22, "mono_15", CAPTION, "$INFO[Container(2000).CurrentItem]$INFO[Container(2000).NumItems, / ]", "right")}
{results_list(2000, "list")}
{results_list(2001, "infolist")}
{results_list(2002, "widelist")}
\t</controls>
</window>
"""


def button(bid: int, text: str, x: int) -> str:
    other = 10 if bid == 11 else 11
    return f"""\t\t\t<include content="Majan_ButtonSecondary">
\t\t\t\t<param name="id" value="{bid}"/><param name="left" value="{x}"/><param name="width" value="280"/>
\t\t\t\t<param name="label" value="{text}"/><param name="onleft" value="{other}"/><param name="onright" value="{other}"/>
\t\t\t</include>"""


def progress() -> str:
    asks = f"String.IsEqual({S('buttons')},true)"
    return HEAD.format("POV's loading screen and its questions (resume, ...)") + f"""<window>
\t<defaultcontrol always="true">10</defaultcontrol>
\t<controls>
{page("Play", f"$INFO[{S('poster')}]", "$VAR[MJ_Progress_Kicker]", f"$INFO[{S('title')}]", "$VAR[MJ_Progress_Sub]")}
\t\t<control type="progress" id="5000">
\t\t\t<left>{COL}</left><top>{LIST_TOP - 3}</top><width>{WR}</width><height>4</height>
\t\t\t<texturebg colordiffuse="hairline_strong">common/white.png</texturebg>
\t\t\t<midtexture colordiffuse="{ACCENT}">common/white.png</midtexture>
\t\t\t<visible>!{asks}</visible>
\t\t</control>
\t\t<!-- POV's own text (totals by quality, who is still looking; or its question) -->
\t\t<control type="textbox" id="2000">
\t\t\t<left>{COL}</left><top>{LIST_TOP + 30}</top><width>{WR}</width><height>560</height>
\t\t\t<font>body_26</font><textcolor>text_body</textcolor>
\t\t</control>
\t\t<control type="group">
\t\t\t<left>{COL}</left><top>{LIST_TOP + 110}</top><width>{WR}</width><height>58</height>
\t\t\t<visible>{asks}</visible>
{button(10, f"$INFO[{S('true_button')}]", 0)}
{button(11, f"$INFO[{S('false_button')}]", 296)}
\t\t</control>
\t</controls>
</window>
"""


UP = "String.IsEqual(Window.Property(tikiskins.nextep_function),{})".format


def upnext() -> str:
    def pill(bid: int, text: str, extra: str = "") -> str:
        return f"""\t\t\t\t<control type="button" id="{bid}">
\t\t\t\t\t<width>192</width><height>48</height>
\t\t\t\t\t<font>button_23_semibold</font><textcolor>text_primary</textcolor><focusedcolor>ink</focusedcolor><align>center</align><textoffsetx>0</textoffsetx>
\t\t\t\t\t<texturefocus colordiffuse="{ACCENT}">common/white.png</texturefocus>
\t\t\t\t\t<texturenofocus colordiffuse="border_button">px/rect_outline_1_192x48.png</texturenofocus>
\t\t\t\t\t<label>{text}</label>{extra}
\t\t\t\t</control>"""
    return HEAD.format("POV's Up Next card, and its Skip intro / Still watching questions (same window)") + f"""<!-- POV's buttons: next_ep 11 play / 12 cancel / 10 close; the questions 11 yes / 10 no. Back hides it: sd_pov_hooks.py. -->
<window>
\t<defaultcontrol always="true">11</defaultcontrol>
\t<controls>
\t\t<control type="group">
\t\t\t<left>944</left><top>736</top><width>880</width><height>264</height>
\t\t\t<animation type="WindowOpen" condition="!Skin.HasSetting(majan.reducemotion)" reversible="false"><effect type="fade" start="0" end="100" time="180"/><effect type="slide" start="0,24" end="0,0" time="200" tween="cubic" easing="out"/></animation>\n\t\t\t<animation type="WindowOpen" condition="Skin.HasSetting(majan.reducemotion)" reversible="false"><effect type="fade" start="0" end="100" time="80"/></animation>
\t\t\t<animation type="WindowClose" reversible="false"><effect type="fade" start="100" end="0" time="120"/></animation>
\t\t\t{image(0, 0, 880, 264, "hairline_strong")}
\t\t\t{image(1, 1, 878, 262, "bg")}
\t\t\t<control type="group"><visible>!$EXP[IsSmooth]</visible>{image(24, 24, 384, 216, "bg_raised")}</control>
\t\t\t<control type="group">
\t\t\t\t<left>24</left><top>24</top><width>384</width><height>216</height>
\t\t\t\t<include content="VidView_ArtImage"><param name="art" value="$INFO[Window.Property(tikiskins.thumb)]"/><param name="mask" value="px/pic_384x216.png"/></include>
\t\t\t</control>
\t\t\t{label(440, 24, 408, 22, "mono_15", ACCENT, "$VAR[MJ_UpNext_Kicker]")}
\t\t\t<control type="textbox"><left>440</left><top>50</top><width>408</width><height>76</height><font>title_28_bold</font><textcolor>text_primary</textcolor><label>$VAR[MJ_UpNext_Title]</label></control>
\t\t\t{label(440, 130, 408, 24, "mono_14", "text_secondary", "$VAR[MJ_UpNext_Sub]")}
\t\t\t<control type="progress" id="5000">
\t\t\t\t<left>440</left><top>170</top><width>408</width><height>4</height>
\t\t\t\t<texturebg colordiffuse="hairline_strong">common/white.png</texturebg><midtexture colordiffuse="{ACCENT}">common/white.png</midtexture>
\t\t\t</control>
\t\t\t<control type="grouplist">
\t\t\t\t<left>440</left><top>192</top><width>408</width><height>48</height>
\t\t\t\t<orientation>horizontal</orientation><itemgap>16</itemgap>
{pill(11, "$VAR[MJ_UpNext_Yes]")}
{pill(12, "Stop", f"<visible>{UP('next_ep')}</visible><onclick>SetProperty(sd.go.home,1,home)</onclick><onclick>PlayerControl(Stop)</onclick>")}
{pill(10, "$VAR[MJ_UpNext_No]", f"<visible>!{UP('next_ep')}</visible>")}
\t\t\t</control>
\t\t</control>
\t</controls>
</window>
"""


def includes() -> str:
    intro, still = UP("skip_intro"), UP("confirm")

    def var(name: str, *values: tuple[str, str]) -> str:
        return f'\t<variable name="MJ_{name}">\n' + "".join(
            f'\t\t<value{f" condition={chr(34)}{c}{chr(34)}" if c else ""}>{v}</value>\n' for c, v in values) + "\t</variable>"
    T = "Window.Property(tikiskins.{})".format
    shown = "!String.IsEmpty(Window(Home).Property(mj.cover)) + !Player.HasMedia + String.IsEmpty(Window(Home).Property(sd.pov.back))"
    return HEAD.format("Texts of POV's screens, and the cover between POV's windows") + f"""<includes>
{var("Progress_Kicker", (f"String.IsEqual({S('buttons')},true)", "Before it starts"), ("", "Looking for sources"))}
{var("Progress_Sub", (f"!String.IsEmpty({S('sd.episode')})", f"$INFO[{S('sd.episode')}]$INFO[{S('sd.epname')},  ·  ]"), ("", f"$INFO[{S('year')}]"))}
{var("UpNext_Kicker", (intro, "Intro"), (still, "Next up"), ("", "Up next in $INFO[Player.TimeRemaining(mm:ss)]"))}
{var("UpNext_Title", (intro, "Skip the intro?"), (still, "Still watching?"), (f"!String.IsEmpty({T('ep_name')})", f"$INFO[{T('ep_name')}]"), ("", f"$INFO[{T('title')}]"))}
{var("UpNext_Sub", (f"!String.IsEmpty({T('show')})", f"$INFO[{T('show')}]  ·  $INFO[{T('nextep_episode')}]"), ("", f"$INFO[{T('nextep_episode')}]"))}
{var("UpNext_Yes", (intro, "Skip intro"), (still, "Keep going"), ("", "Play now"))}
{var("UpNext_No", (intro, "Not now"), ("", "Stop here"))}
\t<!-- the loading page, over Home and the library while POV changes windows (mj.cover, Timers.xml) -->
\t<include name="MJ_PovCover">
\t\t<control type="group">
\t\t<visible>{shown}</visible>
{page("Play", f"$INFO[{C('poster')}]", "Looking for sources", f"$INFO[{C('title')}]", f"$INFO[{C('facts')}]")}
\t\t{image(COL, LIST_TOP - 3, WR, 4, "hairline_strong")}
\t\t</control>
\t</include>
</includes>
"""


def main() -> None:
    for name, text in (("sources_results.xml", results()), ("progress_media.xml", progress()), ("episodes.xml", upnext()),
                       ("Includes_Pov.xml", includes())):
        (OUT / name).write_text(text)
    root = OUT / "Includes.xml"
    s = root.read_text()
    if "Includes_Pov.xml" not in s:
        root.write_text(s.replace("</includes>", '\t<include file="Includes_Pov.xml"/>\n</includes>'))
    print("wrote sources_results.xml, progress_media.xml, episodes.xml, Includes_Pov.xml - now run tools/make_mj_4k.py")


if __name__ == "__main__":
    main()
