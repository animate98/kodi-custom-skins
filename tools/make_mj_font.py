#!/usr/bin/env python3
"""Majan Custom's display font: an invisible margin at the right of every letter (skin.majan.custom/fonts/MajanDisplay-ExtraBold.ttf).

Kodi keeps its letters side by side in one picture; at 4K title sizes a letter picked up the edge of the one stored
before it, as a hairline ("Doomsda|y"). Here every simple glyph gets one more contour without any area, MARGIN units to
its right: its picture grows by a few empty pixels and nothing drawn changes. Runs once (skips a font it has done).
Standard library only. Run from the repo root:  python3 tools/make_mj_font.py
"""
from __future__ import annotations

import struct
from pathlib import Path

FONT = Path(__file__).resolve().parent.parent / "skin.majan.custom/fonts/MajanDisplay-ExtraBold.ttf"
MARGIN = 16      # per 1000 of the em


def read(data: bytes) -> dict[bytes, bytearray]:
    """the font's tables by name"""
    tables = {}
    for i in range(struct.unpack(">H", data[4:6])[0]):
        tag, _sum, offset, length = struct.unpack(">4sLLL", data[12 + 16 * i:28 + 16 * i])
        tables[tag] = bytearray(data[offset:offset + length])
    return tables


def checksum(data: bytearray) -> int:
    return sum(struct.unpack(f">{(len(data) + 3) // 4}L", bytes(data) + bytes(-len(data) % 4))) & 0xffffffff


def written(tables: dict[bytes, bytearray]) -> bytearray:
    """the font file with these tables"""
    count = len(tables)
    power = count.bit_length() - 1
    directory = struct.pack(">LHHHH", 0x10000, count, 16 << power, power, count * 16 - (16 << power))
    body, start, head_at = bytearray(), 12 + 16 * count, 0
    for tag in sorted(tables):
        table = tables[tag]
        if tag == b"head":
            head_at = start + len(body)
        directory += struct.pack(">4sLLL", tag, checksum(table), start + len(body), len(table))
        body += table + bytes(-len(table) % 4)
    font = bytearray(directory + body)
    font[head_at + 8:head_at + 12] = struct.pack(">L", (0xB1B0AFBA - checksum(font)) & 0xffffffff)
    return font


def points(glyph: bytes, contours: int) -> tuple[tuple[int, ...], list[int], list[int], list[int]]:
    """a simple glyph's (last point of each contour, flags, x of each point, y of each point)"""
    ends = struct.unpack(f">{contours}H", glyph[10:10 + 2 * contours])
    at = 10 + 2 * contours
    at += 2 + struct.unpack(">H", glyph[at:at + 2])[0]              # hints point at glyph points by number: dropped
    flags = []
    while len(flags) <= ends[-1]:
        flag = glyph[at]
        at += 1
        repeated = flag & 8
        flags += [flag] * (glyph[at] + 1 if repeated else 1)
        at += bool(repeated)
    axes = []
    for short, same in ((2, 16), (4, 32)):
        value, places = 0, []
        for flag in flags:
            if flag & short:
                value += glyph[at] if flag & same else -glyph[at]
                at += 1
            elif not flag & same:
                value += struct.unpack(">h", glyph[at:at + 2])[0]
                at += 2
            places.append(value)
        axes.append(places)
    return ends, flags, *axes


def widened(glyph: bytes, contours: int, margin: int) -> bytes:
    """the glyph with one more contour: three points on one spot, margin to its right"""
    def steps(places: list[int]) -> bytes:
        return b"".join(struct.pack(">h", b - a) for a, b in zip([0] + places, places))

    x0, y0, x1, y1 = struct.unpack(">4h", glyph[2:10])
    ends, flags, xs, ys = points(glyph, contours)
    on_curve = [flag & 1 | flag & 64 for flag in flags] + [1] * 3
    xs, ys = xs + [x1 + margin] * 3, ys + [min(max(0, y0), y1)] * 3
    return (struct.pack(">h4h", contours + 1, x0, y0, x1 + margin, y1) + struct.pack(f">{contours + 1}H", *ends, ends[-1] + 3)
            + b"\0\0" + bytes(on_curve) + steps(xs) + steps(ys))


def main() -> None:
    tables = read(FONT.read_bytes())
    if b"mjMG" in tables:
        return print("already done")
    head, maxp, glyf, loca = (tables[tag] for tag in (b"head", b"maxp", b"glyf", b"loca"))
    em, long_offsets = struct.unpack(">H", head[18:20])[0], struct.unpack(">h", head[50:52])[0]
    count = struct.unpack(">H", maxp[4:6])[0]
    offsets = struct.unpack(f">{count + 1}L", loca) if long_offsets else [2 * v for v in struct.unpack(f">{count + 1}H", loca)]
    margin, out, new_offsets, done, composites = round(MARGIN * em / 1000), bytearray(), [], 0, []
    for n in range(count):
        new_offsets.append(len(out))
        glyph = bytes(glyf[offsets[n]:offsets[n + 1]])
        contours = struct.unpack(">h", glyph[:2])[0] if glyph else 0
        if contours > 0:
            glyph = widened(glyph, contours, margin)
            done += 1
        elif contours < 0:
            composites.append(n)
        out += glyph + bytes(-len(glyph) % 4)
    new_offsets.append(len(out))
    # composites are built from the letters above: same margin
    for n in composites:
        right = new_offsets[n] + 6
        out[right:right + 2] = struct.pack(">h", struct.unpack(">h", out[right:right + 2])[0] + margin)
    tables[b"glyf"], tables[b"loca"] = out, bytearray(struct.pack(f">{count + 1}L", *new_offsets))
    head[50:52] = struct.pack(">h", 1)
    for at, add in ((6, 3), (8, 1), (10, 24), (12, 8)):            # most points / contours, also in composites
        maxp[at:at + 2] = struct.pack(">H", struct.unpack(">H", maxp[at:at + 2])[0] + add)
    for tag in (b"fpgm", b"prep", b"cvt ", b"DSIG", b"gvar", b"hdmx", b"LTSH"):
        tables.pop(tag, None)
    tables[b"mjMG"] = bytearray(struct.pack(">HH", 1, margin))
    head[8:12] = bytes(4)
    FONT.write_bytes(written(tables))
    print(f"{done} letters and {len(composites)} combined ones got a margin of {margin} units")


if __name__ == "__main__":
    main()
