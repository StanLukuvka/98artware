"""Stage 1 of BigText against a stand-in guest: the GDI calls, their order and their bits."""

import struct

import pytest
from art98.errors import GuestError, UsageError
from art98.guest import text_mask
from art98.guest.bridge import CallResult
from art98.guest.protocol import Out
from test_picture import GuestWithFiles

LOGFONT = bytes(range(60))  # stands in for the message font's LOGFONT
HEIGHT_OF = {-11: 13, -13: 16, -16: 20, -19: 24, -24: 29, -32: 37}  # cy per font height
ADVANCE = 6  # pixels per character in the stand-in


class GdiGuest(GuestWithFiles):
    """Replies to the stage 1 GDI calls with the measured shape: handles are small
    numbers, the probe's SIZE is the line's advance and height, GetDIBits fills the
    pixels it was given. Set `pixels` or `copied` to change what it returns."""

    def __init__(self):
        super().__init__()
        self.logfont = LOGFONT
        self.handles = iter(range(0x500, 0x600))
        self.fail = None  # a call name that returns 0
        self.records = []  # the LOGFONT each CreateFontIndirectA was given
        self.pixels = None  # what GetDIBits returns, or None for all white
        self.copied = None  # lines GetDIBits says it copied, or None for all
        self.font_height = None

    def reply(self, name, value, buffers=()):
        if name == self.fail:
            return CallResult(0, 87, [])
        return CallResult(value, 0, list(buffers))

    def do_SystemParametersInfoA(self, action, value, out, flags):
        blob = bytearray(out)
        blob[280:340] = self.logfont
        return self.reply("SystemParametersInfoA", 1, [bytes(blob)])

    def do_CreateCompatibleDC(self, handle):
        return self.reply("CreateCompatibleDC", next(self.handles))

    def do_CreateFontIndirectA(self, record):
        self.records.append(bytes(record))
        self.font_height = struct.unpack_from("<i", record, 0)[0]
        return self.reply("CreateFontIndirectA", next(self.handles))

    def do_SelectObject(self, dc, obj):
        return self.reply("SelectObject", 0x3F0)

    def do_GetTextExtentPoint32A(self, dc, text, count, out):
        size = struct.pack("<ii", ADVANCE * count, HEIGHT_OF[self.font_height])
        return self.reply("GetTextExtentPoint32A", 1, [size])

    def do_CreateBitmap(self, width, height, planes, bits, colours):
        return self.reply("CreateBitmap", next(self.handles))

    def do_GetDIBits(self, dc, bmp, start, lines, out, info, usage):
        width, height = struct.unpack_from("<ii", info, 4)
        cy = -height
        row_bytes = (width + 31) // 32 * 4
        pixels = self.pixels or b"\xff" * (cy * row_bytes)
        copied = cy if self.copied is None else self.copied
        return self.reply("GetDIBits", copied, [pixels[: out.size], info])


@pytest.fixture
def guest():
    return GdiGuest()


def names(guest):
    return [name for name, _ in guest.calls]


def test_the_gdi_calls_run_in_the_order_of_the_design(guest):
    text_mask.line_mask(guest, {}, "Hi", 8, False)
    assert names(guest) == [
        "SystemParametersInfoA",
        "CreateCompatibleDC",
        "CreateFontIndirectA",
        "SelectObject",
        "GetTextExtentPoint32A",
        "CreateBitmap",
        "SelectObject",
        "PatBlt",
        "TextOutA",
        "SelectObject",
        "GetDIBits",
        "SelectObject",
        "DeleteObject",
        "DeleteObject",
        "DeleteDC",
    ]


def test_a_failing_create_bitmap_raises_guest_error_and_still_runs_the_cleanup_calls(
    guest,
):
    guest.fail = "CreateBitmap"
    with pytest.raises(GuestError, match=r"CreateBitmap returned 0 \(error 87\)"):
        text_mask.line_mask(guest, {}, "Hi", 8, False)
    after = names(guest)[names(guest).index("CreateBitmap") + 1 :]
    assert after == ["SelectObject", "DeleteObject", "DeleteDC"]


def test_a_line_drawn_twice_in_one_render_costs_one_round_trip(guest):
    cache = {}
    text_mask.line_mask(guest, cache, "Hi", 8, False)
    count = len(guest.calls)
    text_mask.line_mask(guest, cache, "Hi", 8, False)
    assert len(guest.calls) == count


def test_a_different_font_size_or_weight_costs_another_round_trip(guest):
    cache = {}
    text_mask.line_mask(guest, cache, "Hi", 8, False)
    text_mask.line_mask(guest, cache, "Hi", 8, True)
    text_mask.line_mask(guest, cache, "Hi", 10, False)
    assert names(guest).count("GetDIBits") == 3


def test_the_metrics_are_read_once_per_render_not_once_per_line(guest):
    cache = {}
    text_mask.line_mask(guest, cache, "Hi", 8, False)
    text_mask.line_mask(guest, cache, "Bye", 8, False)
    assert names(guest).count("SystemParametersInfoA") == 1


def test_the_logfont_copy_sets_height_width_and_weight_at_the_design_offsets(guest):
    text_mask.line_mask(guest, {}, "Hi", 8, False)
    regular = guest.records[-1]
    assert struct.unpack_from("<i", regular, 0)[0] == -11
    assert struct.unpack_from("<i", regular, 4)[0] == 0
    assert struct.unpack_from("<i", regular, 16)[0] == 400
    assert regular[8:16] == LOGFONT[8:16] and regular[20:] == LOGFONT[20:]

    text_mask.line_mask(guest, {}, "Hi", 24, True)
    bold = guest.records[-1]
    assert struct.unpack_from("<i", bold, 0)[0] == -32
    assert struct.unpack_from("<i", bold, 16)[0] == 700


def test_one_get_dibits_per_line_with_a_buffer_of_cy_times_row_bytes(guest):
    text_mask.line_mask(guest, {}, "Hi", 8, False)
    args = [args for name, args in guest.calls if name == "GetDIBits"]
    assert len(args) == 1
    out = args[0][4]
    assert isinstance(out, Out)
    # 12 pixels wide is 4 bytes a row, 13 rows high.
    assert out.size == 13 * 4


def test_a_line_wider_than_one_read_raises_usage_error_before_get_dibits(guest):
    with pytest.raises(UsageError, match="at most 1760"):
        text_mask.line_mask(guest, {}, "M" * 1000, 24, False)
    assert "GetDIBits" not in names(guest)


def test_a_zero_bit_is_ink_in_the_mask(guest):
    data = bytearray(b"\xff" * 52)  # 13 rows of 4 bytes, all white
    data[0] = 0x7F  # the leftmost pixel of row 0 is bit 7: a 0 bit
    guest.pixels = bytes(data)
    mask = text_mask.line_mask(guest, {}, "Hi", 8, False)
    assert mask.rows[0][0] == 1
    assert mask.rows[0][1] == 0
    assert mask.height == 13
    assert mask.width == 12


def test_a_short_get_dibits_reply_raises_guest_error_naming_the_line(guest):
    guest.copied = 5
    with pytest.raises(
        GuestError, match="GetDIBits returned 5 of 13 lines for line 'Hi'"
    ):
        text_mask.line_mask(guest, {}, "Hi", 8, False)


def test_stage_one_opens_no_window(guest):
    text_mask.line_mask(guest, {}, "Hi", 8, False)
    assert not any("Window" in name for name in names(guest))
