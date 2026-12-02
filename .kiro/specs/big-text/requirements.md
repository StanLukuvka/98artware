# Big text window: requirements

Status: draft for owner review. This is checkpoint 1 of 2. The design waits until the owner
answers the open questions in the last section.

## 1. Summary

Add a scene object, `BigText`, that shows Windows 98's own text at a whole-number scale in a
window. A scene author writes one line, for example `BigText("art98", scale=6)`, and gets a
window that holds the words at 6 times their normal size, sized to fit them.

The object reuses `Picture` and `VIEW.EXE`. The only new work is building the image: the
glyphs come from Windows, and Python only scales them and lays them out. Three ways to get the
glyphs are compared in requirement R3. The owner picks one.

## 2. Why

Windows 98 can't show big text in a small window with its own settings:

- Raising the message box font (`SPI_SETNONCLIENTMETRICS`) makes the box and its buttons grow
  with it, so the box no longer fits a small window.
- Raising the caption font changes every title bar on the screen.
- MS Sans Serif is a bitmap font, so it doesn't scale cleanly.

The thumbnail prototype got around this. It cut Windows' own glyphs out of a capture, scaled
them up by whole numbers with nearest-neighbour, and showed the result in a `Picture` window.
This spec turns that into a built-in object. It does not copy the prototype's code. The
prototype's cutting script uses Pillow and runs outside art98.

## 3. Scope

In scope:

- A `BigText` object for scene authors, built on `Picture`.
- Glyph output in one of two styles, `titlebar` and `plain`, in MS Sans Serif.
- Whole-number scales, a subtitle line, and a window title.
- Checks on the host and on the guest, and the docs for the new name.

Out of scope:

- Any font other than MS Sans Serif. Only the two fonts Windows uses for a message box and a
  title bar are in scope.
- Non-whole scales. They blur the pixels, so they are refused.
- Multi-line text, in version 1 (open question 4).
- A new guest program, a new state field, or a change to the agent protocol, unless the
  chosen glyph source (R3, option C) needs one. Option C would need that only if the bridge
  can't carry the pixel buffer.
- Audio, other resolutions, and any add-on or plugin system (`docs/design/decisions.md`,
  section 10).

## 4. Terms

- **Glyph**: the picture of one character in a font.
- **Advance width**: how far the pen moves after a character. MS Sans Serif is proportional, so
  each character has its own advance width. The ink box can be narrower.
- **Mask**: a glyph picture in one bit per pixel: a text pixel or not. A mask doesn't depend on
  colour.
- **Client area**: the part of a window inside its frame. The image is drawn there.
- **Outer size**: the whole window, frame included. `Picture(size=...)` takes the outer size.
- **Depth**: the bits per pixel of the display, 8, 16 or 24 on this driver (24 only at 640x480; section 9).

## 5. Requirements

### R1. The scene author's one-liner

R1.1 When a scene creates a `BigText` and adds it, the system shall start `VIEW.EXE` with a
window that shows `text` as Windows' own glyphs, scaled by `scale`. The window is a `Picture`
window, so it is a normal prop: it can move, be closed with `Close`, and be captured by
`get_state`.

R1.2 The signature shall be:

```python
BigText(
    text: str,
    *,
    scale: int = 6,
    style: str = "titlebar",      # "titlebar" or "plain"
    subtitle: str | None = None,  # a second line under the text, message font, black on grey
    subtitle_scale: int = 2,      # whole-number scale of the subtitle
    title: str | None = None,     # the window's title bar text
    at: tuple[int, int] | None = None,
)
```

R1.3 `scale` and `subtitle_scale` shall be `int` values of 1 or more. A `bool`, a `float` (even
`6.0`), zero, or a negative value shall raise `UsageError`. The message shall name the value
and say to use a whole number from 1.

R1.4 `style` shall be `"titlebar"` or `"plain"`. Any other value shall raise `UsageError` that
lists the two choices.

