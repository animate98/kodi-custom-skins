#!/usr/bin/env python3
"""Six Degrees Custom's series page: skin.sixdegrees.custom/1080i/Custom_1161_Series.xml + Includes_Series.xml,
and its timers in Timers.xml (between this script's BEGIN / END marks).

Open on a series' info page comes here (Includes_VideoInfo.xml sets sd.series.* and opens 1161). One page, four
stops; Up / Down moves between them, Left / Right browses inside one:

    hero        the show's backdrop, full bleed, washed into the show's own colour (the grid helper takes the hue
                from the backdrop: dark at night, light by day); its logo, facts, story and one button - Resume /
                Next up / Start watching, with the episode
    seasons     season posters (only when there is more than one season); the one in focus is the one shown below
    episodes    the season's episodes: still, name, number, length, rating, air date, story; watched ones ticked,
                started ones with their bar
    cast        faces, names and parts; the show's details under them (status, years, network, creators ...)

Past the hero the backdrop stays, under a veil of the show's colour. Each stop slides the page so it sits at the
top. Back returns to the hero; Back on the hero leaves.

Data (plugin.video.ppgrid/series.py), one add-on call after another (sd.loaded.<tag> = the page's stamp):
    9300  sd_series    the show: colour, where to start, cast, details
    9310  sd_seasons   POV's seasons (sd.series.sidx: the place of the season to start in)
    9320  sd_episodes  POV's episodes of the season in focus (sd.series.eidx: the place of the episode to start at)
The timers put the seasons and episodes where to start (sd.series.spos / epos, series.py _place: on opening, and
after watching), once per load (sd.series.placed.s / .e), then focus where you were (sd.series.focus); and give the
page a new stamp when you come back from POV having watched something (sd.series.away / played), so it loads again
in order: what's watched, what's next. Back from only the copies list, nothing reloads: you're where you were.

Run from the repo root:  python3 tools/make_sd_series.py  (then tools/make_sd_4k.py)
"""
from __future__ import annotations

from pathlib import Path

SKIN = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom"
OUT = SKIN / "1080i"
TIMERS = OUT / "Timers.xml"
BEGIN, END = "\t<!-- BEGIN make_sd_series.py -->\n", "\t<!-- END make_sd_series.py -->\n"

WIN = 1161
LEFT, WIDTH = 96, 1728
PAD = 16                     # room left of each list for the focus frame
# the rows run edge to edge (the items either side show there while you browse): each list spans the screen and its
# items sit LEFT in from their cell; Kodi scrolls by whole items and fits floor(width / pitch) per page, so with
# pitch x n = WIDTH + gap the first item starts at LEFT and the last one ends at LEFT + WIDTH, in line with the page
LIST_W = 1919                # floor(1919 / pitch) items per page, the row running from the screen's left edge
S = "Container(9300).ListItem"
HP = "Window(Home).Property"
STAMP = f"{HP}(sd.series.stamp)"
TMDB = f"{HP}(sd.series.tmdb)"
BUSY = f"String.IsEmpty({HP}(sd.pov.busy))"
LOADED = f"Integer.IsGreater(Container(9300).NumItems,0)"
MULTI = (f"[[{LOADED} + Integer.IsGreater({S}.Property(seasons),1)] | "
         f"[!{LOADED} + Integer.IsGreater({HP}(sd.series.nseasons),1)]]")
HAS_CAST = f"!String.IsEmpty({S}.Property(cast.0.name))"

# content coordinates (the page slides; each stop's header lands at y 120)
PEEK_Y = 940                 # the seasons' (or, single season, the episodes') header under the hero
SEA_LIST_Y = PEEK_Y + 44
SP_W, SP_H = 128, 192        # season posters 2:3
SEA_ITEM_W, SEA_ITEM_H = SP_W + 32, 300   # 11 across: 11 x 160 - 32 = WIDTH
EP_Y = 1290                  # episodes header (multi); single season: PEEK_Y
SINGLE_UP = EP_Y - PEEK_Y
EP_LIST_Y = EP_Y + 44
ST_W, ST_H = 408, 230        # episode stills 16:9
EP_ITEM_W, EP_ITEM_H = ST_W + 32, 440     # 4 across: 4 x 440 - 32 = WIDTH
CAST_Y = 1820
CAST_LIST_Y = CAST_Y + 44
FACE = 188
CAST_ITEM_W, CAST_ITEM_H = FACE + 32, 290  # 8 across: 8 x 220 - 32 = WIDTH
DET_Y = 2176
ROW_H = 56
BROWSE_OFF = -(PEEK_Y - 120)
CAST_OFF, CAST_OFF_1 = -(CAST_Y - 120), -(CAST_Y - SINGLE_UP - 120)


def C(name: str) -> str:
    return f"$VAR[C_{name}]"


def P(name: str) -> str:
    return f"{S}.Property({name})"


def slide(cond: str, y: int) -> str:
    return (f'<animation effect="slide" start="0,0" end="0,{y}" time="380" tween="cubic" easing="out" '
            f'condition="{cond}" reversible="true">Conditional</animation>')


