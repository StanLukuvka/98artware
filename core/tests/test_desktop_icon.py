"""The desktop icon guest functions, against a desktop that keeps a list of items and the folders.

The list model follows experiments/desktop-icons/README.md: items are listed by label, their
indices change when one is deleted, and SHCNE_MKDIR or SHCNE_RMDIR adds or removes a folder's
item. Any other change notice fails the test, because it could bring the stock icons back.
"""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

import pytest
from art98 import desktop
from art98.actions.desktop_icon import DesktopIcon
from art98.anim import DOWN, RIGHT, Backdrop, Close, MoveAlongPath, Scene, Teleport
from art98.anim.setstate import (
    StateMismatch,
    apply_state,
    check_state,
    wallpaper_sample,
)
from art98.base.vectors import Vec
from art98.errors import GuestError, UsageError
from art98.guest import win32
from art98.guest.bridge import CallResult
from art98.guest.protocol import Out
from art98.state import DesktopState, IconState, State, load_state
from test_anim import FakeDll, FakeSession, FakeVideo, Stage
from test_desktop import ICONS, DesktopGuest

STOCK = [
    ("My Computer", 21, 2),
    ("My Documents", 21, 60),
    ("Internet Explorer", 21, 118),
    ("Recycle Bin", 21, 176),
    ("Setup MSN Internet Access", 21, 234),
    ("Online Services", 21, 292),
    ("Outlook Express", 21, 350),
]