- `titlebar`: the text in bold, white on a navy band, with the subtitle under it on grey.
- `plain`: the text in regular weight, black on grey.

R1.5 `text` shall be a non-empty string of characters that Windows 1252 can hold and that the
glyph source covers (R3). Any other character shall raise `UsageError` that names the
character, in the same style as `Dialog`'s text check. A line break shall raise `UsageError`
in version 1.

R1.6 `subtitle` shall follow the same character rules as `text`. It is drawn in the message
font, black on grey, at `subtitle_scale`. It is optional in both styles.

R1.7 `title` defaults to `text`. The title shall pass `guestfiles.title_problem`. When the
default title fails that check (for example, when `text` contains a double quote), the
`UsageError` shall tell the author to pass `title=`.

R1.8 `at` shall work as it does for `Picture`: the top left corner of the outer window, with
the same default.

R1.9 Every check that needs no guest shall run when `BigText` is made, before any window
opens. A bad argument shall never leave a window on the guest.

### R2. Where it lives

R2.1 `BigText` shall be a built-in object in `core/art98`, as a subclass of `Picture`. It shall
be exported from `art98.anim` and listed in `__all__`. Its name shall be documented in
`docs/scenes/scene-api.md`, because `test_anim_docs.py` requires every public name there.

R2.2 `BigText` shall not live in `recipes/helpers/`, and it shall not be a plugin. A helper
module would not be a public name, would sit outside the docs test, and would split the
one-line API across two places. Decision 10 rules out an add-on system, and a built-in object
is not one.

R2.3 `BigText` shall not be added to `APPS`. Its state is written as the `picture` app, because
`_state_base` matches a prop to an app with `isinstance`, and a `BigText` is a `Picture`.

R2.4 The image building shall be a pure module: no guest calls, no file access, and no
dependencies outside the standard library. A bad input shall fail on the host with a
`UsageError`. `core/art98/guest/icons.py` on the unmerged branch is the model the owner named.
That file is not in this workspace, so its shape was not checked.

R2.5 A Win32 constant used by `BigText` shall be defined in `core/art98/guest/win32.py`.
`test_win32.py` fails on one defined elsewhere.

### R3. Where the glyphs come from

The text in the output shall come from Windows, never from a font Python draws. Python may
scale Windows' 1x pixels and lay them out. Options A, B and C each meet that rule in a
different way.

R3.1 Every glyph pixel shall come from a Windows 1x render of the style's font: MS Sans Serif
regular for `plain` and the subtitle, MS Sans Serif bold for the `titlebar` text.

R3.2 Layout shall use each character's advance width and the font's line height. The width
of a string at 1x shall equal the width Windows reports for it. That is checked on the VM
(R9).

R3.3 Every glyph mask shall be the same at depths 8, 16 and 24 (the driver has no 32-bit mode, section 9). Glyph masks are two-colour
pictures, so their shape should not depend on depth. A mask made at each depth is checked on
the VM. The colours that go with a mask come from R5, not from the capture.

R3.4 Any option that opens a window shall close it before the next frame call (`play`, `pause`,
`wait`, `wait_until`). `check_tracking` runs after those calls and would raise
`UntrackedWindow` for a window still up. The option shall also leave `len(scene.props)`
and `recorder.total` unchanged between sections, because `Scene._check_between` rejects
code that does either between two `section()` calls.

R3.5 The glyph source is an open choice (open question 7). The three options are compared
below.

