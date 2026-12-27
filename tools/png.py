"""PNG files without Pillow, which the Mac's own Python hasn't got."""
from __future__ import annotations

import struct
import zlib


def encode(width: int, rows: list[bytes]) -> bytes:
    """rows: bytes per row, four a pixel (red, green, blue, alpha)"""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, len(rows), 8, 6, 0, 0, 0)
    pixels = b"".join(b"\0" + bytes(row) for row in rows)       # (0: the row as it is, no filter)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels, 9)) + chunk(b"IEND", b"")


def white(alphas: bytes) -> bytes:
    """a row of white pixels with these alphas"""
    row = bytearray(b"\xff" * (len(alphas) * 4))
    row[3::4] = alphas
    return bytes(row)
