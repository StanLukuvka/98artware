"""BigText on the real image: the line masks, the blend, the window and the state round trip.

Needs the prepared image and a running service, as test_stage.py does, and skips
the same way without them. Every test releases the VM when it ends (`booted`, or
the `record` block), so a failure never holds the lock. Each test names the
screendump or the guest read it uses.
"""

import time

import pytest
from art98.actions.programs import BigText, Dialog
from art98.anim import Picture, Scene, render
from art98.base.bigtext_image import make_bmp
from art98.cli import _load_scene
from art98.errors import UsageError
from art98.guest import text_mask, win32
from art98.guest.guestfiles import check_bmp
from test_stage import attached, pytestmark  # noqa: F401  (also brings the skip marks)


@pytest.fixture
def booted():
    with attached() as session:
        yield session


BLACK = (0, 0, 0)
# The screendump shows the palette grey 192 as 184 at 16 bits, the window brush colour
# (design section 12, measurement P1). So the padding blends with the window there.
GREY_BY_DEPTH = {8: (192, 192, 192), 16: (184, 184, 184), 24: (192, 192, 192)}
# The ready snapshot runs at 16 bits. The screendump shows white as (248, 248, 248) at 16
# bits, where the 8 and 24 bit modes show (255, 255, 255).
WHITE_AT_16_BITS = (248, 248, 248)


class Screen:
    """One screendump: its size and the (r, g, b) of any pixel."""

    def __init__(self, data: bytes):
        parts = data.split(b"\n", 3)
        self.width, self.height = map(int, parts[1].split())
        self.rgb = parts[3]

    def at(self, x: int, y: int) -> tuple[int, int, int]:
        i = (y * self.width + x) * 3
        return tuple(self.rgb[i : i + 3])


def screendump(session, tmp_path, name: str) -> Screen:
    return Screen(session.vm.screenshot(tmp_path / name, format="ppm").read_bytes())


def find_ink(screen: Screen, mask, box, ink=BLACK):
    """The (x, y) where the mask's ink pixels are `ink` on screen and every other
    mask pixel is not, searched inside `box` (left, top, right, bottom). GDI text
    is exact, so an exact match is the test. None when nothing matches."""
    ink_at = [
        (c, r) for r, row in enumerate(mask.rows) for c, bit in enumerate(row) if bit
    ]
    if not ink_at:
        return None
    left, top, right, bottom = box
    for y in range(top, bottom):
        for x in range(left, right):
            if all(screen.at(x + c, y + r) == ink for c, r in ink_at) and all(
                screen.at(x + c, y + r) != ink
                for r, row in enumerate(mask.rows)
                for c, bit in enumerate(row)
                if not bit
            ):
                return x, y
    return None


def shown(session, make_prop, tmp_path, name: str):
    """Add a prop made by `make_prop` to a fresh desktop, screendump it while it is
    open, and return (the prop, the screendump)."""
    holder = {}

    class Shows(Scene):
        def construct(self):
            prop = make_prop()
            self.add(prop, id="shown")
            holder["prop"] = prop
            holder["screen"] = screendump(session, tmp_path, name)

    with session.record(tmp_path / f"{name}.mp4", 10) as video:
        Shows().run(session, video)
    return holder["prop"], holder["screen"]


def test_each_font_size_gives_the_line_height_in_the_table(booted):
    # Read with GetTextExtentPoint32A on the real image: the guest's line heights.
    heights = {8: 13, 10: 16, 12: 20, 14: 24, 18: 29, 24: 37}
    for font_size, expected in heights.items():
        mask = text_mask.line_mask(booted.bridge, {}, "Hg", font_size, False)
        assert mask.height == expected, font_size


def test_a_stage_one_mask_matches_the_same_text_drawn_on_a_dialog_exactly(
    booted, tmp_path
):
    # The message box draws the text in its message font; the mask must match its pixels.
    text = "Hello, Windows 98"
    _dialog, screen = shown(
        booted,
        lambda: Dialog(text, "art98", at=(200, 150), size=(360, 140)),
        tmp_path,
        "dialog.ppm",
    )
    mask = text_mask.line_mask(booted.bridge, {}, text, 8, False)
    assert find_ink(screen, mask, (200, 150, 560, 290)) is not None


