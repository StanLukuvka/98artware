"""BigText: Windows' own text at a whole-number scale, in a Picture window.

Stage 1 (`guest/text_mask.py`) reads each line from Windows as a 1-bit mask. Stage 2
(`base/bigtext_image.py`) scales and lays out the masks into one BMP. The result is
an ordinary `Picture`, so VIEW.EXE shows it and a capture saves it.
"""

from __future__ import annotations

from pathlib import Path

from ...base import bigtext_image
from ...errors import UsageError
from ...guest import guestfiles, text_mask, win32
from .picture import Picture

BMP_NAME = "bigtext.bmp"  # the picture's name in a capture


def split_lines(text: str) -> tuple[str, ...]:
    """The lines of `text`. `\\n` and `\\r\\n` both end a line; anything Windows
    can't show is refused by name."""
    if not text.strip("\r\n"):
        raise UsageError(
            "BigText text has no characters to show: pass at least one line of text"
        )
    text = text.replace("\r\n", "\n")
    if "\r" in text:
        raise UsageError(
            "BigText text has a bare carriage return (U+000D): "
            "use \\n or \\r\\n for a line break"
        )
    for char in text:
        code = ord(char)
        if char != "\n" and (code < 0x20 or code == 0x7F):
            raise UsageError(
                f"BigText text has a control character (U+{code:04X}): "
                "only printable characters and line breaks are allowed"
            )
    if outside := guestfiles.not_cp1252(text):
        raise UsageError(
            f"BigText text has {outside!r}, which Windows 1252 can't hold: "
            "use printable Windows-1252 characters"
        )
    return tuple(text.split("\n"))


class BigText(Picture):
    """Windows' own text at a whole-number scale, in a Picture window.

    `font_size` is a point size MS Sans Serif has (8, 10, 12, 14, 18 or 24).
    `font_scale` is how many output pixels each Windows pixel becomes; 1 is
    Windows' text at its real size. `bold` picks Windows' bold face. The window
    is sized to the picture plus its frame.
    """

    def __init__(
        self,
        text: str,
        *,
        font_size: int = 8,
        font_scale: int = 1,
        bold: bool = False,
        title: str | None = None,
        at: tuple[int, int] | None = None,
    ) -> None:
        # Every check runs before the guest is touched, so a bad argument leaves
        # no window and no guest call behind.
        if not isinstance(text, str):
            raise UsageError(f"BigText text must be a str, not {type(text).__name__}")
        lines = split_lines(text)
        if (
            isinstance(font_size, bool)
            or not isinstance(font_size, int)
            or font_size not in text_mask.FONT_HEIGHTS
        ):
            raise UsageError(
                f"BigText font_size {font_size!r} is not a size MS Sans Serif has: "
                "use one of 8, 10, 12, 14, 18 or 24"
            )
        if (
            isinstance(font_scale, bool)
            or not isinstance(font_scale, int)
            or font_scale < 1
        ):
            raise UsageError(
                f"BigText font_scale {font_scale!r} must be a whole number from 1: "
                "use an int such as 6"
            )
        if type(bold) is not bool:
            raise UsageError(f"BigText bold {bold!r} must be True or False")
        if title is None:
            if not lines[0]:
                raise UsageError(
                    "BigText's window title would be the first line of text, which is "
                    "empty: pass title= to name the window"
                )
            title = lines[0]
        elif not title:
            raise UsageError("BigText title is empty: pass a title that is not empty")
        if problem := guestfiles.title_problem(title):
            raise UsageError(
                f"BigText title {title!r} can't be a window title: it {problem}. "
                "Pass title= to change it"
            )
        super().__init__(title, at=at, size=None)
        self._lines = lines
        self._font_size = font_size
        self._font_scale = font_scale
        self._bold = bold

    def attach(self, scene) -> None:
        # Nothing opens a window before super().attach, so each refusal here leaves none.
        masks = [
            text_mask.line_mask(
                scene.guest, scene._line_masks, line, self._font_size, self._bold
            )
            for line in self._lines
        ]
        # Check the size before the bitmap is built: a big scale makes it slow and large.
        width, height = bigtext_image.image_size(masks, self._font_scale)
        outer = win32.frame_size(scene.guest, width, height)
        # Raise a narrow window to Windows' minimum track size, so it opens without a warning.
        outer = tuple(map(max, outer, scene.space.metrics.min_track))
        left, top, right, bottom = scene.work_area
        area_w, area_h = right - left, bottom - top
        if outer[0] > area_w or outer[1] > area_h:
            raise UsageError(
                f"the big text window needs {outer[0]}x{outer[1]} pixels, but the work area "
                f"is {area_w}x{area_h}: lower font_scale or shorten the text"
            )
        bmp_data, image_size = bigtext_image.make_bmp(masks, self._font_scale)
        self._size = outer
        self.image = Path(BMP_NAME)
        self._image_data = bmp_data
        self.image_size = image_size
        super().attach(scene)
