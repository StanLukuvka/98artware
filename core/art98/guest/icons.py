"""Turn a host picture into the one icon Windows 98 draws well as a desktop icon.

A provided image is an .ico or a 32x32 .png. Windows 98 ignores the alpha channel of a
32-bit icon (experiments/desktop-icons/README.md, "32-bit icons"), and transparency comes
from the AND mask only. So every input becomes one 24-bit entry with an AND mask. Pure:
no guest and no file access, so a bad file fails on the host.
"""

from __future__ import annotations

import struct
import zlib

from ..errors import UsageError

ICON_SIZE = 32
PROVIDED_SUFFIXES = (
    ".ico",
    ".png",
)  # the image files a scene may give a DesktopIcon or a state
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
ICO_SIGNATURE = b"\0\0\1\0"
# Colour types the converter reads, with the bytes each pixel takes in a PNG row.
PNG_BYTES_PER_PIXEL = {2: 3, 3: 1, 6: 4}
PNG_COLOUR_NAMES = {0: "a greyscale", 4: "a greyscale with alpha"}
ICO_DEPTHS = (1, 4, 8, 24, 32)
BMP_HEADER_SIZE = 40  # BITMAPINFOHEADER, the header every 32x32 entry we read has
TRANSPARENT_BELOW = 128  # alpha under this is see-through, as for the AND mask

Pixel = tuple[int, int, int, int]  # (red, green, blue, alpha)


def decode_image(data: bytes, source: str) -> list[Pixel]:
    """1024 RGBA pixels, top row first, from an ICO or a 32x32 PNG. UsageError if it can't."""
    if data.startswith(PNG_SIGNATURE):
        return _decode_png(data, source)
    if data.startswith(ICO_SIGNATURE):
        return _decode_ico(data, source)
    raise UsageError(f"{source} is neither a PNG nor an ICO file")


