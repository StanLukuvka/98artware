"""States: hand-written JSON files describing a static starting desktop.

A state is checked completely when it is loaded, before the guest is
touched, so a mistake in the file never leaves a half-made desktop.

    {
      "version": 1,
      "display": [800, 600, 16],
      "desktop": {"fill_colour": [0, 128, 128],
                  "wallpaper": {"file": "assets/wall.bmp", "sha256": "..."},
                  "style": "center" | "tile" | "stretch"},
      "windows": [
        {"id": "flower", "app": "picture" | "notepad", "title": "Flower",
         "at": [60, 60], "size": [300, 220], "show": "normal",
         "open": {"file": "assets/flower.bmp", "sha256": "..."}},
        {"id": "note", "app": "notepad", "at": [100, 80], "size": [320, 200],
         "text": {"file": "assets/note.txt", "sha256": "..."}}
      ],
      "stack": ["flower", "note"],
      "pointer": [400, 500]
    }

`windows` is in creation order (Windows 98 orders taskbar buttons by it). `stack`
is optional: the window ids back to front, the last on top and active. Without it
the list order is the z-order too.
Anything a state leaves out stays as it is on the baseline. Files are found
relative to the state file, and their hash must match. Unknown fields fail.
A notepad window's `text` is the contents of its edit box, set after it opens, and its
`selection` is [start, end], the character offsets of the selected text or caret
(default [0, 0]).

`desktop` is optional, and so is each part of it. `fill_colour` is the plain desktop colour
behind the icons and around a centred wallpaper (Windows calls it "Desktop" in Display
Properties, Appearance), not the taskbar or selection colour. `style` needs a wallpaper
(default "center"). The wallpaper reaches the guest on a CD, so a state without
one never touches the drive. Desktop icons and the tray come later.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

from .actions.apps import APPS
from .desktop import STYLES, resolve_colour
from .errors import Art98Error, NotFound, UsageError
from .guest.guestfiles import (
    check_bmp,
    check_text,
    label_problem,
    name_problem,
    title_problem,
)
from .guest.icons import PROVIDED_SUFFIXES, guest_icon
from .guest.win32 import DISPLAY_SIZES

VERSION = 1
SHOWS = ("normal", "minimized", "maximized")
DEPTHS = (8, 16, 24, 32)
TOP_FIELDS = {"version", "display", "desktop", "windows", "stack", "pointer"}
DESKTOP_FIELDS = {"fill_colour", "wallpaper", "style", "icons"}
ICON_FIELDS = {"id", "label", "at", "image"}
IMAGE_GUEST_FIELDS = {"guest", "index"}
WINDOW_FIELDS = {
    "id",
    "app",
    "title",
    "at",
    "size",
    "show",
    "open",
    "text",
    "selection",
}
FILE_FIELDS = {"file", "sha256"}
LATER = {"focus": "order the windows instead: the last one is active"}
LATER_DESKTOP = {"tray": "the tray comes after this milestone"}
# Each release removes the older entries, like `RETIRED` in scene.py.
RENAMED_DESKTOP = {"colour": "fill_colour"}
RENAMED_NONE: dict = {}


def problem_text(path: Path | str, problems: list[str]) -> str:
    """The message of an error about a state file: its path, then one line per problem."""
    return f"{path}:\n" + "\n".join(f"  {p}" for p in problems)


class StateError(Art98Error, ValueError):
    """A state file that can't be used, with every problem found in it."""

    def __init__(self, path: Path | str, problems: list[str]):
        self.path, self.problems = Path(path), problems
        super().__init__(problem_text(path, problems))


@dataclass(frozen=True)
class FileRef:
    path: Path
    sha256: str
    data: bytes


@dataclass(frozen=True)
class WindowState:
    id: str
    app: str
    title: str
    at: tuple[int, int]
    size: tuple[int, int]
    show: str = "normal"
    open: FileRef | None = None
    text: FileRef | None = None
    selection: tuple[int, int] | None = None


@dataclass(frozen=True)
class IconState:
    """A fake desktop icon: a label, an image and a place. `image` is a guest pair or a file."""

    id: str
    label: str
    at: tuple[int, int]
    image: FileRef | tuple[str, int]


@dataclass(frozen=True)
class DesktopState:
    fill_colour: tuple[int, int, int] | None = None
    wallpaper: FileRef | None = None
    style: str = "center"
    icons: tuple[IconState, ...] = ()


