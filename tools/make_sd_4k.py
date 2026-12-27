#!/usr/bin/env python3
"""Six Degrees Custom at 4K: sharper shapes on a 3840x2160 GUI.

The skin is laid out at 1920x1080 and Kodi draws it at 3840x2160, so a texture made at 1080 size is magnified 2x
(or more) and its curves go soft. Two fixes, both from the textures as they are (same shapes):

1. Fixed-size shapes (discs, rings, badges, connectors, masks, ...) - everything drawn without a border - are
   redrawn in place at 2-4x their pixels, as large as their largest use needs. Kodi scales a texture to its
   control, so the skin doesn't change. The geometric ones are drawn again exactly (supersampled): poster masks
   (rounded rectangles, radius measured from the original's corner area), discs and rings (radii measured on the
   middle row). Upscaling a 1080 curve keeps its pixel staircase, which re-sharpening brings back out (jagged
   corners), so only the drawn icons (connectors, compass, star, ...) are upscaled, at 4x, along the original's
   half-coverage contour (smooth curves, not its pixel steps); soft ones (shadows) only resampled. A line's end bar
   (tick_v*) is redrawn exactly. Always from the 1080 originals (git show ORIGINALS),
   so a re-run never works on a redrawn file.
2. Border (9-slice) textures on fixed-size controls (card rings, frames, panels): Kodi draws a border region at
   its texture pixels in skin units (bordersize doesn't change that), so it can't be sharper. Each size in use
   gets its own texture, drawn exactly at 2x from the shape in GEOM, and the control loses its border.
   Pills, chips and keys (auto / variable width) keep their border textures.
3. Rounded corners on every poster and backdrop, whatever the image: Kodi crops a diffuse mask together with an
   image drawn with aspectratio "scale", so a file a little off its slot's shape (TMDb's Anacondas poster is
   342 x 486, not 2:3) loses the mask's corners on the cropped sides. Every masked image in a 2:3 (poster) or
   16:9 (backdrop, tile) slot is drawn "stretch" instead: a few percent of squash on an odd file, never square
   corners. Square and round slots (cast photos, portraits in a square) keep "scale" - they need the crop.

4. The skin's add-on lists (every <content> from a $VAR): Kodi reloads a list without a sort order whenever
   playback starts, resumes or stops (guilib/listproviders/DirectoryProvider.cpp, OnEventPublished), so Home's
   lines reloaded - one more add-on Python - just as POV went on to the next episode, and with two running at
   once Kodi 22 RC lost the load (the line stayed "updating", and Home waits on it). sortby="playlist" keeps the
   add-on's own order (a stable sort on a count POV doesn't set) and leaves them alone; each list reloads when its
   path changes. And a list whose variable comes out empty loaded the root folder (android, bin, dev ...): each such
   variable ends in an empty folder (extras/empty) instead.
5. No flash on first focus: a focused layout's image showing the same picture as the unfocused layout loads in
   place, without a background load or fade (Kodi builds the focused layout only when an item first gets focus).
6. Arrow badges: one set of four (sd/badge_<dir>.png), drawn exactly, for every screen and size.
7. Text-width controls (width auto) with a rounded border texture: their block is laid out at 2x (sizes, fonts
   <name>_x2, textures <name>_x2.png) and shrunk by a 50% zoom - the same size, corners at 4K density.
8. A report of any rounded border texture still drawn at 1x: new UI should leave it empty.
9. Big rounded panels (a per-size texture over KIT_MIN_GPU of graphics memory) are drawn from a corner kit: four
   exact corners and plain rectangles - the same 4K shape in a few KB. Generated textures nothing uses are removed.

Run after the other generators (it rewrites their output's references):  python3 tools/make_sd_4k.py
Needs Pillow and numpy.
"""
from __future__ import annotations

import io
import math
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SKIN = ROOT / "skin.sixdegrees.custom"
XML = SKIN / "1080i"
MEDIA = SKIN / "media"
# border textures redrawn per size (variable-width ones - pills, chips, keys, rr12 badges - are left alone)
PER_SIZE = {"sd/frame_o4.png", "sd/ring_card.png", "sd/ring_card_fill.png", "sd/ring_focus.png", "sd/ringf_6.png",
            "sd/ringf_7.png", "sd/ringf_fill.png", "sd/rr20.png",
            # buttons and pills wherever their size is fixed (auto-width ones keep their border texture: see BORDERS)
            "sd/pill_40.png", "sd/pill_46.png", "sd/pill_48.png", "sd/pill_48_o3.png", "sd/pill_56.png",
            "sd/pill_56_o3.png", "sd/pill_64.png", "sd/pill_64_o3.png", "sd/pill_76_ring.png", "sd/pill_82_ring.png",
            "sd/rr12.png", "sd/rr12_o2.png", "sd/key.png", "sd/frame_o3.png"}
