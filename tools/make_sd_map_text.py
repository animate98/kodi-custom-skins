#!/usr/bin/env python3
"""Six Degrees Custom's map: words you can read from the sofa
(skin.sixdegrees.custom/1080i/Includes_Map.xml and the English strings, edited in place; it is safe to run again).

1. Each line says how it is related, on the line itself ("Directed by Destin Daniel Cretton", "Starring ...", "With ...",
   "More from 2026 · Science Fiction"), so the small compass key at the bottom left is gone.
2. The panel at the top right gives the title a row of its own: the director, rating and watched state below it used
   to run off the screen. "Unwatched" is the one word for not seen yet.
3. The remote's keys, in plain words and larger, take the compass's corner. HOME shows only where BACK doesn't go home
   already; "also on another line" only when a dot is there to explain. Skin settings' "Map key" row hides them.

Run from the repo root:  python3 tools/make_sd_map_text.py   (then tools/make_sd_map_focus.py and tools/make_sd_4k.py)
"""
from __future__ import annotations

import re
from pathlib import Path

SKIN = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom"
MAP = SKIN / "1080i/Includes_Map.xml"
STRINGS = SKIN / "language/resource.language.en_gb/strings.po"

TV = "[String.IsEqual(Window(Home).Property(sixdegrees.media),tvshows) | String.IsEqual(Window(Home).Property(sixdegrees.kind),tvshows)]"
ALBUMS = "String.IsEqual(Window(Home).Property(sixdegrees.kind),albums)"
NAME_MAX = 370   # a line's name: the top line's must end before the centre poster
MARK = "<!-- role: tools/make_sd_map_text.py -->"

VARIABLES = f"""	<variable name="Map_Role_up">
		<value condition="{ALBUMS}">By</value>
		<value condition="String.IsEqual(Window(Home).Property(sixdegrees.kind),tvshows)">On</value>
		<value condition="String.IsEqual(Window(Home).Property(sixdegrees.media),tvshows)">Created by</value>
		<value>Directed by</value>
	</variable>
	<variable name="Map_Role_right"><value condition="{ALBUMS}">More</value><value>Starring</value></variable>
	<variable name="Map_Role_down"><value>More from</value></variable>
	<variable name="Map_Role_left"><value condition="{ALBUMS}"></value><value>With</value></variable>
"""

HINT_OK = f"""	<variable name="Map_HintOK">
		<value condition="Control.HasFocus(700) + {ALBUMS}">Open the album</value>
		<value condition="Control.HasFocus(700)">Details and play</value>
		<value condition="Control.HasFocus(9832)">Open options</value>
		<value condition="Control.HasFocus(7301)">Home</value>
		<value condition="Control.HasFocus(7300) + String.IsEqual(Window(Home).Property(sd.rsel),0)">Back to the map</value>
		<value condition="Control.HasFocus(7300)">Go back to this title</value>
		<value condition="{ALBUMS}">Explore this album</value>
		<value condition="{TV}">Explore this series</value>
		<value>Explore this film</value>
	</variable>
"""


def label(fid: int, text: str, font: str = "reg_24", color: str = "C_ink2", width: str = "auto", left: int = 0,
          visible: str = "") -> str:
    pos = f"<left>{left}</left>" if left else ""
    vis = f"<visible>{visible}</visible>" if visible else ""
    return (f'\t\t\t<control type="label" id="{fid}">{pos}<width{width if width.startswith(" ") else ">" + width}</width><height>34</height>'
            f'<font>{font}</font><textcolor>$VAR[{color}]</textcolor><label>{text}</label>{vis}</control>\n')


