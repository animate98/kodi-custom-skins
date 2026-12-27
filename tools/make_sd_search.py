#!/usr/bin/env python3
"""Six Degrees Custom's Search: skin.sixdegrees.custom/1080i/Custom_1150_Search.xml + Includes_Search.xml

Someone opening Search has a title in mind, so the page is the query, a keyboard to type it and what matches it,
all on one screen: typing and browsing side by side, never a keyboard over the results.

    Search                                                                     2:22 PM
    dune|                                       (the query, large, where it always was)
    ──────────────────────────────────────────────────────────────────────────────────
    a b c d e f     Best match   Newest   Most popular   Highest rated    (sorts both rows)
    g h i j k l     Movies 20                        Dune  ·  2021  ·  Denis Villeneuve  ·  ★ 7.8
    m n o p q r     [poster] [poster] [poster] ...
    s t u v w x      Dune      Dune      Dune: Part Two
    y z 0 1 2 3     Series 8
    4 5 6 7 8 9     [poster] ...
    Space  Delete

The keyboard is the skin's own (instant, no Python per key): a key adds its character to sd.q, and keeps the query
before it under its length (sd.qh<x...x>, the length written as x's in sd.qn), so Delete steps back one character.
Both rows come from the grid helper's sd_search (TMDb's matches for films / series, best match first, as POV items).
The query reaches it URL-encoded, a second after the typing stops (and not while a row is still loading: a search
per keystroke starts too many Pythons at once): script.skinvariables' encoder (list 9095) writes
SixDegrees.Search.Encoded. Sorting is the rows' own (Kodi sorts the loaded items): best match keeps TMDb's order,
Newest by year, Most popular by votes, Highest rated by rating.

Focus: the keys (9300) first; Down to Space / Delete (9310). Right from the keys' last column (or Delete) goes to
the first row with results, Up from Movies to the sort row, Left from a row's first title (or the sort row) and
Back from the results return to the keys. Back on the keys closes Search. OK on a title opens its station page.
The query stays while Search is open (and on return from a title); leaving for Home clears it.

Ids: 9300 keys, 9310 Space (9311) / Delete (9312), 9095 the encoder, 9105 the sort row (9106-9109),
9101 Movies, 9102 Series.  Run from the repo root:  python3 tools/make_sd_search.py  (then tools/make_sd_4k.py)
"""
from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i"
LEFT, WIDTH = 64, 1792
PW, PH, GAP = 140, 210, 24            # posters 2:3
ITEM_W, TOP_PAD, CAP = PW + GAP, 24, 70
ITEM_H = TOP_PAD + PH + CAP
QUERY_Y, QUERY_H = 112, 96
RULE_Y = QUERY_Y + QUERY_H + 6
SORT_Y = RULE_Y + 18
ROWS = [  # (id, name, media, header y)
    (9101, "Movies", "movies", 310),
    (9102, "Series", "tvshows", 662),
]
LIST_DY = 34                          # the list under its header
# the keyboard (left column, from the sort row's top) and the results column right of it
KEY, KEY_GAP, COLS = 80, 10, 6
KB_X, KB_Y = LEFT, SORT_Y
KB_W = COLS * (KEY + KEY_GAP) - KEY_GAP
KB_H = 6 * (KEY + KEY_GAP)                       # 36 keys: a-z, 0-9
FN_Y, FN_H, FN_W = KB_Y + KB_H, 64, (KB_W - KEY_GAP) // 2
RX = LEFT + KB_W + 72
RW = LEFT + WIDTH - RX
NAME_W = 500                                     # a row's name + count; its focused title's details right of it
MAX_LEN = 60                                     # Delete steps back up to this many characters
SORTS = [  # (property value, label, Kodi sortby, sortorder)
    ("", "Best match", "playlist", "ascending"),
    ("year", "Newest", "year", "descending"),
    ("votes", "Most popular", "votes", "descending"),
    ("rating", "Highest rated", "rating", "descending"),
]
SORT0 = 9106
QUERY = "Window(Home).Property(sd.q)"
QN = "Window(Home).Property(sd.qn)"
HAS_QUERY = f"!String.IsEmpty({QUERY})"
ENC = "Window(Home).Property(SixDegrees.Search.Encoded)"
SORT_PROP = "Window(Home).Property(sd.search.sort)"


def C(name: str) -> str:
    return f"$VAR[C_{name}]"


