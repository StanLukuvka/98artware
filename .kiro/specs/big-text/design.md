# Design: big text window

Status: design checkpoint. Requirements revision 2 is accepted by the owner (decisions 1 and 2).
Three measurements by Claude Code on the real image (2026-12-03) are folded in, recorded in
requirements section 12.2. No code, doc or test is changed by this document. There is no
tasks.md yet.

**What the measurements removed.** The grey table and its lookup, the depth input to stage 2, the
display depth read (`screen_depth`, its move to `win32.py`, and the import-cycle note), the depth
refusal, the 24-bit BMP writer and the 4-bit option, the depth caveat, the caption LOGFONT read,
the row-offset and re-measure cases in stage 1, and the chunked `GetDIBits` read.

## Overview

`BigText(text, ...)` is a `Picture` subclass. It builds a BMP at attach and then runs the normal
`Picture` path, so `VIEW.EXE` shows it and a capture saves it as a `picture` entry.

Building the BMP takes two stages:

- **Stage 1** (`core/art98/guest/text_mask.py`) asks Windows for each line as a 1-bit mask, drawn
  off screen in MS Sans Serif. It is the only part that calls the guest.
- **Stage 2** (`core/art98/base/bigtext_image.py`) is pure Python. It scales each mask pixel into
  a block, lays out and centres the lines, and writes a 1-bit BMP with a two-colour palette.

The class (`core/art98/actions/programs/bigtext.py`) checks its arguments without the guest, runs
the two stages at attach, sets the window size from the guest's frame, and hands the result to
`Picture.attach`.

Nothing is added to the agent protocol, the state format, `APPS`, or the capture meta file. The
only change to an existing module's behaviour is one attribute on `Scene` (the line mask cache). The
Win32 constants are added to `win32.py`.

## Where each piece lives

| Piece | File | Why there |
| --- | --- | --- |
| `BigText` class, its argument checks, `attach` | `core/art98/actions/programs/bigtext.py` | A program is an action class in its family's folder (AGENTS.md, programs rule). It subclasses `Picture`, so it is a `Win` and gets the state behaviour for free. |
| `LineMask`, `make_bmp`, `PADDING` | `core/art98/base/bigtext_image.py` | Requirement R2.4 asks for a pure module: no guest call, no file access, standard library only. `base/` holds building blocks with no guest I/O. |
| Stage 1: `line_mask`, `FONT_HEIGHTS`, the LOGFONT read, the GDI sequence | `core/art98/guest/text_mask.py` | It makes guest calls, so it sits with the other guest code. It is a separate module because R2.4 asks for one. |
| Win32 constants and helpers: `SPI_GETNONCLIENTMETRICS`, the NONCLIENTMETRICS and LOGFONT offsets, `WS_OVERLAPPEDWINDOW`, `WHITENESS`, `DIB_RGB_COLORS`, `frame_size` | `core/art98/guest/win32.py` | R2.5, and `test_win32.py` fails on a Win32 name defined elsewhere. |
| `MAX_BLOB = 8192` | `core/art98/guest/protocol.py` | It mirrors `guest/call_proxy/agent.c`'s limit (checked 2026-12-03), and `protocol.py` is the wire format. The constant is new; `protocol.py` has none today. |
| Export of `BigText` | `core/art98/actions/programs/__init__.py` and `core/art98/anim/__init__.py` (`__all__`) | R2.1. `test_anim_docs.py` then requires the name in `scene-api.md`. |
| Line mask cache | `Scene._line_masks`, in `core/art98/anim/scene.py` | The cache belongs to the render, and `Scene` owns the render (see "The line mask cache"). |

Three new modules and no new package. Tests are listed under "Tests".

Why not put stage 2 in the class module: R2.4 asks for a pure module, and a separate file keeps
`base/` free of guest imports, so a test can build a picture with no guest at all.

Why not keep `BigText` in `recipes/helpers/`: R2.2. A helper is not a public name and sits outside
the docs test.

## Data passed between stages

Stage 1 returns one `LineMask` per line. It is a frozen dataclass in `base/bigtext_image.py`,
so stage 2 can be tested with hand-made masks.

```python
@dataclass(frozen=True)
class LineMask:
    height: int             # Windows' line height at 96 dpi, in 1x pixels (GetTextExtentPoint32A cy)
    rows: tuple[bytes, ...] # `height` rows; one byte per pixel: 1 = ink, 0 = not ink

    @property
    def width(self) -> int: ...       # 1x advance width: len(rows[0]); 0 for no rows
    @property
    def ink_start(self) -> int: ...   # the leftmost ink column, or 0 when there is no ink
    @property
    def ink_width(self) -> int: ...   # rightmost ink column - leftmost + 1; 0 when there is no ink
```

Rules:

- The mask is always `height` rows. The bitmap is exactly `cx` by `cy`, and `TextOutA` at (0, 0)
  holds the whole line, so no row is cropped and no padding is added (measured, requirements 12.2).
  Stage 2 keeps every row, so line spacing is `height * font_scale` regardless of where the ink sits.
- `ink_width` is the extent that centring uses (R3.4). The advance width (`width`) is stored only
  so stage 2 can cut the mask to its ink columns.
- A line with no ink (spaces only, or the empty line) has `ink_width` 0 and draws nothing. It
  still has `height` rows, so it still takes a line height (R4.4).

All lines of one `text` use one font, so they share `height`. `make_bmp` raises a plain
`ValueError` when two lines disagree, because that is an art98 bug and not a user error (errors
rule in AGENTS.md).

