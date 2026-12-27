"""Builds Home's collections for the skin: Includes_HomeHub.xml from a list of lines. Used by tools/make_sd_hub.py
(the layout the skin ships with) and, on the box, by hub_live.py (the user's own Xperience layout). No Kodi imports.

A line is {"title", "colour"} with either
  "folders": [{"title", "key", "personal", "tabs": [[type, catalogId, label]], "coverImageUrl", "heroBackdropUrl",
               "titleLogoUrl", "coverEmoji"}]     tiles; a personal folder's words and art come from Window(Home)
  "row": [type, catalogId]                        titles: Window(Home) sd.row.<line>.<n>.* (hub_live.py), then See all
"""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from html import escape

from hub_rules import folder_service, native, streaming_service

COLOURS = ["l_lead", "l_dir", "l_co", "l_yg", "l_own", "l_route"]
SECTION = "Window(Home).Property(sixdegrees.section)"
LINE = "Window(Home).Property(sd.hline.hub)"
LIST0 = 9940
SPINE_X, TITLE_Y, NEXT_Y = 89, 200, (892, 960)
LIST_TOP, TILE_W, TILE_H, GAP = 284, 352, 198, 32
ITEM_W, PAD = TILE_W + GAP, GAP // 2
HERO = (1096, 590, 760, 428)        # left, top, width, height (16:9)


def x(s: str) -> str:
    return escape(s or "", quote=True)


def tab_labels(folder: dict[str, Any], names: dict[str, str]) -> list[list[str]]:
    """each catalog's tab name: its generic name without the folder's (Netflix Top 10 -> Top 10); Movies / Series when
    nothing is left; a type when two tabs would read the same"""
    title = folder["title"]
    out = []
    for typ, cat in folder["catalogs"]:
        if cat.startswith("recs_"):
            label = {"director": "Same director" if typ == "movie" else "Same creator", "writer": "Same writer"}.get(
                cat.rsplit("_", 2)[-2], "More like this")
        else:
            name = names.get(f"{cat}|{typ}", "")
            label = re.sub(r"\s*".join(re.escape(w) for w in title.split()), "", name, flags=re.I) if title else name
            label = re.sub(r"\s{2,}", " ", label).strip(" -·:&")
            if not label:
                label = "Movies" if typ == "movie" else "Series"
        out.append([typ, cat, label])
    counts = {}
    for _t, _c, label in out:
        counts[label] = counts.get(label, 0) + 1
    for t in out:
        if counts[t[2]] > 1 and t[2] not in ("Movies", "Series"):
            t[2] = f"{t[2]} {'Movies' if t[0] == 'movie' else 'Series'}"
    return out


def cat_path(typ: str, cat: str) -> str:
    return f"plugin://plugin.video.ppgrid/?mode=sd_cat&amp;t={typ}&amp;c={cat}"


# ---- the skin ------------------------------------------------------------------------------------------------------
def is_line(n: int) -> str:
    return f"String.IsEqual({LINE},{n})"


def variables(cols: list[dict[str, Any]]) -> list[str]:
    last = len(cols) - 1
    out = [f'\t<expression name="Hub_LineFirst">{is_line(0)} | [{is_line(1)} + {CW_EMPTY}]</expression>',
           f'\t<expression name="Hub_LineLast">{is_line(last)}</expression>',
           f'\t<expression name="Hub_Next1Last">{is_line(last - 1)}</expression>',
           f'\t<expression name="Hub_Next2Last">{is_line(last - 2)}</expression>']

    def var(name: str, pick: Callable) -> None:
        out.append(f'\t<variable name="{name}">')
        for n in range(len(cols)):
            v = pick(n)
            if v is not None:
                out.append(f'\t\t<value condition="{is_line(n)}">{v}</value>')
        out.append('\t</variable>')
    var("Hub_LineName", lambda n: x(cols[n]["title"]))
    var("Hub_LineCol", lambda n: f"$VAR[C_{cols[n]['colour']}]")
    for j in (1, 2):
        var(f"Hub_Next{j}Name", lambda n, j=j: x(cols[n + j]["title"]) if n + j <= last else None)
        var(f"Hub_Next{j}Col", lambda n, j=j: f"$VAR[C_{cols[n + j]['colour']}]" if n + j <= last else None)
    # the folder in focus, whichever line is active
    for name, info in (("Hub_SelLabel", "Label"), ("Hub_SelTabs", "Property(tabs)"), ("Hub_SelHero", "Property(hero)"),
                       ("Hub_SelLogo", "Property(logo)")):
        var(name, lambda n, info=info: f"$INFO[Container({LIST0 + n}).ListItem.{info}]")
    for name, prop in (("Hub_HasHero", "hero"), ("Hub_HasLogo", "logo")):
        out.append(f'\t<expression name="{name}">' + " | ".join(
            f"[{is_line(n)} + !String.IsEmpty(Container({LIST0 + n}).ListItem.Property({prop}))]" for n in range(len(cols))) + "</expression>")
    return out