SOFT = ("shadow", "clear", "gradient", "scrim")
# the border textures' shapes, measured from the originals (outer corner radius, stroke; no stroke = filled):
# concentric, inner radius = outer - stroke
GEOM = {"sd/frame_o4.png": (11, 4), "sd/ring_card.png": (17, 5), "sd/ring_card_fill.png": (17, None),
        "sd/ring_focus.png": (21, 6), "sd/ringf_6.png": (19, 6), "sd/ringf_7.png": (19, 7),
        "sd/ringf_fill.png": (19, None), "sd/rr20.png": (20, None),
        # drawn only per size (no 1080 original): the station page's focused synopsis card
        "sd/card_fill.png": (16, None), "sd/card_o3.png": (16, 3),
        # Home's collection tiles (tools/make_sd_hub.py): a 12 px corner, the focus frame 4 px out and 4 px thick
        "sd/tile_fill.png": (12, None), "sd/tile_o4.png": (20, 4),
        # and their corner caps: the ground outside the 12 px corners, drawn over a cover of another shape
        "sd/tile_caps.png": (12, "caps"),
        # Continue Watching's pills (tools/make_sd_hub.py): 32 high, fully round ends
        "sd/cwpill.png": (16, None),
        # pills ("pill": the radius is half the height of each size) - filled, 3 px outline, 4 px focus ring
        "sd/pill_40.png": ("pill", None), "sd/pill_46.png": ("pill", None), "sd/pill_48.png": ("pill", None),
        "sd/pill_56.png": ("pill", None), "sd/pill_64.png": ("pill", None), "sd/pill_48_o3.png": ("pill", 3),
        "sd/pill_56_o3.png": ("pill", 3), "sd/pill_64_o3.png": ("pill", 3), "sd/pill_76_ring.png": ("pill", 4),
        "sd/pill_82_ring.png": ("pill", 4),
        # small rounded boxes: badges, keys, the poster frame
        "sd/rr12.png": (12, None), "sd/rr12_o2.png": (12, 2), "sd/key.png": (9, 2), "sd/frame_o3.png": (10, 3),
        # the route's station chip (tools/make_sd_route.py): its focus outline
        "sd/chip_outline.png": ("pill", 3)}
# round marks drawn inside a chip's left cap, in the originals' pixels: (centre x, centre y, outer radius, inner radius)
DISCS = {"sd/chip_ring.png": (18, 18, 13, 6.5), "sd/chip_dot.png": (18, 18, 6, 0)}
# the arrow badges (a disc with a triangle knocked out), one set for every size: sd/badge_<dir>.png
BADGE_PX = 160
SS = 8   # supersampling
ORIGINALS = "c50175f"   # the last commit with the 1080 textures
HIRES = {"sd/box_46x34_fill.png", "sd/box_46x34_o3.png",   # made at 2x already (make_sd_home.py's boxes)
         "sd/chevron_left.png", "sd/chevron_right.png",   # Passe-partout's page chevrons (240 px for 120)
         "sd/badge_up.png", "sd/badge_down.png", "sd/badge_left.png", "sd/badge_right.png",   # drawn by badges()
         "sd/tab_line.png",   # the grid's tab underline: a 4 px border on a 48 px button (border pixels = skin units)
         # the series page's own (tools/make_sd_series.py): fades, the cast's ring and photo mask; the state pill's tick
         "sd/series_fade_h.png", "sd/series_fade_v.png", "sd/ring_cast.png", "sd/mask_face.png", "sd/check_glyph.png"}


def original(rel: str) -> Image.Image:
    """the 1080 original (as committed before the 4K redraw, so a re-run never works on a redrawn file)"""
    try:
        data = subprocess.run(["git", "show", f"{ORIGINALS}:skin.sixdegrees.custom/media/{rel}"], cwd=ROOT,
                              capture_output=True, check=True).stdout
        return Image.open(io.BytesIO(data)).convert("RGBA")
    except subprocess.CalledProcessError:
        return Image.open(MEDIA / rel).convert("RGBA")


def upscale(im: Image.Image, k: int, soft: bool = False) -> Image.Image:
    """k x the pixels: colour resampled premultiplied (no dark fringes), alpha re-sharpened at the edges"""
    import numpy as np
    w, h = im.size
    src = np.asarray(im, dtype=np.float32) / 255.0
    a = src[..., 3:4]
    prem = Image.fromarray((src[..., :3] * a * 255).round().astype(np.uint8)).resize((w * k, h * k), Image.LANCZOS)
    alin = im.split()[3].resize((w * k, h * k), Image.LANCZOS)
    P = np.asarray(prem, dtype=np.float32)
    A = np.asarray(alin, dtype=np.float32)[..., None]
    rgb = np.where(A > 0.5, np.clip(P * 255.0 / np.maximum(A, 1e-3), 0, 255), 0)
    if soft:
        alpha = A[..., 0]
    else:
        # the edge follows the original's half-coverage contour, not its pixel steps: stretched 4x further, smoothed
        # by half a source pixel, cut at 50 %, then brought back down (antialiased) - curves come out smooth
        from PIL import ImageFilter
        S = 4
        big = im.split()[3].resize((w * k * S, h * k * S), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.5 * k * S))
        cut = np.clip((np.asarray(big, dtype=np.float32) - 127.5) * 6 + 127.5, 0, 255).astype(np.uint8)
        alpha = np.asarray(Image.fromarray(cut).resize((w * k, h * k), Image.BOX), dtype=np.float32)
    out = np.dstack([rgb, alpha]).round().astype(np.uint8)
    return Image.fromarray(out)