class IconGuest(DesktopGuest):
    """A stock desktop whose list holds items by label, with shared memory and folder calls."""

    def __init__(self):
        super().__init__()
        self.shell32 = FakeDll(self, "shell32")
        self.items = [{"label": label, "x": x, "y": y} for label, x, y in STOCK]
        self.item_states = {}  # index -> LVIS flags
        self.state_calls = []  # (index, state, state mask) from LVM_SETITEMSTATE
        self.memory = {}  # base address -> bytearray
        self.next_base = 0x9000_0000  # above 2 GB, as VA_SHARED gives
        self.freed = []
        self.files = {}  # path -> bytes
        self.attributes = {}  # path -> attribute bits
        self.folders = set()
        self.notices = []  # (event, path) from SHChangeNotify
        self.known_icons = set(win32.SHELL_ICONS.values())  # (file, index) with an icon
        self.destroyed = []
        self.refuse_moves = False  # LVM_SETITEMPOSITION does nothing
        self.ignore_mkdir = False  # SHCNE_MKDIR shows no item

    # Shared memory: VirtualAlloc hands out a block; RtlMoveMemory copies in and out of it.

    def do_VirtualAlloc(self, address, size, kind, protect):
        base = self.next_base
        self.next_base += 0x10000
        self.memory[base] = bytearray(size)
        return CallResult(base, 0, [])

    def do_VirtualFree(self, address, size, kind):
        self.freed.append(address)
        self.memory.pop(address, None)
        return CallResult(1, 0, [])

    def _span(self, address, size):
        for base, block in self.memory.items():
            if base <= address and address + size <= base + len(block):
                return block, address - base
        raise AssertionError(f"address {address:#x} isn't in a shared block")

    def do_RtlMoveMemory(self, destination, source, size):
        if isinstance(destination, Out):
            block, offset = self._span(source, size)
            return CallResult(1, 0, [bytes(block[offset : offset + size])])
        block, offset = self._span(destination, len(source))
        block[offset : offset + len(source)] = source
        return CallResult(1, 0, [])

    # The list (SysListView32 on the desktop)

    def do_SetSysColors(self, count, indexes, colours):
        before = self.colour
        result = super().do_SetSysColors(count, indexes, colours)
        if self.colour != before:
            # Measured: a change to a different colour brings the stock items back.
            present = {item["label"] for item in self.items}
            self.items += [
                {"label": label, "x": x, "y": y}
                for label, x, y in STOCK
                if label not in present
            ]
        return result

    def do_SendMessageA(self, hwnd, message, wparam, lparam):
        if hwnd != ICONS or message not in (
            win32.LVM_GETITEMCOUNT,
            win32.LVM_GETITEMTEXTA,
            win32.LVM_GETITEMPOSITION,
            win32.LVM_SETITEMPOSITION,
            win32.LVM_DELETEITEM,
            win32.LVM_SETITEMSTATE,
        ):
            return super().do_SendMessageA(hwnd, message, wparam, lparam)
        if message == win32.LVM_GETITEMCOUNT:
            return CallResult(len(self.items), 0, [])
        if message == win32.LVM_GETITEMTEXTA:
            item = self.items[wparam]
            _mask, _index, _sub, _state, _mask2, text_at, text_max, _i, _l = (
                struct.unpack("<IiiIIIiiI", self._read(lparam, 36))
            )
            text = item["label"].encode("cp1252")[: text_max - 1] + b"\0"
            self._write(text_at, text)
            return CallResult(1, 0, [])
        if message == win32.LVM_GETITEMPOSITION:
            item = self.items[wparam]
            self._write(lparam, struct.pack("<ii", item["x"], item["y"]))
            return CallResult(1, 0, [])
        if message == win32.LVM_SETITEMPOSITION:
            item = self.items[wparam]
            if not self.refuse_moves:
                item["x"], item["y"] = lparam & 0xFFFF, lparam >> 16
            return CallResult(1, 0, [])
        if message == win32.LVM_DELETEITEM:
            del self.items[wparam]
            return CallResult(1, 0, [])
        # LVM_SETITEMSTATE: index -1 changes every item.
        _mask, _index, _sub, state, state_mask, *_rest = struct.unpack(
            "<IiiIIIiiI", self._read(lparam, 36)
        )
        self.state_calls.append((wparam, state, state_mask))
        targets = range(len(self.items)) if wparam == -1 else [wparam]
        for index in targets:
            flags = self.item_states.get(index, 0)
            self.item_states[index] = (flags & ~state_mask) | (state & state_mask)
        return CallResult(1, 0, [])

    def _read(self, address, size):
        block, offset = self._span(address, size)
        return bytes(block[offset : offset + size])

    def _write(self, address, data):
        block, offset = self._span(address, len(data))
        block[offset : offset + len(data)] = data

    # Files and folders on the guest

    def put_file(self, path, data):
        self.files[path] = data

    def do_GetFileAttributesA(self, path):
        found = path in self.files or path in self.folders
        return CallResult(0x20 if found else win32.INVALID_FILE_ATTRIBUTES, 0, [])

    def do_CreateDirectoryA(self, path, security):
        self.folders.add(path)
        return CallResult(1, 0, [])

    def do_RemoveDirectoryA(self, path):
        self.folders.discard(path)
        return CallResult(1, 0, [])

    def do_DeleteFileA(self, path):
        self.files.pop(path, None)
        return CallResult(1, 0, [])

    def do_SetFileAttributesA(self, path, attributes):
        self.attributes[path] = attributes
        return CallResult(1, 0, [])

    def do_SHChangeNotify(self, event, flags, path, second):
        self.notices.append((event, path))
        if event not in (win32.SHCNE_MKDIR, win32.SHCNE_RMDIR):
            raise AssertionError(
                f"SHChangeNotify {event:#x} could bring the stock icons back"
            )
        label = path.rsplit("\\", 1)[1]
        if event == win32.SHCNE_MKDIR:
            if not self.ignore_mkdir:
                self.items.append({"label": label, "x": 0, "y": 0})
        else:
            self.items = [item for item in self.items if item["label"] != label]
        return CallResult(1, 0, [])

    def do_ShowWindow(self, hwnd, command):
        if command == win32.SW_SHOW:
            self.visible.add(hwnd)
            return CallResult(1, 0, [])
        return super().do_ShowWindow(hwnd, command)

    def do_ExtractIconA(self, instance, file, index):
        known = (file, index) in self.known_icons or (file in self.files and index == 0)
        return CallResult(0x500 + index if known else 0, 0, [])

    def do_DestroyIcon(self, icon):
        self.destroyed.append(icon)
        return CallResult(1, 0, [])


def labels(guest):
    return [item["label"] for item in guest.items]


def test_desktop_items_lists_each_label_with_its_index_and_place():
    guest = IconGuest()
    items = desktop.desktop_items(guest)
    assert items["my computer"] == ("My Computer", 0, 21, 2)
    assert items["outlook express"] == ("Outlook Express", 6, 21, 350)


def test_desktop_items_frees_its_shared_block_when_it_has_read_the_list():
    guest = IconGuest()
    desktop.desktop_items(guest)
    assert len(guest.freed) == 1
    assert guest.memory == {}


def test_a_label_in_other_capitals_is_found_by_place_item():
    guest = IconGuest()
    guest.items[0]["label"] = "MY COMPUTER"
    desktop.place_item(guest, "my computer", 300, 200)
    assert (guest.items[0]["x"], guest.items[0]["y"]) == (300, 200)