| | A: capture at run time | B: baked atlas | C: off-screen GDI |
| --- | --- | --- | --- |
| How the glyphs are made | Draw the text in a `Dialog`, take a QEMU screendump, cut the glyphs out by colour | Read a file made once from one capture on the user's VM | Draw with `TextOut` into a memory DC on the guest, then read the pixels back with `GetDIBits` |
| Window shown on the guest | Yes, for a moment before the first frame | No | No |
| Guest calls per run | One `Dialog`, one screendump, and the answer to close it | None at render time | Font, DC, bitmap, `TextOut` per string, one `GetDIBits` read back per string |
| Cost, measured (section 9) | Screendump 0.003 s, plus opening and closing a `Dialog` | Not measured. Reading a small file | 0.08 s a string, 476 to 612 bytes read back |
| Pixel source | Windows, in the box | Windows, at bake time | Windows, in the memory DC |
| Needs the image's fonts | The box's own font | Its baked font | The font the guest names |
| Committed to git | No | Only if the owner allows it (open question 8) | No |
| Main risk | A window shows on the guest (never in a frame: frames are recorded only by `frame()` and `live()`). A message box wraps long text, and a title bar cuts a long caption with an ellipsis, so the text a box can hold is limited | Licence of the bitmaps, and coverage of only the baked characters | Whether a memory DC draws the screen's glyph shapes (Not verified 5). The read back is small: a 1-bit DIB of one 13 px line of 300 px is 40 bytes a row, about 520 bytes, well inside the agent's 8192-byte buffer limit (`MAX_BLOB` in `guest/call_proxy/agent.c`) |
| Matches the prototype | Yes, the prototype cut by colour from a capture | No | No |

Recommendation: option C. The probe in section 10 drew both fonts off screen and matched
Windows' on-screen glyphs pixel for pixel at depths 8, 16 and 24. Before that probe, the fallback was B, with the atlas built on the
user's own VM on first use and cached in `work/` (open question 8). Do not use A: it is the
only option that shows a window, and the message box and the title bar limit how much text it
can hold. A cuts whole strings, as the prototype did, so it needs no per-glyph split.

### R4. Building the image

R4.1 The image shall be a 24-bit uncompressed BMP (`BI_RGB`), bottom-up, with rows padded to 4
bytes and a 40-byte header. It shall pass `guestfiles.check_bmp`. The same input shall give
the same bytes.

R4.2 Scaling shall be whole-number, nearest-neighbour. Each glyph pixel becomes a block of
`scale` by `scale` pixels. No other filter may run. A test shall check the block structure.

R4.3 Padding around the text and the band height shall be fixed in output pixels and shall not
scale. The values per style are open question 5.

R4.4 The image file name shall be fixed for each style and shall pass `guestfiles.check_name`.
A stable name keeps a state capture stable.

R4.5 An image larger than the work area shall be refused (R6.2).

### R5. Colours and depth

R5.1 The image's background shall show the same colour as the window's background, so the
border blends. `VIEW.EXE` paints its client area with `COLOR_BTNFACE` (`guest/picture_viewer/view.c`).
The image border therefore has to match that colour at each depth.

R5.2 Measured (section 9): neither source below works at every depth. The image's
background grey shall come from a table by depth: (184, 184, 184) at 16 bits, (192, 192, 192)
at 8 and 24 bits. The text below is Kiro's first draft, kept for the record. Two sources of colour were
proposed, and the owner decides (open question 6):

- the nominal system colours, read with `GetSysColor` at attach;
- the colours captured from the 16-bit desktop in the thumbnail prototype (for example navy
  `(0, 0, 120)` and grey `(184, 184, 184)`).

The captured values are what a 16-bit screen shows. `docs/design/decisions.md`, section 18,
records that a 16-bit screen rounds 128 to 120, which accounts for the navy value. On 16-bit
both sources may agree. On 8, 24 or 32 bits they can differ. The prototype's grey was not
checked against `GetSysColor` in this review.

R5.3 `BigText` shall build its image after the scene's display mode is set, so the depth it
uses is the depth the scene runs at. A scene sets depth with a state's `display`, which is
applied before `setup`.

R5.4 A depth at which the border doesn't blend shall be refused, or the owner shall accept it.
Open question 15 covers the choice.

### R6. Window size and placement

