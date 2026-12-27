#!/usr/bin/env python3
"""Majan Custom at 4K: crisp lines and corners on a 3840x2160 GUI (skin.majan.custom).

Kodi draws a border (9-slice) texture at one texel per skin unit, half a 4K screen's density. Majan's frames, outlines
and rounded corners (a setting) were all drawn that way. Here:

1. Images with such a texture become a group of pieces in the same place: four corners and four edges cut from the shape
   drawn at 2x (media/px/<shape>_c / _h / _v.png), at any size, inside lists too. A $VAR texture gets a _c, _h and _v
   variable, so the corner and outline settings keep working.
2. Buttons and rows of a known size: a texture drawn at exactly that size, 2x (media/px/<shape>_<width>x<height>.png;
   width and height are the XML's own words). Includes that only hold textures take the size as parameters.
3. The media flags, as wide as their text: their row is laid out at 2x with <font>_x2 fonts and shrunk by a 50% zoom.

Soft things (halo, gradients) are left alone; pictures and masks were 2x already. Can be run again after any change.
Standard library only. Run from the repo root:  python3 tools/make_mj_4k.py
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_dl_4k as d  # noqa: E402
import mj_corners as mc  # noqa: E402

SKIN = Path(__file__).resolve().parent.parent / "skin.majan.custom"
XML, MEDIA = SKIN / "1080i", SKIN / "media"
d.XML = XML

# name: (margin, corner radius, stroke or None for filled, border) - upstream's _src/make_textures.py
SHAPES = {"common/rect_square": (0, 0, None, 10), "common/rect_round8": (0, 8, None, 10),
          "common/rect_outline_1_pic": (0, 8, 1, 10), "common/rect_round4": (0, 4, None, 10), "common/rect_outline_1_round4": (0, 4, 1, 10), "common/pic": (0, 8, None, 10),
          "common/rect_outline_1": (0, 0, 1, 10), "common/rect_outline_1_round8": (0, 8, 1, 10),
          "focus/outline_2": (1, 0, 2, 16), "focus/outline_3": (0, 0, 3, 16), "focus/inset_3_gap": (3, 0, 2, 16),
          "focus/outline_2_round": (1, 14, 2, 16), "focus/outline_3_round": (0, 15, 3, 16)}
SHORT = {k.split("/")[1]: v for k, v in SHAPES.items()}
VARS = {name: piece for name, (piece, _values) in mc.PIECES.items()}     # their textures: Variables.xml, between the marks
PANEL = "dialogs/panel_framed.png"
RULES = {"dialogs/row_rule.png": "row_rule", "dialogs/row_rule_top.png": "row_rule_top"}
# the includes that hold only textures, or the look of a key or row: they take w and h
TEXTURES = ("Majan_Tex_ButtonPrimary", "Majan_Tex_ButtonPrimary_Round", "Majan_Tex_ButtonSecondary", "Majan_Tex_ButtonSecondary_Round",
            "Dlg_Tex_DialogButton_Square", "Dlg_Tex_DialogButton_Round", "Dlg_Tex_RowFocus_S2", "Dlg_Tex_RowFocus_S3", "Dlg_Tex_RowFocus_R2",
            "Dlg_Tex_RowFocus_R3", "Dlg_Tex_RowRule", "Dlg_Tex_RowRuleTop", "Dlg_Tex_Key_Square", "Dlg_Tex_Key_Round", "Music_Tex_OSDButton",
            "Music_Tex_OSDButton_Round", "OSD_Tex_Box", "OSD_Tex_Box_Round",
            "Majan_Tex_ButtonPrimary_Smooth", "Majan_Tex_ButtonSecondary_Smooth", "Dlg_Tex_DialogButton_Smooth", "Dlg_Tex_RowFocus_Sm2",
            "Dlg_Tex_RowFocus_Sm3", "Dlg_Tex_Key_Smooth", "Music_Tex_OSDButton_Smooth", "OSD_Tex_Box_Smooth")
LOOKS = ("Dlg_Tex_DialogButton", "Dlg_Tex_RowFocus", "Majan_KeyboardKey", "Majan_KeyboardFunc")
SIZED = TEXTURES + LOOKS
REF = re.compile(r'<include(?: content="(\w+)")?( condition="[^"]*")?(?:/>|>(\w+)</include>)')
WH = '<param name="w" value="{}"/><param name="h" value="{}"/>'


def draw(w: int, h: int, margin: int, r: int, stroke: int | None) -> list[bytes]:
    """alpha rows, pixels"""
    iw, ih = w - 2 * margin, h - 2 * margin
    side = bytes(margin)
    return [bytes(w)] * margin + [side + row + side for row in d.rrect(iw, ih, r, stroke)] + [bytes(w)] * margin


def spec2(name: str) -> tuple[int, int, int | None, int]:
    m, r, s, b = SHORT[name]
    return m * 2, r * 2, s and s * 2, b * 2


def known(rel: str) -> bool:
    return rel.endswith(".png") and rel[:-4] in SHAPES


# ---- 1. images
def pieces(rel: str, attrs: str) -> list[str]:
    if rel.startswith("$VAR["):
        name = rel[5:-1]
        b, tex, filled = VARS[name], (lambda p: f"$VAR[{name}_{p}]"), name.startswith("ButtonFill")
    else:
        short = rel[:-4].split("/")[1]
        b, tex, filled = SHORT[short][3], (lambda p: f"px/{short}_{p}.png"), SHORT[short][2] is None

    def t(p: str, flip: str = "") -> str:
        return f"<texture{attrs}{flip}>{tex(p)}</texture>"

    fx, fy = ' flipx="true"', ' flipy="true"'
    out = [d.piece(d.tags(**{x: 0, y: 0}, width=b, height=b), t("c", (fx if x == "right" else "") + (fy if y == "bottom" else "")))
           for y in ("top", "bottom") for x in ("left", "right")]
    out += [d.piece(d.tags(left=b, right=b, **{y: 0}, height=b), t("h", fy if y == "bottom" else "")) for y in ("top", "bottom")]
    out += [d.piece(d.tags(top=b, bottom=b, **{x: 0}, width=b), t("v", fx if x == "right" else "")) for x in ("left", "right")]
    if filled:
        out.append(d.piece(d.tags(left=b, right=b, top=b, bottom=b), f"<texture{attrs}>common/white.png</texture>"))
    return out


def images(s: str, name: str, left: list[str]) -> tuple[str, int]:
    n = 0
    for a, b, typ, _p in sorted(d.controls(s), key=lambda c: -c[0]):
        c = s[a:b]
        m = d.TEX.search(c) if typ == "image" else None
        if not m or not d.BORDER.search(m.group(2)):
            continue
        rel = m.group(3).strip()
        var = re.fullmatch(r"\$VAR\[(\w+)\]", rel)
        if not (known(rel) or rel == PANEL or var and var.group(1) in VARS):
            continue
        head_end = c.index(">") + 1
        head, body = c[:head_end], c[head_end:c.rindex("</control>")]
        if 'id="' in head:
            left.append(f"{name}: image with an id, {rel}")
            continue
        n += 1
        attrs = re.sub(r' ?border="[^"]*"', "", m.group(2))
        if rel == "common/rect_square.png":
            s = s[:a] + c.replace(m.group(0), f"<texture{attrs}>common/white.png</texture>") + s[b:]
            continue
        ind = re.search(r"[ \t]*$", s[:a]).group(0)
        outer = "\n".join(x for x in "".join(o.group(0) for o in d.OUTER.finditer(body)).split("\n") if x.strip())
        outer = outer if outer[:1].isspace() else ind + "\t" + outer
        if rel == PANEL:
            parts = [d.piece(d.tags(left=i, top=i, right=i, bottom=i), f'<texture colordiffuse="{col}">common/white.png</texture>')
                     for i, col in ((0, "hairline_strong"), (1, "bg"))]
        else:
            parts = pieces(rel, attrs)
        s = s[:a] + '<control type="group">\n' + outer + "\n" + "\n".join(f"{ind}\t{x}" for x in parts) + f"\n{ind}</control>" + s[b:]
    return s, n


def variables(s: str) -> str:
    """the frames' pieces in each corner style (mj_corners.py), between the marks"""
    begin, end = "\t<!-- BEGIN mj_corners.py -->\n", "\t<!-- END mj_corners.py -->\n"
    a, b = s.index(begin) + len(begin), s.index(end)
    return s[:a] + mc.variables() + s[b:]