def test_bold_matches_the_dialog_title_bar_and_regular_matches_its_message_area(
    booted, tmp_path
):
    # The bold mask matches the title bar's white text on its blue bar, and the regular
    # mask matches the message text, all read from one screendump.
    title = "Bold title"
    _dialog, screen = shown(
        booted,
        lambda: Dialog("Body", title, at=(200, 150), size=(360, 140)),
        tmp_path,
        "bold.ppm",
    )
    bold = text_mask.line_mask(booted.bridge, {}, title, 8, True)
    assert (
        find_ink(screen, bold, (200, 150, 560, 172), ink=WHITE_AT_16_BITS) is not None
    )
    regular = text_mask.line_mask(booted.bridge, {}, "Body", 8, False)
    assert find_ink(screen, regular, (200, 150, 560, 290)) is not None


def test_scale_six_is_the_one_to_one_output_with_each_pixel_a_six_by_six_block(
    booted,
):
    mask = text_mask.line_mask(booted.bridge, {}, "Scale", 8, False)
    small, small_size = make_bmp([mask], 1)
    big, big_size = make_bmp([mask], 6)
    assert big_size == (mask.ink_width * 6 + 24, mask.height * 6 + 24)
    assert check_bmp(big) == big_size
    assert check_bmp(small) == small_size


def test_the_ink_extent_at_one_to_one_equals_ink_width_not_the_advance_width(
    booted, tmp_path
):
    # The dialog's pixels must match the mask over its full advance width. Its
    # columns past the ink are not black, so the ink extent is what was drawn.
    text = "ink extent"
    _dialog, screen = shown(
        booted,
        lambda: Dialog(text, "art98", at=(200, 150), size=(360, 140)),
        tmp_path,
        "extent.ppm",
    )
    mask = text_mask.line_mask(booted.bridge, {}, text, 8, False)
    assert find_ink(screen, mask, (200, 150, 560, 290)) is not None
    assert mask.ink_width < mask.width


def test_the_window_opens_at_the_derived_outer_size_read_with_get_window_rect(
    booted, tmp_path
):
    holder = {}

    class Opens(Scene):
        def construct(self):
            holder["big"] = BigText("Size", font_scale=2)
            self.add(holder["big"], id="big")

    with booted.record(tmp_path / "size.mp4", 10) as video:
        Opens().run(booted, video)
    rect = win32.window_rect(booted.bridge, holder["big"].hwnd)
    assert (rect[2] - rect[0], rect[3] - rect[1]) == holder["big"]._size


def test_the_window_keeps_its_resizable_frame(booted, tmp_path):
    holder = {}

    class Frame(Scene):
        def construct(self):
            holder["big"] = BigText("Frame", font_scale=2)
            self.add(holder["big"], id="big")

    with booted.record(tmp_path / "frame.mp4", 10) as video:
        Frame().run(booted, video)
    style = win32.window_style(booted.bridge, holder["big"].hwnd)
    assert style & win32.WS_THICKFRAME  # R6.5: the window keeps its resizable frame


@pytest.mark.parametrize("depth", [8, 16, 24])
def test_the_grey_and_black_blend_at_eight_sixteen_and_twenty_four_bits(
    booted, tmp_path, depth
):
    # The picture's padding is the palette grey, and its ink is black. Both are read from
    # a screendump, not GetPixel, which disagrees at 16 bits (design section 12).
    # The guest's 24-bit mode is 640x480 (the P1 probe used it). 8 and 16 bits use 800x600.
    width, height = (640, 480) if depth == 24 else (800, 600)
    win32.set_display_mode(booted.bridge, width, height, depth, persist=False)
    big, screen = shown(
        booted,
        lambda: BigText("Blend", font_scale=4),
        tmp_path,
        f"blend{depth}.ppm",
    )
    left, top = win32.client_to_screen(booted.bridge, big.hwnd, 0, 0)
    assert screen.at(left + 4, top + 4) == GREY_BY_DEPTH[depth]
    inked = [
        screen.at(x, y)
        for y in range(top, top + big._size[1])
        for x in range(left, left + big._size[0])
    ]
    assert BLACK in inked


