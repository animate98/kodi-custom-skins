#!/usr/bin/env python3
"""Six Degrees Custom's Index: POV's film lists as lines (Custom_1159_PovIndex.xml), each opening a 2 x 10 grid of
the list a page at a time (Custom_1158_PovGrid.xml + Includes_PovGrid.xml).

The grid's paging is Passe-partout's (tools/make_pp_grid.py: three panels take turns, page n in panel n % 3, the
next and previous pages loaded one plugin call at a time from the grid helper, plugin.video.ppgrid); only the
look is Six Degrees': posters with the skin's rounded mask, an ink frame on the one in focus, the list's line
colour in the header. OK on a poster opens the station page (Play / board the map from there).

Run from the repo root:  python3 tools/make_sd_grid.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugin.video.ppgrid"))
import make_pp_grid as G  # noqa: E402  (paging: role(), path_var(), page_is(), loaded(), full(), PANELS ...)
from hub_build import TABS_MAX  # noqa: E402  (the tab row's buttons)

OUT = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i"
HELPER = "plugin://plugin.video.ppgrid/?mode=build_movie_list&amp;action="
LINE_COLOURS = ["l_dir", "l_lead", "l_co", "l_yg", "l_own"]
LISTS = [
    ("Continue watching", "in_progress_movies"),
    ("Trending this week", "tmdb_movies_trending"),
    ("Popular", "tmdb_movies_popular"),
    ("Trending on Trakt", "trakt_movies_trending"),
    ("Most watched", "trakt_movies_most_watched"),
    ("Premieres", "tmdb_movies_premieres"),
    ("Latest releases", "tmdb_movies_latest_releases"),
    ("Upcoming", "tmdb_movies_upcoming"),
    ("Blockbusters", "tmdb_movies_blockbusters"),
    ("Oscar winners", "tmdb_oscar_winners"),
    ("Watched", "watched_movies"),
]


TAB0 = 9800        # the tab buttons 9800 + n
TABS_TOP = 152     # a folder page: the logo above, the tabs and a hairline (200), the grid {LIFT} px higher
LIFT = 30
FOLDER = "!String.IsEmpty(Window(Home).Property(sd.grid.folder))"   # opened from a Home collection's folder (tools/make_sd_hub.py): tabs


def tab_selected(n: int) -> str:
    return f"String.IsEqual(Window(Home).Property(sd.grid.tp{n}),Window(Home).Property(pp.grid.base))"


def tab_row(options_down: str) -> str:
    """a Home folder's catalogs as tabs at their own width: one button per tab, filled from the folder's tile when it
    opens (tools/make_sd_hub.py, open_folder: sd.grid.t<n> label, tp<n> catalog, tx<n> only from Xperience). The
    current tab in full ink, underlined in the folder's colour; the focused one underlined in ink"""
    buttons = []
    for n in range(TABS_MAX):
        downs = options_down.replace("\t\t\t<ondown", "\t\t\t\t<ondown")
        buttons.append(f"""\t\t\t<control type="button" id="{TAB0 + n}">
\t\t\t\t<width>auto</width><height>48</height><textoffsetx>0</textoffsetx>
\t\t\t\t<font>semi_24</font><align>left</align><aligny>center</aligny>
\t\t\t\t<textcolor>$VAR[Grid_TabInk{n}]</textcolor><focusedcolor>{C('ink')}</focusedcolor>
\t\t\t\t<texturefocus border="0,0,0,4" colordiffuse="{C('ink')}">sd/tab_line.png</texturefocus>
\t\t\t\t<texturenofocus border="0,0,0,4" colordiffuse="$VAR[Grid_TabLine{n}]">sd/tab_line.png</texturenofocus>
\t\t\t\t<label>$INFO[Window(Home).Property(sd.grid.t{n})]</label>
\t\t\t\t<visible>!String.IsEmpty(Window(Home).Property(sd.grid.t{n})) + [String.IsEmpty(Window(Home).Property(sd.grid.tx{n})) | !String.IsEmpty(Window(Home).Property(sd.hub.xp))]</visible>
\t\t\t\t<onup>noop</onup>
{downs}
\t\t\t\t<onclick>SetProperty(pp.grid.base,$INFO[Window(Home).Property(sd.grid.tp{n})],home)</onclick>
\t\t\t\t<onclick>SetProperty(pp.grid.page,1,home)</onclick>
\t\t\t</control>""")
    return f"""\t\t<!-- a Home folder's catalogs (the line's tabs): OK shows that catalog -->
\t\t<control type="grouplist" id="9775">
\t\t\t<left>{LEFT}</left><top>{TABS_TOP}</top><width>{WIDTH}</width><height>48</height>
\t\t\t<orientation>horizontal</orientation><itemgap>48</itemgap><usecontrolwidth>true</usecontrolwidth>
\t\t\t<scrolltime tween="cubic" easing="out">200</scrolltime>
\t\t\t<visible>{FOLDER}</visible>
{chr(10).join(buttons)}
\t\t</control>"""