def panel() -> str:
    lead, rating = "!String.IsEmpty(Control.GetLabel(7712))", "$EXP[Map_NS_HasRating]"
    status = "!String.IsEmpty(Control.GetLabel(7716))"
    more = "\t\t\t<visible>Integer.IsGreater(Container(7720).NumPages,1)</visible>\n\t\t</control>\n"
    return ("""	<include name="Map_NextStop">
		<control type="label">
			<left>1160</left><top>146</top><width>696</width><height>30</height>
			<font>caps_21</font><textcolor>$VAR[Map_NS_CaptionCol]</textcolor><align>left</align><aligny>center</aligny>
			<label>$VAR[Map_NS_Caption]</label>
		</control>
		<control type="label" id="7711">
			<left>1160</left><top>180</top><width>696</width><height>36</height>
			<font>xb_24</font><textcolor>$VAR[C_ink]</textcolor><align>left</align>
			<label>$VAR[Map_NS_Title]</label>
		</control>
		<control type="grouplist">
			<left>1160</left><top>214</top><width>696</width><height>34</height>
			<orientation>horizontal</orientation><itemgap>0</itemgap><usecontrolcoords>true</usecontrolcoords>
"""
            + label(7712, "$VAR[Map_NS_Lead]", width=' max="380">auto')
            + label(7713, " · ", visible=f"{rating} + {lead}")
            + f'\t\t\t<control type="image" id="7714"><top>8</top><width>20</width><height>20</height><texture colordiffuse="$VAR[C_ink2]">sd/star.png</texture><visible>{rating}</visible></control>\n'
            + label(7715, "$VAR[Map_NS_RatingNum]", left=6, visible=rating)
            + label(7717, " · ", visible=f"{status} + [{rating} | {lead}]")
            + label(7716, "$VAR[Map_NS_Watched]")
            + """		</control>
		<control type="textbox" id="7720"><left>1160</left><top>250</top><width>696</width><height>68</height><font>reg_24</font><textcolor>$VAR[C_ink2]</textcolor><label>$VAR[Map_NS_Plot]</label></control>
		<control type="image">
			<left>1706</left><top>284</top><width>150</width><height>34</height>
			<texture colordiffuse="$VAR[C_ground]">common/gradient_right.png</texture>
""" + more + """		<control type="image">
			<left>1816</left><top>284</top><width>40</width><height>34</height>
			<texture colordiffuse="$VAR[C_ground]">common/white.png</texture>
""" + more + """		<control type="label">
			<left>1816</left><top>284</top><width>40</width><height>34</height>
			<font>reg_24</font><textcolor>$VAR[C_ink2]</textcolor><align>right</align><aligny>center</aligny>
			<label>…</label>
""" + more + "\t</include>\n")


def hint(top: int, key: str, text: str, visible: str = "") -> str:
    """a key and what it does, laid out at 2x and shrunk (the skin's 4K pattern for text-width shapes)"""
    tex = 'border="24" colordiffuse="$VAR[C_ink]">sd/key_x2.png'
    return f"""		<control type="grouplist"><!-- 4k:x2 --><animation effect="zoom" start="50" end="50" center="69,{top}" time="0" condition="true">Conditional</animation>
			<left>69</left><top>{top}</top><width>1400</width><height>64</height>
			<orientation>horizontal</orientation><align>left</align><itemgap>0</itemgap><usecontrolcoords>true</usecontrolcoords>{visible}
		<control type="button"><width>auto</width><height>60</height><top>2</top><font>xb_15_x2</font><textcolor>$VAR[C_ink]</textcolor><disabledcolor>$VAR[C_ink]</disabledcolor><textoffsetx>22</textoffsetx><align>center</align><texturenofocus {tex}</texturenofocus><texturefocus {tex}</texturefocus><label>{key}</label><enable>false</enable></control>
		<control type="label"><left>24</left><width max="1100">auto</width><height>64</height><font>semi_22_x2</font><textcolor>$VAR[C_ink2]</textcolor><label>{text}</label></control>
		</control>
"""


