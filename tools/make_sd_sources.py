#!/usr/bin/env python3
"""Generate POV's source picker and loading screen in Six Degrees' own look (skin.sixdegrees.custom).

POV opens these with xbmcgui.WindowXMLDialog("sources_results.xml" / "progress_media.xml", <POV's folder>): Kodi
looks for a file of that name in the active skin first, so the skin's copies replace POV's. The ids and window
properties POV fills are the same as for Passe-partout (see tools/make_pp_sources.py for the full list).

The page is the station page carrying on: the poster in its interchange ring, the title and caption in the same
places (so the hand-off from the station page moves nothing), and POV's copies hanging off a line like the
stations of the map - a dot per copy on one vertical line, the selected copy an ink card. Badges as small
outlined pills (the same matching as Passe-partout's, tools/make_pp_sources.py BADGES).

The hand-off: Play on the station page (POV films) sets pp.play and runs POV; the station page keeps its ring,
title and facts, fades the rest and shows the loading view (PovMorph_* below, used by DialogVideoInfo.xml /
Includes_VideoInfo.xml). POV's loading screen opens on top as a transparent layer (its live text and bar), the
picker over the same picture with its list fading in after 0.3 s. pp.play / pp.hold: Timers.xml.

Colours are $VAR[C_<name>] (night mode, tools/night_colors.py).

Run from the repo root:  python3 tools/make_sd_sources.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape as X

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_pp_sources import BADGES  # noqa: E402  (same matching on POV's details line / release name)

OUT = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i"
LOGOS = "special://profile/addon_data/skin.sixdegrees.custom/badges/"


def C(name: str) -> str:
    return f"$VAR[C_{name}]"


# ---- geometry (the station page: ring 64,162 358x523 / poster 78,176 330x495; text column from 480) ----------
COL, COL_W = 480, 1376
ROW_H, LIST_TOP, ROWS = 96, 380, 7
# The picker and the loading screen on their own (not over the station page) sit UP higher: no wordmark or route
# bar, more room for copies. The geometry above stays the station page's; a slide moves the lot up.
UP = 104
DOT_X = 12                       # the line's dots, relative to the row
CARD_X = 52                      # the selected copy's card starts right of the line
SCALE = 1.12                     # badge widths: caps_20 is a little wider than Passe-partout's cap_16
BADGE_H = 30
GAP = 10


def variables() -> str:
    out = []
    for name, _w, options in BADGES:
        f = [f'\t\t<value condition="{c}">{LOGOS}{file}.png</value>' for _t, file, c in options]
        out.append(f'\t<variable name="PovBadge_{name}_Logo">\n' + "\n".join(f) + "\n\t</variable>")
        out.append(f'\t<expression name="PovBadge_{name}_Any">' + " | ".join(f"[{c}]" for _t, _f, c in options) + '</expression>')
    return "\n".join(out)


def text_width(text: str) -> int:
    """caps_20: about 14.6 px a character (9 a space) + 28 padding"""
    return round(sum(9 if ch == " " else 14.6 for ch in text) + 28)


def badge_strip(left: int, top: int, on: bool) -> str:
    """Text badges: fixed columns (a grouplist or button in a list layout is evaluated against the selected item,
    not each row, so nothing can flow), each column as wide as its longest badge, each badge an outlined pill
    sized to its own text and shown when it is its column's first match. Logo badges (sd.logobadges): the
    same columns with the images."""
    ink = C("on_ink") if on else C("ink2")
    edge = C("on_ink") if on else C("hair_strong")
    x, parts = left, []
    for _name, _w, opts in BADGES:
        earlier = []
        for text, _f, cond in opts:
            vis = " + ".join([f"[{cond}]"] + [f"![{c}]" for c in earlier] + ["!Skin.HasSetting(sd.logobadges)"])
            w = text_width(text)
            parts.append(f"""\t\t\t\t\t<control type="group">
