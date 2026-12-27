#!/usr/bin/env python3
"""Six Degrees Custom's Home: skin.sixdegrees.custom/1080i/Includes_HomeLines.xml

    Home · Movies · Series                    (Home_Tabs: the tabs switch as the focus lands on them)
    ●  Trending this week                     the active line: its films, the big name and the preview below
    ┃   [▢][▣][▢][▢][▢][▢][▢][See all]
    ┃   The Hunger Games: Sunrise on the Reaping
    ┃   Francis Lawrence · 2026 · ★ 7.8
    ┃                                          ┌─ (Home_MiniMap: the four lines out, a count box at each end)
    ○  Popular                                the next line
    ○  Trending on Trakt                      the one after (dimmer)
    ┃

Every POV list is a line, threaded on one vertical spine (the spine stops at the first and the last station).
Each line is its own list (Movies 9500 + n, Series 9540 + n), shown while it is the active line: sd.hline (Movies,
0...) and sd.hline.tv (Series, 100...), so each tab keeps its place. Up / Down only move the focus to the next line's
list - nothing reloads, and each line keeps its own place (a new one starts on its first poster). A line loads the
first time it is the active one (the grid helper: home=1, the properties Home's preview and boarding read; seeall=1,
a "See all" station at the end) and then stays loaded (sd.loaded.hl<line>); one load at a time, as only the active
line may start one. Button 9108 is the way in: the tabs, Back and Home's other parts focus it, and it hands the
focus to the active line's list once that has titles (onfocus, or Timers.xml sd_hline_enter while it loads); a line
with nothing on it says so, and 9108 keeps Up / Down working there. What reads "the line's title" (the preview, the
mini map, the timers) reads the focused list: Container.ListItem, with IN_LINE (inlined: $EXP doesn't work in timers).

Also here: Home_Tabs (the Home / Movies / Series words) and the timers (Timers.xml, between the BEGIN / END marks).
Home's own page, the user's collections, is tools/make_sd_hub.py's.

Run from the repo root:  python3 tools/make_sd_home.py
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

HomeLine = tuple[Any, ...]      # one of KINDS

OUT = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i/Includes_HomeLines.xml"
HELPER = "plugin://plugin.video.ppgrid/?home=1&amp;"
SECTION = "Window(Home).Property(sixdegrees.section)"
# Continue Watching lives on Home's Home tab only (tools/make_sd_hub.py: Trakt's paused films / episodes, Next Up)
MOVIE_LINES = [  # (name, helper query, colour, See all)
    ("Tonight's surprise", "mode=sd_surprise&amp;count=14", "l_route", False),
    ("Trending this week", "mode=build_movie_list&amp;action=tmdb_movies_trending", "l_lead", True),
    ("Popular", "mode=build_movie_list&amp;action=tmdb_movies_popular", "l_co", True),
    ("Trending on Trakt", "mode=build_movie_list&amp;action=trakt_movies_trending", "l_yg", True),
    ("Most watched", "mode=build_movie_list&amp;action=trakt_movies_most_watched", "l_own", True),
    ("Premieres", "mode=build_movie_list&amp;action=tmdb_movies_premieres", "l_dir", True),
    ("Latest releases", "mode=build_movie_list&amp;action=tmdb_movies_latest_releases", "l_lead", True),
    ("Upcoming", "mode=build_movie_list&amp;action=tmdb_movies_upcoming", "l_co", True),
    ("Blockbusters", "mode=build_movie_list&amp;action=tmdb_movies_blockbusters", "l_yg", True),
    ("Oscar winners", "mode=build_movie_list&amp;action=tmdb_oscar_winners", "l_own", True),
    ("Watched", "mode=build_movie_list&amp;action=watched_movies", "l_route", True),
]
TV_LINES = [
    ("Tonight's surprise", "mode=sd_surprise&amp;media=tvshows&amp;count=14", "l_route", False),
    ("Trending this week", "mode=build_tvshow_list&amp;action=tmdb_tv_trending", "l_lead", True),
    ("Popular", "mode=build_tvshow_list&amp;action=tmdb_tv_popular", "l_co", True),
    ("Trending on Trakt", "mode=build_tvshow_list&amp;action=trakt_tv_trending", "l_yg", True),
    ("Most watched", "mode=build_tvshow_list&amp;action=trakt_tv_most_watched", "l_own", True),
    ("Premieres", "mode=build_tvshow_list&amp;action=tmdb_tv_premieres", "l_dir", True),
    ("Upcoming", "mode=build_tvshow_list&amp;action=tmdb_tv_upcoming", "l_lead", True),
    ("Anime", "mode=build_tvshow_list&amp;action=tmdb_tvanime_popular", "l_co", True),
    ("Watched", "mode=build_tvshow_list&amp;action=watched_tvshows", "l_yg", True),
]
KINDS = [  # (kind, its lines, the state property, its first value, its section condition, its tab)
    ("movies", MOVIE_LINES, "sd.hline", 0, f"!String.IsEqual({SECTION},tvshows)", 9001),
    ("tvshows", TV_LINES, "sd.hline.tv", 100, f"String.IsEqual({SECTION},tvshows)", 9002),
]
SPINE_X = 89
TITLE_Y = 200          # the active line's station
NEXT_Y = (892, 960)    # the next two lines' stations
LIST_TOP, POSTER_W, POSTER_H, GAP = 284, 184, 276, 32
ITEM_W, PAD = POSTER_W + GAP, GAP // 2   # PAD: the poster's inset in its item
EMPTY = "We're still working on this route."


def prop(k: HomeLine) -> str:
    return f"Window(Home).Property({k[2]})"


def is_line(k: HomeLine, n: int) -> str:
    return f"[{k[4]} + String.IsEqual({prop(k)},{k[3] + n})]"


def any_line(pick: Callable) -> str:
    """the active line is pick(len(lines)) from its end / start, either tab"""
    return " | ".join(is_line(k, pick(len(k[1]))) for k in KINDS if 0 <= pick(len(k[1])) < len(k[1]))


def lid(k: HomeLine, n: int) -> int:
    """line n's list"""
    return (9500 if k[0] == "movies" else 9540) + n


