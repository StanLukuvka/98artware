"""The desktop icon converter: PNG and ICO in, one 24-bit ICO with an AND mask out.

The images are built here with zlib and struct, so no binary file lives in the repository.
"""

from __future__ import annotations

import struct
import zlib

import pytest
from art98 import state
from art98.actions import desktop_icon
from art98.errors import UsageError
from art98.guest import icons
from art98.guest.icons import ICON_SIZE, decode_image, guest_icon, ico_from_pixels

N = ICON_SIZE * ICON_SIZE


def solid(red, green, blue, alpha=255):
    return [(red, green, blue, alpha)] * N


def gradient():
    """Distinct pixels in every position, so a wrong row or column shows."""
    return [
        (x * 7 % 256, y * 11 % 256, (x + y) * 3 % 256, 255)
        for y in range(ICON_SIZE)
        for x in range(ICON_SIZE)
    ]


def chunk(kind: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(kind + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def png(
    raw: bytes,
    colour: int = 6,
    width=ICON_SIZE,
    height=ICON_SIZE,
    depth=8,
    interlace=0,
    extra=(),
) -> bytes:
    """A PNG whose filtered scanlines are `raw` (one filter byte per row)."""
    header = struct.pack(">IIBBBBB", width, height, depth, colour, 0, 0, interlace)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + b"".join(chunk(kind, body) for kind, body in extra)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def paeth_reference(left, up, upper_left):
    """The PNG spec's Paeth predictor, written again here so the decoder is checked against it."""
    p = left + up - upper_left
    pa, pb, pc = abs(p - left), abs(p - up), abs(p - upper_left)
    if pa <= pb and pa <= pc:
        return left
    if pb <= pc:
        return up
    return upper_left


def filtered_rows(pixels, bytes_per_pixel: int, kind_of_row) -> bytes:
    """Scanlines of `pixels` (top row first), each filtered with `kind_of_row(y)`."""
    out = bytearray()
    prior = bytearray(ICON_SIZE * bytes_per_pixel)
    for y in range(ICON_SIZE):
        line = bytearray()
        for x in range(ICON_SIZE):
            line += bytes(pixels[y * ICON_SIZE + x][:bytes_per_pixel])
        kind = kind_of_row(y)
        out.append(kind)
        for i in range(len(line)):
            left = line[i - bytes_per_pixel] if i >= bytes_per_pixel else 0
            up = prior[i]
            upper_left = prior[i - bytes_per_pixel] if i >= bytes_per_pixel else 0
            predictor = {
                0: 0,
                1: left,
                2: up,
                3: (left + up) // 2,
                4: paeth_reference(left, up, upper_left),
            }[kind]
            out.append((line[i] - predictor) & 0xFF)
        prior = line
    return bytes(out)


def rgb_pixels(pixels):
    return [(r, g, b, 255) for r, g, b, _a in pixels]


def bmp_entry(pixels, depth: int, palette=None) -> bytes:
    """A BMP-form ICO image (no directory) of `depth` bits, from the RGBA `pixels`."""
    colours = bytearray()
    indices = None
    if depth <= 8:
        palette = palette or [(0, 0, 0), (255, 255, 255)]
        index_of = {c: i for i, c in enumerate(palette)}
        indices = [index_of[(r, g, b)] for r, g, b, _a in pixels]
        for r, g, b in palette:
            colours += bytes((b, g, r, 0))
    stride = (ICON_SIZE * depth + 31) // 32 * 4
    body = bytearray()
    for y in reversed(range(ICON_SIZE)):  # rows are stored bottom first
        row = bytearray(stride)
        for x in range(ICON_SIZE):
            i = y * ICON_SIZE + x
            r, g, b, a = pixels[i]
            if depth == 32:
                row[4 * x : 4 * x + 4] = bytes((b, g, r, a))
            elif depth == 24:
                row[3 * x : 3 * x + 3] = bytes((b, g, r))
            elif depth == 8:
                row[x] = indices[i]
            elif depth == 4:
                row[x // 2] |= indices[i] << (4 if x % 2 == 0 else 0)
            else:
                row[x // 8] |= indices[i] << (7 - x % 8)
        body += row
    mask = bytearray()
    for y in reversed(range(ICON_SIZE)):
        mask_row = bytearray(4)
        for x in range(ICON_SIZE):
            if pixels[y * ICON_SIZE + x][3] < 128:
                mask_row[x // 8] |= 0x80 >> (x % 8)
        mask += mask_row
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        ICON_SIZE,
        2 * ICON_SIZE,
        1,
        depth,
        0,
        len(body) + len(mask),
        0,
        0,
        len(palette) if depth <= 8 else 0,
        0,
    )
    return header + bytes(colours) + bytes(body) + bytes(mask)


def ico(entries) -> bytes:
    """An ICO file of (width, height, depth, image bytes) entries."""
    directory = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    table = b""
    images = b""
    for width, height, depth, image in entries:
        table += struct.pack(
            "<BBBBHHII",
            width % 256,
            height % 256,
            0,
            0,
            1,
            depth,
            len(image),
            offset + len(images),
        )
        images += image
    return directory + table + images


def test_a_24_bit_icon_round_trips_through_decode_image():
    pixels = gradient()
    assert decode_image(ico_from_pixels(pixels), "round.ico") == pixels


def test_the_converted_icon_has_one_24_bit_entry_of_32_by_32():
    data = ico_from_pixels(gradient())
    count = struct.unpack_from("<H", data, 4)[0]
    width, height, _colours, _reserved, planes, bits = struct.unpack_from(
        "<BBBBHH", data, 6
    )
    assert (count, width, height, planes, bits) == (1, 32, 32, 1, 24)


def test_a_rgb_png_with_each_filter_type_decodes_to_its_pixels():
    pixels = rgb_pixels(gradient())
    for kind in range(5):
        raw = filtered_rows(pixels, 3, lambda y, k=kind: k)
        assert decode_image(png(raw, colour=2), f"filter{kind}.png") == pixels, kind


def test_an_rgba_png_with_a_different_filter_on_each_row_decodes_to_its_pixels():
    pixels = gradient()
    raw = filtered_rows(pixels, 4, lambda y: y % 5)
    assert decode_image(png(raw, colour=6), "mixed.png") == pixels


def test_a_palette_png_takes_alpha_from_its_transparency_chunk():
    palette = b"\x00\xff\x00\xff\x00\x00"  # index 0 green, index 1 red
    alphas = b"\x00"  # index 0 fully transparent; index 1 opaque by default
    raw = b"".join(
        b"\0" + bytes(x % 2 for x in range(ICON_SIZE)) for _ in range(ICON_SIZE)
    )
    pixels = decode_image(
        png(raw, colour=3, extra=[(b"PLTE", palette), (b"tRNS", alphas)]), "pal.png"
    )
    assert pixels[0] == (0, 255, 0, 0)
    assert pixels[1] == (255, 0, 0, 255)


def test_an_alpha_of_127_is_transparent_and_128_is_opaque():
    for alpha, expect_mask in ((127, 1), (128, 0)):
        pixels = solid(10, 20, 30, alpha)
        data = guest_icon(png(filtered_rows(pixels, 4, lambda y: 0), colour=6), "a.png")
        # The AND mask follows the 32 rows of 96 bytes of colour; its first byte is the bottom row.
        first_mask_byte = data[22 + 40 + 32 * 96]
        assert first_mask_byte >> 7 == expect_mask, alpha


def test_a_32_bit_icon_takes_transparency_from_its_alpha():
    pixels = [(1, 2, 3, 200)] * 500 + [(4, 5, 6, 0)] * (N - 500)
    decoded = decode_image(ico([(32, 32, 32, bmp_entry(pixels, 32))]), "a32.ico")
    assert decoded[0] == (1, 2, 3, 200)
    assert decoded[-1] == (4, 5, 6, 0)


@pytest.mark.parametrize("depth", [1, 4, 8, 24])
def test_an_ico_entry_of_each_depth_decodes_with_its_mask(depth):
    colours = [(0, 0, 0), (255, 255, 255)]
    pixels = [(*colours[i % 2], 0 if i % 3 == 0 else 255) for i in range(N)]
    decoded = decode_image(
        ico([(32, 32, depth, bmp_entry(pixels, depth))]), f"d{depth}.ico"
    )
    assert [p[3] for p in decoded] == [p[3] for p in pixels]
    assert [p[:3] for p in decoded if p[3]] == [p[:3] for p in pixels if p[3]]


def test_the_32_by_32_image_is_read_when_the_directory_holds_other_sizes():
    data = ico(
        [
            (16, 16, 24, b"x" * 40),  # never parsed: it is not 32x32
            (32, 32, 24, bmp_entry(solid(0, 0, 255), 24)),
        ]
    )
    assert decode_image(data, "sizes.ico")[0][:3] == (0, 0, 255)


def test_the_deepest_of_several_32_by_32_images_is_the_one_read():
    shallow = bmp_entry(solid(255, 0, 0), 8, palette=[(255, 0, 0), (0, 0, 0)])
    deep = bmp_entry(solid(0, 0, 255), 24)
    data = ico([(32, 32, 8, shallow), (32, 32, 24, deep)])
    assert decode_image(data, "two.ico")[0][:3] == (0, 0, 255)


def test_a_zero_width_byte_means_256_and_is_not_32():
    data = ico([(0, 0, 24, bmp_entry(solid(9, 9, 9), 24))])
    with pytest.raises(UsageError, match="no 32x32 image; it has 256x256"):
        decode_image(data, "big.ico")


def test_a_png_compressed_ico_entry_is_refused_with_the_fix():
    inner = png(bytes(ICON_SIZE * (4 * ICON_SIZE + 1)), colour=6)
    with pytest.raises(UsageError, match="save it as a .png instead") as error:
        decode_image(ico([(32, 32, 32, inner)]), "packed.ico")
    assert "packed.ico" in str(error.value)


@pytest.mark.parametrize(
    "data,reason",
    [
        (png(b"", width=48, height=48), "48x48 PNG"),
        (png(b"", interlace=1), "interlaced PNG"),
        (png(b"", depth=16), "16-bit PNG"),
        (png(b"", colour=0), "greyscale PNG"),
        (png(b"", colour=4), "greyscale with alpha PNG"),
        (b"GIF89a" + bytes(40), "neither a PNG nor an ICO"),
        (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", bytes(13)), "cut short"),
        (ico([(16, 16, 24, b"x" * 40)]), "no 32x32 image; it has 16x16"),
    ],
)
def test_a_refused_image_names_the_file_and_the_reason(data, reason):
    with pytest.raises(UsageError, match=reason) as error:
        decode_image(data, "cursor.png")
    assert "cursor.png" in str(error.value)


def test_an_ico_with_no_icon_in_it_is_refused():
    with pytest.raises(UsageError, match="no icons in it"):
        decode_image(struct.pack("<HHH", 0, 1, 0), "empty.ico")


def test_the_same_input_gives_the_same_bytes():
    pixels = gradient()
    assert ico_from_pixels(pixels) == ico_from_pixels(list(pixels))
    assert guest_icon(ico_from_pixels(pixels), "x.ico") == guest_icon(
        ico_from_pixels(pixels), "x.ico"
    )


def test_a_cut_short_chunk_with_a_non_ascii_type_is_a_usage_error_not_a_decode_crash():
    corrupt = (
        b"\x89PNG\r\n\x1a\n" + struct.pack(">I4s", 100, b"\xff\xfe\xfd\xfc") + b"abc"
    )
    with pytest.raises(UsageError, match="cut short inside its"):
        decode_image(corrupt, "broken.png")


def test_a_state_and_a_desktop_icon_take_the_same_image_suffixes():
    assert state.PROVIDED_SUFFIXES is desktop_icon.PROVIDED_SUFFIXES
    assert desktop_icon.PROVIDED_SUFFIXES is icons.PROVIDED_SUFFIXES