def test_make_icon_folder_writes_the_desktop_ini_and_hides_it():
    guest = IconGuest()
    desktop.make_icon_folder(
        guest, "My Briefcase", r"C:\WINDOWS\SYSTEM\shell32.dll", 15
    )
    folder = r"C:\WINDOWS\DESKTOP\My Briefcase"
    ini = folder + r"\desktop.ini"
    assert folder in guest.folders
    assert guest.files[ini] == (
        b"[.ShellClassInfo]\r\n"
        b"IconFile=C:\\WINDOWS\\SYSTEM\\shell32.dll\r\n"
        b"IconIndex=15\r\n"
    )
    assert (
        guest.attributes[ini]
        == win32.FILE_ATTRIBUTE_HIDDEN | win32.FILE_ATTRIBUTE_SYSTEM
    )
    assert guest.attributes[folder] == win32.FILE_ATTRIBUTE_SYSTEM


def test_make_icon_folder_sends_only_the_mkdir_notice_and_the_item_appears():
    guest = IconGuest()
    desktop.make_icon_folder(
        guest, "My Briefcase", r"C:\WINDOWS\SYSTEM\shell32.dll", 15
    )
    assert guest.notices == [(win32.SHCNE_MKDIR, r"C:\WINDOWS\DESKTOP\My Briefcase")]
    assert "My Briefcase" in labels(guest)


def test_remove_icon_folder_deletes_the_ini_and_folder_and_sends_the_rmdir_notice():
    guest = IconGuest()
    desktop.make_icon_folder(guest, "Old Stuff", r"C:\WINDOWS\SYSTEM\shell32.dll", 4)
    desktop.remove_icon_folder(guest, "Old Stuff")
    folder = r"C:\WINDOWS\DESKTOP\Old Stuff"
    assert folder not in guest.folders
    assert folder + r"\desktop.ini" not in guest.files
    assert guest.notices[-1] == (win32.SHCNE_RMDIR, folder)
    assert "Old Stuff" not in labels(guest)


def test_place_item_moves_the_item_and_reads_back_the_same_place():
    guest = IconGuest()
    desktop.place_item(guest, "Recycle Bin", 300, 200)
    assert desktop.desktop_items(guest)["recycle bin"][2:] == (300, 200)


def test_place_item_refuses_a_label_that_is_not_on_the_desktop_and_frees_its_memory():
    guest = IconGuest()
    with pytest.raises(GuestError, match="'Nothing' isn't on the desktop"):
        desktop.place_item(guest, "Nothing", 10, 10)
    assert guest.memory == {}


def test_delete_items_deletes_every_item_but_the_kept_labels_and_returns_them():
    guest = IconGuest()
    deleted = desktop.delete_items(guest, {"My Computer"})
    assert deleted == [label for label, _x, _y in STOCK[1:]]
    assert labels(guest) == ["My Computer"]


def test_delete_items_keeps_a_label_listed_in_other_capitals():
    guest = IconGuest()
    desktop.delete_items(guest, {"my computer"})
    assert labels(guest) == ["My Computer"]


def test_delete_items_deletes_from_the_last_index_so_no_item_is_skipped():
    guest = IconGuest()
    desktop.delete_items(guest, set())
    assert labels(guest) == []


def test_clear_item_state_sends_index_minus_one_with_focus_and_selection_cleared():
    guest = IconGuest()
    guest.item_states = {0: win32.LVIS_FOCUSED | win32.LVIS_SELECTED}
    desktop.clear_item_state(guest)
    assert guest.state_calls == [(-1, 0, win32.LVIS_FOCUSED | win32.LVIS_SELECTED)]
    assert guest.item_states[0] == 0


def test_check_guest_image_refuses_an_index_with_no_icon_and_names_the_file():
    guest = IconGuest()
    with pytest.raises(UsageError, match=r"shell32\.dll has no icon 99") as error:
        desktop.check_guest_image(guest, r"C:\WINDOWS\SYSTEM\shell32.dll", 99)
    assert "shell32.dll" in str(error.value)


def test_check_guest_image_destroys_the_icon_it_extracted():
    guest = IconGuest()
    desktop.check_guest_image(guest, r"C:\WINDOWS\SYSTEM\shell32.dll", 15)
    assert guest.destroyed == [0x500 + 15]