def has(cid: int) -> str:
    return f"Integer.IsGreater(Container({cid}).NumItems,0)"


def down_from_sort() -> str:
    return (f'<ondown condition="{has(9101)}">9101</ondown>'
            f'<ondown condition="!{has(9101)} + {has(9102)}">9102</ondown>')


def right_to_results() -> str:
    return (f'<onright condition="{has(9101)}">9101</onright>'
            f'<onright condition="!{has(9101)} + {has(9102)}">9102</onright>')


def item(cid: int, on: bool) -> str:
    cx, cy = PW // 2, TOP_PAD + PH // 2
    zoom = (f'<animation type="Focus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="100" end="108" center="{cx},{cy}" time="200" tween="cubic" easing="out"/></animation>'
            f'<animation type="Unfocus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="108" end="100" center="{cx},{cy}" time="160" tween="cubic" easing="out"/></animation>') if on else ""
    frame = (f'\n\t\t\t\t\t<control type="image"><left>-8</left><top>{TOP_PAD - 8}</top><width>{PW + 16}</width><height>{PH + 16}</height><texture colordiffuse="{C("ink")}">sd/tile_o4_{PW + 16}x{PH + 16}_2x.png</texture><visible>Control.HasFocus({cid})</visible></control>') if on else ""
    shadow = (f'\n\t\t\t\t\t<control type="image"><left>-12</left><top>{TOP_PAD - 8}</top><width>{PW + 24}</width><height>{PH + 40}</height><texture border="40" colordiffuse="{C("shadow")}">sd/shadow_poster.png</texture><visible>Control.HasFocus({cid})</visible></control>') if on else ""
    mask = f"sd/tile_fill_{PW}x{PH}_2x.png"
    ink, ink2 = (C("ink"), C("ink2")) if on else (C("ink2"), C("ink3"))
    return f'''\t\t\t\t<control type="group">
\t\t\t\t\t<left>{GAP // 2}</left>{zoom}{shadow}
\t\t\t\t\t<control type="image"><left>0</left><top>{TOP_PAD}</top><width>{PW}</width><height>{PH}</height><texture diffuse="{mask}" colordiffuse="{C("wash")}">common/white.png</texture></control>
\t\t\t\t\t<control type="label"><left>10</left><top>{TOP_PAD + 10}</top><width>{PW - 20}</width><height>{PH - 20}</height><font>semi_20</font><textcolor>{C("ink2")}</textcolor><wrapmultiline>true</wrapmultiline><label>$INFO[ListItem.Label]</label></control>
\t\t\t\t\t<control type="image"><left>0</left><top>{TOP_PAD}</top><width>{PW}</width><height>{PH}</height><aspectratio>scale</aspectratio><fadetime>120</fadetime><texture background="true" diffuse="{mask}">$VAR[Search_Art]</texture></control>{frame}
\t\t\t\t</control>
\t\t\t\t<control type="label"><left>{GAP // 2}</left><top>{TOP_PAD + PH + 20}</top><width>{PW}</width><height>26</height><font>semi_18</font><textcolor>{ink}</textcolor><scroll>{"true" if on else "false"}</scroll><label>$INFO[ListItem.Label]</label></control>
\t\t\t\t<control type="label"><left>{GAP // 2}</left><top>{TOP_PAD + PH + 46}</top><width>{PW}</width><height>22</height><font>semi_18</font><textcolor>{ink2}</textcolor><label>$INFO[ListItem.Year]</label></control>'''