@dataclass(frozen=True)
class State:
    path: Path
    display: tuple[int, int, int] | None
    windows: tuple[WindowState, ...]
    pointer: tuple[int, int] | None
    desktop: DesktopState | None = None
    stack: tuple[str, ...] | None = None  # window ids, back to front
    sha256: str = ""  # of the bytes load_state read; "" for a State built by hand

    def files(self) -> tuple[FileRef, ...]:
        """Every file the state points at: the wallpaper, the provided icon images, then each
        window's open and text."""
        refs = [self.desktop.wallpaper] if self.desktop else []
        if self.desktop:
            refs += [
                icon.image
                for icon in self.desktop.icons
                if isinstance(icon.image, FileRef)
            ]
        for window in self.windows:
            refs += [window.open, window.text]
        return tuple(ref for ref in refs if ref is not None)

    @property
    def back_to_front(self) -> tuple[WindowState, ...]:
        """The windows in z-order: `stack` if given, else the list order."""
        if self.stack is None:
            return self.windows
        by_id = {w.id: w for w in self.windows}
        return tuple(by_id[i] for i in self.stack)

    def window(self, id: str) -> WindowState:
        for window in self.windows:
            if window.id == id:
                return window
        raise NotFound(f"{self.path} has no window {id!r}")


def _whole_numbers(value, count: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) == count
        and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
    )