ALL_LINES = [(k, n) for k in KINDS for n in range(len(k[1]))]
LOADED = " | ".join(f"[{is_line(k, n)} + !String.IsEmpty(Window(Home).Property(sd.loaded.hl{k[3] + n}))]" for k, n in ALL_LINES)
def loaded(k: HomeLine, n: int) -> str:
    return f"!String.IsEmpty(Window(Home).Property(sd.loaded.hl{k[3] + n}))" if 0 <= n < len(k[1]) else "true"


NEAR_LOADED = " | ".join(f"[{is_line(k, n)} + {loaded(k, n - 1)} + {loaded(k, n)} + {loaded(k, n + 1)}]" for k, n in ALL_LINES)
HAS_ITEMS = " | ".join(f"[{is_line(k, n)} + Integer.IsGreater(Container({lid(k, n)}).NumItems,0)]" for k, n in ALL_LINES)
IN_LINE = "[Integer.IsGreater(System.CurrentControlID,9499) + Integer.IsLess(System.CurrentControlID,9580)]"


def board(only: tuple[str, int] | None = None) -> str:
    """OK on a film / series: board the map there; on See all, that line's grid (only: this line's, for its own list)"""
    t = "String.IsEmpty(ListItem.Property(terminus))"
    acts = [f"ClearProperty(sixdegrees.r{r}.{f},home)" for r in range(1, 9)
            for f in ("dbid", "title", "year", "poster", "dir", "genre", "tmdb", "file", "col")]
    acts += ["SetProperty(sixdegrees.c.dbid,,home)",
             "SetProperty(sixdegrees.c.title,$ESCINFO[ListItem.Label],home)",
             "SetProperty(sixdegrees.c.year,$INFO[ListItem.Property(year)],home)",
             "SetProperty(sixdegrees.c.poster,$ESCINFO[ListItem.Art(poster)],home)",
             "SetProperty(sixdegrees.c.tmdb,$INFO[ListItem.Property(tmdb)],home)",
             "SetProperty(sixdegrees.c.file,$ESCINFO[ListItem.Property(file)],home)",
             "SetProperty(sixdegrees.c.dir,$ESCINFO[ListItem.Property(dir)],home)",
             "SetProperty(sixdegrees.c.genre,$ESCINFO[ListItem.Property(genre)],home)",
             "SetProperty(sixdegrees.c.col,route,home)",
             # the map's own logic stays the film one (kind); media = movies / tvshows picks the helper's data
             "SetProperty(sixdegrees.kind,movies,home)",
             "SetProperty(sixdegrees.media,$INFO[ListItem.Property(kind)],home)",
             "SetProperty(sixdegrees.from,start,home)",
             "SetProperty(sixdegrees.flip,$VAR[Map_FlipNext],home)",
             "ActivateWindow(1160)"]
    out = [f'<onclick condition="{t}">{a}</onclick>' for a in acts]
    # See all: the line's list a page at a time (the Index's grid)
    for k in KINDS:
        for n, (name, q, col, seeall) in enumerate(k[1]):
            if not seeall or (only and only != (k[0], n)):
                continue
            c = f"!{t}" if only else f"!{t} + {is_line(k, n)}"
            out += [f'<onclick condition="{c}">SetProperty(pp.grid.base,plugin://plugin.video.ppgrid/?{q},home)</onclick>',
                    f'<onclick condition="{c}">SetProperty(pp.grid.title,{name},home)</onclick>',
                    f'<onclick condition="{c}">SetProperty(sd.grid.colour,$VAR[C_{col}],home)</onclick>',
                    f'<onclick condition="{c}">SetProperty(pp.grid.page,1,home)</onclick>',
                    f'<onclick condition="{c}">ActivateWindow(1158)</onclick>']
    return "\n\t\t\t\t".join(out)