def row(cid: int, name: str, media: str, y: int) -> str:
    ly = y + LIST_DY
    nav = ("<onup>9105</onup>" if cid == 9101 else
           f'<onup condition="{has(9101)}">9101</onup><onup condition="!{has(9101)}">9105</onup>')
    nav += (f'<ondown condition="{has(9102)}">9102</ondown><ondown condition="!{has(9102)}">noop</ondown>' if cid == 9101 else "<ondown>noop</ondown>")
    detail = (f"$INFO[Container({cid}).ListItem.Label]$INFO[Container({cid}).ListItem.Year,  ·  ,]"
              f"$INFO[Container({cid}).ListItem.Director,  ·  ,]$INFO[Container({cid}).ListItem.Rating,  ·  ★ ,]")
    noun = "movies" if media == "movies" else "series"
    return f'''\t\t<!-- {name} -->
\t\t<control type="grouplist">
\t\t\t<left>{RX}</left><top>{y}</top><width>{NAME_W}</width><height>36</height>
\t\t\t<orientation>horizontal</orientation><itemgap>12</itemgap><usecontrolcoords>true</usecontrolcoords>
\t\t\t<control type="label"><width>auto</width><height>36</height><aligny>center</aligny><font>xb_28</font><textcolor>{C("ink")}</textcolor><label>{name}</label></control>
\t\t\t<control type="label"><top>2</top><width>auto</width><height>36</height><aligny>center</aligny><font>semi_24</font><textcolor>{C("ink2")}</textcolor><label>$INFO[Container({cid}).NumItems]</label><visible>{has(cid)}</visible></control>
\t\t</control>
\t\t<control type="label">
\t\t\t<left>{RX + NAME_W}</left><top>{y}</top><width>{RW - NAME_W}</width><height>36</height><align>right</align><aligny>center</aligny>
\t\t\t<font>semi_24</font><textcolor>{C("ink2")}</textcolor><label>{detail}</label><visible>Control.HasFocus({cid})</visible>
\t\t</control>
\t\t<control type="label">
\t\t\t<left>{RX}</left><top>{ly + TOP_PAD + 60}</top><width>{RW}</width><height>40</height><font>reg_22</font><textcolor>{C("ink3")}</textcolor>
\t\t\t<label>Searching…</label><visible>Container({cid}).IsUpdating + !{has(cid)}</visible>
\t\t</control>
\t\t<control type="label">
\t\t\t<left>{RX}</left><top>{ly + TOP_PAD + 60}</top><width>{RW}</width><height>40</height><font>reg_22</font><textcolor>{C("ink3")}</textcolor>
\t\t\t<label>No {noun} called “$INFO[{QUERY}]”</label><visible>!Container({cid}).IsUpdating + !{has(cid)} + !String.IsEmpty({ENC})</visible>
\t\t</control>
\t\t<control type="list" id="{cid}">
\t\t\t<left>{RX - GAP // 2}</left><top>{ly}</top><width>{1920 - RX + GAP // 2}</width><height>{ITEM_H}</height>
\t\t\t<orientation>horizontal</orientation><scrolltime tween="cubic" easing="out">240</scrolltime>
\t\t\t{nav}
\t\t\t<onleft>9300</onleft>
\t\t\t<onback>9300</onback>
\t\t\t<onclick>Action(Info)</onclick>
\t\t\t<itemlayout width="{ITEM_W}" height="{ITEM_H}">
{item(cid, False)}
\t\t\t</itemlayout>
\t\t\t<focusedlayout width="{ITEM_W}" height="{ITEM_H}">
{item(cid, True)}
\t\t\t</focusedlayout>
\t\t\t<content target="videos" sortby="$VAR[Search_SortBy]" sortorder="$VAR[Search_SortOrder]">$VAR[Search_Path_{media}]</content>
\t\t</control>'''


def sort_row() -> str:
    buttons = []
    for n, (val, label, _by, _order) in enumerate(SORTS):
        buttons.append(f'''\t\t\t<control type="button" id="{SORT0 + n}">
\t\t\t\t<width>auto</width><height>44</height><textoffsetx>0</textoffsetx>
\t\t\t\t<font>semi_24</font><align>left</align><aligny>center</aligny>
\t\t\t\t<textcolor>$VAR[Search_SortInk{n}]</textcolor><focusedcolor>{C("ink")}</focusedcolor>
\t\t\t\t<texturefocus border="0,0,0,4" colordiffuse="{C("ink")}">sd/tab_line.png</texturefocus>
\t\t\t\t<texturenofocus border="0,0,0,4" colordiffuse="$VAR[Search_SortLine{n}]">sd/tab_line.png</texturenofocus>
\t\t\t\t<label>{label}</label>
\t\t\t\t<onclick>{"ClearProperty(sd.search.sort,home)" if not val else f"SetProperty(sd.search.sort,{val},home)"}</onclick>
\t\t\t\t<onup>noop</onup>
\t\t\t\t{down_from_sort()}
\t\t\t</control>''')
    return f'''\t\t<!-- sort: both rows (Kodi sorts the loaded titles) -->
\t\t<control type="grouplist" id="9105">
\t\t\t<left>{RX}</left><top>{SORT_Y}</top><width>{RW}</width><height>44</height>
\t\t\t<orientation>horizontal</orientation><itemgap>40</itemgap><usecontrolwidth>true</usecontrolwidth>
\t\t\t<onleft>9300</onleft><onback>9300</onback>
\t\t\t<visible>{HAS_QUERY}</visible>
{chr(10).join(buttons)}
\t\t</control>'''