def hints() -> str:
    away = "\n\t\t\t<visible>!String.IsEmpty(Window(Home).Property(sixdegrees.r1.tmdb))</visible>"
    return ("""	<include name="Map_Hints">
		<control type="group">
			<visible>!Skin.HasSetting(sixdegrees.map.hidekey)</visible>
""" + hint(925, "OK", "$VAR[Map_HintOK]") + hint(965, "$LOCALIZE[31250]", "$VAR[Map_BackHint]")
            + "\t\t<!-- custom: the remote's Home key -->\n" + hint(1006, "HOME", "Home", away)
            + """		<control type="group">
			<visible>$EXP[Map_AnyXdot]</visible>
		<control type="image">
			<left>320</left><top>1015</top><width>14</width><height>14</height>
			<texture colordiffuse="$VAR[C_ink2]">sd/disc_14.png</texture>
		</control>
		<control type="label">
			<left>344</left><top>1006</top><width>300</width><height>32</height>
			<font>semi_22</font><textcolor>$VAR[C_ink2]</textcolor><align>left</align><aligny>center</aligny>
			<label>$LOCALIZE[31254]</label>
		</control>
		</control>
		</control>
	</include>
	<include name="Map_Compass"><!-- the lines carry their own roles now -->
	</include>
""")


def block(s: str, tag: str, name: str, new: str) -> str:
    a = s.index(f'\t<{tag} name="{name}">')
    b = s.index(f"</{tag}>", a) + len(f"</{tag}>\n")
    return s[:a] + new + s[b:]


def main() -> None:
    s = MAP.read_text()
    # the panel
    s = block(s, "include", "Map_NextStop", panel())
    s = block(s, "include", "Map_Compass", "")
    s = block(s, "include", "Map_Hints", hints())
    s = block(s, "variable", "Map_HintOK", HINT_OK)
    for name in ("Map_NS_Lead", "Map_NS_Watched"):   # the separators are controls of their own now
        a = s.index(f'\t<variable name="{name}">')
        b = s.index("</variable>", a)
        v = s[a:b].replace("never watched", "unwatched").replace("> · ", ">")
        v = v.replace(", · , unwatched]", ",, unwatched]")
        v = re.sub(r"(<value[^\n]*?>\$INFO\[[^\],]*), · ,\]", r"\1]", v)
        s = s[:a] + v + s[b:]
    s = s.replace('<value condition="!String.IsEmpty(Window(Home).Property(sixdegrees.r1.tmdb))">$INFO[Window(Home).Property(sixdegrees.r1.title)]</value>\n\t\t<value>home</value>',
                  '<value condition="!String.IsEmpty(Window(Home).Property(sixdegrees.r1.tmdb))">$INFO[Window(Home).Property(sixdegrees.r1.title)]</value>\n\t\t<value>Home</value>')
    # the lines' roles
    if "Map_Role_up" not in s:
        a = s.index('\t<variable name="Map_LineName_up">')
        s = s[:a] + VARIABLES + s[a:]
    for side in ("up", "right", "down", "left"):
        old = re.search(r'\t\t<control type="label"><left>12</left><top>0</top><width>auto</width>'
                        r'([^\n]*)<textcolor>(\$VAR\[C_l_\w+\])</textcolor><label>\$VAR\[Map_LineName_%s\]</label></control>\n' % side, s)
        if old:
            mid, color = old.groups()
            role = (f'\t\t{MARK}<control type="label"><left>12</left><top>0</top><width>auto</width>{mid}'
                    f'<textcolor>$VAR[C_ink2]</textcolor><label>$VAR[Map_Role_{side}]</label></control>\n')
            name = (f'\t\t<control type="label"><left>8</left><top>0</top><width max="{NAME_MAX}">auto</width>{mid}'
                    f'<textcolor>{color}</textcolor><label>$VAR[Map_LineName_{side}]</label></control>\n')
            s = s[:old.start()] + role + name + s[old.end():]
    for v in ("Up", "Right", "Down", "Left"):   # the compass's words
        s = re.sub(r'\t<variable name="Map_Key%s">.*?</variable>\n' % v, "", s, flags=re.S)
    MAP.write_text(s)

    p = STRINGS.read_text()
    for old, new in (("Map key", "Map button hints"),
                     ("The little compass at the bottom left of the map that says which direction rides which line.",
                      "What the remote's buttons do, at the bottom left of the map.")):
        p = p.replace(f'msgid "{old}"', f'msgid "{new}"')
    STRINGS.write_text(p)
    print("the map's words")


if __name__ == "__main__":
    main()