def tab_vars() -> str:
    out = []
    for n in range(TABS_MAX):
        out.append(f"""\t<variable name="Grid_TabInk{n}">
\t\t<value condition="{tab_selected(n)}">{C('ink')}</value>
\t\t<value>{C('ink2')}</value>
\t</variable>
\t<variable name="Grid_TabLine{n}">
\t\t<value condition="{tab_selected(n)}">$INFO[Window(Home).Property(sd.grid.colour)]</value>
\t\t<value>00FFFFFF</value>
\t</variable>""")
    return "\n".join(out)


def C(name: str) -> str:
    return f"$VAR[C_{name}]"


# ---- grid geometry -----------------------------------------------------------------------------------------------
LEFT, WIDTH = 64, 1792
CELL_W = WIDTH // G.COLS          # 179
PW, PH = 148, 222                 # poster (2:3)
CELL_H = PH + 40
TOP = 300


def poster(art: str, focused: bool = False) -> str:
    """the poster on its wash; unfocused, the title shows until it loads. The focused copy is a second image that
    loads anew the first time a poster is focused: no title under it (it flashed), and loaded at once from the
    texture the unfocused poster already has (no background load, no fade)"""
    wash = f"""<control type="image"><left>0</left><top>0</top><width>{PW}</width><height>{PH}</height><texture diffuse="sd/mask_164x246.png" colordiffuse="{C('wash')}">common/white.png</texture></control>"""
    if focused:
        return wash + f"""
\t\t\t\t\t<control type="image"><left>0</left><top>0</top><width>{PW}</width><height>{PH}</height><aspectratio>scale</aspectratio><fadetime>0</fadetime><texture diffuse="sd/mask_164x246.png">{art}</texture></control>"""
    return wash + f"""
\t\t\t\t\t<control type="label"><left>10</left><top>10</top><width>{PW - 20}</width><height>{PH - 20}</height><font>semi_20</font><textcolor>{C('ink2')}</textcolor><wrapmultiline>true</wrapmultiline><label>$INFO[ListItem.Label]</label></control>
\t\t\t\t\t<control type="image"><left>0</left><top>0</top><width>{PW}</width><height>{PH}</height><aspectratio>scale</aspectratio><fadetime>150</fadetime><texture background="true" diffuse="sd/mask_164x246.png">{art}</texture></control>"""



