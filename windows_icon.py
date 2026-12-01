"""Generate the launcher icon as an ICO containing RGBA PNGs."""
import struct
import sys
import zlib
from pathlib import Path


def png_chunk(type_code, data):
    return struct.pack('>I', len(data)) + type_code + data + struct.pack('>I', zlib.crc32(type_code + data))


def icon_png(size):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            sx, sy = x * 32 // size, y * 32 // size
            color = (0, 0, 0, 0)
            if (4 <= sx < 28 and 2 <= sy < 30) or (2 <= sx < 30 and 4 <= sy < 28):
                color = (81, 65, 183, 255)
            if 7 <= sx < 25 and 9 <= sy < 23 and not (9 <= sx < 23 and 11 <= sy < 21):
                color = (214, 209, 255, 255)
            if 13 <= sx < 20 and abs(sy - 16) <= round((20 - sx) / 2):
                color = (255, 255, 255, 255)
            rows.extend(color)
    header = struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + png_chunk(b'IHDR', header)
            + png_chunk(b'IDAT', zlib.compress(rows)) + png_chunk(b'IEND', b''))


def write_icon(path):
    sizes = 16, 24, 32, 48, 64, 128, 256
    header = struct.pack('<HHH', 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    entries, images = bytearray(), bytearray()
    for size in sizes:
        image = icon_png(size)
        entries.extend(struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(image), offset))
        images.extend(image)
        offset += len(image)
    path.write_bytes(header + entries + images)


if __name__ == '__main__':
    write_icon(Path(sys.argv[1]))