def ico_from_pixels(pixels) -> bytes:
    """A one-image ICO: 32x32, 24-bit, with the AND mask set where alpha is under 128."""
    pixels = list(pixels)
    if len(pixels) != ICON_SIZE * ICON_SIZE:
        raise ValueError(f"expected {ICON_SIZE * ICON_SIZE} pixels, got {len(pixels)}")
    colour = bytearray()
    mask = bytearray()
    for y in reversed(range(ICON_SIZE)):  # an ICO stores its rows bottom first
        mask_row = bytearray(4)
        for x in range(ICON_SIZE):
            red, green, blue, alpha = pixels[y * ICON_SIZE + x]
            if alpha < TRANSPARENT_BELOW:
                colour += b"\0\0\0"
                mask_row[x // 8] |= 0x80 >> (x % 8)
            else:
                colour += bytes((blue, green, red))
        mask += mask_row
    image_size = len(colour) + len(mask)
    header = struct.pack(
        "<IiiHHIIiiII", BMP_HEADER_SIZE, ICON_SIZE, 2 * ICON_SIZE, 1, 24, 0,
        image_size, 0, 0, 0, 0,
    )  # fmt: skip
    entry = struct.pack(
        "<BBBBHHII", ICON_SIZE, ICON_SIZE, 0, 0, 1, 24, len(header) + image_size, 22
    )
    directory = struct.pack("<HHH", 0, 1, 1)
    return directory + entry + header + bytes(colour) + bytes(mask)


def guest_icon(data: bytes, source: str) -> bytes:
    """decode_image, then ico_from_pixels. What reaches the guest."""
    return ico_from_pixels(decode_image(data, source))


# PNG


def _decode_png(data: bytes, source: str) -> list[Pixel]:
    chunks = _png_chunks(data, source)
    kind, header = chunks[0]
    if kind != b"IHDR" or len(header) != 13:
        raise UsageError(f"{source} has no valid PNG header")
    width, height, depth, colour, _method, _filter, interlace = struct.unpack(
        ">IIBBBBB", header
    )
    if (width, height) != (ICON_SIZE, ICON_SIZE):
        raise UsageError(
            f"{source} is a {width}x{height} PNG; a desktop icon image must be 32x32"
        )
    if interlace:
        raise UsageError(f"{source} is an interlaced PNG; save it without interlacing")
    if depth != 8:
        raise UsageError(
            f"{source} is a {depth}-bit PNG; save it at 8 bits per channel"
        )
    if colour in PNG_COLOUR_NAMES:
        raise UsageError(
            f"{source} is {PNG_COLOUR_NAMES[colour]} PNG; save it in colour (RGB or RGBA)"
        )
    if colour not in PNG_BYTES_PER_PIXEL:
        raise UsageError(f"{source} has an unknown PNG colour type {colour}")
    palette = [body for kind, body in chunks if kind == b"PLTE"]
    alphas = [body for kind, body in chunks if kind == b"tRNS"]
    if colour == 3 and not palette:
        raise UsageError(f"{source} is a palette PNG with no palette")
    if colour == 2 and alphas:
        raise UsageError(
            f"{source} has a colour key (tRNS); save it as RGBA so its transparency is kept"
        )
    rows = _png_rows(chunks, source, PNG_BYTES_PER_PIXEL[colour])
    if colour == 3:
        return _palette_pixels(rows, palette[0], alphas[:1], source)
    step = PNG_BYTES_PER_PIXEL[colour]
    pixels = []
    for row in rows:
        for x in range(ICON_SIZE):
            pixel = row[x * step : x * step + step]
            alpha = pixel[3] if step == 4 else 255
            pixels.append((pixel[0], pixel[1], pixel[2], alpha))
    return pixels


def _png_chunks(data: bytes, source: str) -> list[tuple[bytes, bytes]]:
    """(type, body) for each chunk up to IEND. Raises UsageError on a cut-short file."""
    chunks = []
    offset = len(PNG_SIGNATURE)
    while True:
        if offset + 8 > len(data):
            raise UsageError(f"{source} is cut short: it has no IEND chunk")
        length, kind = struct.unpack_from(">I4s", data, offset)
        body = data[offset + 8 : offset + 8 + length]
        if len(body) != length:
            raise UsageError(
                f"{source} is cut short inside its {kind.decode('ascii', 'replace')} chunk"
            )
        chunks.append((kind, body))
        offset += 12 + length  # length, type, body, CRC
        if kind == b"IEND":
            return chunks


def _png_rows(chunks, source: str, bytes_per_pixel: int) -> list[bytes]:
    """The unfiltered pixel rows of an 8-bit, non-interlaced PNG."""
    stored = b"".join(body for kind, body in chunks if kind == b"IDAT")
    try:
        raw = zlib.decompress(stored)
    except zlib.error:
        raise UsageError(f"{source} has damaged pixel data") from None
    stride = ICON_SIZE * bytes_per_pixel
    if len(raw) < ICON_SIZE * (stride + 1):
        raise UsageError(f"{source} is cut short: its pixel data is too small")
    rows = []
    prior = bytearray(stride)
    for y in range(ICON_SIZE):
        start = y * (stride + 1)
        kind = raw[start]
        line = bytearray(raw[start + 1 : start + 1 + stride])
        _unfilter(kind, line, prior, bytes_per_pixel, source)
        rows.append(bytes(line))
        prior = line
    return rows


def _unfilter(
    kind: int, line: bytearray, prior: bytearray, step: int, source: str
) -> None:
    """Undo one row's filter in place. `prior` is the row above, already unfiltered."""
    if kind not in range(5):
        raise UsageError(f"{source} has an unknown PNG row filter {kind}")
    if kind == 0:
        return
    for i in range(len(line)):
        left = line[i - step] if i >= step else 0
        up = prior[i]
        if kind == 1:
            predicted = left
        elif kind == 2:
            predicted = up
        elif kind == 3:
            predicted = (left + up) // 2
        else:
            upper_left = prior[i - step] if i >= step else 0
            predicted = _paeth(left, up, upper_left)
        line[i] = (line[i] + predicted) & 0xFF


def _paeth(left: int, up: int, upper_left: int) -> int:
    estimate = left + up - upper_left
    near_left, near_up, near_corner = (
        abs(estimate - left),
        abs(estimate - up),
        abs(estimate - upper_left),
    )
    if near_left <= near_up and near_left <= near_corner:
        return left
    if near_up <= near_corner:
        return up
    return upper_left


def _palette_pixels(
    rows, palette: bytes, alphas: list[bytes], source: str
) -> list[Pixel]:
    colours = [palette[i : i + 3] for i in range(0, len(palette) - 2, 3)]
    alpha_table = alphas[0] if alphas else b""
    pixels = []
    for row in rows:
        for index in row[:ICON_SIZE]:
            if index >= len(colours):
                raise UsageError(
                    f"{source} uses palette entry {index}, not in its palette"
                )
            red, green, blue = colours[index]
            alpha = alpha_table[index] if index < len(alpha_table) else 255
            pixels.append((red, green, blue, alpha))
    return pixels


# ICO


def _decode_ico(data: bytes, source: str) -> list[Pixel]:
    if len(data) < 6:
        raise UsageError(f"{source} is cut short: it has no icon directory")
    _reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    if kind != 1 or count == 0:
        raise UsageError(f"{source} is an icon file with no icons in it")
    found = []
    seen = []
    for i in range(count):
        base = 6 + 16 * i
        if base + 16 > len(data):
            raise UsageError(f"{source} is cut short inside its icon directory")
        width, height, _colours, _r, _planes, _bits, size, offset = struct.unpack_from(
            "<BBBBHHII", data, base
        )
        width, height = width or 256, height or 256  # a 0 byte means 256
        seen.append(f"{width}x{height}")
        if (width, height) == (ICON_SIZE, ICON_SIZE):
            found.append((size, offset))
    if not found:
        raise UsageError(f"{source} has no 32x32 image; it has {', '.join(seen)}")
    # Of several 32x32 images the most bits per pixel is the best one. Read from each
    # image's own header, because the directory's bit count can be 0.
    best = max(found, key=lambda entry: _ico_depth(data, entry[1], entry[0], source))
    return _ico_image(data, best[1], best[0], source)


def _ico_depth(data: bytes, offset: int, size: int, source: str) -> int:
    return _bmp_entry_header(data, offset, size, source)[3]


def _bmp_entry_header(data: bytes, offset: int, size: int, source: str):
    blob = data[offset : offset + size]
    if len(blob) < BMP_HEADER_SIZE or len(blob) != size:
        raise UsageError(f"{source} is cut short inside its 32x32 image")
    if blob.startswith(PNG_SIGNATURE):
        raise UsageError(
            f"{source} has a PNG-compressed 32x32 icon image; save it as a .png instead"
        )
    header_size, width, height, _planes, depth, compression = struct.unpack_from(
        "<IiiHHI", blob, 0
    )
    if header_size < BMP_HEADER_SIZE:
        raise UsageError(f"{source} has an icon header Windows 98 can't read")
    if (width, height) != (ICON_SIZE, 2 * ICON_SIZE):
        raise UsageError(
            f"{source} has a {width}x{height} icon image; a desktop icon image is 32x32"
        )
    if depth not in ICO_DEPTHS:
        raise UsageError(
            f"{source} uses {depth} bits per pixel, which the converter can't read"
        )
    if compression != 0:
        raise UsageError(f"{source} has a compressed 32x32 icon image")
    return blob, header_size, struct.unpack_from("<I", blob, 32)[0], depth


def _ico_image(data: bytes, offset: int, size: int, source: str) -> list[Pixel]:
    blob, header_size, used_colours, depth = _bmp_entry_header(
        data, offset, size, source
    )
    palette = []
    if depth <= 8:
        colours = used_colours or 1 << depth
        entries = blob[header_size : header_size + 4 * colours]
        palette = [
            (entries[i + 2], entries[i + 1], entries[i])
            for i in range(0, len(entries) - 3, 4)
        ]
    xor_start = header_size + 4 * (len(palette) if depth <= 8 else 0)
    xor_stride = (ICON_SIZE * depth + 31) // 32 * 4
    mask_start = xor_start + xor_stride * ICON_SIZE
    mask_stride = (ICON_SIZE + 31) // 32 * 4
    if len(blob) < mask_start + mask_stride * ICON_SIZE:
        raise UsageError(f"{source} is cut short inside its 32x32 image")
    pixels = []
    for y in range(ICON_SIZE):
        row = xor_start + xor_stride * (
            ICON_SIZE - 1 - y
        )  # rows are stored bottom first
        mask_row = mask_start + mask_stride * (ICON_SIZE - 1 - y)
        for x in range(ICON_SIZE):
            if depth == 32:
                blue, green, red, alpha = blob[row + 4 * x : row + 4 * x + 4]
            elif depth == 24:
                blue, green, red = blob[row + 3 * x : row + 3 * x + 3]
                alpha = _mask_alpha(blob, mask_row, x)
            else:
                index = _palette_index(blob, row, depth, x)
                if index >= len(palette):
                    raise UsageError(
                        f"{source} uses palette entry {index}, not in its palette"
                    )
                red, green, blue = palette[index]
                alpha = _mask_alpha(blob, mask_row, x)
            pixels.append((red, green, blue, alpha))
    return pixels


def _palette_index(blob: bytes, row: int, depth: int, x: int) -> int:
    if depth == 8:
        return blob[row + x]
    if depth == 4:
        byte = blob[row + x // 2]
        return byte >> 4 if x % 2 == 0 else byte & 0x0F
    return (blob[row + x // 8] >> (7 - x % 8)) & 1  # depth 1


def _mask_alpha(blob: bytes, mask_row: int, x: int) -> int:
    """255 where the AND mask bit is clear, 0 where it is set (see-through)."""
    return 0 if (blob[mask_row + x // 8] >> (7 - x % 8)) & 1 else 255
