# Big text window: requirements

Status: revised with the owner's answers to open questions A to E. This is checkpoint 2 of 2 for
the requirements. The design waits for the owner to accept this document. No design, code or VM
work has started. Section 9 lists the questions still open, all from checking the code.

**Principle.** BigText is for making windows with big text. Image effects (a branded navy band, a
tagline under a title, mixed sizes) are not text. They belong in an image window. That is why the
titlebar style and the subtitle are dropped.

## 1. Summary

Add a scene object, `BigText`, that shows Windows 98's own text at a whole-number scale in a window.
A scene author writes one line, for example `BigText("art98")`, and gets a `Picture` window that
holds the words at 6 times the size of Windows' own 8 pt text, sized to fit them. The text is black
on the window's own grey, under the window's own real title bar.

Windows makes the letters. Python multiplies the pixels, lays out the lines, colours them and
writes a BMP. The BMP goes to `VIEW.EXE`, which shows it in a normal `Picture` window.

## 2. Owner decisions

The owner's answers to A to E come first. The rows for the old question numbers follow, with each
row's current status. A row marked "changed" was amended by a later answer.

| Letter or old Q | Decision |
| --- | --- |
| **A** | **Where the text renders.** Inside a normal `Picture` window (`VIEW.EXE`), under the window's own real title bar. No guest change. |
| **B** | **Line layout.** Lines of `text` are centred in the image. Each line sits Windows' line height x `font_scale` below the one before (Windows' own spacing, scaled). No `align=` argument. The default window title is the first line of `text`, because a title can't hold a line break. `title=` overrides it. |
| **C** | Moot. The navy table by depth went with the titlebar style. The navy measurement stays in section 12, marked as no longer used. |
| **D** | **Weight.** A `bold: bool = False` argument. Windows draws the bold, the real MS Sans Serif bold that the caption font uses. Stage 1's weight input is this flag. Python never makes bold itself. |
| **E** | **Default position.** `at` defaults to `(100, 100)`, the same as `Picture`. |
| Titlebar style | **Dropped.** No `style=` argument. Only the plain look remains: black MS Sans Serif text on the window's own grey (the grey table by depth stays). The navy band, the white ink, the band padding (3 px x `font_scale`) and everything about matching navy are removed. |
| Subtitle | **Dropped**, because the owner called a special second block "oddly brittle". `subtitle`, `subtitle_font_size` and `subtitle_font_scale` are removed everywhere, including the stored state inputs. One window has one `font_size`, one `font_scale` and one `bold` for all its lines. |
| Out of scope | **Several images, or text at several sizes, in one window.** art98 has no tool for that yet. It is a separate feature, not part of BigText. Today the workaround is two BigText windows, or a prepared image in a `Picture`. |
| Q1 (changed) | **Pixel rule accepted.** Scaling Windows' own 1x pixels in Python is an accepted reading of decision 1. Record it in `decisions.md` in the design phase. The navy band part is withdrawn with the titlebar style. |
| Q2 (changed) | **Two sizing arguments.** `font_size` is one of MS Sans Serif's bitmap sizes: 8, 10, 12, 14, 18 or 24 pt, default 8. `font_scale` is a whole number from 1 up, default 6. Python does the scaling, not GDI. The subtitle's sizing is dropped. |
| Q3 | **Built in.** A `Picture` subclass, exported from `art98.anim`, documented in `scene-api.md`. |
| Q4 (changed) | **Line breaks are supported in `text`.** The subtitle is dropped. |
| Q5 (changed) | **Padding.** 12 px of padding on every side, in output pixels, as a constant. The band (3 px x `font_scale`) is removed. |
| Q6 | **No colour arguments.** The grey comes from a table by depth: (184, 184, 184) at 16 bits, (192, 192, 192) at 8 and 24 bits. A VM test runs at each of the three depths. |
| Q7 | **Glyph source is option C**, off-screen GDI. Options A (capture a dialog) and B (a baked atlas) are dropped. |
| Q8 | Moot. Nothing is committed. Stage 1 output is never in git. |
| Q9 (changed) | **Window title defaults to the first line of `text`.** `title=` overrides it (open question B). |
| Q10 | **No `size=` or `padding=` argument.** The window always sizes itself. |
| Q11 | **Too big for the work area is refused** with a `UsageError` that gives the size needed and the work area. |
| Q12 | **`VIEW.EXE` keeps its standard resizable frame.** No guest change. A user can resize the window and crop the picture. That is accepted. |
| Q13 | **No fixed maximum scale.** The work-area check is the only limit. |
| Q14 | **The image goes down the serial line.** The design measures a 4-bit BMP, and uses it only if a VM test shows it blends at every depth, as the 24-bit one does. Section 9, question 5, proposes measuring a 1-bit BMP first. |
| Q15 | Moot. With the table in Q6, every depth blends. |
| Q16 | **Default position** is open question E: `(100, 100)`. |
| Q17 | **Characters.** All printable Windows-1252 characters are allowed. Any other character is refused by name. |
| Q18 | **Reversed.** A captured state stores the inputs, not the BMP, and loading rebuilds the image for the current depth. This is the two-stage model below. |

## 3. Why

Windows 98 can't show big text in a small window with its own settings:

- Raising the message box font (`SPI_SETNONCLIENTMETRICS`) makes the box and its buttons grow
  with it, so the box no longer fits a small window.
- Raising the caption font changes every title bar on the screen.
- MS Sans Serif is a bitmap font, so it doesn't scale cleanly.

The thumbnail prototype got around this. It cut Windows' own glyphs out of a capture, scaled
them up by whole numbers with nearest-neighbour, and showed the result in a `Picture` window.
This spec turns the plain part of that into a built-in object. It does not copy the prototype's
code. The prototype's cutting script uses Pillow and runs outside art98.

## 4. Scope

In scope:

- A `BigText` object for scene authors, built on `Picture`.
- One look: black MS Sans Serif text on the window's grey. Regular or bold, one size and one scale
  for the whole window.
- Whole-number scales, line breaks in `text`, and a window title.
- Captured states that hold the inputs, and rebuild the picture at load.
- The guest calls that read Windows' glyphs, the checks on the host and the guest, and the docs.

Out of scope:

- Any font other than MS Sans Serif.
- Non-whole scales. They blur the pixels, so they are refused.
- The titlebar style and the subtitle. They are dropped (section 2).
- Image effects such as a navy band, a tagline under a title, or mixed sizes. They belong in an
  image window.