# ---- 2. buttons
def sized(block: str, w: str, h: str) -> str:
    def tex(m: re.Match[str]) -> str:
        rel, attrs = m.group(3).strip(), re.sub(r' ?border="[^"]*"', "", m.group(2))
        if not d.BORDER.search(m.group(2)) or m.group(1).startswith("textureradio"):
            return m.group(0)
        if rel in RULES:
            new = f"px/{RULES[rel]}_{h}.png"
        elif rel == "common/rect_square.png":
            new = "common/white.png"
        elif known(rel):
            new = f"px/{rel[:-4].split('/')[1]}_{w}x{h}.png"
        else:
            return m.group(0)
        return f"<{m.group(1)}{attrs}>{new}</{m.group(1)}>"
    return d.TEX.sub(tex, block)


def pass_size(block: str, w: str, h: str) -> str:
    def ref(m: re.Match[str]) -> str:
        name = m.group(1) or m.group(3)
        return f'<include content="{name}"{m.group(2) or ""}>{WH.format(w, h)}</include>' if name in SIZED else m.group(0)
    return REF.sub(ref, block)


def definitions(s: str) -> str:
    for inc in SIZED:
        m = re.search(rf'<include name="{inc}">(.*?)</include>(?=\s*(?:<include name|<!--|</includes>|<variable|<expression))', s, re.S)
        if not m or "$PARAM[w]" in m.group(1):
            continue
        body = pass_size(sized(m.group(1), "$PARAM[w]", "$PARAM[h]"), "$PARAM[w]", "$PARAM[h]")
        if "<definition>" not in body:
            body = f"<definition>{body}</definition>"
        s = s[:m.start(1)] + body + s[m.end(1):]
    return s


