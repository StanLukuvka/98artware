"""The window motion helpers: Hop and Shake. Nothing here needs a VM."""

import math

import pytest
from art98 import UsageError
from art98.actions.window.motions import Hop, Shake, hop_offset
from art98.anim import DOWN, RIGHT, Box, Notepad, linear
from art98.base.space import PlacementWarning
from art98.guest.bridge import CallResult
from test_anim import FakeGuest, FakeSession, FakeVideo, Stage

# Design section 2.3: the hop at 24 fps, 30 guest px, frame k at progress k / 15.
# Columns: frame, offset with the bounce on, offset with it off (guest px, up is positive).
TABLE = [
    (1, 14.87, 14.87),
    (2, 22.50, 22.50),
    (3, 26.42, 26.42),
    (4, 28.44, 28.44),
    (5, 29.47, 29.47),
    (6, 30.00, 30.00),
    (7, 30.00, 30.00),
    (8, 30.00, 30.00),
    (9, 30.00, 30.00),
    (10, 29.77, 29.64),
    (11, 27.20, 26.73),
    (12, 17.93, 18.05),
    (13, -4.00, 0.00),
    (14, -2.00, 0.00),
    (15, 0.00, 0.00),
]

# The measured reference (requirements, "Measured reference"), scaled from video px to
# guest px at the default 30 px hop: rise frames 1 to 6, hang, and fall frames 10 to 12.
REFERENCE = {
    1: 16.36,
    2: 22.50,
    3: 25.91,
    4: 28.64,
    5: 29.32,
    6: 30.00,
    7: 30.00,
    8: 30.00,
    9: 30.00,
    10: 29.32,
    11: 26.59,
    12: 18.41,
}

FPS_24_FRAMES = 15


@pytest.mark.parametrize("frame, bounce_on, bounce_off", TABLE)
def test_the_hop_curve_matches_the_design_table_to_a_hundredth_of_a_pixel(
    frame, bounce_on, bounce_off
):
    progress = frame / FPS_24_FRAMES
    assert hop_offset(progress, 30, True) == pytest.approx(bounce_on, abs=0.01)
    assert hop_offset(progress, 30, False) == pytest.approx(bounce_off, abs=0.01)


def test_the_rise_is_the_exponent_four_fit_to_the_reference():
    def rise(u):
        return 30 * (1 - math.exp(-4 * u)) / (1 - math.exp(-4))

    for frame in range(1, 7):
        assert hop_offset(frame / 15, 30, True) == pytest.approx(
            rise(frame / 15 / 0.4), abs=1e-9
        )


def test_the_fall_exponents_are_the_best_fits_of_the_measured_points():
    # Fall points v = 0.25, 0.5, 0.75 (frames 10 to 12) against the reference.
    fall = {0.25: 29.32, 0.5: 26.59, 0.75: 18.41}

    def squared_error(exponent, bounce):
        total = 0.0
        for v, reference in fall.items():
            if bounce:
                ours = 30 - 34 * v**exponent  # 34 = 30 + the 4 px dip
            else:
                ours = 30 * (1 - v**exponent)
            total += (ours - reference) ** 2
        return total

    grid = [3.2, 3.4, 3.6, 3.8, 4.0]
    assert min(grid, key=lambda e: squared_error(e, True)) == 3.6
    assert min(grid, key=lambda e: squared_error(e, False)) == 3.2


@pytest.mark.parametrize("frame", sorted(REFERENCE))
def test_frames_one_to_twelve_are_within_one_and_a_half_pixels_of_the_reference(frame):
    assert abs(hop_offset(frame / 15, 30, True) - REFERENCE[frame]) <= 1.5


def test_the_fall_dips_four_pixels_below_rest_and_the_landing_comes_back_to_rest():
    assert hop_offset(13 / 15, 30, True) == pytest.approx(-4.0)
    assert hop_offset(14 / 15, 30, True) == pytest.approx(-2.0)
    assert hop_offset(1.0, 30, True) == pytest.approx(0.0)


