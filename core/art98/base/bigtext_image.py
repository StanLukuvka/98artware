"""Stage 2 of BigText: scales line masks into one 1-bit BMP. Pure Python.

No guest call and no file access. Stage 1 (`guest/text_mask.py`) gives the masks;
`make_bmp` lays them out and writes the picture `Picture` shows.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence
from dataclasses import dataclass

PADDING = 12  # output pixels on each side; not scaled
GREY = (192, 192, 192)  # palette entry 0: the window's grey at every depth
INK = (0, 0, 0)  # palette entry 1


@dataclass(frozen=True)
class LineMask:
    """One line of text as 1x pixels. `rows` has `height` rows of one byte per pixel:
    1 is ink, 0 is not ink."""

    height: int
    rows: tuple[bytes, ...]

    @property
    def width(self) -> int:
        """The 1x advance width: the length of a row."""
        return len(self.rows[0]) if self.rows else 0

    def _ink_columns(self) -> list[int]:
        return sorted({x for row in self.rows for x, bit in enumerate(row) if bit})

    @property
    def ink_start(self) -> int:
        """The leftmost column with ink, or 0 when there is none."""
        columns = self._ink_columns()
        return columns[0] if columns else 0

    @property
    def ink_width(self) -> int:
        """The rightmost ink column minus the leftmost, plus 1. 0 when there is no ink."""
        columns = self._ink_columns()
        return columns[-1] - columns[0] + 1 if columns else 0


def image_size(masks: Sequence[LineMask], scale: int) -> tuple[int, int]:
    """The (width, height) in output pixels that `make_bmp` gives, found without building it."""
    if not masks:
        raise ValueError("make_bmp needs at least one line")
    height = masks[0].height
    for mask in masks:
        if mask.height != height:
            raise ValueError(f"line masks differ in height: {mask.height} and {height}")
    widest = max(mask.ink_width for mask in masks) * scale
    return widest + 2 * PADDING, len(masks) * height * scale + 2 * PADDING


def make_bmp(masks: Sequence[LineMask], scale: int) -> tuple[bytes, tuple[int, int]]:
    """The BMP bytes and their (width, height) in output pixels.

    Each mask pixel becomes a `scale` by `scale` block. Every line is centred on
    its ink, and lines stack at `height * scale` apart.
    """
    out_w, out_h = image_size(masks, scale)
    # Units: ink_widths are 1x mask pixels; widest and the output sizes are output pixels.
    ink_widths = [mask.ink_width for mask in masks]
    widest = out_w - 2 * PADDING
    height = masks[0].height
    stride = ((out_w + 31) // 32) * 4
    # Bit 0 is palette entry 0 (grey). Rows are stored bottom-up, as BMP wants.
    pixels = bytearray(stride * out_h)

    def set_ink(x: int, y: int) -> None:
        pixels[(out_h - 1 - y) * stride + x // 8] |= 0x80 >> (x % 8)

    for k, mask in enumerate(masks):
        left = PADDING + (widest - ink_widths[k] * scale) // 2
        top = PADDING + k * height * scale
        start = mask.ink_start
        for r, row in enumerate(mask.rows):
            for j in range(ink_widths[k]):
                if row[start + j] != 1:
                    continue
                for dy in range(scale):
                    for dx in range(scale):
                        set_ink(left + j * scale + dx, top + r * scale + dy)

    header = struct.pack("<2sIHHI", b"BM", 62 + len(pixels), 0, 0, 62)
    info = struct.pack(
        "<IiiHHIIiiII", 40, out_w, out_h, 1, 1, 0, len(pixels), 0, 0, 2, 2
    )
    palette = bytes((GREY[2], GREY[1], GREY[0], 0, INK[2], INK[1], INK[0], 0))
    return header + info + palette + bytes(pixels), (out_w, out_h)