def prop(name: str, value: str, quote: bool = True) -> str:
    v = f'"{value}"' if quote else value
    return f"SetProperty({name},{v},home)"


def push(add: str) -> list[tuple[None, str]]:
    """A key's actions: keep the query under its new length, count it, add the character(s) `add`."""
    return [(None, prop(f"sd.qh$INFO[{QN}]x", f"$INFO[{QUERY}]")),
            (None, prop("sd.qn", f"$INFO[{QN}]x", quote=False)),
            (None, prop("sd.q", f"$INFO[{QUERY}]{add}"))]


def onclicks(actions: list[tuple[str | None, str]], indent: str) -> str:
    out = []
    for cond, act in actions:
        c = f' condition="{cond}"' if cond else ""
        out.append(f"{indent}<onclick{c}>{act}</onclick>")
    return "\n".join(out)


def key_layout(focused: bool) -> str:
    on = f"Control.HasFocus(9300)" if focused else "false"
    fill = (f'\t\t\t\t<control type="image"><left>0</left><top>0</top><width>{KEY}</width><height>{KEY}</height><texture border="12" colordiffuse="{C("ink")}">sd/rr12.png</texture><visible>{on}</visible></control>\n') if focused else ""
    ink = f"$VAR[Search_KeyInk]" if focused else C("ink")
    return (f'\t\t\t\t<control type="image"><left>0</left><top>0</top><width>{KEY}</width><height>{KEY}</height><texture border="12" colordiffuse="{C("card")}">sd/rr12.png</texture></control>\n'
            f'{fill}'
            f'\t\t\t\t<control type="label"><left>0</left><top>0</top><width>{KEY}</width><height>{KEY}</height><font>semi_28</font><textcolor>{ink}</textcolor><align>center</align><aligny>center</aligny><label>$INFO[ListItem.Label]</label></control>')


def keyboard() -> str:
    # letters carry their character; digits a name (a label or property of "0".."9" reads as a string id)
    keys = [f'\t\t\t\t<item><label>{c}</label><property name="ch">{c}</property></item>' for c in "abcdefghijklmnopqrstuvwxyz"]
    keys += [f'\t\t\t\t<item><label>[UPPERCASE]{d}[/UPPERCASE]</label><property name="digit">d{d}</property></item>' for d in range(10)]
    acts = push("$INFO[ListItem.Property(ch)]")
    acts[2] = ("!String.IsEmpty(ListItem.Property(ch))", acts[2][1])
    for d in range(10):
        acts.append((f"String.IsEqual(ListItem.Property(digit),d{d})", prop("sd.q", f"$INFO[{QUERY}]{d}")))
    # Delete: back to the query kept under the current length (one level per length; Kodi picks the actions
    # whose condition holds before running any, so only the current level's run)
    back = []
    for n in range(1, MAX_LEN + 1):
        cur = f"String.IsEqual({QN},{'x' * n})"
        back.append((cur, prop("sd.q", f"$INFO[Window(Home).Property(sd.qh{'x' * n})]")))
        back.append((cur, prop("sd.qn", "x" * (n - 1), quote=False) if n > 1 else "ClearProperty(sd.qn,home)"))

    def fn(cid: int, label: str, extra: str, clicks: list[tuple[str | None, str]]) -> str:
        return f'''\t\t\t<control type="button" id="{cid}">
\t\t\t\t<width>{FN_W}</width><height>{FN_H}</height>
\t\t\t\t<font>semi_24</font><textcolor>{C("ink")}</textcolor><focusedcolor>{C("on_ink")}</focusedcolor>
\t\t\t\t<align>center</align><aligny>center</aligny><textoffsetx>0</textoffsetx><pulseonselect>false</pulseonselect>
\t\t\t\t<texturefocus border="12" colordiffuse="{C("ink")}">sd/rr12.png</texturefocus>
\t\t\t\t<texturenofocus border="12" colordiffuse="{C("card")}">sd/rr12.png</texturenofocus>
\t\t\t\t<label>{label}</label>{extra}
{onclicks(clicks, chr(9) * 4)}
\t\t\t</control>'''

    return f'''\t\t<!-- the keyboard: 36 keys, then Space / Delete -->
\t\t<control type="panel" id="9300">
\t\t\t<left>{KB_X}</left><top>{KB_Y}</top><width>{KB_W + KEY_GAP}</width><height>{KB_H}</height>
\t\t\t<orientation>vertical</orientation><scrolltime>0</scrolltime>
\t\t\t<onup>noop</onup><ondown>9310</ondown><onleft>noop</onleft>
\t\t\t{right_to_results()}
{onclicks(acts, chr(9) * 3)}
\t\t\t<itemlayout width="{KEY + KEY_GAP}" height="{KEY + KEY_GAP}">
{key_layout(False)}
\t\t\t</itemlayout>
\t\t\t<focusedlayout width="{KEY + KEY_GAP}" height="{KEY + KEY_GAP}">
{key_layout(True)}
\t\t\t</focusedlayout>
\t\t\t<content>
{chr(10).join(keys)}
\t\t\t</content>
\t\t</control>
\t\t<control type="grouplist" id="9310">
\t\t\t<left>{KB_X}</left><top>{FN_Y}</top><width>{KB_W}</width><height>{FN_H}</height>
\t\t\t<orientation>horizontal</orientation><itemgap>{KEY_GAP}</itemgap>
\t\t\t<onup>9300</onup><ondown>noop</ondown><onleft>noop</onleft>
\t\t\t<!-- one unconditional exit: a conditional onright here wraps Delete back to Space -->
\t\t\t<onright>$VAR[Search_ToResults]</onright>
{fn(9311, "Space", "", push(" "))}
{fn(9312, "Delete", "", back)}
\t\t</control>'''