def panel(k: int) -> str:
    me, nxt_k, prv_k = G.pid(k), (k + 1) % 3, (k - 1) % 3
    P, COLS = G.PAGES, G.COLS
    right = [f'<onright condition="{G.page_is(n)} + {G.full(k)} + {G.loaded(nxt_k)}">SetProperty(pp.grid.page,{n + 1},home)</onright>'
             for n in P if n % 3 == k and n < G.MAX_PAGES]
    # the end of row r: its 10th poster, or the page's last one when the row is short (POV drops a title it can't
    # build, so a page can hold 18-19) - otherwise the page turned but focus stayed on the hidden panel
    right += [f'<onright condition="{G.full(k)} + {G.loaded(nxt_k)} + {G.row_end(me, r)}">'
              f'SetFocus({G.pid(nxt_k)},{r * COLS},absolute)</onright>' for r in range(G.ROWS)]
    left = [f'<onleft condition="{G.page_is(n)} + {G.loaded(prv_k)}">SetProperty(pp.grid.page,{n - 1},home)</onleft>'
            for n in P if n % 3 == k and n > 1]
    left += [f'<onleft condition="!{G.page_is(1)} + {G.loaded(prv_k)} + Integer.IsEqual(Container({me}).CurrentItem,{r * COLS + 1})">'
             f'SetFocus({G.pid(prv_k)},{r * COLS + COLS - 1},absolute)</onleft>' for r in range(G.ROWS)]
    nav = "".join(f"\t\t\t{t}\n" for t in right + ["<onright>noop</onright>"] + left + ["<onleft>noop</onleft>"])
    tab_ups = "".join(f'\t\t\t<onup condition="{FOLDER} + {tab_selected(n)}">SetFocus({TAB0 + n})</onup>\n'
                      for n in range(TABS_MAX))
    px = (CELL_W - PW) // 2
    cx, cy = px + PW // 2, 20 + PH // 2
    return f"""\t\t<!-- panel {k}: pages n with n % 3 == {k} -->
\t\t<control type="panel" id="{me}">
\t\t\t<left>{LEFT}</left><top>{TOP}</top><width>{WIDTH}</width><height>{CELL_H * G.ROWS}</height>
\t\t\t<orientation>vertical</orientation>
\t\t\t<scrolltime tween="cubic" easing="out">300</scrolltime>
\t\t\t<preloaditems>0</preloaditems>
\t\t\t<animation type="Conditional" condition="{G.role(k, -1)}" reversible="true">
\t\t\t\t<effect type="slide" start="0,0" end="-{G.SLIDE},0" {G.T}/>
\t\t\t\t<effect type="fade" start="100" end="0" {G.T}/>
\t\t\t</animation>
\t\t\t<animation type="Conditional" condition="{G.role(k, 1)}" reversible="true">
\t\t\t\t<effect type="slide" start="0,0" end="{G.SLIDE},0" {G.T}/>
\t\t\t\t<effect type="fade" start="100" end="0" {G.T}/>
\t\t\t</animation>
\t\t\t<animation effect="fade" start="100" end="0" time="0" condition="Container({me}).IsUpdating | !{G.loaded(k)}">Conditional</animation>
\t\t\t<onup condition="{FOLDER}">9775</onup>
{tab_ups}\t\t\t<onup condition="!{FOLDER}">9771</onup>
\t\t\t<ondown>noop</ondown>
{nav}\t\t\t<onclick>Action(Info)</onclick>
\t\t\t<itemlayout width="{CELL_W}" height="{CELL_H}">
\t\t\t\t<control type="group">
\t\t\t\t\t<left>{px}</left><top>20</top><width>{PW}</width><height>{PH}</height>
\t\t\t\t\t{poster('$VAR[PovGrid_Art]')}
\t\t\t\t</control>
\t\t\t</itemlayout>
\t\t\t<focusedlayout width="{CELL_W}" height="{CELL_H}">
\t\t\t\t<control type="group">
\t\t\t\t\t<left>{px}</left><top>20</top><width>{PW}</width><height>{PH}</height>
\t\t\t\t\t<animation type="Focus" reversible="false" condition="!Skin.HasSetting(sixdegrees.reducemotion)">
\t\t\t\t\t\t<effect type="zoom" start="100" end="110" center="{cx - px},{cy - 20}" time="240" tween="cubic" easing="out"/>
\t\t\t\t\t</animation>
\t\t\t\t\t<control type="image"><left>-22</left><top>-16</top><width>{PW + 44}</width><height>{PH + 44}</height><texture border="40" colordiffuse="{C('shadow')}">sd/shadow_card.png</texture><visible>Control.HasFocus({me})</visible></control>
\t\t\t\t\t{poster('$VAR[PovGrid_Art]', focused=True)}
\t\t\t\t\t<control type="image"><left>-8</left><top>-8</top><width>{PW + 16}</width><height>{PH + 16}</height><texture border="14" colordiffuse="{C('ink')}">sd/frame_o4.png</texture><visible>Control.HasFocus({me})</visible></control>
\t\t\t\t</control>
\t\t\t</focusedlayout>
\t\t\t<content target="videos">$VAR[PovGrid_Path{k}]</content>
\t\t</control>"""


def grid() -> str:
    cur_role = {k: G.role(k, 0) for k in range(3)}
    focus_cur = "\n".join(f'\t<onload condition="{cur_role[k]}">SetFocus({G.pid(k)})</onload>' for k in range(3))
    options_down = "\n".join(f'\t\t\t<ondown condition="{cur_role[k]}">{G.pid(k)}</ondown>' for k in range(3))
    cur_full = "[" + " | ".join(f"[{cur_role[k]} + {G.full(k)}]" for k in range(3)) + "]"
    cur_waiting = "[" + " | ".join(f"[{cur_role[k]} + [Container({G.pid(k)}).IsUpdating | !{G.loaded(k)}]]" for k in range(3)) + "]"
    in_grid = "[" + " | ".join(f"Control.HasFocus({G.pid(k)})" for k in range(3)) + "]"
    mid = TOP + CELL_H - 60
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_grid.py - edit that script, not this file.
	A POV list from the Index (Custom_1159_PovIndex.xml), 2 x 10, a page at a time. -->