class _Reader:
    def __init__(self, path: Path):
        self.path, self.base, self.problems = path, path.parent, []

    def fail(self, where: str, message: str) -> None:
        self.problems.append(f"{where}: {message}")

    def fields(
        self,
        value,
        allowed: set[str],
        where: str,
        later: dict = LATER,
        renamed: dict = RENAMED_NONE,
    ) -> bool:
        if not isinstance(value, dict):
            self.fail(where, "should be an object")
            return False
        for key in sorted(set(value) - allowed):
            reason = later.get(key)
            if key in renamed:
                message = f"renamed to {renamed[key]}"
            elif reason:
                message = f"not supported yet: {reason}"
            else:
                message = "unknown field"
            self.fail(f"{where}.{key}" if where != "state" else key, message)
        return True

    def numbers(self, value, count: int, where: str, positive: bool = False):
        if not _whole_numbers(value, count):
            self.fail(where, f"needs {count} whole numbers")
            return None
        if positive and any(v <= 0 for v in value):
            self.fail(where, "needs numbers above 0")
            return None
        return tuple(value)

    def file(self, value, where: str) -> FileRef | None:
        if not self.fields(value, FILE_FIELDS, where):
            return None
        name, digest = value.get("file"), value.get("sha256")
        if not isinstance(name, str) or not name:
            self.fail(f"{where}.file", "needs a path, relative to the state file")
            return None
        path = (self.base / name).resolve()
        if not path.is_file():
            self.fail(f"{where}.file", f"{path} doesn't exist")
            return None
        try:
            data = path.read_bytes()
        except OSError as error:
            self.fail(f"{where}.file", f"can't read {path}: {error.strerror}")
            return None
        actual = hashlib.sha256(data).hexdigest()
        if isinstance(digest, str):
            digest = digest.lower()
        if digest != actual:
            self.fail(
                f"{where}.sha256",
                f"should be {actual} for {name}"
                + ("" if digest is None else f", not {digest}"),
            )
            return None
        return FileRef(path, actual, data)

    def icon(self, value, where: str) -> IconState | None:
        if not self.fields(value, ICON_FIELDS, where):
            return None
        problems = len(self.problems)
        id_ = value.get("id")
        if problem := id_problem(id_):
            self.fail(f"{where}.id", problem)
        label = value.get("label")
        if not isinstance(label, str):
            self.fail(f"{where}.label", "needs text")
        elif problem := label_problem(label):
            self.fail(f"{where}.label", f"{label!r} {problem}")
        at = self.numbers(value.get("at"), 2, f"{where}.at")
        image = self.icon_image(value.get("image"), f"{where}.image")
        if len(self.problems) > problems:
            return None
        return IconState(id_, label, at, image)

    def icon_image(self, value, where: str):
        """A guest pair, or a provided file that the converter reads (it must be an ICO or a
        32x32 PNG). Returns the pair, a FileRef, or None after a problem."""
        if isinstance(value, dict) and "guest" in value:
            if not self.fields(value, IMAGE_GUEST_FIELDS, where):
                return None
            guest, index = value.get("guest"), value.get("index")
            problems = len(self.problems)
            if not isinstance(guest, str) or not guest:
                self.fail(f"{where}.guest", "needs a path on the guest")
            if not isinstance(index, int) or isinstance(index, bool) or index < 0:
                self.fail(f"{where}.index", "needs a whole number, 0 or more")
            if len(self.problems) > problems:
                return None
            return (guest, index)
        ref = self.file(value, where)
        if ref is None:
            return None
        if ref.path.suffix.lower() not in PROVIDED_SUFFIXES:
            self.fail(f"{where}.file", "should be an .ico or a 32x32 .png file")
            return None
        try:
            guest_icon(ref.data, str(ref.path))
        except UsageError as error:
            self.fail(f"{where}.file", str(error))
            return None
        return ref

    def desktop(self, value, where: str) -> DesktopState | None:
        if not self.fields(
            value, DESKTOP_FIELDS, where, LATER_DESKTOP, RENAMED_DESKTOP
        ):
            return None
        problems = len(self.problems)
        fill_colour = wallpaper = None
        if "fill_colour" in value:
            fill_colour = self.numbers(value["fill_colour"], 3, f"{where}.fill_colour")
            if fill_colour:
                try:
                    resolve_colour(fill_colour)
                except UsageError as error:
                    self.fail(f"{where}.fill_colour", str(error))
        if "wallpaper" in value:
            wallpaper = self.file(value["wallpaper"], f"{where}.wallpaper")
            if wallpaper is not None:
                try:
                    check_bmp(wallpaper.data, str(wallpaper.path))
                except UsageError as error:
                    self.fail(f"{where}.wallpaper", str(error))
        style = value.get("style", "center")
        if "style" in value and "wallpaper" not in value:
            self.fail(f"{where}.style", "needs a wallpaper")
        elif not isinstance(style, str) or style not in STYLES:
            self.fail(
                f"{where}.style", f"should be one of {', '.join(STYLES)}, not {style!r}"
            )
        icons = self.icons(value.get("icons", []), f"{where}.icons")
        if len(self.problems) > problems:
            return None
        return DesktopState(fill_colour, wallpaper, style, icons)

    def icons(self, raw, where: str) -> tuple[IconState, ...]:
        """Each icon checked, with the labels unique ignoring case and each id unique."""
        if not isinstance(raw, list):
            self.fail(where, "should be a list of icons")
            return ()
        found, labels = [], set()
        for index, item in enumerate(raw):
            icon = self.icon(item, f"{where}[{index}]")
            if icon is None:
                continue
            if icon.label.casefold() in labels:
                self.fail(f"{where}[{index}].label", f"{icon.label!r} is used twice")
            labels.add(icon.label.casefold())
            found.append(icon)
        return tuple(found)

    def window(self, value, where: str) -> WindowState | None:
        if not self.fields(value, WINDOW_FIELDS, where):
            return None
        problems = len(self.problems)
        id_ = value.get("id")
        if problem := id_problem(id_):
            self.fail(f"{where}.id", problem)
        app = value.get("app")
        known = isinstance(app, str) and app in APPS
        if not known:
            self.fail(
                f"{where}.app", f"should be one of {', '.join(APPS)}, not {app!r}"
            )
        title = value.get("title")
        if title is not None and not isinstance(title, str):
            self.fail(f"{where}.title", "needs text")
        elif title is not None and title_problem(title):
            self.fail(f"{where}.title", f"{title!r} {title_problem(title)}")
        at = self.numbers(value.get("at"), 2, f"{where}.at")
        size = self.numbers(value.get("size"), 2, f"{where}.size", positive=True)
        show = value.get("show", "normal")
        if show not in SHOWS:
            self.fail(
                f"{where}.show", f"should be one of {', '.join(SHOWS)}, not {show!r}"
            )
        opened = None
        if "open" in value:
            opened = self.file(value["open"], f"{where}.open")
            if opened is not None and name_problem(opened.path.name):
                self.fail(
                    f"{where}.open.file",
                    f"{opened.path.name!r} can't be a file name on the"
                    f" guest: it {name_problem(opened.path.name)}",
                )
            elif opened is not None and known:
                try:
                    APPS[app].check_file(opened.data, str(opened.path))
                except UsageError as error:
                    self.fail(f"{where}.open", str(error))
        text = None
        if "text" in value:
            if known and "text" not in APPS[app].state_fields:
                self.fail(f"{where}.text", f"{app} windows can't have text")
            else:
                text = self.file(value["text"], f"{where}.text")
                if text is not None:
                    try:
                        check_text(text.data, str(text.path))
                    except UsageError as error:
                        self.fail(f"{where}.text", str(error))
        selection = None
        if "selection" in value:
            if known and "selection" not in APPS[app].state_fields:
                self.fail(f"{where}.selection", f"{app} windows can't have a selection")
            else:
                selection = self.numbers(value["selection"], 2, f"{where}.selection")
                if selection and not 0 <= selection[0] <= selection[1]:
                    self.fail(f"{where}.selection", "needs 0 <= start <= end")
        if len(self.problems) > problems:
            return None
        if title is None:
            title = APPS[app].default_title(opened.path if opened else None)
        return WindowState(id_, app, title, at, size, show, opened, text, selection)

    def state(self, value) -> State | None:
        if not self.fields(value, TOP_FIELDS, "state"):
            return None
        if value.get("version") != VERSION:
            self.fail("version", f"should be {VERSION}")
        display = None
        if "display" in value:
            display = self.numbers(value["display"], 3, "display", positive=True)
            if display and display[:2] not in DISPLAY_SIZES:
                sizes = ", ".join(f"{w}x{h}" for w, h in DISPLAY_SIZES)
                self.fail("display", f"size should be one of {sizes}")
            if display and display[2] not in DEPTHS:
                self.fail("display", f"colour depth should be one of {DEPTHS}")
        desktop = (
            self.desktop(value["desktop"], "desktop") if "desktop" in value else None
        )
        windows, seen = [], set()
        # Icons and windows share one namespace of ids; `seen` holds window ids only.
        icon_ids = set()
        for index, icon in enumerate(desktop.icons if desktop else ()):
            if icon.id in icon_ids:
                self.fail(f"desktop.icons[{index}].id", f"{icon.id!r} is used twice")
            icon_ids.add(icon.id)
        raw = value.get("windows", [])
        if not isinstance(raw, list):
            self.fail("windows", "should be a list, back to front")
            raw = []
        for index, item in enumerate(raw):
            window = self.window(item, f"windows[{index}]")
            if window is None:
                continue
            if window.id in seen or window.id in icon_ids:
                self.fail(f"windows[{index}].id", f"{window.id!r} is used twice")
            seen.add(window.id)
            windows.append(window)
        stack = None
        if "stack" in value:
            ids = value["stack"]
            if (
                not isinstance(ids, list)
                or sorted(map(str, ids)) != sorted(seen)
                or (len(set(map(str, ids))) != len(ids))
            ):
                self.fail("stack", "should list every window id once, back to front")
            else:
                stack = tuple(ids)
        pointer = None
        if "pointer" in value:
            pointer = self.numbers(value["pointer"], 2, "pointer")
            if pointer and min(pointer) < 0:
                self.fail("pointer", "can't be negative")
            elif (
                pointer
                and display
                and not (pointer[0] < display[0] and pointer[1] < display[1])
            ):
                self.fail(
                    "pointer", f"should be on the {display[0]}x{display[1]} screen"
                )
        if self.problems:
            return None
        return State(self.path, display, tuple(windows), pointer, desktop, stack)