def test_a_guest_file_with_no_icon_at_any_index_is_refused():
    guest = IconGuest()
    with pytest.raises(UsageError, match="notes.txt has no icon 0"):
        desktop.check_guest_image(guest, r"C:\WINDOWS\notes.txt", 0)


@pytest.fixture
def stage(monkeypatch):
    """A running stock scene on a stand-in desktop, with the guest's calls cleared."""
    monkeypatch.setattr(win32, "ICON_TIMEOUT", 0.05)
    guest = IconGuest()
    scene = Stage()
    scene.run(FakeSession(guest), FakeVideo(guest))
    guest.calls.clear()
    return scene, guest


def listed(guest, label):
    return desktop.desktop_items(guest).get(label.casefold())


def test_a_named_icon_is_listed_at_its_place_once_added(stage):
    scene, guest = stage
    icon = DesktopIcon("My Briefcase", "computer", at=(40, 40))
    scene.add(icon)
    assert listed(guest, "My Briefcase")[2:] == (40, 40)
    assert icon.scene is scene
    assert r"C:\WINDOWS\DESKTOP\My Briefcase\desktop.ini" in guest.files


def test_a_guest_pair_icon_names_its_file_and_index_in_the_desktop_ini(stage):
    scene, guest = stage
    scene.add(DesktopIcon("Old Stuff", (r"C:\WINDOWS\SYSTEM\shell32.dll", 13)))
    ini = guest.files[r"C:\WINDOWS\DESKTOP\Old Stuff\desktop.ini"]
    assert b"IconIndex=13" in ini and b"shell32.dll" in ini


def test_a_provided_ico_is_copied_to_the_guest_and_listed(stage, tmp_path):
    from test_icons import bmp_entry, ico

    scene, guest = stage
    solid = [(200, 10, 10, 255)] * 1024
    path = tmp_path / "case.ico"
    path.write_bytes(ico([(32, 32, 32, bmp_entry(solid, 24))]))
    icon = DesktopIcon("Case", path, at=(12, 16))
    scene.add(icon)
    assert listed(guest, "Case")[2:] == (12, 16)
    assert any(p.rsplit("\\", 1)[1].startswith("ICON") for p in guest.files)
    assert icon.source == (path.resolve(), path.read_bytes())


def _icon_file(guest, label):
    """The IconFile line of a folder's desktop.ini, as a guest path."""
    ini = guest.files[rf"C:\WINDOWS\DESKTOP\{label}\desktop.ini"].decode("cp1252")
    return next(
        line.split("=", 1)[1]
        for line in ini.splitlines()
        if line.startswith("IconFile=")
    )


def test_two_provided_images_get_file_names_the_icon_cache_cannot_share(
    stage, tmp_path
):
    # The shell caches a desktop icon by file name (probe_icons_6): two images both called
    # ICON.ICO would show the first. Each name must carry its own image's hash.
    from art98.guest.icons import guest_icon
    from test_icons import bmp_entry, ico

    scene, guest = stage
    red = ico([(32, 32, 32, bmp_entry([(200, 10, 10, 255)] * 1024, 24))])
    blue = ico([(32, 32, 32, bmp_entry([(10, 10, 200, 255)] * 1024, 24))])
    (tmp_path / "red.ico").write_bytes(red)
    (tmp_path / "blue.ico").write_bytes(blue)
    scene.add(DesktopIcon("Red Icon", tmp_path / "red.ico", at=(12, 16)))
    scene.add(DesktopIcon("Blue Icon", tmp_path / "blue.ico", at=(60, 16)))
    red_file, blue_file = _icon_file(guest, "Red Icon"), _icon_file(guest, "Blue Icon")
    assert red_file != blue_file
    assert red_file.rsplit("\\", 1)[1] != blue_file.rsplit("\\", 1)[1]
    assert guest.files[red_file] == guest_icon(red, "red.ico")
    assert guest.files[blue_file] == guest_icon(blue, "blue.ico")


def test_an_unknown_named_icon_says_which_names_there_are():
    with pytest.raises(UsageError, match="isn't a named icon; use one of computer"):
        DesktopIcon("X Icon", "nosuchicon")


def test_a_label_the_rules_refuse_fails_before_anything_reaches_the_guest():
    with pytest.raises(UsageError, match="DesktopIcon label 'PC' is all capitals"):
        DesktopIcon("PC", "computer")