<window id="1158">
	<defaultcontrol always="true">{G.PANELS[1]}</defaultcontrol>
{focus_cur}
	<onunload>ClearProperty(sd.grid.folder,home)</onunload>
	<include>Anim_WindowOpenClose</include>
	<controls>
		<include>SD_Background</include>
		<!-- an Index line: the brand, Options, the line's name in its colour and the page -->
		<control type="group">
		<visible>!{FOLDER}</visible>
		<include>SD_BrandAndClock</include>
		<control type="button" id="9771">
			<left>1500</left><top>58</top><width>200</width><height>48</height>
			<font>semi_24</font><textcolor>{C('ink2')}</textcolor><focusedcolor>{C('on_ink')}</focusedcolor><align>center</align><aligny>center</aligny>
			<texturefocus border="24" colordiffuse="{C('ink')}">sd/pill_48.png</texturefocus><texturenofocus/>
			<label>Options</label>
{options_down}
			<onclick>Action(ContextMenu)</onclick>
		</control>
		<control type="image"><left>{LEFT}</left><top>184</top><width>34</width><height>34</height><texture colordiffuse="$INFO[Window(Home).Property(sd.grid.colour)]">sd/disc_34.png</texture></control>
		<control type="label">
			<left>{LEFT + 50}</left><top>176</top><width>1300</width><height>52</height><aligny>center</aligny>
			<font>disp_44</font><textcolor>{C('ink')}</textcolor>
			<label>$INFO[Window(Home).Property(pp.grid.title)]</label>
		</control>
		<control type="label">
			<left>1356</left><top>176</top><width>500</width><height>52</height><align>right</align><aligny>center</aligny>
			<font>semi_26</font><textcolor>{C('ink2')}</textcolor>
			<label>Page $INFO[{G.PAGE}]</label>
		</control>
		<control type="image"><left>{LEFT}</left><top>246</top><width>{WIDTH}</width><height>6</height><texture colordiffuse="$INFO[Window(Home).Property(sd.grid.colour)]">common/white.png</texture></control>
		</control>
		<!-- a Home folder: the streaming service's logo (the grid helper fetches it from TMDb, hub.service_logo: a day
		     and a night version; Xperience's white one where that can't be made), else the folder's name in its colour; the clock; a hairline under the tabs; the page
		     at the bottom right. The film menu (Options on an Index line) is the remote's Menu key here -->
		<control type="group">
		<visible>{FOLDER}</visible>
		<control type="image">
			<left>{LEFT}</left><top>56</top><width>420</width><height>60</height>
			<aspectratio align="left" aligny="center">keep</aspectratio>
			<texture>$VAR[Grid_Logo]</texture>
			<visible>!String.IsEmpty(Window(Home).Property(sd.grid.logo))</visible>
		</control>
		<!-- no TMDb logo on this box (Kodi without Pillow, or TMDb failed): Xperience's white logo, tinted with the ink -->
		<control type="image">
			<left>{LEFT}</left><top>56</top><width>420</width><height>60</height>
			<aspectratio align="left" aligny="center">keep</aspectratio>
			<texture background="true" colordiffuse="{C('ink')}">$INFO[Window(Home).Property(sd.grid.xplogo)]</texture>
			<visible>String.IsEmpty(Window(Home).Property(sd.grid.logo)) + !String.IsEmpty(Window(Home).Property(sd.grid.xplogo))</visible>
		</control>
		<control type="group">
			<visible>String.IsEmpty(Window(Home).Property(sd.grid.logo)) + String.IsEmpty(Window(Home).Property(sd.grid.xplogo))</visible>
			<control type="image"><left>{LEFT}</left><top>69</top><width>34</width><height>34</height><texture colordiffuse="$INFO[Window(Home).Property(sd.grid.colour)]">sd/disc_34.png</texture></control>
			<control type="label">
				<left>{LEFT + 50}</left><top>60</top><width>1300</width><height>52</height><aligny>center</aligny>
				<font>disp_44</font><textcolor>{C('ink')}</textcolor>
				<label>$INFO[Window(Home).Property(pp.grid.title)]</label>
			</control>
		</control>
		<control type="label"><left>1500</left><top>64</top><width>356</width><height>48</height><font>xb_30</font><textcolor>{C('ink')}</textcolor><align>right</align><label>$INFO[System.Time]</label></control>
		<control type="image"><left>{LEFT}</left><top>{TABS_TOP + 48}</top><width>{WIDTH}</width><height>2</height><texture colordiffuse="{C('hair')}">common/white.png</texture></control>
		<control type="label">
			<left>1356</left><top>{TOP + CELL_H * 2 + 150}</top><width>500</width><height>36</height><align>right</align>
			<font>semi_26</font><textcolor>{C('ink2')}</textcolor>
			<label>Page $INFO[{G.PAGE}]</label>
		</control>
		</control>
{tab_row(options_down)}
		<!-- previous / next page: Passe-partout's chevrons (media/sd/chevron_*.png) at half its size, 60 x 60 (the stroke
		     about 16 x 49), centred in the 64 px margins -->
		<control type="image">
			<left>{32 - 30}</left><top>{mid + 30}</top><width>60</width><height>60</height><aspectratio>keep</aspectratio>
			<texture colordiffuse="{C('ink2')}">sd/chevron_left.png</texture>
			<animation effect="slide" start="0,0" end="0,-{LIFT}" time="0" condition="{FOLDER}">Conditional</animation>
			<visible>!{G.page_is(1)} + !String.IsEmpty({G.PAGE})</visible>
		</control>
		<control type="image">
			<left>{1888 - 30}</left><top>{mid + 30}</top><width>60</width><height>60</height><aspectratio>keep</aspectratio>
			<texture colordiffuse="{C('ink2')}">sd/chevron_right.png</texture>
			<animation effect="slide" start="0,0" end="0,-{LIFT}" time="0" condition="{FOLDER}">Conditional</animation>
			<visible>{cur_full}</visible>
		</control>
		<control type="group">
			<left>0</left><top>0</top><width>1920</width><height>1080</height>
			<animation effect="slide" start="0,0" end="0,-{LIFT}" time="0" condition="{FOLDER}">Conditional</animation>
{chr(10).join(panel(k) for k in range(3))}
		</control>
		<control type="label">
			<left>{LEFT}</left><top>{TOP + 200}</top><width>{WIDTH}</width><height>60</height><align>center</align><aligny>center</aligny>
			<font>semi_26</font><textcolor>{C('ink2')}</textcolor><label>Loading the line…</label>
			<animation effect="slide" start="0,0" end="0,-{LIFT}" time="0" condition="{FOLDER}">Conditional</animation>
			<visible>{cur_waiting} + !String.IsEmpty({G.BASE})</visible>
		</control>
		<!-- the station in focus -->
		<control type="label">
			<left>{LEFT}</left><top>{TOP + CELL_H * 2 + 40}</top><width>{WIDTH}</width><height>60</height>
			<font>xb_34</font><textcolor>{C('ink')}</textcolor>
			<label>$INFO[Container.ListItem.Label]</label>
			<visible>{in_grid}</visible>
		</control>
		<control type="label">
			<left>{LEFT}</left><top>{TOP + CELL_H * 2 + 100}</top><width>{WIDTH}</width><height>36</height>
			<font>semi_24</font><textcolor>{C('ink2')}</textcolor>
			<label>$INFO[Container.ListItem.Year]$INFO[Container.ListItem.Director,  ·  ,]$INFO[Container.ListItem.Rating,  ·  ★ ,]$INFO[Container.ListItem.Duration(mins),  ·  , min]</label>
			<visible>{in_grid}</visible>
		</control>
		<control type="label">
			<left>{LEFT}</left><top>{TOP + CELL_H * 2 + 150}</top><width>{WIDTH}</width><height>36</height>
			<font>semi_22</font><textcolor>{C('ink3')}</textcolor>
			<label>OK  station page  ·  Left / Right  more of the line</label>
			<visible>{in_grid}</visible>
		</control>
	</controls>
