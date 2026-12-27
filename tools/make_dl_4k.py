#!/usr/bin/env python3
"""Daylight Custom at 4K: sharp corners on a 3840x2160 GUI (skin.daylight.custom).

Kodi draws a border (9-slice) texture's corners at one texel per skin unit, so on a 4K screen every rounded card, pill,
ring and bar was drawn at half the screen's density. Four fixes, all keeping Daylight's shapes and layout:

1. Images with a rounded border texture: small ones of a fixed size get a texture of that size (see 2); the others
   become a group of pieces in the same place - four exact corners (daylight/px/kit_<radius>[_<stroke>].png, mirrored)
   and plain rectangles - which works at any size, also where the size comes from an include's parameters.
   Progress bars, scrollbars and stretched pills are laid out at twice their size (200% of a group that takes their
   place) with a texture drawn at 2x (<name>_2x.png), and shrunk by a 50% zoom. Not inside lists: a list clips what it
   draws before the zoom, so a bar near its right edge would be cut; there (IN_LISTS) a bar is a round start and a
   plain rectangle.
2. Buttons and rows of a known size: a texture drawn at exactly that size, 2x, with no border -
   daylight/px/<shape>_<width>x<height>.png. Width and height are the XML's own words (a number, a constant or a
   $PARAM), so one include serves every size; the sizes in use are found by expanding every window's includes.
3. Pills as wide as their text (chips, media flags, More): their grouplist is laid out at 2x with <font>_x2 fonts,
   and shrunk by a 50% zoom.
4. Fixed-size pictures drawn at 1x (the art masks, slider nibs) are redrawn in place at 2x.

Soft things (shadows, glows, gradients) are left alone. The XML passes skip what they have done, so it can be run again
after any change; textures nothing uses any more are removed from daylight/px. Standard library only.

Run from the repo root:  python3 tools/make_dl_4k.py
"""
from __future__ import annotations

import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from png import encode, white

SKIN = Path(__file__).resolve().parent.parent / "skin.daylight.custom"
XML, MEDIA = SKIN / "1080i", SKIN / "media"
ZOOM = '<animation effect="zoom" start="50" end="50" center="{},{}" time="0" condition="true">Conditional</animation>'
MARK = "<!-- 4k:x2 -->"


# ---- the shapes (1x size, corner radius, stroke or None for filled): upstream's _src/make_textures.py --------------
def shapes() -> dict[str, tuple[int, int, float, int | None]]:
    s = {"daylight/card": (128, 128, 28, None), "daylight/card20": (64, 64, 20, None), "daylight/card16": (64, 64, 16, None),
         "daylight/track_12": (24, 12, 6, None), "daylight/track_8": (16, 8, 4, None),
         "common/rect_square": (32, 32, 7, None), "common/rect_outline_1": (32, 32, 10, 2),
         "common/rect_outline_1_round8": (32, 32, 10, 2),
         "focus/outline_2": (40, 40, 16, 3), "focus/outline_3": (40, 40, 16, 4),
         "focus/outline_2_round": (40, 40, 16, 3), "focus/outline_3_round": (40, 40, 16, 4)}
    for h in (40, 44, 52, 56, 64, 72):
        s[f"daylight/pill_{h}"] = (h * 2, h, h / 2, None)
        s[f"daylight/pill_{h}_line"] = (h * 2, h, h / 2, 2)
        s[f"daylight/pill_{h}_ring"] = (h * 2 + 10, h + 10, (h + 10) / 2, 5)
    for r in (14, 16, 20, 28):
        s[f"daylight/ring_gap_{r}"] = (2 * (r + 5) + 32,) * 2 + (r + 5, 5)
        s[f"daylight/ring_{r}"] = (2 * (r + 9) + 32,) * 2 + (r + 9, 4)
    return s


SHAPES = shapes()
PARAM_SHAPES = {"daylight/pill_$PARAM[h]_ring"}


def sharp(rel: str) -> bool:
    """a rounded border texture this script knows how to draw"""
    return rel.endswith(".png") and (rel[:-4] in SHAPES or rel[:-4] in PARAM_SHAPES)