def test_the_bounce_off_fall_ends_at_rest_and_the_landing_holds_there():
    assert hop_offset(13 / 15, 30, False) == pytest.approx(0.0)
    assert hop_offset(14 / 15, 30, False) == pytest.approx(0.0)
    assert hop_offset(1.0, 30, False) == pytest.approx(0.0)


def test_the_dip_stays_four_pixels_whatever_the_height():
    assert hop_offset(13 / 15, 60, True) == pytest.approx(-4.0)
    assert hop_offset(0.5, 60, True) == pytest.approx(60.0)


def test_the_hop_starts_at_rest():
    assert hop_offset(0.0, 30, True) == pytest.approx(0.0)
    assert hop_offset(0.0, 30, False) == pytest.approx(0.0)


# ---- the Hop animation ----

REST = (92, 88, 692, 499)  # a Notepad window's rect on the stand-in guest


@pytest.fixture
def guest():
    return FakeGuest()


@pytest.fixture
def scene(guest):
    stage = Stage()
    stage.run(FakeSession(guest), FakeVideo(guest))
    guest.calls.clear()
    return stage


def notepad(guest, scene, rect=REST):
    guest.add_window(0x10, "Notepad", rect, pid=7000)
    guest.add_window(0x11, "Edit", (96, 130, 688, 495), parent=0x10)
    pad = Notepad()
    scene.add(pad)
    guest.calls.clear()
    return pad


def record_places(scene, window, monkeypatch):
    """The window's (x, y) after each frame of the next play."""
    places = []
    apply = scene._apply

    def recording():
        apply()
        places.append((window.x, window.y))

    monkeypatch.setattr(scene, "_apply", recording)
    return places


@pytest.mark.parametrize("fps, frame_count", [(24, 15), (30, 19), (60, 38)])
def test_a_hop_takes_the_frames_its_time_needs_at_each_rate(
    guest, scene, fps, frame_count
):
    scene.output_fps = fps
    pad = notepad(guest, scene)
    scene.play(Hop(pad))
    assert scene.recorder.count == frame_count


def test_a_hop_of_one_and_a_quarter_seconds_keeps_the_phases_of_the_default(
    guest, scene, monkeypatch
):
    scene.output_fps = 24
    pad = notepad(guest, scene)
    places = record_places(scene, pad, monkeypatch)
    scene.play(Hop(pad, run_time=1.25))
    assert len(places) == 30
    # Frame 2k of the long hop is at progress k / 15, the same as frame k of the default hop.
    for k in range(1, 16):
        assert places[2 * k - 1][1] == pytest.approx(88 - hop_offset(k / 15, 30, True))


def test_a_hop_never_moves_the_left_edge(guest, scene, monkeypatch):
    pad = notepad(guest, scene)
    places = record_places(scene, pad, monkeypatch)
    scene.play(Hop(pad))
    assert {x for x, _ in places} == {92}


def test_a_hop_ends_at_its_rest_place_to_the_pixel(guest, scene):
    pad = notepad(guest, scene)
    scene.play(Hop(pad))
    assert guest.rects[0x10] == REST
    assert pad.y == 88


def test_a_hop_without_its_bounce_also_ends_at_rest(guest, scene):
    pad = notepad(guest, scene)
    scene.play(Hop(pad, bounce=False))
    assert guest.rects[0x10] == REST


def test_a_hop_refuses_a_rate_func_in_its_constructor(guest, scene):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="run_time"):
        Hop(pad, rate_func=linear)


def test_a_play_refuses_a_rate_func_for_a_hop_and_changes_nothing(guest, scene):
    pad = notepad(guest, scene)
    hop = Hop(pad)
    with pytest.raises(UsageError, match="run_time"):
        scene.play(hop, rate_func=linear)
    assert scene.recorder.count == 0
    assert hop.run_time == 0.625
    assert pad.y == 88
    assert guest.named("SetWindowPos") == []


def test_a_hop_refuses_a_plain_box_because_it_needs_a_window(scene):
    with pytest.raises(UsageError, match="needs a window"):
        Hop(Box(0, 0, 100, 50))