def play_actions(title: str, poster: str, facts: str, path: str) -> str:
    acts = [f"SetProperty(sd.cw.title,{title},home)",
            f"SetProperty(sd.cw.poster,{poster},home)",
            f"SetProperty(sd.cw.facts,{facts},home)",
            "ClearProperty(sd.pov.back,home)",
            "SetProperty(sd.playcover,1,home)",
            "SetProperty(sd.series.away,1,home)",
            # where you were, to come back to (POV's windows empty the page's lists; series.py _move)
            "SetProperty(sd.series.back.s,$INFO[Container(9310).CurrentItem],home)",
            "SetProperty(sd.series.back.season,$INFO[Container(9320).ListItem.Season],home)",
            "SetProperty(sd.series.back.e,$INFO[Container(9320).CurrentItem],home)",
            "SetProperty(sd.series.focus,$INFO[System.CurrentControlId],home)",
            "ClearProperty(sd.series.played,home)",
            "SetProperty(pp.play,1,home)",
            f"RunPlugin({path})"]
    guard = f'String.StartsWith({path.replace("$ESCINFO", "$INFO")},plugin://)'.replace("$INFO[", "").replace("],plugin", ",plugin")
    return "".join(f'<onclick condition="{guard}">{a}</onclick>' for a in acts)


# ---- background ---------------------------------------------------------------------------------------------------
def background() -> str:
    return f'''		<!-- the show's colour, its backdrop washed into it from the left and the bottom; past the hero, a veil -->
		<control type="image"><left>0</left><top>0</top><width>1920</width><height>1080</height><texture colordiffuse="$VAR[Series_Tint]">common/white.png</texture></control>
		<control type="image">
			<left>0</left><top>0</top><width>1920</width><height>1080</height><aspectratio>scale</aspectratio><fadetime>400</fadetime>
			<texture background="true">$VAR[Series_Backdrop]</texture>
		</control>
		<control type="image"><left>0</left><top>0</top><width>1500</width><height>1080</height><texture colordiffuse="$VAR[Series_Tint]">sd/series_fade_h.png</texture></control>
		<control type="image"><left>0</left><top>480</top><width>1920</width><height>600</height><texture colordiffuse="$VAR[Series_Tint]">sd/series_fade_v.png</texture></control>
		<control type="image">
			<left>0</left><top>0</top><width>1920</width><height>1080</height><texture colordiffuse="$VAR[Series_Veil]">common/white.png</texture>
			<visible>!Control.HasFocus(9201)</visible>
			<animation effect="fade" start="0" end="100" time="380" tween="cubic" easing="out">Visible</animation>
			<animation effect="fade" start="100" end="0" time="300" tween="cubic" easing="out">Hidden</animation>
		</control>'''


# ---- hero ---------------------------------------------------------------------------------------------------------
def hero() -> str:
    play = play_actions(f"$ESCINFO[{S}.Label]", f"$ESCINFO[{P('next.poster')}]",
                        f"$ESCINFO[{P('next.label')}]$ESCINFO[{P('next.title')},  ·  ,]", f"$ESCINFO[{P('next.path')}]")
    down = (f'<ondown condition="{MULTI}">9310</ondown><ondown condition="!{MULTI}">9320</ondown>')
    return f'''			<!-- hero -->
			<control type="image">
				<left>{LEFT}</left><top>230</top><width>680</width><height>210</height><aspectratio align="left" aligny="bottom">keep</aspectratio><fadetime>200</fadetime>
				<texture background="true">$VAR[Series_Logo]</texture>
			</control>
			<control type="label">
				<left>{LEFT}</left><top>250</top><width>1100</width><height>190</height><aligny>center</aligny><wrapmultiline>true</wrapmultiline>
				<font>disp_76</font><textcolor>{C("ink")}</textcolor><label>$VAR[Series_Title]</label>
				<visible>String.IsEmpty({HP}(sd.series.logo)) + String.IsEmpty({S}.Art(clearlogo))</visible>
			</control>
			<control type="grouplist">
				<left>{LEFT}</left><top>470</top><width>1300</width><height>44</height>
				<orientation>horizontal</orientation><itemgap>28</itemgap><usecontrolcoords>true</usecontrolcoords>
				<control type="label"><width>auto</width><height>44</height><aligny>center</aligny><font>xb_28</font><textcolor>{C("ink")}</textcolor><label>$INFO[{S}.Year]</label><visible>!String.IsEmpty({S}.Year)</visible></control>
				<control type="label"><width>auto</width><height>44</height><aligny>center</aligny><font>xb_28</font><textcolor>{C("ink")}</textcolor><label>$VAR[Series_SeasonsWord]</label><visible>Integer.IsGreater({P('seasons')},0)</visible></control>
				<control type="label"><width>auto</width><height>44</height><aligny>center</aligny><font>xb_28</font><textcolor>{C("ink")}</textcolor><label>$INFO[{P('d.runtime')}]</label><visible>!String.IsEmpty({P('d.runtime')})</visible></control>
				<control type="label"><width>auto</width><height>44</height><aligny>center</aligny><font>semi_26</font><textcolor>{C("ink2")}</textcolor><label>$INFO[{S}.MPAA]</label><visible>!String.IsEmpty({S}.MPAA)</visible></control>
				<control type="label"><width>auto</width><height>44</height><aligny>center</aligny><font>xb_28</font><textcolor>{C("ink")}</textcolor><label>$INFO[{S}.Rating,★ ,]</label><visible>!String.IsEmpty({S}.Rating)</visible></control>
			</control>
			<control type="label"><left>{LEFT}</left><top>522</top><width>1100</width><height>36</height><font>semi_24</font><textcolor>{C("ink2")}</textcolor><label>$INFO[{S}.Genre]</label></control>
			<control type="textbox">
				<left>{LEFT}</left><top>572</top><width>900</width><height>102</height><font>reg_24</font><textcolor>{C("ink")}</textcolor>
				<label>$INFO[{S}.Plot]</label><autoscroll>false</autoscroll>
			</control>
			<!-- the one button: where to start (Resume / Next up / Start watching) -->
			<control type="button" id="9201">
				<left>{LEFT}</left><top>724</top><width>480</width><height>68</height><label></label>
				<texturefocus border="32" colordiffuse="{C("ink")}">sd/pill_64.png</texturefocus>
				<texturenofocus border="32" colordiffuse="{C("ink")}">sd/pill_64.png</texturenofocus>
				<onup>noop</onup><onleft>noop</onleft><onright>noop</onright>
				{down}
				{play}
			</control>
			<control type="grouplist">
				<left>{LEFT}</left><top>724</top><width>480</width><height>68</height>
				<orientation>horizontal</orientation><align>center</align><itemgap>16</itemgap><usecontrolcoords>true</usecontrolcoords>
				<control type="image"><top>24</top><width>20</width><height>20</height><texture colordiffuse="{C("on_ink")}">sd/tri_right.png</texture></control>
				<control type="label"><width>auto</width><height>68</height><aligny>center</aligny><font>xb_26</font><textcolor>{C("on_ink")}</textcolor><label>$VAR[Series_StartLabel]</label></control>
			</control>
			<control type="grouplist">
				<left>{LEFT + 480 + 32}</left><top>724</top><width>1100</width><height>68</height>
				<orientation>horizontal</orientation><itemgap>20</itemgap><usecontrolcoords>true</usecontrolcoords>
				<control type="label"><width>auto</width><height>68</height><aligny>center</aligny><font>semi_26</font><textcolor>{C("ink")}</textcolor><label>$INFO[{P('next.title')}]</label></control>
				<control type="label"><width>auto</width><height>68</height><aligny>center</aligny><font>reg_24</font><textcolor>{C("ink2")}</textcolor><label>$INFO[{P('next.sub')}]</label></control>
			</control>'''