def window() -> str:
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_search.py - edit that script, not this file. Search: the query and a keyboard on
     the left, Movies and Series on the right, each title with its year (see the script). -->
<window type="window" id="1150">
	<defaultcontrol always="true">9300</defaultcontrol>
	<onload>ClearProperty(sd.search.sort,home)</onload>
	<onload condition="!{HAS_QUERY}">SetFocus(9300,0,absolute)</onload>
	<onunload condition="Window.Next(home)">ClearProperty(sd.q,home)</onunload>
	<onunload condition="Window.Next(home)">ClearProperty(sd.qn,home)</onunload>
	<onunload condition="Window.Next(home)">ClearProperty(SixDegrees.Search.Encoded,home)</onunload>
	<backgroundcolor>$VAR[C_ground]</backgroundcolor>
	<include>Anim_WindowOpenClose</include>
	<controls>
		<include>SD_Background</include>
		<include>Search_Encoder</include>
		<control type="label"><left>{LEFT}</left><top>64</top><width>600</width><height>48</height><aligny>center</aligny><font>semi_26</font><textcolor>{C("ink2")}</textcolor><label>Search</label></control>
		<control type="label"><left>1500</left><top>64</top><width>356</width><height>48</height><font>xb_30</font><textcolor>{C("ink")}</textcolor><align>right</align><label>$INFO[System.Time]</label></control>
		<!-- the query, with a blinking caret after it -->
		<control type="grouplist">
			<left>{LEFT}</left><top>{QUERY_Y}</top><width>{WIDTH}</width><height>{QUERY_H}</height>
			<orientation>horizontal</orientation><itemgap>4</itemgap><usecontrolcoords>true</usecontrolcoords>
			<control type="label"><width max="{WIDTH - 20}">auto</width><height>{QUERY_H}</height><aligny>center</aligny><font>disp_76</font><textcolor>{C("ink")}</textcolor><label>$INFO[{QUERY}]</label><visible>{HAS_QUERY}</visible></control>
			<control type="image"><top>{(QUERY_H - 76) // 2}</top><width>4</width><height>76</height><texture colordiffuse="{C("ink")}">common/white.png</texture><animation effect="fade" start="100" end="0" time="500" delay="500" pulse="true" condition="true">Conditional</animation></control>
			<control type="label"><width max="{WIDTH - 20}">auto</width><height>{QUERY_H}</height><aligny>center</aligny><font>disp_76</font><textcolor>{C("ink3")}</textcolor><label>A film or a series</label><visible>!{HAS_QUERY}</visible></control>
		</control>
		<control type="image"><left>{LEFT}</left><top>{RULE_Y}</top><width>{WIDTH}</width><height>2</height><texture colordiffuse="{C("hair_strong")}">common/white.png</texture></control>
{keyboard()}
		<control type="label">
			<left>{RX}</left><top>{SORT_Y + 4}</top><width>{RW}</width><height>40</height><font>reg_22</font><textcolor>{C("ink3")}</textcolor>
			<label>Type the name of a film or a series. Results show up here as you type.</label><visible>!{HAS_QUERY}</visible>
		</control>
{sort_row()}
		<control type="group">
			<visible>{HAS_QUERY}</visible>
{chr(10).join(row(*r) for r in ROWS)}
		</control>
	</controls>
</window>
'''


def includes() -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!-- GENERATED by tools/make_sd_search.py - edit that script, not this file. -->',
           '<includes>',
           '\t<!-- the query, URL-encoded for the helper: script.skinvariables writes SixDegrees.Search.Encoded whenever it',
           '\t     changes (a JSON string literal; the helper drops the quotes). The list must stay visible: hidden ones never load -->',
           '\t<include name="Search_Encoder">',
           '\t\t<control type="list" id="9095">',
           '\t\t\t<left>0</left><top>0</top><width>1</width><height>1</height>',
           '\t\t\t<itemlayout width="1" height="1"/><focusedlayout width="1" height="1"/>',
           '\t\t\t<content>$VAR[Search_EncoderPath]</content>',
           '\t\t</control>',
           '\t</include>',
           '\t<!-- a second after the typing stops, and not while a row is loading: a search per key starts too many Pythons -->',
           '\t<variable name="Search_EncoderPath">',
           f'\t\t<value condition="{HAS_QUERY} + System.IdleTime(1) + !Container(9101).IsUpdating + !Container(9102).IsUpdating">plugin://script.skinvariables/?info=get_encoded_string&amp;unencoded_paths=true&amp;esc=%25&amp;window_prop=SixDegrees.Search.Encoded&amp;window_id=home&amp;&amp;$ESCINFO[{QUERY}]</value>',
           '\t</variable>',
           '\t<variable name="Search_ToResults">',
           f'\t\t<value condition="{has(9101)}">SetFocus(9101)</value>',
           f'\t\t<value condition="{has(9102)}">SetFocus(9102)</value>',
           '\t\t<value>SetFocus(9312)</value>',
           '\t</variable>',
           '\t<variable name="Search_KeyInk">',
           f'\t\t<value condition="Control.HasFocus(9300)">{C("on_ink")}</value>',
           f'\t\t<value>{C("ink")}</value>',
           '\t</variable>',
           '\t<variable name="Search_Art">',
           '\t\t<value condition="!String.IsEmpty(ListItem.Art(gridposter))">$INFO[ListItem.Art(gridposter)]</value>',
           '\t\t<value>$INFO[ListItem.Art(poster)]</value>',
           '\t</variable>']
    for cid, name, media, y in ROWS:
        out += [f'\t<variable name="Search_Path_{media}">',
                f'\t\t<value condition="{HAS_QUERY} + !String.IsEmpty({ENC})">plugin://plugin.video.ppgrid/?mode=sd_search&amp;media={media}&amp;query=$INFO[{ENC}]</value>',
                '\t</variable>']
    for key, var in (("by", 2), ("order", 3)):
        out.append(f'\t<variable name="Search_Sort{key.title()}">')
        for s in SORTS[1:]:
            out.append(f'\t\t<value condition="String.IsEqual({SORT_PROP},{s[0]})">{s[var]}</value>')
        out += [f'\t\t<value>{SORTS[0][var]}</value>', '\t</variable>']
    for n, (val, *_r) in enumerate(SORTS):
        sel = f"String.IsEqual({SORT_PROP},{val})" if val else f"String.IsEmpty({SORT_PROP})"
        out += [f'\t<variable name="Search_SortInk{n}">', f'\t\t<value condition="{sel}">{C("ink")}</value>',
                f'\t\t<value>{C("ink2")}</value>', '\t</variable>',
                f'\t<variable name="Search_SortLine{n}">', f'\t\t<value condition="{sel}">{C("l_lead")}</value>',
                '\t\t<value>00FFFFFF</value>', '\t</variable>']
    out.append('</includes>')
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    (OUT / "Custom_1150_Search.xml").write_text(window())
    (OUT / "Includes_Search.xml").write_text(includes())
    print("wrote Custom_1150_Search.xml and Includes_Search.xml")