R6.1 The client area of the window shall equal the image size. The outer size shall be the
image plus the window frame at the captured metrics. The frame shall come from a guest call
made at attach, such as `AdjustWindowRectEx` with the `WS_OVERLAPPEDWINDOW` style, after the
display mode is set. The fixed `(20, 32)` in the thumbnail prototype shall not be used.

Why: `win32.calibrate` reads `SM_CYCAPTION` and `SM_CYSIZEFRAME`. It does not read the
horizontal frame metric. The `(20, 32)` figure therefore can't be checked against the code.
The derived frame is checked on the VM (R9).

R6.2 When the outer size is bigger than the work area (`scene.space.work_area`), `BigText`
shall raise `UsageError` that gives the size needed and the size of the work area. It shall
not clamp the window. A clamp would cut the image. The check runs at attach, when the work
area is known.

R6.3 `VIEW.EXE` draws the image at 1:1 and does not scale it. A client area smaller than the
image crops the image. `BigText` shall not allow a size that crops it. Because `size` is
derived, no such size can be given. A user resizing the window in the guest is a separate
case (open question 12).

R6.4 The outer size shall be the one `VIEW.EXE` is started with. `Win.refresh` reads it back
after the window opens, and the read-back shall equal it.

### R7. Stage, state and sections

R7.1 `add(BigText(...), id="x")` shall work as it does for a `Picture`. `get_state` shall write
the window as the `picture` app, with its BMP under `<stem>.files/windows/x/`, and loading that
state shall give back the same title, place and image. `check_state` shall pass.

R7.2 A generated image has no host file. `Picture.__init__` sets `self.source` from the image's
path, and `Scene.add` records `prop.source` as a dependency. A later solo `--section` run reads
each recorded path from disk (`_resolve_recorded`). So a `BigText` whose `source` points at a
file that doesn't exist would make every solo run fail with "was moved or deleted". The
`BigText` shall set no fake host path.

R7.3 `Picture.to_state` writes the image only when `self.image` is not None, and `image` is a
host path today. `BigText` therefore needs a way to hand its bytes to `to_state` without a
host file. That can be a small change to `Picture`, or an override in `BigText`. The design
phase picks one.

R7.4 Staleness: a change to `text`, `scale`, `style` or `subtitle` changes the scene's source,
which the capture hashes, and the BMP bytes change the state file's hash. Both are caught. A
change to `BigText`'s own library code is not tracked, as the docs already say for helper
code (`docs/scenes/scene-api.md`, "What makes a capture stale"). The design phase adds
that to the docs list.

R7.5 A capture window (option A or C) shall not be a claim, and it shall not be a prop. It shall
not block `get_state` (`get_state` refuses a capture while a claim is up).

R7.6 `BigText` shall work in any section and in a solo `--section` run. The image is rebuilt
from the scene's arguments at each run, so no capture is needed to build it.

### R8. Errors

R8.1 Every user error has its own message, one line, and says what to do. The `UsageError`
cases are: bad `scale`, `subtitle_scale`, `style`, a character outside the glyph set, a line
break, a bad default title, an image larger than the work area, and an unsupported depth if
open question 15 chooses to refuse.

R8.2 A glyph read that fails on the guest shall raise `GuestError` with a message that says
which read failed. A bad BMP shall still raise `UsageError` from `check_bmp`.

### R9. Tests and VM checks

Unit tests (no VM, stand-in guests where needed):

- The BMP passes `check_bmp`, and its header matches the image size.
- Every scaled glyph is a set of `scale` by `scale` blocks.
- The same input gives the same bytes.
- Every refusal in R1 and R8 raises `UsageError` with its message.
- The title check and the text check reject the cases they should.
- The builder does no guest call and no file access (checked by a test that gives it neither).

VM tests (`stage` marker, releasing the VM at the end; see `CONTRIBUTING.md`):

- Window size: the window opens at the derived outer size. `GetWindowRect` equals the expected
  rect.
- Blend: the pixels just outside the image, inside the window, equal the image's border colour,
  at depths 8, 16 and 24 (the driver has no 32-bit mode, section 9).