def test_a_label_already_on_the_desktop_clashes_ignoring_case(stage):
    scene, _guest = stage
    with pytest.raises(UsageError, match="clashes with 'My Computer'"):
        scene.add(DesktopIcon("MY COMPUTER", "computer"))
    assert scene.props == []


def test_a_label_reused_with_another_image_is_refused_and_the_same_image_allowed(stage):
    scene, _guest = stage
    swap = DesktopIcon("Swap", "computer")
    scene.add(swap)
    scene.remove(swap)
    with pytest.raises(UsageError, match="another image"):
        scene.add(DesktopIcon("Swap", "printer"))
    scene.add(DesktopIcon("Swap", "computer"))


def test_a_guest_file_with_no_icon_leaves_no_item_behind(stage):
    scene, guest = stage
    with pytest.raises(UsageError, match=r"notes\.txt has no icon 3"):
        scene.add(DesktopIcon("Nope", (r"C:\WINDOWS\notes.txt", 3)))
    assert listed(guest, "Nope") is None
    assert r"C:\WINDOWS\DESKTOP\Nope" not in guest.folders


def test_an_icon_that_never_shows_is_removed_again_and_the_wait_says_so(stage):
    scene, guest = stage
    guest.ignore_mkdir = True
    with pytest.raises(GuestError, match="'Ghost' never showed on the desktop"):
        scene.add(DesktopIcon("Ghost", "computer"))
    assert r"C:\WINDOWS\DESKTOP\Ghost" not in guest.folders
    assert guest.notices[-1][0] == win32.SHCNE_RMDIR
    assert scene.props == []


def test_a_place_the_guest_does_not_take_raises_from_apply(stage):
    scene, guest = stage
    icon = DesktopIcon("Stubborn", "computer", at=(40, 40))
    scene.add(icon)
    guest.refuse_moves = True
    icon.shift(RIGHT * 100)
    with pytest.raises(
        GuestError, match="'Stubborn' is at \\(40, 40\\) on the desktop, not at"
    ):
        icon.apply()


def test_apply_sends_a_move_only_when_the_place_changed(stage):
    scene, guest = stage
    icon = DesktopIcon("Mover", "computer", at=(40, 40))
    scene.add(icon)
    guest.calls.clear()
    icon.apply()
    assert guest.named("SendMessageA") == []
    icon.shift(RIGHT * 10)
    icon.apply()
    moves = [
        c for c in guest.named("SendMessageA") if c[1][1] == win32.LVM_SETITEMPOSITION
    ]
    assert len(moves) == 1


def test_a_shift_is_kept_when_a_layout_call_on_another_icon_reads_it(stage):
    scene, guest = stage
    case = DesktopIcon("Case", "computer", at=(40, 40))
    scene.add(case)
    case.shift(RIGHT * 10)  # not sent yet
    pc = DesktopIcon("This PC", "printer")
    pc.next_to(case, DOWN, buff=40)
    scene.add(pc)
    assert listed(guest, "Case")[2:] == (50, 40)


def test_layout_between_two_icons_works_before_either_is_added():
    case = DesktopIcon("Case", "computer", at=(100, 100))
    pc = DesktopIcon("This PC", "printer")
    pc.next_to(case, DOWN, buff=40)
    assert pc.x == case.x
    assert pc.y != case.y


def test_animate_on_a_desktop_icon_is_refused_with_the_reason():
    icon = DesktopIcon("Still", "computer")
    with pytest.raises(UsageError, match="moves only in one frame"):
        _ = icon.animate


def test_a_path_move_of_a_desktop_icon_is_refused_when_played(stage):
    scene, _guest = stage
    icon = DesktopIcon("Walker", "computer", at=(40, 40))
    scene.add(icon)
    with pytest.raises(UsageError, match="moves only in one frame"):
        scene.play(MoveAlongPath(icon, [(40, 40), (200, 200)]))


def test_teleport_moves_an_icon_in_one_frame(stage):
    scene, guest = stage
    icon = DesktopIcon("Port", "computer", at=(40, 40))
    scene.add(icon)
    scene.play(Teleport(icon, to=(300, 200), aligned_edge=Vec(-1, -1)))
    assert listed(guest, "Port")[2:] == (300, 200)


def test_teleport_with_a_size_is_refused_since_the_icon_is_32_by_32(stage):
    scene, _guest = stage
    icon = DesktopIcon("Big", "computer", at=(40, 40))
    scene.add(icon)
    with pytest.raises(UsageError, match="always 32x32"):
        scene.play(Teleport(icon, size=(64, 64)))


