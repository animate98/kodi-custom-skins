"""An address as a QR picture: the module that makes the pattern is Kodi's, the PNG is written here (no Pillow)."""
import struct
import zlib


def png(text, path, scale=12):
    import qrcode
    q = qrcode.QRCode(border=3)
    q.add_data(text)
    q.make()
    rows = b""
    for line in q.get_matrix():
        rows += (b"\0" + b"".join((b"\x0b" if dark else b"\xff") * scale for dark in line)) * scale
    n = len(q.get_matrix()) * scale
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 0, 0, 0, 0))
                + part(b"IDAT", zlib.compress(rows, 9)) + part(b"IEND", b""))
    return path