# ---- seasons ------------------------------------------------------------------------------------------------------
def season_item(on: bool) -> str:
    frame = (f'<control type="image"><left>-8</left><top>6</top><width>{SP_W + 16}</width><height>{SP_H + 16}</height>'
             f'<texture colordiffuse="{C("ink")}">sd/tile_o4_{SP_W + 16}x{SP_H + 16}_2x.png</texture><visible>Control.HasFocus(9310)</visible></control>') if on else ""
    mark = (f'<control type="image"><left>0</left><top>{14 + SP_H + 76}</top><width>{SP_W}</width><height>4</height>'
            f'<texture colordiffuse="{C("ink")}">common/white.png</texture></control>') if on else ""
    mask = f"sd/tile_fill_{SP_W}x{SP_H}_2x.png"
    ink = C("ink") if on else C("ink2")
    return f'''					<control type="image"><left>0</left><top>14</top><width>{SP_W}</width><height>{SP_H}</height><texture diffuse="{mask}" colordiffuse="{C("wash")}">common/white.png</texture></control>
					<control type="image"><left>0</left><top>14</top><width>{SP_W}</width><height>{SP_H}</height><aspectratio>stretch</aspectratio><fadetime>120</fadetime><texture background="true" diffuse="{mask}">$VAR[Series_SeasonArt]</texture></control>{frame}
					<control type="label"><left>0</left><top>{14 + SP_H + 14}</top><width>{SP_W + 20}</width><height>30</height><font>semi_22</font><textcolor>{ink}</textcolor><label>$INFO[ListItem.Label]</label></control>
					<control type="label"><left>0</left><top>{14 + SP_H + 44}</top><width>{SP_W + 20}</width><height>26</height><font>semi_18</font><textcolor>{C("ink2")}</textcolor><label>$VAR[Series_SeasonSub]</label></control>{mark}'''


def seasons() -> str:
    return f'''			<!-- seasons (more than one) -->
			<control type="group">
				<visible>{MULTI}</visible>
				<control type="grouplist">
					<left>{LEFT}</left><top>{PEEK_Y - 6}</top><width>900</width><height>48</height>
					<orientation>horizontal</orientation><itemgap>16</itemgap><usecontrolcoords>true</usecontrolcoords>
					<control type="label"><width>auto</width><height>48</height><aligny>center</aligny><font>xb_34</font><textcolor>{C("ink")}</textcolor><label>Seasons</label></control>
					<control type="label"><top>3</top><width>auto</width><height>48</height><aligny>center</aligny><font>semi_26</font><textcolor>{C("ink2")}</textcolor><label>$INFO[Container(9310).NumItems]</label><visible>Integer.IsGreater(Container(9310).NumItems,0)</visible></control>
				</control>
			</control>
			<!-- the seasons' tab line, margin to margin; the season shown marks it in ink -->
			<control type="image">
				<left>{LEFT}</left><top>{SEA_LIST_Y + 14 + SP_H + 78}</top><width>{WIDTH}</width><height>2</height>
				<texture colordiffuse="$VAR[Series_Line]">common/white.png</texture>
				<visible>{MULTI}</visible>
			</control>
			<control type="list" id="9310">
				<left>0</left><top>{SEA_LIST_Y}</top><width>{LIST_W}</width><height>{SEA_ITEM_H}</height>
				<orientation>horizontal</orientation><scrolltime tween="cubic" easing="out">240</scrolltime><preloaditems>2</preloaditems>
				<!-- single season: faded out, not hidden (a hidden list never loads, and the episodes follow this one) -->
				<animation effect="fade" start="100" end="0" time="0" condition="!{MULTI}">Conditional</animation>
				<onup>9201</onup><ondown>9320</ondown><onleft>noop</onleft><onright>noop</onright><onback>9201</onback>
				<onclick>SetFocus(9320)</onclick>
				<itemlayout width="{SEA_ITEM_W}" height="{SEA_ITEM_H}">
					<control type="group"><left>{LEFT}</left>
{season_item(False)}
					</control>
				</itemlayout>
				<focusedlayout width="{SEA_ITEM_W}" height="{SEA_ITEM_H}">
					<control type="group"><left>{LEFT}</left>
{season_item(True)}
					</control>
				</focusedlayout>
				<content target="videos" sortby="playlist">$VAR[Series_PathSeasons]</content>
			</control>'''