def rrect(w: int, h: int, r: float, stroke: int | str | None = None, k: int = 2) -> Image.Image:
    """a rounded rectangle (or its outline, concentric) w x h skin units at k pixels per unit"""
    from PIL import ImageDraw
    W, H, R = w * k * SS, h * k * SS, r * k * SS
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, W - 1, H - 1], R, fill=255)
    if stroke == "caps":                      # the inverse: only what lies outside the rounded corners
        from PIL import ImageChops
        im = ImageChops.invert(im)
    elif stroke:
        t = stroke * k * SS
        d.rounded_rectangle([t, t, W - 1 - t, H - 1 - t], max(R - t, 0), fill=0)
    a = im.resize((w * k, h * k), Image.BOX)
    return Image.merge("RGBA", (Image.new("L", a.size, 255),) * 3 + (a,))


def circle(size: tuple[int, int], outer: int, inner: float, cx: int, cy: int, k: int) -> Image.Image:
    """a disc (inner 0) or ring: radii and centre in the original's pixels, drawn at k x"""
    from PIL import ImageDraw
    W, H = size[0] * k * SS, size[1] * k * SS
    im = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(im)
    f = k * SS
    d.ellipse([(cx - outer) * f, (cy - outer) * f, (cx + outer) * f - 1, (cy + outer) * f - 1], fill=255)
    if inner > 0:
        d.ellipse([(cx - inner) * f, (cy - inner) * f, (cx + inner) * f - 1, (cy + inner) * f - 1], fill=0)
    a = im.resize((size[0] * k, size[1] * k), Image.BOX)
    return Image.merge("RGBA", (Image.new("L", a.size, 255),) * 3 + (a,))


def crossings(row: Sequence[float]) -> list[float]:
    """sub-pixel positions where a row's alpha crosses half (pixel centres at x + 0.5)"""
    out = []
    for x in range(len(row) - 1):
        a, b = row[x], row[x + 1]
        if (a - 0.5) * (b - 0.5) < 0:
            out.append(x + 0.5 + (0.5 - a) / (b - a))
    return out


