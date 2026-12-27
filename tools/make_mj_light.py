#!/usr/bin/env python3
"""Majan's light on the picture in focus (Skin settings > Appearance > Focus: Light), how a poster grows and how the others dim:
media/light/ and 1080i/Includes_Light.xml.

Kodi has no light of its own, so it is computed here, for every pixel, from how far it lies from the card's edge and which way
that edge faces. The lamp hangs above the card:
    rim     a line on the edge itself: thick and bright where the edge faces up, thin and dim elsewhere
    glow    just inside the edge, gone within a few px
    sheen   a haze from the top that thins out all the way, gone about half way down: the same share of a card of any shape
    shade   the card's shadow around it, stronger below
The edge is the one mj_corners.py draws (Square, Rounded, Smooth). Like the frames it is cut into pieces (corners keep their size,
sides stretch), so one set fits a card of any size from 88 x 88. Not the sheen: it is one picture over the whole card, cut to its shape
by the card's own mask. In pieces, the part that stretches would thin out faster or slower than the part that doesn't: a visible line.

Also here, whatever Focus is set to: how large a poster grows (evenly, around its middle) and the others' dimming ("Dim the others").
For each size Home_PosterItem is used with, constants light_<w> and light_<h> (its size in focus) and light_z_<w>, light_z_<h> (the
small one, in % of that).

Run from the repo root, before tools/make_mj_4k.py. Standard library only.
"""
from __future__ import annotations

import math
import re
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_dl_4k as d  # noqa: E402
import mj_corners as mc  # noqa: E402

SKIN = Path(__file__).resolve().parent.parent / "skin.majan.custom"
XML, MEDIA = SKIN / "1080i", SKIN / "media" / "light"

RIM, RIM_UP = .42, .50          # the rim's strength; what an edge facing up has more
THIN, THICK = 1, 1              # its width, px; what an edge facing up has more
GLOW, GLOW_PX = .20, 4
SHEEN, SHEEN_END, SHEEN_FALL = .24, .55, 2.2      # its strength at the top, where it ends (share of the height), how fast it thins out
SHADE, SHADE_PX = .60, 12
GROW = 8                        # posters: px to each side, and so 12 up and down. With the shade that is 20 and 24, the room a row leaves (home_list_pad)
ANCHOR = {"w": 1, "h": .5}       # where a small poster shrinks to: its right side (Home_ArtGrownMid), so the one before a row's first never shows
WIDE = {"poster_m_w": {"w": .5}}   # in rows as wide as the screen (home_newest_list_w): its picture reaches the left edge and the right one
B, OUT = 44, SHADE_PX           # a corner piece; how far the shade reaches
FAR = 200                       # longer than any piece
DIM = "dim_row"                 # colors/defaults.xml: as dark as the rows beside the one in focus
CALM = "!Skin.HasSetting(majan.reducemotion)"
STYLES = {"square": (0, 0), "round": (8, 0), "smooth": (20, mc.SOFT)}      # radius and ease of a picture's corner


def edge(r: int, s: float) -> Callable:
    """-> f(x, y): how far a point lies inside the top left corner of such a card (outside: below 0) and how much its edge faces up, 0..1.
    Measured to the line itself, not to points on it: those would show as ripples along the rim"""
    curve = mc.outline(r, s)[::8] + [(0, (1 + s) * r)] if r else [(0, 0)]
    line = [(FAR, 0)] + curve + [(0, FAR)]              # from the top side around the corner to the left one
    parts = []
    for (ax, ay), (bx, by) in zip(line, line[1:]):
        dx, dy = bx - ax, by - ay
        long = math.hypot(dx, dy)
        if long:
            parts.append((ax, ay, dx / long, dy / long, long))

    def f(x: float, y: float) -> tuple[float, float]:
        best = None
        for ax, ay, dx, dy, long in parts:
            along = min(long, max(0, (x - ax) * dx + (y - ay) * dy))
            away = math.hypot(x - ax - along * dx, y - ay - along * dy)
            if best is None or away < best[0]:
                best = away, (y - ay) * -dx + (x - ax) * dy, -dx, ay + along * dy
        away, side, up, at = best
        if side > 0:
            return away, up
        return -away, abs(at - y) / away if away else up        # around a corner the way there turns: a square one's as well
    return f


def sheen(y: float) -> float:
    """y: how far down the card, 0..1"""
    return SHEEN * max(0.0, 1 - y / SHEEN_END) ** SHEEN_FALL


