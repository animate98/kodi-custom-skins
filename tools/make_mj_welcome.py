#!/usr/bin/env python3
"""Majan Custom's welcome: three short steps the first time the skin starts (Custom_1167_Welcome.xml, Includes_Welcome.xml).

    1 POV and its accounts      2 the accent colour      3 what the remote does

Home opens it while Skin.HasSetting(majan.welcomed) isn't set; leaving it sets that. Skin settings > Motion & reset opens it again.
Each step is a group (9701-9703) that shows while the focus is in it, so going to a step is one SetFocus.

Run from the repo root, then tools/make_mj_4k.py:  python3 tools/make_mj_welcome.py && python3 tools/make_mj_4k.py
"""
from __future__ import annotations

from make_mj_pages import REDUCE, XML, include, variable

ID = 1167
POV = "System.AddonIsEnabled(plugin.video.pov)"
COLOURS = ("signal", "cobalt", "mint", "amber", "rose", "ice", "bone")
CHOSEN = 9720                                   # goes on to the colour that is chosen now
CONNECT, NEXT1, SKIP, SWATCH, NEXT2, BACK2, DONE, BACK3 = 9711, 9712, 9713, 9721, 9728, 9729, 9731, 9732
LEFT, WIDE = 96, 840                            # the words
RIGHT = 1080                                    # what the step shows
LEAVE = "ActivateWindow(home)"


def step(n: int) -> str:
    return f"ControlGroup({9700 + n}).HasFocus()"


def to(cid: int) -> str:
    return f"SetFocus({cid})"


def label(x: int, y: int, w: int, h: int, font: str, colour: str, text: str, more: str = "") -> str:
    return f"\t\t\t<control type=\"label\"><left>{x}</left><top>{y}</top><width>{w}</width><height>{h}</height><font>{font}</font><textcolor>{colour}</textcolor><label>{text}</label>{more}</control>\n"


def words(title: str, text: str, more: str = "") -> str:
    return (label(LEFT, 300, WIDE, 80, "display_64", "text_primary", title)
            + f"\t\t\t<control type=\"textbox\"><left>{LEFT}</left><top>404</top><width>{WIDE}</width><height>190</height><font>body_26</font><textcolor>text_secondary</textcolor><label>{text}</label>{more}</control>\n")


def button(cid: int, left: int, width: int, text: str, click: str, **ways: int | str) -> str:
    return include("Majan_ButtonSecondary", 3, id=cid, left=left, top=660, width=width, label=text, onclick=click, **ways)


def frame(x: int, y: int, w: int, h: int, colour: str) -> str:
    """a line around a box, 1 px"""

    def line(l: int, t: int, a: int, b: int) -> str:
        return f'\t\t\t<control type="image"><left>{l}</left><top>{t}</top><width>{a}</width><height>{b}</height><texture colordiffuse="{colour}">common/white.png</texture></control>\n'

    return line(x, y, w, 1) + line(x, y + h - 1, w, 1) + line(x, y, 1, h) + line(x + w - 1, y, 1, h)


def page(n: int, body: str) -> str:
    """a step: it comes in from the right as the one before goes"""
    return f'''		<control type="group" id="{9700 + n}">
			<visible allowhiddenfocus="true">{step(n)}</visible>
			<animation type="Visible" condition="!{REDUCE}" reversible="false"><effect type="fade" start="0" end="100" time="220" delay="80"/><effect type="slide" start="48,0" end="0,0" time="300" delay="80" tween="cubic" easing="out"/></animation>
			<animation type="Visible" condition="{REDUCE}" reversible="false"><effect type="fade" start="0" end="100" time="80"/></animation>
			<animation type="Hidden" reversible="false"><effect type="fade" start="100" end="0" time="80"/></animation>
{body}		</control>
'''