# ---- episodes -----------------------------------------------------------------------------------------------------
def episode_item(on: bool) -> str:
    mask = f"sd/tile_fill_{ST_W}x{ST_H}_2x.png"
    frame = (f'\n\t\t\t\t\t<control type="image"><left>-8</left><top>8</top><width>{ST_W + 16}</width><height>{ST_H + 16}</height>'
             f'<texture colordiffuse="{C("ink")}">sd/tile_o4_{ST_W + 16}x{ST_H + 16}_2x.png</texture><visible>Control.HasFocus(9320)</visible></control>') if on else ""
    return f'''					<control type="image"><left>0</left><top>16</top><width>{ST_W}</width><height>{ST_H}</height><texture diffuse="{mask}" colordiffuse="{C("wash")}">common/white.png</texture></control>
					<control type="image"><left>0</left><top>16</top><width>{ST_W}</width><height>{ST_H}</height><aspectratio>stretch</aspectratio><fadetime>120</fadetime><texture background="true" diffuse="{mask}">$INFO[ListItem.Art(thumb)]</texture></control>
					<!-- watched: a tick; started: time left (the shared pill, tools/sd_pill.py) -->
					<control type="group"><left>{ST_W - 12}</left><top>{16 + 12}</top><include>SD_StatePill</include></control>
					<control type="progress">
						<left>20</left><top>{16 + ST_H - 22}</top><width>{ST_W - 40}</width><height>6</height><info>ListItem.PercentPlayed</info>
						<texturebg border="3,0,3,0" colordiffuse="99000000">sd/line_h6.png</texturebg>
						<midtexture border="3,0,3,0" colordiffuse="FFFFFFFF">sd/line_h6.png</midtexture>
						<lefttexture/><righttexture/><overlaytexture/>
						<visible>Integer.IsGreater(ListItem.PercentPlayed,0) + !Integer.IsGreater(ListItem.PlayCount,0)</visible>
					</control>{frame}
					<control type="label"><left>0</left><top>{16 + ST_H + 14}</top><width>{ST_W}</width><height>36</height><font>semi_26</font><textcolor>{C("ink")}</textcolor><scroll>{"true" if on else "false"}</scroll><label>$INFO[ListItem.Label]</label></control>
					<control type="label"><left>0</left><top>{16 + ST_H + 52}</top><width>{ST_W}</width><height>30</height><font>reg_21</font><textcolor>{C("ink2")}</textcolor><label>$VAR[Series_EpisodeFacts]</label></control>
					<control type="textbox"><left>0</left><top>{16 + ST_H + 88}</top><width>{ST_W}</width><height>56</height><font>reg_21</font><textcolor>{C("ink2")}</textcolor><label>$INFO[ListItem.Plot]</label><autoscroll>false</autoscroll></control>'''


def episodes() -> str:
    play = play_actions(f"$ESCINFO[{S}.Label]", "$ESCINFO[ListItem.Art(poster)]",
                        "S$INFO[ListItem.Season] E$INFO[ListItem.Episode]$ESCINFO[ListItem.Label,  ·  ,]",
                        "$ESCINFO[ListItem.FileNameAndPath]")
    return f'''			<!-- episodes (single season: in the seasons' place) -->
			<control type="group">
				<animation effect="slide" start="0,0" end="0,-{SINGLE_UP}" time="0" condition="!{MULTI}">Conditional</animation>
				<control type="grouplist">
					<left>{LEFT}</left><top>{EP_Y - 6}</top><width>1200</width><height>48</height>
					<orientation>horizontal</orientation><itemgap>16</itemgap><usecontrolcoords>true</usecontrolcoords>
					<control type="label"><width>auto</width><height>48</height><aligny>center</aligny><font>xb_34</font><textcolor>{C("ink")}</textcolor><label>$VAR[Series_EpisodesTitle]</label></control>
					<control type="label"><top>3</top><width>auto</width><height>48</height><aligny>center</aligny><font>semi_26</font><textcolor>{C("ink2")}</textcolor><label>$INFO[Container(9320).NumItems]</label><visible>Integer.IsGreater(Container(9320).NumItems,0)</visible></control>
				</control>
				<control type="label">
					<left>{LEFT}</left><top>{EP_LIST_Y + 110}</top><width>{WIDTH}</width><height>40</height><font>reg_24</font><textcolor>{C("ink2")}</textcolor>
					<label>Loading episodes…</label><visible>!Integer.IsGreater(Container(9320).NumItems,0)</visible>
				</control>
				<control type="list" id="9320">
					<left>0</left><top>{EP_LIST_Y}</top><width>{LIST_W}</width><height>{EP_ITEM_H}</height>
					<orientation>horizontal</orientation><scrolltime tween="cubic" easing="out">260</scrolltime><preloaditems>2</preloaditems>
					<onup condition="{MULTI}">9310</onup><onup condition="!{MULTI}">9201</onup>
					<ondown condition="{HAS_CAST}">9330</ondown><ondown condition="!{HAS_CAST}">9340</ondown>
					<onleft>noop</onleft><onright>noop</onright><onback>9201</onback>
					{play}
					<itemlayout width="{EP_ITEM_W}" height="{EP_ITEM_H}">
					<control type="group"><left>{LEFT}</left>
{episode_item(False)}
					</control>
					</itemlayout>
					<focusedlayout width="{EP_ITEM_W}" height="{EP_ITEM_H}">
					<control type="group"><left>{LEFT}</left>
{episode_item(True)}
					</control>
					</focusedlayout>
					<content target="videos" sortby="playlist">$VAR[Series_PathEpisodes]</content>
				</control>
			</control>'''