\t\t\t\t\t\t<left>{x}</left><top>{top}</top><width>{w}</width><height>{BADGE_H}</height>
\t\t\t\t\t\t<visible>{vis}</visible>
\t\t\t\t\t\t<control type="image"><left>0</left><top>0</top><width>{w}</width><height>{BADGE_H}</height><texture border="12" colordiffuse="{edge}">sd/rr12_o2.png</texture></control>
\t\t\t\t\t\t<control type="label"><left>0</left><top>0</top><width>{w}</width><height>{BADGE_H}</height><align>center</align><aligny>center</aligny><font>caps_20</font><textcolor>{ink}</textcolor><label>{X(text)}</label></control>
\t\t\t\t\t</control>""")
            earlier.append(cond)
        x += max(text_width(t) for t, _f, _c in opts) + GAP
    return "\n".join(parts) + "\n" + logo_strip(left, top, on)


def logo_strip(left: int, top: int, on: bool) -> str:
    x, parts = left, []
    for name, w, _opts in BADGES:
        w = round(w * SCALE)
        parts.append(f"""\t\t\t\t\t<control type="group">
\t\t\t\t\t\t<left>{x}</left><top>{top}</top><width>{w}</width><height>{BADGE_H}</height>
\t\t\t\t\t\t<visible>$EXP[PovBadge_{name}_Any] + Skin.HasSetting(sd.logobadges)</visible>
\t\t\t\t\t\t<control type="image">
\t\t\t\t\t\t\t<left>0</left><top>3</top><width>{w}</width><height>{BADGE_H - 6}</height><aspectratio align="left" aligny="center">keep</aspectratio>
\t\t\t\t\t\t\t<texture colordiffuse="{C('on_ink') if on else C('ink')}">$VAR[PovBadge_{name}_Logo]</texture>
\t\t\t\t\t\t</control>
\t\t\t\t\t</control>""")
        x += w + GAP
    return "\n".join(parts)


FULL = "!String.IsEmpty(ListItem.Property(tikiskins.perform_full_search))"


def row(on: bool, lid: int = 2000) -> str:
    ink = C("on_ink") if on else C("ink")
    body = C("on_ink") if on else C("body")
    soft = C("on_ink") if on else C("ink2")
    card = (f'\t\t\t\t\t<control type="image"><left>{CARD_X}</left><top>6</top><width>{COL_W - CARD_X}</width><height>{ROW_H - 12}</height>'
            f'<texture border="12" colordiffuse="{C("ink")}">sd/rr12.png</texture></control>\n') if on else (
            f'\t\t\t\t\t<control type="image"><left>{CARD_X + 24}</left><top>{ROW_H - 1}</top><width>{COL_W - CARD_X - 24}</width><height>1</height>'
            f'<texture colordiffuse="{C("hair")}">common/white.png</texture></control>\n')
    dot = (f'\t\t\t\t\t<control type="image"><left>{DOT_X}</left><top>{ROW_H // 2 - 13}</top><width>26</width><height>26</height><texture colordiffuse="{C("card")}">sd/disc_26.png</texture></control>\n'
           f'\t\t\t\t\t<control type="image"><left>{DOT_X}</left><top>{ROW_H // 2 - 13}</top><width>26</width><height>26</height><texture colordiffuse="{C("l_lead")}">sd/ring_26_7.png</texture></control>\n')
    if on:
        dot += (f'\t\t\t\t\t<control type="image"><left>{DOT_X + 7}</left><top>{ROW_H // 2 - 6}</top><width>12</width><height>12</height>'
                f'<texture colordiffuse="{C("l_lead")}">sd/disc_14.png</texture></control>\n')
    line = (f'\t\t\t\t\t<control type="image"><left>{DOT_X + 10}</left><top>0</top><width>6</width><height>{ROW_H // 2}</height>'
            f'<texture colordiffuse="{C("l_lead")}">common/white.png</texture><visible>!Integer.IsEqual(ListItem.CurrentItem,1)</visible></control>\n'
            f'\t\t\t\t\t<control type="image"><left>{DOT_X + 10}</left><top>{ROW_H // 2}</top><width>6</width><height>{ROW_H - ROW_H // 2}</height>'
            f'<texture colordiffuse="{C("l_lead")}">common/white.png</texture><visible>!Integer.IsEqual(ListItem.CurrentItem,Container({lid}).NumItems)</visible></control>\n')
    return f"""{line}{card}{dot}\t\t\t\t\t<control type="group">