def light(dist: float, up: float) -> float:
    """the strength of rim and glow, 0..1. dist in px of the skin; drawn at two pixels each"""
    if dist <= -.25:
        return 0
    rim = (RIM + RIM_UP * up) * min(1, max(0, (THIN + THICK * up - dist) * 2 + .5))
    glow = GLOW * math.exp(-max(dist, 0) / GLOW_PX)
    return (1 - (1 - rim) * (1 - glow)) * min(1, dist * 2 + .5)


def shade(dist: float, up: float, below: bool) -> float:
    """outside the card only. below: a lower corner or side"""
    out = -dist
    if out <= -.25 or out >= SHADE_PX:
        return 0
    way = .7 + .3 * up if below else .7 - .4 * up
    return SHADE * way * (1 - max(out, 0) / SHADE_PX) ** 2 * min(1, out * 2 + .5)


def draw() -> None:
    MEDIA.mkdir(parents=True, exist_ok=True)

    def byte(v: float) -> int:
        return min(255, max(0, round(v * 255)))

    def rows(w: int, h: int, f: Callable) -> list[bytes]:
        return [bytes(byte(f(x, y)) for x in range(w)) for y in range(h)]

    def at(k: int) -> float:
        return (k + .5) / 2

    n, m, tall = B * 2, (B + OUT) * 2, 512
    for name, (r, s) in STYLES.items():
        near = edge(r, s)
        inner = {(x, y): near(at(x), at(y)) for y in range(n) for x in range(n)}
        outer = {(x, y): near(at(x) - OUT, at(y) - OUT) for y in range(m) for x in range(m)}
        d.png(MEDIA / f"{name}_top.png", n, rows(n, n, lambda x, y: light(*inner[x, y])))
        d.png(MEDIA / f"{name}_foot.png", n, rows(n, n, lambda x, y: light(inner[x, y][0], 0)))
        d.png(MEDIA / f"{name}_shade_top.png", m, rows(m, m, lambda x, y: shade(*outer[x, y], False)))
        d.png(MEDIA / f"{name}_shade_foot.png", m, rows(m, m, lambda x, y: shade(*outer[x, y], True)))
    d.png(MEDIA / "top.png", 8, rows(8, n, lambda x, y: light(at(y), 1)))
    d.png(MEDIA / "foot.png", 8, rows(8, n, lambda x, y: light(at(y), 0)))
    d.png(MEDIA / "side.png", n, rows(n, 8, lambda x, y: light(at(x), 0)))
    d.png(MEDIA / "sheen.png", 8, rows(8, tall, lambda x, y: sheen((y + .5) / tall)))
    d.png(MEDIA / "shade_top.png", 8, rows(8, m, lambda x, y: shade(at(y) - OUT, 1, False)))
    d.png(MEDIA / "shade_foot.png", 8, rows(8, m, lambda x, y: shade(at(y) - OUT, 1, True)))
    d.png(MEDIA / "shade_side.png", m, rows(m, 8, lambda x, y: shade(at(x) - OUT, 0, False)))


# ---- XML
def pieces(kind: str, b: int, colour: str, indent: str) -> str:
    """kind: "" the light, "shade_" the shadow"""

    def t(name: str, flip: str = "") -> str:
        return f'<texture colordiffuse="{colour}"{flip}>{name}</texture>'

    def img(tags: str, tex: str) -> str:
        return f'{indent}<control type="image">{tags}{tex}</control>\n'

    def px(**k: int) -> str:
        return "".join(f"<{a}>{v}</{a}>" for a, v in k.items())

    fx, fy = ' flipx="true"', ' flipy="true"'
    out = ""
    for y, part, fl in (("top", "top", ""), ("bottom", "foot", fy)):
        for x in ("left", "right"):
            out += img(px(**{x: 0, y: 0}, width=b, height=b), t(f"$VAR[Light_$PARAM[shape]{kind}{part}]", (fx if x == "right" else "") + fl))
        out += img(px(left=b, right=b, **{y: 0}, height=b), t(f"light/{kind}{part}.png", fl))
    for x in ("left", "right"):
        out += img(px(top=b, bottom=b, **{x: 0}, width=b), t(f"light/{kind}side.png", fx if x == "right" else ""))
    return out