### The line mask cache (R3.5)

- **Where:** `Scene._line_masks: dict`, set to `{}` in `Scene.__init__` and again at the start of
  `Scene.run`. `run` clears it in a `finally`, so it is empty when the render ends or fails.
- **Keys:** `("logfont",)` maps to the 60-byte LOGFONT read from `SPI_GETNONCLIENTMETRICS`, so the
  metrics are read once per render. `(text, font_size, bold)` maps to a `LineMask`.
- **Why these keys:** the prepared image is the same for the whole render, and stage 1 does not
  depend on the screen depth, so depth is not a key.
- **No disk cache** in version 1 (R3.5).

`BigText` reads the cache through `scene._line_masks`. Another package already sets a private scene
attribute this way (`setstate.py` sets `scene._wallpaper`), so this follows an existing pattern.

## Stage 1: the line masks come from Windows

### Font table (R3.2)

```python
FONT_HEIGHTS = {8: -11, 10: -13, 12: -16, 14: -19, 18: -24, 24: -32}  # font_size pt -> lfHeight
```

The table is the measured mapping from requirements section 12.1. Other heights make GDI scale the
font or substitute one, so they are never used.

### Public function

```python
def line_mask(guest, cache: dict, text: str, font_size: int, bold: bool) -> LineMask:
    """The 1x mask of one line: from `cache` when the same line was read in this render, else read."""
```

- Returns a `LineMask`. Raises `GuestError` when a call fails (see "Errors"). Raises
  `UsageError` when the line is wider than one agent read can hold (see "Buffer sizes").
- Mutates `cache` (adds the LOGFONT entry and the line entry).

Internal helpers, not exported:

```python
def _logfont(guest, cache: dict) -> bytes: ...
def _read_line(guest, message_logfont: bytes, text: str, font_size: int, bold: bool) -> LineMask: ...
def _check(result, call: str) -> CallResult: ...  # GuestError when the value is 0
```

### The LOGFONT (R3.3, measured: one LOGFONT is enough)

One `SystemParametersInfoA` call with `SPI_GETNONCLIENTMETRICS` (`0x0029`) per render. The buffer
is a 340-byte `#` blob with `cbSize` (its first DWORD) set to 340, so the reply carries the filled
struct back in `buffers[0]`. The message LOGFONT starts at byte 280 (`NCM_MESSAGE_FONT`) and is
`LOGFONT_SIZE` = 60 bytes. The caption LOGFONT is no longer read.

`_read_line` copies the 60 bytes and writes three fields, each an int32 in the copy:

- `LF_HEIGHT` (offset 0) = `FONT_HEIGHTS[font_size]`
- `LF_WIDTH` (offset 4) = 0, so GDI picks the width from the height
- `LF_WEIGHT` (offset 16) = 700 when `bold` is true, else 400

The LOGFONT layout is the `LOGFONTA` one from the Windows SDK: `lfHeight`, `lfWidth`,
`lfEscapement`, `lfOrientation`, then `lfWeight` at offset 16.

Measured (requirements 12.2, P2): the message LOGFONT with `lfWeight = 700` gives the same bits as
the caption LOGFONT at 8, 10, 12, 14, 18 and 24 pt, on the same text. Both faces are MS Sans Serif,
and the extents are identical. So `bold` keeps its meaning (the real Windows bold, not a stroke
Python adds), and one font source serves both weights.

### The GDI sequence, call by call

`dc` is the memory DC, `font` the LOGFONT's font, `bmp` the 1-bit bitmap. Every call is a `CALL` on
the agent's `gdi32` or `user32` proxy.

1. `user32.SystemParametersInfoA(0x0029, 0, #340-byte blob, 0)`, cached per render (see above).
2. `gdi32.CreateCompatibleDC(0)` gives `dc`. A value of 0 is a failure.
3. `gdi32.CreateFontIndirectA(#60-byte LOGFONT with the three fields set)` gives `font`. 0 is a failure.
4. `gdi32.SelectObject(dc, font)` gives `old_font`.
5. `gdi32.GetTextExtentPoint32A(dc, probe, n, &8)`. `probe` is `text`, or `"M"` for an empty line,
   which gives the line height. The reply's SIZE gives `cx` (the bitmap width) and `cy` (the line
   height). The size is read from `buffers[0]`, unpacked as `<ii`.
6. `gdi32.CreateBitmap(cx, cy, 1, 1, 0)` gives `bmp`. 0 is a failure.
7. `gdi32.SelectObject(dc, bmp)` gives `old_bmp`.
8. `gdi32.PatBlt(dc, 0, 0, cx, cy, WHITENESS)`. Every pixel becomes 1 (white).
9. `gdi32.TextOutA(dc, 0, 0, text, n)`, only when `text` is not empty. The line is drawn at (0, 0)
   in its own `cx` by `cy` bitmap, which holds the whole line (measured, requirements 12.2, P3).
10. `gdi32.SelectObject(dc, old_bmp)`. The bitmap must be out of every DC before `GetDIBits`.
11. `gdi32.GetDIBits(dc, bmp, 0, cy, &(cy * row_bytes), #48-byte BITMAPINFO, DIB_RGB_COLORS)`, one
    call per line (see "Buffer sizes").
12. Cleanup, in `finally` (see "Cleanup").

