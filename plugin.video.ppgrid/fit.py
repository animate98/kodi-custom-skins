"""Text as wide as the skins' body font (Hanken Grotesk Regular) draws it: Kodi can only cut a text box off in the
middle of a sentence, so what doesn't fit is cut here, at a word, with an ellipsis."""
from __future__ import annotations

import unicodedata
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shared import Item          # (shared needs Kodi; the generators use this file without it)

# thousandths of the size: the characters that wide (from the font)
WIDE = {
    222: '()',
    226: 'ij',
    232: "'",
    239: '{}',
    240: '!,.:;',
    246: 'I',
    258: '[]|',
    260: ' ',
    263: '‘’',
    265: 'l',
    292: '`',
    327: '-',
    335: 'f',
    346: 't',
    395: '"',
    398: '*',
    405: '_',
    407: 'r',
    412: '–',
    418: '/',
    436: '“',
    438: '”',
    448: '\\',
    470: 's',
    472: 'z',
    495: 'L',
    514: 'g',
    516: '?',
    518: 'c',
    520: 'x',
    521: 'vy',
    532: 'k',
    540: 'ae',
    547: 'hnu',
    552: 'J^',
    554: 'P',
    560: '$+0123456789<=>~',
    564: 'S',
    565: 'F',
    577: 'o',
    582: 'Z',
    585: 'E',
    587: 'Tbdpq',
    598: 'R',
    601: 'B',
    602: 'Y',
    634: 'K',
    637: 'A',
    641: 'X',
    656: 'UV',
    668: '…',
    676: 'N',
    678: 'H',
    682: 'D',
    686: '&',
    699: '#',
    704: 'C',
    731: 'G',
    747: '%',
    748: 'Ow',
    774: 'Q',
    828: 'm',
    839: 'M',
    874: '@',
    957: 'W',
    1058: '—',
}
WIDTH = {c: w for w, chars in WIDE.items() for c in chars}
SPARE = 0.985                   # (kerning)


def width(text: str, size: int) -> float:
    total = 0
    for c in text:
        w = WIDTH.get(c)
        if w is None:           # an accented letter is as wide as the plain one
            w = WIDTH.get(unicodedata.normalize("NFD", c)[0], 620 if ord(c) < 0x2E80 else 1000)
        total += w
    return total * size / 1000


def clip(text: str, box: int, lines: int, size: int) -> str:
    """text as it fits in a box of so many lines; "" for none"""
    text = (text or "").replace("\r", "").replace("\xa0", " ").strip()
    room, out = box * SPARE, []
    for part in text.split("\n"):
        row = ""
        for word in part.split():
            longer = f"{row} {word}" if row else word
            if row and width(longer, size) > room:
                out.append(row)
                row = word
            else:
                row = longer
        out.append(row)
        if len(out) > lines:
            break
    if len(out) <= lines:
        return "\n".join(p.strip() for p in text.split("\n"))
    out = out[:lines]
    while out and not out[-1]:
        out.pop()
    last = out[-1].split(" ") if out else [""]
    while len(last) > 1 and width(" ".join(last).rstrip(" ,;:.-–—") + "…", size) > room:
        last.pop()
    out[-1:] = [" ".join(last).rstrip(" ,;:.-–—") + "…"]
    # (as lines of their own: Kodi breaks them where they are broken here)
    return "\n".join(out)


# property: box, lines, size (Majan Custom: Includes_Home.xml's spotlight and title lines)
CLIPS = {"plot3": (704, 3, 25), "plot2": (704, 2, 25), "plotline": (1240, 2, 23), "plotline3": (1240, 3, 23)}


def clips(items: list[Item]) -> None:
    for _path, li, _folder in items:
        tag = li.getVideoInfoTag()
        text = tag.getPlot()
        if text:
            li.setProperties({name: clip(text, *box) for name, box in CLIPS.items()})