# ---- cast and details ---------------------------------------------------------------------------------------------
CAST_MAX = 15
DETAILS = [("Status", "d.status"), ("On the air", "d.years"), ("Episodes", "d.episodes"), ("Episode length", "d.runtime"),
           ("Network", "d.network"), ("Created by", "d.creator"), ("Country", "d.country"), ("Language", "d.language")]


def cast_item(on: bool) -> str:
    ring = (f'<control type="image"><left>-6</left><top>10</top><width>{FACE + 12}</width><height>{FACE + 12}</height>'
            f'<texture colordiffuse="{C("ink")}">sd/ring_cast.png</texture><visible>Control.HasFocus(9330)</visible></control>') if on else ""
    return f'''					<control type="image"><left>0</left><top>16</top><width>{FACE}</width><height>{FACE}</height><texture diffuse="sd/mask_face.png" colordiffuse="{C("wash")}">common/white.png</texture></control>
					<control type="image"><left>0</left><top>16</top><width>{FACE}</width><height>{FACE}</height><aspectratio>stretch</aspectratio><fadetime>120</fadetime><texture background="true" diffuse="sd/mask_face.png">$INFO[ListItem.Icon]</texture></control>{ring}
					<control type="label"><left>-10</left><top>{16 + FACE + 16}</top><width>{FACE + 20}</width><height>30</height><align>center</align><font>semi_22</font><textcolor>{C("ink")}</textcolor><label>$INFO[ListItem.Label]</label></control>
					<control type="label"><left>-10</left><top>{16 + FACE + 46}</top><width>{FACE + 20}</width><height>28</height><align>center</align><font>reg_20</font><textcolor>{C("ink2")}</textcolor><label>$INFO[ListItem.Label2]</label></control>'''


def cast() -> str:
    items = []
    for n in range(CAST_MAX):
        items.append(f'''					<item>
						<label>$INFO[{P(f"cast.{n}.name")}]</label><label2>$INFO[{P(f"cast.{n}.role")}]</label2>
						<icon>$INFO[{P(f"cast.{n}.thumb")}]</icon><onclick>noop</onclick>
						<visible>!String.IsEmpty({P(f"cast.{n}.name")})</visible>
					</item>''')
    rows = []
    for label, prop in DETAILS:
        rows.append(f'''					<control type="group">
						<width>1400</width><height>{ROW_H}</height>
						<visible>!String.IsEmpty({P(prop)})</visible>
						<control type="label"><left>0</left><top>0</top><width>320</width><height>{ROW_H}</height><aligny>center</aligny><font>semi_24</font><textcolor>{C("ink2")}</textcolor><label>{label}</label></control>
						<control type="label"><left>320</left><top>0</top><width>1080</width><height>{ROW_H}</height><aligny>center</aligny><font>reg_24</font><textcolor>{C("ink")}</textcolor><label>$INFO[{P(prop)}]</label></control>
						<control type="image"><left>0</left><top>{ROW_H - 2}</top><width>1400</width><height>2</height><texture colordiffuse="$VAR[Series_Line]">common/white.png</texture></control>
					</control>''')
    return f'''			<!-- cast, then the details -->
			<control type="group">
				<animation effect="slide" start="0,0" end="0,-{SINGLE_UP}" time="0" condition="!{MULTI}">Conditional</animation>
				<control type="label"><left>{LEFT}</left><top>{CAST_Y - 6}</top><width>900</width><height>48</height><aligny>center</aligny><font>xb_34</font><textcolor>{C("ink")}</textcolor><label>Cast</label><visible>{HAS_CAST}</visible></control>
				<control type="list" id="9330">
					<left>0</left><top>{CAST_LIST_Y}</top><width>{LIST_W}</width><height>{CAST_ITEM_H}</height>
					<orientation>horizontal</orientation><scrolltime tween="cubic" easing="out">240</scrolltime><preloaditems>2</preloaditems>
					<onup>9320</onup><ondown>noop</ondown><onleft>noop</onleft><onright>noop</onright><onback>9201</onback>
					<itemlayout width="{CAST_ITEM_W}" height="{CAST_ITEM_H}">
					<control type="group"><left>{LEFT}</left>
{cast_item(False)}
					</control>
					</itemlayout>
					<focusedlayout width="{CAST_ITEM_W}" height="{CAST_ITEM_H}">
					<control type="group"><left>{LEFT}</left>
{cast_item(True)}
					</control>
					</focusedlayout>
					<content>
{chr(10).join(items)}
					</content>
				</control>
				<!-- no cast: Down from the episodes still reaches the details -->
				<control type="button" id="9340">
					<left>{LEFT}</left><top>{CAST_Y}</top><width>10</width><height>10</height><texturefocus/><texturenofocus/><label></label>
					<onup>9320</onup><ondown>noop</ondown><onback>9201</onback>
					<visible allowhiddenfocus="true">false</visible>
				</control>
				<control type="label"><left>{LEFT}</left><top>{DET_Y - 6}</top><width>900</width><height>48</height><aligny>center</aligny><font>xb_34</font><textcolor>{C("ink")}</textcolor><label>About the show</label></control>
				<control type="grouplist">
					<left>{LEFT}</left><top>{DET_Y + 50}</top><width>1400</width><height>{ROW_H * len(DETAILS)}</height>
					<orientation>vertical</orientation><itemgap>0</itemgap>
{chr(10).join(rows)}
				</control>
			</control>'''