- Glyphs at 1x: at `scale=1`, the mask of each glyph matches the mask of the same text drawn by
  `Dialog` in the same font and read from a screendump. The comparison is exact.
- Scale: at `scale=6`, the output is the 1x output with each pixel replaced by a 6 by 6 block.
- Width: the rendered width of a string equals the width Windows reports for it at 1x.
- Too big: a size above the work area raises `UsageError`, and no window is left on the guest
  (`check_tracking` passes).
- State round trip: `get_state`, then loading the file, gives the same window, and `check_state`
  passes.
- Solo section run: a scene with a `BigText` in a section renders as a solo section without
  `MissingFile` or a stale error.

Timing: each option's cost is measured with the host load named, and `/proc/pressure/cpu` is
noted beside it (`docs/design/decisions.md`, section 18).

### R10. Docs and the scene-author skill

R10.1 `docs/scenes/scene-api.md` gets a `BigText` section next to `Picture`. It covers the
signature, each argument, the two styles, the refusals, the depth and colour note, and the
size rule.

R10.2 `docs/scenes/scene-api.md`, "What makes a capture stale", gets a line for `BigText`'s own
code.

R10.3 `docs/glossary.md` gets "big text". It also gets "glyph atlas" if option B is chosen.

R10.4 `docs/design/decisions.md`: a new decision, or a note in section 11, is written in the
design phase, if the owner accepts this design.

R10.5 If an example scene is added to `recipes/scenes/`, it must render. `tools/check_docs.py`
runs on the VM. A GIF goes into `docs/scenes/gallery.md` with its source.

R10.6 `docs/status.md` is not edited in this feature change.

R10.7 The scene-author skill lives outside this repository. This spec does not change it. The
owner should update it with: the one-line signature, the argument rules, the refusals, the
depth and colour note, and the fact that the window size comes from the guest.

## 6. Rules this spec follows

- Windows draws every pixel of text. Python scales Windows' own 1x pixels and places them. It
  never draws a letter. The thumbnail prototype used the same approach, and it is an accepted
  reading of decision 1 only if the owner agrees (open question 1).
- The output is the same on every render. A capture is deterministic, or it is not used
  (decision 2 and the product rule on repeatable frames).
- Big files go on the CD, not down the serial line (decision 15). Open question 14 covers
  a large image.
- No runtime dependency. The image is built in pure Python.
- No guest change, unless option C needs a bridge verb (decision 3). A new verb would mean a
  protocol bump and `make -C guest`.
- Git and `work/`: the glyph bitmaps of MS Sans Serif are not committed without the owner's
  decision (open question 8).

## 7. Code facts this spec relies on

Each fact below was checked by reading the file named.

- `Picture` (`core/art98/actions/programs/picture.py`): `image` is a host path. `source` is
  set from it. Default outer size is 320 by 240 and default `at` is (100, 100). `to_state`
  writes `open` only when `image` is not None. `check_file` is `guestfiles.check_bmp`.
- `VIEW.EXE` (`guest/picture_viewer/view.c`): `WS_OVERLAPPEDWINDOW`, background
  `COLOR_BTNFACE + 1`, the image at 1:1 and centred with `BitBlt`, no scaling, and exit codes
  2, 3 and 4 for bad arguments, a bad image and a failed window.
- `Win` (`core/art98/actions/window/win.py`): `attach` runs `refresh`, sizes the window when
  `size` is given, and reads back. `min_size` is checked only for a given `size`.
  `to_state` raises `UsageError` on the base class. `_state_base` finds the app with
  `isinstance`.
- `Dialog` (`core/art98/actions/programs/dialog.py`): a message box opened through
  `acall(user32, MessageBoxA, ...)`. Its text is checked with `not_cp1252`. Its icon and button
  layout are not used here.