def tile(on: bool) -> str:
    m = "sd/tile_fill_352x198_2x.png"
    frame = (f'\n\t\t\t\t\t<control type="image"><left>{PAD - 8}</left><top>{16}</top><width>{TILE_W + 16}</width><height>{TILE_H + 16}</height>'
             f'<texture colordiffuse="$VAR[C_ink]">sd/tile_o4_368x214_2x.png</texture><visible>$EXP[Hub_InList]</visible></control>') if on else ""
    zoom = (f'\n\t\t\t\t\t<animation type="Focus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="100" end="108" center="{PAD + TILE_W // 2},{24 + TILE_H // 2}" time="240" tween="sine" easing="inout"/></animation>'
            f'\n\t\t\t\t\t<animation type="Unfocus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="108" end="100" center="{PAD + TILE_W // 2},{24 + TILE_H // 2}" time="240" tween="sine" easing="inout"/></animation>') if on else ""
    # corner caps: covers come in other shapes (Netflix's is 3:2) and Kodi crops the diffuse mask with a scaled
    # image, so the corners are cut by drawing the ground over them
    caps = (f'\n\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{TILE_W}</width><height>{TILE_H}</height>'
            f'<texture colordiffuse="$VAR[C_ground]">sd/tile_caps_{TILE_W}x{TILE_H}_2x.png</texture></control>')
    return f'''\t\t\t\t<control type="group">{zoom}
\t\t\t\t\t<control type="image"><left>{PAD - 12}</left><top>16</top><width>{TILE_W + 24}</width><height>{TILE_H + 40}</height><texture border="40" colordiffuse="$VAR[C_shadow]">sd/shadow_poster.png</texture></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{TILE_W}</width><height>{TILE_H}</height><texture diffuse="{m}" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>
\t\t\t\t\t<control type="label"><left>{PAD + 20}</left><top>24</top><width>{TILE_W - 40}</width><height>{TILE_H}</height><align>center</align><aligny>center</aligny><font>xb_28</font><textcolor>$VAR[C_ink]</textcolor><wrapmultiline>true</wrapmultiline><label>$INFO[ListItem.Property(emoji),,[CR]]$INFO[ListItem.Label]</label><visible>String.IsEmpty(ListItem.Icon)</visible></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{TILE_W}</width><height>{TILE_H}</height><aspectratio>scale</aspectratio><fadetime>150</fadetime><texture background="true" diffuse="{m}">$INFO[ListItem.Icon]</texture></control>
\t\t\t\t\t<!-- a personal folder: the film it follows, named over its backdrop -->
\t\t\t\t\t<control type="group"><visible>!String.IsEmpty(ListItem.Property(personal))</visible>
\t\t\t\t\t\t<control type="image"><left>{PAD}</left><top>{24 + TILE_H - 110}</top><width>{TILE_W}</width><height>110</height><texture diffuse="{m}" colordiffuse="CC000000">common/gradient_bottom.png</texture></control>
\t\t\t\t\t\t<control type="label"><left>{PAD + 18}</left><top>{24 + TILE_H - 86}</top><width>{TILE_W - 36}</width><height>26</height><font>caps_18</font><textcolor>DDFFFFFF</textcolor><label>$INFO[ListItem.Property(kindline)]</label></control>
\t\t\t\t\t\t<control type="label"><left>{PAD + 18}</left><top>{24 + TILE_H - 58}</top><width>{TILE_W - 36}</width><height>40</height><font>xb_24</font><textcolor>FFFFFFFF</textcolor><label>$INFO[ListItem.Label]</label></control>
\t\t\t\t\t</control>{caps}{frame}
\t\t\t\t</control>'''