def sheens() -> str:
    """over the whole card, in its shape. square: a picture that is square in every corner style"""

    def img(mask: str) -> str:
        return (f'\t\t\t<control type="image">\n\t\t\t\t<left>0</left>\n\t\t\t\t<top>0</top>\n\t\t\t\t<right>0</right>\n\t\t\t\t<bottom>0</bottom>\n'
                        f'\t\t\t\t<texture{mask} colordiffuse="white">light/sheen.png</texture>\n\t\t\t</control>\n')

    def when(cond: str, body: str) -> str:
        return f'\t\t\t<include content="When" condition="{cond}">\n{body}\t\t\t</include>\n'

    def inc(name: str, body: str) -> str:
        return f'\t<include name="{name}">\n\t\t<definition>\n{body}\t\t</definition>\n\t</include>\n'

    return (inc("Majan_FocusSheen_", when("!$EXP[IsRounded]", img("")) + when("$EXP[IsRounded] + !$EXP[IsSmooth]", img(' diffuse="$PARAM[mask]"')) + when("$EXP[IsSmooth]", img(' diffuse="smooth/$PARAM[mask]"')))
            + inc("Majan_FocusSheen_square_", img("")))


def variables() -> str:
    out = ""
    for part in ("top", "foot", "shade_top", "shade_foot"):
        out += (f'\t<variable name="Light_{part}">\n\t\t<value condition="$EXP[IsSmooth]">light/smooth_{part}.png</value>\n'
                f'\t\t<value condition="$EXP[IsRounded]">light/round_{part}.png</value>\n\t\t<value>light/square_{part}.png</value>\n\t</variable>\n'
                f'\t<variable name="Light_square_{part}">\n\t\t<value>light/square_{part}.png</value>\n\t</variable>\n')
    return out


def sizes(texts: dict[str, str]) -> str:
    """the sizes Home_PosterItem is used with, the hub rows' included"""
    const = dict(re.findall(r'<constant name="(\w+)">(-?[\d.]+)</constant>', "".join(texts.values())))
    pairs = {("home_poster_s_w", "home_poster_s_h")}
    for s in texts.values():
        for m in re.finditer(r'<include content="(?:Home_PosterItem|Home_HubPosterRow)">(.*?)</include>', s, re.S):
            w, h = (re.search(rf'<param name="{k}" value="(\w+)"', m.group(1)) for k in "wh")
            if w and h:
                pairs.add((w.group(1), h.group(1)))
    size, grown = lambda word: float(const.get(word, word)), {}
    for w, h in sorted(pairs):
        wide = size(w) + 2 * GROW
        for word, big in ((w, round(wide)), (h, 2 * round(size(h) * wide / size(w) / 2))):
            if grown.setdefault(word, big) != big:
                raise SystemExit(f"light: {word} belongs to posters that grow differently")
    out = ""
    for word, big in sorted(grown.items()):
        small = size(word)
        out += "".join(f'\t<constant name="light_{side}0_{word}">{round((small - big) * f, 2)}</constant>\n\t<constant name="light_{side}c_{word}">{round(small * f, 2)}</constant>\n' for side, f in dict(ANCHOR, **WIDE.get(word, {})).items())
        out += f'\t<constant name="light_{word}">{big}</constant>\n\t<constant name="light_z_{word}">{round(small * 100 / big, 3)}</constant>\n'
        # from the large card's top right corner to the small one's: left by the one (a width), down by the other (a height)
        out += f'\t<constant name="light_left_{word}">-{(big - small) // 2}</constant>\n\t<constant name="light_down_{word}">{(big - small) // 2}</constant>\n'
    return out


def either(line: Callable, time: int) -> str:
    """line(time), and with Reduce motion the same at once: only the one in use is built (When, Includes_Common.xml)"""
    return "".join(f'\t\t\t<include content="When" condition="{c}">\n{line(t)}\t\t\t</include>\n' for t, c in ((time, CALM), (0, CALM[1:])))


def moves(*each: tuple[int | str, ...]) -> str:
    """animations: (kind, effect, start, end, time, condition, more)"""
    return either(lambda t: "".join(f'\t\t\t\t<animation effect="{effect}" start="{a}" end="{b}" time="{t and time}" tween="cubic" easing="out" {more} condition="{cond}">{kind}</animation>\n'
                                    for kind, effect, a, b, time, cond, more in each), 1)


def fades(time: int, kinds: tuple[str, ...]) -> str:
    """in with the focus, out without it; with Reduce motion at once"""
    way = {"Focus": (0, 100), "Visible": (0, 100), "Unfocus": (100, 0), "Hidden": (100, 0)}
    return either(lambda t: "".join(f'\t\t\t\t<animation effect="fade" start="{way[k][0]}" end="{way[k][1]}" time="{t}" tween="cubic" easing="out" reversible="false">{k}</animation>\n' for k in kinds), time)