\t\t\t\t\t\t<visible>!{FULL}</visible>
\t\t\t\t\t\t<control type="label"><left>{CARD_X + 32}</left><top>12</top><width>170</width><height>42</height><aligny>center</aligny><font>xb_30</font><textcolor>{ink}</textcolor><label>$INFO[ListItem.Property(tikiskins.quality)]</label></control>
\t\t\t\t\t\t<control type="label"><left>{CARD_X + 32}</left><top>54</top><width>170</width><height>28</height><aligny>center</aligny><font>caps_20</font><textcolor>{soft}</textcolor><label>$INFO[ListItem.Property(tikiskins.provider)]</label></control>
\t\t\t\t\t\t<control type="label"><left>{CARD_X + 210}</left><top>12</top><width>660</width><height>36</height><aligny>center</aligny><font>reg_22</font><textcolor>{body}</textcolor><label>$INFO[ListItem.Property(tikiskins.name)]</label></control>
\t\t\t\t\t\t<control type="label"><left>{CARD_X + 880}</left><top>12</top><width>{COL_W - CARD_X - 880 - 28}</width><height>36</height><align>right</align><aligny>center</aligny><font>caps_20</font><textcolor>{soft}</textcolor><label>$INFO[ListItem.Property(tikiskins.size_label)]$INFO[ListItem.Property(tikiskins.source_type),  ·  ]$INFO[ListItem.Property(tikiskins.source_site),  ·  ]</label></control>
{badge_strip(CARD_X + 210, 52, on)}
\t\t\t\t\t</control>
\t\t\t\t\t<control type="label">
\t\t\t\t\t\t<left>{CARD_X + 32}</left><top>0</top><width>{COL_W - CARD_X - 64}</width><height>{ROW_H}</height><aligny>center</aligny>
\t\t\t\t\t\t<font>caps_21</font><textcolor>{ink}</textcolor><label>$INFO[ListItem.Property(tikiskins.start_full_scrape)]</label>
\t\t\t\t\t\t<visible>{FULL}</visible>
\t\t\t\t\t</control>"""


def results_list(lid: int, style: str) -> str:
    return f"""\t\t<control type="fixedlist" id="{lid}">
\t\t\t<left>{COL}</left><top>{LIST_TOP}</top><width>{COL_W}</width><height>{ROW_H * ROWS}</height>
\t\t\t<orientation>vertical</orientation>
\t\t\t<focusposition>0</focusposition>
\t\t\t<movement>{ROWS - 1}</movement>
\t\t\t<scrolltime tween="cubic" easing="out">260</scrolltime>
\t\t\t<visible>String.StartsWith(Window.Property(tikiskins.window_style),{style})</visible>
\t\t\t<itemlayout width="{COL_W}" height="{ROW_H}">
{row(False, lid)}
\t\t\t</itemlayout>
\t\t\t<focusedlayout width="{COL_W}" height="{ROW_H}">
{row(True, lid)}
\t\t\t</focusedlayout>
\t\t</control>"""


def ring(poster: str, title: str) -> str:
    """(No fade-in: these windows open one after another over the same poster, and a fade dimmed it each time.)
    The station page's poster in its ring (St_Poster), same place and size: 5 px ring, 6 px gap, radii 17 / 12 / 6."""
    return f"""\t\t<control type="image"><left>-8</left><top>112</top><width>502</width><height>667</height><texture border="100" colordiffuse="{C('shadow')}">sd/shadow_big.png</texture></control>
\t\t<control type="image"><left>67</left><top>165</top><width>352</width><height>517</height><texture border="22" colordiffuse="{C('ground')}">sd/ring_card_fill.png</texture></control>
\t\t<control type="image"><left>67</left><top>165</top><width>352</width><height>517</height><texture border="22" colordiffuse="{C('ink')}">sd/ring_card.png</texture></control>
\t\t<control type="image"><left>78</left><top>176</top><width>330</width><height>495</height><texture diffuse="sd/mask_330x495.png" colordiffuse="{C('wash')}">common/white.png</texture></control>
\t\t<control type="label"><left>98</left><top>196</top><width>290</width><height>160</height><font>xb_28</font><textcolor>{C('ink2')}</textcolor><align>left</align><aligny>top</aligny><label>{title}</label><wrapmultiline>true</wrapmultiline></control>
\t\t<control type="image"><left>78</left><top>176</top><width>330</width><height>495</height><aspectratio>scale</aspectratio><fadetime>0</fadetime><texture background="true" diffuse="sd/mask_330x495.png">{poster}</texture></control>"""


