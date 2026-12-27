"""Majan's corner styles (Skin settings > Appearance > Corners): Square, Rounded and Smooth.

Smooth is a larger corner that eases out of the straight side instead of starting at once. Its pictures stand in
media/smooth/, under the names Rounded has: masks/poster_round8.png and smooth/masks/poster_round8.png, px/... and
smooth/px/.... In the XML: $EXP[IsRounded] is Rounded or Smooth, $EXP[IsSmooth] only Smooth.

Frames and outlines of any size are eight pieces ("c" a corner, "h" and "v" a side). A smooth corner takes more room, so a frame
has a size: Pic (around pictures), Ctl (buttons, boxes), Small (rows, swatches, a line of text). The tables are here; make_mj_4k.py
writes the variables and draws the pictures.
"""
from __future__ import annotations

import math

# variable: (piece, [(condition, texture)]). Kodi takes the first that holds
OFF, MEDIUM, LIGHT = "$EXP[FocusOutlineOff]", "$EXP[FocusOutlineMedium]", "$EXP[IsLight]"
SIZES = {"Pic": 44, "Ctl": 32, "Small": 22}


def _frame(piece: int) -> list[tuple[str | None, str]]:
    return [(f"{MEDIUM} + $EXP[IsSmooth]", f"smooth/px/outline_3_round_p{piece}"), (f"{MEDIUM} + $EXP[IsRounded]", f"px/outline_3_round_p{piece}"),
            (MEDIUM, f"px/outline_3_p{piece}"), ("$EXP[IsSmooth]", f"smooth/px/outline_2_round_p{piece}"),
            ("$EXP[IsRounded]", f"px/outline_2_round_p{piece}"), (None, f"px/outline_2_p{piece}")]


def _three(round_: str, square: str, piece: int) -> list[tuple[str | None, str]]:
    return [("$EXP[IsSmooth]", f"smooth/px/{round_}_p{piece}"), ("$EXP[IsRounded]", f"px/{round_}_p{piece}"), (None, f"px/{square}_p{piece}")]


PIECES = {f"FocusFrameAlways{k}": (n, _frame(n)) for k, n in SIZES.items()}
PIECES["FocusFramePic"] = (SIZES["Pic"], [(OFF, ""), (LIGHT, "")] + _frame(SIZES["Pic"]))
PIECES["FocusFrameAlwaysPic"][1].insert(0, (LIGHT, ""))         # pictures have the light instead
PIECES.update({f"ButtonOutline{k}": (n, _three("rect_outline_1_round8", "rect_outline_1", n)) for k, n in (("Pic", 34), ("Ctl", 24))})
PIECES.update({f"ButtonFill{k}": (n, _three("rect_round8", "rect_square", n)) for k, n in (("Ctl", 24), ("Small", 12))})

# The rule: shapes inside each other have one centre. A border `gap` outside a shape has the shape's radius + gap, and every radius
# and gap is a multiple of 4. All in skin units. Rounded: 8, so its frames are 12 at their inner edge (SHAPES in make_mj_4k.py).
GAP = 4                                             # from a shape to the focus frame's inner edge
EASE, SOFT = .5, .6                                 # smoothing: buttons, boxes, rows; pictures
# Smooth: (shape, piece) -> (radius, smoothing)
CORNER = {("rect_outline_1_round8", 34): (20, SOFT), ("rect_outline_1_round8", 24): (16, EASE), ("rect_round8", 24): (16, EASE), ("rect_round8", 12): (8, EASE)}
# Smooth's focus frames, by piece: the shape they go around. They are drawn as the parallel of its curve
AROUND = {44: (20, SOFT), 32: (16, EASE), 22: (8, EASE)}
# pictures drawn at one size. The outlines lie on a row's own edge: 16 at their inner edge ("pic": in a picture's place, with its corner)
SIZED = {"rect_round8": 16, "rect_outline_1_round8": 16, "rect_outline_1_pic": 20, "rect_round4": 12, "rect_outline_1_round4": 12, "outline_2_round": 18, "outline_3_round": 19}


def picture(w: int, h: int) -> int:
    """the radius of a picture (px/pic_<w>x<h>.png): 20 is what the frame around pictures fits; the large ones never have a frame"""
    side = min(w, h)
    return 8 if side <= 40 else 12 if side < 100 else 28 if side >= 400 and (w, h) != (768, 432) else 20