Round trips per line: about 10 calls for steps 2 to 11, plus about 4 cleanup calls. The metrics
read happens once per render, on the first line. The measured cost of one `TextOutA`-based string
is about 0.08 s (requirements section 12).

The BITMAPINFO is a 40-byte BITMAPINFOHEADER and room for two RGBQUADs, so 48 bytes in all:
`biWidth = cx`, `biHeight = -cy` (negative gives top-down rows), `biPlanes = 1`,
`biBitCount = 1`, `biCompression = BI_RGB`, the rest zero. GDI writes the two palette entries into
the buffer, so the blob must be 48 bytes. A 40-byte blob would let GDI write past it.

### Bits to pixels

A text pixel is ink. In a monochrome bitmap the black text pixel is a 0 bit, so ink is 0. Each
row of `GetDIBits` output is `row_bytes = (cx + 31) // 32 * 4` bytes, with bit 7 of a byte as the
leftmost pixel. `LineMask.rows` is built one byte per pixel:

```python
row_bytes = (cx + 31) // 32 * 4
for each row r and column x:
    ink = 1 if bit x of row r is 0 else 0     # a black text pixel is bit 0
```

Polarity is confirmed by the VM line mask test, which must match a screendump exactly (see "Tests").

### Buffer sizes against the 8192-byte limit

`guest/call_proxy/agent.c` defines `MAX_BLOB` as 8192 bytes. The `&N` out buffer of one
`GetDIBits` is `cy * row_bytes` bytes, so one call reads a whole line when that product is at most
8192. The reply carries the bytes as hex, so one full read is a reply line of up to 16,384
characters. The host reads reply lines without a cap (`bridge.py`).

Largest width one call can read, by `font_size` (the widest `cx` with `cy * row_bytes <= 8192`):

| `font_size` (pt) | `cy` | Widest `cx` in one read |
| --- | --- | --- |
| 8 | 13 | 5024 |
| 10 | 16 | 4096 |
| 12 | 20 | 3264 |
| 14 | 24 | 2720 |
| 18 | 29 | 2240 |
| 24 | 37 | 1760 |

No chunking. The work-area check (R6.3) bounds the picture: the largest work area is 1280 pixels
wide (`DISPLAY_SIZES` in `win32.py`), so the ink of any line is at most 1280 - 8 - 24 = 1248 pixels
at `font_scale` 1. The bitmap is the advance width, a few pixels wider than the ink (measured:
205 advance, 203 ink at 8 pt). A 24 pt line of 1248 pixels is 37 * 160 = 5,920 bytes, well under
8,192. So the chunked read is dropped (requirements 13, item 2).

A line whose `cy * row_bytes` is still over 8192 is refused before `GetDIBits`. The work-area check
refuses such a window first, so this refusal is a safety net (see "Every UsageError").

The metrics buffer is 340 bytes, and the BITMAPINFO is 48 bytes. Both are far below the limit.

### Cleanup on failure

The handles are tracked as they are created. In `finally`:

1. If `bmp` was selected, `SelectObject(dc, old_bmp)`.
2. If `font` was selected, `SelectObject(dc, old_font)`.
3. `DeleteObject(bmp)` if created, `DeleteObject(font)` if created, `DeleteDC(dc)` if created.

Each cleanup call's `CallResult` is ignored. A `BridgeError` raised by a cleanup call is
suppressed, so the first error is the one shown. A handle left behind by a failed cleanup dies
with the revert that the next render does anyway.

### Stage 1 test for polarity

A black ink pixel is bit 0 in a monochrome bitmap. If the VM test shows a mask inverted, only the
polarity line changes. Nothing else in the design depends on it.

## Stage 2: Python makes the picture

Pure function in `base/bigtext_image.py`:

```python
PADDING = 12                                # output pixels on each side; not scaled (R4.3)
GREY = (192, 192, 192)                      # palette entry 0: the window's grey, at every depth (R5.2)
INK = (0, 0, 0)                             # palette entry 1 (R5.3)

def make_bmp(masks: Sequence[LineMask], scale: int) -> tuple[bytes, tuple[int, int]]:
    """The BMP bytes and its (width, height) in output pixels. No guest, no file access."""
```

`make_bmp` returns the size it wrote, so `image_size` (R2.6) needs no second read. `scale` is
already checked as an int of 1 or more by the class. There is no depth input.

### Steps

1. `H = masks[0].height`. Check every line has the same height, else `ValueError`.
2. Let `n = len(masks)`, `s = scale`, and `ink_widths[k] = masks[k].ink_width` (1x pixels).
3. Widest ink, output: `W = max(ink_widths) * s` (output pixels). Let it be 0 when no line has ink.
4. Output size: `out_w = W + 2*PADDING`, `out_h = n*H*s + 2*PADDING`.
5. Every output pixel starts as palette entry 0 (grey): every bit is 0.
6. For each line `k` (top to bottom):
   - Output ink start: `left_k = PADDING + (W - ink_widths[k]*s) // 2`. This is the odd-pixel rule:
     floor division leaves the extra pixel of an odd difference on the right (R4.5). At scale 6,
     each difference is a multiple of 6, so it is always even.
   - Line top: `top_k = PADDING + k*H*s`.
   - For each mask row `r` in `0..H-1`, and each ink column `j` in `0..ink_widths[k]-1`, where the mask
     pixel is `masks[k].rows[r][masks[k].ink_start + j] == 1`: set to 1 (ink) the block of `s` by
     `s` output pixels at `x = left_k + j*s`, `y = top_k + r*s`.