def state(y: int, yes: str, there: str, missing: str) -> str:
    """a line that is ticked or not (a word says it too, not the colour alone)"""
    return (f'\t\t\t<control type="image"><left>{RIGHT}</left><top>{y + 6}</top><width>28</width><height>28</height><texture>markers/watched.png</texture><visible>{yes}</visible></control>\n'
            + label(RIGHT + 48, y, 640, 40, "label_25_semibold", "text_primary", there, f"<visible>{yes}</visible>")
            + label(RIGHT + 48, y, 640, 40, "label_25_semibold", "text_secondary", missing, f"<visible>!{yes}</visible>"))


def connect() -> str:
    body = words("Connect POV", "Majan shows the films and shows. POV, a separate add-on, finds and plays them.[CR]Sign in to the services you use: one to play from, and MDBList or Trakt to remember what you watched.")
    body += button(CONNECT, LEFT, 240, "Connect accounts", "RunPlugin(plugin://plugin.video.pov/?mode=myservices)", visible=POV, onright=NEXT1, onback=LEAVE)
    body += button(CONNECT + 100, LEFT, 240, "Open add-ons", "ActivateWindow(addonbrowser)", visible=f"!{POV}", onright=NEXT1, onback=LEAVE)
    body += button(NEXT1, LEFT + 256, 120, "Next", to(CHOSEN), onleft_if=f"!{POV}", onleft_then=f"SetFocus({CONNECT + 100})", onleft=CONNECT, onright=SKIP, onback=LEAVE)
    body += button(SKIP, LEFT + 392, 200, "Skip the tour", LEAVE, onleft=NEXT1, onback=LEAVE)
    lines = state(420, POV, "POV is installed", "POV isn't installed yet")
    lines += state(484, "System.AddonIsEnabled(script.watchparty)", "Watch Party is installed: watch with friends", "Watch Party isn't installed (it's optional)")
    lines += state(548, "System.AddonIsEnabled(plugin.video.youtube)", "YouTube is installed: trailers play", "YouTube isn't installed (trailers need it)")
    return page(1, body + lines)


def colour() -> str:
    body = words("Choose a colour", "It marks where you are: the line around the title you're on, the Play button, and how far you got.")
    body += f'\t\t\t<control type="button" id="{CHOSEN}"><left>-10</left><top>540</top><width>1</width><height>1</height><label></label><texturefocus/><texturenofocus/>' + "".join(
        f'<onfocus condition="String.IsEqual(Skin.String(majan.accent),{n})">{to(SWATCH + i)}</onfocus>' for i, n in enumerate(COLOURS)) + "</control>\n"
    for i, name in enumerate(COLOURS):
        cid, x = SWATCH + i, LEFT + i * 96
        left = cid - 1 if i else "noop"
        right = cid + 1 if i < len(COLOURS) - 1 else "noop"
        body += f'''			<control type="button" id="{cid}">
				<left>{x}</left><top>540</top><width>72</width><height>72</height>
				<label></label>
				<texturefocus colordiffuse="accent_{name}">common/white.png</texturefocus>
				<texturenofocus colordiffuse="accent_{name}">common/white.png</texturenofocus>
				<onfocus>Skin.SetString(majan.accent,{name})</onfocus>
				<onclick>SetFocus({NEXT2})</onclick>
				<onleft>{left}</onleft><onright>{right}</onright><onup>noop</onup><ondown>{NEXT2}</ondown>
				<onback>{NEXT1}</onback>
			</control>
'''
        body += f'\t\t\t<control type="group"><left>{x - 8}</left><top>532</top><width>88</width><height>88</height><visible>String.IsEqual(Skin.String(majan.accent),{name})</visible>\n' + frame(0, 0, 88, 88, "text_primary") + frame(1, 1, 86, 86, "text_primary") + "\t\t\t</control>\n"
    body += label(LEFT + 7 * 96 + 8, 556, 220, 40, "label_25_semibold", "text_primary", "$VAR[AccentName]")
    body += button(NEXT2, LEFT, 120, "Next", to(DONE), onup=CHOSEN, onright=BACK2, onback=NEXT1)
    body += button(BACK2, LEFT + 136, 120, "Back", to(NEXT1), onup=CHOSEN, onleft=NEXT2, onback=NEXT1)
    # what it looks like: a card in focus, how far it got, and the button
    shown = f'''			<control type="image"><left>{RIGHT}</left><top>300</top><width>480</width><height>270</height><texture colordiffuse="bg_raised">common/white.png</texture></control>
			<control type="image"><left>{RIGHT}</left><top>564</top><width>250</width><height>6</height><texture colordiffuse="$VAR[ColorAccent]">common/white.png</texture></control>
			<control type="group"><left>{RIGHT}</left><top>300</top><width>480</width><height>270</height>
				<include content="Majan_FocusFrameAlways"><param name="size" value="Small"/></include>
			</control>
			<control type="group"><left>{RIGHT}</left><top>610</top><width>140</width><height>58</height>
				<control type="image"><left>0</left><top>0</top><width>140</width><height>58</height><texture colordiffuse="$VAR[ColorAccent]">common/white.png</texture></control>
				<control type="image"><left>32</left><top>20</top><width>18</width><height>18</height><texture colordiffuse="ink">icons/play.png</texture></control>
				<control type="label"><left>62</left><top>0</top><width>70</width><height>58</height><font>button_23_bold</font><textcolor>ink</textcolor><label>Play</label></control>
			</control>
'''
    shown += label(RIGHT, 300, 480, 264, "title_28_medium", "text_secondary", "The title you're on", "<align>center</align>")
    return page(2, body + shown)