- Several images, or text at several sizes, in one window (section 2).
- A new guest program. The agent protocol may need no change: stage 1 uses calls the `gdi32`
  proxy already makes (section 6). The design confirms that.
- Audio, other resolutions, and any add-on or plugin system (`docs/design/decisions.md`,
  section 10).

## 5. Terms

- **Glyph**: the picture of one character in a font.
- **Advance width**: how far the pen moves after a character. MS Sans Serif is proportional.
- **Ink**: the pixels a glyph actually sets. Its width can be less than the advance width (section 12).
- **Line height**: the height Windows reports for one line of the font (`GetTextExtentPoint32A`).
- **Mask**: a picture in one bit per pixel: a text pixel or not. A mask has no colour.
- **Stage 1**: Windows draws one line of text off screen and reads back a mask.
- **Stage 2**: Python turns the masks into a BMP: scaling, layout and colour.
- **Client area**: the part of a window inside its frame. The picture is drawn there.
- **Outer size**: the whole window, frame included. `Picture(size=...)` takes the outer size.
- **Depth**: the bits per pixel of the display. The driver offers 8, 16 and 24 bits in the
  scene sizes (24 only at 640x480). It never offers 32 (section 12).

## 6. The two-stage model

Stage 1, Windows makes the text. In the guest, off screen, one line at a time:

- Input: one line of text, `font_size`, and the weight flag `bold`.
- Process: a 1-bit memory bitmap, MS Sans Serif at the real size for `font_size`, in the weight
  `bold` asks for, `TextOutA`, and `GetDIBits` to read the pixels back. No window opens.
- Output: the 1x mask, Windows' line height, and the horizontal extent that centring uses (R3.4).

Stage 2, Python makes the picture. On the host, with no guest call and no file access:

- Input: the stage 1 masks, `font_scale`, the padding constant, and the screen depth.
- Process: each mask pixel becomes a `font_scale` by `font_scale` block. The lines are laid out
  and centred, coloured by depth, and written as a BMP.
- Output: a BMP, which `VIEW.EXE` shows in a `Picture` window.

Python never rasterises a font. The host has no MS Sans Serif. The font is a file of the user's
own Windows install (SSERIFE.FON), and it stays out of git. A lookalike font would be a different
design. Windows also fakes bold by smearing strokes 1 px, which a font file doesn't contain, so
bold text must be drawn by Windows. A "Large Fonts" guest would use a different font file, so
drawing in the guest always uses the font that guest uses.

Stage 1 is idempotent: the same text, size and weight on the same prepared image give the same
bits. The probes got identical bits at depths 8, 16 and 24 (section 12).

## 7. Requirements

### R1. The scene author's one-liner

R1.1 When a scene creates a `BigText` and adds it, the system shall start `VIEW.EXE` with a
window that shows `text` as Windows' own glyphs, scaled by `font_scale`. The window is a `Picture`
window, so it is a normal prop: it can move, be closed with `Close`, and be captured by
`get_state`.

R1.2 The signature shall be:

```python
BigText(
    text: str,
    *,
    font_size: int = 8,            # 8, 10, 12, 14, 18 or 24 (points)
    font_scale: int = 6,           # whole number from 1
    bold: bool = False,            # Windows' own bold weight (R3.3)
    title: str | None = None,      # the window's title bar text; default: the first line of text
    at: tuple[int, int] | None = None,  # default (100, 100), as Picture
)
```

R1.3 `font_size` shall be one of MS Sans Serif's bitmap sizes: 8, 10, 12, 14, 18 or 24. Any other
value shall raise `UsageError`, and the message shall list the sizes.

R1.4 `font_scale` shall be an `int` of 1 or more. A `bool`, a `float` (even `6.0`), zero, or a
negative value shall raise `UsageError`. The message shall name the value and say to use a whole
number from 1.

R1.5 `bold` shall be `True` or `False`. Any other value, including `1` and `0`, shall raise
`UsageError` that says so.

R1.6 `text` shall be a string with at least one character that is not a line break. Line breaks
split it into lines (R4.4 and section 9, question 1). Every character other than a line break shall
be printable Windows-1252 (R8.2). Any other character shall raise `UsageError` that names it.

R1.7 `title` defaults to the first line of `text` (open question B). The default shall pass
`guestfiles.title_problem`, and it shall not be empty (section 9, question 3). When the default
fails either check, the `UsageError` shall tell the author to pass `title=`. A given `title` is
checked the same way.

R1.8 `at` shall work as it does for `Picture`: the top left corner of the outer window. The default
is `(100, 100)` (open question E).

R1.9 Every check that needs no guest shall run when `BigText` is made, before any window opens. A
bad argument shall never leave a window on the guest.

### R2. Where it lives

R2.1 `BigText` shall be a built-in object in `core/art98`, as a subclass of `Picture`. It shall
be exported from `art98.anim` and listed in `__all__`. Its name shall be documented in
`docs/scenes/scene-api.md`, because `test_anim_docs.py` requires every public name there.

R2.2 `BigText` shall not live in `recipes/helpers/`, and it shall not be a plugin. A helper
module would not be a public name and would sit outside the docs test. Decision 10 rules out an
add-on system, and a built-in object is not one.

R2.3 `BigText` shall be a state app named `bigtext`. It shall be listed in `APPS` in
`core/art98/actions/apps.py` (R7.3).

R2.4 The image building in stage 2 shall be a pure module: no guest calls, no file access, and
only the standard library. A bad input shall fail on the host with a `UsageError`. The stage 1
guest read is a separate, small module, and it makes only the guest calls it needs.

R2.5 A Win32 constant or structure layout used by `BigText` shall be defined in
`core/art98/guest/win32.py`. That includes the `SPI_GETNONCLIENTMETRICS` constant and the offsets
of the LOGFONT fields it reads. `test_win32.py` fails on one defined elsewhere.

### R3. Stage 1: the glyphs come from Windows

R3.1 Each line of text shall be drawn by Windows, off screen, in MS Sans Serif, in a 1-bit memory
bitmap, with `TextOutA`, and read back with `GetDIBits`. No window shall open for stage 1. The
bitmap shall be as tall as the line height, so the rows of the ink keep their place in the line
(section 13, item 8).

R3.2 The font shall be the real size for `font_size`. The design shall make sure the font mapper
gives that size and does not scale it. The measured mapping (section 12.1) is:

| `font_size` (pt) | Height request | Line height (px, 96 dpi) |
| --- | --- | --- |
| 8 | -11 | 13 |
| 10 | -13 | 16 |
| 12 | -16 | 20 |
| 14 | -19 | 24 |
| 18 | -24 | 29 |
| 24 | -32 | 37 |

Other heights make the font mapper scale a size or substitute a font, so they are not used.

R3.3 `bold=True` shall draw the bold weight Windows uses for the caption: the real bold face, not a
stroke that Python adds. `bold=False` shall draw the regular weight that the message font uses. Both
weights come from `SPI_GETNONCLIENTMETRICS`. The LOGFONT each one starts from is open question 4.

R3.4 Stage 1 shall return the 1x mask, Windows' line height, and the horizontal extent used for
centring (open question 2). The advance width that `GetTextExtentPoint32A` reports is not the ink
width: section 12 measured 205 px of advance and 203 px of ink for one regular line. So the advance
width is not the extent the centring or the width test uses.

R3.5 Stage 1 is a pure function of (line, `font_size`, `bold`, the prepared image it runs on). A
line drawn twice in one render shall cost one guest round trip. The cache is held for one render
only, keyed on those four inputs, and is emptied when the render ends. There is no disk cache in
version 1. A cache in `work/` is added only if real scenes are measured slow.

R3.6 Stage 1 output is never written to git, and never to a file that is committed.

### R4. Stage 2: Python makes the picture

R4.1 The picture shall be a BMP written by hand, uncompressed (`BI_RGB`), bottom-up, rows padded
to 4 bytes, with a 40-byte header. It shall pass `guestfiles.check_bmp`. The same input shall give
the same bytes. The BMP's depth is 24 bits until R5.6 decides a smaller one.

R4.2 Scaling shall be whole-number and nearest-neighbour. Each mask pixel becomes a block of
`font_scale` by `font_scale` pixels. No other filter may run. A test checks the block structure.

R4.3 Padding is 12 px on every side, in output pixels, and does not scale with `font_scale` (Q5).
The design records the value as a constant. The owner confirms the look.