def item(c: dict[str, Any], f: dict[str, Any]) -> str:
    k = f["key"]
    tabs = "  ·  ".join(x(lab) for _t, _c, lab in f["tabs"]) if not f["personal"] else \
        "".join(f"$INFO[Window(Home).Property(sd.hub.{k}.tab{n}),{'' if n == 0 else '  ·  '},]" for n in range(len(f["tabs"])))
    typ0, cat0 = f["tabs"][0][0], f["tabs"][0][1]
    if f["personal"]:
        label = f"$INFO[Window(Home).Property(sd.hub.{k}.label)]"
        icon = f"$INFO[Window(Home).Property(sd.hub.{k}.art)]"
        kind = "Because you watched"
        vis = f"\n\t\t\t\t\t<visible>!String.IsEmpty(Window(Home).Property(sd.hub.{k}.label))</visible>"
        hero = icon
    else:
        label, icon, kind, vis, hero = x(f["title"]), x(f.get("coverImageUrl") or ""), "", "", x(f.get("heroBackdropUrl") or f.get("coverImageUrl") or "")
    grid_tabs = {}
    for n in range(TABS_MAX):
        if n < len(f["tabs"]):
            typ, cat, lab = f["tabs"][n]
            grid_tabs[f"t{n}"] = f"$INFO[Window(Home).Property(sd.hub.{k}.tab{n})]" if f["personal"] else x(lab)
            grid_tabs[f"tp{n}"] = cat_path(typ, cat)
            grid_tabs[f"tx{n}"] = "" if native(typ, cat) else "1"
        else:
            grid_tabs.update({f"t{n}": "", f"tp{n}": "", f"tx{n}": ""})
    # a streaming service's folder, for the grid's header: its TMDb logo (made on the box, sd.hub.<key>.logo), else
    # Xperience's white one (also for a service TMDb has none for, e.g. Shudder), else the folder's name
    svclogo = "" if f["personal"] or not folder_service(f["tabs"]) else f"$INFO[Window(Home).Property(sd.hub.{k}.logo)]"
    xplogo = "" if f["personal"] or not streaming_service(f["tabs"]) else x(f.get("titleLogoUrl") or "")
    props = {"key": k, "first": cat_path(typ0, cat0), "tabs": tabs, "hero": hero, "svclogo": svclogo, "xplogo": xplogo,
             **grid_tabs,
             "logo": x(f.get("titleLogoUrl") or ""), "emoji": x(f.get("coverEmoji") or ""), "kindline": kind,
             "personal": "1" if f["personal"] else "", "colour": f"$VAR[C_{c['colour']}]"}
    p = "".join(f'\n\t\t\t\t\t<property name="{n}">{v}</property>' for n, v in props.items())
    return f'''\t\t\t\t<item>
\t\t\t\t\t<label>{label}</label>
\t\t\t\t\t<icon>{icon}</icon>{p}{vis}
\t\t\t\t</item>'''


ROW = 20    # a row's titles on Home


def title_item(line: int, n: int, colour: str) -> str:
    title = f"Window(Home).Property(sd.row.{line}.{n}."
    props = {"go": f"$INFO[{title}go)]", "hero": f"$INFO[{title}art)]", "logo": f"$INFO[{title}logo)]", "tabs": f"$INFO[{title}facts)]",
             "kindline": f"$INFO[{title}year)]", "personal": "1", "colour": f"$VAR[C_{colour}]"}
    p = "".join(f'<property name="{a}">{v}</property>' for a, v in props.items())
    return (f'\t\t\t\t<item><label>$INFO[{title}label)]</label><icon>$INFO[{title}art)]</icon>{p}'
            f'<visible>!String.IsEmpty({title}label))</visible></item>')


def row_items(c: dict[str, Any], line: int) -> list[str]:
    """a row of titles; See all is always there, so the line can take
    the focus before its titles have come"""
    typ, cat = c["row"]
    see = {"title": "See all", "key": f"r{line}", "personal": False, "tabs": [[typ, cat, c["title"]]]}
    tile = item(c, see)
    none = f"String.IsEmpty(Window(Home).Property(sd.row.{line}.0.label))"

    def see_all(condition: str) -> str:
        return tile[:tile.rindex("</item>")] + f"<visible>{condition}</visible>\n\t\t\t\t</item>"
    # first while there are no titles, last once there are: a single one at the end kept the focus when they came
    return [see_all(none), *(title_item(line, n, c["colour"]) for n in range(ROW)), see_all("!" + none)]