def key(y: int, name: str, does: str) -> str:
    return (frame(RIGHT, y, 176, 52, "hairline_strong")
            + label(RIGHT, y, 176, 52, "button_23_semibold", "text_primary", name, "<align>center</align>")
            + label(RIGHT + 200, y, 560, 52, "body_25", "text_secondary", does))


def remote() -> str:
    body = words("Your remote", "Three keys do nearly everything.[CR]To change the colour or the size of the text later, open Skin settings from the last icon in the top bar.")
    body += button(DONE, LEFT, 200, "Start watching", LEAVE, onright=BACK3, onback=NEXT2)
    body += button(BACK3, LEFT + 216, 120, "Back", to(NEXT2), onleft=DONE, onback=NEXT2)
    body += label(RIGHT, 296, 740, 32, "section_24", "text_primary", "While you browse")
    body += key(344, "OK", "Opens the title you're on")
    body += key(408, "Hold OK", "Play it, mark it as watched, see its trailer")
    body += key(472, "Back", "Goes back the way you came")
    body += label(RIGHT, 556, 740, 32, "section_24", "text_primary", "While something plays")
    body += key(604, "OK", "Shows the controls")
    body += key(668, "Hold OK", "Pauses, and plays on")
    body += key(732, "Left, Right", "Skip back and forward")
    return page(3, body)


def window() -> str:
    chosen = '\t<onload condition="String.IsEmpty(Skin.String(majan.accent))">Skin.SetString(majan.accent,signal)</onload>\n'
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_mj_welcome.py: edit that, not this. The first start: POV, a colour, the remote -->
<window id="{ID}">
	<defaultcontrol always="true">{NEXT1}</defaultcontrol>
	<backgroundcolor>bg</backgroundcolor>
{chosen}	<onload condition="{POV}">SetFocus({CONNECT})</onload>
	<onunload>Skin.SetBool(majan.welcomed)</onunload>
	<include>Anim_WindowOpenClose</include>
	<controls>
		<include>Majan_Background</include>
		<include content="Majan_TopBar">
			<param name="index_on" value="false"/>
			<param name="title" value="Welcome to Majan"/>
			<param name="sub" value="$VAR[Welcome_Step]"/>
		</include>
{connect()}{colour()}{remote()}	</controls>
</window>
'''


if __name__ == "__main__":
    (XML / f"Custom_{ID}_Welcome.xml").write_text(window())
    (XML / "Includes_Welcome.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!-- GENERATED by tools/make_mj_welcome.py: edit that, not this -->\n<includes>\n' + variable("Welcome_Step", *((step(n), f"{n} of 3") for n in (1, 2, 3))) + "</includes>\n")
    print(f"welcome: Custom_{ID}_Welcome.xml")