- `guestfiles` (`core/art98/guest/guestfiles.py`): `check_bmp` accepts header sizes 12, 40, 52,
  56, 108 and 124, depths 1, 4, 8, 16, 24 and 32, and refuses JPEG and PNG compression. It also
  refuses a cut-short file. `ensure` copies a file by content hash, with `put_file` in 4 KB
  chunks. `title_problem` refuses a double quote, a control character, a trailing backslash and
  non-cp1252 text.
- `bridge.py` and `protocol.py`: the `gdi32` proxy exists (`self.gdi32`). Arguments can be
  `None`, `bool`, 32-bit `int`, `str` (cp1252, written with `errors="replace"`, so other
  characters become `?`), `bytes` (hex), and `Out(size)` (a zeroed buffer). Buffers come back in
  `CallResult.buffers`. `Dialog._origin` and `win32.client_to_screen` pass packed `bytes`
  and read `buffers[0]`, so a `bytes` argument does come back filled. That is evidence, not a
  reading of the agent's source.
- `win32.py`: `calibrate` reads 8 metrics: `SM_CYCAPTION`, `SM_CYSIZEFRAME`, the minimum and
  maximum track sizes, and the work area. `colourref` and `rgb` convert between COLORREF and
  RGB. `screen_pixel` reads one pixel with `GetPixel`.
- `qemu.py`: `VM.screenshot(path, format)` sends QMP `screendump`. `format="ppm"` is what
  the recorder uses.
- `scene.py`: `add` records `prop.source` through `_depend`. `_check_between` rejects frames
  or props between two sections. `_resolve_recorded` reads a recorded path and refuses a
  missing one with `MissingFile`. `get_state` refuses a capture while a claim is up. `play`,
  `wait` and `wait_until` run `check_tracking`. `pause` does not.
- `recorder.py`: a frame is recorded only in `frame()` and `live()`. Both sync the guest first.
  `Pacer` and `ppm_size` are the only other pieces the capture touches.
- `decisions.md`: section 1 (Windows draws everything), section 2 (sync before every frame),
  section 3 (a thin agent, verbs only when needed), section 4 (`ready` snapshot), section 5
  (QEMU in a container), section 9 (layers), section 10 (base programs only, no plugins),
  section 11 (`Picture` and `VIEW.EXE`), section 15 (big files on the CD), section 18 (16-bit
  rounding, measured on the real image).
- `scene-api.md`: the screen is 800 by 600 by default. The states `display` field takes depth
  8, 16, 24 or 32. The "What makes a capture stale" list is quoted in R7.4.

## 8. Not verified

These points are not confirmed by the code read for this spec. Each needs a probe on the VM
before the design relies on it. Items 4 to 8 and 11 are now settled by the measurements in
section 9.

1. The agent's limits, checked by Claude Code in `guest/call_proxy/agent.c`: a `bytes` or
   `Out` argument is at most 8192 bytes (`MAX_BLOB`) and a request line at most 16384 characters
   (`MAX_LINE`). Not checked: the largest reply line it sends back. A 1-bit read back of one line
   of text is well under these limits, so option C should need no chunking.
2. `base/space.py` (`DesktopSpace`, `Metrics`, `check_rect`) was not read. So the clamping and
   the strict-placement behaviour are taken from `scene-api.md`, not from the code.
3. `actions/window/commands.py` (`Close`) was not read. Whether `remove()` records frames or
   takes the prop out of `self.props` is not confirmed.
4. The stock font objects on Windows 98 (for example `ANSI_VAR_FONT`) and whether either is
   MS Sans Serif at the message box size.
5. Whether GDI `TextOut` on a 1-bit memory DC draws the same glyph shapes as the screen.
6. Whether GDI widths (`GetCharWidth32` or `GetTextExtentPoint32`) give the advances the screen
   uses, and whether any kerning applies.
7. The nominal `GetSysColor` values at each depth, and whether a 24-bit BMP loaded with
   `LoadImage` shows the same colour as the background brush at depth 8.
8. The `(20, 32)` frame figure in the prototype. Its horizontal part is not explained by the
   metrics `calibrate` reads.