# the grid's tab row has this many buttons (tools/make_sd_grid.py); a folder's tabs ride on its tile as t<n> (label),
# tp<n> (catalog path) and tx<n> ("1": only from Xperience), and open_folder() hands them to the grid
TABS_MAX = 12

CONTINUE = {"title": "Continue Watching", "colour": "l_dir", "continue": True}
CW_EMPTY = "Integer.IsEqual(Container(9940).NumItems,0)"


def continue_tile(on: bool) -> str:
    """Continue Watching: the backdrop (an episode's still), how much is left or "Next Up", the episode, and a bar for
    how far in (none on a Next Up: it starts from the beginning)"""
    m = "sd/tile_fill_352x198_2x.png"
    frame = (f'\n\t\t\t\t\t<control type="image"><left>{PAD - 8}</left><top>16</top><width>{TILE_W + 16}</width><height>{TILE_H + 16}</height>'
             f'<texture colordiffuse="$VAR[C_ink]">sd/tile_o4_368x214_2x.png</texture><visible>$EXP[Hub_InList]</visible></control>') if on else ""
    zoom = (f'\n\t\t\t\t\t<animation type="Focus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="100" end="108" center="{PAD + TILE_W // 2},{24 + TILE_H // 2}" time="240" tween="sine" easing="inout"/></animation>'
            f'\n\t\t\t\t\t<animation type="Unfocus" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="zoom" start="108" end="100" center="{PAD + TILE_W // 2},{24 + TILE_H // 2}" time="240" tween="sine" easing="inout"/></animation>') if on else ""
    bar_x, bar_y, bar_w = PAD + 16, 24 + TILE_H - 14, TILE_W - 32
    # the pill (time left / Next Up), 14 in from the top-right corner: the shared one (tools/sd_pill.py)
    pills = (f'\t\t\t\t\t\t<control type="group"><left>{PAD + TILE_W - 14}</left><top>{24 + 14}</top>'
             f'<include>SD_StatePill</include></control>')
    steps = "".join(f'<animation type="Conditional" condition="String.IsEqual(ListItem.Property(p20),{k})" reversible="false"><effect type="zoom" start="{k * 5},100" end="{k * 5},100" center="{bar_x},{bar_y}" time="0"/></animation>' for k in range(1, 20))
    return f'''\t\t\t\t<control type="group">{zoom}
\t\t\t\t\t<control type="image"><left>{PAD - 12}</left><top>16</top><width>{TILE_W + 24}</width><height>{TILE_H + 40}</height><texture border="40" colordiffuse="$VAR[C_shadow]">sd/shadow_poster.png</texture></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{TILE_W}</width><height>{TILE_H}</height><texture diffuse="{m}" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{TILE_W}</width><height>{TILE_H}</height><aspectratio>scale</aspectratio><fadetime>150</fadetime><texture background="true" diffuse="{m}">$INFO[ListItem.Art(thumb)]</texture></control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>{24 + TILE_H - 120}</top><width>{TILE_W}</width><height>120</height><texture colordiffuse="DD000000">common/gradient_bottom.png</texture></control>
\t\t\t\t\t<control type="group">
{pills}
\t\t\t\t\t</control>
\t\t\t\t\t<control type="label"><left>{PAD + 16}</left><top>{24 + TILE_H - 92}</top><width>{TILE_W - 32}</width><height>24</height><font>caps_18</font><textcolor>DDFFFFFF</textcolor><label>$INFO[ListItem.Property(sxe)]</label></control>
\t\t\t\t\t<control type="label"><left>{PAD + 16}</left><top>{24 + TILE_H - 70}</top><width>{TILE_W - 32}</width><height>34</height><font>xb_24</font><textcolor>FFFFFFFF</textcolor><label>$INFO[ListItem.Label]</label></control>
\t\t\t\t\t<control type="label"><left>{PAD + 16}</left><top>{24 + TILE_H - 40}</top><width>{TILE_W - 32}</width><height>22</height><font>semi_16</font><textcolor>BBFFFFFF</textcolor><label>$INFO[ListItem.Property(eptitle)]</label></control>
\t\t\t\t\t<control type="image"><left>{bar_x}</left><top>{bar_y}</top><width>{bar_w}</width><height>4</height><texture colordiffuse="55FFFFFF">common/white.png</texture><visible>!String.IsEmpty(ListItem.Property(p20))</visible></control>
\t\t\t\t\t<control type="image"><left>{bar_x}</left><top>{bar_y}</top><width>{bar_w}</width><height>4</height><texture colordiffuse="FFFFFFFF">common/white.png</texture><visible>!String.IsEmpty(ListItem.Property(p20))</visible>{steps}</control>
\t\t\t\t\t<control type="image"><left>{PAD}</left><top>24</top><width>{TILE_W}</width><height>{TILE_H}</height><texture colordiffuse="$VAR[C_ground]">sd/tile_caps_{TILE_W}x{TILE_H}_2x.png</texture></control>{frame}
\t\t\t\t</control>'''


