#!/usr/bin/env python3
"""Night mode for the custom skins: route each skin's named colours through $VAR[C_<name>].

Kodi colour themes need a skin reload to switch (and a reload while Python runs crashes Kodi 22 RC), so the
skins' colours are variables instead: C_ink = n_ink when the skin's night setting is on, else ink
(colors/defaults.xml holds both sets). This rewrites every use of a named colour - colordiffuse, *color tags,
colour params, variable values and [COLOR x] label markup - in the skin XML and in its generators in tools/,
and writes the C_* variables to 1080i/Includes_Night.xml. Safe to run again (already-converted uses are left).

  python3 tools/night_colors.py                       Passe-partout Custom (Skin setting pp.night)
  python3 tools/night_colors.py skin.sixdegrees.custom Six Degrees Custom (Skin setting sd.night)

Passe-partout: the placard textures are a dark fill over a soft shadow, and a colordiffuse can only darken -
and Kodi buttons take no variables in texture paths. So the tool bakes media/pp/<name>_w.png (white fill, black
shadow) and the skin tints them with $VAR[C_placard]: dark ink by day, light ink by night (needs Pillow).

Six Degrees: its textures are white shapes, tinted already. Plain "white" has two jobs there - text on an ink
pill and white fills (station dots, focus outlines) - so white text becomes on_ink and white fills card (both
white by day, dark at night).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
KEEP = {"white", "black", "clear"}          # the same by day and night
SKINS = {
    "skin.passepartout.custom": {
        "night": "Skin.HasSetting(pp.night)",
        "generators": ("make_pp_film_rows.py", "make_pp_grid.py", "make_pp_sources.py"),
        "placards": True, "white": False,
    },
    "skin.sixdegrees.custom": {
        "night": "Skin.HasSetting(sd.night)",
        "generators": ("make_sd_sources.py", "make_sd_grid.py"),
        "placards": False, "white": True,
    },
}
PLACARDS = ["placard_btn_key", "placard_btn", "placard_btn56", "placard_key"]
DAY_FILL, DAY_SHADOW = (28, 27, 25), (60, 46, 32)
WHITE_FILL, BLACK_SHADOW = (255, 255, 255), (0, 0, 0)
TEXT_TAGS = "textcolor|focusedcolor|disabledcolor|selectedcolor|shadowcolor|invalidcolor"


def names(skin: Path) -> list[str]:
    text = (skin / "colors/defaults.xml").read_text()
    all_ = re.findall(r'<color name="([a-z_0-9]+)"', text)
    return [n for n in all_ if not n.startswith("n_") and n not in KEEP]


def convert(text: str, ns: list[str], cfg: dict[str, Any]) -> str:
    alt = "|".join(sorted(ns, key=len, reverse=True))

    def v(n: str) -> str:
        return f"$VAR[C_{n}]"

    text = re.sub(rf'colordiffuse="({alt})"', lambda m: f'colordiffuse="{v(m[1])}"', text)
    text = re.sub(rf'<({TEXT_TAGS})>({alt})</', lambda m: f"<{m[1]}>{v(m[2])}</", text)
    text = re.sub(rf'(<param name="[a-z_0-9]+" value=")({alt})("\s*/>)', lambda m: m[1] + v(m[2]) + m[3], text)
    text = re.sub(rf'(<param name="[a-z_0-9]+">)({alt})(</param>)', lambda m: m[1] + v(m[2]) + m[3], text)
    text = re.sub(rf'(<value(?: condition="[^"]*")?>)({alt})(</value>)', lambda m: m[1] + v(m[2]) + m[3], text)
    text = re.sub(rf'\[COLOR ({alt})\]', lambda m: f"[COLOR {v(m[1])}]", text)
    if cfg["white"]:
        text = re.sub(rf'<({TEXT_TAGS})>white</', lambda m: f"<{m[1]}>{v('on_ink')}</", text)
        text = text.replace('[COLOR white]', f"[COLOR {v('on_ink')}]")
        text = text.replace('colordiffuse="white"', f'colordiffuse="{v("card")}"')
    if cfg["placards"]:
        text = re.sub(rf'(<texture[a-z]*(?: border="[^"]*")?)>pp/({"|".join(PLACARDS)})\.png<',
                      lambda m: f'{m[1]} colordiffuse="$VAR[C_placard]">pp/{m[2]}_w.png<', text)
        text = re.sub(r'<texture( border="[^"]*")?>pp/bevel\.png<',
                      lambda m: f'<texture{m[1] or ""} colordiffuse="$VAR[C_bevel]">pp/bevel.png<', text)
    return text


def bake_placards(skin: Path) -> None:
    try:
        from PIL import Image
    except ImportError:
        print("Pillow missing: white placards not rebuilt")
        return
    span = [f - s for f, s in zip(DAY_FILL, DAY_SHADOW)]
    for name in PLACARDS:
        im = Image.open(skin / f"media/pp/{name}.png").convert("RGBA")
        px = im.load()
        for y in range(im.height):
            for x in range(im.width):
                r, g, b, a = px[x, y]
                # where this pixel sits between the shadow colour (0) and the fill (1)
                t = sum((c - s) * d for c, s, d in zip((r, g, b), DAY_SHADOW, span)) / sum(d * d for d in span)
                t = min(1.0, max(0.0, t))
                px[x, y] = tuple(round(s + t * (f - s)) for s, f in zip(BLACK_SHADOW, WHITE_FILL)) + (a,)
        im.save(skin / f"media/pp/{name}_w.png", optimize=True)
        print("baked", f"media/pp/{name}_w.png")


def main() -> None:
    skin_id = sys.argv[1] if len(sys.argv) > 1 else "skin.passepartout.custom"
    cfg, skin = SKINS[skin_id], ROOT / skin_id
    ns = names(skin)
    files = sorted((skin / "1080i").glob("*.xml")) + [ROOT / f"tools/{p}" for p in cfg["generators"]]
    for f in files:
        if f.name == "Includes_Night.xml":
            continue
        old = f.read_text(encoding="utf-8")
        new = convert(old, ns, cfg)
        if new != old:
            f.write_text(new, encoding="utf-8")
            print("converted", f.relative_to(ROOT))
    if cfg["placards"]:
        bake_placards(skin)
    body = "\n".join(f'\t<variable name="C_{n}">\n\t\t<value condition="{cfg["night"]}">n_{n}</value>\n\t\t<value>{n}</value>\n\t</variable>'
                     for n in ns)
    (skin / "1080i/Includes_Night.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<!-- Night mode colour switch, written by tools/night_colors.py -->\n'
        f"<includes>\n{body}\n</includes>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