def test_an_icon_off_the_screen_is_refused(stage):
    scene, guest = stage
    with pytest.raises(UsageError, match="off the 800x600 screen"):
        scene.add(DesktopIcon("Far", "computer", at=(790, 10)))
    assert listed(guest, "Far") is None


def test_closing_a_desktop_icon_is_refused(stage):
    scene, _guest = stage
    icon = DesktopIcon("Shut", "computer")
    scene.add(icon)
    with pytest.raises(UsageError, match="needs a window"):
        scene.play(Close(icon))


def test_removing_an_icon_not_on_stage_is_refused():
    scene = Stage()
    with pytest.raises(UsageError, match="it is not on stage"):
        scene.remove(DesktopIcon("Idle", "computer"))


def test_removing_an_icon_takes_its_folder_and_item_away(stage):
    scene, guest = stage
    icon = DesktopIcon("Gone", "computer")
    scene.add(icon)
    scene.remove(icon)
    assert listed(guest, "Gone") is None
    assert r"C:\WINDOWS\DESKTOP\Gone" not in guest.folders
    assert icon not in scene.props and icon.scene is None


def test_a_revert_forgets_the_icons_and_frees_their_labels(stage):
    scene, guest = stage
    icon = DesktopIcon("Again", "computer")
    scene.add(icon)
    # A revert puts the guest's desktop back: the folders and the items are gone.
    guest.items = [{"label": label, "x": x, "y": y} for label, x, y in STOCK]
    guest.folders.clear()
    scene._reset()
    assert icon.scene is None and scene.props == []
    scene.add(DesktopIcon("Again", "printer"))  # the old image is forgotten
    assert listed(guest, "Again") is not None


class Blank(Scene):
    desktop = desktop.Desktop("blank")


class BlankWithIcons(Scene):
    desktop = desktop.Desktop("blank", icons=True)


@pytest.fixture
def blank_stage(monkeypatch):
    """A running blank desktop: the stock icons are hidden, and the list holds them."""
    monkeypatch.setattr(win32, "ICON_TIMEOUT", 0.05)
    guest = IconGuest()
    scene = Blank()
    scene.run(FakeSession(guest), FakeVideo(guest))
    guest.calls.clear()
    return scene, guest


def calls_of(guest, name):
    return [args for function, args in guest.calls if function == name]


def delete_count(guest):
    return sum(
        1 for args in calls_of(guest, "SendMessageA") if args[1] == win32.LVM_DELETEITEM
    )


def test_on_blank_the_first_icon_shows_the_list_and_deletes_the_stock_before_its_folder(
    blank_stage,
):
    scene, guest = blank_stage
    scene.add(DesktopIcon("Alone", "computer"))
    show = guest.calls.index(("ShowWindow", (ICONS, win32.SW_SHOW)))
    delete = next(
        i
        for i, (f, a) in enumerate(guest.calls)
        if f == "SendMessageA" and a[1] == win32.LVM_DELETEITEM
    )
    mkdir = next(
        i
        for i, (f, a) in enumerate(guest.calls)
        if f == "SHChangeNotify" and a[0] == win32.SHCNE_MKDIR
    )
    assert show < delete < mkdir
    assert labels(guest) == ["Alone"]


def test_on_blank_the_fake_icon_has_no_focus_box_or_selection(blank_stage):
    scene, guest = blank_stage
    scene.add(DesktopIcon("Quiet", "computer"))
    assert guest.state_calls == [(-1, 0, win32.LVIS_FOCUSED | win32.LVIS_SELECTED)]


def test_a_second_fake_icon_on_blank_deletes_nothing_more(blank_stage):
    scene, guest = blank_stage
    scene.add(DesktopIcon("First", "computer"))
    deleted = delete_count(guest)
    scene.add(DesktopIcon("Second", "printer"))
    assert delete_count(guest) == deleted
    assert labels(guest) == ["First", "Second"]


def test_a_backdrop_of_another_colour_deletes_the_stock_items_it_brings_back(
    blank_stage,
):
    scene, guest = blank_stage
    scene.add(DesktopIcon("Alone", "computer"))
    scene.play(Backdrop((0, 128, 128)))
    assert labels(guest) == ["Alone"]