7. Write the BMP (below).

Nearest-neighbour only: each mask pixel is a whole `s` by `s` block, with no filter (R4.2).

Empty lines (`ink_k` 0) do step 6 with no blocks. They still advance `top_k` (R4.4). A trailing
line break gives an empty last line, which takes its height the same way.

### BMP layout (R4.1, measured: one 1-bit BMP blends at every depth)

1-bit, uncompressed (`BI_RGB`), bottom-up, rows padded to 4 bytes, 40-byte info header, a two-entry
palette at offset 54, pixel data at offset 62. Palette entry 0 is the grey (192, 192, 192) and
entry 1 is ink (0, 0, 0). A set bit (1) is ink, so the bit order matches the palette order measured
on the real image (requirements 12.2, P1).

| Offset | Size | Field | Value |
| --- | --- | --- | --- |
| 0 | 2 | signature | `BM` |
| 2 | 4 | file size | `62 + stride*out_h` |
| 6 | 4 | reserved | 0 |
| 10 | 4 | pixel data offset | 62 |
| 14 | 4 | info header size | 40 |
| 18 | 4 | width | `out_w` (int32) |
| 22 | 4 | height | `+out_h` (int32, positive: bottom-up) |
| 26 | 2 | planes | 1 |
| 28 | 2 | bits per pixel | 1 |
| 30 | 4 | compression | 0 (`BI_RGB`) |
| 34 | 4 | image size | `stride*out_h` |
| 38 | 4 | x pixels per metre | 0 |
| 42 | 4 | y pixels per metre | 0 |
| 46 | 4 | colours used | 2 |
| 50 | 4 | important colours | 2 |
| 54 | 4 | palette entry 0 (B, G, R, 0) | 192, 192, 192, 0 |
| 58 | 4 | palette entry 1 (B, G, R, 0) | 0, 0, 0, 0 |

- `stride = ((out_w + 31) // 32) * 4`. Each row holds `out_w` bits, then zero padding bits to the
  stride. Column `x` is bit `7 - (x % 8)` of byte `x // 8`.
- Rows are written bottom-up: the last output row first.
- In Python: `struct.pack("<2sIHHI", b"BM", size, 0, 0, 62)` gives the first 14 bytes;
  `struct.pack("<IiiHHIIiiII", 40, out_w, out_h, 1, 1, 0, stride*out_h, 0, 0, 2, 2)` gives the next
  40; the palette is the 8 bytes `bytes((192, 192, 192, 0, 0, 0, 0, 0))`.

Check: a 61 by 41 test gives 390 bytes (62 + 8 * 41 = 390), the same as measured.

`check_bmp` accepts this (`BMP_DEPTHS` includes 1): the header size is 40, the depth is 1, the
compression is 0, and the pixel data is complete. `check_bmp` returns `(width, abs(height))`, which
equals `image_size`.

`setstate.bmp_pixel` decodes only 8 and 24 bits, so `check_state` skips the pixel comparison for a
BigText's BMP, as it does for any 1-bit picture. The blend is checked by the VM test instead.

Stage 2 is deterministic: the same masks and scale give the same bytes (R4.1).

## The BigText class

```python
BMP_NAME = "bigtext.bmp"   # the name of the picture in a capture (R7.1)

class BigText(Picture):
    """Windows' own text at a whole-number scale, in a Picture window."""

    def __init__(
        self,
        text: str,
        *,
        font_size: int = 8,
        font_scale: int = 1,
        bold: bool = False,
        title: str | None = None,
        at: tuple[int, int] | None = None,
    ) -> None: ...

    def attach(self, scene) -> None: ...
```

No `size=` and no `padding=` (R1.2, R6.2).

### `__init__` (no guest, before any window)

Every check runs here, in this order, so a bad argument never reaches the guest (R1.9):

1. `text` is not a `str`: `UsageError` naming the type.
2. Split `text` into lines (see "Line breaks and characters"). A `text` with no character that is
   not a line break raises here.
3. `font_size` not in `FONT_HEIGHTS`: `UsageError` (see "Every UsageError").
4. `font_scale` is a `bool`, not an `int`, or is less than 1: `UsageError`.
5. `bold` is not `True` or `False` (`type(bold) is bool`): `UsageError`.
6. Title: `title` if given, else the first line. An empty result or one that fails
   `guestfiles.title_problem` raises `UsageError`.
7. `super().__init__(title, at=at, size=None)`. `Picture.__init__` then sets `_size` to
   `DEFAULT_SIZE`, which `attach` replaces.

Stored in memory: `self._lines`, `self._font_size`, `self._font_scale`, `self._bold`. `image`,
`_image_data` and `image_size` stay as `Picture` leaves them (None) until attach.

### Line breaks and characters

`split_lines(text: str) -> tuple[str, ...]`, a module-level function in `bigtext.py`, in this order:

1. If `text` has no character other than `\r` and `\n`, it has nothing to show: `UsageError`.
2. `text.replace("\r\n", "\n")`. Then any `\r` left is a bare carriage return: `UsageError`.
3. Any other character that is a control character (`ord(c) < 0x20` or `0x7F`): `UsageError`
   naming it by code point.
4. `guestfiles.not_cp1252(text)` returns characters Windows 1252 can't hold: `UsageError`
   naming them. This also refuses the bytes 0x81, 0x8D, 0x8F, 0x90 and 0x9D (R8.2).
5. `split("\n")`. A trailing break makes an empty last line.