def updown() -> str:
    """9108's Up / Down: the line changes; sd_hline_enter (Timers.xml) moves in once it has titles"""
    out = []
    for k in KINDS:
        last = len(k[1]) - 1
        for n in range(len(k[1])):
            if n == 0:
                out.append(f'<onup condition="{is_line(k, 0)}">{k[5]}</onup>')
            else:
                out.append(f'<onup condition="{is_line(k, n)}">SetProperty({k[2]},{k[3] + n - 1},home)</onup>')
            if n < last:
                out.append(f'<ondown condition="{is_line(k, n)}">SetProperty({k[2]},{k[3] + n + 1},home)</ondown>')
    return "\n\t\t\t\t".join(out)


def line_updown(k: HomeLine, n: int) -> str:
    """a line's list: Up / Down set the line and go in by 9108 (straight on to that line's list when it has titles)"""
    last, v = len(k[1]) - 1, k[3] + n
    out = [f"<onup>{k[5]}</onup>"] if n == 0 else [f"<onup>SetProperty({k[2]},{v - 1},home)</onup>", "<onup>SetFocus(9108)</onup>"]
    out += [f"<ondown>SetProperty({k[2]},{v + 1},home)</ondown>", "<ondown>SetFocus(9108)</ondown>"] if n < last else ["<ondown>noop</ondown>"]
    return "\n\t\t\t\t".join(out)


def item(on: bool, me: int = 9110) -> str:
    zoom = (f'\n\t\t\t\t\t<animation type="Focus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="100" end="112" center="{PAD + POSTER_W // 2},{24 + POSTER_H // 2}" time="240" tween="sine" easing="inout"/></animation>'
            f'\n\t\t\t\t\t<animation type="Unfocus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="112" end="100" center="{PAD + POSTER_W // 2},{24 + POSTER_H // 2}" time="240" tween="sine" easing="inout"/></animation>') if on else ""
    frame = (f'\n\t\t\t\t\t<control type="image"><left>{PAD - 8}</left><top>16</top><width>{POSTER_W + 16}</width><height>{POSTER_H + 16}</height><texture colordiffuse="$VAR[C_ink]">sd/frame_{POSTER_W + 16}x{POSTER_H + 16}_2x.png</texture><visible>Control.HasFocus({me})</visible></control>') if on else ""
    return f'''\t\t\t\t<control type="group">{zoom}
\t\t\t\t\t<control type="image"><left>{PAD - 12}</left><top>16</top><width>{POSTER_W + 24}</width><height>{POSTER_H + 40}</height><texture border="40" colordiffuse="$VAR[C_shadow]">sd/shadow_poster.png</texture><visible>String.IsEmpty(ListItem.Property(terminus))</visible></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{POSTER_W}</width><height>{POSTER_H}</height><texture diffuse="sd/mask_{POSTER_W}x{POSTER_H}_2x.png" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>
\t\t\t\t\t<control type="label"><left>{PAD + 10}</left><top>34</top><width>{POSTER_W - 20}</width><height>{POSTER_H - 20}</height><font>semi_20</font><textcolor>$VAR[C_ink2]</textcolor><wrapmultiline>true</wrapmultiline><label>$INFO[ListItem.Label]</label><visible>String.IsEmpty(ListItem.Property(terminus))</visible></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{POSTER_W}</width><height>{POSTER_H}</height><aspectratio>stretch</aspectratio><fadetime>150</fadetime><texture background="true" diffuse="sd/mask_{POSTER_W}x{POSTER_H}_2x.png">$INFO[ListItem.Art(gridposter)]</texture><visible>String.IsEmpty(ListItem.Property(terminus))</visible></control>
\t\t\t\t\t<control type="group"><visible>!String.IsEmpty(ListItem.Property(terminus))</visible>
\t\t\t\t\t\t<control type="image"><left>{PAD + POSTER_W // 2 - 17}</left><top>{24 + POSTER_H // 2 - 44}</top><width>34</width><height>34</height><texture colordiffuse="$VAR[C_ink2]">sd/disc_34.png</texture></control>
\t\t\t\t\t\t<control type="label"><left>{PAD}</left><top>{24 + POSTER_H // 2}</top><width>{POSTER_W}</width><height>40</height><align>center</align><font>semi_24</font><textcolor>$VAR[C_ink]</textcolor><label>See all</label></control>
\t\t\t\t\t</control>{frame}
\t\t\t\t</control>'''


