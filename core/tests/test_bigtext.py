"""BigText: its checks, its attach, and how it saves and loads, on a stand-in guest."""

import re
import struct
import warnings
from pathlib import Path

import pytest
from art98.actions.apps import APPS
from art98.actions.programs import BigText
from art98.actions.programs.picture import Picture
from art98.anim import Scene
from art98.base import bigtext_image
from art98.base.bigtext_image import LineMask
from art98.base.space import DesktopSpace, Metrics, PlacementWarning
from art98.errors import UsageError
from art98.guest import guestfiles, text_mask, win32
from art98.guest.bridge import CallResult
from art98.guest.guestfiles import check_bmp
from art98.state import load_state
from test_anim import FakeVideo
from test_picture import GuestWithFiles, Session, run


class BigTextGuest(GuestWithFiles):
    """Adds the window frame of WS_OVERLAPPEDWINDOW: 8 pixels across and 27 down, as
    measured at every depth (design section 12)."""

    def do_AdjustWindowRectEx(self, rect, style, menu, ex):
        left, top, right, bottom = struct.unpack("<iiii", rect)
        framed = (left - 4, top - 13, right + 4, bottom + 14)
        return CallResult(1, 0, [struct.pack("<iiii", *framed)])


def fake_line_mask(guest, cache, text, font_size, bold):
    """A stand-in for stage 1: one ink column per character, two rows high."""
    key = (text, font_size, bold)
    if key not in cache:
        cache[key] = LineMask(height=2, rows=(b"\x01" * len(text), b"\x00" * len(text)))
    return cache[key]


@pytest.fixture(autouse=True)
def fake_viewer_and_text_mask(monkeypatch):
    monkeypatch.setattr(guestfiles, "viewer", lambda: b"MZ view")
    monkeypatch.setattr(text_mask, "line_mask", fake_line_mask)


@pytest.fixture
def guest():
    return BigTextGuest()


def run_big(guest, *args, **kwargs):
    """Run a scene that adds one BigText; return the scene and the BigText."""
    made = {}

    class Shows(Scene):
        def construct(self):
            made["big"] = BigText(*args, **kwargs)
            self.add(made["big"], id="big")

    scene, _ = run(guest, Shows)
    return scene, made["big"]


REFUSALS = [
    ({"text": 5}, "BigText text must be a str, not int"),
    ({"text": ""}, "BigText text has no characters to show"),
    ({"text": "\n\n"}, "BigText text has no characters to show"),
    (
        {"text": "a\rb"},
        "BigText text has a bare carriage return (U+000D): use \\n or \\r\\n for a line break",
    ),
    (
        {"text": "a\x01b"},
        (
            "BigText text has a control character (U+0001): only printable characters "
            "and line breaks are allowed"
        ),
    ),
    (
        {"text": "a\x7fb"},
        (
            "BigText text has a control character (U+007F): only printable characters "
            "and line breaks are allowed"
        ),
    ),
    (
        {"text": "a\u0100"},
        (
            "BigText text has '\u0100', which Windows 1252 can't hold: use printable "
            "Windows-1252 characters"
        ),
    ),
    (
        {"text": "x", "font_size": 9},
        "BigText font_size 9 is not a size MS Sans Serif has: use one of 8, 10, 12, 14, 18 or 24",
    ),
    (
        {"text": "x", "font_size": 8.0},
        "BigText font_size 8.0 is not a size MS Sans Serif has",
    ),
    (
        {"text": "x", "font_scale": 0},
        "BigText font_scale 0 must be a whole number from 1: use an int such as 6",
    ),
    ({"text": "x", "font_scale": -2}, "BigText font_scale -2 must be a whole number"),
    ({"text": "x", "bold": "yes"}, "BigText bold 'yes' must be True or False"),
    (
        {"text": "\nabc"},
        (
            "BigText's window title would be the first line of text, which is empty: "
            "pass title= to name the window"
        ),
    ),
    (
        {"text": "x", "title": ""},
        "BigText title is empty: pass a title that is not empty",
    ),
    (
        {"text": "x", "title": 'a"b'},
        (
            "BigText title 'a\"b' can't be a window title: it has a double quote. "
            "Pass title= to change it"
        ),
    ),
]


@pytest.mark.parametrize(("kwargs", "message"), REFUSALS)
def test_every_refusal_in_the_table_raises_usage_error_with_its_message(
    kwargs, message
):
    text = kwargs.pop("text")
    with pytest.raises(UsageError, match=re.escape(message)):
        BigText(text, **kwargs)


def test_a_refused_argument_leaves_no_window_on_the_guest(guest):
    class Refused(Scene):
        def construct(self):
            BigText("x", font_scale=0)

    with pytest.raises(UsageError):
        run(guest, Refused)
    assert guest.spawned == []


def test_a_bold_that_is_not_a_bool_is_refused():
    with pytest.raises(UsageError, match="bold 1 must be True or False"):
        BigText("x", bold=1)


def test_a_font_scale_that_is_a_float_is_refused_even_at_six_point_zero():
    with pytest.raises(UsageError, match="font_scale 6.0 must be a whole number"):
        BigText("x", font_scale=6.0)


def test_a_bare_carriage_return_is_refused_by_name():
    with pytest.raises(UsageError, match="bare carriage return"):
        BigText("one\rtwo")


def test_a_text_of_only_line_breaks_is_refused():
    with pytest.raises(UsageError, match="no characters to show"):
        BigText("\r\n\r\n")