def open_folder() -> str:
    acts = ["SetProperty(sd.grid.folder,$INFO[ListItem.Property(key)],home)",
            "SetProperty(pp.grid.base,$INFO[ListItem.Property(first)],home)",
            "SetProperty(pp.grid.title,$INFO[ListItem.Label],home)",
            "SetProperty(sd.grid.colour,$INFO[ListItem.Property(colour)],home)",
            "SetProperty(sd.grid.logo,$ESCINFO[ListItem.Property(svclogo)],home)",
            "SetProperty(sd.grid.xplogo,$ESCINFO[ListItem.Property(xplogo)],home)"]
    for n in range(TABS_MAX):
        acts += [f"SetProperty(sd.grid.t{n},$ESCINFO[ListItem.Property(t{n})],home)",
                 f"SetProperty(sd.grid.tp{n},$ESCINFO[ListItem.Property(tp{n})],home)",
                 f"SetProperty(sd.grid.tx{n},$INFO[ListItem.Property(tx{n})],home)"]
    acts += ["SetProperty(pp.grid.page,1,home)",
             "ActivateWindow(1158)"]
    go = "String.IsEmpty(ListItem.Property(go))"
    return (f'\t\t\t\t<onclick condition="!{go}">SetProperty(sixdegrees.flip,$VAR[Map_FlipNext],home)</onclick>\n'
            f'\t\t\t\t<onclick condition="!{go}">RunPlugin(plugin://plugin.video.ppgrid/?mode=sd_go&amp;id=$INFO[ListItem.Property(go)])</onclick>\n'
            + "\n".join(f'\t\t\t\t<onclick condition="{go}">{a}</onclick>' for a in acts))


def play() -> str:
    """OK on a Continue Watching tile: POV plays it (and resumes from Trakt), through the skin's play hand-off"""
    acts = ["SetProperty(sd.cw.title,$ESCINFO[ListItem.Label],home)",
            "SetProperty(sd.cw.poster,$ESCINFO[ListItem.Property(poster)],home)",
            "SetProperty(sd.cw.facts,$ESCINFO[ListItem.Property(facts)],home)",
            "ClearProperty(sd.pov.back,home)",        # (set by Back out of a copies list: sd_pov_hooks.py)
            "SetProperty(sd.playcover,1,home)",       # Home's cover until it plays (PovCover, Includes_PovSources.xml)
            "SetProperty(pp.play,1,home)",
            "RunPlugin($INFO[ListItem.Property(path)])"]
    return "\n".join(f"\t\t\t<onclick>{a}</onclick>" for a in acts)


