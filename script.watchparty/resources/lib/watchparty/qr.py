"""An address as a QR picture: the module that makes the pattern is Kodi's, the PNG is written here (no Pillow)."""
from __future__ import annotations

import struct
import zlib


DARK, LIGHT = b"\x0b", b"\xff"


def chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(text: str, path: str, scale: int = 12) -> str:
    import qrcode
    code = qrcode.QRCode(border=3)
    code.add_data(text)
    code.make()
    matrix = code.get_matrix()
    rows = b"".join((b"\0" + b"".join((DARK if dark else LIGHT) * scale for dark in line)) * scale for line in matrix)
    side = len(matrix) * scale
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))
    return path