def window() -> str:
    browse = "[Control.HasFocus(9310) | Control.HasFocus(9320)]"
    deep = "[Control.HasFocus(9330) | Control.HasFocus(9340)]"
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_series.py - edit that script, not this file. The series page: hero, seasons,
     episodes, cast and details (see the script). -->
<window type="window" id="{WIN}">
	<defaultcontrol>9201</defaultcontrol>
	<!-- opened (Open on the info page clears sd.series.away): the hero, and a new load; back from POV, where you were
	     (sd_series_back reloads once POV is done) -->
	<onload condition="String.IsEmpty({HP}(sd.series.away))">SetFocus(9201)</onload>
	<onload condition="String.IsEmpty({HP}(sd.series.away))">SetProperty(sd.series.focus,9201,home)</onload>
	<onload condition="String.IsEmpty({HP}(sd.series.away))">ClearProperty(sd.series.nextkey.s,home)</onload>
	<onload condition="String.IsEmpty({HP}(sd.series.away))">ClearProperty(sd.series.nextkey.e,home)</onload>
	<onload condition="String.IsEmpty({HP}(sd.series.away))">SetProperty(sd.series.stamp,$INFO[{TMDB}].$INFO[System.Time(hh:mm:ss)],home)</onload>
	<backgroundcolor>$VAR[C_ground]</backgroundcolor>
	<include>Anim_WindowOpenClose</include>
	<controls>
{background()}
		<include>Series_Data</include>
		<control type="group">
			<!-- one slide per step: the browse offset stays on past it, the cast's adds to it (two at once, one
			     reversing as the other starts, rubber-banded) -->
			{slide(browse + " | " + deep, BROWSE_OFF)}
			{slide(deep + " + " + MULTI, CAST_OFF - BROWSE_OFF)}
			{slide(deep + " + !" + MULTI, CAST_OFF_1 - BROWSE_OFF)}
{hero()}
{seasons()}
{episodes()}
{cast()}
		</control>
		<include>PovCover</include>
	</controls>