# ---- drawing (white, the shape in the alpha) ---------------------------------------------------------------------------
def png(path: Path, w: int, rows: list[bytes], rgb: bool = False) -> None:
    """rows: bytes of alpha per row (white), or with rgb=True complete RGBA rows"""
    data = encode(w, rows if rgb else [white(row) for row in rows])
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def rrect(w: int, h: int, r: float, stroke: int | None = None) -> list[bytes]:
    """alpha rows of a rounded rectangle, w x h pixels, edges by coverage"""
    r = min(r, w / 2, h / 2)
    n = math.ceil(r)

    def clamp(v: float) -> float:
        return 0.0 if v < 0 else 1.0 if v > 1 else v

    rows, cache = [], {}
    for y in range(h):
        k = min(y, h - 1 - y)
        if k not in cache:
            line = bytearray(w)
            edge = 255 if stroke is None or k < stroke else 0
            for x in range(w):
                line[x] = edge
            if stroke is not None and k >= stroke:
                for x in range(min(stroke, w)):
                    line[x] = line[w - 1 - x] = 255
            if k < n:
                for x in range(min(n, (w + 1) // 2)):
                    d = math.hypot(max(r - x - .5, 0), max(r - k - .5, 0))
                    a = clamp(r - d + .5)
                    if stroke is not None:
                        a -= clamp(r - stroke - d + .5)
                    line[x] = line[w - 1 - x] = round(a * 255)
            cache[k] = bytes(line)
        rows.append(cache[k])
    return rows


def square_left(rows: list[bytes], w: int) -> list[bytes]:
    return [b"\xff" * (w // 2) + r[w // 2:] for r in rows]


def interp(x: float, xs: list[int], ys: list[float]) -> float:
    for a, b, p, q in zip(xs, xs[1:], ys, ys[1:]):
        if x <= b:
            return p + (q - p) * max(x - a, 0) / (b - a)
    return ys[-1]


def circles(w: int, h: int, cx: int, cy: int, discs: tuple[tuple[int, float], ...]) -> list[bytes]:
    """discs: (radius, opacity), the later over the earlier"""
    out = []
    for y in range(h):
        line = bytearray(w)
        for x in range(w):
            d, a = math.hypot(x + .5 - cx, y + .5 - cy), 0.0
            for r, o in discs:
                c = min(max(r - d + .5, 0), 1) * o
                a = c + a * (1 - c)
            line[x] = round(a * 255)
        out.append(bytes(line))
    return out


def fixed_pictures() -> None:
    """4. the pictures drawn without a border, at 2x (same names)"""
    D = MEDIA / "daylight"
    for name, w, h, r in (("mask_hero", 1140, 352, 28), ("mask_hero_tall", 1140, 520, 28)):
        png(D / f"{name}.png", w * 2, square_left(rrect(w * 2, h * 2, r * 2), w * 2))
    png(D / "mask_thumb.png", 1152, rrect(1152, 648, 96))
    for name, w in (("mask_fade_card", 1120), ("mask_fade_wide", 1680)):
        png(D / f"{name}.png", w * 2, rrect(w * 2, 600, 56)[300:])
    # Spotlight's art: in from the left, out at the bottom, the card's corner top right
    w, h = 2280, 1040
    ax = [1 - interp(x / 2, [0, 65, 300, 838, 1140], [1, 1, .82, 0, 0]) for x in range(w)]
    corner = square_left(rrect(w, h + 112, 56)[:h], w)
    rows = []
    for y in range(h):
        ay = interp(y / 2, [0, 350, 500, 520], [1, 1, 0, 0]) ** 1.4
        rows.append(bytes(round(a * ay * c) for a, c in zip(ax, corner[y])))
    png(D / "mask_spot.png", w, rows)
    # sliders: Kodi sizes the nib by the bar's texture, so the (invisible) bar doubles with the nibs
    png(D / "nib.png", 128, circles(128, 80, 64, 40, ((36, .22), (24, 1))))
    png(MEDIA / "osd/slider_nib.png", 128, circles(128, 64, 64, 32, ((24, 1),)))
    png(MEDIA / "osd/slider_bg.png", 32, [bytes(32)] * 64)
    png(D / "nib_bg.png", 32, [bytes(32)] * 80)          # nib.png's own bar: another height puts the nib off the line
    png(MEDIA / "osd/tick.png", 4, [b"\xff" * 4] * 64)
    # a radio button's empty box: drawn whole, not 9-sliced
    png(D / "radio_off.png", 104, rrect(104, 104, 40, 8))


def panels() -> None:
    """the context menu's panel: shadow and fill in one picture per mood (upstream's baked_panels at 2x)"""
    moods = {"m": ((255, 255, 255), (31, 41, 51), .16), "a": ((255, 253, 249), (42, 32, 21), .17),
             "e": ((58, 46, 42), (18, 10, 8), .45), "n": ((21, 29, 49), (2, 4, 10), .55)}
    if all((MEDIA / f"dialogs/panel_{m}_2x.png").exists() for m in moods):
        return
    S, M, R, sig = 384, 80, 48, 28
    shape = rrect(S - 2 * M, S - 2 * M, R)
    # the blur is separable and symmetric: blur the shape's rows, then its columns
    kern = [math.exp(-(i * i) / (2 * sig * sig)) for i in range(-84, 85)]
    total = sum(kern)
    kern = [k / total for k in kern]
    grid = [[0.0] * S for _ in range(S)]
    for y, row in enumerate(shape):
        for x, a in enumerate(row):
            grid[y + M + 20][x + M] = a / 255
    cache = {}

    def blur(line: list[float]) -> list[float]:
        key = tuple(line)
        if key not in cache:
            cache[key] = [sum(kern[i] * line[x + i - 84] for i in range(169) if 0 <= x + i - 84 < S) for x in range(S)]
        return cache[key]
    half = [blur(r) for r in grid]
    cols = [blur(list(c)) for c in zip(*half)]
    for m, (fill, shade, k) in moods.items():
        rows = []
        for y in range(S):
            line = bytearray()
            for x in range(S):
                sh = cols[x][y] * k
                c = shape[y - M][x - M] / 255 if M <= y < S - M and M <= x < S - M else 0.0
                a = c + sh * (1 - c)
                px = [round((f * c + s * sh * (1 - c)) / a) if a else 0 for f, s in zip(fill, shade)]
                line += bytes(px + [round(a * 255)])
            rows.append(bytes(line))
        png(MEDIA / f"dialogs/panel_{m}_2x.png", S, rows, rgb=True)


# ---- the XML -------------------------------------------------------------------------------------------------------------
def controls(s: str) -> list[list[int | str | None]]:
    """every <control> span (comments masked): [start, end, type, parent index]"""
    masked = re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), s, flags=re.S)
    out, stack = [], []
    for m in re.finditer(r"<control\b[^>]*?(/?)>|</control>", masked):
        if m.group(0).startswith("</"):
            out[stack.pop()][1] = m.end()
        else:
            t = re.search(r'type="(\w+)"', m.group(0))
            out.append([m.start(), None, t.group(1) if t else "", stack[-1] if stack else None])
            if m.group(1):
                out[-1][1] = m.end()
            else:
                stack.append(len(out) - 1)
    return out


TEX = re.compile(r'<(\w*texture\w*)([^>]*?)>([^<]*)</\1>')
BORDER = re.compile(r'border="([^"]*)"')
VARS_2X = {"$VAR[DL_PanelTex]", "$VAR[FocusFrameAlways]", "$VAR[ButtonOutline]"}


def dbl(border: str) -> str:
    return ",".join(str(int(float(x)) * 2) for x in border.split(","))


def doubled(c: str) -> str:
    """the control's border textures as their 2x versions"""
    def tex(m: re.Match[str]) -> str:
        b, rel = BORDER.search(m.group(2)), m.group(3).strip()
        if not b or not (sharp(rel) or rel in VARS_2X):
            return m.group(0)
        attrs = m.group(2).replace(b.group(0), f'border="{dbl(b.group(1))}"')
        return f"<{m.group(1)}{attrs}>{rel if rel in VARS_2X else rel[:-4] + '_2x.png'}</{m.group(1)}>"
    return TEX.sub(tex, c)


def clear_bars(s: str) -> str:
    """a progress bar is sized and placed by its background picture: a clear one must be the bar's own"""
    return re.sub(r'<texturebg colordiffuse="clear">common/white\.png</texturebg>(\s*<midtexture( border="[^"]*")[^>]*>([^<]*_2x\.png)<)',
                  r'<texturebg\2 colordiffuse="clear">\3</texturebg>\1', s)


def nib_bars(s: str) -> str:
    """sliders with daylight/nib.png get its own bar"""
    return re.sub(r'(<texturesliderbar>)osd/slider_bg(\.png</texturesliderbar>\s*<textureslidernib [^>]*>daylight/nib\.png)', r"\1daylight/nib_bg\2", s)


PLACE = "left|top|right|bottom|width|height|centerleft|centertop|centerright|centerbottom"
OUTER = re.compile(r"[ \t]*(?:<(%s|visible|animation|description|include|depth)\b[^>]*?(?:/>|>.*?</\1>)|<!--.*?-->)[ \t]*\n?" % PLACE, re.S)


IN_LISTS = ("DL_WatchedMarkers", "Home_EpItem")      # includes whose progress bar sits in a list's items


def piece(place: str, tex: str) -> str:
    return f'<control type="image">{place}{tex}</control>'


def tags(**kw: int) -> str:
    return "".join(f"<{k}>{v}</{k}>" for k, v in kw.items())


def kit(r: int, stroke: int | None, attrs: str) -> list[str]:
    """a rounded rectangle, filled or outlined, as pieces of the group it fills"""
    corner = f"daylight/px/kit_{r}{f'_{stroke}' if stroke else ''}.png"
    white = f"<texture{attrs}>common/white.png</texture>"

    def tex(flip: str) -> str:
        return f"<texture{attrs}{flip}>{corner}</texture>"

    out = [piece(tags(**{x: 0, y: 0}, width=r, height=r), tex(f))
           for x, y, f in (("left", "top", ""), ("right", "top", ' flipx="true"'), ("left", "bottom", ' flipy="true"'),
                           ("right", "bottom", ' flipx="true" flipy="true"'))]
    if stroke:
        out += [piece(tags(left=r, right=r, **{y: 0}, height=stroke), white) for y in ("top", "bottom")]
        out += [piece(tags(top=r, bottom=r, **{x: 0}, width=stroke), white) for x in ("left", "right")]
    else:
        out += [piece(tags(left=r, right=r, top=0, bottom=0), white)]
        out += [piece(tags(top=r, bottom=r, **{x: 0}, width=r), white) for x in ("left", "right")]
    return out


# a progress control sizes and places its bar by the background's own picture: without one the bar sits too low
CLEAR = '<texturebg colordiffuse="00ffffff">common/white.png</texturebg>'


def list_bar(body: str) -> list[str]:
    """a progress bar in a list's item: track and round start as pieces, the bar itself a plain rectangle"""
    bg, mid = (re.search(rf"<{t}([^>]*)>daylight/track_8\.png</{t}>", body) for t in ("texturebg", "midtexture"))

    def colour(m: re.Match[str]) -> str:
        return re.sub(r' ?border="[^"]*"', "", m.group(1))

    info = re.search(r"<info>.*?</info>", body).group(0)

    def round_end(m: re.Match[str], x: str, flip: str) -> str:
        return piece(tags(**{x: 0}, top=0, width=4, height=8), f"<texture{colour(m)}{flip}>daylight/px/cap_4.png</texture>")

    def white(t: str, m: re.Match[str]) -> str:
        return f"<{t}{colour(m)}>common/white.png</{t}>"

    return [round_end(bg, "right", ' flipx="true"'), piece(tags(left=4, right=4, top=0, bottom=0), white("texture", bg)),
            round_end(mid, "left", ""),
            '<control type="progress">' + tags(left=4, right=4, top=0, height=8) + CLEAR + white("midtexture", mid) + info + "</control>"]


def wrap_images(s: str, left: list[str]) -> tuple[str, int]:
    """1. see above"""
    n = 0
    for a, b, typ, _p in sorted(controls(s), key=lambda c: -c[0]):
        c = s[a:b]
        if typ not in ("image", "progress", "scrollbar") or MARK in c[:c.index(">") + 40]:
            continue
        tx = [(m.group(3).strip(), BORDER.search(m.group(2)), m) for m in TEX.finditer(c)]
        if not any(bd and (sharp(t) or t in VARS_2X) for t, bd, _m in tx):
            continue
        head_end = c.index(">") + 1
        head, body = c[:head_end], c[head_end:c.rindex("</control>")]
        rel, _bd, m = tx[0]
        w, h = size_of(c)
        n += 1
        spec = SHAPES.get(rel[:-4])
        pill = rel.startswith("daylight/pill") or rel.startswith("daylight/track")
        if typ == "image" and rel not in VARS_2X:
            fixed = all(v and re.fullmatch(r"\d+|\w+", v) for v in (w, h))
            if fixed and (pill or 'id="' in head or (w.isdigit() and h.isdigit() and int(w) * int(h) < 60000)):
                s = s[:a] + sized(c, w, h) + s[b:]
                continue
        ind = re.search(r"[ \t]*$", s[:a]).group(0)
        if 'id="' in head and typ == "image":
            left.append(f"{typ} kept at 1x: {rel}")
            n -= 1
            continue
        outer = "\n".join(ln for ln in "".join(o.group(0) for o in OUTER.finditer(body)).split("\n") if ln.strip())
        outer = outer if outer[:1].isspace() else ind + "\t" + outer
        inside = s[s.rfind("<include name=", 0, a):a]
        if typ == "image" and rel not in VARS_2X and not pill:
            attrs = re.sub(r' ?border="[^"]*"', "", m.group(2))
            pieces = kit(spec[2], spec[3], attrs)
        elif typ == "progress" and any(f'<include name="{i}">' in inside[:60] for i in IN_LISTS):
            pieces = list_bar(body)
        else:
            inner = doubled(OUTER.sub("", body)).strip("\n \t")
            pieces = [f'{head}{MARK}<left>0</left><top>0</top><width>200%</width><height>200%</height>{ZOOM.format(0, 0)}\n'
                      f'{ind}\t\t{inner}\n{ind}\t</control>']
        inner = "\n".join(f"{ind}\t{x}" for x in pieces)
        s = s[:a] + f'<control type="group">\n{outer}\n{inner}\n{ind}</control>' + s[b:]
    return s, n


def focus_ring(s: str) -> str:
    """DL_FocusRing's two rings (gap: 5 px out, 5 wide; accent: 9 out, 4 wide) by radius: a group per radius in use"""
    for name, out, stroke in (("ring_gap", 5, 5), ("ring", 9, 4)):
        m = re.search(rf'([ \t]*)<control type="image">((?:(?!</control>).)*?)<texture border="\d+"([^>]*)>daylight/{name}_\$PARAM\[r\]\.png'
                      rf"</texture>\s*</control>", s, re.S)
        if not m:
            continue
        ind = m.group(1)
        parts = []
        for r in (14, 16, 20, 28):
            pieces = "\n".join(f"{ind}\t{x}" for x in kit(r + out, stroke, m.group(3)))
            parts.append((r, pieces))
        incs = "".join(f'\t<include name="DL_{name}_{r}">\n\t\t<param name="gap">$VAR[DL_Surface]</param>\n\t\t<definition>\n{p}\n\t\t</definition>\n\t</include>\n'
                       for r, p in parts)
        s = (s[:m.start()] + f'{ind}<control type="group">{m.group(2).rstrip()}\n{ind}\t<include content="DL_{name}_$PARAM[r]">'
             f'<param name="gap" value="$PARAM[gap]"/></include>\n{ind}</control>' + s[m.end():])
        at = s.index('\t<include name="DL_FocusRing">')
        s = s[:at] + incs + s[at:]
    return s


def px(rel: str, w: int | str, h: int | str) -> str:
    return f"daylight/px/{rel[:-4].split('/')[-1]}_{w}x{h}.png"


def sized(block: str, w: str, h: str) -> str:
    """2. the block's rounded border textures at one size"""
    def tex(m: re.Match[str]) -> str:
        rel = m.group(3).strip()
        if m.group(1).startswith("textureradio") or not BORDER.search(m.group(2)) or not sharp(rel):
            return m.group(0)
        attrs = re.sub(r' ?border="[^"]*"', "", m.group(2))
        return f"<{m.group(1)}{attrs}>{px(rel, w, h)}</{m.group(1)}>"
    return TEX.sub(tex, block)


def size_of(c: str) -> tuple[str | None, str | None]:
    # the control's own tags (a later one wins nothing: Kodi takes the first)
    def g(t: str) -> re.Match[str] | None:
        return re.search(rf"<{t}>([^<]+)</{t}>", c)

    w, h = g("width"), g("height")
    return (w.group(1).strip() if w else None), (h.group(1).strip() if h else None)


BUTTONS = ("button", "togglebutton", "radiobutton", "edit", "spincontrolex", "sliderex", "colorbutton")
FOCUS_ROW = '<texturefocus colordiffuse="$VAR[DL_Accent]">daylight/px/card16_{}x{}.png</texturefocus>'


def size_buttons(s: str, left: list[str], name: str) -> tuple[str, int]:
    n = 0
    for a, b, typ, _p in sorted(controls(s), key=lambda c: -c[0]):
        c = s[a:b]
        if typ not in BUTTONS:
            continue
        if 'name="DL_SubNavButton' in s[s.rfind("<include name=", 0, a):a]:
            left.append(f"{name}: DL_SubNavButton (Live TV, games)")
            continue
        w, h = size_of(c)
        new = c
        for inc in ("Dlg_Tex_DialogButton", "Dlg_Tex_RowFocus", "DL_KeyboardKey", "DL_KeyboardFunc", "DL_Tex_ButtonPrimary"):
            tag = f"<include>{inc}</include>"
            if tag in new:
                if not (w and h) and inc != "DL_Tex_ButtonPrimary":
                    left.append(f"{name}: {inc} without a size")
                    continue
                ww, hh = (w or "$PARAM[width]"), (h or "button_h")
                new = new.replace(tag, f'<include content="{inc}"><param name="w" value="{ww}"/><param name="h" value="{hh}"/></include>')
        has = any(BORDER.search(m.group(2)) and sharp(m.group(3).strip()) and not m.group(1).startswith("textureradio")
                  for m in TEX.finditer(new))
        if has:
            if w and h and w != "auto":
                new = sized(new, w, h)
            else:
                left.append(f"{name}: {typ} {w} x {h}")
        if "<texturefocus" not in new and "<include" not in new and w and h and w not in ("1", "auto"):
            # Defaults.xml's rounded row, at this control's size
            new = new.replace("</width>", "</width>" + FOCUS_ROW.format(w, h), 1)
        if new != c:
            s = s[:a] + new + s[b:]
            n += 1
    return s, n


def size_includes(s: str, name: str) -> str:
    """the shared looks, by parameters w and h (their users pass them: size_buttons)"""
    if name == "Includes_Dialogs.xml" and 'content="Dlg_Tex_DialogButton_Round"' not in s:
        wh = '<param name="w" value="$PARAM[w]"/><param name="h" value="$PARAM[h]"/>'

        def switch(m: re.Match[str]) -> str:
            body = re.sub(r"<include (condition=\"[^\"]*\")>(\w+)</include>", rf'<include content="\2" \1>{wh}</include>', m.group(2))
            return f"{m.group(1)}\n\t\t<definition>{body}</definition>\n\t</include>"
        for inc in ("Dlg_Tex_DialogButton", "Dlg_Tex_RowFocus", "DL_KeyboardKey", "DL_KeyboardFunc"):
            s, k = re.subn(rf'(<include name="{inc}">)(.*?)</include>\n(?=\s*(?:<include name|<!--|</includes>|\n))',
                           lambda m: switch(m) + "\n", s, count=1, flags=re.S)
            assert k == 1, inc
        for inc in ("Dlg_Tex_DialogButton_Square", "Dlg_Tex_DialogButton_Round", "Dlg_Tex_RowFocus_S2", "Dlg_Tex_RowFocus_S3",
                    "Dlg_Tex_RowFocus_R2", "Dlg_Tex_RowFocus_R3", "Dlg_Tex_Key_Square", "Dlg_Tex_Key_Round"):
            s, k = re.subn(rf'(<include name="{inc}">)(.*?)</include>',
                           lambda m: f"{m.group(1)}<definition>{sized(m.group(2), '$PARAM[w]', '$PARAM[h]')}</definition></include>",
                           s, count=1, flags=re.S)
            assert k == 1, inc
    if name == "Includes_Common.xml" and '<include name="DL_Tex_ButtonPrimary">\n\t\t<definition>' not in s:
        s, k = re.subn(r'(<include name="DL_Tex_ButtonPrimary">)(.*?)</include>',
                       lambda m: f"{m.group(1)}\n\t\t<definition>{sized(m.group(2), '$PARAM[w]', '$PARAM[h]')}</definition>\n\t</include>",
                       s, count=1, flags=re.S)
        assert k == 1
    if name == "Includes_Settings.xml":
        s = re.sub(r'(<include name="DL_SettingRow">.*?)<include>Dlg_Tex_RowFocus</include>',
                   r'\1<include content="Dlg_Tex_RowFocus"><param name="w" value="$PARAM[width]"/>'
                   r'<param name="h" value="$PARAM[height]"/></include>', s, count=1, flags=re.S)
    if name == "Includes_Views_Video.xml":
        s = re.sub(r'(<include name="VidView_PillFixed">.*?</include>)', lambda m: sized(m.group(1), "$PARAM[w]", "40"), s,
                   count=1, flags=re.S)
    return s


# 3. ---- pills as wide as their text
X2_TAGS = "left|top|width|height|textoffsetx|textoffsety|itemgap|radiowidth|radioheight|radioposx"
X2_INCLUDES = {"DLOSD_Flag": None, "VidInfo_Flag": None, "VidInfo_MoreButton": None, "DL_SubNavButton_x2": None}
X2_SUBNAV = {"AddonBrowser.xml", "MyPlaylist.xml"}       # (the other sub-navs are Live TV's and games')


def x2(block: str, consts: dict[str, str]) -> str:
    def tag(m: re.Match[str]) -> str:
        v = m.group(3).strip()
        v = consts.get(v, v)
        if not re.fullmatch(r"-?\d+(\.\d+)?", v):
            return m.group(0)
        d = float(v) * 2
        return f"<{m.group(1)}{m.group(2)}>{int(d) if d == int(d) else d}</{m.group(1)}>"
    block = re.sub(rf"<({X2_TAGS})([^>]*)>([^<]*)</\1>", tag, block)
    block = re.sub(r"<font>(\w+?)(?:_x2)?</font>", r"<font>\1_x2</font>", block)
    return doubled(block)


PILL = """
				<width>auto</width>
				<height>44</height>
				<textcolor>$VAR[DL_Ink]</textcolor>
				<focusedcolor>$VAR[DL_OnAccent]</focusedcolor>
				<textoffsetx>18</textoffsetx>"""


def x2_pills(texts: dict[str, str], consts: dict[str, str]) -> int:
    n = 0
    for f, s in texts.items():
        if f == "Includes_VideoInfo.xml" and MARK + "<!-- more -->" not in s:
            s = re.sub(r"(<include name=\"VidInfo_MoreButton\">.*?)<include>VidView_PillLook</include>\s*<height>44</height>",
                       lambda m: m.group(1) + MARK + "<!-- more -->" + PILL, s, count=1, flags=re.S)
        if f == "Includes_Common.xml" and "DL_SubNavButton_x2" not in s:
            m = re.search(r'\t<include name="DL_SubNavButton">.*?</include>\n', s, re.S)
            s = s[:m.end()] + ("\t<!-- the same, for a row laid out at 2x (tools/make_dl_4k.py) -->\n"
                               + m.group(0).replace('"DL_SubNavButton"', '"DL_SubNavButton_x2"')) + s[m.end():]
        for inc in list(X2_INCLUDES) + ["Dlg_SubNavRadio"]:
            m = re.search(rf'<include name="{inc}">(.*?)\n\t</include>', s, re.S)
            if m and "<!-- x2 -->" not in m.group(1):
                s = s[:m.start(1)] + "<!-- x2 -->" + x2(m.group(1), consts) + s[m.end(1):]
        if f in X2_SUBNAV:
            s = s.replace('content="DL_SubNavButton"', 'content="DL_SubNavButton_x2"').replace(
                '<param name="w" value="160"/>', '<param name="w" value="320"/>')
        for a, b, typ, _p in sorted(controls(s), key=lambda c: -c[0]):
            if typ != "grouplist":
                continue
            c = s[a:b]
            hits = any(f'content="{i}"' in c for i in X2_INCLUDES)
            chip = re.search(r"<width>auto</width>", c) and re.search(r'border="[^"]*"[^>]*>daylight/pill_40\.png<', c)
            if MARK in c or not (hits or chip):
                continue
            end = c.index(">") + 1
            kids = min(i for i in (c.find("<control", end), c.find("<include", end)) if i > 0)
            own, rest = c[end:kids], c[kids:]
            pos = [re.search(rf"<{t}>([^<]*)</{t}>", own) for t in ("left", "top")]
            if not all(pos):     # placed by its parent: a group takes its place, the row starts at its corner
                size = "".join(re.search(rf"<{t}>[^<]*</{t}>", own).group(0) for t in ("width", "height"))
                vis = "".join(re.findall(r"<visible.*?</visible>", own))
                left_top = "".join(p.group(0) for p in pos if p)
                own2 = x2(re.sub(r"<(?:left|top)>[^<]*</(?:left|top)>", "", own), consts)
                s = (s[:a] + f'<control type="group">{left_top}{size}{vis}\n' + c[:end] + MARK + "<left>0</left><top>0</top>"
                     + ZOOM.format(0, 0) + own2 + x2(rest, consts) + "</control>" + s[b:])
                n += 1
                continue
            at = [consts.get(p.group(1), p.group(1)) for p in pos]
            own2 = x2(own, consts)
            for t, p in zip(("left", "top"), pos):
                own2 = re.sub(rf"<{t}>[^<]*</{t}>", p.group(0), own2, count=1)
            # the pills themselves double in their include; anything else in the row doubles here
            s = s[:a] + c[:end] + MARK + ZOOM.format(*at) + own2 + x2(rest, consts) + s[b:]
            n += 1
        texts[f] = s
    return n


def x2_fonts(texts: dict[str, str]) -> int:
    names = {m for s in texts.values() for m in re.findall(r"<font>(\w+)_x2</font>", s)}
    s = texts["Font.xml"]
    for name in sorted(names):
        if f"<name>{name}_x2</name>" in s:
            continue
        s, k = re.subn(rf"([ \t]*<font><name>){name}(</name>.*?<size>)(\d+)(</size>.*?</font>.*\n)",
                       lambda m: m.group(0) + f"{m.group(1)}{name}_x2{m.group(2)}{int(m.group(3)) * 2}{m.group(4)}", s)
        assert k, name
    texts["Font.xml"] = s
    return len(names)


# ---- every texture the windows ask for, with their includes expanded -----------------------------------------------------
class Skin:
    def __init__(self) -> None:
        self.inc, self.const, self.vars, self.windows = {}, {}, {}, []
        for f in sorted(XML.glob("*.xml")):
            root = ET.parse(f).getroot()
            if root.tag != "includes":
                self.windows.append((f.name, root))
            for e in root:
                if e.tag == "include" and e.get("name"):
                    self.inc[e.get("name")] = e
                elif e.tag == "constant":
                    self.const[e.get("name")] = (e.text or "").strip()
                elif e.tag == "variable":
                    self.vars[e.get("name")] = [v.text or "" for v in e]
                elif e.tag == "default":
                    self.windows.append((f.name, e))

    def walk(self, node: list[ET.Element] | ET.Element, params: dict[str, str], out: dict[str, set[str]], where: str,
             depth: int = 0) -> None:
        def sub(t: str | None) -> str:
            return re.sub(r"\$PARAM\[(\w+)\]", lambda m: params.get(m.group(1), ""), t or "")

        for e in node:
            if e.tag == "include":
                if (e.get("condition") or "").startswith("false"):      # Daylight's unused square look
                    continue
                name = sub(e.get("content") or e.text).strip()
                d = self.inc.get(name)
                if d is None or depth > 25:
                    continue
                given = {p.get("name"): p.get("default", "") or (p.text or "") for p in d.findall("param")}
                given.update({p.get("name"): sub(p.get("value") if p.get("value") is not None else p.text) for p in e.findall("param")})
                body = d.find("definition")
                self.walk(d if body is None else body, given, out, where, depth + 1)
                self.walk([k for k in e if k.tag != "param"], params, out, where, depth)       # what stands inside it (<nested/>)
            else:
                if "texture" in e.tag:
                    for t in (sub(e.text), sub(e.get("diffuse"))):
                        out.setdefault(t.strip(), set()).add(where)
                self.walk(e, params, out, where, depth)

    def textures(self) -> dict[str, set[str]]:
        out = {}
        for name, root in self.windows:
            self.walk(root, {}, out, name)
        for v in list(out):
            m = re.fullmatch(r"\$VAR\[(\w+)\]", v)
            for t in self.vars.get(m.group(1), []) if m else []:
                out.setdefault(t.strip(), set()).update(out[v])
        return {t: w for t, w in out.items() if t.endswith(".png") and "$" not in t and "://" not in t}


def parse_px(rel: str, const: dict[str, str]) -> tuple[tuple[int, int, float, int | None], int, int]:
    """daylight/px/<shape>_<width>x<height>.png -> (shape, pixels wide, pixels high)"""
    name = rel[len("daylight/px/"):-4]
    for key in sorted(SHAPES, key=len, reverse=True):
        short = key.split("/")[-1] + "_"
        if not name.startswith(short):
            continue
        rest = name[len(short):]
        for i in (i for i, ch in enumerate(rest) if ch == "x"):
            try:
                return (SHAPES[key], *(round(float(const.get(v, v)) * 2) for v in (rest[:i], rest[i + 1:])))
            except ValueError:
                pass
    return None


def draw(skin: Skin) -> tuple[int, list[Path], list[tuple[str, list[str]]]]:
    used, bad, made = skin.textures(), [], set()
    for rel, where in sorted(used.items()):
        m = re.fullmatch(r"daylight/px/(?:kit_(\d+)(?:_(\d+))?|(cap_4))\.png", rel)
        if m:
            k, t = int(m.group(1) or 4) * 2, m.group(2) and int(m.group(2)) * 2
            whole = rrect(k * 4, k * 4, k, t)
            png(MEDIA / rel, k, [r[:k] for r in (rrect(k * 4, k * 2, k) if m.group(3) else whole[:k])])
            made.add(MEDIA / rel)
        elif rel.startswith("daylight/px/"):
            spec = parse_px(rel, skin.const)
            if spec is None:
                bad.append((rel, sorted(where)[:3]))
                continue
            (_w, bh, r, stroke), w, h = spec
            png(MEDIA / rel, w, rrect(w, h, h / 2 if r * 2 == bh else r * 2, stroke and stroke * 2))
            made.add(MEDIA / rel)
        elif rel.endswith("_2x.png") and rel[:-7] in SHAPES:
            w, h, r, stroke = SHAPES[rel[:-7]]
            png(MEDIA / rel, w * 2, rrect(w * 2, h * 2, r * 2, stroke and stroke * 2))
        if not (MEDIA / rel).exists():
            bad.append((rel, sorted(where)[:3]))
    unused = [p for p in (MEDIA / "daylight/px").glob("*.png") if p not in made]
    return len(made), unused, bad


def main() -> int:
    texts = {f.name: f.read_text() for f in sorted(XML.glob("*.xml"))}
    before, left = dict(texts), []
    consts = dict(re.findall(r'<constant name="(\w+)">(-?[\d.]+)</constant>', "".join(texts.values())))
    chips = x2_pills(texts, consts)
    images = buttons = 0
    for f in texts:
        s = texts[f]
        # the radio buttons' empty box: one whole picture
        s = re.sub(r'<(textureradiooff\w*) border="10"([^>]*)>common/rect_outline_1\.png<', r'<\1\2>daylight/radio_off.png<', s)
        s = size_includes(s, f)
        s, k = size_buttons(s, left, f)
        buttons += k
        if f == "Includes_Common.xml":
            s = focus_ring(s)
        if f == "DialogSubtitles.xml":       # in a list: the outline as pieces (a $VAR can't pick those)
            s = s.replace("$VAR[FocusFrameAlways]", "focus/outline_3_round.png")
        s, k = wrap_images(s, left)
        s = nib_bars(clear_bars(s))
        images += k
        texts[f] = s
    for name, names in (("Variables.xml", ("FocusFrameAlways", "ButtonOutline")), ("Includes_Daylight.xml", ("DL_PanelTex",))):
        for v in names:
            texts[name] = re.sub(rf'(<variable name="{v}">)(.*?)(</variable>)',
                                 lambda m: m.group(1) + re.sub(r"(?<!_2x)\.png", "_2x.png", m.group(2)) + m.group(3), texts[name], flags=re.S)
    fonts = x2_fonts(texts)
    for f, s in texts.items():
        ET.fromstring(s.encode())
        if s != before[f]:
            (XML / f).write_text(s)
    fixed_pictures()
    panels()
    made, unused, bad = draw(Skin())
    print(f"changed now: {images} shapes at 2x, {buttons} buttons sized, {chips} rows of text pills; {fonts} 2x fonts")
    print(f"{made} button sizes drawn, {len(unused)} look unused (kept)")
    for p in unused:
        print("  looks unused:", p.relative_to(MEDIA))
    for x in sorted(set(left)):
        print("  still 1x:", x)
    for rel, where in bad:
        print("  MISSING:", rel, where)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