def test_a_deleted_stock_label_is_refused_on_blank(blank_stage):
    scene, _guest = blank_stage
    scene.add(DesktopIcon("First", "computer"))
    with pytest.raises(UsageError, match="stock icon this scene deleted"):
        scene.add(DesktopIcon("My Computer", "printer"))


def test_removing_the_last_fake_icon_on_blank_hides_the_list(blank_stage):
    scene, guest = blank_stage
    icon = DesktopIcon("Only", "computer")
    scene.add(icon)
    assert ICONS in guest.visible
    scene.remove(icon)
    assert ICONS not in guest.visible
    assert scene._scene_icon_list_shown is False


def test_on_blank_the_list_stays_shown_while_another_fake_icon_is_on_stage(blank_stage):
    scene, guest = blank_stage
    first = DesktopIcon("Keep", "computer")
    scene.add(first)
    second = DesktopIcon("Drop", "printer")
    scene.add(second)
    scene.remove(second)
    assert ICONS in guest.visible
    assert scene._scene_icon_list_shown is True


def test_on_stock_nothing_is_deleted_and_the_list_is_never_hidden(stage):
    scene, guest = stage
    icon = DesktopIcon("Beside", "computer")
    scene.add(icon)
    scene.remove(icon)
    assert len(guest.items) == len(STOCK)
    assert delete_count(guest) == 0
    assert ("ShowWindow", (ICONS, win32.SW_HIDE)) not in guest.calls
    assert guest.state_calls == []


def test_on_blank_with_the_icons_option_on_nothing_is_deleted(monkeypatch):
    monkeypatch.setattr(win32, "ICON_TIMEOUT", 0.05)
    guest = IconGuest()
    scene = BlankWithIcons()
    scene.run(FakeSession(guest), FakeVideo(guest))
    guest.calls.clear()
    icon = DesktopIcon("Mixed", "computer")
    scene.add(icon)
    scene.remove(icon)
    assert len(guest.items) == len(STOCK)
    assert delete_count(guest) == 0
    assert guest.state_calls == []
    assert scene._scene_icon_list_shown is False


def test_a_failed_first_icon_on_blank_hides_the_list_again(blank_stage):
    scene, guest = blank_stage
    guest.ignore_mkdir = True
    with pytest.raises(GuestError, match="never showed"):
        scene.add(DesktopIcon("Ghost", "computer"))
    assert ICONS not in guest.visible
    assert scene._scene_icon_list_shown is False
    assert scene.props == []


def test_a_revert_clears_the_list_flag_and_the_deleted_labels(blank_stage):
    scene, guest = blank_stage
    scene.add(DesktopIcon("Before", "computer"))
    guest.items = [{"label": label, "x": x, "y": y} for label, x, y in STOCK]
    guest.folders.clear()
    scene._reset()
    assert scene._scene_icon_list_shown is False
    assert scene._scene_deleted_stock == []


def state_with_icons(folder, icons):
    """A state file holding `icons`, written in `folder`, loaded and checked."""
    path = folder / "state.json"
    path.write_text(
        json.dumps({"version": 1, "desktop": {"icons": icons}}), encoding="utf-8"
    )
    return load_state(path)


def provided(folder, name="case.ico"):
    from test_icons import bmp_entry, ico

    data = ico([(32, 32, 32, bmp_entry([(200, 10, 10, 255)] * 1024, 24))])
    (folder / name).write_bytes(data)
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest()}


def both_kinds(folder):
    return [
        {
            "id": "pc",
            "label": "This PC",
            "at": [40, 40],
            "image": {"guest": r"C:\WINDOWS\SYSTEM\shell32.dll", "index": 15},
        },
        {
            "id": "case",
            "label": "My Briefcase",
            "at": [100, 120],
            "image": provided(folder),
        },
    ]


def test_applying_then_checking_a_state_with_both_kinds_of_icon_passes(stage, tmp_path):
    scene, guest = stage
    state = state_with_icons(tmp_path, both_kinds(tmp_path))
    props = apply_state(scene, state)
    check_state(guest, scene.space, state, props)
    assert listed(guest, "This PC")[2:] == (40, 40)
    assert listed(guest, "My Briefcase")[2:] == (100, 120)


def test_a_missing_icon_is_reported_by_its_id(stage, tmp_path):
    scene, guest = stage
    state = state_with_icons(tmp_path, both_kinds(tmp_path))
    props = apply_state(scene, state)
    guest.items = [item for item in guest.items if item["label"] != "This PC"]
    with pytest.raises(StateMismatch) as caught:
        check_state(guest, scene.space, state, props)
    assert "desktop.icons[pc]: 'This PC' isn't on the desktop" in str(caught.value)