</window>
'''


# ---- includes: data, paths, words ---------------------------------------------------------------------------------
def includes() -> str:
    # watching from the page: no loads while away (Kodi refetches every list when the page comes back from full
    # screen, all at once); sd_series_back reloads in order with a new stamp
    home = f"[String.IsEmpty({HP}(sd.series.away)) | String.IsEmpty({HP}(sd.series.played))]"

    def loaded(tag: str) -> str:
        return f"String.IsEqual({HP}(sd.loaded.{tag}),{STAMP}) + " + home

    placed_s = f"String.IsEqual({HP}(sd.series.placed.s),{STAMP})"
    nxt = f"next=$INFO[{P('next.season')}]"
    base = "plugin://plugin.video.ppgrid/?media=tvshows&amp;tmdb_id=$INFO[" + TMDB + "]&amp;stamp=$INFO[" + STAMP + "]"
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_series.py - edit that script, not this file. -->
<includes>
	<!-- the show (its colour, where to start, cast, details); its lists load after it, one at a time -->
	<include name="Series_Data">
		<control type="list" id="9300">
			<left>0</left><top>0</top><width>1</width><height>1</height>
			<itemlayout width="1" height="1"/><focusedlayout width="1" height="1"/>
			<content target="videos" sortby="playlist">$VAR[Series_PathShow]</content>
		</control>
	</include>
	<variable name="Series_PathShow">
		<value condition="!String.IsEmpty({TMDB}) + !String.IsEmpty({STAMP}) + {home}">{base}&amp;mode=sd_series&amp;tag=sr</value>
	</variable>
	<variable name="Series_PathSeasons">
		<value condition="{loaded("sr")} + {LOADED}">{base}&amp;mode=sd_seasons&amp;{nxt}&amp;tag=ss</value>
	</variable>
	<variable name="Series_PathEpisodes">
		<value condition="{loaded("ss")} + {placed_s} + !String.IsEmpty(Container(9310).ListItem.Property(season))">{base}&amp;mode=sd_episodes&amp;season=$INFO[Container(9310).ListItem.Property(season)]&amp;{nxt}&amp;nexte=$INFO[{P('next.episode')}]&amp;tag=se</value>
	</variable>
	<!-- the show's colour (series.py: the backdrop's hue), or the theme's ground until it's known -->
	<variable name="Series_Tint">
		<value condition="Skin.HasSetting(sd.night) + !String.IsEmpty({P('tint.n')})">$INFO[{P('tint.n')}]</value>
		<value condition="!Skin.HasSetting(sd.night) + !String.IsEmpty({P('tint.d')})">$INFO[{P('tint.d')}]</value>
		<value condition="Skin.HasSetting(sd.night) + String.IsEqual({HP}(sd.series.tint.tmdb),{TMDB})">$INFO[{HP}(sd.series.tint.n)]</value>
		<value condition="String.IsEqual({HP}(sd.series.tint.tmdb),{TMDB})">$INFO[{HP}(sd.series.tint.d)]</value>
		<value condition="Skin.HasSetting(sd.night)">n_ground</value>
		<value>ground</value>
	</variable>
	<variable name="Series_Veil">
		<value condition="Skin.HasSetting(sd.night) + !String.IsEmpty({P('tint.n.veil')})">$INFO[{P('tint.n.veil')}]</value>
		<value condition="!Skin.HasSetting(sd.night) + !String.IsEmpty({P('tint.d.veil')})">$INFO[{P('tint.d.veil')}]</value>
		<value condition="Skin.HasSetting(sd.night) + String.IsEqual({HP}(sd.series.tint.tmdb),{TMDB})">$INFO[{HP}(sd.series.tint.n.veil)]</value>
		<value condition="String.IsEqual({HP}(sd.series.tint.tmdb),{TMDB})">$INFO[{HP}(sd.series.tint.d.veil)]</value>
		<value condition="Skin.HasSetting(sd.night)">DB16171B</value>
		<value>DBF4F4F1</value>
	</variable>
	<!-- rules on the page (the seasons' tab line, the details): see-through, so they hold on whatever colour the
	     show gives the page - light on a night page, dark on a day one -->
	<variable name="Series_Line">
		<value condition="Skin.HasSetting(sd.night)">3DFFFFFF</value>
		<value>29000000</value>
	</variable>
	<variable name="Series_Backdrop">
		<value condition="!String.IsEmpty({P('backdrop')})">$INFO[{P('backdrop')}]</value>
		<value>$INFO[{HP}(sd.series.fanart)]</value>
	</variable>
	<variable name="Series_Logo">
		<value condition="!String.IsEmpty({HP}(sd.series.logo))">$INFO[{HP}(sd.series.logo)]</value>
		<value>$INFO[{S}.Art(clearlogo)]</value>
	</variable>
	<variable name="Series_Title">
		<value condition="!String.IsEmpty({S}.Label)">$INFO[{S}.Label]</value>
		<value>$INFO[{HP}(sd.series.title)]</value>
	</variable>
	<variable name="Series_SeasonsWord">
		<value condition="Integer.IsEqual({P('seasons')},1)">1 season</value>
		<value condition="Integer.IsGreater({P('seasons')},1)">$INFO[{P('seasons')},, seasons]</value>
	</variable>
	<variable name="Series_StartLabel">
		<value condition="!String.IsEmpty({P('next.label')})">$INFO[{P('next.label')}]</value>
		<value>Finding your place…</value>
	</variable>
	<variable name="Series_SeasonArt">
		<value condition="!String.IsEmpty(ListItem.Art(gridposter))">$INFO[ListItem.Art(gridposter)]</value>
		<value>$INFO[ListItem.Art(poster)]</value>
	</variable>
	<variable name="Series_SeasonSub">
		<value condition="Integer.IsEqual(ListItem.Property(unwatchedepisodes),0) + Integer.IsGreater(ListItem.Property(totalepisodes),0)">Watched</value>
		<value condition="Integer.IsGreater(ListItem.Property(watchedepisodes),0)">$INFO[ListItem.Property(unwatchedepisodes),, left]</value>
		<value>$INFO[ListItem.Property(totalepisodes),, episodes]</value>
	</variable>
	<variable name="Series_EpisodesTitle">
		<value condition="{MULTI} + !String.IsEmpty(Container(9310).ListItem.Label)">$INFO[Container(9310).ListItem.Label]</value>
		<value>Episodes</value>
	</variable>
	<variable name="Series_EpisodeFacts">
		<value condition="Integer.IsGreater(ListItem.PercentPlayed,0) + !Integer.IsGreater(ListItem.PlayCount,0)">E$INFO[ListItem.Episode]$INFO[ListItem.Duration(mins),  ·  , min]$INFO[ListItem.PercentPlayed,  ·  ,% watched]</value>
		<value>E$INFO[ListItem.Episode]$INFO[ListItem.Duration(mins),  ·  , min]$INFO[ListItem.Rating,  ·  ★ ,]$INFO[ListItem.Premiered,  ·  ,]</value>
	</variable>
</includes>
'''


