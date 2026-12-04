"""The prepared image itself, on the long-lived VM service.

These need a finished work folder (ART98_TEST_WORK, else work/ in the checkout)
and a running service: `art98 vm start`. Without one they skip. The service
serves one render at a time, so every test releases its session when it ends
(a `with attach()` or the `booted` fixture); a failure never holds the lock.
"""

import os
from contextlib import ExitStack, contextmanager
from pathlib import Path

import pytest
from art98.container import service
from art98.desktop import Desktop
from art98.guest import win32
from art98.settings import load

HERE = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("ART98_TEST_WORK") or HERE / "work")
MVP = HERE / "recipes" / "scenes" / "mvp" / "mvp.py"
BLANK_START = HERE / "recipes" / "scenes" / "blank_start" / "blank_start.py"
SETTINGS = load(WORK)

pytestmark = [
    pytest.mark.stage,
    pytest.mark.skipif(
        not (WORK / "image.json").exists(), reason=f"no prepared image in {WORK}"
    ),
]


@contextmanager
def attached(**options):
    """service.attach, but a service that is not running skips the test."""
    with ExitStack() as stack:
        try:
            session = stack.enter_context(service.attach(SETTINGS, **options))
        except service.NotRunning as error:
            pytest.skip(str(error))
        yield session


@pytest.fixture
def booted():
    with attached() as session:
        yield session


def test_the_desktop_answers_shows_and_reverts(booted, tmp_path):
    bridge, vm = booted.bridge, booted.vm
    assert bridge.ping() > 0
    assert any(name.endswith("EXPLORER.EXE") for _, name in bridge.processes())
    shot = vm.screenshot(tmp_path / "shot.ppm", format="ppm").read_bytes()
    assert shot.startswith(b"P6\n800 600\n255\n") and len(shot) == 800 * 600 * 3 + 15
    vm.send_keys("ctrl", "esc")
    bridge.sync()
    booted.revert()
    assert bridge.ping() > 0


def test_frames_record_to_a_video(booted, tmp_path):
    with booted.record(tmp_path / "clip.mp4", 10) as video:
        for _ in range(5):
            video.frame()
    assert video.count == 5 and (tmp_path / "clip.mp4").stat().st_size > 0


def test_a_scene_renders(booted, tmp_path):
    from art98.anim import render
    from art98.cli import _load_scene

    out = render(_load_scene(MVP, "Mvp"), tmp_path / "mvp.mp4", session=booted)
    assert out.stat().st_size > 10_000


def test_the_proof_scene_renders(booted, tmp_path):
    from art98.anim import render
    from art98.cli import _load_scene

    out = render(
        _load_scene(BLANK_START, "BlankStart"),
        tmp_path / "blank_start.mp4",
        session=booted,
    )
    assert out.stat().st_size > 10_000
    assert [(tmp_path / f"blank_start-0{n}.mp4").exists() for n in (1, 2, 3)] == [
        True
    ] * 3


def test_disc_insert_revert_insert(booted):
    from art98.guest import disc, win32

    data = bytes(range(256)) * 100

    def attrs(session):
        drive = disc.cd_drive(session.bridge)
        return session.bridge.kernel32.GetFileAttributesA(drive + "WALL0001.BMP").value

    session = booted
    session.attach_disc({"WALL0001.BMP": data})
    path = disc.wait_for_disc(session.bridge, "WALL0001.BMP")
    assert session.bridge.get_file(path) == data
    session.revert()
    assert attrs(session) == win32.INVALID_FILE_ATTRIBUTES
    session.attach_disc({"WALL0001.BMP": data})
    path = disc.wait_for_disc(session.bridge, "WALL0001.BMP")
    assert session.bridge.get_file(path) == data


def _pixel(session, tmp_path, x, y):
    return _pixels(session, tmp_path, [(x, y)])[0]


def _pixels(session, tmp_path, points):
    """The colours at several (x, y) points, all read from one screenshot."""
    data = session.vm.screenshot(tmp_path / "px.ppm", format="ppm").read_bytes()
    head, rest = data.split(b"\n255\n", 1)
    width = int(head.split()[1])
    return [
        tuple(rest[(y * width + x) * 3 : (y * width + x) * 3 + 3]) for x, y in points
    ]