def buttons(s: str, name: str, left: list[str]) -> tuple[str, int]:
    n = 0
    spans = d.controls(s)
    for a, b, typ, parent in sorted(spans, key=lambda c: -c[0]):
        if typ not in d.BUTTONS:
            continue
        c = s[a:b]
        w, h = d.size_of(c)
        if not (w and h) and parent is not None:        # as big as its group
            pa = spans[parent][0]
            head = s[pa:a]
            pw, ph = d.size_of(head[:head.find("<control", 5)] if head.find("<control", 5) > 0 else head)
            w, h = w or pw, h or ph
        new = c
        has = any(d.BORDER.search(m.group(2)) and not m.group(1).startswith("textureradio") for m in d.TEX.finditer(c))
        refs = any((m.group(1) or m.group(3)) in SIZED for m in REF.finditer(c) if '"w"' not in m.group(0))
        if has or refs:
            if not (w and h) or w == "auto":
                left.append(f"{name}: {typ} {w} x {h}")
                continue
            new = pass_size(sized(c, w, h), w, h)
        elif "<texturefocus" not in c and "<include" not in c and w and h and w not in ("1", "auto") and h != "1":
            new = c.replace("</width>", f'</width><texturefocus colordiffuse="$VAR[ColorAccent]">px/outline_2_{w}x{h}.png</texturefocus>', 1) \
                if "</width>" in c else c
        if new != c:
            s, n = s[:a] + new + s[b:], n + 1
    return s, n


