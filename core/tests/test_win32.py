"""The win32 helpers send the guest calls they always did."""

import ast
import struct
from pathlib import Path

import pytest
from art98.errors import GuestError
from art98.guest import win32
from art98.guest.protocol import Out


class Result:
    def __init__(self, value=1, buffers=()):
        self.value, self.buffers = value, list(buffers)

    def __bool__(self):
        return self.value != 0


class Guest:
    """Records every user32 call; `result` is what each call returns."""

    def __init__(self, result=None):
        self.calls, self.result = [], Result() if result is None else result
        guest = self

        class User32:
            def __getattr__(self, name):
                def call(*args):
                    guest.calls.append((name, args))
                    return guest.result

                return call

        self.user32 = User32()


def test_window_rect_is_none_when_the_window_is_gone():
    assert win32.window_rect(Guest(Result(0)), 5) is None
    rect = struct.pack("<iiii", 1, 2, 3, 4)
    assert win32.window_rect(Guest(Result(1, [rect])), 5) == (1, 2, 3, 4)


def test_place_window_moves_then_repaints():
    guest = Guest()
    win32.place_window(guest, 7, 1, 2, 3, 4, 0x14)
    assert guest.calls == [
        ("SetWindowPos", (7, 0, 1, 2, 3, 4, 0x14)),
        ("RedrawWindow", (7, 0, 0, 0x585)),
    ]


def test_mouse_button_sends_down_or_up():
    guest = Guest()
    win32.mouse_button(guest, "right", True)
    win32.mouse_button(guest, "right", False)
    assert [c[1][0] for c in guest.calls] == [0x0008, 0x0010]


def test_menu_item_rect_is_none_when_the_menu_is_closed():
    assert win32.menu_item_rect(Guest(Result(0)), 1, 2, 3) is None
    rect = struct.pack("<iiii", 5, 6, 7, 8)
    guest = Guest(Result(1, [rect]))
    assert win32.menu_item_rect(guest, 1, 2, 3) == (5, 6, 7, 8)
    assert isinstance(guest.calls[0][1][3], Out)


def test_the_frame_size_is_the_outer_size_from_adjust_window_rect():
    rect = struct.pack("<iiii", 0, 0, 205, 166)
    guest = Guest(Result(1, [rect]))
    assert win32.frame_size(guest, 189, 139) == (205, 166)
    assert guest.calls[0][1][1] == 0x00CF0000


def test_a_frame_size_call_that_fails_raises_guest_error():
    with pytest.raises(GuestError, match="AdjustWindowRectEx returned 0"):
        win32.frame_size(Guest(Result(0)), 189, 139)


def test_the_bigtext_win32_constants_have_the_measured_values():
    assert win32.SPI_GETNONCLIENTMETRICS == 0x0029
    assert win32.NCM_SIZE == 340
    assert win32.NCM_MESSAGE_FONT == 280
    assert win32.LOGFONT_SIZE == 60
    assert (win32.LF_HEIGHT, win32.LF_WIDTH, win32.LF_WEIGHT) == (0, 4, 16)
    assert win32.WS_OVERLAPPEDWINDOW == 0x00CF0000
    assert win32.WHITENESS == 0x00FF0062
    assert win32.DIB_RGB_COLORS == 0


ROOT = Path(__file__).resolve().parents[2]
WIN32_PREFIXES = (
    "WM_", "SW_", "SWP_", "RDW_", "SM_", "SPI_", "SPIF_", "GWL_", "WS_", "VK_", "MF_",
    "SC_", "EM_", "STM_", "SS_", "MB_", "REG_", "EWX_", "DRIVE_", "COLOR_",
    "LVM_", "LVIF_", "LVIS_", "SHCNE_", "SHCNF_", "FILE_ATTRIBUTE_", "MEM_", "PAGE_", "VA_",
)  # fmt: skip


def module_constants(path: Path) -> set[str]:
    names = set()
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                elements = target.elts if isinstance(target, ast.Tuple) else [target]
                names |= {e.id for e in elements if isinstance(e, ast.Name)}
    return {name for name in names if name.isupper()}


def test_win32_constants_live_only_in_win32_py():
    home = ROOT / "core/art98/guest/win32.py"
    defined_here = module_constants(home)
    sources = [
        *(ROOT / "core/art98").rglob("*.py"),
        *(ROOT / "setup/art98_setup").rglob("*.py"),
    ]
    strays = sorted(
        f"{path.relative_to(ROOT)}: {name}"
        for path in sources
        if path != home
        for name in module_constants(path)
        if name in defined_here or name.startswith(WIN32_PREFIXES)
    )
    assert strays == [], "import these from art98.guest.win32 instead"


def test_the_desktop_and_font_names_are_the_ones_windows_uses():
    assert (win32.PROGMAN_CLASS, win32.SHELL_VIEW_CLASS, win32.ICON_LIST_CLASS) == (
        "Progman",
        "SHELLDLL_DefView",
        "SysListView32",
    )
    assert (win32.FW_NORMAL, win32.FW_BOLD) == (400, 700)