def test_backdrop_colour_reads_back(booted, tmp_path):
    from art98 import desktop
    from art98.guest import win32

    rgb = (200, 10, 30)
    session = booted
    guest = session.bridge
    desktop.apply_desktop(guest, desktop.BLANK_DESKTOP_PARTS)
    desktop.set_colour(guest, rgb)
    guest.sync()
    assert guest.user32.GetSysColor(1).value & 0xFFFFFF == win32.colourref(rgb)
    assert not guest.user32.IsWindowVisible(
        desktop.shell_windows(guest)[2]
    ).value  # P0: icons stay hidden
    got = _pixel(session, tmp_path, 790, 590)
    assert all(abs(g - w) <= 8 for g, w in zip(got, rgb)), got


def _wall_bmp(width, height):
    """Left half red, right half blue, 24 bpp (stdlib only)."""
    import struct

    stride = (width * 3 + 3) // 4 * 4
    row = (
        b"\x00\x00\xff" * (width // 2) + b"\xff\x00\x00" * (width - width // 2)
    ).ljust(stride, b"\0")
    pixels = row * height
    return (
        b"BM"
        + struct.pack("<IHHI", 54 + len(pixels), 0, 0, 54)
        + struct.pack(
            "<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 0, 0, 0, 0
        )
        + pixels
    )


def test_state_with_wallpaper(booted, tmp_path):
    import hashlib
    import json

    from art98.anim import Scene

    data = _wall_bmp(640, 480)
    (tmp_path / "wall.bmp").write_bytes(data)
    (tmp_path / "s.json").write_text(
        json.dumps(
            {
                "version": 1,
                "desktop": {
                    "fill_colour": [0, 128, 128],
                    "wallpaper": {
                        "file": "wall.bmp",
                        "sha256": hashlib.sha256(data).hexdigest(),
                    },
                },
            }
        )
    )

    def near(got, want):
        return all(abs(g - w) <= 12 for g, w in zip(got, want))

    session = booted
    scene = Scene()
    scene.desktop = Desktop("stock")
    scene.session, scene.guest, scene.vm = session, session.bridge, session.vm
    for _ in range(
        2
    ):  # the second Set reverts (and ejects) first, then does it all again
        scene.set_state(tmp_path / "s.json")  # check_state already compared one pixel
        assert near(_pixel(session, tmp_path, 300, 300), (255, 0, 0))
        assert near(_pixel(session, tmp_path, 500, 300), (0, 0, 255))
        assert near(_pixel(session, tmp_path, 5, 5), (0, 128, 128))


@pytest.mark.parametrize("mode", [(640, 480, 16), (1024, 768, 16)])
def test_state_display_moves_the_taskbar(booted, tmp_path, mode):
    import json

    from art98.anim import Scene
    from art98.desktop import shell_windows
    from art98.guest.win32 import screen_size, window_rect, work_area

    (tmp_path / "s.json").write_text(json.dumps({"version": 1, "display": mode}))
    session = booted
    scene = Scene()
    scene.desktop = Desktop("stock")
    scene.session, scene.guest, scene.vm = session, session.bridge, session.vm
    scene.set_state(tmp_path / "s.json")
    guest = session.bridge
    width, height = mode[:2]
    # The stock taskbar is 30 pixels tall, 2 of them past each screen edge.
    assert window_rect(guest, shell_windows(guest)[0]) == (
        -2,
        height - 28,
        width + 2,
        height + 2,
    )
    assert scene.work_area == work_area(guest) == (0, 0, width, height - 28)
    session.revert()  # the registry write goes with the revert
    assert screen_size(guest) == (800, 600)
    assert window_rect(guest, shell_windows(guest)[0]) == (-2, 572, 802, 602)


# ---- desktop options (.kiro/specs/desktop-taskbar-options, Task 10) ----

# part -> the parts that read as hidden when it is off (a child is hidden under an off parent)
_HIDDEN_WITH = {
    "icons": {"icons"},
    "taskbar": {"taskbar", "buttons", "quick_launch", "tray", "clock"},
    "buttons": {"buttons"},
    "quick_launch": {"quick_launch"},
    "tray": {"tray", "clock"},
    "clock": {"clock"},
}
_PARTS = tuple(_HIDDEN_WITH["taskbar"] | {"icons"})


def _visible(guest):
    """IsWindowVisible of each part that has a window, by name."""
    from art98.desktop import shell_windows, taskbar_windows

    taskbar, _desk, icons = shell_windows(guest)
    found = {"icons": icons, "taskbar": taskbar, **taskbar_windows(guest, taskbar)}
    return {
        name: bool(hwnd and guest.user32.IsWindowVisible(hwnd).value)
        for name, hwnd in found.items()
    }


def _run(session, tmp_path, desktop, construct, state=None):
    """Render a real Scene with `desktop`; construct(scene, seen) fills `seen`."""
    from art98.anim import Scene, render

    seen = {}

    class Probe(Scene):
        def construct(self):
            construct(self, seen)

    Probe.desktop = desktop
    scene = Probe()
    scene.state = state
    render(scene, tmp_path / "probe.mp4", session=session)
    return seen


def _read(scene, seen):
    seen["parts"] = _visible(scene.guest)
    seen["work_area"] = scene.work_area


def _off(name):
    from art98.anim import Desktop

    return Desktop("stock", **{name: False})


@pytest.mark.parametrize("off", list(_HIDDEN_WITH))
def test_each_part_hidden_reads_back_after_run(booted, tmp_path, off):
    seen = _run(
        booted, tmp_path, _off(off), lambda s, out: (s.pause(0.3), _read(s, out))
    )
    assert seen["parts"] == {name: name not in _HIDDEN_WITH[off] for name in _PARTS}, (
        seen["parts"]
    )


def test_a_window_opened_after_buttons_is_off_gets_no_button(booted, tmp_path):
    from art98.anim import Dialog

    def construct(scene, seen):
        scene.add(Dialog("Late", "Opened after.", at=(100, 100), size=(300, 130)))
        scene.pause(0.5)
        _read(scene, seen)

    seen = _run(booted, tmp_path, _off("buttons"), construct)
    assert seen["parts"]["buttons"] is False
    assert all(on for name, on in seen["parts"].items() if name != "buttons"), seen


def test_the_work_area_is_the_stock_one_with_only_children_off(booted, tmp_path):
    from art98.anim import Desktop

    def construct(scene, seen):
        scene.pause(0.3)
        _read(scene, seen)

    stock = _run(booted, tmp_path, Desktop("stock"), construct)["work_area"]
    seen = _run(
        booted,
        tmp_path,
        Desktop("stock", buttons=False, quick_launch=False, tray=False, clock=False),
        construct,
    )
    assert stock == (0, 0, 800, 572)  # the taskbar is on, so not the whole screen
    assert seen["work_area"] == stock
    assert seen["parts"]["taskbar"] and not seen["parts"]["buttons"]


def test_the_tray_stays_off_after_backdrop(booted, tmp_path):
    # The gate: only the VM shows when Explorer re-shows the tray after SetSysColors.
    from art98.anim import Backdrop, Desktop

    def construct(scene, seen):
        scene.pause(0.3)
        scene.play(Backdrop((200, 10, 30)))
        scene.pause(2.0)
        _read(scene, seen)

    seen = _run(booted, tmp_path, Desktop("stock", tray=False), construct)
    assert seen["parts"] == {name: name not in {"tray", "clock"} for name in _PARTS}, (
        seen["parts"]
    )


def test_the_parts_are_applied_again_after_set_state(booted, tmp_path):
    import json

    from art98.anim import Desktop

    (tmp_path / "s.json").write_text(json.dumps({"version": 1}))

    def construct(scene, seen):
        scene.pause(0.3)
        _read(scene, seen)
        seen["before"] = seen.pop("parts")
        scene.set_state(tmp_path / "s.json")  # a revert, then the parts again
        scene.pause(0.3)
        _read(scene, seen)

    seen = _run(
        booted, tmp_path, Desktop("stock", tray=False, buttons=False), construct
    )
    want = {name: name not in {"tray", "clock", "buttons"} for name in _PARTS}
    assert seen["before"] == want, seen["before"]
    assert seen["parts"] == want, seen["parts"]


@pytest.mark.parametrize("mode", [(640, 480, 16), (1024, 768, 16)])
def test_state_display_keeps_the_parts_off_and_moves_the_taskbar(
    booted, tmp_path, mode
):
    import json

    from art98.anim import Desktop
    from art98.desktop import shell_windows
    from art98.guest.win32 import window_rect

    width, height = mode[:2]
    (tmp_path / "s.json").write_text(json.dumps({"version": 1, "display": mode}))

    def construct(scene, seen):
        scene.pause(0.3)
        _read(scene, seen)
        seen["rect"] = window_rect(scene.guest, shell_windows(scene.guest)[0])

    # tray (and so the clock) and the buttons off; the icons, taskbar and quick launch on
    seen = _run(
        booted,
        tmp_path,
        Desktop("stock", tray=False, buttons=False),
        construct,
        state=tmp_path / "s.json",
    )
    assert seen["parts"] == {
        name: name not in {"tray", "clock", "buttons"} for name in _PARTS
    }, seen["parts"]
    # Measured on the image: the taskbar is 30 tall, 2 past each screen edge.
    assert seen["rect"] == (-2, height - 28, width + 2, height + 2)
    assert seen["work_area"] == (0, 0, width, height - 28)


def test_same_title_dialogs(booted):
    from art98.anim import Dialog, Scene
    from art98.guest import win32

    session = booted
    scene = Scene()
    scene.desktop = Desktop("stock")
    scene.session, scene.guest, scene.vm = session, session.bridge, session.vm
    boxes = [
        Dialog("???", "???", icon=icon, at=at, size=size)
        for icon, at, size in (
            ("warning", (60, 300), (300, 130)),
            ("computer", (200, 200), (320, 150)),
            ("info", (340, 100), (340, 170)),
        )
    ]
    for box in boxes:
        scene.add(box)
    assert len({box.hwnd for box in boxes}) == 3
    for box in boxes:
        left, top, right, bottom = win32.window_rect(session.bridge, box.hwnd)
        assert (left, top, right - left, bottom - top) == (*box._at, *box._size)


def test_attach_twice_is_busy(booted):
    # `booted` holds the one owner slot; a second attach must be refused at once.
    with pytest.raises(service.Busy), service.attach(SETTINGS):
        pass
    assert booted.bridge.ping() > 0  # the refused attach left the holder alone


def test_revert_between_attaches():
    from art98.guest import disc, win32

    def disc_attrs(guest):
        drive = disc.cd_drive(guest)
        if drive is None:
            return win32.INVALID_FILE_ATTRIBUTES
        return guest.kernel32.GetFileAttributesA(drive + "WALL0001.BMP").value

    with attached() as first:
        guest = first.bridge
        guest.spawn("notepad.exe")
        guest.find_window(class_name="Notepad")
        first.attach_disc({"WALL0001.BMP": b"x" * 512})
        disc.wait_for_disc(guest, "WALL0001.BMP")
        assert any(w.class_name == "Notepad" for w in guest.windows())
    with attached() as second:  # revert=True is the default: back to the snapshot
        assert not any(w.class_name == "Notepad" for w in second.bridge.windows())
        assert disc_attrs(second.bridge) == win32.INVALID_FILE_ATTRIBUTES


def test_render_leaves_the_vm_running_and_paused(tmp_path):
    from art98.anim import render
    from art98.cli import _load_scene

    with attached() as session:
        # attached to the VM: running and held, so not paused, and busy
        held = service.status(SETTINGS)
        assert held["running"] and held["busy"] and not held["paused"]
        render(_load_scene(MVP, "Mvp"), tmp_path / "mvp.mp4", session=session)
    after = service.status(SETTINGS)
    assert after["running"] and after["paused"] and not after["busy"]


# ---- window motion: Hop and Shake on the real image ----


def _window_frames(session, tmp_path, construct):
    """Render `construct(scene, out, log)` and return `(out, log)`.

    After each frame is sent to the guest, `log` gets the window's (left, top, right,
    bottom) as the guest reports it. A play has one entry per frame. `out` is a dict that
    `construct` fills with the places and the log indexes it needs.
    """
    from art98.anim import Scene, render

    out, log = {}, []

    class Probe(Scene):
        desktop = Desktop("blank")
        output_fps = 24

        def construct(self):
            construct(self, out, log)

        def _apply(self):
            super()._apply()
            watched = getattr(self, "watched", None)
            if watched is not None:
                log.append(win32.window_rect(self.guest, watched.hwnd))

    render(Probe(), tmp_path / "motion.mp4", session=session)
    return out, log


def test_a_hop_at_24_fps_follows_the_curve_and_ends_at_rest(booted, tmp_path):
    from art98.actions.window.motions import hop_offset
    from art98.anim import Hop, Notepad

    def construct(scene, out, log):
        scene.watched = Notepad(at=(100, 100), size=(300, 200))
        scene.add(scene.watched)
        scene.pause(0.3)
        out["rest"] = win32.window_rect(scene.guest, scene.watched.hwnd)
        out["start"] = len(log)
        scene.play(Hop(scene.watched))
        out["end"] = len(log)

    out, log = _window_frames(booted, tmp_path, construct)
    rest_left, rest_top = out["rest"][:2]
    hop = log[out["start"] : out["end"]]
    assert len(hop) == 15  # 0.625 s at 24 fps
    assert {left for left, _, _, _ in hop} == {rest_left}  # the left edge never moves
    # The reference, scaled to a 30 px hop, for frames 1 to 12. Our curve is within
    # 1.5 px of it, and each guest top is rounded to the pixel: 2 px in all.
    reference = [16.36, 22.50, 25.91, 28.64, 29.32, 30, 30, 30, 30, 29.32, 26.59, 18.41]
    for frame, (_, top, _, _) in enumerate(hop, start=1):
        offset = rest_top - top
        assert abs(offset - hop_offset(frame / 15, 30, True)) <= 0.5, frame
        if frame <= 12:
            assert abs(offset - reference[frame - 1]) <= 2.0, frame
    assert hop[-1][:2] == out["rest"][:2]  # the hop ends at rest, to the pixel


def test_a_shake_moves_the_window_and_ends_at_rest_on_the_guest(booted, tmp_path):
    from art98.anim import Notepad, Shake

    def construct(scene, out, log):
        scene.watched = Notepad(at=(120, 120), size=(320, 220))
        scene.add(scene.watched)
        scene.pause(0.3)
        out["rest"] = win32.window_rect(scene.guest, scene.watched.hwnd)
        out["start"] = len(log)
        scene.play(Shake(scene.watched, amplitude=4, duration=0.6))
        out["end"] = len(log)
        out["after"] = win32.window_rect(scene.guest, scene.watched.hwnd)

    out, log = _window_frames(booted, tmp_path, construct)
    rest = out["rest"]
    shake = log[out["start"] : out["end"]]
    assert len(shake) == 14  # 0.6 s at 24 fps
    for left, top, right, bottom in shake:
        assert abs(left - rest[0]) <= 4 and abs(top - rest[1]) <= 4
        assert (right - left, bottom - top) == (rest[2] - rest[0], rest[3] - rest[1])
    assert any(rect != rest for rect in shake[:-1])  # the window does move
    assert shake[-1] == rest and out["after"] == rest


def test_a_hop_and_a_resize_of_one_window_share_a_play_on_the_guest(booted, tmp_path):
    from art98.anim import Hop, Notepad

    def construct(scene, out, log):
        scene.watched = Notepad(at=(100, 100), size=(300, 200))
        scene.add(scene.watched)
        scene.pause(0.3)
        out["rest"] = win32.window_rect(scene.guest, scene.watched.hwnd)
        scene.play(Hop(scene.watched), scene.watched.animate.resize(360, 240))
        out["after"] = win32.window_rect(scene.guest, scene.watched.hwnd)

    out, _ = _window_frames(booted, tmp_path, construct)
    left, top, right, bottom = out["after"]
    assert (right - left, bottom - top) == (360, 240)
    assert out["after"][:2] == out["rest"][:2]  # back at rest, the new size


# ---- drift: does the host's model of the screen match the guest? (experiments/drift/README.md, dev branch) ----


def _drift_short_scenes():
    from art98.anim import DOWN, LEFT, Click, Minesweeper, Paint, Picture, Scene, Stroke

    class PaintShort(Scene):
        desktop = Desktop("stock")

        def construct(self):
            paint = Paint(at=(150, 40), size=(520, 480))
            self.add(paint)
            self.play(paint.animate.shift(60 * LEFT + 30 * DOWN), run_time=0.4)
            self.play(Click(paint.tool("brush"), run_time=0.3))
            self.play(Stroke(lambda t: paint.canvas(40 + 120 * t, 40 + 60 * t).point()))

    class MinesweeperShort(Scene):
        desktop = Desktop("stock")

        def construct(self):
            board = Minesweeper(at=(300, 120))
            self.add(board)
            self.play(board.animate.shift(80 * DOWN), run_time=0.4)
            self.play(Click(board.client(60, 90), run_time=0.3))

    class PictureShort(Scene):
        desktop = Desktop("stock")

        def construct(self):
            pic = Picture(
                "Sky",
                image=HERE / "recipes" / "scenes" / "mvp" / "assets" / "sky.bmp",
                at=(100, 100),
                size=(240, 200),
            )
            self.add(pic)
            self.play(pic.animate.shift(200 * DOWN), run_time=0.4)
            self.play(pic.animate.resize(300, 220), run_time=0.4)

    return PaintShort, MinesweeperShort, PictureShort


# name -> (file, class or scene factory index, check B too?)
DRIFT_SCENES = {
    "motion": ("recipes/scenes/gallery/window_motion.py", "WindowMotion", False),
    "drag": ("recipes/scenes/gallery/drag_window.py", "DragWindow", False),
    "typing": (
        "recipes/scenes/gallery/typing.py",
        "Typing",
        True,
    ),  # Notepad, with a caret
    "menus": ("recipes/scenes/gallery/menus_keys.py", "MenusKeys", False),
    "storm": (
        "recipes/scenes/dialog_storm/dialog_storm.py",
        "DialogStorm",
        True,
    ),  # Dialog
    "cmds": (None, "Commands", False),
    "paint": (None, "PaintShort", True),
    "minesweeper": (None, "MinesweeperShort", True),
    "picture": (None, "PictureShort", True),
}


@pytest.mark.parametrize("name", list(DRIFT_SCENES))
def test_no_drift(booted, tmp_path, name):
    from art98.cli import _load_scene
    from drift_check import Commands, audit

    file, cls, pixels = DRIFT_SCENES[name]
    if file:
        scene = _load_scene(HERE / file, cls)
        scene = scene() if isinstance(scene, type) else scene
    elif cls == "Commands":
        scene = Commands()
    else:
        scene = {c.__name__: c for c in _drift_short_scenes()}[cls]()
    if name != "storm":  # the storm keeps its own 24 fps
        scene.output_fps = 10
    rec = audit(
        booted, scene, name, pixels=pixels, keep=tmp_path, taskbar=name != "storm"
    )
    assert rec.index > 5, f"{name}: only {rec.index} frames were audited"
    assert not rec.failures, "\n".join(rec.failures[:10])


# ---- desktop icons (docs/design: .kiro/specs/desktop-icons, section 6) ----


def _list_items(guest):
    from art98.desktop import desktop_items

    return desktop_items(guest)


def _focus_and_selection(guest, label):
    """LVM_GETITEMSTATE for focus and selection: 0 when the item has neither."""
    from art98.desktop import desktop_items, shell_windows

    index = desktop_items(guest)[label.casefold()][1]
    icons = shell_windows(guest)[2]
    return guest.user32.SendMessageA(
        icons,
        win32.LVM_GETITEMSTATE,
        index,
        win32.LVIS_FOCUSED | win32.LVIS_SELECTED,
    ).value


def _label_corner(guest, label):
    """The top left of the label's rectangle on screen, from LVM_GETITEMRECT (in shared memory)."""
    import struct

    from art98.desktop import desktop_items, shared_block, shell_windows
    from art98.guest.protocol import Out

    index = desktop_items(guest)[label.casefold()][1]
    icons = shell_windows(guest)[2]
    with shared_block(guest) as memory:
        rect = struct.pack("<iiii", win32.LVIR_LABEL, 0, 0, 0)
        guest.kernel32.RtlMoveMemory(memory, rect, 16)
        guest.user32.SendMessageA(icons, win32.LVM_GETITEMRECT, index, memory)
        left, top, _right, _bottom = struct.unpack(
            "<iiii", guest.kernel32.RtlMoveMemory(Out(16), memory, 16).buffers[0]
        )
    return left, top


def _state_with_icons(folder, icons, fill=(0, 128, 128), wallpaper=None):
    """Write state.json in `folder` with the icons, and the wallpaper beside it if one is given."""
    import hashlib
    import json

    value = {"version": 1, "desktop": {"fill_colour": list(fill), "icons": icons}}
    if wallpaper is not None:
        (folder / "wall.bmp").write_bytes(wallpaper)
        value["desktop"]["wallpaper"] = {
            "file": "wall.bmp",
            "sha256": hashlib.sha256(wallpaper).hexdigest(),
        }
        value["desktop"]["style"] = "center"
    path = folder / "state.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


ONLY_ME = {
    "id": "only",
    "label": "Only Me",
    "at": [40, 40],
    "image": {"guest": r"C:\WINDOWS\SYSTEM\shell32.dll", "index": 15},
}


def test_a_named_and_a_provided_icon_are_listed_at_their_places_on_stock(
    booted, tmp_path
):
    from art98.anim import Desktop, DesktopIcon
    from art98.guest.icons import ico_from_pixels

    (tmp_path / "case.ico").write_bytes(ico_from_pixels([(200, 10, 10, 255)] * 1024))

    def construct(scene, seen):
        scene.add(DesktopIcon("This PC", "computer", at=(40, 40)), id="pc")
        scene.add(
            DesktopIcon("My Briefcase", tmp_path / "case.ico", at=(120, 40)), id="case"
        )
        scene.pause(0.3)
        seen["items"] = _list_items(scene.guest)

    seen = _run(booted, tmp_path, Desktop("stock"), construct)
    assert seen["items"]["this pc"][2:] == (40, 40)
    assert seen["items"]["my briefcase"][2:] == (120, 40)


def test_two_provided_images_on_screen_at_once_each_show_their_own_picture(
    booted, tmp_path
):
    # Each icon's centre pixel must be its own image's colour. With one shared file name the
    # shell showed the first image for both (experiments/desktop-icons/probe_icons_6.py).
    from art98.anim import Desktop, DesktopIcon
    from art98.guest.icons import ico_from_pixels

    red, blue = (220, 10, 10), (10, 10, 220)
    (tmp_path / "red.ico").write_bytes(ico_from_pixels([(*red, 255)] * 1024))
    (tmp_path / "blue.ico").write_bytes(ico_from_pixels([(*blue, 255)] * 1024))

    def construct(scene, seen):
        scene.add(
            DesktopIcon("Red Icon", tmp_path / "red.ico", at=(300, 100)), id="red"
        )
        scene.add(
            DesktopIcon("Blue Icon", tmp_path / "blue.ico", at=(420, 100)), id="blue"
        )
        scene.pause(0.5)
        seen["items"] = _list_items(scene.guest)
        # The centre of each 32x32 image is place + 16.
        seen["red"], seen["blue"] = _pixels(
            scene.session, tmp_path, [(316, 116), (436, 116)]
        )

    seen = _run(booted, tmp_path, Desktop("stock"), construct)
    assert seen["items"]["red icon"][2:] == (300, 100)
    assert seen["items"]["blue icon"][2:] == (420, 100)
    assert all(abs(g - w) <= 12 for g, w in zip(seen["red"], red)), seen["red"]
    assert all(abs(g - w) <= 12 for g, w in zip(seen["blue"], blue)), seen["blue"]


def test_on_blank_the_only_item_is_the_fake_icon_after_a_colour_a_window_and_another_icon(
    booted, tmp_path
):
    from art98.anim import Backdrop, Desktop, DesktopIcon, Notepad

    def construct(scene, seen):
        scene.add(DesktopIcon("Only Me", "computer", at=(40, 40)), id="only")
        scene.play(Backdrop((0, 128, 128)))
        pad = Notepad()
        scene.add(pad, id="pad")
        scene.pause(0.3)
        scene.remove(pad)
        second = DesktopIcon("Second", "printer", at=(120, 40))
        scene.add(second, id="second")
        scene.remove(second)
        scene.pause(0.3)
        seen["labels"] = sorted(_list_items(scene.guest))

    seen = _run(booted, tmp_path, Desktop("blank"), construct)
    assert seen["labels"] == ["only me"]


@pytest.mark.parametrize("name", ["stock", "blank"])
def test_no_fake_icon_has_a_focus_box_or_a_selection(booted, tmp_path, name):
    from art98.anim import Desktop, DesktopIcon

    def construct(scene, seen):
        scene.add(DesktopIcon("Focus Test", "computer", at=(40, 40)), id="focus")
        scene.pause(0.3)
        seen["state"] = _focus_and_selection(scene.guest, "Focus Test")

    seen = _run(booted, tmp_path, Desktop(name), construct)
    assert seen["state"] == 0


def test_on_blank_a_wallpaper_state_keeps_the_stock_icons_away_and_the_label_shows_the_colour(
    booted, tmp_path
):
    from art98.anim import Backdrop, Desktop, DesktopIcon

    path = _state_with_icons(tmp_path, [ONLY_ME], wallpaper=_wall_bmp(64, 64))

    def construct(scene, seen):
        scene.add(DesktopIcon("Start", "printer", at=(200, 200)), id="start")
        scene.play(Backdrop((0, 128, 128)))
        scene.set_state(path)
        scene.pause(0.3)
        seen["labels"] = sorted(_list_items(scene.guest))
        left, top = _label_corner(scene.guest, "Only Me")
        seen["label"], seen["desktop"] = _pixels(
            scene.session, tmp_path, [(left + 1, top + 1), (5, 5)]
        )

    seen = _run(booted, tmp_path, Desktop("blank"), construct)
    assert seen["labels"] == ["only me"]
    # The label background is the desktop colour in the same frame. The screen reads
    # the teal desktop as (0, 120, 120) (measured here), so the colour gets the same
    # tolerance as the other screen reads.
    assert seen["label"] == seen["desktop"]
    assert all(abs(g - w) <= 12 for g, w in zip(seen["desktop"], (0, 128, 128)))


def test_a_state_with_icons_at_640_by_480_shows_them_with_the_colour_behind_the_label(
    booted, tmp_path
):
    import json

    from art98.anim import Desktop

    path = _state_with_icons(tmp_path, [ONLY_ME])
    value = json.loads(path.read_text())
    value["display"] = [640, 480, 16]
    path.write_text(json.dumps(value), encoding="utf-8")

    def construct(scene, seen):
        scene.set_state(path)  # a display change runs prepare_desktop again
        scene.pause(0.3)
        seen["items"] = _list_items(scene.guest)
        left, top = _label_corner(scene.guest, "Only Me")
        seen["label"], seen["desktop"] = _pixels(
            scene.session, tmp_path, [(left + 1, top + 1), (5, 5)]
        )

    seen = _run(booted, tmp_path, Desktop("blank"), construct)
    assert seen["items"]["only me"][2:] == (40, 40)
    # Same frame, same tolerance as the test above: see the note there.
    assert seen["label"] == seen["desktop"]
    assert all(abs(g - w) <= 12 for g, w in zip(seen["desktop"], (0, 128, 128)))


def test_a_capture_of_icons_sets_back_to_the_same_items_at_the_same_places(
    booted, tmp_path
):
    from art98.anim import Desktop, DesktopIcon
    from art98.guest.icons import ico_from_pixels

    (tmp_path / "case.ico").write_bytes(ico_from_pixels([(200, 10, 10, 255)] * 1024))
    (tmp_path / "a").mkdir()

    def construct(scene, seen):
        scene.add(DesktopIcon("This PC", "computer", at=(40, 40)), id="pc")
        scene.add(
            DesktopIcon("Named Pic", tmp_path / "case.ico", at=(120, 120)), id="case"
        )
        scene.pause(0.3)
        scene.get_state(tmp_path / "a" / "state.json")
        seen["first"] = _list_items(scene.guest)
        scene.set_state(tmp_path / "a" / "state.json")
        scene.pause(0.3)
        seen["again"] = _list_items(scene.guest)

    seen = _run(booted, tmp_path, Desktop("stock"), construct)

    def places(items):
        return {label: entry[2:] for label, entry in items.items()}

    assert places(seen["again"]) == places(seen["first"])
    # The stock desktop lists its seven stock items too, so only the two fake ones are checked here.
    assert {"this pc", "named pic"} <= set(seen["again"])