def redraw(rel: str, im: Image.Image, k: int) -> Image.Image | None:
    """the geometric textures drawn again exactly; None for anything else"""
    import numpy as np
    name = rel.split("/")[-1]
    A = np.asarray(im)[..., 3].astype(float) / 255
    h, w = A.shape
    if re.match(r"mask_\d+x\d+\.png$", name):
        q = min(w, h) // 3
        r = math.sqrt((1 - A[:q, :q]).sum() / (1 - math.pi / 4))
        return rrect(w, h, round(r), None, k)
    if re.match(r"tick_v\d+\.png$", name):          # a line's end: a bar with fully round ends
        return rrect(w, h, w / 2, None, k)
    if re.match(r"(disc|ring)_\d+(_\d+)?\.png$", name):
        xs = crossings(A[h // 2]); ys = crossings(A[:, w // 2])
        cx, cy = (xs[0] + xs[-1]) / 2, (ys[0] + ys[-1]) / 2
        outer = (xs[-1] - xs[0]) / 2
        inner = (xs[-2] - xs[1]) / 2 if len(xs) >= 4 else 0
        return circle((w, h), outer, inner, cx, cy, k)
    return None


CONTROL = re.compile(r'<control type="(?:image|button|radiobutton|togglebutton|progress)"(?:(?!</control>).)*?</control>', re.S)
TEX = re.compile(r'<(texture\w*)([^>]*)>([^<$]*\.png)</\1>')


_CONSTS = {}


def num(c: str, tag: str) -> int | None:
    """a control's width / height in skin units: a number, or a skin constant (<constant>, any file)"""
    if not _CONSTS:
        _CONSTS.update({k: int(v) for k, v in re.findall(r'<constant name="(\w+)">(\d+)</constant>',
                                                           "".join(f.read_text() for f in XML.glob("*.xml")))} or {"": 0})
    m = re.search(rf'<{tag}>(\w+)</{tag}>', c)
    if not m:
        return None
    v = m.group(1)
    return int(v) if v.isdigit() else _CONSTS.get(v)


IMAGE = re.compile(r'<control type="image"(?:(?!</control>).)*?</control>', re.S)
SHAPES = (1.5, 0.5625)      # slot height / width: posters 2:3, backdrops and tiles 16:9


def stretch_masked(texts: dict[Path, str]) -> None:
    """3. masked images in poster / backdrop slots: "stretch", not "scale" (see the docstring)"""
    changed = 0
    for f, s in texts.items():
        def fix(cm: re.Match[str]) -> str:
            nonlocal changed
            c = cm.group(0)
            w, h = num(c, "width"), num(c, "height")
            if not (w and h) or not re.search(r'<texture[^>]*\sdiffuse="', c):
                return c
            if not any(abs(h / w - r) / r < 0.03 for r in SHAPES):
                return c
            new = re.sub(r"(<aspectratio[^>]*>)scale(</aspectratio>)", r"\1stretch\2", c)
            changed += new != c
            return new
        new = IMAGE.sub(fix, s)
        if new != s:
            texts[f] = new
            f.write_text(new)
    print(f"masked posters / backdrops drawn stretch: {changed}")


EMPTY = "special://skin/extras/empty/"


def lists_box_wide(texts: dict[Path, str]) -> None:
    """4. the add-on lists: no reload on play / stop, and an empty folder for an empty source (see the docstring)"""
    names, sorted_n = set(), 0
    for f, s in texts.items():
        def sort(m: re.Match[str]) -> str:
            nonlocal sorted_n
            attrs, val = m.group(1), m.group(2)
            if "$VAR[" not in val:
                return m.group(0)
            names.update(re.findall(r"\$VAR\[(\w+)\]", val))
            if "sortby=" in attrs:
                return m.group(0)
            sorted_n += 1
            return f'<content{attrs} sortby="playlist">{val}</content>'
        new = re.sub(r"<content([^>]*)>([^<]+)</content>", sort, s)
        if new != s:
            texts[f] = new
            f.write_text(new)
    fallback_n = 0
    for f, s in texts.items():
        def fallback(m: re.Match[str]) -> str:
            nonlocal fallback_n
            name, body = m.group(1), m.group(2)
            if name not in names:
                return m.group(0)
            body2 = re.sub(r"<value>\s*</value>", f"<value>{EMPTY}</value>", body)
            if not re.search(r"<value>(?!\s*</value>)", body2):
                body2 = body2.rstrip() + f"\n\t\t<value>{EMPTY}</value>\n\t"
                if "\n" not in body:
                    body2 = body2.replace("\n\t\t", "").replace("\n\t", "")
            if body2 != body:
                fallback_n += 1
            return f'<variable name="{name}">{body2}</variable>'
        new = re.sub(r'<variable name="(\w+)">(.*?)</variable>', fallback, s, flags=re.S)
        if new != s:
            texts[f] = new
            f.write_text(new)
    print(f"add-on lists: {sorted_n} sorted by playlist order, {fallback_n} sources given an empty-folder fallback")


def badge(direction: str, px: int = BADGE_PX) -> Image.Image:
    """an arrow badge: a disc with a triangle knocked out (pointing up / down / left / right), its centroid on the
    disc's centre - the 1080 originals' proportions (34 px: triangle 13 wide, 10 deep), drawn exactly"""
    from PIL import ImageDraw
    S = px * SS
    im = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, S - 1, S - 1], fill=255)
    w, depth, c = S * 13 / 34, S * 10 / 34, S / 2
    # pointing up: apex above the centre by 2/3 of the depth, base below by 1/3
    pts = [(c, c - depth * 2 / 3), (c - w / 2, c + depth / 3), (c + w / 2, c + depth / 3)]
    turn = {"up": lambda x, y: (x, y), "down": lambda x, y: (x, 2 * c - y),
            "left": lambda x, y: (y, x), "right": lambda x, y: (2 * c - y, x)}[direction]
    d.polygon([turn(x, y) for x, y in pts], fill=0)
    a = im.resize((px, px), Image.BOX)
    return Image.merge("RGBA", (Image.new("L", a.size, 255),) * 3 + (a,))


def badges(texts: dict[Path, str]) -> None:
    """6. the arrow badges: every screen uses the one set (sd/badge_<dir>.png, drawn exactly at BADGE_PX)"""
    n = 0
    for f, s in texts.items():
        new = re.sub(r"sd/badge_\d+_(up|down|left|right)\.png", r"sd/badge_\1.png", s)
        if new != s:
            n += len(re.findall(r"sd/badge_\d+_(?:up|down|left|right)\.png", s))
            texts[f] = new
            f.write_text(new)
    for d in ("up", "down", "left", "right"):
        badge(d).save(MEDIA / f"sd/badge_{d}.png")
    print(f"arrow badges: one set of four, {n} uses pointed at it")


def focus_instant(texts: dict[Path, str]) -> None:
    """5. no flash on first focus: Kodi builds an item's focused layout only when the item first gets focus, and an
    image there with background="true" (and a fade) shows the empty slot for a moment while it loads, though the
    unfocused layout already has that same picture in memory. Such images (same texture as one in the list's
    itemlayout) load in place, with no fade; images the itemlayout doesn't show keep their background load."""
    pair = re.compile(r'(<itemlayout[^>]*>)(.*?)(</itemlayout>\s*<focusedlayout[^>]*>)(.*?)(</focusedlayout>)', re.S)
    tex = re.compile(r'<texture([^>]*)>([^<]+)</texture>')
    img = re.compile(r'<control type="image">(?:(?!</control>).)*?</control>', re.S)
    changed = 0
    for f, s in texts.items():
        def fix_pair(m: re.Match[str]) -> str:
            nonlocal changed
            shown = {t.group(2).strip() for t in tex.finditer(m.group(2))}

            def fix_img(c: re.Match[str]) -> str:
                nonlocal changed
                c = c.group(0)
                t = tex.search(c)
                if not t or 'background="true"' not in t.group(1) or t.group(2).strip() not in shown:
                    return c
                changed += 1
                attrs = t.group(1).replace(' background="true"', "")
                c = c.replace(t.group(0), f"<texture{attrs}>{t.group(2)}</texture>")
                return re.sub(r'<fadetime>\d+</fadetime>', '<fadetime>0</fadetime>', c)
            return m.group(1) + m.group(2) + m.group(3) + img.sub(fix_img, m.group(4)) + m.group(5)
        new = pair.sub(fix_pair, s)
        if new != s:
            texts[f] = new
            f.write_text(new)
    print(f"focused images loaded in place (no first-focus flash): {changed}")