def test_a_hop_refuses_a_minimized_window_and_says_to_restore_it(guest, scene):
    pad = notepad(guest, scene)
    guest.iconic.add(0x10)
    with pytest.raises(UsageError, match="restore"):
        scene.play(Hop(pad))


@pytest.mark.parametrize("height", [0, -5])
def test_a_hop_refuses_a_height_of_zero_or_less(guest, scene, height):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="height"):
        Hop(pad, height=height)


def test_a_hop_near_the_top_of_the_work_area_is_neither_clamped_nor_refused(
    guest, scene
):
    pad = notepad(guest, scene, rect=(92, 5, 692, 416))
    scene.play(Hop(pad))
    assert guest.rects[0x10] == (92, 5, 692, 416)


def test_a_hop_and_a_resize_of_one_window_share_a_play(guest, scene):
    pad = notepad(guest, scene)
    scene.play(Hop(pad), pad.animate.resize(300, 200))
    assert guest.rects[0x10] == (92, 88, 392, 288)


def test_a_hop_and_a_shift_of_one_window_are_refused(guest, scene):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="both drive x of Notepad"):
        scene.play(Hop(pad), pad.animate.shift(10 * RIGHT))


def test_a_place_the_guest_does_not_give_is_reported_when_the_hop_settles(
    guest, scene, monkeypatch
):
    pad = notepad(guest, scene)
    place = guest.do_SetWindowPos

    def five_pixels_lower(hwnd, after, x, y, width, height, flags):
        place(hwnd, after, x, y + 5, width, height, flags)  # the guest's own choice
        return CallResult(1, 0, [])

    monkeypatch.setattr(guest, "do_SetWindowPos", five_pixels_lower)
    with pytest.warns(PlacementWarning, match="gave"):
        scene.play(Hop(pad))


# ---- the Shake animation ----


@pytest.mark.parametrize("fps, frame_count", [(24, 14), (30, 18), (60, 36)])
def test_a_shake_takes_the_frames_its_time_needs_at_each_rate(
    guest, scene, fps, frame_count
):
    scene.output_fps = fps
    pad = notepad(guest, scene)
    scene.play(Shake(pad))
    assert scene.recorder.count == frame_count


def test_a_shake_ends_exactly_at_rest(guest, scene):
    pad = notepad(guest, scene)
    scene.play(Shake(pad, amplitude=8))
    assert guest.rects[0x10] == REST


def test_the_same_seed_gives_the_same_shake_and_another_seed_a_different_one(
    guest, scene, monkeypatch
):
    pad = notepad(guest, scene)
    first = record_places(scene, pad, monkeypatch)
    scene.play(Shake(pad, seed=5))
    again = list(first)
    first.clear()
    scene.play(Shake(pad, seed=5))
    assert first == again
    first.clear()
    scene.play(Shake(pad, seed=6))
    assert first != again


def test_every_shake_offset_is_within_the_amplitude(guest, scene, monkeypatch):
    pad = notepad(guest, scene)
    places = record_places(scene, pad, monkeypatch)
    scene.play(Shake(pad, amplitude=3))
    assert all(abs(x - 92) <= 3 and abs(y - 88) <= 3 for x, y in places)


def test_a_shake_at_the_top_left_corner_stays_inside_the_work_area(
    guest, scene, monkeypatch
):
    left, top, _, _ = scene.work_area
    pad = notepad(guest, scene, rect=(left, top, left + 600, top + 411))
    places = record_places(scene, pad, monkeypatch)
    scene.play(Shake(pad, amplitude=8))
    assert min(x for x, _ in places) >= left
    assert min(y for _, y in places) >= top


def test_a_shake_at_the_bottom_right_corner_stays_inside_the_work_area(
    guest, scene, monkeypatch
):
    _, _, right, bottom = scene.work_area
    pad = notepad(guest, scene, rect=(right - 600, bottom - 411, right, bottom))
    places = record_places(scene, pad, monkeypatch)
    scene.play(Shake(pad, amplitude=8))
    assert max(x for x, _ in places) <= right - 600
    assert max(y for _, y in places) <= bottom - 411