def variables() -> list[str]:
    out = ['\t<expression name="Home_Is_home">String.IsEqual(' + SECTION + ',home)</expression>',
           '\t<expression name="Home_Is_series">String.IsEqual(' + SECTION + ',tvshows)</expression>',
           f'\t<expression name="Home_LineLoaded">{LOADED}</expression>',
           f'\t<expression name="Home_LineHasItems">{HAS_ITEMS}</expression>',
           f'\t<expression name="Home_NearLoaded">{NEAR_LOADED}</expression>',
           f'\t<expression name="Home_LineFirst">{any_line(lambda L: 0)}</expression>',
           f'\t<expression name="Home_LineLast">{any_line(lambda L: L - 1)}</expression>',
           f'\t<expression name="Home_Next1Last">{any_line(lambda L: L - 2)}</expression>',
           f'\t<expression name="Home_Next2Last">{any_line(lambda L: L - 3)}</expression>',
           ]
    # each line's source: while it is the active line, for good once loaded (the helper stamps sd.loaded.hl<line>), and
    # - its tab open, POV not busy - as soon as the line above has loaded: the tab's lines preload one after another
    for k in KINDS:
        for n, (name, q, col, seeall) in enumerate(k[1]):
            v = k[3] + n
            # Series also goes on once Movies' last line has loaded (Kodi starts on Movies): ready before you open it
            tab = k[4] if k is KINDS[0] else f"[{k[4]} | !String.IsEmpty(Window(Home).Property(sd.loaded.hl{KINDS[0][3] + len(KINDS[0][1]) - 1}))]"
            turn = f"{tab} + String.IsEmpty(Window(Home).Property(sd.pov.busy))" + (
                f" + !String.IsEmpty(Window(Home).Property(sd.loaded.hl{v - 1}))" if n else "")
            out += [f'\t<variable name="Home_LinePath_{v}">',
                    f'\t\t<value condition="{is_line(k, n)} | !String.IsEmpty(Window(Home).Property(sd.loaded.hl{v})) | [{turn}]">'
                    f'{HELPER}{q}{"&amp;seeall=1" if seeall else ""}&amp;tag=hl{v}&amp;stamp=1</value>',
                    '\t</variable>']

    def var(name: str, pick: Callable) -> None:
        out.append(f'\t<variable name="{name}">')
        for k in KINDS:
            for n in range(len(k[1])):
                v = pick(k[1], n)
                if v is not None:
                    out.append(f'\t\t<value condition="{is_line(k, n)}">{v}</value>')
        out.append('\t</variable>')
    var("Home_LineName", lambda L, n: L[n][0])
    var("Home_LineCol", lambda L, n: f"$VAR[C_{L[n][2]}]")
    for j in (1, 2):
        var(f"Home_Next{j}Name", lambda L, n, j=j: L[n + j][0] if n + j < len(L) else None)
        var(f"Home_Next{j}Col", lambda L, n, j=j: f"$VAR[C_{L[n + j][2]}]" if n + j < len(L) else None)
    return out


def spine() -> str:
    """the spine: above the active station (not on the first line), down to each next station shown, and on past
    the second (unless that one is the last)"""
    segs = [(150, TITLE_Y, "!$EXP[Home_LineFirst]"),
            (TITLE_Y, NEXT_Y[0], "!$EXP[Home_LineLast]"),
            (NEXT_Y[0], NEXT_Y[1], "!$EXP[Home_LineLast] + !$EXP[Home_Next1Last]"),
            (NEXT_Y[1], 1080, "!$EXP[Home_LineLast] + !$EXP[Home_Next1Last] + !$EXP[Home_Next2Last]")]
    return "\n".join(f'\t\t\t<control type="image"><left>{SPINE_X - 3}</left><top>{a}</top><width>6</width><height>{b - a}</height><texture colordiffuse="$VAR[C_l_route]">common/white.png</texture><visible>{c}</visible></control>'
                     for a, b, c in segs)