# ---- 7. text-width controls: drawn at twice the size, shown at half ------------------------------------------------
# A control whose width follows its text (width "auto") can't have a texture made for its size, and Kodi draws a
# border texture's corners at one texel per skin unit - half what the 4K screen shows. So the block it sits in (its
# grouplist, or the control alone) is laid out at 2x - sizes, gaps, text offsets, fonts (<name>_x2) and border
# textures (<name>_x2.png, drawn at 2x, border doubled) - and shrunk by a 50% zoom about its own corner: the same
# size on screen, every corner at two texels per unit. Marked <!-- 4k:x2 --> so a run never doubles it twice.
X2_MARK = "<!-- 4k:x2 -->"
X2_TAGS = ("left", "top", "width", "height", "textoffsetx", "textoffsety", "itemgap")


def ROUNDED(rel: str) -> bool:
    return (rel in GEOM and not rel.startswith(("sd/tile_", "sd/card_", "sd/cwpill"))) or rel in DISCS


def _constants() -> dict[str, int]:
    out = {}
    for m in re.finditer(r'<constant name="(\w+)">(-?\d+)</constant>', (XML / "Constants.xml").read_text()):
        out[m.group(1)] = int(m.group(2))
    return out


def _controls(s: str) -> list[list[int | str | None]]:
    """every <control> span in s (comments masked): [start, end, type, parent index]"""
    masked = re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), s, flags=re.S)
    out, stack = [], []
    for m in re.finditer(r'<control\b[^>]*?(/?)>|</control>', masked):
        if m.group(0).startswith("</"):
            if stack:
                i = stack.pop()
                out[i][1] = m.end()
        else:
            t = re.search(r'type="(\w+)"', m.group(0))
            out.append([m.start(), None, t.group(1) if t else "", stack[-1] if stack else None])
            if m.group(1) == "/":
                out[-1][1] = m.end()
            else:
                stack.append(len(out) - 1)
    return [c for c in out if c[1]]


def _x2_block(block: str, consts: dict[str, int], fonts_needed: set[str], tex_needed: set[str]) -> str:
    """the block's numbers, fonts and border textures at 2x, and its 50% zoom"""
    def num(v: str) -> float | None:
        v = v.strip()
        if re.fullmatch(r"-?\d+(\.\d+)?", v):
            return float(v)
        return consts.get(v)

    def dbl(m: re.Match[str]) -> str:
        tag, attrs, val = m.group(1), m.group(2), m.group(3)
        attrs = re.sub(r'max="(\d+)"', lambda a: f'max="{int(a.group(1)) * 2}"', attrs)
        n = num(val)
        if n is None:
            return f"<{tag}{attrs}>{val}</{tag}>"
        n = n * 2
        return f"<{tag}{attrs}>{int(n) if n == int(n) else n}</{tag}>"
    block = re.sub(r"<(%s)([^>]*)>([^<]*)</\1>" % "|".join(X2_TAGS), dbl, block)

    def font(m: re.Match[str]) -> str:
        fonts_needed.add(m.group(1))
        return f"<font>{m.group(1)}_x2</font>"
    block = re.sub(r"<font>(\w+)</font>", font, block)

    def tex(m: re.Match[str]) -> str:
        tag, attrs, rel = m.group(1), m.group(2), m.group(3).strip()
        b = re.search(r'border="([^"]*)"', attrs)
        if not b or rel.endswith("_x2.png"):
            return m.group(0)
        tex_needed.add(rel)
        border = ",".join(str(int(float(x)) * 2) for x in b.group(1).split(","))
        attrs = attrs.replace(b.group(0), f'border="{border}"')
        return f"<{tag}{attrs}>{rel[:-4]}_x2.png</{tag}>"
    return re.sub(r"<(texture\w*)([^>]*)>([^<$]*\.png)</\1>", tex, block)


def _draws_text_width(control: str, kind: str) -> bool | None:
    """a control that draws a rounded border texture as wide as its text (a group or grouplist only holds them)"""
    return (kind in ("button", "togglebutton", "radiobutton", "image")
            and re.search(r"<width[^>]*>auto</width>", control)
            and any(ROUNDED(t) for t in re.findall(r'border="[^"]*"[^>]*>([^<$]*\.png)<', control)))


def _in_x2_block(s: str, controls: list[list[int | str | None]], n: int) -> bool:
    while n is not None:
        start, _end, _kind, parent = controls[n]
        if s.startswith(X2_MARK, s.index(">", start) + 1):
            return True
        n = parent
    return False


def _own_and_children(block: str) -> tuple[str, str]:
    """a control's text split at its first child: (its own tags, the rest)"""
    child = block.find("<control", block.index(">"))
    return (block[:child], block[child:]) if child > 0 else (block, "")


