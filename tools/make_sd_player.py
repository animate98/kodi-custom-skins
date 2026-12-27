#!/usr/bin/env python3
"""Six Degrees Custom's player: the OSD's option icons (1080i/VideoOSD.xml, between the BEGIN / END marks) and the
Episodes and Sources panels (1080i/sd_episodes.xml, sd_sources.xml), opened by plugin.video.ppgrid/sd_player.py.

The options are round icons like the transport ones at the left; the one in focus says its name and its choice in the
line above the row. Episodes and Sources show only while POV plays and has them (Window(Home) sd.osd.*).
Panels (Episodes, Sources and Kodi's own Subtitles, Audio, Video - Dlg_SettingsPanel, DialogSettings.xml): one floating
card at the right, the player stats page's 90% ground; the picture stays clear at the left. Up / Down, OK picks, Back
returns to the controls, on the button it was opened from.

Run from the repo root:  python3 tools/make_sd_player.py   (then tools/make_sd_4k.py)
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIN = ROOT / "skin.sixdegrees.custom"
OUT = SKIN / "1080i"
BEGIN, END = "<!-- BEGIN make_sd_player.py -->", "<!-- END make_sd_player.py -->"
H = "Window(Home).Property"


def C(n: str) -> str:
    return f"$VAR[C_{n}]"


# (id, icon, name, the choice, action, shown)


# the controls stay open behind the panel: Back returns to them
def OPEN(cmd: str) -> list[str]:
    return [f"SetProperty(sd.osd.cmd,{cmd},home)"]


BUTTONS = [
    (70060, "episodes", "Episodes", "", OPEN("episodes"), f"!String.IsEmpty({H}(sd.osd.episodes))"),
    (70061, "sources", "Sources", f"$INFO[{H}(sd.osd.sources)]", OPEN("sources"), f"!String.IsEmpty({H}(sd.osd.sources))"),
    (70046, "subtitles", "$LOCALIZE[31127]", "$VAR[OSD_SubtitleValue]", ["ActivateWindow(osdsubtitlesettings)"], "Player.HasVideo"),
    (70049, "audio", "$LOCALIZE[31128]", "$VAR[OSD_AudioValue]", ["ActivateWindow(osdaudiosettings)"], "true"),
    (70048, "video", "$LOCALIZE[31349]", "$LOCALIZE[31350]", ["ActivateWindow(osdvideosettings)"], "Player.HasVideo"),
    (70043, "info", "$LOCALIZE[31351]", "$LOCALIZE[31352]", ["Action(Info,fullscreenvideo)"], "true"),
    (70051, "stats", "$LOCALIZE[31353]", "$LOCALIZE[31354]", ["Action(PlayerProcessInfo)"], "true"),
]


# Built like the station page's Play button: a fixed-size button that only takes the focus, with its picture and words
# placed on it as their own pieces. Unfocused, an option is a circle; in focus, a pill as wide as its name (measured
# here: names don't change), with the focus ring around it. The pill reaches past the circle's slot to the right; a
# spacer that shows only then makes the row that much wider, so nothing is covered (the row is aligned right: the
# options before it move left).
NAMES = {70060: "Episodes", 70061: "Sources", 70046: "Subtitles", 70049: "Audio", 70048: "Video", 70043: "Info",
         70051: "Stats"}
ICON_X, TEXT_X, PAD_R = 18, 56, 24     # the icon's left, the words' left, room after the words (all in the circle's units)


def name_width(name: str) -> int:
    from PIL import ImageFont
    font = ImageFont.truetype(str(SKIN / "fonts/SixDegreesText-ExtraBold.ttf"), 24)
    return int(font.getlength(name) + 0.999) + 2


def row() -> str:
    out = []
    for n, (cid, icon, _name, _value, acts, vis) in enumerate(BUTTONS):
        left = BUTTONS[n - 1][0] if n else 70044
        right = BUTTONS[n + 1][0] if n + 1 < len(BUTTONS) else 602
        clicks = "".join(f"<onclick>{a}</onclick>" for a in acts)
        name = NAMES[cid]
        tw = name_width(name)
        pw = TEXT_X + tw + PAD_R          # the pill in focus
        on, off = f"Control.HasFocus({cid})", f"!Control.HasFocus({cid})"

        def pic(ink: str, cond: str) -> str:
            return (f'<control type="image"><left>{ICON_X}</left><top>18</top><width>28</width><height>28</height>'
                                 f'<texture colordiffuse="{C(ink)}">icons/osd_{icon}.png</texture><visible>{cond}</visible></control>')

        out.append(
            f'<control type="group"><left>9</left><top>9</top><width>64</width><height>64</height><visible>{vis}</visible>'
            f'<control type="button" id="{cid}"><left>0</left><top>0</top><width>64</width><height>64</height><label></label>'
            f'<texturefocus /><texturenofocus />{clicks}'
            f'<onleft>{left}</onleft><onright>{right}</onright><onup>87</onup><ondown>noop</ondown></control>'
            f'<control type="image"><left>0</left><top>0</top><width>64</width><height>64</height>'
            f'<texture border="32" colordiffuse="{C("hair_strong")}">sd/pill_64_o3.png</texture><visible>{off}</visible></control>'
            f'<control type="image"><left>0</left><top>0</top><width>{pw}</width><height>64</height>'
            f'<texture border="32" colordiffuse="{C("ink")}">sd/pill_64.png</texture><visible>{on}</visible></control>'
            f'<control type="image"><left>-9</left><top>-9</top><width>{pw + 18}</width><height>82</height>'
            f'<texture border="41" colordiffuse="{C("ink")}">sd/pill_82_ring.png</texture><visible>{on}</visible></control>'
            f'{pic("card", on)}{pic("ink", off)}'
            f'<control type="label"><left>{TEXT_X}</left><top>0</top><width>{tw}</width><height>64</height><aligny>center</aligny>'
            f'<font>xb_24</font><textcolor>{C("on_ink")}</textcolor><label>{name}</label><visible>{on}</visible></control>'
            f'</control>'
            f'<control type="image"><description>room for the pill</description><left>-5</left><top>0</top><width>{pw - 64}</width><height>82</height>'
            f'<texture /><visible>[{vis}] + {on}</visible></control>')
    return (f'{BEGIN}\n<!-- the options: circles with an icon; the one in focus a pill with its name, built like the Play button -->\n'
            '<control type="grouplist">\n<left>94</left><top>927</top><width>1746</width><height>82</height>\n'
            '<orientation>horizontal</orientation><align>right</align><itemgap>5</itemgap><usecontrolcoords>true</usecontrolcoords>\n'
            + "\n".join(out) +
            '\n<control type="image"><description>room for the last focus ring</description><width>9</width><height>82</height><texture /></control>\n'
            f'</control>\n{END}')


# ---- panels ----------------------------------------------------------------------------------------------------------
PX, PY, PW, PH = 1200, 64, 656, 952
LIST_Y, LIST_H = 108, 820
IW = PW - 48


def now(on: bool) -> str:
    ink = "on_ink" if on else "ink"
    return f'<textcolor>{C(ink)}</textcolor>'


def focus_card(h: int) -> str:
    return (f'<control type="image"><left>0</left><top>4</top><width>{IW}</width><height>{h - 8}</height>'
            f'<texture border="12" colordiffuse="{C("ink")}">sd/rr12.png</texture></control>')


def dot(on: bool, x: int, y: int) -> str:
    """the one playing: a station dot"""
    return (f'<control type="image"><left>{x}</left><top>{y}</top><width>22</width><height>22</height>'
            f'<texture colordiffuse="{C("card") if on else C("l_lead")}">sd/disc_22.png</texture>'
            f'<visible>String.IsEqual(ListItem.Property(now),1)</visible></control>')


EH = 117


def episode(on: bool) -> str:
    ink, ink2 = (C("on_ink"), C("on_ink")) if on else (C("ink"), C("ink2"))
    mask = "sd/tile_fill_160x90_2x.png"
    return (
        (focus_card(EH) if on else "")
        + f'<control type="image"><left>14</left><top>13</top><width>160</width><height>90</height><texture diffuse="{mask}" colordiffuse="{C("wash")}">common/white.png</texture></control>'
        f'<control type="image"><left>14</left><top>13</top><width>160</width><height>90</height><aspectratio>stretch</aspectratio><fadetime>{0 if on else 120}</fadetime><texture{"" if on else " background=" + chr(34) + "true" + chr(34)} diffuse="{mask}">$INFO[ListItem.Art(thumb)]</texture></control>'
        f'<control type="label"><left>194</left><top>22</top><width>330</width><height>28</height><font>semi_20</font><textcolor>{ink2}</textcolor><label>$INFO[ListItem.Property(facts)]$VAR[Player_Now]</label></control>'
        f'<control type="label"><left>194</left><top>52</top><width>{IW - 194 - 60}</width><height>36</height><font>semi_24</font><textcolor>{ink}</textcolor><scroll>{"true" if on else "false"}</scroll><label>$INFO[ListItem.Label]</label></control>'
        f'<control type="image"><left>{IW - 44}</left><top>47</top><width>22</width><height>22</height><texture colordiffuse="{ink}">sd/check_glyph.png</texture><visible>String.IsEqual(ListItem.Property(watched),1)</visible></control>'
        + dot(on, IW - 44, 47))


SH = 102


def source(on: bool) -> str:
    ink, ink2 = (C("on_ink"), C("on_ink")) if on else (C("ink"), C("ink2"))
    return (
        (focus_card(SH) if on else "")
        + f'<control type="label"><left>18</left><top>0</top><width>104</width><height>{SH}</height><aligny>center</aligny><font>xb_26</font><textcolor>{ink}</textcolor><label>[UPPERCASE]$INFO[ListItem.Property(quality)][/UPPERCASE]</label></control>'
        f'<control type="label"><left>130</left><top>18</top><width>{IW - 130 - 60}</width><height>34</height><font>semi_22</font><textcolor>{ink}</textcolor><scroll>{"true" if on else "false"}</scroll><label>$INFO[ListItem.Label]</label></control>'
        f'<control type="label"><left>130</left><top>54</top><width>{IW - 130 - 60}</width><height>30</height><font>reg_20</font><textcolor>{ink2}</textcolor><label>$VAR[Player_NowFirst]$INFO[ListItem.Property(facts)]</label></control>'
        + dot(on, IW - 44, 40))


OPEN_ANIM = ('<animation type="WindowOpen" reversible="false"><effect type="fade" start="0" end="100" time="200"/>'
             '<effect type="slide" start="48,0" end="0,0" time="240" tween="cubic" easing="out"/></animation>'
             '<animation type="WindowClose" reversible="false"><effect type="fade" start="100" end="0" time="140"/></animation>')


def card() -> str:
    """the panels' card: the stats page's ground, 90%"""
    return (f'<control type="image"><left>0</left><top>0</top><width>{PW}</width><height>{PH}</height>'
            f'<animation effect="fade" start="90" end="90" time="0" condition="true">Conditional</animation>'
            f'<texture border="20" colordiffuse="{C("ground")}">sd/rr20.png</texture></control>')


def head(title: str, count: str = "") -> str:
    more = (f'<control type="label"><top>3</top><width>auto</width><height>52</height><aligny>center</aligny><font>semi_26</font>'
            f'<textcolor>{C("ink2")}</textcolor><label>{count}</label></control>') if count else ""
    return (f'<control type="grouplist"><left>38</left><top>30</top><width>580</width><height>52</height><orientation>horizontal</orientation>'
            f'<itemgap>16</itemgap><usecontrolcoords>true</usecontrolcoords>'
            f'<control type="label"><width>auto</width><height>52</height><aligny>center</aligny><font>xb_34</font><textcolor>{C("ink")}</textcolor><label>{title}</label></control>{more}</control>')


RH = 76     # a row of Subtitles / Audio / Video


def settings_panel() -> str:
    """Kodi's Subtitles / Audio / Video dialogs in the same card (DialogSettings.xml; ids: heading 2, rows 5, their
    templates 7-15, scrollbar 60; no Close button: Back, as in the other panels)"""
    look = (f'<width>{IW}</width><height>{RH}</height><font>semi_24</font><textcolor>{C("ink2")}</textcolor>'
            f'<focusedcolor>{C("on_ink")}</focusedcolor><disabledcolor>{C("ink3")}</disabledcolor><invalidcolor>{C("l_dir")}</invalidcolor>'
            f'<selectedcolor>{C("ink")}</selectedcolor><textoffsetx>18</textoffsetx><aligny>center</aligny><pulseonselect>false</pulseonselect>'
            f'<texturefocus border="12" colordiffuse="{C("ink")}">sd/rr12.png</texturefocus><include content="Dlg_Tex_RowRule"/>')
    rows = "\n".join(f'\t\t\t<control type="{t}" id="{i}">{look}{x}</control>' for i, t, x in (
        (7, "button", ""), (8, "radiobutton", "<radiowidth>24</radiowidth><radioheight>24</radioheight>"), (9, "spincontrolex", ""),
        (12, "edit", ""), (13, "sliderex", "<sliderwidth>140</sliderwidth><sliderheight>4</sliderheight>"), (15, "colorbutton", "")))
    return f'''	<variable name="Player_PanelTitle">
		<value condition="Window.IsActive(osdsubtitlesettings)">$LOCALIZE[31127]</value>
		<value condition="Window.IsActive(osdaudiosettings)">$LOCALIZE[31128]</value>
		<value>$LOCALIZE[31349]</value>
	</variable>
	<!-- hidden while the offset slider is up, so the picture stays clear -->
	<include name="Dlg_SettingsPanel">
		<control type="group">
			<visible>!Window.IsVisible(sliderdialog)</visible>
			<include>Anim_FadeVisible</include>
			<control type="group">
			<left>{PX}</left><top>{PY}</top><width>{PW}</width><height>{PH}</height>
			{OPEN_ANIM}
			{card()}
			{head("$VAR[Player_PanelTitle]")}
			<control type="label" id="2"><description>Kodi's own heading, not shown</description><left>0</left><top>-200</top><width>10</width><height>10</height><font>semi_20</font></control>
			<control type="grouplist" id="5">
				<left>24</left><top>{LIST_Y}</top><width>{IW}</width><height>{RH * 10}</height><itemgap>0</itemgap><pagecontrol>60</pagecontrol>
				<onleft>noop</onleft><onright>noop</onright><onup>5</onup><ondown>5</ondown>
			</control>
{rows}
			<control type="image" id="11"><width>{IW}</width><height>2</height><texture colordiffuse="{C("hair_strong")}">common/white.png</texture></control>
			<control type="label" id="14"><width>{IW}</width><height>56</height><textoffsetx>18</textoffsetx><font>caps_20</font><textcolor>{C("ink")}</textcolor><aligny>center</aligny></control>
			<control type="scrollbar" id="60"><left>640</left><top>{LIST_Y}</top><width>2</width><height>{RH * 10}</height><orientation>vertical</orientation><texturesliderbackground colordiffuse="{C("wash")}">common/white.png</texturesliderbackground><texturesliderbar colordiffuse="{C("hair_strong")}">common/white.png</texturesliderbar><texturesliderbarfocus colordiffuse="{C("hair_strong")}">common/white.png</texturesliderbarfocus></control>
			<control type="textbox"><left>42</left><top>878</top><width>572</width><height>60</height><font>reg_20</font><textcolor>{C("ink2")}</textcolor><label>$LOCALIZE[31266]</label><visible>Window.IsActive(osdaudiosettings) | Window.IsActive(osdsubtitlesettings)</visible></control>
			</control>
		</control>
	</include>
'''


def panel(item: Callable, h: int) -> str:
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_player.py - edit that script, not this file. Opened by plugin.video.ppgrid/sd_player.py -->
<window>
	<defaultcontrol always="true">2000</defaultcontrol>
	<controls>
		<control type="group">
			<left>{PX}</left><top>{PY}</top><width>{PW}</width><height>{PH}</height>
			{OPEN_ANIM}
			{card()}
			{head("$INFO[Window.Property(sd.title)]", "$INFO[Window.Property(sd.count)]")}
			<control type="label"><left>240</left><top>30</top><width>378</width><height>52</height><align>right</align><aligny>center</aligny><font>semi_20</font><textcolor>{C("ink")}</textcolor><label>$INFO[Window.Property(sd.status)]</label></control>
			<control type="list" id="2000">
				<left>24</left><top>{LIST_Y}</top><width>{IW}</width><height>{LIST_H // h * h}</height>
				<orientation>vertical</orientation><scrolltime tween="cubic" easing="out">200</scrolltime>
				<onleft>noop</onleft><onright>noop</onright>
				<itemlayout width="{IW}" height="{h}">{item(False)}</itemlayout>
				<focusedlayout width="{IW}" height="{h}">{item(True)}</focusedlayout>
			</control>
		</control>
	</controls>
</window>
'''


def INCLUDES() -> str:
    return '''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_player.py - edit that script, not this file. -->
<includes>
	<variable name="Player_Now">
		<value condition="String.IsEqual(ListItem.Property(now),1)">  ·  playing</value>
		<value></value>
	</variable>
	<variable name="Player_NowFirst">
		<value condition="String.IsEqual(ListItem.Property(now),1)">Playing  ·  </value>
		<value></value>
	</variable>
''' + settings_panel() + "</includes>\n"


# ---- icons: 112 px for 28 units (2x what the 4K screen shows), drawn at 8x ---------------------------------------
def icons() -> None:
    from PIL import Image, ImageDraw
    N, K = 112, 8
    S = N * K
    u = S / 28

    def new() -> tuple[Image.Image, ImageDraw.ImageDraw]:
        im = Image.new("L", (S, S), 0)
        return im, ImageDraw.Draw(im)

    def save(im: Image.Image, name: str) -> None:
        a = im.resize((N, N), Image.LANCZOS)
        out = Image.new("RGBA", (N, N), (255, 255, 255, 0))
        out.putalpha(a)
        out.save(SKIN / f"media/icons/osd_{name}.png")

    def rr(d: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float, r: float, fill: int = 255) -> None:
        d.rounded_rectangle([x0 * u, y0 * u, x1 * u, y1 * u], r * u, fill=fill)

    def line(d: ImageDraw.ImageDraw, pts: list[tuple[float, float]], w: float, fill: int = 255) -> None:
        d.line([(x * u, y * u) for x, y in pts], fill=fill, width=round(w * u), joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse([(x - w / 2) * u, (y - w / 2) * u, (x + w / 2) * u, (y + w / 2) * u], fill=fill)
    # a list: three stops and their names
    im, d = new()
    for y in (6, 14, 22):
        d.ellipse([(3) * u, (y - 2) * u, 7 * u, (y + 2) * u], fill=255)
        line(d, [(11.2, y), (24, y)], 2.6)
    save(im, "episodes")
    # copies: three sheets stacked
    im, d = new()
    for y, full in ((19.5, False), (14.5, False), (9.5, True)):
        pts = [(14, y - 6), (25, y), (14, y + 6), (3, y)]
        d.polygon([(a * u, (b - 1.6) * u) for a, b in [(p[0], p[1] - 0) for p in pts]], fill=0)
        if full:
            d.polygon([(a * u, b * u) for a, b in pts], fill=255)
        else:
            line(d, [(3.8, y), (14, y + 5.6), (24.2, y)], 2.4)
    save(im, "sources")
    # subtitles: a frame with two lines of text
    im, d = new()
    rr(d, 2, 5, 26, 23, 4)
    rr(d, 4.4, 7.4, 23.6, 20.6, 1.8, 0)
    line(d, [(8, 13), (11, 13)], 2.2)
    line(d, [(15, 13), (20, 13)], 2.2)
    line(d, [(8, 17.2), (15, 17.2)], 2.2)
    line(d, [(19, 17.2), (20, 17.2)], 2.2)
    save(im, "subtitles")
    # audio: level bars
    im, d = new()
    for x, h in ((3.5, 3), (8.75, 7), (14, 10.5), (19.25, 7), (24.5, 3)):
        line(d, [(x, 14 - h), (x, 14 + h)], 2.6)
    save(im, "audio")
    # video: picture adjustment sliders
    im, d = new()
    for y, x in ((7, 18.5), (14, 9.5), (21, 17)):
        line(d, [(3.5, y), (24.5, y)], 2.4)
        d.ellipse([(x - 4.4) * u, (y - 4.4) * u, (x + 4.4) * u, (y + 4.4) * u], fill=0)
        d.ellipse([(x - 3.1) * u, (y - 3.1) * u, (x + 3.1) * u, (y + 3.1) * u], fill=255)
    save(im, "video")
    # station: an i in a ring
    im, d = new()
    d.ellipse([2 * u, 2 * u, 26 * u, 26 * u], fill=255)
    d.ellipse([4.5 * u, 4.5 * u, 23.5 * u, 23.5 * u], fill=0)
    d.ellipse([12.3 * u, 7.6 * u, 15.7 * u, 11 * u], fill=255)
    line(d, [(14, 14), (14, 19.4)], 2.8)
    save(im, "info")
    # stats: a gauge
    im, d = new()
    d.ellipse([2 * u, 3 * u, 26 * u, 27 * u], fill=255)
    d.ellipse([4.5 * u, 5.5 * u, 23.5 * u, 24.5 * u], fill=0)
    d.polygon([(0, S), (14 * u, 15 * u), (S, S)], fill=0)
    line(d, [(14, 15.5), (18.6, 10.6)], 2.6)
    d.ellipse([11.6 * u, 13.1 * u, 16.4 * u, 17.9 * u], fill=255)
    save(im, "stats")


if __name__ == "__main__":
    icons()
    (OUT / "sd_episodes.xml").write_text(panel(episode, EH))
    (OUT / "sd_sources.xml").write_text(panel(source, SH))
    (OUT / "Includes_Player.xml").write_text(INCLUDES())
    p = OUT / "VideoOSD.xml"
    s = p.read_text()
    if BEGIN in s:
        s = s[:s.index(BEGIN)] + row() + s[s.index(END) + len(END):]
    else:   # the first time: in place of the text buttons
        i = s.rindex('<control type="grouplist">\n<left>94</left><top>927</top><width>1746</width>')
        j = s.index("room for the last focus ring", i)
        j = s.index("</control>\n</control>", j) + len("</control>\n</control>")
        s = s[:i] + row() + s[j:]
        s = s.replace("<onright>70046</onright>", "<onright>70060</onright>", 1)
    p.write_text(s)
    inc = OUT / "Includes.xml"
    t = inc.read_text()
    if "Includes_Player.xml" not in t:
        inc.write_text(t.replace('\t<include file="Includes_Pill.xml"/>', '\t<include file="Includes_Pill.xml"/>\n\t<include file="Includes_Player.xml"/>'))
    print("wrote the OSD's icon row, sd_episodes.xml, sd_sources.xml, Includes_Player.xml")
