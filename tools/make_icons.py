"""外部ライブラリなしでアプリのアイコン PNG を作る（左右で明暗が分かれた円＝二面性）。"""
import struct
import zlib
from pathlib import Path

ICONS = Path(__file__).resolve().parent.parent / 'icons'
BG = (122, 46, 42)
LIGHT = (247, 243, 234)
DARK = (27, 26, 24)

def pixel(x, y, size):
    c = size / 2
    r = size * 0.34
    dx, dy = x + 0.5 - c, y + 0.5 - c
    if dx * dx + dy * dy > r * r:
        return BG
    return LIGHT if dx < 0 else DARK

def write_png(size):
    rows = b''.join(
        b'\x00' + bytes(v for x in range(size) for v in pixel(x, y, size)) for y in range(size)
    )
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b'')
    (ICONS / f'icon-{size}.png').write_bytes(png)

for s in (180, 192, 512):
    write_png(s)