def _x2_targets(s: str) -> list[tuple[int, int]]:
    """where the blocks to draw at 2x stand: (start, end), the last first"""
    controls, targets = _controls(s), set()
    for n, (start, end, kind, parent) in enumerate(controls):
        if not _draws_text_width(s[start:end], kind):
            continue
        target = parent if parent is not None and controls[parent][2] == "grouplist" else n
        if _in_x2_block(s, controls, target):
            continue
        # the shrink needs the block's own corner; one placed only by its parent is left (and reported)
        own, _children = _own_and_children(s[controls[target][0]:controls[target][1]])
        if re.search(r"<left>", own) and re.search(r"<top>", own):
            targets.add(tuple(controls[target][:2]))
    # the outermost only, no nesting twice
    outermost = {(a, b) for a, b in targets if not any(c < a and b <= d for c, d in targets)}
    return sorted(outermost, reverse=True)


def _shrunk_from_x2(block: str, consts: dict[str, int], fonts_needed: set[str], tex_needed: set[str]) -> str:
    """the block keeps its own place (the zoom's centre); its size and everything inside it double"""
    own, children = _own_and_children(block)
    opening = own[:own.index(">") + 1]
    own = own[len(opening):]
    places, centre = {}, []
    for side in ("left", "top"):
        m = re.search(rf"<{side}>([^<]*)</{side}>", own)
        centre.append(consts.get(m.group(1), m.group(1)))
        places[side] = m.group(0)
    own = re.sub(r"<(left|top)>([^<]*)</\1>", r"@@\1@@", own)
    own = _x2_block(own, consts, fonts_needed, tex_needed)
    for side, tag in places.items():
        own = own.replace(f"@@{side}@@", tag)
    zoom = (f'{X2_MARK}<animation effect="zoom" start="50" end="50" center="{centre[0]},{centre[1]}" time="0" '
            f'condition="true">Conditional</animation>')
    return opening + zoom + own + _x2_block(children, consts, fonts_needed, tex_needed)


def x2_text_width(texts: dict[Path, str]) -> None:
    """7. see above: every block holding a text-width control with a rounded border texture"""
    consts, fonts_needed, tex_needed, blocks = _constants(), set(), set(), 0
    for f, s in texts.items():
        for start, end in _x2_targets(s):
            s = s[:start] + _shrunk_from_x2(s[start:end], consts, fonts_needed, tex_needed) + s[end:]
            blocks += 1
        if s != texts[f]:
            texts[f] = s
            f.write_text(s)
    # every font and texture any x2 block uses (this run's and earlier runs')
    for s in texts.values():
        fonts_needed.update(re.findall(r"<font>(\w+)_x2</font>", s))
        tex_needed.update(m + ".png" for m in re.findall(r"(sd/[a-z0-9_]+)_x2\.png", s))
    _x2_fonts(fonts_needed)
    for rel in tex_needed:
        _x2_texture(rel)
    print(f"text-width blocks drawn at 2x and shrunk: {blocks} new; {len(tex_needed)} 2x textures, {len(fonts_needed)} 2x fonts")


def _x2_fonts(names: set[str]) -> None:
    p = XML / "Font.xml"
    s = p.read_text()
    # a 2x font no block uses any more goes (its 1x font stays: the next 2x block may need it again)
    for old in set(re.findall(r"<name>(\w+)_x2</name>", s)) - set(names):
        s = re.sub(r"[ \t]*<font><name>%s_x2</name>.*?</font>\n" % old, "", s)
    for name in sorted(names):
        def add(m: re.Match[str]) -> str:
            line = m.group(0)
            if f"<name>{name}_x2</name>" in s:
                return line
            size = int(re.search(r"<size>(\d+)</size>", line).group(1))
            x2 = line.replace(f"<name>{name}</name>", f"<name>{name}_x2</name>").replace(f"<size>{size}</size>", f"<size>{size * 2}</size>")
            return line + "\n" + x2
        s = re.sub(r"[ \t]*<font><name>%s</name>.*?</font>" % re.escape(name), add, s)
    p.write_text(s)


def _x2_texture(rel: str) -> None:
    """rel at 2x: an exact redraw for the known shapes (GEOM), else resampled"""
    out = MEDIA / (rel[:-4] + "_x2.png")
    im = original(rel)
    W, H = im.size
    if rel in DISCS:
        cx, cy, outer, inner = DISCS[rel]
        circle((W, H), outer, inner, cx, cy, 2).save(out)
    elif rel in GEOM:
        r, stroke = GEOM[rel]
        r = H if r == "pill" else r * 2
        rrect(W * 2, H * 2, r, stroke * 2 if isinstance(stroke, int) else stroke, 1).save(out)
    else:
        im.resize((W * 2, H * 2), Image.LANCZOS).save(out)