</window>
"""


def index() -> str:
    items = []
    for n, (name, action) in enumerate(LISTS):
        col = LINE_COLOURS[n % len(LINE_COLOURS)]
        items.append(f"""\t\t\t\t<item>
\t\t\t\t\t<label>{name}</label>
\t\t\t\t\t<property name="colour">{C(col)}</property>
\t\t\t\t\t<onclick>SetProperty(pp.grid.base,{HELPER}{action},home)</onclick>
\t\t\t\t\t<onclick>SetProperty(pp.grid.title,{name},home)</onclick>
\t\t\t\t\t<onclick>SetProperty(sd.grid.colour,{C(col)},home)</onclick>
\t\t\t\t\t<onclick>SetProperty(pp.grid.page,1,home)</onclick>
\t\t\t\t\t<onclick>ActivateWindow(1158)</onclick>
\t\t\t\t</item>""")
    row_h = 76

    def row(on: bool) -> str:
        txt = C("on_ink") if on else C("ink")
        card = (f'<control type="image"><left>56</left><top>6</top><width>1044</width><height>{row_h - 12}</height>'
                f'<texture border="32" colordiffuse="{C("ink")}">sd/pill_64.png</texture></control>') if on else ""
        return f"""\t\t\t\t<control type="image"><left>19</left><top>0</top><width>6</width><height>{row_h}</height><texture colordiffuse="{C('l_route')}">common/white.png</texture></control>
