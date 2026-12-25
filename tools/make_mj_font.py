#!/usr/bin/env python3
"""Majan Custom's display font: an invisible margin at the right of every letter (skin.majan.custom/fonts/MajanDisplay-ExtraBold.ttf).

Kodi keeps its letters side by side in one picture; at 4K title sizes a letter picked up the edge of the one stored
before it, as a hairline ("Doomsda|y"). Here every simple glyph gets one more contour without any area, MARGIN units to
its right: its picture grows by a few empty pixels and nothing drawn changes. Runs once (skips a font it has done).
Standard library only. Run from the repo root:  python3 tools/make_mj_font.py
"""
import struct
from pathlib import Path

FONT = Path(__file__).resolve().parent.parent / "skin.majan.custom/fonts/MajanDisplay-ExtraBold.ttf"
MARGIN = 16      # per 1000 of the em


def main():
    data = FONT.read_bytes()
    n = struct.unpack(">H", data[4:6])[0]
    tables = {}
    for i in range(n):
        tag, _c, off, length = struct.unpack(">4sLLL", data[12 + 16 * i:28 + 16 * i])
        tables[tag] = bytearray(data[off:off + length])
    if b"mjMG" in tables:
        return print("already done")
    head, maxp, glyf, loca = (tables[t] for t in (b"head", b"maxp", b"glyf", b"loca"))
    upm, long = struct.unpack(">H", head[18:20])[0], struct.unpack(">h", head[50:52])[0]
    count = struct.unpack(">H", maxp[4:6])[0]
    offs = struct.unpack(f">{count + 1}L", loca) if long else [2 * v for v in struct.unpack(f">{count + 1}H", loca)]
    margin, out, new_offs, done = round(MARGIN * upm / 1000), bytearray(), [], 0
    composite = []
    for g in range(count):
        new_offs.append(len(out))
        d = bytes(glyf[offs[g]:offs[g + 1]])
        contours = struct.unpack(">h", d[:2])[0] if d else 0
        if contours > 0:
            x0, y0, x1, y1 = struct.unpack(">4h", d[2:10])
            ends = struct.unpack(f">{contours}H", d[10:10 + 2 * contours])
            p = 10 + 2 * contours
            p += 2 + struct.unpack(">H", d[p:p + 2])[0]            # hints point at glyph points by number: dropped
            pts, flags = ends[-1] + 1, []
            while len(flags) < pts:
                f = d[p]
                p += 1
                flags += [f] * (d[p] + 1 if f & 8 else 1)
                p += bool(f & 8)
            coords = []
            for short, same in ((2, 16), (4, 32)):
                v, line = 0, []
                for f in flags:
                    if f & short:
                        v += d[p] if f & same else -d[p]
                        p += 1
                    elif not f & same:
                        v += struct.unpack(">h", d[p:p + 2])[0]
                        p += 2
                    line.append(v)
                coords.append(line)
            y = min(max(0, y0), y1)
            xs, ys = coords[0] + [x1 + margin] * 3, coords[1] + [y] * 3
            on = [f & 1 | f & 64 for f in flags] + [1] * 3
            delta = lambda c: b"".join(struct.pack(">h", b - a) for a, b in zip([0] + c, c))
            d = (struct.pack(">h4h", contours + 1, x0, y0, x1 + margin, y1) + struct.pack(f">{contours + 1}H", *ends, pts + 2)
                 + b"\0\0" + bytes(on) + delta(xs) + delta(ys))
            done += 1
        elif contours < 0:
            composite.append(g)
        out += d + bytes(-len(d) % 4)
    new_offs.append(len(out))
    # composites are built from the letters above: same margin
    for g in composite:
        o = new_offs[g] + 6
        out[o:o + 2] = struct.pack(">h", struct.unpack(">h", out[o:o + 2])[0] + margin)
    tables[b"glyf"], tables[b"loca"] = out, bytearray(struct.pack(f">{count + 1}L", *new_offs))
    head[50:52] = struct.pack(">h", 1)
    for at, add in ((6, 3), (8, 1), (10, 24), (12, 8)):            # most points / contours, also in composites
        maxp[at:at + 2] = struct.pack(">H", struct.unpack(">H", maxp[at:at + 2])[0] + add)
    for t in (b"fpgm", b"prep", b"cvt ", b"DSIG", b"gvar", b"hdmx", b"LTSH"):
        tables.pop(t, None)
    tables[b"mjMG"] = bytearray(struct.pack(">HH", 1, margin))
    head[8:12] = bytes(4)
    n = len(tables)
    k = n.bit_length() - 1
    top, body, at = struct.pack(">LHHHH", 0x10000, n, 16 << k, k, n * 16 - (16 << k)), bytearray(), 12 + 16 * n
    summed = lambda b: sum(struct.unpack(f">{(len(b) + 3) // 4}L", bytes(b) + bytes(-len(b) % 4))) & 0xffffffff
    where = 0
    for t in sorted(tables):
        b = tables[t]
        if t == b"head":
            where = at + len(body)
        top += struct.pack(">4sLLL", t, summed(b), at + len(body), len(b))
        body += b + bytes(-len(b) % 4)
    font = bytearray(top + body)
    font[where + 8:where + 12] = struct.pack(">L", (0xB1B0AFBA - summed(font)) & 0xffffffff)
    FONT.write_bytes(font)
    print(f"{done} letters and {len(composite)} combined ones got a margin of {margin} units")


if __name__ == "__main__":
    main()