def next_line(j: int) -> str:
    y = NEXT_Y[j - 1]
    vis = "!$EXP[Home_LineLast]" + (" + !$EXP[Home_Next1Last]" if j == 2 else "")
    fade = '<animation effect="fade" start="100" end="55" time="0" condition="true">Conditional</animation>' if j == 2 else ""
    return f'''\t\t\t<control type="group">
\t\t\t\t<visible>{vis}</visible>
\t\t\t\t<control type="image"><left>{SPINE_X - 12}</left><top>{y - 12}</top><width>24</width><height>24</height><texture colordiffuse="$VAR[C_card]">sd/disc_18.png</texture></control>
\t\t\t\t<control type="group">{fade}
\t\t\t\t<control type="image"><left>{SPINE_X - 12}</left><top>{y - 12}</top><width>24</width><height>24</height><texture colordiffuse="$VAR[Home_Next{j}Col]">sd/ring_18_5.png</texture></control>
\t\t\t\t<control type="label"><left>{SPINE_X + 34}</left><top>{y - 18}</top><width>800</width><height>36</height><aligny>center</aligny><font>semi_24</font><textcolor>$VAR[C_ink3]</textcolor><label>$VAR[Home_Next{j}Name]</label></control>
\t\t\t\t</control>
\t\t\t</control>'''


def line_list(k: HomeLine, n: int) -> str:
    me, v = lid(k, n), k[3] + n
    return f'''\t\t\t<control type="list" id="{me}">
\t\t\t\t<left>{SPINE_X + 20}</left><top>{LIST_TOP}</top><width>{1920 - SPINE_X - 20}</width><height>{POSTER_H + 60}</height>
\t\t\t\t<orientation>horizontal</orientation><scrolltime tween="sine" easing="inout">300</scrolltime>
\t\t\t\t<visible allowhiddenfocus="true">!String.IsEqual({SECTION},home) + {k[4]} + {is_line(k, n)}</visible>
\t\t\t\t<onback>{k[5]}</onback>
\t\t\t\t{line_updown(k, n)}
\t\t\t\t<onfocus>SetProperty(sixdegrees.homefocus,9108,home)</onfocus>
\t\t\t\t<oninfo condition="String.IsEmpty(ListItem.Property(terminus))">Action(Info)</oninfo>
\t\t\t\t{board((k[0], n))}
\t\t\t\t<itemlayout width="{ITEM_W}" height="{POSTER_H + 60}">
{item(False, me)}
\t\t\t\t</itemlayout>
\t\t\t\t<focusedlayout width="{ITEM_W}" height="{POSTER_H + 60}">
{item(True, me)}
\t\t\t\t</focusedlayout>
\t\t\t\t<content target="videos">$VAR[Home_LinePath_{v}]</content>
\t\t\t</control>'''