def title(label: str, probe_id: int) -> str:
    """The station page's title (St_Text): disp_84, or disp_60 when it needs two lines (measured by a textbox)."""
    return f"""\t\t<control type="textbox" id="{probe_id}"><left>480</left><top>200</top><width>1376</width><height>96</height><font>disp_84</font><textcolor>clear</textcolor><label>{label}</label></control>
\t\t<control type="label"><left>476</left><top>196</top><width>1380</width><height>104</height><font>disp_84</font><textcolor>{C('ink')}</textcolor><align>left</align><aligny>center</aligny><label>{label}</label><visible>!Integer.IsGreater(Container({probe_id}).NumPages,1)</visible></control>
\t\t<control type="label"><left>478</left><top>210</top><width>1380</width><height>80</height><font>disp_60</font><textcolor>{C('ink')}</textcolor><align>left</align><aligny>center</aligny><label>{label}</label><visible>Integer.IsGreater(Container({probe_id}).NumPages,1)</visible></control>"""


def caption(text: str) -> str:
    return (f'\t\t<control type="label"><left>480</left><top>168</top><width>1376</width><height>30</height><font>caps_21</font>'
            f'<textcolor>{C("ink2")}</textcolor><align>left</align><aligny>top</aligny><label>{text}</label></control>')


def facts(text: str, ep: str | None = None, rest_on_ep: bool = True) -> str:
    """the line under the title; for an episode (ep: the properties' prefix, e.g. "Window.Property(tikiskins.sd", set
    by plugin.video.ppgrid/sd_pov_hooks.py) it starts with the episode - "S6 E5  ·  Jaipur Aviv" - and the rest follows
    in grey (rest_on_ep) or goes"""
    plain = (f'\t\t<control type="label"><left>480</left><top>308</top><width>1376</width><height>40</height><font>semi_26</font>'
             f'<textcolor>{C("ink")}</textcolor><label>{text}</label>{"" if not ep else f"<visible>String.IsEmpty({ep}.episode))</visible>"}</control>')
    if not ep:
        return plain

    def lab(t: str, col: str, vis: str) -> str:
        return (f'<control type="label"><width>auto</width><height>40</height><font>semi_26</font><textcolor>{C(col)}</textcolor>'
                               f'<label>{t}</label><visible>{vis}</visible></control>')

    on = f"!String.IsEmpty({ep}.episode))"
    rest = (lab("  ·  ", "ink2", on) + lab(text, "ink2", on)) if rest_on_ep else ""
    return (plain + f'\n\t\t<control type="grouplist"><left>480</left><top>308</top><width>1376</width><height>40</height>'
            f'<orientation>horizontal</orientation><itemgap>0</itemgap>'
            + lab(f"$INFO[{ep}.episode)]$INFO[{ep}.epname),  ·  ,]", "ink", on) + rest + '</control>')