def test_a_shake_on_the_x_axis_never_changes_y(guest, scene, monkeypatch):
    pad = notepad(guest, scene)
    places = record_places(scene, pad, monkeypatch)
    scene.play(Shake(pad, axes="x"))
    assert {y for _, y in places} == {88}
    assert len({x for x, _ in places}) > 1


def test_a_shake_declares_the_fields_its_axes_move(scene, guest):
    pad = notepad(guest, scene)
    assert Shake(pad, axes="x").fields == {"x"}
    assert Shake(pad, axes="y").fields == {"y"}
    assert Shake(pad).fields == {"x", "y"}


@pytest.mark.parametrize("amplitude", [0, -2])
def test_a_shake_refuses_an_amplitude_of_zero_or_less(guest, scene, amplitude):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="whole number of guest px, 1 or more"):
        Shake(pad, amplitude=amplitude)


@pytest.mark.parametrize("amplitude", [2.5, 3.0])
def test_a_shake_refuses_a_float_amplitude_when_it_is_built(guest, scene, amplitude):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="whole number of guest px"):
        Shake(pad, amplitude=amplitude)


def test_a_shake_refuses_a_bool_amplitude_when_it_is_built(guest, scene):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="whole number of guest px"):
        Shake(pad, amplitude=True)


@pytest.mark.parametrize("axes", ["z", "yx", ""])
def test_a_shake_refuses_an_unknown_axis(guest, scene, axes):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="axes"):
        Shake(pad, axes=axes)


def test_a_shake_refuses_a_window_that_starts_outside_the_work_area(guest, scene):
    pad = notepad(guest, scene, rect=(-10, 88, 590, 499))
    with pytest.raises(UsageError, match="work area"):
        scene.play(Shake(pad))


def test_a_shake_refuses_a_plain_box(scene):
    with pytest.raises(UsageError, match="needs a window"):
        Shake(Box(0, 0, 100, 50))


def test_a_shake_refuses_a_negative_duration(guest, scene):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="duration"):
        Shake(pad, duration=-1)


def test_a_shake_accepts_a_rate_func_and_a_constant_one_holds_it_at_rest(
    guest, scene, monkeypatch
):
    pad = notepad(guest, scene)
    places = record_places(scene, pad, monkeypatch)
    scene.play(Shake(pad, rate_func=lambda t: 0.0))
    assert set(places) == {(92, 88)}


def test_a_shake_with_a_longer_run_time_has_more_frames(guest, scene):
    scene.output_fps = 24
    pad = notepad(guest, scene)
    scene.play(Shake(pad, duration=1.0))
    assert scene.recorder.count == 24


def test_a_shake_on_x_and_a_shift_on_y_share_a_play(guest, scene):
    pad = notepad(guest, scene)
    scene.play(Shake(pad, axes="x"), pad.animate.shift(10 * DOWN))
    assert guest.rects[0x10] == (92, 98, 692, 509)


def test_a_shake_refuses_a_minimized_window_and_says_to_restore_it(guest, scene):
    pad = notepad(guest, scene)
    guest.iconic.add(0x10)
    with pytest.raises(UsageError, match="restore"):
        scene.play(Shake(pad))


# ---- the public names ----


def test_art98_anim_exposes_the_two_motions_under_their_names():
    import art98.anim as anim_module

    assert anim_module.Hop is Hop
    assert anim_module.Shake is Shake


def test_each_motion_name_is_listed_in_art98_anim_all():
    import art98.anim as anim_module

    assert {"Hop", "Shake"} <= set(anim_module.__all__)


@pytest.mark.parametrize("height", [math.nan, math.inf, -math.inf])
def test_a_hop_refuses_a_height_that_is_not_a_finite_number(guest, scene, height):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="finite"):
        Hop(pad, height=height)


def test_a_shake_refuses_both_duration_and_run_time(guest, scene):
    pad = notepad(guest, scene)
    with pytest.raises(UsageError, match="duration or run_time, not both"):
        Shake(pad, duration=0.5, run_time=0.5)


def test_a_shake_takes_run_time_alone(guest, scene):
    pad = notepad(guest, scene)
    assert Shake(pad, run_time=0.25).run_time == 0.25