def radios(s: str, name: str) -> str:
    size = 14 if name == "Includes_Dialogs.xml" else None

    def tex(m: re.Match[str]) -> str:
        near = s[:m.start()]
        k = re.findall(r"<radiowidth>(\d+)</radiowidth>", near)
        return f"<{m.group(1)}{m.group(2)}>px/rect_outline_1_{k[-1] if k else size or 26}x{k[-1] if k else size or 26}.png</{m.group(1)}>"
    return re.sub(r'<(textureradiooff\w*) border="\d+"([^>]*)>common/rect_outline_1\.png</\1>', tex, s)


# ---- 3. the media flags
def flags(texts: dict[str, str], consts: dict[str, str]) -> int:
    d.SHAPES = {k: None for k in SHAPES}
    d.X2_INCLUDES = {"OSD_Flag": None}
    some = {f: s for f, s in texts.items() if 'content="OSD_Flag"' in s or 'name="OSD_Flag"' in s}
    n = d.x2_pills(some, consts)
    texts.update(some)
    return n


def pictures(skin: d.Skin) -> tuple[int, list[Any], list[Any]]:
    used, bad, made = skin.textures(), [], set()
    for rel, where in sorted(used.items()):
        out = MEDIA / rel
        if rel.startswith("smooth/"):
            if smooth(rel[7:], out, skin):
                made.add(out)
            else:
                bad.append((rel, sorted(where)[:3]))
            continue
        m = re.fullmatch(r"px/(\w+?)(?:_p(\d+))?_([chv])\.png", rel)
        rule = re.fullmatch(r"px/(row_rule(?:_top)?)_(\w+)\.png", rel)
        x2 = rel.endswith("_2x.png") and rel[:-7] in SHAPES
        if m and m.group(1) in SHORT:
            margin, r, stroke, b = spec2(m.group(1))
            b = int(m.group(2)) * 2 if m.group(2) else b
            whole = draw(b * 4, b * 4, margin, r, stroke)
            cut = {"c": lambda: (b, [x[:b] for x in whole[:b]]), "h": lambda: (8, [x[b:b + 8] for x in whole[:b]]),
                   "v": lambda: (b, [x[:b] for x in whole[b:b + 8]])}[m.group(3)]()
            d.png(out, *cut)
            made.add(out)
        elif rule and size(skin, rule.group(2)):
            h = size(skin, rule.group(2)) * 2
            rows = [bytes(8)] * (h - 2) + [b"\xff" * 8] * 2
            d.png(out, 8, rows[::-1] if rule.group(1) == "row_rule_top" else rows)
            made.add(out)
        elif rel.startswith("px/"):
            spec = parse(rel, skin)
            if spec:
                (margin, r, stroke, _b), w, h = spec
                d.png(out, w, draw(w, h, margin, r, stroke))
                made.add(out)
        elif x2:
            margin, r, stroke, b = spec2(rel[:-7].split("/")[1])
            d.png(out, b * 2 + 16, draw(b * 2 + 16, b * 2 + 16, margin, r, stroke))
        if not out.exists():
            bad.append((rel, sorted(where)[:3]))
    unused = [p for folder in ("px", "smooth") for p in (MEDIA / folder).rglob("*.png") if p not in made]
    return len(made), unused, bad