def loading_view() -> str:
    """"Looking for copies..." and the line it travels along (the bar POV drives sits on top of the track)."""
    return f"""\t\t\t<control type="group">
\t\t\t\t<control type="label"><left>{COL}</left><top>392</top><width>{COL_W}</width><height>44</height><aligny>center</aligny><font>semi_30</font><textcolor>{C('ink2')}</textcolor><label>Looking for sources…</label></control>
\t\t\t\t<control type="image"><left>{COL}</left><top>456</top><width>{COL_W}</width><height>8</height><texture border="4,0,4,0" colordiffuse="{C('hair')}">sd/line_h8.png</texture></control>
\t\t\t</control>"""


CLOCK = (f'\t\t<control type="label"><left>1500</left><top>64</top><width>356</width><height>48</height><font>xb_30</font>'
         f'<textcolor>{C("ink")}</textcolor><align>right</align><label>$INFO[System.Time]</label></control>')


def page(cap: str, title_label: str, facts_label: str, poster: str, probe: int, ep: str | None = None,
         rest_on_ep: bool = True) -> str:
    """the page's own picture (background and clock outside the moving group: see main)"""
    return f"""{ring(poster, title_label)}
{caption(cap)}
{title(title_label, probe)}
{facts(facts_label, ep, rest_on_ep)}"""


# ---- the hand-off from the station page -------------------------------------------------------------------------
MORPH = ("[String.IsEqual(Window(Home).Property(pp.play),1) | String.IsEqual(Window(Home).Property(pp.hold),1)"
         " | Window.IsVisible(progress_media.xml) | Window.IsVisible(sources_results.xml)] + !Player.HasMedia"
         # only over the station page: played from elsewhere (Home's Continue Watching), POV's windows draw themselves
         " + Window.IsVisible(movieinformation)"
         # backed out of the copies list (plugin.video.ppgrid/sd_pov_hooks.py): the way back shows no loading view
         " + String.IsEmpty(Window(Home).Property(sd.pov.back))")


def morph_includes() -> str:
    return f"""\t<expression name="PovMorph">{MORPH}</expression>
\t<include name="PovMorph_Hide">
\t\t<animation effect="fade" start="100" end="0" time="200" condition="$EXP[PovMorph]" reversible="true">Conditional</animation>
\t</include>
\t<!-- the loading view drawn by the station page (ListItem = the film); ring, title and facts stay -->
\t<include name="PovMorph_Info">
\t\t<control type="group">
\t\t\t<visible>$EXP[PovMorph]</visible>
\t\t\t<animation effect="fade" start="0" end="100" time="200" delay="120">Visible</animation>
\t\t\t<animation effect="fade" start="100" end="0" time="160">Hidden</animation>
\t{caption('Station  ·  looking for sources')}
{loading_view()}
\t\t</control>
\t</include>"""


def cover_include() -> str:
    """Home's cover while POV plays something chosen on Home (Continue Watching): POV closes a window a moment
    before it opens the next, and without the station page underneath Home showed through for a few frames. The
    cover is POV's loading screen as it looks on its own (UP higher), from sd.cw.* (set by the tile); it stays until
    playback starts or POV has shown nothing for a few seconds (Timers.xml: sd_playcover, tools/make_sd_hub.py)."""
    H = "Window(Home).Property"
    return f"""\t<include name="PovCover">
\t\t<control type="group">
\t\t\t<visible>!String.IsEmpty({H}(sd.playcover)) + !Player.HasMedia + String.IsEmpty({H}(sd.pov.back))</visible>
\t\t<include>SD_Background</include>
{CLOCK}
\t\t<control type="group">
\t\t<animation effect="slide" start="0,0" end="0,-{UP}" time="0" condition="true">Conditional</animation>
{ring(f"$INFO[{H}(sd.cw.poster)]", f"$INFO[{H}(sd.cw.title)]")}
{title(f"$INFO[{H}(sd.cw.title)]", 9703)}
\t\t<control type="group"><visible>!Window.IsVisible(progress_media.xml) + !Window.IsVisible(sources_results.xml)</visible>
{caption("Station  ·  looking for sources")}
{facts(f"$INFO[{H}(sd.cw.facts)]")}
{loading_view()}
\t\t</control>
\t\t</control>
\t\t</control>
\t</include>"""