def id_problem(id) -> str | None:
    """Why `id` can't name a window (it becomes a folder name), or None if it can."""
    if not isinstance(id, str) or not id:
        return "needs a name"
    if not all(c.isascii() and (c.isalnum() or c in "_-") for c in id):
        return f"{id!r} should be letters, digits, _ and - only"
    return None


def load_state(path: Path | str) -> State:
    """Read and check a state file, or raise StateError listing every problem."""
    path = Path(path).resolve()
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise StateError(path, ["the file doesn't exist"]) from None
    except OSError as error:
        raise StateError(path, [f"can't read the file: {error.strerror}"]) from None
    digest = hashlib.sha256(data).hexdigest()
    try:
        value = json.loads(data.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise StateError(path, [f"not valid JSON: {error}"]) from None
    reader = _Reader(path)
    state = reader.state(value)
    if state is None:
        raise StateError(path, reader.problems)
    return replace(state, sha256=digest)


_ORDER = {
    "top": ("version", "display", "desktop", "windows", "stack", "pointer"),
    "desktop": ("fill_colour", "wallpaper", "style", "icons"),
    "icon": ("id", "label", "at", "image"),
    "image": ("guest", "index", "file", "sha256"),
    "window": ("id", "app", "title", "at", "size", "show", "open", "text", "selection"),
    "file": ("file", "sha256"),
}
_FILE_KEYS = {"wallpaper", "open", "text"}


def _ordered(value: dict, kind: str) -> dict:
    # Keys outside the schema go last, so load_state names them.
    keys = _ORDER[kind]
    rest = sorted(set(value) - set(keys))
    return {k: value[k] for k in (*keys, *rest) if k in value}


def dump_state(state_json: dict, path: Path | str) -> State:
    """Write a state file with a fixed key order, so the bytes are the same every
    time, then load it back (checking it) and return the State."""
    out = _ordered(state_json, "top")
    if isinstance(out.get("desktop"), dict):
        out["desktop"] = _ordered(out["desktop"], "desktop")
        for key in _FILE_KEYS & set(out["desktop"]):
            out["desktop"][key] = _ordered(out["desktop"][key], "file")
        if isinstance(out["desktop"].get("icons"), list):
            icons = []
            for icon in out["desktop"]["icons"]:
                if isinstance(icon, dict):
                    icon = _ordered(icon, "icon")
                    if isinstance(icon.get("image"), dict):
                        icon["image"] = _ordered(icon["image"], "image")
                icons.append(icon)
            out["desktop"]["icons"] = icons
    if isinstance(out.get("windows"), list):
        windows = []
        for window in out["windows"]:
            window = _ordered(window, "window")
            for key in _FILE_KEYS & set(window):
                window[key] = _ordered(window[key], "file")
            windows.append(window)
        out["windows"] = windows
    Path(path).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return load_state(path)