`\n` and `\r\n` split the same way (R1.6, R9).

### Title

- The default is `lines[0]`. If it is empty, the message tells the author to pass `title=`.
- A given `title` that is empty is refused the same way.
- Both go through `guestfiles.title_problem` (a double quote, a control character, a trailing
  backslash, or non-cp1252). `title_problem` accepts an empty string, so the empty check is
  BigText's own (requirements section 13, item 14).
- A title longer than the title bar is allowed. Windows clips it (R1.7).

### `attach(scene)`

Order (R7.3). Nothing opens a window until `super().attach(scene)`, so every refusal here leaves
no window on the guest.

1. For each line, `masks.append(text_mask.line_mask(scene.guest, scene._line_masks, line, self._font_size,
   self._bold))`. Stage 1 runs here. Each `line_mask` call may raise `GuestError` or the
   line-width `UsageError`.
2. `bmp_data, image_size = bigtext_image.make_bmp(masks, self._font_scale)`. Stage 2.
3. `outer = win32.frame_size(scene.guest, *image_size)`: the outer size of a
   `WS_OVERLAPPEDWINDOW` whose client area is the BMP. Then each side is raised to the minimum
   window size: `outer = tuple(map(max, outer, scene.space.metrics.min_track))` (R6.8). No guest
   call: calibrate already read `SM_CXMINTRACK` and `SM_CYMINTRACK`.
4. The work-area check (see "Window size"). A `UsageError` here stops the attach.
5. `self._size = outer`. Then `self.image = Path(BMP_NAME)`, `self._image_data = bmp_data`, and
   `self.image_size = image_size`, all in this one place (R7.3 step 3).
6. `super().attach(scene)`. `Picture.attach` builds the `VIEW.EXE` command from `_size`, `_at`
   and the title, and copies the BMP to the guest with `guestfiles.ensure`.

Step 5 sets the name and the bytes together. `Picture.attach` reads `self.image.name` whenever
`_image_data` is set, so the two must never be set apart.

`source` stays `None`, which is `Win`'s default. `Picture.__init__` sets `source` only when an
image is given, and BigText gives none. So `Scene.add` records no dependency (R7.4).

## Plugging into Picture

- **`Picture.__init__`** is called with no image, the title, and `at`. Its `size` is `None`, so
  `Win._size` is `DEFAULT_SIZE` until attach replaces it.
- **`attach` order against `Scene.add`.** `Scene.add` calls `prop.attach(self)` first, then
  appends the prop to `scene.props`, then records `source` if one is set. So a refusal in
  `BigText.attach` means the prop is never appended and `source` is never read.
- **`get_state`.** `Picture.to_state` writes `open` because `image` is set after attach. The file
  is `bigtext.bmp` under `files/windows/<id>/`, and `_state_base` writes `app: picture` because
  `APPS` finds `Picture` first (`Win._state_base`, `apps.py`). `APPS` does not change (R2.3).
- **Load.** A saved BigText reads back through the `picture` reader, with its BMP checked by
  `check_bmp` and not rebuilt (R7.6). `isinstance(BigText(...), Picture)` is true, and that is
  intended (R7.5).
- **`check_state`.** Compares the title, place and size. It does not compare the BMP's pixels.

## Window size and placement