def lines_include() -> str:
    empty = "$EXP[Home_LineLoaded] + !$EXP[Home_LineHasItems]"
    enter = "\n\t\t\t\t".join(f'<onfocus condition="{is_line(k, n)} + Integer.IsGreater(Container({lid(k, n)}).NumItems,0)">SetFocus({lid(k, n)})</onfocus>'
                                for k, n in ALL_LINES)
    lists = "\n".join(line_list(k, n) for k, n in ALL_LINES)
    skeleton = "\n".join(f'\t\t\t\t<control type="image"><left>{SPINE_X + 20 + PAD + i * ITEM_W}</left><top>{LIST_TOP + 24}</top><width>{POSTER_W}</width><height>{POSTER_H}</height>'
                         f'<texture diffuse="sd/mask_{POSTER_W}x{POSTER_H}_2x.png" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>'
                         for i in range((1920 - SPINE_X - 20) // ITEM_W + 1))
    return f'''\t<include name="Home_Lines">
\t\t<control type="group">
\t\t\t<visible>!$EXP[Home_Is_home]</visible>
\t\t\t<!-- the spine, the active line's station and name, the next two lines' -->
{spine()}
\t\t\t<control type="image"><left>{SPINE_X - 16}</left><top>{TITLE_Y - 16}</top><width>32</width><height>32</height><texture colordiffuse="$VAR[C_card]">sd/disc_26.png</texture></control>
\t\t\t<control type="image"><left>{SPINE_X - 16}</left><top>{TITLE_Y - 16}</top><width>32</width><height>32</height><texture colordiffuse="$VAR[Home_LineCol]">sd/ring_26_7.png</texture></control>
\t\t\t<control type="label"><left>{SPINE_X + 34}</left><top>{TITLE_Y - 22}</top><width>1200</width><height>44</height><aligny>center</aligny><font>xb_28</font><textcolor>$VAR[C_ink]</textcolor><label>$VAR[Home_LineName]</label></control>
{next_line(1)}
{next_line(2)}
\t\t\t<!-- the active line while it loads: its poster shapes, and the titles' posters fade in as they arrive -->
\t\t\t<control type="group">
\t\t\t\t<visible>!$EXP[Home_LineLoaded] + !$EXP[Home_LineHasItems]</visible>
{skeleton}
\t\t\t</control>
\t\t\t<!-- a line with nothing on it -->
\t\t\t<control type="group">
\t\t\t\t<visible>{empty}</visible>
\t\t\t\t<control type="image"><left>{SPINE_X + 34}</left><top>{LIST_TOP + 24}</top><width>{POSTER_W}</width><height>{POSTER_H}</height><texture diffuse="sd/mask_{POSTER_W}x{POSTER_H}_2x.png" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>
\t\t\t\t<control type="image"><left>{SPINE_X + 34 + POSTER_W // 2 - 13}</left><top>{LIST_TOP + 24 + POSTER_H // 2 - 13}</top><width>26</width><height>26</height><texture colordiffuse="$VAR[C_ink3]">sd/ring_26_7.png</texture></control>
\t\t\t\t<control type="label"><left>{SPINE_X + 34 + POSTER_W + 32}</left><top>{LIST_TOP + 24 + POSTER_H // 2 - 40}</top><width>1200</width><height>44</height><aligny>center</aligny><font>semi_30</font><textcolor>$VAR[C_ink2]</textcolor><label>{EMPTY}</label></control>
\t\t\t\t<control type="label"><left>{SPINE_X + 34 + POSTER_W + 32}</left><top>{LIST_TOP + 24 + POSTER_H // 2 + 8}</top><width>1200</width><height>34</height><aligny>center</aligny><font>reg_22</font><textcolor>$VAR[C_ink3]</textcolor><label>Nothing stops here yet. ▲ ▼ for the other lines</label></control>
\t\t\t</control>
\t\t</control>
\t\t<control type="group" id="9109">
\t\t\t<!-- the way in: hands the focus to the active line's list (once it has titles) -->
\t\t\t<control type="button" id="9108">
\t\t\t\t<left>{SPINE_X + 20}</left><top>{LIST_TOP}</top><width>10</width><height>10</height>
\t\t\t\t<texturefocus /><texturenofocus />
\t\t\t\t<visible>!$EXP[Home_Is_home]</visible>
\t\t\t\t<onback>{KINDS[0][5]}</onback>
\t\t\t\t<onleft>noop</onleft><onright>noop</onright>
\t\t\t\t{enter}
\t\t\t\t{updown()}
\t\t\t</control>
{lists}
\t\t</control>
\t</include>'''


# ---- the tabs ---------------------------------------------------------------------------------------------------
# (id, word, section, text width at xb_26); centred on the screen
TABS = [(9008, "Home", "home", 72), (9001, "Movies", "movies", 85), (9002, "Series", "tvshows", 75)]
TAB_GAP, TAB_Y = 12, 62


def tabs_include() -> str:
    total = sum(w + 32 for *_r, w in TABS) + TAB_GAP * (len(TABS) - 1)
    x = 960 - total // 2
    down = "<ondown>9108</ondown>"
    out = ['\t<include name="Home_Tabs">']
    for i, (cid, word, sec, w) in enumerate(TABS):
        left = TABS[i - 1][0] if i else 9007
        right = TABS[i + 1][0] if i + 1 < len(TABS) else 9005
        on = f"String.IsEqual({SECTION},{sec})" + (f" | String.IsEmpty({SECTION})" if sec == "movies" else "")
        out.append(f'''\t\t<control type="button" id="{cid}">
\t\t\t<left>{x}</left><top>{TAB_Y}</top><width>{w + 32}</width><height>48</height>
\t\t\t<font>xb_26</font><textcolor>clear</textcolor><focusedcolor>clear</focusedcolor><label>{word}</label>
\t\t\t<texturefocus border="24" colordiffuse="$VAR[C_ink]">sd/pill_48.png</texturefocus><texturenofocus />
\t\t\t<onfocus>SetProperty(sixdegrees.section,{sec},home)</onfocus>
\t\t\t<onleft>{left}</onleft><onright>{right}</onright>
\t\t\t{down if sec != "home" else "<ondown>9939</ondown>"}
\t\t</control>
\t\t<control type="label"><left>{x + 16}</left><top>{TAB_Y}</top><width>{w + 12}</width><height>48</height><font>xb_26</font><textcolor>$VAR[C_on_ink]</textcolor><aligny>center</aligny><label>{word}</label><visible>Control.HasFocus({cid})</visible></control>
\t\t<control type="label"><left>{x + 16}</left><top>{TAB_Y}</top><width>{w + 12}</width><height>48</height><font>xb_26</font><textcolor>$VAR[C_ink]</textcolor><aligny>center</aligny><label>{word}</label><visible>!Control.HasFocus({cid}) + [{on}]</visible></control>
\t\t<control type="label"><left>{x + 16}</left><top>{TAB_Y}</top><width>{w + 12}</width><height>48</height><font>semi_26</font><textcolor>$VAR[C_ink2]</textcolor><aligny>center</aligny><label>{word}</label><visible>!Control.HasFocus({cid}) + ![{on}]</visible></control>
\t\t<control type="image"><left>{x + 16}</left><top>116</top><width>{w}</width><height>6</height><texture border="3,0,3,0" colordiffuse="$VAR[C_ink]">sd/line_h6.png</texture><visible>{on}</visible></control>''')
        x += w + 32 + TAB_GAP
    out.append('\t</include>')
    return "\n".join(out)


# ---- the preview's mini map -------------------------------------------------------------------------------------
# Inside Home_Preview's group (top 40). Moved down so its last box sits as far from the bottom as the clock from
# the top, and right so the boxes end under the clock's right edge. No dots: a box at each line's end with its count.
DX, DY = 53, 121
BOX_W, BOX_H = 46, 34
MM = [  # (list, colour, direction, line left, line right, line centre y, curve image, label row y, label align)
    (9211, "l_dir", "up", 1001, 1316, 610, ("mm_up", 1302, 604, 54, 52), 642, "left"),
    (9212, "l_lead", "right", 1427, 1803, 698, None, 630, "right"),
    (9214, "l_co", "left", 1001, 1282, 768, ("mm_left", 1268, 738, 70, 36), 800, "left"),
    (9213, "l_yg", "down", 1442, 1803, 832, ("mm_down", 1404, 790, 56, 48), 764, "right"),
]


def minimap() -> str:
    out = ['\t<include name="Home_MiniMap">',
           '\t\t<control type="group">',
           '\t\t\t<description>mini map</description>',
           '\t\t\t<visible>$EXP[Home_PvReady] + $EXP[Home_PvIsSelected]</visible>',
           f'\t\t\t<animation type="Visible" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="fade" start="0" end="100" time="260"/><effect type="zoom" start="94" end="100" center="{1380 + DX},{723 + DY}" time="260" tween="cubic" easing="out"/></animation>',
           '\t\t\t<animation type="Hidden" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="fade" start="100" end="0" time="160"/></animation>']
    for cid, col, d, x0, x1, cy, curve, ly, align in MM:
        c = f"$VAR[C_{col}]"
        bx = x0 if d in ("up", "left") else x1 - BOX_W
        out.append(f'\t\t\t<control type="group"><visible>Integer.IsGreater(Container({cid}).NumItems,0)</visible>')
        if curve:
            img, cxl, cyt, cw, ch = curve
            out.append(f'\t\t\t\t<control type="image"><left>{cxl + DX}</left><top>{cyt + DY}</top><width>{cw}</width><height>{ch}</height><texture colordiffuse="{c}">sd/{img}.png</texture></control>')
        out.append(f'\t\t\t\t<control type="image"><left>{x0 + DX}</left><top>{cy - 3 + DY}</top><width>{x1 - x0}</width><height>6</height><texture border="3,0,3,0" colordiffuse="{c}">sd/line_h6.png</texture></control>')
        out.append(f'\t\t\t\t<control type="image"><left>{bx + DX}</left><top>{cy - BOX_H // 2 + DY}</top><width>{BOX_W}</width><height>{BOX_H}</height><texture colordiffuse="$VAR[C_ground]">sd/box_46x34_fill.png</texture></control>')
        out.append(f'\t\t\t\t<control type="image"><left>{bx + DX}</left><top>{cy - BOX_H // 2 + DY}</top><width>{BOX_W}</width><height>{BOX_H}</height><texture colordiffuse="{c}">sd/box_46x34_o3.png</texture></control>')
        out.append(f'\t\t\t\t<control type="label"><left>{bx + DX}</left><top>{cy - BOX_H // 2 + DY + 1}</top><width>{BOX_W}</width><height>{BOX_H}</height><align>center</align><aligny>center</aligny><font>xb_16</font><textcolor>$VAR[C_ink]</textcolor><label>$INFO[Container({cid}).NumItems]</label></control>')
        if align == "left":
            gx, gw = x0 + DX, 840
        else:   # right-aligned names end with the box (the clock's right edge)
            gx, gw = x1 + DX - 840, 840
        out.append(f'\t\t\t\t<control type="grouplist"><left>{gx}</left><top>{ly + DY}</top><width>{gw}</width><height>36</height><orientation>horizontal</orientation><align>{align}</align><itemgap>0</itemgap><usecontrolcoords>true</usecontrolcoords>'
                   f'<control type="image"><left>0</left><top>2</top><width>32</width><height>32</height><texture colordiffuse="{c}">sd/badge_{d}.png</texture></control>'
                   f'<control type="label"><left>10</left><width max="640">auto</width><height>36</height><font>caps_18</font><textcolor>{c}</textcolor><label>$VAR[Home_PvName_{d}]</label></control></control>')
        out.append('\t\t\t</control>')
    # the centre card
    cx, cy = 1321 + DX, 639 + DY
    out += [f'\t\t\t<control type="image"><left>{cx}</left><top>{cy}</top><width>118</width><height>168</height><texture colordiffuse="$VAR[C_ground]">sd/ring_118x168_fill_2x.png</texture></control>',
            f'\t\t\t<control type="image"><left>{cx}</left><top>{cy}</top><width>118</width><height>168</height><texture colordiffuse="$VAR[C_ink]">sd/ring_118x168_2x.png</texture></control>',
            f'\t\t\t<control type="image"><left>{cx + 9}</left><top>{cy + 9}</top><width>100</width><height>150</height><texture diffuse="sd/mask_100x150_2x.png" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>',
            f'\t\t\t<control type="image"><left>{cx + 9}</left><top>{cy + 9}</top><width>100</width><height>150</height><aspectratio>scale</aspectratio><fadetime>150</fadetime><texture background="true" diffuse="sd/mask_100x150_2x.png">$INFO[Window(Home).Property(sixdegrees.pv.poster)]</texture></control>',
            '\t\t</control>', '\t</include>']
    return "\n".join(out)


def build() -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!-- GENERATED by tools/make_sd_home.py - edit that script, not this file. Home\'s lines, tabs, Home page and mini map (see the script). -->',
           '<includes>']
    out += variables()
    out += [lines_include(), tabs_include(), minimap(), '</includes>']
    return "\n".join(out) + "\n"


TIMERS = OUT.parent / "Timers.xml"
BEGIN, END = "\t<!-- BEGIN make_sd_home.py -->\n", "\t<!-- END make_sd_home.py -->\n"


def timers() -> str:
    """the way in waits on a loading line: once it has titles, the focus goes in ($EXP doesn't work in timers)"""
    enter = "\n".join(f'\t\t<onstart condition="{is_line(k, n)} + Integer.IsGreater(Container({lid(k, n)}).NumItems,0)">SetFocus({lid(k, n)})</onstart>'
                      for k, n in ALL_LINES)
    on_active = " | ".join(f"[{is_line(k, n)} + Control.HasFocus({lid(k, n)})]" for k, n in ALL_LINES)
    return (BEGIN + f"""\t<!-- Six Degrees Home lines (tools/make_sd_home.py): from the way in (9108) to the active line, once it has titles -->
\t<timer>
\t\t<name>sd_hline_enter</name>
\t\t<start reset="true">Window.IsActive(home) + !String.IsEqual({SECTION},home) + Control.HasFocus(9108) + [{HAS_ITEMS}]</start>
{enter}
\t\t<stop>true</stop>
\t</timer>
\t<!-- quick presses can leave the focus on a list that is no longer the active line: back in by the way in -->
\t<timer>
\t\t<name>sd_hline_sync</name>
\t\t<start reset="true">Window.IsActive(home) + !String.IsEqual({SECTION},home) + {IN_LINE} + ![{on_active}]</start>
\t\t<onstart>SetFocus(9108)</onstart>
\t\t<stop>true</stop>
\t</timer>
""" + END)


if __name__ == "__main__":
    OUT.write_text(build())
    t = TIMERS.read_text()
    if BEGIN in t:
        t = t[:t.index(BEGIN)] + t[t.index(END) + len(END):]
    TIMERS.write_text(t.replace("</timers>", timers() + "</timers>"))
    print("wrote", OUT.name, "and the Home timers")