def test_lf_and_crlf_split_the_same_way():
    from art98.actions.programs.bigtext import split_lines

    assert split_lines("a\nb") == ("a", "b")
    assert split_lines("a\r\nb") == ("a", "b")


def test_a_trailing_line_break_gives_an_empty_last_line():
    from art98.actions.programs.bigtext import split_lines

    assert split_lines("a\n") == ("a", "")


def test_the_default_title_is_the_first_line_of_text():
    assert BigText("Hello\nthere").title_text == "Hello"


def test_an_empty_first_line_needs_a_title_and_says_so():
    with pytest.raises(UsageError, match="pass title= to name the window"):
        BigText("\nabc")
    assert BigText("\nabc", title="Named").title_text == "Named"


def test_an_empty_given_title_is_refused():
    with pytest.raises(UsageError, match="title is empty"):
        BigText("x", title="")


def test_a_long_title_is_allowed():
    big = BigText("x", title="A" * 200)
    assert big.title_text == "A" * 200


def test_the_default_position_is_one_hundred_by_one_hundred():
    assert BigText("x")._at == (100, 100)


def test_font_scale_defaults_to_one():
    assert BigText("x")._font_scale == 1


def test_attach_sets_the_image_name_and_bytes_together(guest):
    _scene, big = run_big(guest, "x", font_scale=6)
    assert big.image == Path("bigtext.bmp")
    assert check_bmp(big._image_data) == big.image_size
    assert big.image_size == (30, 36)


def test_source_stays_none_so_the_scene_records_no_dependency(guest):
    scene, big = run_big(guest, "x")
    assert big.source is None
    assert scene._deps == {}


def test_the_window_is_sized_to_the_bmp_plus_the_frame(guest):
    run_big(guest, "x", font_scale=6)
    # The 30 by 36 picture plus the 8 by 27 frame, opened at the default (100, 100).
    assert any(" 100 100 38 63 " in command for command in guest.spawned)


def test_a_narrow_window_is_raised_to_the_minimum_track_size(guest, monkeypatch):
    monkeypatch.setattr(win32, "frame_size", lambda guest, width, height: (56, 199))

    class Narrow(Scene):
        def calibrate(self):
            self.space = DesktopSpace(
                (800, 600),
                (0, 0, 800, 572),
                Metrics(min_track=(112, 27)),
            )

        def construct(self):
            self.add(BigText("x"))

    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        run(guest, Narrow)
    assert not [w for w in seen if issubclass(w.category, PlacementWarning)]
    assert any("100 100 112 199" in command for command in guest.spawned)


def test_a_window_bigger_than_the_work_area_is_refused_and_no_window_opens(
    guest, monkeypatch
):
    monkeypatch.setattr(win32, "frame_size", lambda guest, width, height: (900, 300))
    with pytest.raises(UsageError) as caught:
        run_big(guest, "x")
    assert str(caught.value) == (
        "the big text window needs 900x300 pixels, but the work area is 800x572: "
        "lower font_scale or shorten the text"
    )
    assert guest.spawned == []


def test_the_apps_table_has_no_bigtext_entry():
    assert set(APPS) == {"picture", "notepad"}


def test_get_state_writes_a_picture_entry_with_bigtext_bmp(guest, tmp_path):
    scene, big = run_big(guest, "x")
    state = scene.get_state(tmp_path / "capture.json")
    window = state.windows[0]
    assert window.app == "picture"
    assert window.open.path.name == "bigtext.bmp"
    assert check_bmp(window.open.data) == big.image_size


def test_load_state_reads_a_saved_bigtext_as_a_picture(guest, tmp_path):
    scene, _ = run_big(guest, "x")
    path = tmp_path / "capture.json"
    scene.get_state(path)
    window = load_state(path).windows[0]
    loaded = APPS[window.app].from_state(window)
    assert type(loaded) is Picture


def test_scene_add_records_no_dependency_for_a_bigtext(guest):
    scene, _ = run_big(guest, "x")
    assert scene._deps == {}


def test_scene_run_leaves_the_line_mask_cache_empty_after_an_error(guest):
    seen = {}

    class Breaks(Scene):
        def construct(self):
            self.add(BigText("x"))
            seen["filled"] = len(self._line_masks)
            raise RuntimeError("the scene broke")

    scene = Breaks()
    with pytest.raises(RuntimeError, match="the scene broke"):
        scene.run(Session(guest), FakeVideo(guest))
    assert seen["filled"] > 0
    assert scene._line_masks == {}


def test_a_too_big_scale_is_refused_before_the_bitmap_is_built(guest, monkeypatch):
    def built(*args):
        raise AssertionError("make_bmp ran before the work area check")

    monkeypatch.setattr(bigtext_image, "make_bmp", built)
    with pytest.raises(UsageError, match="the big text window needs 1032x2051 pixels"):
        run_big(guest, "x", font_scale=1000)
    assert guest.spawned == []


def test_a_whole_number_subclass_is_accepted_as_a_font_size_and_scale():
    class Points(int):
        pass

    big = BigText("x", font_size=Points(18), font_scale=Points(2))
    assert (big._font_size, big._font_scale) == (18, 2)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"font_size": True}, "BigText font_size True is not a size"),
        ({"font_scale": True}, "BigText font_scale True must be a whole number"),
    ],
)
def test_a_bool_is_refused_as_a_font_size_or_scale(kwargs, message):
    with pytest.raises(UsageError, match=re.escape(message)):
        BigText("x", **kwargs)