R4.4 Lines of one text share one size. Each line takes one line height, and the next line starts
one line height x `font_scale` below the one before (Windows' line height, scaled). A line that is
empty between two others takes its line height and draws nothing.

R4.5 Every line is centred in the text block. Let `W` be the widest line's extent in output
pixels, which is its 1x extent x `font_scale`, and `w` the same for one line. That line starts at
`12 + (W - w) // 2` output pixels from the left edge of the picture. Any odd pixel goes to the right.
At `font_scale` 6 every difference of two scaled extents is even, so no odd pixel appears. At an
odd scale such as 7, a 1 px difference at 1x makes an odd output difference, and the extra pixel
goes right. A test checks this.

R4.6 The default title is the first line of `text` (R1.7, open question B). A title can't hold a
line break.

R4.7 The picture's width is the widest line's output width plus 24 px (12 px on each side). Its
height is the number of lines x line height x `font_scale`, plus 24 px. The window size is the
picture size plus the frame (R6).

### R5. Colours and depth

R5.1 The picture's background shall show the colour of the window's background, so the border
blends. `VIEW.EXE` paints its client area with `COLOR_BTNFACE` (the path of its source is not
verified, section 11).

R5.2 The grey comes from a table by depth (Q6, measured in section 12): (184, 184, 184) at 16 bits,
(192, 192, 192) at 8 and 24 bits. No colour argument exists.

R5.3 The ink is black, (0, 0, 0). With the grey, the picture has two colours. The mask has no
other colour, and nearest-neighbour scaling adds none.

R5.4 `BigText` shall build its picture after the scene's display mode is set, so the picture uses
the depth the scene runs at. A scene sets depth with a state's `display`, which is applied before
`setup`.

R5.5 A depth that the table doesn't cover shall raise `UsageError` that names the depths that work.
The VM test in R9 runs at 8, 16 and 24 bits, and each must blend.

R5.6 A smaller BMP (Q14) is used only if a VM test shows it blends at every depth, as the 24-bit
one does. Until then the picture is 24-bit. The two colours of R5.3 fit in a 1-bit or 4-bit BMP, so
section 9, question 5, proposes which one to test first.

### R6. Window size and placement

R6.1 The outer size is the picture's size plus the window frame. The frame comes from a guest
call made at attach, such as `AdjustWindowRectEx` with the `WS_OVERLAPPEDWINDOW` style, after the
display mode is set. The measured frame is (8, 27) at every depth (section 12). The fixed `(20, 32)`
of the prototype shall not be used.

R6.2 The window size is set by the code, not by the scene author. There is no `size=` or `padding=`
argument (Q10).

R6.3 When the outer size is bigger than the work area (`scene.space.work_area`), `BigText` shall
raise `UsageError` that gives the size needed and the size of the work area (Q11). It shall not
clamp the window, because a clamp would crop the picture. The check runs at attach, when the work
area is known.

R6.4 The outer size shall be the one `VIEW.EXE` is started with. `Win.refresh` reads it back
after the window opens, and the read-back shall equal it.

R6.5 `VIEW.EXE` draws the picture at 1:1 and does not scale it. The window keeps its standard
resizable frame (Q12). A user who makes the window smaller crops the picture. No guest change.

R6.6 There is no fixed maximum scale (Q13). The work-area check (R6.3) is the only limit.

R6.7 The default position is `(100, 100)` (open question E), as for `Picture`.

### R7. Stages, state and sections

R7.1 `add(BigText(...), id="x")` shall work as it does for a `Picture`. `get_state` shall write
the window as the `bigtext` app, with its inputs and no picture file. Loading that state shall
rebuild stage 1 and stage 2 for the current depth, and give back the same title, place and text.
`check_state` shall pass.

R7.2 A `BigText` has no host file. Its `source` stays `None`, so `Scene.add` records nothing for
it (`scene.py` calls `_depend` only when `prop.source` is not None), and a solo `--section` run
never reads a path for it. `BigText` sets no fake host path.

R7.3 `_state_base` picks the app by `isinstance`, in the order of `APPS`. A `BigText` is a
`Picture`, so the lookup would write it as `picture`. The design shall make a `BigText` write
as `bigtext`: either by matching the exact class, or by listing `bigtext` before `picture`. The
exact-class match is the safer choice, and the design decides.

R7.4 The `bigtext` state entry needs its own fields in `state.py`. The reader checks them
completely, before the guest is touched, with the same checks `BigText` uses (one home for the
rules). `bold` must be a JSON `true` or `false`. A number is refused, even `1` or `0`. Unknown fields
fail.

R7.5 The inputs are a nested object under the key `bigtext` in the window's entry, not at the
window's top level. The top-level `text` field is already Notepad's text file, so a `text` input
there would clash. The object holds `text`, `font_size`, `font_scale`, `bold` and `title`. The
design fixes the key order used by `dump_state`.

R7.6 A `bigtext` entry needs an `at` and a `size`, because the reader requires both for every
window. `size` is derived from the inputs. The reader can't derive it without the guest, so
`apply_state` checks the stored size against the size made at attach. A mismatch raises an error
that says the state is out of date.

R7.7 A `bigtext` entry without a `title` takes the default from its `text` (R1.7). The current
`default_title(file)` hook takes only a file, so the design extends it for `bigtext`.

R7.8 Staleness. A change to `text`, `font_size`, `font_scale`, `bold` or `title` in a scene changes
the scene's source, which the capture hashes. The inputs also live in the capture's state file, and
the existing rule covers an edited state file. A change to `BigText`'s own library code is not
tracked, as the docs say for helper code (`docs/scenes/scene-api.md`, "What makes a capture
stale"). The design adds that to the docs list.

R7.9 `BigText` shall work in any section and in a solo `--section` run. The picture is rebuilt from
the scene's arguments or the state's inputs at each run, so no capture is needed to build it.

R7.10 Stage 1 opens no window, so no claim or section boundary check applies to it. Only the
`BigText` window itself is a prop, and the normal prop rules apply to it.

### R8. Errors

R8.1 Every user error has its own message, one line, and says what to do. The `UsageError` cases
are: a bad `font_size` (lists the sizes), a bad `font_scale`, a `bold` that isn't `True` or `False`,
a character outside the allowed set (named), a line break that isn't `\n` or `\r\n` (section 9,
question 1), an empty or unusable default or given title, an image larger than the work area (gives
both sizes), and an unsupported depth (R5.5).

R8.2 Allowed characters are printable Windows-1252. `guestfiles.not_cp1252` finds characters that
Windows 1252 can't hold. A control character other than a line break (for example a tab) is
refused by name. The codec has no mapping for bytes 0x81, 0x8D, 0x8F, 0x90 and 0x9D, so the
characters that would need them are refused as not Windows-1252.

R8.3 A stage 1 read that fails on the guest shall raise `GuestError` that says which read failed.
A bad BMP shall still raise `UsageError` from `check_bmp`.

R8.4 A `bigtext` state entry with a bad input shall raise `StateError` with every problem listed,
before the guest is touched (R7.4).

### R9. Tests and VM checks

Unit tests (no VM, stand-in guests where needed):

- Stage 2 with hand-made masks: each block is `font_scale` by `font_scale`; the lines are spaced at
  the line height x `font_scale`; every line is centred as R4.5 says, including the odd pixel at
  an odd scale; the padding is 12 px on each side.
- The BMP passes `check_bmp`, and its header matches the picture size (R4.7).
- The same input gives the same bytes.
- Stage 2 makes no guest call and no file access (checked by a test that gives it neither).
- Stage 1 cache: a line drawn twice makes one guest round trip; a different size or weight makes
  another; the cache is empty at the start of a render.
- Every refusal in R1, R5 and R8 raises `UsageError` with its message, including a `bold` that is
  not a bool and a `font_scale` that is a `float`.
- The title check and the character check reject the cases they should, including an empty first
  line.
- The `bigtext` state reader accepts a good entry and lists every problem in a bad one, including
  a number where `bold` should be.

VM tests (`stage` marker, releasing the VM at the end; see `CONTRIBUTING.md`):

- Font sizes: each `font_size` gives the line height in the table of R3.2, and the glyph is the
  real size, not a scaled one.
- Glyph masks: at `font_scale=1`, the mask of each glyph matches the same text drawn in the same
  font, read back from a screendump. The comparison is exact (option C matched exactly, section 12).
- Bold: with `bold=True`, the mask matches the same text in a dialog's title bar, and with
  `bold=False` it matches the dialog's message area (section 12 measured both).
- Scale: at `font_scale=6`, the output is the 1x output with each pixel replaced by a 6 by 6 block.
- Width: the ink extent of a line at 1x equals the extent R3.4 returns (section 9, question 2). It
  is not compared with the advance width, which is 2 px wider in the measured case.
- Window size: the window opens at the derived outer size, read with `GetWindowRect` (R6.1).
- Blend: at depths 8, 16 and 24, the pixels just outside the picture and inside the window equal
  the picture's border colour, read from a screendump (section 12 says why, not `GetPixel`). The
  ink black is checked in the same screendump.
- Too big: a size above the work area raises `UsageError`, and no window is left on the guest.
- State round trip: `get_state`, then loading the file, gives the same window, and `check_state`
  passes.
- Depth change: a state captured at one depth loads at another, and the border still blends. This
  is the reason for the two-stage model (R7.1).
- Solo section run: a scene with a `BigText` in a section renders as a solo section without
  `MissingFile` or a stale error.
- Serial line: the smaller BMP test (R5.6), if the design measures it.

Timing: the cost of each stage and the cost of `add` are measured with the host load named, and
`/proc/pressure/cpu` is noted beside them (`docs/design/decisions.md`, section 18).

### R10. Docs, the state format and the scene-author skill

R10.1 `docs/scenes/scene-api.md` gets a `BigText` section next to `Picture`. It covers the
signature, each argument (including `bold`), the font sizes, the refusals, the depth and colour
note, and the size rule. It also says what BigText is for, and that image effects belong in an
image window (the principle at the top of this spec).

R10.2 `docs/scenes/scene-api.md` gets the `bigtext` app in the States table and the window field
list. The Prop section's line that says the state apps "hold `picture` and `notepad`" is updated to
name `bigtext`. `CONTRIBUTING.md` and `docs/scenes/scene-api.md` each get the same change where they
list the state apps. The copy in `CONTRIBUTING.md` was not re-read (section 11).

R10.3 `docs/scenes/scene-api.md`, "What makes a capture stale", gets one line: `BigText`'s own
library code is not tracked.

R10.4 `docs/glossary.md` gets "big text", "stage 1" and "stage 2". It does not get "glyph atlas",
because option B is dropped.

R10.5 `docs/design/decisions.md` gets the pixel rule (Q1), the two-stage model as a new decision
or as a note in section 11, and the principle at the top of this spec. The design phase writes it,
after the owner accepts this spec.

R10.6 If an example scene is added to `recipes/scenes/`, it must render. `tools/check_docs.py`
runs on the VM. A GIF goes into `docs/scenes/gallery.md` with its source.

R10.7 The scene-author skill lives outside this repository, so this spec does not change it. The
owner should update the skill with these facts:

- The signature: `BigText(text, *, font_size=8, font_scale=6, bold=False, title=None, at=None)`.
- `font_size` is one of 8, 10, 12, 14, 18 or 24 (points). `font_scale` is a whole number from 1.
  These are two arguments, not one: the size is Windows' and the scale is Python's.
- `bold` is `True` or `False`. Windows draws the bold, and Python never adds one.
- `text` may contain line breaks. Every other character must be printable Windows-1252.
- The title defaults to the first line of `text`. Pass `title=` to change it.
- There is no `size=` or `padding=`. The window size comes from the guest's window frame and the picture.
- A picture that is bigger than the work area is refused, and the error gives both sizes.
- The text is black on the window's grey. The grey depends on the depth (8, 16 or 24 bits). The
  author doesn't choose it.
- BigText is for windows with big text. For a navy band, a tagline or mixed sizes, use an image window.
- A captured state stores the inputs and rebuilds the picture at each load.

## 8. Rules this spec follows

- Windows draws every pixel of text. Python scales Windows' own 1x pixels and places them. It never
  draws a letter. This is the reading of decision 1 that the owner accepted (Q1).
- The output is the same on every render. Stage 1 is idempotent, the window size comes from the
  guest, and nothing depends on wall-clock timing or on a file left by an earlier render.
- Big files go on the CD, not down the serial line (decision 15). Q14 keeps the picture on the
  serial line. The design measures the picture size and the send time, and reopens the question if a
  large text is too slow.
- No runtime dependency. The picture is built in pure Python.
- No guest change: stage 1 uses the calls the `gdi32` proxy already makes, unless the design finds a
  reason for a new verb (decision 3).
- Git and `work/`: MS Sans Serif is Microsoft's font. Stage 1 output is never committed (R3.6).
- Errors say what to do (AGENTS.md, product rules). A bad input is a `UsageError`, a bad state file
  is a `StateError`.

## 9. Open questions for the owner

The owner's answers A to E are in, so no lettered question is left. The questions below came from
checking the code. Each has a recommended answer, which the owner accepts or changes.

1. **Which characters split lines.** R1.6 says line breaks, but the spec doesn't name them. *Recommended:*
   `\n` and `\r\n` both split lines, and a bare `\r` is refused as a control character (R8.1).

2. **What width centring uses.** Section 12 measured 203 px of ink and 205 px of advance width for one
   regular line. Centring on the advance width can leave the ink off-centre by up to 2 px at 1x, which
   is up to 12 px at `font_scale` 6, depending on where the ink sits in the advance. *Recommended:* stage 1 returns the ink extent (leftmost to rightmost set pixel)
   and centring uses it. The advance width then isn't needed, so R3.4 drops it. The width test (R9) checks
   the ink extent.

3. **Empty lines and empty titles.** A first line that is empty would make the default title `""`. Nothing in
   `Picture` refuses an empty title, and whether Windows matches a window with an empty title is not verified
   (section 11). *Recommended:* refuse an empty default title with the `title=` message (R1.7). Allow an empty
   line in the middle of `text`, and refuse a `text` made only of line breaks (R1.6).

4. **Which LOGFONT bold starts from.** The probe in section 12 matched the bold text to a dialog's title bar
   when stage 1 used the caption LOGFONT (weight 700). It matched the message area when stage 1 used the
   message LOGFONT (weight 400). Setting `lfWeight = 700` on the message LOGFONT has not been tried.
   *Recommended:* stage 1 starts from the caption LOGFONT for `bold=True` and from the message LOGFONT for
   `bold=False`, both read from one `SPI_GETNONCLIENTMETRICS` call. A VM probe decides whether the single
   message LOGFONT with `lfWeight = 700` would do, but no design depends on it.

5. **Which smaller BMP to test first (Q14).** At 1x the mask has one bit per pixel, so the picture has
   two colours (R5.3). A 1-bit BMP needs no more than that. Its size is about 6.6 KB for a 360 x 136 picture,
   against about 147 KB at 24 bits and about 24.5 KB at 4 bits (computed from the BMP headers, not measured).
   *Recommended:* test the 1-bit BMP first, then the 4-bit one, and keep 24-bit if neither blends at every
   depth. This changes Q14's wording from "4-bit" to "a smaller BMP, 1-bit first". The owner decides.

6. **`image_size` for a BigText.** `Picture.image_size` is `None` unless the window was given an image
   (`picture.py`). A BigText has no image file, but it has a picture. *Recommended:* BigText sets
   `image_size` to the size of its generated BMP, so the attribute is true, and `scene-api.md` says so.

7. **A long default title.** Windows clips a title that is wider than the title bar, but the stored title is
   the whole string, and `check_state` compares the whole string. *Recommended:* allow it, and say in
   `scene-api.md` that Windows shows only the part that fits. Confirm the look with a VM screendump before
   the docs say it.

## 10. Code facts this spec relies on

Each fact was checked against the file named in this revision. Facts marked "not re-read" come from
an earlier review, or were not read in this revision.

- `Picture` (`core/art98/actions/programs/picture.py`): `DEFAULT_AT` (100, 100) and `DEFAULT_SIZE`
  (320, 240). `__init__` checks the title with `guestfiles.title_problem`, and sets `source` only when
  an `image` is given. `image_size` is `None` without an image. `attach` builds the `VIEW.EXE` command
  from `self._size` and `self._at`, and it names the BMP with `self.image.name`, before it calls
  `Win.attach`. So `BigText` must set its real size before `Picture.attach` runs, and must supply a
  name for its generated BMP (section 13, items 2 and 3). `to_state` writes `open` only when `image` is not
  None. `_image_data` is the bytes, and `guestfiles.ensure` copies bytes to the guest.
- `APPS` (`core/art98/actions/apps.py`): `{"picture": Picture, "notepad": Notepad}`, in that order.
- `Win` (`core/art98/actions/window/win.py`): `source` defaults to None. `from_state(cls, window)` is a
  classmethod with no guest argument, and it calls `cls(window.title, at=..., size=..., **{open_keyword:
  ..., "_data": ...})`. `to_state` raises `UsageError` on the base class. `_state_base` picks the first
  `APPS` entry the prop is an instance of (section 7, R7.3). `attach` checks `_check_min_size` only when
  `_size` is set, then sets `width` and `height`.
- `state.py` (`core/art98/state.py`): `WindowState` has `id, app, title, at, size, show, open, text,
  selection`. The window reader requires `at` and `size`. A `text` key is a file reference, allowed only
  for an app whose `state_fields` lists `text`. `default_title` is called with the open file, or None,
  so it can't see a `bigtext` input. `DEPTHS` is (8, 16, 24, 32). `id_problem` lives in `state.py`.
  `WINDOW_FIELDS` and `_ORDER["window"]` list the window keys, so `bigtext` goes in both. The module
  docstring lists the app names as `"picture" | "notepad"`.
- `setstate.py` (`core/art98/anim/setstate.py`): `apply_state` sets the display mode first, then calls
  `prepare_desktop`, then `APPS[window.app].from_state(window)` and `scene.add(prop, id=...)` for each
  window. `check_state` compares each window's title, place and size, and the text of a window that has
  a `text` file (Notepad). It does not compare a `bigtext` input.
- `scene.py`: `add` calls `attach`, appends the prop, and calls `_depend` only when `prop.source is not
  None`. `_depend` records the path with `_recorded_path`, and `_resolve_recorded` reads it back for a
  solo run. `get_state` calls `to_state(part_files)` for each top-level window prop. `Scene.work_area`
  is `space.work_area`.
- `guestfiles.py`: `check_bmp` (through `read_bmp_header`) accepts depths 1, 4, 8, 16, 24 and 32
  (`BMP_DEPTHS`), so a 1-bit or 4-bit BMP passes the check. It refuses JPEG and PNG compression.
  `not_cp1252` returns the characters Windows 1252 can't hold. `title_problem` refuses a double quote, a
  control character, a trailing backslash and non-cp1252 text. `name_problem` and `check_name` check a file
  name. `ensure` takes bytes and copies them with `put_file` (the chunk size is not re-read).
- `win32.py` (`core/art98/guest/win32.py`): no `SPI_GETNONCLIENTMETRICS` constant and no LOGFONT offsets
  exist yet. `COLOR_DESKTOP`, `BITSPIXEL`, `DISPLAY_SIZES` and the frame calls are there. `colourref` and
  `rgb` convert colours.
- `state.py`'s `WINDOW_FIELDS` includes `text` and `selection`. A `bigtext` input needs a nested key (R7.5).
- `scene-api.md`: the States table lists `"picture"` and `"notepad"` as the apps, and the Prop section says
  the state apps "hold `picture` and `notepad`". Its "What makes a capture stale" list has no entry for a
  generated picture, which is correct: `BigText` has no file. Its `BigText` line is added in R10.3.
  The Picture section says `image_size` is the picture's size or None.
- `anim/__init__.py` exports `Picture` and lists it in `__all__`. `actions/programs/__init__.py` exports
  `Picture` among the programs. `BigText` goes in both, and into the docs (R2.1).
- `decisions.md`: sections 1 (Windows draws everything), 2 (sync before every frame), 3 (a thin agent),
  and 9 and 10 are read as cited. Section 10 is the scope rule. Sections 11, 15, 18 and 19 are cited by
  `CONTRIBUTING.md` and not re-read here.
- `CONTRIBUTING.md`: "Adding to states" and "Adding a program" describe the state apps. Not re-read in
  this revision.

## 11. Not verified

These points are not confirmed. Each needs a probe on the VM, or a read of the file, before the design
relies on it.

1. The agent's reply size. Its argument limits were checked by Claude Code in
   `guest/call_proxy/agent.c`: a `bytes` or `Out` argument is at most 8192 bytes (`MAX_BLOB`), a
   request line at most 16384 characters (`MAX_LINE`). The largest reply line was not checked. One
   line of 1-bit mask is well under these limits.
2. `base/space.py` (`DesktopSpace`, `Metrics`, `check_rect`) was not read in this revision.
3. `actions/window/commands.py` (`Close`) was not read in this revision.
4. The nominal `GetSysColor` values at each depth, beyond what section 12 records.
5. Kerning. Section 12 measured `GetTextExtentPoint32A`, not whether kerning applies.
6. The image's default depth, and whether the revert restores the display mode.
7. Whether a 1-bit or 4-bit BMP blends at each depth (R5.6, section 9 question 5). Not measured. For a
   palette BMP on an 8-bit screen, the palette entries may map to system colours differently, which is
   not measured either.
8. The `icons.py` branch named by the owner is not in this workspace. Its shape is not checked.
9. Steering. Only `.kiro/steering/design-decisions.md` was read in this revision, and it loads
   `docs/design/decisions.md`. Listing the steering folders failed (the path is a directory, and the read
   tool can't list it), so no other steering file was read.
10. `git status`, the branch name and the test suite were not run in this revision. This run has no
    shell.
11. Timing. Stage 1 and stage 2 costs are not measured in this revision. Section 12 gives the measured
    cost of one stage 1 call and the BMP build time.
12. `bridge.py`'s `Window.matches`, with an empty title (section 9, question 3). Not read.
13. The source path of `VIEW.EXE` cited in R5.1 (`guest/picture_viewer/view.c`). AGENTS.md names
    `view.exe` in the top-level `guest/` folder, and the path was not checked.
14. The `put_file` chunk size. Not re-read.
15. The exact LOGFONT fields of the caption and message fonts, and whether they differ in anything but
    weight and face (section 9, question 4).
16. How Windows shows leading or trailing spaces in a title, and whether a line with them centres as
    expected.
17. Whether `CONTRIBUTING.md` lists the state apps as "picture and notepad", as R10.2 assumes.
18. `git status` and the test counts for the current branch.

## 12. Measured on the real image (2026-12-02)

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
  `GetTextExtentPoint32A` gave 205x13 and 250x13 (advance width, line height). The regular advance is
  2 px wider than the regular ink, which R3.4 and section 9 question 2 rely on.
- **Window frame.** `AdjustWindowRectEx(WS_OVERLAPPEDWINDOW)` adds (8, 27) at every depth, and a
  `Picture` opened at outer size (200, 150) has a client area of (192, 123). That matches. The
  prototype's (20, 32) left a grey margin of 12 by 5 pixels around the image.
- **Blend.** A screendump of VIEW.EXE's `COLOR_BTNFACE` brush shows 184 at 16 bits and 192 at 8
  and 24 bits. A 24-bit BMP filled with 192 shows as 192 at 16 bits, so it does **not** blend
  there. A BMP filled with 184 blends at 16 and 8 bits but not at 24. So the grey depends on the
  depth (R5.2). At 16 bits `GetPixel` disagrees with the screendump (brush 192, BMP 192 read as
  200). Checks must use the screendump, which is what the video records.
- **End to end.** A sketch built two styles from option C glyphs, a bold white-on-navy "art98" at 6x and a
  regular black one at 7x, plus a 2x subtitle, as a hand-written 24-bit BMP of 360x136 or 360x121 pixels
  (131 to 147 KB). It was shown in a `Picture` at the BMP size plus (8, 27) plus a 12 by 6 margin. At 8, 16
  and 24 bits: every image pixel came out as one colour per BMP colour (0 pixels off), and the margin blended.
  Building the BMP took 0.16 s. `add` took 1.1 to 1.45 s, mostly sending the file. The navy and white results
  of this sketch (at 16 bits white 255 shows as 248 and navy 128 stays 128, unlike the real title bar at
  (0, 0, 120)) are **no longer used**, because the titlebar style is dropped (C is moot). The grey, the blend
  and the 24-bit size stay as measured facts. The sizes and the 0-pixel result are the reason the two-colour
  smaller-BMP question in section 9 exists.

### 12.1 Font sizes and GDI scaling (2026-12-02)

Measured by Claude Code on the prepared image, outside the repo (a probe that drew "art98 Hello" at
heights -11 to -64, regular and bold, off screen with option C). Kiro did not re-run it; the VM tests
in R9 repeat the size table.

- `font_size` maps to a real MS Sans Serif size when the height request is -11, -13, -16, -19, -24
  or -32, for 8, 10, 12, 14, 18 and 24 pt. The line heights are 13, 16, 20, 24, 29 and 37 px at 96 dpi
  (R3.2).
- Other heights give a GDI-scaled size or a substituted font. One request came back at an unexpected
  size.
- For regular text, GDI's own 2x of a real size equals Python's 2x pixel for pixel. For bold text it
  differs. GDI scales the regular glyphs and then smears 1 px, so big bold text is thin. Python scaling
  the 1x bold keeps Windows' bold, magnified.
- GDI-scaled read-backs grow with the square of the scale. Past the agent's 8192-byte buffer they can't
  be read in one call. This is why Python does the scaling (Q2).
- Stage 1 gave identical bits at depths 8, 16 and 24 (section 12, option C).

## 13. Implications of the owner's answers

Each entry says what follows, where it is in the code or docs, and whether it needs a requirement
change, a design note, or nothing. Anything not checked in the code is marked "not verified".

1. **Keep BigText as a `Picture` subclass.** A plain function that returns a `Picture` would give an
   ordinary picture window. Its state would be written as `picture` with a host file, because
   `Win._state_base` picks the app by `isinstance` (`win.py`). That breaks R7 and the "no host file"
   rule. The subclass buys: its own app name (`bigtext`) in `APPS`, its own `from_state` that builds
   from the inputs, the `bigtext` entry in the state file, and a rebuild at each load. A function
   could do the rebuild, but not the capture. *Design note*: match the exact class (R7.3), so a
   `BigText` is never written as `picture`.

2. **Stage 1 can't run in `from_state`.** `Win.from_state(cls, window)` is a classmethod and receives
   no guest (`win.py`). Stage 1 needs the guest, and so do the size and depth checks (R6.3). They run in
   `attach`, which has `scene.guest`. `apply_state` sets the display mode before the windows are built, so
   the depth is known by then (`setstate.py`). *Design note*: `from_state` stores the inputs only.

3. **`Picture.attach` needs two things a `BigText` doesn't have yet.** It reads `self.image.name` to name
   the BMP on the guest (`picture.py`). With no image, `image` is `None` and that line fails, so BigText must
   supply a name (for example `bigtext.bmp`, which must pass `name_problem`). It also reads `self._size`
   before `Win.attach`. `Picture.__init__` sets that to `DEFAULT_SIZE`, so BigText must set the real
   outer size in `attach`, before `super().attach()`. *Design note*.

4. **`Picture.image_size` is `None` for a BigText.** `image_size` is set only when an image is given
   (`picture.py`). Section 9, question 6, proposes the generated size. *Design note* and a docs line.

5. **`state.py` needs a `bigtext` field set.** `WindowState` has no field for the inputs, `WINDOW_FIELDS`
   and `_ORDER["window"]` have no `bigtext` key, and `_Reader.window` only checks `text` against
   `state_fields`. `default_title` gets only a file (R7.7). The module docstring at the top of `state.py`
   lists `"picture" | "notepad"` as the apps. *Requirement*: R7.4 and R7.5 already say this. The docstring is
   a docs line, which is part of R10.

6. **`bold` must reject numbers.** Python treats `True` as an `int`, and `_whole_numbers` excludes `bool`
   only for its own numbers (`state.py`). A `bold` field must check `is True or is False` (R1.5, R7.4).
   *Requirement change*: R7.4 now says so.

7. **The bold source LOGFONT is not in the code.** `win32.py` has no `SPI_GETNONCLIENTMETRICS` constant and
   no LOGFONT offsets. Section 12 measured the caption LOGFONT (weight 700) matching a dialog's title bar,
   and the message LOGFONT (weight 400) matching its message area. Whether `lfWeight = 700` on the message
   LOGFONT gives the same bits is **not verified**: it needs a VM probe. *Design note* and section 9,
   question 4. R2.5 puts the constant and the offsets in `win32.py`.

8. **The mask's rows need a line-height bitmap.** Section 12 measured the ink as 203x11 pixels, and the line
   height as 13. The position of the ink rows inside the 13-row line is **not measured**. If stage 1 draws
   into an 11-row bitmap, the ink could move up or down in each line. *Requirement change*: R3.1 says the
   bitmap is as tall as the line height. The design confirms the row offset on the VM.

9. **Two colours change the BMP-depth question (Q14).** At 1x the mask is 1 bit, and nearest-neighbour
   scaling keeps two colours (R5.3). The byte counts below are computed from BMP header sizes for a
   360 x 136 picture (the size measured in section 12), not measured:

   - 24-bit: 146,880 bytes of pixels, about 147 KB (matches section 12).
   - 4-bit: 180 bytes per row, about 24.5 KB.
   - 1-bit: 48 bytes per row, about 6.6 KB.

   `check_bmp` accepts 1 and 4 bits (`guestfiles.py`, `BMP_DEPTHS`). Whether either blends at every depth
   is **not verified**. The send time is not measured for the smaller sizes, so the saving in
   `add` time is not known. *Requirement change*: R5.6 and section 9, question 5. The old wording said 4-bit
   only, and Q14 is now "a smaller BMP, 1-bit first" if the owner accepts.

10. **The grey table still decides the blend.** The grey values (184 at 16 bits, 192 at 8 and 24 bits) are
    unchanged (R5.2). Section 12 shows a BMP grey must equal the brush value for its depth. The smaller BMP
    adds a palette, and how a palette colour maps to the screen at 8 bits is **not verified** (item 9).
    *Design note*: the blend test (R9) decides, not the arithmetic.

11. **The ink black is checked only in passing.** Section 12's sketch matched every colour in its BMP at
    8, 16 and 24 bits, but black was not reported on its own. *Requirement*: R9's blend test now includes the
    ink, so this is covered by a test, not by an assumption.

12. **Centring with the odd pixel.** At `font_scale` 6, every difference of two scaled widths is even, so
    centring has no odd pixel. At an odd scale a 1 px difference at 1x gives an odd output difference. The
    extra pixel goes right, because the left offset is rounded down (`//`). *Requirement change*: R4.5 now
    gives the formula, and R9 tests it at an odd scale.

13. **Centring by ink or by advance width.** Section 12 measured 203 px of ink and 205 px of advance for
    one regular line. Centring on the advance width can put the ink up to 2 px off-centre at 1x, and up to
    12 px at `font_scale` 6, depending on where the ink sits in the advance. The position is not
    measured. *Requirement change*: R3.4 and R9. Section 9, question 2, recommends the ink.

14. **The width test as first written could not pass.** The old R9 said the rendered width equals the
    advance width. Section 12 shows the ink is 2 px narrower. *Requirement change*: R9 now asks for the ink
    extent, and R3.4 drops the claim that the advance width is the rendered width.

15. **Picture width and height follow the widest line.** The picture is as wide as the widest line at
    the scale, plus 24 px (R4.7). Shorter lines are centred inside it (R4.5). The height is the number of
    lines times the line height times `font_scale`, plus 24 px. *Requirement change*: R4.7 now gives both.

16. **The default title and the first line.** An empty first line gives an empty title. `title_problem`
    accepts an empty string, and `Picture` doesn't check it either. Whether a window with an empty title can be
    found on the guest is **not verified** (`bridge.py` `Window.matches` was not read). *Requirement change*:
    R1.7 refuses an empty default title (section 9, question 3).

17. **A default title longer than the title bar.** Windows shows only the part that fits. The stored title is
    the whole string, and `check_state` compares it whole (`setstate.py`). *Docs note* (section 9, question
    7). The look is **not verified** until a VM screendump shows it.

18. **Characters in the default title.** `title_problem` refuses a double quote, a control character, a
    trailing backslash and non-cp1252 text (`guestfiles.py`). A first line can hit those, so R1.7 already says
    to pass `title=`. Leading and trailing spaces are not verified (section 11, item 16). *Nothing* beyond
    R1.7.

19. **Two windows to check for a title match.** `Picture._look` finds its window by title, class and pid,
    and the pid comes from the spawn (`picture.py`, `win.py`). A title equal to another window's title does
    not pick the wrong one. This follows from the code as read, and the match in `bridge.py` was not read.
    *Nothing*, unless the VM shows a clash.

20. **Docs that name the dropped style or subtitle, or the app list.** The new BigText section in
    `scene-api.md` (R10.1) must not mention the style or the subtitle. The states table, the Prop section's
    "`picture` and `notepad`" line, the capture-stale list (R10.3), `decisions.md` (R10.5), the glossary (R10.4),
    the skill (R10.7), and the `state.py` docstring (item 5) all change. The copy of the app list in
    `CONTRIBUTING.md` was not re-read (section 11, item 17). *Requirement change*: R10.

21. **Tests that the dropped look removes.** The unit tests for the flush-left titlebar lines and the navy band
    (old R9), the style refusal (old R8.1), and the `subtitle_font_scale` refusal are gone from this spec. The
    `titlebar` and `subtitle` branches are not yet in code, so no test file or code needs removing. *Nothing* in
    the repo, *requirement change* already made.

22. **Code facts that no longer apply.** No section 10 fact depends on the style or the subtitle. The only
    change to section 10 is the correction of the `setstate.py` path, the new `win32.py` note, and the
    `image_size` and `name` facts for `Picture` (items 3 and 4). The navy measurement in section 12 is
    marked as no longer used.

23. **What a scene author loses.** The thumbnail look (a navy band, bold white text on it, and a smaller
    subtitle block under it) is gone. The authors who used that look have two options, and neither is the same:

    - Two BigText windows, one per line, placed so they read as one block. Whether the placement reads well
      is **not verified**.
    - A prepared image shown in a `Picture`. That picture is not drawn by Windows. It conflicts with
      decision 1 ("the output is real") unless the author draws it in Windows. *Design note*: the docs say so.

    The owner's stated workaround is the one in the Out of scope row (two BigText windows, or a prepared
    image in a `Picture`). The docs should say that BigText does not make mixed sizes or a band.

24. **The bold choice and the LOGFONT rule in `win32.py`.** `win32.py` holds the Win32 constants (`test_win32.py`
    fails on one defined elsewhere). The `SPI_GETNONCLIENTMETRICS` value and the LOGFONT field offsets go there
    (R2.5). The values are from the Windows SDK and were not checked in this repo. *Design note*.

25. **Nothing in the files read for this revision needs a change for the dropped look.** `Picture`, `Win`,
    `apps.py`, `scene.py`, `setstate.py`, `state.py` (except the docstring, item 5), `win32.py` and
    `guestfiles.py` hold no navy, subtitle or style code. Those files were read in full. A search of the whole
    repo (by Claude Code, 2026-12-03) for `subtitle` and `style=` found only an archived plan
    (`docs/archive/MANIM_MAPPING_PLAN.md`, about video subtitles), so nothing in the code or the live docs
    needs a change for the dropped look.