def test_a_moved_icon_is_reported_with_the_place_it_has(stage, tmp_path):
    scene, guest = stage
    state = state_with_icons(tmp_path, both_kinds(tmp_path))
    props = apply_state(scene, state)
    listed_pc = next(item for item in guest.items if item["label"] == "This PC")
    listed_pc["x"] += 50
    with pytest.raises(StateMismatch) as caught:
        check_state(guest, scene.space, state, props)
    assert "desktop.icons[pc]: at [40, 40] wanted, the guest has [90, 40]" in str(
        caught.value
    )


def test_a_wallpaper_sample_point_under_an_icon_is_skipped():
    icon = IconState("case", "My Briefcase", (400, 300), ("C:\\WINDOWS\\x.dll", 0))
    state = State(Path("s.json"), None, (), None, DesktopState(icons=(icon,)))
    # The first point of the four, the centre (400, 300), is under the icon's cell.
    assert wallpaper_sample(state, 800, 600, 572) == (200, 150)


def test_a_capture_holds_the_icons_copies_the_provided_image_and_loads_back(
    stage, tmp_path
):
    scene, _guest = stage
    scene.add(DesktopIcon("This PC", "computer", at=(40, 40)), id="pc")
    provided(tmp_path, "case.ico")
    case = DesktopIcon("My Briefcase", tmp_path / "case.ico", at=(100, 120))
    scene.add(case, id="case")
    state = scene.get_state(tmp_path / "cap.json")
    by_id = {icon.id: icon for icon in state.desktop.icons}
    assert by_id["pc"].image == (r"C:\WINDOWS\SYSTEM\shell32.dll", 15)
    assert by_id["pc"].at == (40, 40)
    assert by_id["case"].label == "My Briefcase" and by_id["case"].at == (100, 120)
    copied = tmp_path / "cap.files" / "desktop" / "icons" / "case.ico"
    assert copied.read_bytes() == (tmp_path / "case.ico").read_bytes()
    assert by_id["case"].image.path == copied.resolve()


def test_a_capture_with_an_icon_that_has_no_id_is_refused(stage, tmp_path):
    scene, _guest = stage
    scene.add(DesktopIcon("Nameless", "computer"))
    with pytest.raises(UsageError, match="DesktopIcon 'Nameless' needs an id"):
        scene.get_state(tmp_path / "cap.json")


def test_a_provided_image_is_recorded_as_a_dependency_by_its_content(stage, tmp_path):
    scene, _guest = stage
    provided(tmp_path, "case.ico")
    path = tmp_path / "case.ico"
    scene.add(DesktopIcon("Dep", path), id="dep")
    recorded = scene._recorded_path(path.resolve())
    assert scene._deps[recorded] == hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "image",
    [
        ("shell32.dll",),
        ("shell32.dll", 3, 4),
        (7, 3),
        ("shell32.dll", -1),
        ("shell32.dll", True),
        ("f", 1.0),
    ],
)
def test_a_badly_shaped_image_pair_is_a_usage_error_that_says_the_shape(image):
    with pytest.raises(UsageError, match="a pair is"):
        DesktopIcon("Case", image)


@pytest.mark.parametrize(
    "at",
    [(1,), (1, 2, 3), ("a", 2), (1, True), (float("nan"), 0), (0, float("inf")), 5],
)
def test_a_place_that_is_not_a_pair_of_finite_numbers_is_a_usage_error(at):
    with pytest.raises(UsageError, match="must be a pair of numbers"):
        DesktopIcon("Case", "computer", at=at)


def test_a_place_of_whole_numbers_or_floats_is_accepted():
    assert DesktopIcon("Case", "computer", at=(4, 2.5)).x == 4


def test_a_folder_that_fails_partway_through_its_make_is_taken_away_again(stage):
    scene, guest = stage
    real_put_file = guest.put_file

    def refuse_the_ini(path, data):
        if path.endswith("desktop.ini"):
            raise GuestError("the disk is full")
        real_put_file(path, data)

    guest.put_file = refuse_the_ini
    with pytest.raises(GuestError, match="the disk is full"):
        scene.add(DesktopIcon("Ghost", "computer"))
    assert rf"{win32.DESKTOP_FOLDER}\Ghost" not in guest.folders
    assert scene.props == []