9. The image's default depth, and whether the revert restores the display mode.
10. Whether a `BigText` capture's `Dialog` can be closed without a frame call and without
    leaving a window that `check_tracking` finds.
11. Timing. Nothing in this spec is measured. The byte counts are estimates from the figures
    in `decisions.md` (about 100 to 190 KB a second on a quiet host, about 12 KB a second on a
    busy one). For example, a 300 by 120 pixel 24-bit BMP is 108,054 bytes, which is about
    0.6 to 1.1 s to send on a quiet host and about 9 s on a busy one.
12. The unmerged `icons.py` branch is not in this workspace. Its shape is taken from the
    owner's description.
13. The `steering` folders were not listed, and the steering files were not loaded. The design
    decisions were read from `docs/design/decisions.md` directly. The shell was blocked for the
    whole session, so `git status`, the branch name, and the tests were not run.

## 9. Measured on the real image (2026-12-02)

Probes by Claude Code on the prepared image, outside the repo. Host CPU pressure was some avg10
0.00 to 0.03 throughout.

- **Display modes.** The driver offers 640x480 at 4, 8, 16 and 24 bits, 800x600 and 1024x768 at
  8 and 16 bits, and 1280x1024 at 8 bits. So a scene can run at 8, 16 or 24 bits (24 only at
  640x480), never at 32. The 4-bit mode is refused (`DISP_CHANGE_RESTART`).
- **Fonts.** `SPI_GETNONCLIENTMETRICS` gives MS Sans Serif, height -11, weight 400 for the message
  font and weight 700 for the caption font.
- **Option C works.** For each font: `CreateCompatibleDC(0)`, `CreateFontIndirectA` with the
  LOGFONT from the metrics, `CreateBitmap(w, h, 1, 1, 0)`, `PatBlt` WHITENESS, `TextOutA`, then
  `GetDIBits` with a 1-bit top-down BITMAPINFO, after the bitmap is selected out. With
  "art98 - real Windows 98, scripted in Python!", the ink mask matched the same text in a
  `Dialog`'s message area (regular) and title bar (bold) **exactly**, 203x11 and 247x11 pixels,
  at depths 8, 16 and 24. Each string took about 0.08 s and 476 to 612 bytes, one call each.
  `GetTextExtentPoint32A` gave 205x13 and 250x13 (advance width, line height).
- **Window frame.** `AdjustWindowRectEx(WS_OVERLAPPEDWINDOW)` adds (8, 27) at every depth, and a
  `Picture` opened at outer size (200, 150) has a client area of (192, 123). That matches. The
  prototype's (20, 32) left a grey margin of 12 by 5 pixels around the image.
- **Blend.** A screendump of VIEW.EXE's `COLOR_BTNFACE` brush shows 184 at 16 bits and 192 at 8
  and 24 bits. A 24-bit BMP filled with 192 shows as 192 at 16 bits, so it does **not** blend
  there. A BMP filled with 184 blends at 16 and 8 bits but not at 24. So the grey depends on the
  depth (R5.2). At 16 bits `GetPixel` disagrees with the screendump (brush 192, BMP 192 read as
  200). Checks must use the screendump, which is what the video records.
- **End to end.** A sketch built both styles from option C glyphs: "art98" at 6x (bold, white on
  navy) or 7x (regular, black), plus a 2x subtitle, as a hand-written 24-bit BMP of 360x136 or
  360x121 pixels (131 to 147 KB). It was shown in a `Picture` at the BMP size plus (8, 27) plus a
  12 by 6 margin. At 8, 16 and 24 bits: every image pixel came out as one colour per BMP colour
  (0 pixels off), and the margin blended. Building the BMP took 0.16 s. `add` took 1.1 to 1.45 s,
  mostly sending the file. At 16 bits, white 255 shows as 248 and navy 128 stays 128 in the image,
  unlike the real title bar (0, 0, 120). Only the grey has to blend.