def soft_report(texts: dict[Path, str]) -> None:
    """8. what's left soft: a rounded border texture still drawn at one texel per unit (fix it: a fixed size, or
    inside a 2x block)"""
    left = []
    for f, s in texts.items():
        for m in CONTROL.finditer(s):
            c = m.group(0)
            for t in TEX.finditer(c):
                rel = t.group(3).strip()
                if 'border="' in t.group(2) and ROUNDED(rel) and not rel.endswith("_x2.png"):
                    left.append(f"{f.name}: {rel}")
    if left:
        from collections import Counter
        print("soft shapes left (rounded border textures at 1x):")
        for k, v in sorted(Counter(left).items()):
            print(f"  {v} x {k}")
    else:
        print("soft shapes left: none")


# ---- 9. big rounded panels from a corner kit ------------------------------------------------------------------------
# A per-size texture is exact but holds every pixel of the panel: a 1280 x 800 card is a 2560 x 1600 texture (16 MB of
# graphics memory). An image control drawing a big one becomes a group of pieces instead: four exact corners (one tiny
# texture per radius and kind, mirrored with flipx / flipy) and plain stretched rectangles for the rest - the same
# shape at the same 4K sharpness, a few KB. Pieces never overlap, so a see-through colour blends as one panel.
KIT_MARK = "<!-- 4k:kit -->"
KIT_MIN_GPU = 1_000_000          # per-size textures heavier than this (bytes of graphics memory) are drawn as a kit
WHITE = "common/white.png"


def _kit_name(r: float, stroke: int | str | None) -> str:
    rr = (f"{r:g}").replace(".", "p")
    kind = "fill" if stroke is None else ("caps" if stroke == "caps" else f"s{stroke:g}".replace(".", "p"))
    return f"sd/kit_r{rr}_{kind}_2x.png"


def _kit_texture(r: float, stroke: int | str | None) -> Image.Image:
    """the top-left corner piece: r x r skin units at 2x, the shape's curve centred on its bottom-right corner"""
    side = math.ceil(2 * r) + 2
    full = rrect(side, side, r, stroke, 2)
    n = round(r * 2)
    return full.crop((0, 0, n, n))


def _kit_group(c: str, w: int, h: int, r: float, stroke: int | None) -> str:
    """the image control c (w x h, a rounded rect of radius r) as a group of pieces"""
    tex = re.search(r'<texture([^>]*)>[^<]*</texture>', c)
    attrs = re.sub(r'\s(border|flipx|flipy)="[^"]*"', "", tex.group(1))
    inner = c[c.index(">") + 1:c.rindex("</control>")]
    keep = re.sub(r'<(left|top|width|height|aspectratio|fadetime)>[^<]*</\1>', "", inner)
    keep = keep.replace(tex.group(0), "")
    pos = "".join(re.findall(r'<(?:left|top)>[^<]*</(?:left|top)>', inner))
    corner = _kit_name(r, stroke)
    pieces = []

    def img(x: float, y: float, pw: float, ph: float, t: str, fx: bool = False, fy: bool = False) -> None:
        if pw <= 0 or ph <= 0:
            return
        flips = (' flipx="true"' if fx else "") + (' flipy="true"' if fy else "")
        pieces.append(f'<control type="image"><left>{x:g}</left><top>{y:g}</top><width>{pw:g}</width><height>{ph:g}</height>'
                      f'<texture{attrs}{flips}>{t}</texture></control>')
    for x, y, fx, fy in ((0, 0, False, False), (w - r, 0, True, False), (0, h - r, False, True), (w - r, h - r, True, True)):
        img(x, y, r, r, corner, fx, fy)
    if stroke is None:
        img(r, 0, w - 2 * r, h, WHITE)
        img(0, r, r, h - 2 * r, WHITE)
        img(w - r, r, r, h - 2 * r, WHITE)
    elif stroke != "caps":
        img(r, 0, w - 2 * r, stroke, WHITE)
        img(r, h - stroke, w - 2 * r, stroke, WHITE)
        img(0, r, stroke, h - 2 * r, WHITE)
        img(w - stroke, r, stroke, h - 2 * r, WHITE)
    return (f'<control type="group">{KIT_MARK}{pos}<width>{w:g}</width><height>{h:g}</height>{keep.strip()}'
            + "".join(pieces) + "</control>")


def corner_kits(files: list[Path]) -> None:
    """9. see above"""
    made, n = set(), 0
    for f in files:
        s = f.read_text()

        def fix(m: re.Match[str]) -> str:
            nonlocal n
            c = m.group(0)
            t = re.search(r'<texture[^>]*>(sd/([a-z_0-9]+)_(\d+)x(\d+)_2x\.png)</texture>', c)
            if not t or re.search(r'\sdiffuse="', c) or re.search(r"<(right|bottom)>", c):
                return c
            base, w, h = f"sd/{t.group(2)}.png", int(t.group(3)), int(t.group(4))
            if base not in GEOM or w * h * 16 <= KIT_MIN_GPU or num(c, "width") != w or num(c, "height") != h:
                return c
            r, stroke = GEOM[base]
            if r == "pill":
                r = min(w, h) / 2
            made.add((r, stroke))
            n += 1
            return _kit_group(c, w, h, r, stroke)
        new = IMAGE.sub(fix, s)
        if new != s:
            f.write_text(new)
    # the corner pieces any kit uses (this run's and earlier runs')
    for f in files:
        for m in re.finditer(r'sd/kit_r(\d+(?:p5)?)_(fill|caps|s\d+)_2x\.png', f.read_text()):
            r = float(m.group(1).replace("p", "."))
            k = m.group(2)
            made.add((r, None if k == "fill" else ("caps" if k == "caps" else int(k[1:]))))
    for r, stroke in made:
        _kit_texture(r, stroke).save(MEDIA / _kit_name(r, stroke))
    print(f"big panels drawn from corner kits: {n} new; {len(made)} corner pieces")