def smooth(rel: str, out: Path, skin: d.Skin) -> bool:
    """the picture `rel` with the Smooth corner"""
    m = re.fullmatch(r"px/(\w+?)_p(\d+)_([chv])\.png", rel)
    if m and m.group(1) in ("outline_2_round", "outline_3_round"):
        b = int(m.group(2)) * 2
        margin, _r, stroke, _b = spec2(m.group(1))
        r, ease = mc.AROUND[b // 2]
        line = [255 if margin <= k < margin + stroke else 0 for k in range(b)]
        d.png(out, *{"c": lambda: (b, mc.ring(b, r * 2, ease, mc.GAP * 2, stroke, margin)), "h": lambda: (8, [bytes([v]) * 8 for v in line]),
                     "v": lambda: (b, [bytes(line)] * 8)}[m.group(3)]())
        return True
    if m and (m.group(1), int(m.group(2))) in mc.CORNER:
        shape, b = m.group(1), int(m.group(2)) * 2
        r, ease = mc.CORNER[shape, int(m.group(2))]
        margin, _r, stroke, _b = spec2(shape)
        whole = drawn(b * 4, b * 4, margin, r * 2, ease, stroke)
        cut = {"c": (b, [x[:b] for x in whole[:b]]), "h": (8, [x[b:b + 8] for x in whole[:b]]), "v": (b, [x[:b] for x in whole[b:b + 8]])}[m.group(3)]
        d.png(out, *cut)
        return True
    spec = parse(rel, skin)
    if not spec:
        return False
    (margin, _r, stroke, _b), w, h = spec
    if rel.startswith("px/pic_"):
        d.png(out, w, mc.rrect(w, h, mc.picture(w // 2, h // 2) * 2, mc.SOFT))
        return True
    shape = next(k for k in sorted(mc.SIZED, key=len, reverse=True) if rel.startswith(f"px/{k}_"))
    d.png(out, w, drawn(w, h, margin, mc.SIZED[shape] * 2, mc.SOFT if shape.endswith("_pic") else mc.EASE, stroke))
    return True


def drawn(w: int, h: int, margin: int, r: int, ease: float, stroke: int | None) -> list[bytes]:
    side = bytes(margin)
    return [bytes(w)] * margin + [side + row + side for row in mc.rrect(w - 2 * margin, h - 2 * margin, r, ease, stroke)] + [bytes(w)] * margin


def size(skin: d.Skin, word: str) -> int | None:
    try:
        return round(float(skin.const.get(word, word)))
    except ValueError:
        return None


def parse(rel: str, skin: d.Skin) -> tuple[tuple[int, int, int | None, int], int, int]:
    name = rel[3:-4]
    for key in sorted(SHORT, key=len, reverse=True):
        if name.startswith(key + "_"):
            rest = name[len(key) + 1:]
            for i in (i for i, ch in enumerate(rest) if ch == "x"):
                w, h = size(skin, rest[:i]), size(skin, rest[i + 1:])
                if w and h:
                    return spec2(key), w * 2, h * 2
    return None


def main() -> int:
    texts = {f.name: f.read_text() for f in sorted(XML.glob("*.xml"))}
    before, left, n_i, n_b = dict(texts), [], 0, 0
    consts = dict(re.findall(r'<constant name="(\w+)">(-?[\d.]+)</constant>', "".join(texts.values())))
    rows = flags(texts, consts)
    for f in texts:
        s = radios(texts[f], f)
        s = definitions(s)
        if f == "Includes_Misc.xml":
            s = re.sub(r'(<include name="Misc_RowLook">.*?</include>)', lambda m: sized(m.group(1), "$PARAM[width]", "dialog_row_h"), s, count=1, flags=re.S)
        if f != "Defaults.xml":
            s, k = buttons(s, f, left)
            n_b += k
        if f == "Includes_Settings.xml":         # Kodi's settings rows
            s = re.sub(r"<include>Dlg_Tex_RowFocus</include>\s*<include content=\"Dlg_Tex_RowRule\"/>",
                       lambda m: pass_size(m.group(0), "$PARAM[width]", "$PARAM[height]"), s)
        s, k = images(s, f, left)
        n_i += k
        texts[f] = variables(s) if f == "Variables.xml" else s
    fonts = d.x2_fonts(texts)
    for f, s in texts.items():
        ET.fromstring(s.encode())
        if s != before[f]:
            (XML / f).write_text(s)
    made, unused, bad = pictures(d.Skin())
    print(f"changed now: {n_i} images, {n_b} buttons, {rows} rows of flags; {fonts} 2x fonts; {made} textures drawn, {len(unused)} look unused (kept)")
    for p in unused:
        print("  looks unused:", p.relative_to(MEDIA))
    for x in sorted(set(left)):
        print("  still 1x:", x)
    for f, s in texts.items():
        for m in REF.finditer(s):
            if (m.group(1) or m.group(3)) in SIZED:
                print("  NO SIZE:", f, m.group(0))
    for rel, where in bad:
        print("  MISSING:", rel, where)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