# ---- the curve
def outline(r: float, s: float) -> list[tuple[float, float]]:
    """the top left corner of a shape, from its top to its left side: points and the way inwards. s: how much of the radius more the
    curve takes on either side (0: a circle's quarter)"""
    p, rad = (1 + s) * r, math.pi / 180
    theta = 90 * (1 - s)
    arc = math.sin(theta / 2 * rad) * r * math.sqrt(2)
    alpha, beta = (90 - theta) / 2, 45 * s
    c = r * math.tan(alpha / 2 * rad) * math.cos(beta * rad)
    d = c * math.tan(beta * rad)
    b = (p - arc - c - d) / 3
    a = 2 * b
    half = []                                       # from the top (p, 0) leftwards, to the arc
    n = 400
    for i in range(n):
        t = i / n
        u = 1 - t
        x = -(3 * u * u * t * a + 3 * u * t * t * (a + b) + t ** 3 * (a + b + c)) + p
        half.append((x, t ** 3 * d))
    x0, y0 = p - (a + b + c), d                     # the arc: a circle of r around (r, r)
    a0, a1 = math.atan2(y0 - r, x0 - r), math.atan2(x0 - r, y0 - r)
    if a1 > a0:
        a1 -= 2 * math.pi
    middle = [(r + r * math.cos(a0 + (a1 - a0) * i / n), r + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)] if theta > .01 else [(x0, y0)]
    return half + middle + [(y, x) for x, y in reversed(half)]


def inset(points: list[tuple[float, float]], by: int) -> list[tuple[float, float]]:
    out = []
    for i, (x, y) in enumerate(points):
        (ax, ay), (bx, by_) = points[max(i - 1, 0)], points[min(i + 1, len(points) - 1)]
        dx, dy = bx - ax, by_ - ay
        k = math.hypot(dx, dy) or 1
        out.append((x + dy / k * by, y - dx / k * by))
    return out


def corner(n: int, points: list[tuple[float, float]], by: int = 0) -> list[list[float]]:
    """n x n: how much of each pixel lies inside, 0..1"""
    fine = 16
    pts = sorted(((y, x) for x, y in points))
    rows, i = [], 0
    for y in range(n):
        line = [0.0] * n
        for k in range(fine):
            at = y + (k + .5) / fine
            if at < by:
                continue
            while i < len(pts) and pts[i][0] < at:
                i += 1
            if i == 0:
                edge = pts[0][1]
            elif i == len(pts):
                edge = by
            else:
                (y0, x0), (y1, x1) = pts[i - 1], pts[i]
                edge = x0 + (x1 - x0) * (at - y0) / ((y1 - y0) or 1)
            for x in range(max(int(edge), 0), n):
                line[x] += min(1.0, x + 1 - edge) / fine
        rows.append(line)
    return rows


def rrect(w: int, h: int, r: int, s: float, stroke: int | None = None) -> list[bytes]:
    """alpha rows, pixels: like make_dl_4k's rrect, with the eased corner"""
    r = min(r, w / 2, h / 2)
    s = max(0, min(s, min(w, h) / 2 / r - 1))
    n = min(math.ceil((1 + s) * r), w // 2, h // 2)
    pts = outline(r, s)
    cover = corner(n, pts)
    if stroke:
        inner = corner(n, inset(pts, stroke), stroke)
        cover = [[max(a - b, 0) for a, b in zip(p, q)] for p, q in zip(cover, inner)]
    left = [bytes(min(255, round(v * 255)) for v in line) for line in cover]

    def side(k: int) -> bytes:
        return b"\xff" if stroke is None or k < stroke else b"\0"

    rows = [q + side(k) * (w - 2 * n) + q[::-1] for k, q in enumerate(left)]
    plain = b"\xff" * w if stroke is None else b"\xff" * stroke + bytes(w - 2 * stroke) + b"\xff" * stroke
    return rows + [plain] * (h - 2 * n) + rows[::-1]


def ring(n: int, r: int, s: float, gap: int, stroke: int, margin: int) -> list[bytes]:
    """the top left n x n of a frame `gap` outside a shape (radius r): both its edges run parallel to the shape's curve"""
    pts = outline(r, s)

    # `out` outside the shape; its straight sides at `at`
    def edge(out: int, at: int) -> list[list[float]]:
        return corner(n, [(x + at + out, y + at + out) for x, y in inset(pts, -out)], at)
    outer, inner = edge(gap + stroke, margin), edge(gap, margin + stroke)
    return [bytes(min(255, round(max(a - b, 0) * 255)) for a, b in zip(p, q)) for p, q in zip(outer, inner)]


def variables() -> str:
    """the frames' textures: _c, _h and _v of each"""
    out = ""
    for name, (_piece, values) in PIECES.items():
        for k in "chv":
            out += f'\t<variable name="{name}_{k}">\n'
            for cond, tex in values:
                out += "\t\t<value" + (f' condition="{cond}"' if cond else "") + f'>{tex + "_" + k + ".png" if tex else ""}</value>\n'
            out += "\t</variable>\n"
    return out