## 10. Open questions for the owner

1. **Pixel rule.** The output scales Windows' own 1x pixels, and Python places them. That is a
    reading of decision 1 that the owner should accept, since decision 1 says Python never
    draws a pixel. `Picture` already shows any BMP a scene author makes, so the question is whether art98
    itself should ship an object that composes Windows' glyphs into an image, and, for the
    `titlebar` style, fills a navy band that imitates a title bar. Decision 1 says "If Windows
    can't do it, art98 doesn't fake it." Everything else here depends on this answer.
    *Recommended:* accept it for the glyphs, and say so in the decision record; the owner decides
    whether the `titlebar` band stays.
2. **Signature and name.** Accept the signature in R1.2, with `BigText` as the name and a
   `subtitle_scale` argument. *Recommended:* yes.
3. **Where it lives.** A built-in object, exported from `art98.anim` and documented in
   `scene-api.md`, as R2.1 says. *Recommended:* yes. The alternative is a helper in
   `recipes/helpers/`, which would not be a public name.
4. **Multi-line text.** Refuse a line break in version 1. *Recommended:* yes. Add a line break
   when a real scene needs one.
5. **Padding and band values.** Fixed padding, in output pixels and not scaled, per style. The
   prototype used 12 pixels of padding and a band 3 pixels above and below the text. These
   numbers are a starting point. *Recommended:* the owner confirms the look, and the design
   records the values as constants.
6. **Colours.** No colour arguments. The grey comes from a table by depth, as measured (section
   9): 184 at 16 bits, 192 at 8 and 24 bits. `GetSysColor` alone does not blend at 16 bits.
   *Recommended:* yes, with a VM test at each of the three depths.
7. **Glyph source.** Option C, off-screen GDI, now measured to match Windows' own glyphs exactly
   (section 9). *Recommended:* C. B and A are not needed.
8. **Committing glyph bitmaps.** AGENTS.md keeps anything from the installed Windows 98 out of
   git, and MS Sans Serif is Microsoft's font. *Recommended:* do not commit glyph bitmaps. With
   option C there are none to commit, because the glyphs are drawn on the guest at each run.
9. **Default title.** The title defaults to `text`, with `title=` to override. *Recommended:*
   yes.
10. **No size argument.** The outer size comes from the text and the frame, and there is no
   `size` or `padding` argument. *Recommended:* yes. A padding argument can be added later if a
   scene needs one.
11. **Too big for the work area.** Refuse with a `UsageError` that gives the size needed.
    *Recommended:* yes. Clamping would crop the image.
12. **User resizing.** `VIEW.EXE` keeps the standard resizable frame, so a user can make the
    window smaller and crop the image. *Recommended:* keep the standard frame. A fixed frame
    would need a change to `VIEW.EXE`, which this spec does not plan.
13. **Scale limit.** No fixed maximum. The work-area check is the only limit. *Recommended:*
    yes.
14. **Sending the image.** A generated BMP goes down the serial line, as `Picture` does today,
    unless it is large. Decision 15 puts large files on the CD. *Recommended:* the serial line. Measured (section 9):
    `add` of a 131 to 147 KB image took 1.1 to 1.45 s, on a quiet host.
15. **A depth that doesn't blend.** If the border doesn't match at some depth, refuse that depth
    with a `UsageError`. *Recommended:* yes, rather than show a visible border. Measured: with the table in question 6,
    all three depths blend, so none is refused.
16. **Default position.** `at` defaults to `Picture`'s (100, 100). *Recommended:* yes, for
    consistency. A scene can move the window.
17. **Characters.** Cover the 95 printable ASCII characters first. Add the other Windows 1252
    characters only if the chosen glyph source has them. Refuse the rest by name. *Recommended:*
    yes.
18. **Capture as `picture`.** A `BigText` is written to a state as a plain `picture`, with its
    BMP. No new state field. *Recommended:* yes, so a captured state loads with no change to
    the state reader.