\t\t\t\t{card}
\t\t\t\t<control type="image"><left>6</left><top>{row_h // 2 - 16}</top><width>32</width><height>32</height><texture colordiffuse="{C('card')}">sd/disc_32.png</texture></control>
\t\t\t\t<control type="image"><left>6</left><top>{row_h // 2 - 16}</top><width>32</width><height>32</height><texture colordiffuse="$INFO[ListItem.Property(colour)]">sd/ring_32_8.png</texture></control>
\t\t\t\t<control type="label"><left>88</left><top>0</top><width>900</width><height>{row_h}</height><aligny>center</aligny><font>semi_30</font><textcolor>{txt}</textcolor><label>$INFO[ListItem.Label]</label></control>"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_grid.py - edit that script, not this file.
	The Index: every line POV runs (its film lists). OK opens the line, a page at a time (Custom_1158_PovGrid.xml). -->
<window id="1159">
	<defaultcontrol always="true">9590</defaultcontrol>
	<include>Anim_WindowOpenClose</include>
	<controls>
		<include>SD_Background</include>
		<include>SD_BrandAndClock</include>
		<control type="label"><left>64</left><top>150</top><width>1200</width><height>104</height><aligny>center</aligny><font>disp_84</font><textcolor>{C('ink')}</textcolor><label>Index</label></control>
		<control type="label"><left>64</left><top>260</top><width>1200</width><height>36</height><font>semi_26</font><textcolor>{C('ink2')}</textcolor><label>Every line POV runs. OK rides it, a page at a time.</label></control>
		<control type="list" id="9590">
			<left>64</left><top>330</top><width>1100</width><height>{row_h * 9}</height>
			<orientation>vertical</orientation>
			<scrolltime tween="cubic" easing="out">240</scrolltime>
			<itemlayout width="1100" height="{row_h}">
{row(False)}
			</itemlayout>
			<focusedlayout width="1100" height="{row_h}">
{row(True)}
			</focusedlayout>
			<content>
{chr(10).join(items)}
			</content>
		</control>
	</controls>
</window>
"""


def main() -> None:
    (OUT / "Custom_1158_PovGrid.xml").write_text(grid())
    (OUT / "Custom_1159_PovIndex.xml").write_text(index())
    (OUT / "Includes_PovGrid.xml").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_grid.py - edit that script, not this file. -->
<includes>
\t<!-- the grid helper's small poster (TMDb w342), POV's own as the fallback -->
\t<variable name="PovGrid_Art">
\t\t<value condition="!String.IsEmpty(ListItem.Art(gridposter))">$INFO[ListItem.Art(gridposter)]</value>
\t\t<value>$INFO[ListItem.Art(poster)]</value>
\t</variable>
{chr(10).join(G.path_var(k) for k in range(3))}
\t<!-- a Home folder's header logo: logos/<service>_night.png / _day.png on the box (hub.service_logo) -->
\t<variable name="Grid_Logo">
\t\t<value condition="Skin.HasSetting(sd.night)">$INFO[Window(Home).Property(sd.grid.logo),,_night.png]</value>
\t\t<value>$INFO[Window(Home).Property(sd.grid.logo),,_day.png]</value>
\t</variable>
{tab_vars()}
</includes>
""")
    print("wrote Custom_1158_PovGrid.xml, Custom_1159_PovIndex.xml, Includes_PovGrid.xml")


if __name__ == "__main__":
    main()