def list_unused(files: list[Path]) -> None:
    """per-size and 2x textures nothing seems to point at any more: only listed, never deleted here"""
    text = "".join(f.read_text() for f in files)
    for p in (MEDIA / "sd").glob("*.png"):
        if re.search(r"_\d+x\d+_2x\.png$|^kit_r", p.name) and f"sd/{p.name}" not in text:
            print("  looks unused:", p.relative_to(MEDIA))


def fixed_uses(texts: dict[Path, str]) -> tuple[dict[str, list[tuple[int, int]]], set[str]]:
    """({texture: the fixed sizes it is drawn at (texture or diffuse)}, the ones ever drawn with a border)"""
    draws, bordered = {}, set()
    for control in (c for s in texts.values() for c in CONTROL.findall(s)):
        w, h = num(control, "width"), num(control, "height")
        for m in TEX.finditer(control):
            attrs, rel = m.group(2), m.group(3).strip()
            if rel.startswith("sd/") and 'border="' in attrs:
                bordered.add(rel)
            if not (w and h):
                continue
            for name in [rel] + re.findall(r'\sdiffuse="([^"$]*\.png)"', attrs):
                if name.startswith("sd/"):
                    draws.setdefault(name, []).append((w, h))
    return draws, bordered


def redraw_in_place(texts: dict[Path, str]) -> None:
    """1. the textures drawn whole (no border), at the pixels their largest use needs"""
    draws, bordered = fixed_uses(texts)
    done = 0
    for rel, sizes in sorted(draws.items()):
        if rel in bordered or rel.endswith("_2x.png") or rel in HIRES or not (MEDIA / rel).exists():
            continue
        im = original(rel)
        W, H = im.size
        if im.getextrema()[3][1] == 0:
            continue   # fully transparent: only its size matters (a slider bar sets the nib's scale) - keep it
        need = max(max(w / W, h / H) for w, h in sizes)        # skin units per texture pixel, at most
        k = max(2, min(4, math.ceil(2 * need - 1e-6)))           # 2 screen pixels per skin unit
        soft = any(x in rel for x in SOFT)
        # drawn icons (curves, connectors, stars) at 4x: Kodi brings them down, smoother than drawing them up
        out = redraw(rel, im, k) or upscale(im, k if soft else 4, soft=soft)
        out.save(MEDIA / rel)
        done += 1
    print(f"redrawn in place: {done} textures")


def point_at_sizes(texts: dict[Path, str]) -> set[str]:
    """2. border textures on fixed-size controls -> one texture per size; returns their names"""
    made = set()

    def point(cm: re.Match[str]) -> str:
        control = cm.group(0)
        w, h = num(control, "width"), num(control, "height")
        if not (w and h):
            return control

        def texture(m: re.Match[str]) -> str:
            tag, attrs, rel = m.group(1), m.group(2), m.group(3).strip()
            border = re.search(r'\sborder="([^"]*)"', attrs)
            if rel not in PER_SIZE or not border:
                return m.group(0)
            out = rel.replace(".png", f"_{w}x{h}_2x.png")
            made.add(out)
            return f'<{tag}{attrs.replace(border.group(0), "")}>{out}</{tag}>'
        return TEX.sub(texture, control)

    for f, s in texts.items():
        new = CONTROL.sub(point, s)
        if new != s:
            f.write_text(new)
            print("pointed", f.name, "at per-size textures")
    return made


def draw_sizes(files: list[Path], made: set[str]) -> None:
    """every per-size texture the skin uses (this run's, made, and earlier runs'), drawn exactly"""
    for s in (f.read_text() for f in files):
        for m in re.finditer(r'(sd/[a-z_0-9]+)_(\d+)x(\d+)_2x\.png', s):
            if m.group(1) + ".png" in GEOM:
                made.add(m.group(0))
    for out in sorted(made):
        m = re.match(r'(sd/[a-z_0-9]+)_(\d+)x(\d+)_2x\.png', out)
        r, stroke = GEOM[m.group(1) + ".png"]
        w, h = int(m.group(2)), int(m.group(3))
        if r == "pill":
            r = min(w, h) / 2
        rrect(w, h, r, stroke, 2).save(MEDIA / out)
    print(f"per-size textures: {len(made)}")


def main() -> None:
    files = sorted(XML.glob("*.xml"))
    texts = {f: f.read_text() for f in files}
    stretch_masked(texts)
    lists_box_wide(texts)
    focus_instant(texts)
    badges(texts)
    x2_text_width(texts)
    redraw_in_place(texts)
    made = point_at_sizes(texts)
    corner_kits(files)
    draw_sizes(files, made)
    list_unused(files)
    soft_report({f: f.read_text() for f in files})


if __name__ == "__main__":
    main()