def includes(texts: dict[str, str]) -> str:
    inside = "Control.HasFocus($PARAM[id])"
    dim = "$EXP[IsDim] + [$PARAM[when]]"
    moved = "[Container($PARAM[id]).OnNext | Container($PARAM[id]).OnPrevious]"      # from card to card (a row that gets the focus: Conditional)
    zoom, corner = "light_z_$PARAM[w]", "light_left_$PARAM[w],light_down_$PARAM[h]"
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_mj_light.py: edit that, not this -->
<includes>
	<!-- a poster's size in focus, and its small size in % of that -->
{sizes(texts)}
{variables()}
	<!-- what marks the card in focus (the light, a line) comes and goes with it: from card to card (Focus, Unfocus) and with the row's focus
	     (Visible, Hidden), exactly as the card grows and shrinks. param quick: the cards that grow by Anim_FocusZoom or VidView_FocusZoom -->
	<include name="Majan_FocusFades">
		<param name="quick">false</param>
		<definition>
			<include condition="$PARAM[quick]">Majan_FocusFadesQuick</include>
			<include condition="!$PARAM[quick]">Majan_FocusFadesRow</include>
		</definition>
	</include>
	<include name="Majan_FocusFadesRow">
{fades(200, ("Focus", "Unfocus", "Visible", "Hidden"))}	</include>
	<include name="Majan_FocusFadesQuick">
		<include content="When" condition="{CALM}">
			<animation effect="fade" start="0" end="100" time="150" tween="cubic" easing="out" reversible="true">Focus</animation>
		</include>
{fades(150, ("Visible", "Hidden"))}	</include>