def timers() -> str:
    def placed(k: str) -> str:
        return f"String.IsEqual({HP}(sd.series.placed.{k}),{STAMP})"

    def loaded(tag: str) -> str:
        return f"String.IsEqual({HP}(sd.loaded.{tag}),{STAMP})"

    return f'''{BEGIN}\t<!-- the series page (tools/make_sd_series.py): start at the season and episode to watch, once per load; reload
\t     in order once you're back from POV (sd.series.away: 1 = played from here, 2 = POV took over) -->
\t<timer>
\t\t<name>sd_series_place_s</name>
\t\t<start reset="true">Window.IsActive({WIN}) + {loaded("ss")} + !{placed("s")} + Integer.IsGreater(Container(9310).NumItems,0)</start>
\t\t<onstart condition="!String.StartsWith({HP}(sd.series.spos),-)">SetFocus(9310,$INFO[{HP}(sd.series.spos)],absolute)</onstart>
\t\t<onstart condition="String.IsEqual({HP}(sd.series.focus),9201)">SetFocus(9201)</onstart>
\t\t<onstart condition="String.IsEqual({HP}(sd.series.focus),9310) | [String.IsEqual({HP}(sd.series.focus),9320) + {MULTI}]">SetFocus(9310)</onstart>
\t\t<onstart>SetProperty(sd.series.placed.s,$INFO[{STAMP}],home)</onstart>
\t\t<stop>{placed("s")}</stop>
\t</timer>
\t<timer>
\t\t<name>sd_series_place_e</name>
\t\t<start reset="true">Window.IsActive({WIN}) + {loaded("se")} + !{placed("e")} + Integer.IsGreater(Container(9320).NumItems,0)</start>
\t\t<onstart condition="!String.StartsWith({HP}(sd.series.epos),-)">SetFocus(9320,$INFO[{HP}(sd.series.epos)],absolute)</onstart>
\t\t<onstart>SetFocus($INFO[{HP}(sd.series.focus)])</onstart>
\t\t<onstart>SetProperty(sd.series.placed.e,$INFO[{STAMP}],home)</onstart>
\t\t<stop>{placed("e")}</stop>
\t</timer>
\t<timer>
\t\t<name>sd_series_away</name>
\t\t<start reset="true">String.IsEqual({HP}(sd.series.away),1) + !{BUSY}</start>
\t\t<onstart>SetProperty(sd.series.away,2,home)</onstart>
\t\t<stop>!String.IsEqual({HP}(sd.series.away),1)</stop>
\t</timer>
\t<timer>
\t\t<name>sd_series_played</name>
\t\t<start reset="true">String.IsEqual({HP}(sd.series.away),2) + Player.HasMedia</start>
\t\t<onstart>SetProperty(sd.series.played,1,home)</onstart>
\t\t<stop>!Player.HasMedia | String.IsEmpty({HP}(sd.series.away))</stop>
\t</timer>
\t<timer>
\t\t<name>sd_series_back</name>
\t\t<start reset="true">String.IsEqual({HP}(sd.series.away),2) + {BUSY} + !Player.HasMedia + Window.IsActive({WIN})</start>
\t\t<onstart condition="!String.IsEmpty({HP}(sd.series.played))">SetProperty(sd.series.stamp,$INFO[{TMDB}].$INFO[System.Time(hh:mm:ss)],home)</onstart>
\t\t<onstart>ClearProperty(sd.series.played,home)</onstart>
\t\t<onstart>ClearProperty(sd.series.away,home)</onstart>
\t\t<stop>String.IsEmpty({HP}(sd.series.away))</stop>
\t</timer>
{END}'''


def media() -> None:
    """the page's own textures, drawn at 2-4x their use (tools/make_sd_4k.py leaves them: HIRES)"""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("no Pillow: textures not redrawn")
        return
    sd = SKIN / "media" / "sd"

    def ease(t: float) -> float:
        return t * t * (3 - 2 * t)
    w = 1024
    h = Image.new("RGBA", (w, 4), (255, 255, 255, 0))
    for x in range(w):
        t = x / (w - 1)
        a = 1.0 if t < 0.3 else 1 - ease((t - 0.3) / 0.7)
        for y in range(4):
            h.putpixel((x, y), (255, 255, 255, round(255 * a)))
    h.save(sd / "series_fade_h.png")
    v = Image.new("RGBA", (4, 1024), (255, 255, 255, 0))
    for y in range(1024):
        a = ease(y / 1023)
        for x in range(4):
            v.putpixel((x, y), (255, 255, 255, round(255 * a)))
    v.save(sd / "series_fade_v.png")
    # the cast's focus ring: 200 units across, 5 thick, at 4x
    k, size = 4, 800
    big = Image.new("L", (size * k, size * k), 0)
    d = ImageDraw.Draw(big)
    d.ellipse((0, 0, size * k - 1, size * k - 1), fill=255)
    s = 20 * k
    d.ellipse((s, s, size * k - 1 - s, size * k - 1 - s), fill=0)
    ring = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    ring.putalpha(big.resize((size, size), Image.LANCZOS))
    ring.save(sd / "ring_cast.png")
    # the cast's photo mask: a disc at 4x its use (188 units), smooth on the 4K GUI
    size = 752
    big = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(big).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    face = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    face.putalpha(big.resize((size, size), Image.LANCZOS))
    face.save(sd / "mask_face.png")


if __name__ == "__main__":
    import sd_pill
    sd_pill.write()
    (OUT / f"Custom_{WIN}_Series.xml").write_text(window())
    (OUT / "Includes_Series.xml").write_text(includes())
    t = TIMERS.read_text()
    if BEGIN in t:
        t = t[:t.index(BEGIN)] + t[t.index(END) + len(END):]
    t = t.replace("</timers>", timers() + "</timers>")
    TIMERS.write_text(t)
    media()
    print(f"wrote Custom_{WIN}_Series.xml, Includes_Series.xml and the series timers")
