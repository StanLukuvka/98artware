"""Stage 1 of BigText: one line of Windows' own text, read back as a 1-bit mask.

The line is drawn in MS Sans Serif into an off-screen bitmap on the guest, and
GetDIBits reads the bits back. Python draws no letter: it only reads what
Windows drew. The sequence is in .kiro/specs/big-text/design.md, "Stage 1".
"""

from __future__ import annotations

import struct
from contextlib import suppress

from ..base.bigtext_image import LineMask
from ..errors import GuestError, UsageError
from .bridge import BridgeError, BridgeTimeout, CallResult, GuestCrashed
from .protocol import MAX_BLOB, Out
from .win32 import (
    BI_RGB,
    DIB_RGB_COLORS,
    FW_BOLD,
    FW_NORMAL,
    LF_HEIGHT,
    LF_WEIGHT,
    LF_WIDTH,
    LOGFONT_SIZE,
    NCM_MESSAGE_FONT,
    NCM_SIZE,
    SPI_GETNONCLIENTMETRICS,
    WHITENESS,
)

# font_size (points) -> lfHeight. Other heights make GDI scale or substitute the
# font, so they are never used. Measured in design section 12.1.
FONT_HEIGHTS = {8: -11, 10: -13, 12: -16, 14: -19, 18: -24, 24: -32}


def line_mask(guest, cache: dict, text: str, font_size: int, bold: bool) -> LineMask:
    """The 1x mask of one line. `cache` is the render's line mask cache: a line drawn
    twice in one render costs one read, and the metrics are read once."""
    key = (text, font_size, bold)
    if key not in cache:
        cache[key] = _read_line(guest, _logfont(guest, cache), text, font_size, bold)
    return cache[key]


def _logfont(guest, cache: dict) -> bytes:
    """The message font's LOGFONT, read once per render."""
    if ("logfont",) not in cache:
        metrics = bytearray(NCM_SIZE)
        struct.pack_into("<I", metrics, 0, NCM_SIZE)  # cbSize
        result = _call_nonzero(
            "SystemParametersInfoA",
            guest.user32.SystemParametersInfoA,
            SPI_GETNONCLIENTMETRICS,
            0,
            bytes(metrics),
            0,
        )
        start = NCM_MESSAGE_FONT
        cache[("logfont",)] = result.buffers[0][start : start + LOGFONT_SIZE]
    return cache[("logfont",)]


def _read_line(
    guest, message_logfont: bytes, text: str, font_size: int, bold: bool
) -> LineMask:
    gdi = guest.gdi32
    logfont = bytearray(message_logfont)
    struct.pack_into("<i", logfont, LF_HEIGHT, FONT_HEIGHTS[font_size])
    struct.pack_into("<i", logfont, LF_WIDTH, 0)  # GDI picks the width from the height
    struct.pack_into("<i", logfont, LF_WEIGHT, FW_BOLD if bold else FW_NORMAL)
    probe = text or "M"  # an empty line still needs a line height
    dc = font = bmp = 0
    restore_font = restore_bmp = None  # set only once the object is selected
    try:
        dc = _call_nonzero("CreateCompatibleDC", gdi.CreateCompatibleDC, 0).value
        font = _call_nonzero(
            "CreateFontIndirectA", gdi.CreateFontIndirectA, bytes(logfont)
        ).value
        restore_font = _call_nonzero("SelectObject", gdi.SelectObject, dc, font).value
        size = _call_nonzero(
            "GetTextExtentPoint32A",
            gdi.GetTextExtentPoint32A,
            dc,
            probe,
            len(probe),
            Out(8),
        )
        cx, cy = struct.unpack("<ii", size.buffers[0])
        bmp = _call_nonzero("CreateBitmap", gdi.CreateBitmap, cx, cy, 1, 1, 0).value
        restore_bmp = _call_nonzero("SelectObject", gdi.SelectObject, dc, bmp).value
        _call_nonzero("PatBlt", gdi.PatBlt, dc, 0, 0, cx, cy, WHITENESS)
        if text:
            _call_nonzero("TextOutA", gdi.TextOutA, dc, 0, 0, text, len(text))
        # The bitmap must leave every DC before GetDIBits reads it.
        _call_nonzero("SelectObject", gdi.SelectObject, dc, restore_bmp)
        restore_bmp = None
        row_bytes = (cx + 31) // 32 * 4
        if cy * row_bytes > MAX_BLOB:
            limit = (MAX_BLOB // cy) // 4 * 32  # the widest cx one read holds
            raise UsageError(
                f"BigText line {text!r} is {cx} pixels wide at font_size {font_size}, "
                f"and one read holds at most {limit}: split the text"
            )
        bits = _call(
            "GetDIBits",
            gdi.GetDIBits,
            dc,
            bmp,
            0,
            cy,
            Out(cy * row_bytes),
            _bitmapinfo(cx, cy),
            DIB_RGB_COLORS,
        )
        if bits.value < cy:
            raise GuestError(
                f"BigText: GetDIBits returned {bits.value} of {cy} lines for line {text!r}"
            )
        data = bits.buffers[0]  # GDI fills the pixels first: argument order
        # A black text pixel is a 0 bit, so ink is the inverse of the bit.
        rows = tuple(
            bytes(
                1 - (data[r * row_bytes + x // 8] >> (7 - x % 8) & 1) for x in range(cx)
            )
            for r in range(cy)
        )
        return LineMask(height=cy, rows=rows)
    finally:
        _release(guest, dc, font, bmp, restore_font, restore_bmp)


def _bitmapinfo(cx: int, cy: int) -> bytes:
    """A 1-bit BITMAPINFO: the 40-byte header, then room for the two palette entries
    GDI writes. Negative height asks for top-down rows."""
    header = struct.pack("<IiiHHIIiiII", 40, cx, -cy, 1, 1, BI_RGB, 0, 0, 0, 0, 0)
    return header + bytes(8)


def _check(result: CallResult, name: str) -> CallResult:
    if result.value == 0:
        raise GuestError(f"BigText: {name} returned 0 (error {result.last_error})")
    return result


def _call(name: str, function, *args) -> CallResult:
    """One agent call. An agent error names the call; a crash or timeout passes through."""
    try:
        return function(*args)
    except (GuestCrashed, BridgeTimeout):
        raise
    except BridgeError as error:
        raise GuestError(f"BigText: {name} failed: {error}") from error


def _call_nonzero(name: str, function, *args) -> CallResult:
    """A call whose 0 return is a failure."""
    return _check(_call(name, function, *args), name)


def _release(guest, dc, font, bmp, restore_font, restore_bmp) -> None:
    """Put back what was selected and free what was created. A cleanup call that
    fails is dropped, so the error that stopped the line is the one shown."""
    gdi = guest.gdi32
    steps = []
    if restore_bmp is not None:
        steps.append((gdi.SelectObject, dc, restore_bmp))
    if restore_font is not None:
        steps.append((gdi.SelectObject, dc, restore_font))
    if bmp:
        steps.append((gdi.DeleteObject, bmp))
    if font:
        steps.append((gdi.DeleteObject, font))
    if dc:
        steps.append((gdi.DeleteDC, dc))
    for function, *args in steps:
        with suppress(BridgeError):
            function(*args)