{sheens()}	<!-- the light on a card, in a group as large as the card; last in it. params: mask (the card's picture mask, px/pic_<w>x<h>.png),
	     visible, shape ("square_": a picture that is square in every corner style, no mask). Include it with condition="$EXP[IsLight]" -->
	<include name="Majan_FocusLight">
		<param name="visible">true</param>
		<param name="shape"></param>
		<param name="mask"></param>
		<param name="quick">false</param>
		<definition>
			<control type="group">
				<left>0</left>
				<top>0</top>
				<right>0</right>
				<bottom>0</bottom>
				<visible>$PARAM[visible]</visible>
				<include content="Majan_FocusFades"><param name="quick" value="$PARAM[quick]"/></include>
				<control type="group">
					<left>-{OUT}</left>
					<top>-{OUT}</top>
					<right>-{OUT}</right>
					<bottom>-{OUT}</bottom>
{pieces("shade_", B + OUT, "black", chr(9) * 5)}				</control>
				<include content="Majan_FocusSheen_$PARAM[shape]"><param name="mask" value="$PARAM[mask]"/></include>
{pieces("", B, "white", chr(9) * 4)}			</control>
		</definition>
	</include>

	<!-- "Dim the others": every card but the one in focus is darker. In the group of a card (the picture, not its lines). An animation, as
	     Kodi looks at its condition all the time; a colour ($VAR) in a list only changes when the card is made anew.
	     params: when (something on the page, or in the list, has the focus). Dim_BesideLive: where the setting itself is changed (SkinSettings.xml) -->
	<include name="Dim_Beside">
		<definition>
			<include content="Dim_BesideLive" condition="$EXP[IsDim]"><param name="when" value="$PARAM[when]"/></include>
		</definition>
	</include>
	<include name="Dim_BesideLive">
		<definition>
			<animation effect="fadediffuse" start="white" end="{DIM}" time="0" condition="{dim}">Conditional</animation>
			<include content="Moments_Dim"><param name="when" value="$PARAM[when]"/></include>
		</definition>
	</include>
	<!-- ... and the card that gets or loses the focus, while it grows or shrinks; without the row's focus it is as dark as the others.
	     In a group of its own around the card: Kodi runs one Focus animation per control.
	     params: id, when -->
	<include name="Dim_Turn">
		<definition>
			<include content="Dim_TurnOn" condition="$EXP[IsDim]"><param name="id" value="$PARAM[id]"/><param name="when" value="$PARAM[when]"/></include>
		</definition>
	</include>
	<include name="Dim_TurnOn">
		<definition>
{moves(("Conditional", "fadediffuse", "white", DIM, 200, f"{dim} + !{inside}", 'reversible="true"'), ("Focus", "fadediffuse", DIM, "white", 200, f"{dim} + {moved}", 'reversible="false"'), ("Unfocus", "fadediffuse", "white", DIM, 200, f"{dim} + {moved}", 'reversible="false"'))}		</definition>
	</include>

	<!-- Home_PosterItem, whatever Focus is set to: in focus drawn at its full size, so its corners keep their radius. While the row has no focus
	     (and as it grows) that is the same picture, shrunk. params: Home_PosterItem's -->
	<include name="Home_PosterSmall">
		<definition>
			<control type="group">
				<left>home_item_x</left>
				<top>home_list_pad</top>
				<width>$PARAM[w]</width>
				<height>$PARAM[h]</height>
				<include content="Dim_Beside"><param name="when" value="$EXP[$PARAM[dim]]"/></include>
				<include content="Home_PosterFace">
					<param name="art" value="$PARAM[art]"/>
					<param name="size" value="$PARAM[w]x$PARAM[h]"/>
					<param name="mask_round" value="px/pic_$PARAM[w]x$PARAM[h].png"/>
					<param name="mid" value="true"/>
					<param name="gx" value="light_w0_$PARAM[w]"/>
					<param name="gy" value="light_h0_$PARAM[h]"/>
					<param name="gc" value="light_wc_$PARAM[w],light_hc_$PARAM[h]"/>
					<param name="gw" value="light_$PARAM[w]"/>
					<param name="gh" value="light_$PARAM[h]"/>
					<param name="gz" value="light_z_$PARAM[w],light_z_$PARAM[h]"/>
				</include>
				<include>Home_PosterMarks</include>
			</control>
		</definition>
	</include>
	<include name="Home_PosterMarks">
		<control type="group">
			<visible>!$EXP[Home_IsMoreItem]</visible>
			<include>Majan_CornerMarks</include>
		</control>
	</include>
	<include name="Home_PosterBig">
		<definition>
			<control type="group">
				<include content="Dim_Turn"><param name="id" value="$PARAM[id]"/><param name="when" value="$EXP[$PARAM[dim]]"/></include>
			<control type="group">
				<left>home_item_x</left>
				<top>home_list_pad</top>
				<width>$PARAM[w]</width>
				<height>$PARAM[h]</height>
				<control type="group">
					<centerleft>50%</centerleft>
					<centertop>50%</centertop>
					<width>light_$PARAM[w]</width>
					<height>light_$PARAM[h]</height>
{moves(("Conditional", "zoom", "100", "light_z_$PARAM[w]", 200, f"!{inside}", 'center="auto" reversible="true"'), ("Focus", "zoom", zoom, "100", 200, moved, 'center="auto" reversible="false"'), ("Unfocus", "zoom", "100", zoom, 200, moved, 'center="auto" reversible="false"'))}					<include content="Home_PosterFace">
						<param name="art" value="$PARAM[art]"/>
						<param name="mask_round" value="px/pic_$PARAM[w]x$PARAM[h].png"/>
							<param name="size" value="light_$PARAM[w]xlight_$PARAM[h]"/>
						<param name="big" value="true"/>
						<param name="mask_big" value="px/pic_light_$PARAM[w]xlight_$PARAM[h].png"/>
						<param name="small" value="!{inside}"/>
					</include>
					<include content="Majan_FocusFrame"><param name="mask" value="px/pic_light_$PARAM[w]xlight_$PARAM[h].png"/><param name="visible" value="{inside}"/></include>
				</control>
				<!-- the marks keep their size and their distance to the corner, and move with it -->
				<control type="group">
					<centerleft>50%</centerleft>
					<centertop>50%</centertop>
					<width>light_$PARAM[w]</width>
					<height>light_$PARAM[h]</height>
{moves(("Conditional", "slide", "0,0", corner, 200, f"!{inside}", 'reversible="true"'), ("Focus", "slide", corner, "0,0", 200, moved, 'reversible="false"'), ("Unfocus", "slide", "0,0", corner, 200, moved, 'reversible="false"'))}					<include>Home_PosterMarks</include>
				</control>
			</control>
			</control>
		</definition>
	</include>
</includes>
'''


def main() -> None:
    draw()
    texts = {f.name: f.read_text() for f in sorted(XML.glob("*.xml")) if f.name != "Includes_Light.xml"}
    (XML / "Includes_Light.xml").write_text(includes(texts))
    print(f"light: {len(list(MEDIA.glob('*.png')))} pictures")


if __name__ == "__main__":
    main()