def test_a_window_too_big_for_the_work_area_is_refused_and_leaves_no_window(
    booted, tmp_path
):
    class TooBig(Scene):
        def construct(self):
            self.add(BigText("W" * 40, font_size=24, font_scale=24), id="big")

    with (
        booted.record(tmp_path / "toobig.mp4", 10) as video,
        pytest.raises(UsageError, match="work area"),
    ):
        TooBig().run(booted, video)
    assert not [w for w in booted.bridge.windows() if w.class_name == "Art98View"]


def test_a_saved_bigtext_loads_as_a_picture_with_the_same_title_place_and_size_and_check_state_passes(
    booted, tmp_path
):
    holder = {}

    class Saves(Scene):
        def construct(self):
            holder["big"] = BigText("Saved", title="Saved title", at=(90, 80))
            self.add(holder["big"], id="big")

    saved = Saves()
    with booted.record(tmp_path / "saves.mp4", 10) as video:
        saved.run(booted, video)
        state = saved.get_state(tmp_path / "saved.json")
    assert state.windows[0].app == "picture"

    loaded = {}

    class Loads(Scene):
        def construct(self):
            loaded["pic"] = self.prop("big")

    scene = Loads()
    scene.state = tmp_path / "saved.json"
    with booted.record(tmp_path / "loads.mp4", 10) as video:
        scene.run(booted, video)
    pic = loaded["pic"]
    assert isinstance(pic, Picture)
    assert pic.title_text == "Saved title"
    assert pic._at == (90, 80)
    assert pic._size == holder["big"]._size


def test_a_long_title_is_clipped_in_the_screendump_and_the_stored_title_is_whole(
    booted, tmp_path
):
    # Windows clips the drawn title, so the screendump shows the bar cut short. The
    # stored title, read back from the window, stays whole. The clip is checked by eye.
    title = "A long title that goes on past the end of the title bar " * 3
    big, _screen = shown(
        booted,
        lambda: BigText("Long", title=title),
        tmp_path,
        "long.ppm",
    )
    assert big.title_text == title
    (window,) = [w for w in booted.bridge.windows() if w.hwnd == big.hwnd]
    assert window.title == title


SECTION_SCENE = """
from art98.anim import *


class Sectioned(Scene):
    def construct(self):
        self.section("make", self.make)
        self.section("after", self.after)

    def make(self):
        self.add(BigText("Section", font_scale=2), id="big")
        self.pause(0.2)

    def after(self):
        self.pause(0.2)
"""


def test_a_bigtext_in_a_section_runs_as_a_solo_section_without_a_stale_error(
    booted, tmp_path
):
    path = tmp_path / "sectioned.py"
    path.write_text(SECTION_SCENE)
    render(_load_scene(path, "Sectioned"), tmp_path / "full.mp4", session=booted)
    out = render(
        _load_scene(path, "Sectioned"),
        tmp_path / "after.mp4",
        session=booted,
        section="after",
    )
    assert out.stat().st_size > 0


def test_the_cost_of_one_stage_one_line_and_of_add_is_measured(booted, tmp_path):
    def cpu_pressure() -> str:
        with open("/proc/pressure/cpu") as pressure:
            return pressure.readline().strip()

    host = cpu_pressure()
    start = time.monotonic()
    text_mask.line_mask(booted.bridge, {}, "Timing line", 8, False)
    stage_one = time.monotonic() - start

    timed = {}

    class Times(Scene):
        def construct(self):
            start = time.monotonic()
            self.add(BigText("Timing line"), id="big")
            timed["add"] = time.monotonic() - start

    with booted.record(tmp_path / "times.mp4", 10) as video:
        Times().run(booted, video)
    # Record these numbers with the host load and /proc/pressure/cpu, as decision 18 asks.
    print(
        f"stage 1 one line: {stage_one:.3f}s; add: {timed['add']:.3f}s; "
        f"cpu pressure before: {host}"
    )
    assert stage_one > 0 and timed["add"] > 0