def lists(cols: list[dict[str, Any]]) -> str:
    last = len(cols) - 1
    out = []
    for n, c in enumerate(cols):
        me = LIST0 + n
        if n == 1:      # above the first collection: Continue Watching, unless it is empty
            nav = [f'<onup condition="{CW_EMPTY}">9008</onup>',
                   f'<onup condition="!{CW_EMPTY}">SetProperty(sd.hline.hub,0,home)</onup>',
                   f'<onup condition="!{CW_EMPTY}">SetFocus({LIST0})</onup>']
        else:
            nav = [f"<onup>{'9008' if n == 0 else f'SetProperty(sd.hline.hub,{n - 1},home)'}</onup>"]
            if n:
                nav.append(f"<onup>SetFocus({me - 1})</onup>")
        if n < last:
            nav += [f"<ondown>SetProperty(sd.hline.hub,{n + 1},home)</ondown>", f"<ondown>SetFocus({me + 1})</ondown>"]
        else:
            nav.append("<ondown>noop</ondown>")
        if c.get("continue"):
            onclick, layout_off, layout_on = play(), continue_tile(False), continue_tile(True)
            content = "\t\t\t<content target=\"videos\">$VAR[Hub_ContinuePath]</content>"
        else:
            onclick, layout_off, layout_on = open_folder(), tile(False), tile(True)
            content = "\t\t\t<content>\n" + "\n".join(
                row_items(c, n) if c.get("row") else [item(c, f) for f in c["folders"]]) + "\n\t\t\t</content>"
        out.append(f'''\t\t<control type="list" id="{me}">
\t\t\t<left>{SPINE_X + 20}</left><top>{LIST_TOP}</top><width>{1920 - SPINE_X - 20}</width><height>{TILE_H + 60}</height>
\t\t\t<orientation>horizontal</orientation><scrolltime tween="sine" easing="inout">300</scrolltime>
\t\t\t<!-- every line's list stays focusable (Up / Down set the line and the focus together); the others are faded out -->
\t\t\t<animation effect="fade" start="100" end="0" time="0" condition="!{is_line(n)}">Conditional</animation>
\t\t\t{"".join(nav)}
\t\t\t<onback>9008</onback>
{onclick}
\t\t\t<itemlayout width="{ITEM_W}" height="{TILE_H + 60}">
{layout_off}
\t\t\t</itemlayout>
\t\t\t<focusedlayout width="{ITEM_W}" height="{TILE_H + 60}">
{layout_on}
\t\t\t</focusedlayout>
{content}
\t\t</control>''')
    return "\n".join(out)


def spine() -> str:
    segs = [(150, TITLE_Y, "!$EXP[Hub_LineFirst]"), (TITLE_Y, NEXT_Y[0], "!$EXP[Hub_LineLast]"),
            (NEXT_Y[0], NEXT_Y[1], "!$EXP[Hub_LineLast] + !$EXP[Hub_Next1Last]"),
            (NEXT_Y[1], 1080, "!$EXP[Hub_LineLast] + !$EXP[Hub_Next1Last] + !$EXP[Hub_Next2Last]")]
    return "\n".join(f'\t\t\t<control type="image"><left>{SPINE_X - 3}</left><top>{a}</top><width>6</width><height>{b - a}</height><texture colordiffuse="$VAR[C_l_route]">common/white.png</texture><visible>{c}</visible></control>'
                     for a, b, c in segs)


def next_line(j: int) -> str:
    y = NEXT_Y[j - 1]
    vis = "!$EXP[Hub_LineLast]" + (" + !$EXP[Hub_Next1Last]" if j == 2 else "")
    fade = '<animation effect="fade" start="100" end="55" time="0" condition="true">Conditional</animation>' if j == 2 else ""
    return f'''\t\t\t<control type="group"><visible>{vis}</visible>
\t\t\t\t<control type="image"><left>{SPINE_X - 12}</left><top>{y - 12}</top><width>24</width><height>24</height><texture colordiffuse="$VAR[C_card]">sd/disc_18.png</texture></control>
\t\t\t\t<control type="group">{fade}
\t\t\t\t\t<control type="image"><left>{SPINE_X - 12}</left><top>{y - 12}</top><width>24</width><height>24</height><texture colordiffuse="$VAR[Hub_Next{j}Col]">sd/ring_18_5.png</texture></control>
\t\t\t\t\t<control type="label"><left>{SPINE_X + 34}</left><top>{y - 18}</top><width>800</width><height>36</height><aligny>center</aligny><font>semi_24</font><textcolor>$VAR[C_ink3]</textcolor><label>$VAR[Hub_Next{j}Name]</label></control>
\t\t\t\t</control>
\t\t\t</control>'''