- The outer size is the picture (the BMP's size) plus the frame that `AdjustWindowRectEx` adds for
  `WS_OVERLAPPEDWINDOW`. `Picture` takes the outer size, and VIEW.EXE opens the window with it
  (`Picture.attach` passes `_size` on the command line). The measured frame is (8, 27) at every
  depth, and a `Picture` opened at outer (200, 150) has a client area of (192, 123) (requirements
  section 12).
- The 12-pixel padding is inside the picture (R4.3), so the client area is the picture. No extra
  margin is added. The brief's "margin" is not a separate term; see "Requirement issues", item 1.

`win32.frame_size(guest, width, height)` calls `AdjustWindowRectEx` once. The call is
`user32.AdjustWindowRectEx(#16-byte rect (0, 0, width, height), WS_OVERLAPPEDWINDOW, 0, 0)`. It
returns the rect in `buffers[0]`, and the outer size is `right - left` by `bottom - top`. A
`0` return raises `GuestError`.

Minimum size (R6.8): after `frame_size`, each side of the outer size is raised to
`scene.space.metrics.min_track` (112 x 27 on the stock image). A narrow picture then sits centred in
a wider client area, on VIEW.EXE's grey brush, which the BMP's grey 192 matches, and `Picture` gets a
size inside the track limits, so it doesn't warn.

Work-area check (R6.3):

```python
left, top, right, bottom = scene.work_area
area_w, area_h = right - left, bottom - top
if outer_w > area_w or outer_h > area_h:
    raise UsageError(
        f"the big text window needs {outer_w}x{outer_h} pixels, but the work area is "
        f"{area_w}x{area_h}: lower font_scale or shorten the text"
    )
```

It runs at attach, after the display mode is set and the desktop is calibrated, and before any
window opens. The window is never clamped (R6.3).

R6.4 and R6.5 hold without new code: `Win.refresh` reads the window back, and `VIEW.EXE` draws the
picture at 1:1 with its standard resizable frame.

`scene.work_area` is the calibrated work area: `scene.space.work_area`. It is the whole screen on
a blank desktop and the screen minus the taskbar on a stock one, as `DesktopSpace` documents.

## Colours (R5)

- The grey is palette entry 0, (192, 192, 192), at every depth. Ink is palette entry 1, black.
  Two colours in all (R5.2, R5.3).
- The picture has no depth input. `make_bmp` and `attach` never read the display depth, so a
  scene at any depth builds the same bytes (R5.4).
- Measured (requirements 12.2, P1): a 1-bit BMP with palette grey 192 blends at 8, 16 and 24 bits.
  At 16 bits the window's brush is 184, and the 192 entry shows as the brush colour, so the border
  blends there too. Black shows as (0, 0, 0) at every depth.
- A VM test checks the blend at 8, 16 and 24 bits (requirements R9).

## Win32 additions (R2.5)

In `core/art98/guest/win32.py`:

```python
SPI_GETNONCLIENTMETRICS = 0x0029
NCM_SIZE = 340            # NONCLIENTMETRICSA's cbSize on Windows 98
NCM_MESSAGE_FONT = 280    # offset of lfMessageFont in NONCLIENTMETRICSA
LOGFONT_SIZE = 60         # sizeof(LOGFONTA)
LF_HEIGHT = 0             # offset of lfHeight, an int32
LF_WIDTH = 4              # offset of lfWidth, an int32
LF_WEIGHT = 16            # offset of lfWeight, an int32
WS_OVERLAPPEDWINDOW = 0x00CF0000
WHITENESS = 0x00FF0062    # PatBlt raster op: fill with white
DIB_RGB_COLORS = 0        # GetDIBits usage

def frame_size(guest, width: int, height: int) -> tuple[int, int]: ...
```

- `frame_size(guest, width, height)` is described under "Window size and placement".
- `BI_RGB` and `BITSPIXEL` already exist, and so does `screen_dc`. No depth helper is added.
  `setstate.display_mode` is unchanged.
- `NCM_MESSAGE_FONT` is the only metrics offset read. The caption offset is not defined.

The name `win32` is the home for these because `test_win32.py` fails on a Win32 name defined
elsewhere. `MAX_BLOB` is not a Win32 name: it is a wire fact, in `protocol.py`.

## Every UsageError

The class of each refusal, where it runs, and its message. `UsageError` is the base, so
`Art98Error` and the CLI's one `error:` line hold.

| Check | Where | Message (exact text, with placeholders) |
| --- | --- | --- |
| `text` not a `str` | `__init__` | `BigText text must be a str, not {type}` |
| `text` has no character but line breaks | `__init__`, `split_lines` | `BigText text has no characters to show: pass at least one line of text` |
| bare `\r` | `__init__`, `split_lines` | `BigText text has a bare carriage return (U+000D): use \n or \r\n for a line break` |
| other control character | `__init__`, `split_lines` | `BigText text has a control character (U+{code:04X}): only printable characters and line breaks are allowed` |
| characters outside Windows-1252 | `__init__`, `split_lines` | `BigText text has {chars!r}, which Windows 1252 can't hold: use printable Windows-1252 characters` |
| `font_size` not in the table | `__init__` | `BigText font_size {font_size!r} is not a size MS Sans Serif has: use one of 8, 10, 12, 14, 18 or 24` |
| `font_scale` a `bool`, a `float`, zero or negative | `__init__` | `BigText font_scale {value!r} must be a whole number from 1: use an int such as 6` |
| `bold` not `True` or `False` | `__init__` | `BigText bold {bold!r} must be True or False` |
| default title empty | `__init__` | `BigText's window title would be the first line of text, which is empty: pass title= to name the window` |
| given `title` empty | `__init__` | `BigText title is empty: pass a title that is not empty` |
| title fails `title_problem` | `__init__` | `BigText title {title!r} can't be a window title: it {problem}. Pass title= to change it` |
| a line wider than one agent read (`cy * row_bytes` over 8192) | `attach`, stage 1 | `BigText line {line!r} is {width} pixels wide at font_size {font_size}, and one read holds at most {limit}: split the text` |
| window bigger than the work area | `attach`, after stage 2 | `the big text window needs {w}x{h} pixels, but the work area is {aw}x{ah}: lower font_scale or shorten the text` |

Notes:

- The title check on the default line and the given title use the same `title_problem` text,
  but the default has its own wording, because the author did not type it.
- `limit` is the widest `cx` in the table under "Buffer sizes" for `font_size`. The work-area
  check refuses a window that large much sooner, so this refusal is a safety net.
- Errors from the guest are `GuestError`, not `UsageError` (next section).

## Errors from the guest (R8.3)

- A stage 1 call that returns 0 (`CreateCompatibleDC`, `CreateFontIndirectA`, `CreateBitmap`,
  `SystemParametersInfoA`, `GetTextExtentPoint32A`, `AdjustWindowRectEx`) raises `GuestError`
  with the call name and the last error, for example `BigText: CreateFontIndirectA returned 0
  (error 87)`. `_check` builds the message.
- `GetDIBits` returning fewer lines than `cy` raises `GuestError` naming the line.
- An agent `ERR` reply raises `BridgeError`. Stage 1 converts it to `GuestError` naming the call,
  except `GuestCrashed` and `BridgeTimeout`, which pass through unchanged, because the caller
  handles them as they are.
- `check_bmp` on the stage 2 output is not called in the render path. A BMP that `make_bmp` writes
  wrong is an art98 bug, so the unit test catches it and nothing converts it to `UsageError`.

## Staleness and captures

Nothing new (R7.7). A change to `text`, `font_size`, `font_scale`, `bold` or `title` in the source
of `setup` or a section method changes that source hash, so the next solo run reports the section
as stale. The BMP bytes in a capture are checked by the state file's sha256. BigText's own library
code is not tracked. The docs say so (see "Docs").

## Tests

No VM for the unit tests. Stand-in guests are used where a guest is needed.

Unit tests (no VM):

- `core/tests/test_bigtext_image.py` (new). Pure stage 2, with hand-made `LineMask`s.
  - Each mask pixel becomes a `scale` by `scale` block of ink bits, with a test of the block
    structure (R4.2).
  - Lines are spaced `height*scale` apart, and the first line starts at `PADDING` (R4.4).
  - Every line is centred by its ink: `left = 12 + (W - w)//2`. A case at scale 7 with an odd
    difference puts the extra pixel on the right (R4.5).
  - The padding is 12 on each side, and the size is `W + 24` by `n*H*scale + 24` (R4.7).
  - The ink is cut to its columns before placing: a mask with empty columns on the left is placed
    from its ink, not from its advance.
  - A line with no ink draws nothing and takes its height. A trailing empty line does too (R4.4).
  - The palette is grey at entry 0 and black at entry 1, and a set bit is ink.
  - The packing: a width that is not a multiple of 32 pads each row to 4 bytes, and column `x` is
    bit `7 - x % 8` of byte `x // 8`.
  - `check_bmp` passes. Its `(width, height)` equals the returned size, and `image_size` equals it
    (R2.6). A 61 by 41 picture is 390 bytes.
  - Same input gives the same bytes.
  - `make_bmp` makes no guest call and no file access. A test passes an object whose attribute
    access fails and patches `builtins.open` to fail.
- `core/tests/test_text_mask.py` (new). Stage 1 against a stand-in guest (`do_<Function>` hooks, as
  `FakeGuest` in `test_anim.py` and `GuestWithFiles` in `test_picture.py` do). Only the measured
  behaviour is taught: the ids and returns of each call.
  - The calls run in the order of "The GDI sequence, call by call".
  - A failing `CreateBitmap` raises `GuestError` naming it, and the cleanup calls (`DeleteDC`,
    `DeleteObject`) still run.
  - A line drawn twice in one render costs one round trip, and a different `font_size` or `bold`
    costs another. A new cache dict is empty (R3.5).
  - The metrics are read once per render, not once per line.
  - LOGFONT fields in the copied 60 bytes: `lfHeight` = `FONT_HEIGHTS[font_size]` at 0, `lfWidth`
    = 0 at 4, `lfWeight` = 700 for bold and 400 for regular at 16 (R3.3).
  - One `GetDIBits` per line, with an out buffer of `cy * row_bytes` bytes.
  - A line whose `cy * row_bytes` is over 8192 raises `UsageError`, before `GetDIBits`.
  - Ink polarity: a 0 bit is ink.
- `core/tests/test_bigtext.py` (new). The class, on a stand-in guest (`GuestWithFiles`).
  - Every refusal in "Every UsageError" raises `UsageError` with its message, and the stand-in
    records no guest call before the raise (R1.9).
  - A `bold` that is not a bool, a `font_scale` that is a `float` (even `6.0`), a bare `\r`, and a
    `text` made only of line breaks (R1.4, R1.5, R1.6, R8.1).
  - Line breaks: `\n` and `\r\n` split the same way, and a trailing break gives an empty last line.
  - The default title is the first line. An empty first line, and an empty given `title`, are
    refused (R1.7).
  - `attach` sets `image` to `bigtext.bmp`, `_image_data` to the BMP bytes, and `image_size` at
    once, and `source` stays `None` (R7.4).
  - `attach` sets `_size` to the BMP plus the frame, and refuses a window larger than the work area
    with the exact message, spawning no window.
  - `APPS` has no `bigtext` key, and `picture` and `notepad` stay as they are (R2.3).
  - `get_state` writes an entry with `app: picture`, `open` named `bigtext.bmp`, whose bytes pass
    `check_bmp`. `load_state` reads it, and the result is a `Picture` (R7.1, R7.6).
  - `Scene.add` records no dependency for a BigText.
  - `Scene.run` leaves `_line_masks` empty after a render, including after an error.
- `core/tests/test_win32.py` (existing). Fails on a Win32 constant defined outside `win32.py`.
  The additions above are in `win32.py`, so it passes.
- `core/tests/test_anim_docs.py` (existing). `BigText` must be in `art98.anim.__all__` and in
  `scene-api.md`.

VM tests (`stage` marker, releasing the VM when they end, in
`core/tests/test_stage_bigtext.py`, new):

- **Font sizes:** each `font_size` gives the line height in R3.2's table (13, 16, 20, 24, 29, 37),
  and the line is the real size, not a scaled one.
- **Line masks:** at `font_scale=1`, the stage 1 mask of each test string matches the same text
  drawn in the same font on a dialog, read from a screendump, exactly (option C matched exactly,
  requirements section 12). This also confirms the ink polarity, and the row placement: the whole
  line sits in its `cy` rows (measured, requirements 12.2, P3).
- **Bold:** `bold=True` matches a dialog's title bar. `bold=False` matches its message area.
- **Scale:** at `font_scale=6` the output is the 1x output with each pixel replaced by a 6 by 6
  block.
- **Width:** the ink extent of a line at 1x equals `ink_width`, not the advance width (R3.4).
- **Window size:** the window opens at the derived outer size, read with `GetWindowRect` (R6.1).
- **Blend:** at 8, 16 and 24 bits, a BigText's grey pixels just outside the picture and inside
  the window equal the window's grey, and its ink pixels are black, all read from a screendump
  (not `GetPixel`, which disagrees at 16 bits, as section 12 records).
- **Too big:** a size above the work area raises `UsageError`, and no window is left on the guest.
- **State round trip:** `get_state` saves a BigText, and it loads as a `picture` with the same title,
  place and size. `check_state` passes.
- **Long title:** a title wider than the title bar is clipped in a screendump, before the docs say
  so (R1.7).
- **Solo section:** a scene with a BigText in a section runs as a solo section, without
  `MissingFile` or a stale error.
- **Timing:** the cost of stage 1 for one line, and of `add` for a BigText, with the host load
  named and `/proc/pressure/cpu` noted (decision 18). The reply to one `GetDIBits` is hex, so its
  cost depends on the serial link, and it is measured here, not assumed.

## Measurements folded in (2026-12-03)

The results are in requirements section 12.2. Their design is in the sections above:

- **P1 (BMP):** one 1-bit BMP, palette grey 192 and ink black, at every depth. See "BMP layout"
  and "Colours".
- **P2 (LOGFONT):** one message LOGFONT, with its weight set to 400 or 700. See "The LOGFONT".
- **P3 (line rows):** the bitmap is `cx` by `cy` and `TextOutA` at (0, 0) holds the whole line.
  Stage 2 keeps every row. See "Data passed between stages" and "The GDI sequence".

## Requirement issues and design decisions

These are places where the requirements leave a choice, or where the code gave a different fact.
Each is a design decision, not an owner question.

1. **The margin.** The brief said the window is "BMP + frame + margin". R6.1 says outer = picture +
   frame, and R4.3 puts the 12-pixel padding inside the picture. The design follows R6.1: no
   second margin. A margin outside the BMP would also change the work-area check.
2. **One `GetDIBits` per line.** R3.1 does not say how rows are read. The widest line one call can
   read is in the table under "Buffer sizes", and the work-area check keeps every allowed line
   under that limit. So no chunking is built. The `UsageError` is a safety net.
3. **Round trips per line.** About 10 calls to draw and read a line, plus about 4 cleanup calls.
   Nothing in the design depends on the cost, but the docs must state it once measured.
4. **The line mask cache is `Scene._line_masks`.** The BigText reads it across packages, as `setstate`
   already writes `scene._wallpaper`. A public attribute would add an API name that the docs test
   would then require.
5. **Ink and advance.** The bitmap is `cx` wide (the advance). The design assumes ink never runs
   past the last column. Section 12 measured 203 px of ink in 205 px of advance. The VM test for
   width catches a line where ink is clipped.
6. **A text of only spaces.** It has no ink, so the window is 24 px wide and 24 px plus one line
   height tall. This is allowed, since the text has characters, and it needs no extra check.
7. **Unverified facts this design uses:**
   - `renderer.py` calls `scene.run(session, video)` once per scene it renders (`renderer.py:97`).
     The line mask cache relies on it. Checked by Claude Code, 2026-12-03.
   - The `scene-api.md` heading "What makes a capture stale" exists (line 369), as R10.3 says.
     Checked by Claude Code.
   - `test_anim_docs.py` execs each `python` block of the listed pages without a VM and asserts it
     defines exactly one `Scene` subclass (`test_a_sample_is_one_whole_scene`). Defining the class
     runs nothing, so the BigText sample is a `python` block holding one whole scene. Checked by
     Claude Code.
   - `guest/picture_viewer/view.c` paints its background with `COLOR_BTNFACE`
     (`wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1)`, line 151). Checked by Claude Code. The design
     still uses only the measured grey.
   - The steering file list and `CHANGELOG.md`. Not needed for this design.
8. **`CONTRIBUTING.md` already names the state apps.** It says "Only `picture` and `notepad` are
   state apps so far" under "Adding a program", so R10.2 needs no change there.

## Docs

Files and sections that change with the code (R10). The tasks phase writes them.

- `docs/scenes/scene-api.md`:
  - A `BigText` section next to `Picture`: the signature, each argument, the font sizes, the
    refusals, the colour note, the work-area rule, the title clipping, the state and `image_size`
    facts (R10.1).
  - The caption-free principle: image effects belong in an image window (R10.1).
  - "What makes a capture stale": one line that BigText's own library code is not tracked (R10.3).
  - No new state app. The States table and the Prop section's `picture` and `notepad` text stay
    (R10.2).
- `docs/glossary.md`: entries for "big text", "stage 1" and "stage 2" (R10.4). No "glyph atlas".
- `docs/design/decisions.md`:
  - Section 1 ("Windows draws everything"), "For new work": the pixel rule. Windows draws every
    pixel of text, and Python may scale Windows' own 1x pixels and place them, but never draws a
    letter (Q1).
  - Section 11 ("A picture viewer of art98's own"): one paragraph on BigText as a Picture built
    from Windows' line masks, and the two-stage model as a note (R10.5).
  - A new section 20, "BigText is a thin layer over `Picture`": Decision 2, and the reason for no
    `bigtext` state app. It records that the BMP is one 1-bit palette image, which blends at every
    depth, so a saved BigText has no depth caveat (P1).

The state-file-hashing spec's 0.3.0 note and `CHANGELOG.md` are not touched by this change.

`docs/status.md` is not edited (AGENTS.md, CONTRIBUTING.md).
