"""DesktopIcon: a fake icon on the guest's desktop, a folder Explorer lists as an item.

The folder is named for the label and its desktop.ini names the image (see
experiments/desktop-icons/README.md). The place is the top left of the 32x32 image, set with
LVM_SETITEMPOSITION. A fake icon moves in one frame only: animated desktop icons are out of scope.
"""

from __future__ import annotations

import contextlib
import hashlib
import math
from pathlib import Path

from ..base.props import Prop
from ..desktop import (
    check_guest_image,
    clear_item_state,
    delete_items,
    desktop_items,
    make_icon_folder,
    place_item,
    remove_icon_folder,
    show_icon_list,
)
from ..errors import GuestError, UsageError
from ..guest import guestfiles, win32
from ..guest.bridge import wait_for
from ..guest.icons import ICON_SIZE, PROVIDED_SUFFIXES, guest_icon

ONE_FRAME = (
    "a DesktopIcon moves only in one frame: change its place and let the next frame show it "
    "(animated desktop icons are out of scope, docs/design/decisions.md)"
)


class DesktopIcon(Prop):
    """A label and an image on the desktop, at a place a scene chooses.

    `image` is a key of `SHELL_ICONS` (such as "computer"), a `(guest file, index)` pair, or a
    host path to an .ico or 32x32 .png. `at` is the top left of the image; without it the icon
    is at (0, 0) until a layout call moves it. The box is the 32x32 image, so layout calls
    centre the picture, and the label hangs below it.
    """

    one_frame_moves = True
    removable = True

    def __init__(
        self,
        label: str,
        image,
        *,
        at: tuple[int, int] | None = None,
        _data: bytes | None = None,
    ):
        if (problem := guestfiles.label_problem(label)) is not None:
            raise UsageError(f"DesktopIcon label {label!r} {problem}")
        self.label = label
        self.source = (
            None  # (host path, bytes) of a provided image, for the dependency hash
        )
        self._guest_image: tuple[str, int] | None = None
        self._ico: bytes | None = None
        self._image_key: tuple = ()
        self._placed: tuple[int, int] | None = None
        self._read_image(image, _data)
        if at is not None and (
            not isinstance(at, (tuple, list))
            or len(at) != 2
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in at)
        ):
            raise UsageError(
                f"DesktopIcon at {at!r} must be a pair of numbers: the top left "
                "of the icon, as (x, y) in guest px"
            )
        x, y = at if at is not None else (0, 0)
        super().__init__(x, y, ICON_SIZE, ICON_SIZE)

    def _read_image(self, image, data: bytes | None) -> None:
        if isinstance(image, tuple):
            if (
                len(image) != 2
                or not isinstance(image[0], str)
                or type(image[1]) is not int
                or image[1] < 0
            ):
                raise UsageError(
                    f"DesktopIcon image {image!r}: a pair is (guest file, index), "
                    "with a guest path and an index of 0 or more"
                )
            file, index = image
            self._guest_image = (file, index)
        elif isinstance(image, str) and not any(c in image for c in "./\\"):
            if image not in win32.SHELL_ICONS:
                raise UsageError(
                    f"DesktopIcon image {image!r} isn't a named icon; use one of "
                    f"{', '.join(win32.SHELL_ICONS)}, a (file, index) pair, or an .ico or .png path"
                )
            self._guest_image = win32.SHELL_ICONS[image]
        else:
            path = Path(image)
            if path.suffix.lower() not in PROVIDED_SUFFIXES:
                raise UsageError(
                    f"DesktopIcon image {str(path)!r} must be an .ico or a 32x32 .png file"
                )
            if data is None:  # a state already read and checked it
                data = guestfiles.read_host_file(path)
            self._ico = guest_icon(data, str(path))
            self.source = (path.resolve(), data)
        if self._guest_image is not None:
            self._image_key = ("guest", *self._guest_image)
        else:
            self._image_key = ("provided", hashlib.sha256(self._ico).hexdigest())

    @classmethod
    def from_state(cls, icon) -> DesktopIcon:
        """The prop for one of a state's icons. The loader has read and checked its image."""
        if isinstance(icon.image, tuple):  # a guest pair
            return cls(icon.label, icon.image, at=icon.at)
        return cls(icon.label, icon.image.path, at=icon.at, _data=icon.image.data)

    def to_state(self, files: Path) -> dict:
        """The icon's label, place and image for a state file. A provided image is copied
        to `files/desktop/icons/<id><suffix>`, under the id the scene gives it."""
        x, y = self.rect[:2]
        state: dict = {"label": self.label, "at": [x, y]}
        if self._guest_image is not None:
            file, index = self._guest_image
            state["image"] = {"guest": file, "index": index}
            return state
        host_path, data = self.source
        target = (
            files / "desktop" / "icons" / f"{self.state_id}{host_path.suffix.lower()}"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        state["image"] = {
            "file": target.relative_to(files.parent).as_posix(),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        return state

    # The box is the 32x32 image, so the size never changes.

    def resize(self, width: float, height: float):
        if (width, height) != (ICON_SIZE, ICON_SIZE):
            raise UsageError(
                f"DesktopIcon {self.label!r} is always {ICON_SIZE}x{ICON_SIZE}"
            )
        return self

    def set_rect(self, x: float, y: float, width: float, height: float):
        self.resize(width, height)
        self.x, self.y = x, y
        return self

    def scale(self, factor: float):
        if factor != 1:
            raise UsageError(
                f"DesktopIcon {self.label!r} is always {ICON_SIZE}x{ICON_SIZE}"
            )
        return self

    @property
    def animate(self):
        raise UsageError(ONE_FRAME)

    @property
    def _key(self) -> str:
        return self.label.casefold()

    def _check_on_screen(self) -> None:
        left, top, right, bottom = self.rect
        width, height = self.space.screen
        if left < 0 or top < 0 or right > width or bottom > height:
            raise UsageError(
                f"DesktopIcon {self.label!r} at {(left, top)} is off the {width}x{height} "
                f"screen: its {ICON_SIZE}x{ICON_SIZE} image must fit on it"
            )

    def _listed(self):
        """This icon's (label, index, x, y) in the desktop list, or None."""
        return desktop_items(self.guest).get(self._key)

    def attach(self, scene) -> None:
        known = scene._scene_icon_images.get(self._key)
        if known is not None and known != self._image_key:
            raise UsageError(
                f"DesktopIcon {self.label!r} was used earlier in this run with another image; "
                "Windows 98 keeps showing the first one until a revert, so use another label"
            )
        super().attach(scene)
        try:
            self._add_to_guest()
        except BaseException:
            self.scene = None
            raise
        scene._scene_icon_images[self._key] = self._image_key

    def _add_to_guest(self) -> None:
        self._check_on_screen()
        guest = self.guest
        listed = self._listed()
        if listed is not None:
            raise UsageError(
                f"DesktopIcon {self.label!r} clashes with {listed[0]!r}, already on the desktop: "
                "use another label"
            )
        if self._key in {label.casefold() for label in self.scene._scene_deleted_stock}:
            raise UsageError(
                f"DesktopIcon {self.label!r} clashes with a stock icon this scene deleted from "
                "the desktop: use another label"
            )
        if self._guest_image is not None:
            file, index = self._guest_image
            check_guest_image(guest, file, index)
        else:
            # The shell caches a desktop icon by file name, not folder: two images both called
            # ICON.ICO show the first one (experiments/desktop-icons/README.md, probe_icons_6).
            # So the name carries the image's own hash; the hash folder stays too.
            digest = hashlib.sha256(self._ico).hexdigest()
            file = guestfiles.ensure(guest, self._ico, f"ICON{digest[:7]}.ICO")
            index = 0
        try:
            self._show_fake_list()
            make_icon_folder(guest, self.label, file, index)
            self._place_on_guest()
        except BaseException:
            # A folder that failed partway through its make is still on the guest.
            with contextlib.suppress(Exception):
                remove_icon_folder(guest, self.label)
            self._hide_fake_list_if_none_left()
            raise
        self._placed = self.rect[:2]

    def _place_on_guest(self) -> None:
        """Wait for the folder's item, place it, clear its focus, and check the place."""
        guest = self.guest
        x, y = self.rect[:2]
        try:
            if wait_for(self._listed, win32.ICON_TIMEOUT, win32.CLOSE_POLL) is None:
                raise GuestError(f"{self.label!r} never showed on the desktop")
            place_item(guest, self.label, x, y)
            if self._stock_is_off():
                clear_item_state(guest)
            guest.sync()
            self._check_place((x, y))
        except BaseException:
            with contextlib.suppress(Exception):
                remove_icon_folder(guest, self.label)
            raise

    def _stock_is_off(self) -> bool:
        return not self.scene._stock_icons_on()

    def _show_fake_list(self) -> None:
        """On the first fake icon of a desktop with stock icons off: show the list and delete
        the stock items from it, before the folder is made (the order the probe measured)."""
        scene = self.scene
        if not self._stock_is_off() or scene._scene_icon_list_shown:
            return
        show_icon_list(self.guest, True)
        scene._scene_icon_list_shown = True
        _delete_stock(scene)

    def _hide_fake_list_if_none_left(self) -> None:
        """Hide the list again once no fake icon is on stage (this one is not counted)."""
        scene = self.scene
        if not scene._scene_icon_list_shown:
            return
        if any(isinstance(p, DesktopIcon) and p is not self for p in scene.props):
            return
        show_icon_list(self.guest, False)
        scene._scene_icon_list_shown = False

    def _check_place(self, wanted: tuple[int, int]) -> tuple[int, int]:
        """Read the place back, and raise GuestError if it isn't `wanted`. Returns it."""
        listed = self._listed()
        if listed is None:
            raise GuestError(f"{self.label!r} is no longer on the desktop")
        found = (listed[2], listed[3])
        if found != wanted:
            raise GuestError(
                f"{self.label!r} is at {found} on the desktop, not at {wanted} where it was placed"
            )
        return found

    def apply(self) -> None:
        if self.scene is None:
            return
        place = self.rect[:2]
        if place == self._placed:
            return
        self._check_on_screen()
        place_item(self.guest, self.label, *place)
        self.guest.sync()
        self._check_place(place)
        self._placed = place

    def refresh(self) -> None:
        """Send a pending move, then read the real place back into the box."""
        if self.scene is None:
            return
        self.apply()
        listed = self._listed()
        if listed is None:
            return
        self.x, self.y = listed[2], listed[3]
        self._placed = (listed[2], listed[3])

    def remove(self) -> None:
        remove_icon_folder(self.guest, self.label)
        gone = wait_for(
            lambda: None if self._listed() else True,
            win32.ICON_TIMEOUT,
            win32.CLOSE_POLL,
        )
        if gone is None:
            raise GuestError(
                f"{self.label!r} is still on the desktop after its folder went"
            )
        self._placed = None
        self._hide_fake_list_if_none_left()


def _delete_stock(scene) -> None:
    """Delete every stock item that no fake icon on stage claims, and keep the labels deleted."""
    keep = {p.label for p in scene.props if isinstance(p, DesktopIcon)}
    scene._scene_deleted_stock.extend(delete_items(scene.guest, keep))


def hide_stock_again(scene) -> None:
    """Delete the stock items a desktop colour change brought back, while fake icons are shown.

    Measured: a change to a different colour brings all seven stock items back on a blank desktop
    with a fake icon; a change to the colour already shown brings none back
    (experiments/desktop-icons/README.md). `Backdrop` calls this after it sets the colour.
    """
    if scene._scene_icon_list_shown:
        _delete_stock(scene)