def main() -> None:
    W = "Window.Property"
    results = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_sources.py - edit that script, not this file.
	POV's source picker in Six Degrees' look (Kodi uses the skin's copy over POV's). -->
<window>
	<defaultcontrol always="true">2000</defaultcontrol>
	<!-- no open / close effect: it opens over the same picture (the station page in its loading view) -->
	<onunload>ClearProperty(pp.play,home)</onunload>
	<onunload>ClearProperty(pp.hold,home)</onunload>
	<controls>
\t\t<include>SD_Background</include>
{CLOCK}
\t\t<control type="group">
\t\t<animation effect="slide" start="0,0" end="0,-{UP}" time="0" condition="true">Conditional</animation>
\t\t<!-- opened over the station page: from its places up to these -->
\t\t<animation type="WindowOpen" condition="Window.IsVisible(movieinformation) + !Skin.HasSetting(sixdegrees.reducemotion)"><effect type="slide" start="0,{UP}" end="0,0" time="320" tween="cubic" easing="out"/></animation>
{page("Station  ·  choose a source", f"$INFO[{W}(tikiskins.title)]",
      f"$INFO[{W}(tikiskins.total_results),, sources]$INFO[{W}(tikiskins.scrape_time),  ·  found in , s]  ·  best first",
      "$VAR[PovPoster_results]", 9701, ep=f"{W}(tikiskins.sd")}
\t\t<control type="group">
\t\t\t<animation effect="fade" start="100" end="0" time="200" delay="300">WindowOpen</animation>
{loading_view()}
\t\t</control>
\t\t<control type="group">
\t\t\t<animation effect="fade" start="0" end="100" time="200" delay="300">WindowOpen</animation>
{results_list(2000, "list")}
{results_list(2001, "infolist")}
{results_list(2002, "widelist")}
\t\t\t<control type="label">
\t\t\t\t<left>{COL}</left><top>{LIST_TOP + ROW_H * ROWS + 22}</top><width>{COL_W}</width><height>36</height><align>right</align><font>semi_24</font><textcolor>{C('ink2')}</textcolor>
\t\t\t\t<label>$INFO[Container(2000).CurrentItem]$INFO[Container(2000).NumItems, of ]</label>
\t\t\t\t<visible>Control.IsVisible(2000)</visible>
\t\t\t</control>
\t\t</control>
\t\t</control>
\t</controls>
</window>
"""
    P = "Window.Property(tikiskins.source_progress"

    def pill(bid: int, label: str, x: int) -> str:
        return f"""\t\t\t<control type="button" id="{bid}">