def home_page(cols: list[dict[str, Any]]) -> str:
    in_list = " | ".join(f"Control.HasFocus({LIST0 + n})" for n in range(len(cols)))
    redirect = "\n".join(
        [f'\t\t\t<onfocus condition="{is_line(0)} + {CW_EMPTY}">SetProperty(sd.hline.hub,1,home)</onfocus>',
         f'\t\t\t<onfocus condition="{is_line(0)} + {CW_EMPTY}">SetFocus({LIST0 + 1})</onfocus>',
         f'\t\t\t<onfocus condition="{is_line(0)} + !{CW_EMPTY}">SetFocus({LIST0})</onfocus>']
        + [f'\t\t\t<onfocus condition="{is_line(n)}">SetFocus({LIST0 + n})</onfocus>' for n in range(1, len(cols))])
    hx, hy, hw, hh = HERO
    # (Home's lines are their own lists now, each loaded once - tools/make_sd_home.py - so Continue Watching no longer
    # waits on a Movies line: Kodi runs a few list loads at a time anyway)
    movies_loaded = "true"
    return f'''\t<expression name="Hub_InList">{in_list}</expression>
\t<!-- the personal folders' names / art (helper: sd_hub), once a session, after Movies' line has loaded -->
\t<!-- Continue Watching: reloads (sd.cw.stamp, Timers.xml) once POV is done - not while its play flow is still running
\t     (sd.pov.busy, plugin.video.ppgrid/sd_pov_hooks.py: Kodi 22 RC loses a load started alongside it); until then the
\t     path stays the one already loaded (sd.loaded.continue), so the line keeps its tiles -->
\t<variable name="Hub_ContinuePath"><value condition="String.IsEqual({SECTION},home) + {movies_loaded} + String.IsEmpty(Window(Home).Property(sd.pov.busy))">plugin://plugin.video.ppgrid/?mode=sd_continue&amp;s=$INFO[Window(Home).Property(sd.cw.stamp)]</value><value condition="!String.IsEmpty(Window(Home).Property(sd.loaded.continue))">plugin://plugin.video.ppgrid/?mode=sd_continue&amp;s=$INFO[Window(Home).Property(sd.loaded.continue)]</value></variable>
\t<variable name="Hub_DataPath"><value condition="String.IsEmpty(Window(Home).Property(sd.hub.loaded)) + String.IsEqual({SECTION},home) + {movies_loaded} + String.IsEqual(Window(Home).Property(sd.loaded.continue),Window(Home).Property(sd.cw.stamp)) + !Container(9940).IsUpdating">plugin://plugin.video.ppgrid/?mode=sd_hub&amp;s=$INFO[Window(Home).Property(sd.hub.stamp)]</value></variable>
\t<include name="Home_HomePage">
\t\t<control type="list" id="9938"><left>-20</left><top>-20</top><width>2</width><height>2</height><itemlayout width="1" height="1"/><focusedlayout width="1" height="1"/><content>$VAR[Hub_DataPath]</content></control>
\t\t<control type="group">
\t\t\t<visible>$EXP[Home_Is_home]</visible>
\t\t\t<animation type="Visible" condition="!Skin.HasSetting(sixdegrees.reducemotion)"><effect type="fade" start="0" end="100" time="200"/></animation>
{spine()}
\t\t\t<control type="image"><left>{SPINE_X - 16}</left><top>{TITLE_Y - 16}</top><width>32</width><height>32</height><texture colordiffuse="$VAR[C_card]">sd/disc_26.png</texture></control>
\t\t\t<control type="image"><left>{SPINE_X - 16}</left><top>{TITLE_Y - 16}</top><width>32</width><height>32</height><texture colordiffuse="$VAR[Hub_LineCol]">sd/ring_26_7.png</texture></control>
\t\t\t<control type="label"><left>{SPINE_X + 34}</left><top>{TITLE_Y - 22}</top><width>1200</width><height>44</height><aligny>center</aligny><font>xb_28</font><textcolor>$VAR[C_ink]</textcolor><label>$VAR[Hub_LineName]</label></control>
{next_line(1)}
{next_line(2)}
\t\t\t<!-- the folder in focus: its name, its tabs, its hero -->
\t\t\t<control type="label"><left>122</left><top>{LIST_TOP + TILE_H + 76}</top><width>950</width><height>64</height><aligny>center</aligny><font>disp_52</font><textcolor>$VAR[C_ink]</textcolor><label>$VAR[Hub_SelLabel]</label></control>
\t\t\t<control type="label"><left>126</left><top>{LIST_TOP + TILE_H + 146}</top><width>940</width><height>100</height><font>semi_22</font><textcolor>$VAR[C_ink2]</textcolor><wrapmultiline>true</wrapmultiline><label>$VAR[Hub_SelTabs]</label></control>
\t\t\t<control type="label"><left>126</left><top>{LIST_TOP + TILE_H + 250}</top><width>940</width><height>30</height><font>caps_18</font><textcolor>$VAR[C_ink3]</textcolor><label>OK  open  ·  ▲ ▼  collections</label><visible>$EXP[Hub_InList] + !{is_line(0)}</visible></control>
\t\t\t<control type="label"><left>126</left><top>{LIST_TOP + TILE_H + 250}</top><width>940</width><height>30</height><font>caps_18</font><textcolor>$VAR[C_ink3]</textcolor><label>OK  play from where you stopped  ·  ▲ ▼  collections</label><visible>$EXP[Hub_InList] + {is_line(0)} + String.IsEmpty(Container(9940).ListItem.Property(nextup))</visible></control>
\t\t\t<control type="label"><left>126</left><top>{LIST_TOP + TILE_H + 250}</top><width>940</width><height>30</height><font>caps_18</font><textcolor>$VAR[C_ink3]</textcolor><label>OK  play the next episode  ·  ▲ ▼  collections</label><visible>$EXP[Hub_InList] + {is_line(0)} + !String.IsEmpty(Container(9940).ListItem.Property(nextup))</visible></control>
\t\t\t<control type="group"><visible>$EXP[Hub_HasHero]</visible>
\t\t\t\t<control type="image"><left>{hx}</left><top>{hy}</top><width>{hw}</width><height>{hh}</height><texture diffuse="sd/tile_fill_{hw}x{hh}_2x.png" colordiffuse="$VAR[C_wash]">common/white.png</texture></control>
\t\t\t\t<control type="image"><left>{hx}</left><top>{hy}</top><width>{hw}</width><height>{hh}</height><aspectratio>scale</aspectratio><fadetime>200</fadetime><texture background="true" diffuse="sd/tile_fill_{hw}x{hh}_2x.png">$VAR[Hub_SelHero]</texture></control>
\t\t\t\t<control type="image"><left>{hx}</left><top>{hy + hh - 180}</top><width>{hw}</width><height>180</height><texture diffuse="sd/tile_fill_{hw}x180_2x.png" colordiffuse="AA000000">common/gradient_bottom.png</texture><visible>$EXP[Hub_HasLogo]</visible></control>
\t\t\t\t<control type="image"><left>{hx}</left><top>{hy}</top><width>{hw}</width><height>{hh}</height><texture colordiffuse="$VAR[C_ground]">sd/tile_caps_{hw}x{hh}_2x.png</texture></control>
\t\t\t\t<control type="image"><left>{hx + 32}</left><top>{hy + hh - 132}</top><width>{hw // 2}</width><height>104</height><aspectratio align="left" aligny="bottom">keep</aspectratio><fadetime>200</fadetime><texture background="true">$VAR[Hub_SelLogo]</texture></control>
\t\t\t</control>
\t\t</control>
\t\t<control type="group" id="9937">
\t\t\t<visible>$EXP[Home_Is_home]</visible>
\t\t\t<!-- focus target for "the active line" (Home tab Down, Home's first focus): it hands over to that line's list -->
\t\t\t<control type="button" id="9939"><left>-20</left><top>-20</top><width>2</width><height>2</height><texturefocus /><texturenofocus />
{redirect}
\t\t\t</control>
{lists(cols)}
\t\t</control>
\t</include>'''


def build(cols: list[dict[str, Any]]) -> str:
    most = max(len(f["tabs"]) for c in cols for f in c.get("folders", []))
    assert most <= TABS_MAX, f"a folder has {most} tabs; raise TABS_MAX (and the grid's row follows)"
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!-- GENERATED by tools/make_sd_hub.py - edit that script, not this file. Home\'s collections (see the script). -->',
           '<includes>']
    lines = [CONTINUE] + cols
    out += variables(lines)
    out.append(home_page(lines))
    out.append('</includes>')
    return "\n".join(out) + "\n"



def fixed(text: str, fixes: dict[str, dict[str, str]]) -> str:
    """what tools/make_sd_4k.py does to this file (resources/hub_fix.json: line -> line; "f": inside a focusedlayout)"""
    out, focused = [], False
    for line in text.split("\n"):
        if "<focusedlayout" in line and "<focusedlayout width=\"1\"" not in line:
            focused = True
        out.append(fixes["f" if focused else "n"].get(line, line))
        if "</focusedlayout>" in line:
            focused = False
    return "\n".join(out)