\t\t\t\t<left>{x}</left><top>0</top><width>300</width><height>64</height>
\t\t\t\t<font>semi_22</font><textcolor>{C('ink')}</textcolor><focusedcolor>{C('on_ink')}</focusedcolor><align>center</align><aligny>center</aligny>
\t\t\t\t<texturefocus border="32" colordiffuse="{C('ink')}">sd/pill_64.png</texturefocus>
\t\t\t\t<texturenofocus border="32" colordiffuse="{C('hair_strong')}">sd/pill_64_o3.png</texturenofocus>
\t\t\t\t<label>{label}</label>
\t\t\t\t<onleft>{10 if bid == 11 else 11}</onleft><onright>{10 if bid == 11 else 11}</onright>
\t\t\t</control>"""
    progress = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_sources.py - edit that script, not this file.
	POV's loading screen (and its questions, e.g. resume) in Six Degrees' look. -->
<window>
	<defaultcontrol always="true">10</defaultcontrol>
	<!-- no open / close effect; after it closes, pp.hold keeps the station page's loading view until the picker opens -->
	<onunload>SetProperty(pp.hold,1,home)</onunload>
	<controls>
\t\t<control type="group">
\t\t\t<visible>!$EXP[PovMorph]</visible>
\t\t\t<include>SD_Background</include>
{CLOCK}
\t\t</control>
\t\t<control type="group">
\t\t<animation effect="slide" start="0,0" end="0,-{UP}" time="0" condition="!$EXP[PovMorph]">Conditional</animation>
\t\t<control type="group">
\t\t\t<visible>!$EXP[PovMorph]</visible>
{page("Station  ·  looking for sources", f"$INFO[{P}.title)]", f"$INFO[{P}.year)]", "$VAR[PovPoster_progress]", 9702, ep=f"{P}.sd", rest_on_ep=False)}
\t\t\t<control type="label"><left>{COL}</left><top>392</top><width>{COL_W}</width><height>44</height><aligny>center</aligny><font>semi_30</font><textcolor>{C('ink2')}</textcolor><label>Looking for sources…</label><visible>!String.IsEqual({P}.buttons),true)</visible></control>
\t\t\t<control type="image"><left>{COL}</left><top>456</top><width>{COL_W}</width><height>8</height><texture border="4,0,4,0" colordiffuse="{C('hair')}">sd/line_h8.png</texture><visible>!String.IsEqual({P}.buttons),true)</visible></control>
\t\t</control>
\t\t<control type="progress" id="5000">
\t\t\t<left>{COL}</left><top>456</top><width>{COL_W}</width><height>8</height>
\t\t\t<texturebg border="4,0,4,0" colordiffuse="clear">sd/line_h8.png</texturebg>
\t\t\t<midtexture border="4,0,4,0" colordiffuse="{C('l_lead')}">sd/line_h8.png</midtexture>
\t\t\t<visible>!String.IsEqual({P}.buttons),true)</visible>
\t\t</control>
\t\t<!-- POV's own text (totals by quality, who is still looking) -->
\t\t<control type="textbox" id="2000">
\t\t\t<left>{COL}</left><top>492</top><width>{COL_W}</width><height>280</height>
\t\t\t<font>reg_24</font><textcolor>{C('body')}</textcolor>
\t\t</control>
\t\t<control type="group">
\t\t\t<left>{COL}</left><top>800</top>
\t\t\t<visible>String.IsEqual({P}.buttons),true)</visible>
{pill(10, f"$INFO[{P}.true_button)]", 0)}
{pill(11, f"$INFO[{P}.false_button)]", 320)}
\t\t</control>
\t\t</control>
\t</controls>
</window>
"""
    includes = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_sources.py - edit that script, not this file. Badges of the source picker and the
     station page's hand-off to it. -->
<includes>
{variables()}
{morph_includes()}
{cover_include()}
\t<!-- POV's windows over Home's cover: the cover's poster (already loaded, so no empty card while it loads) -->
\t<variable name="PovPoster_results"><value condition="!String.IsEmpty(Window(Home).Property(sd.playcover))">$INFO[Window(Home).Property(sd.cw.poster)]</value><value>$INFO[Window.Property(tikiskins.poster)]</value></variable>
\t<variable name="PovPoster_progress"><value condition="!String.IsEmpty(Window(Home).Property(sd.playcover))">$INFO[Window(Home).Property(sd.cw.poster)]</value><value>$INFO[Window.Property(tikiskins.source_progress.poster)]</value></variable>
</includes>
"""
    (OUT / "sources_results.xml").write_text(results)
    (OUT / "progress_media.xml").write_text(progress)
    (OUT / "Includes_PovSources.xml").write_text(includes)
    print("wrote sources_results.xml, progress_media.xml, Includes_PovSources.xml")


if __name__ == "__main__":
    main()
