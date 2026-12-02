# Big text window: requirements

Status: revised with the owner's decisions. This is checkpoint 1 of 2. The design waits until
the owner answers open questions A to E (section 9). No design, code or VM work has started.

## 1. Summary

Add a scene object, `BigText`, that shows Windows 98's own text at a whole-number scale in a
window. A scene author writes one line, for example `BigText("art98")`, and gets a window that
holds the words at 6 times the size of Windows' own 8 pt text, sized to fit them.

Windows makes the letters. Python multiplies the pixels, lays out the lines, colours them and
writes a BMP. The BMP goes to `VIEW.EXE`, which shows it in a normal `Picture` window.

## 2. Owner decisions

Each decision keeps the number of the question it answers. Questions 8 and 15 are moot.
Question 16 is still open: its recommended answer is open question E.

| Old Q | Decision |
| --- | --- |
| 1 | **Pixel rule accepted.** Scaling Windows' own 1x pixels in Python is an accepted reading of decision 1. Record it in `decisions.md` in the design phase. The navy band of the `titlebar` style stays. |
| 2 | **Two sizing arguments, one pair per text.** `font_size` is one of MS Sans Serif's bitmap sizes: 8, 10, 12, 14, 18 or 24 pt, default 8. `font_scale` is a whole number from 1 up, default 6. The subtitle has `subtitle_font_size` (default 8) and `subtitle_font_scale` (default 2). Python does the scaling, not GDI. |
| 3 | **Built in.** A `Picture` subclass, exported from `art98.anim`, documented in `scene-api.md`. |
| 4 | **Line breaks are supported** in `text` and in `subtitle`. |
| 5 | **Padding constants.** 12 px of padding, and the `titlebar` band is 3 px x `font_scale` above and below the text. Both are recorded as constants in the design. |
| 6 | **No colour arguments.** The grey comes from a table by depth: (184, 184, 184) at 16 bits, (192, 192, 192) at 8 and 24 bits. A VM test runs at each of the three depths. |
| 7 | **Glyph source is option C**, off-screen GDI. Options A (capture a dialog) and B (a baked atlas) are dropped, and their requirements are removed. |
| 8 | Moot. Nothing is committed. Stage 1 output is never in git. |
| 9 | **Window title defaults to the text.** `title=` overrides it. (Refined by open question B: the default is the first line.) |
| 10 | **No `size=` or `padding=` argument.** The window always sizes itself. |
| 11 | **Too big for the work area is refused** with a `UsageError` that gives the size needed and the work area. |
| 12 | **`VIEW.EXE` keeps its standard resizable frame.** No guest change. A user can resize the window and crop the picture. That is accepted. |
| 13 | **No fixed maximum scale.** The work-area check is the only limit. |
| 14 | **The image goes down the serial line.** The design measures a 4-bit (16-colour) BMP. It is used only if a VM test shows it blends at every depth, as the 24-bit one does. |
| 15 | Moot. With the table in Q6, every depth blends. |
| 17 | **Characters.** All printable Windows-1252 characters are allowed. Any other character is refused by name. |
| 18 | **Reversed.** A captured state stores the inputs, not the BMP, and loading rebuilds the image for the current depth. This is the two-stage model below. |

Option A (capture a dialog) and option B (a baked atlas) are dropped. Option C is the only
glyph source.

## 3. Why

Windows 98 can't show big text in a small window with its own settings:

- Raising the message box font (`SPI_SETNONCLIENTMETRICS`) makes the box and its buttons grow
  with it, so the box no longer fits a small window.
- Raising the caption font changes every title bar on the screen.
- MS Sans Serif is a bitmap font, so it doesn't scale cleanly.

The thumbnail prototype got around this. It cut Windows' own glyphs out of a capture, scaled
them up by whole numbers with nearest-neighbour, and showed the result in a `Picture` window.
This spec turns that into a built-in object. It does not copy the prototype's code. The
prototype's cutting script uses Pillow and runs outside art98.

## 4. Scope

In scope:

- A `BigText` object for scene authors, built on `Picture`.
- Two styles, `titlebar` and `plain`, both in MS Sans Serif.
- Whole-number scales, line breaks, a subtitle and a window title.
- Captured states that hold the inputs, and rebuild the picture at load.
- The guest calls that read Windows' glyphs, the checks on the host and the guest, and the docs.

Out of scope:

- Any font other than MS Sans Serif.
- Non-whole scales. They blur the pixels, so they are refused.
- A bold option for `plain` text (open question D).
- A new guest program. The agent protocol may need no change: stage 1 uses calls the `gdi32`
  proxy already makes (section 7). The design confirms that.
- Audio, other resolutions, and any add-on or plugin system (`docs/design/decisions.md`,
  section 10).

## 5. Terms

- **Glyph**: the picture of one character in a font.
- **Advance width**: how far the pen moves after a character. MS Sans Serif is proportional.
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

- Input: one line of text, `font_size` and the weight (bold for `titlebar`, regular for
  `plain` and the subtitle).
- Process: a 1-bit memory bitmap, MS Sans Serif at the real size for `font_size`, `TextOutA`,
  and `GetDIBits` to read the pixels back. No window opens.
- Output: the 1x mask, and Windows' line height and advance width.

Stage 2, Python makes the picture. On the host, with no guest call and no file access:

- Input: the stage 1 masks, `font_scale`, the style, the padding constants, the screen depth.
- Process: each mask pixel becomes a `font_scale` by `font_scale` block. The lines are laid out,
  coloured by style and depth, and written as a BMP.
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
    style: str = "titlebar",       # "titlebar" or "plain"
    subtitle: str | None = None,   # smaller text under the text, centred; may have line breaks
    subtitle_font_size: int = 8,   # same rules as font_size
    subtitle_font_scale: int = 2,  # same rules as font_scale
    title: str | None = None,      # the window's title bar text
    at: tuple[int, int] | None = None,  # default (100, 100) (open question E)
)
```

R1.3 `font_size` shall be one of MS Sans Serif's bitmap sizes: 8, 10, 12, 14, 18 or 24. Any other
value shall raise `UsageError`, and the message shall list the sizes. `subtitle_font_size` follows
the same rule.

R1.4 `font_scale` and `subtitle_font_scale` shall be `int` values of 1 or more. A `bool`, a
`float` (even `6.0`), zero, or a negative value shall raise `UsageError`. The message shall name
the value and say to use a whole number from 1.

R1.5 `style` shall be `"titlebar"` or `"plain"`. Any other value shall raise `UsageError` that
lists the two choices.

- `titlebar`: the text in bold, white on a navy band, with the subtitle under it on grey.
- `plain`: the text in regular weight, black on grey.

R1.6 `text` shall be a non-empty string. Line breaks split it into lines (R4.4). Every character
other than a line break shall be printable Windows-1252 (R8.2). Any other character shall raise
`UsageError` that names it.

R1.7 `subtitle` follows the same rules as `text`. It is drawn in the message font, black on grey,
centred. It is optional in both styles.

R1.8 `title` defaults to the first line of `text` (open question B). It shall pass
`guestfiles.title_problem`. When the default fails that check (for example, when the first line
contains a double quote), the `UsageError` shall tell the author to pass `title=`.

R1.9 `at` shall work as it does for `Picture`: the top left corner of the outer window. The
default is open question E.

R1.10 Every check that needs no guest shall run when `BigText` is made, before any window opens.
A bad argument shall never leave a window on the guest.

### R2. Where it lives

R2.1 `BigText` shall be a built-in object in `core/art98`, as a subclass of `Picture`. It shall
be exported from `art98.anim` and listed in `__all__`. Its name shall be documented in
`docs/scenes/scene-api.md`, because `test_anim_docs.py` requires every public name there.

R2.2 `BigText` shall not live in `recipes/helpers/`, and it shall not be a plugin. A helper
module would not be a public name and would sit outside the docs test. Decision 10 rules out an
add-on system, and a built-in object is not one.

R2.3 `BigText` shall be a state app named `bigtext` (reversing the earlier rule that it is written
as `picture`). It shall be listed in `APPS` in `core/art98/actions/apps.py` (section 8, R7.3).

R2.4 The image building in stage 2 shall be a pure module: no guest calls, no file access, and
only the standard library. A bad input shall fail on the host with a `UsageError`. The stage 1
guest read is a separate, small module, and it makes only the guest calls it needs.

R2.5 A Win32 constant used by `BigText` shall be defined in `core/art98/guest/win32.py`.
`test_win32.py` fails on one defined elsewhere.

### R3. Stage 1: the glyphs come from Windows

R3.1 Each line of text shall be drawn by Windows, off screen, in MS Sans Serif, in a 1-bit memory
bitmap, with `TextOutA`, and read back with `GetDIBits`. No window shall open for stage 1.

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

R3.3 `titlebar` text is drawn with the bold weight. `plain` text and the subtitle are drawn with
the regular weight. Bold is Windows' own, so Python never adds a stroke.

R3.4 Stage 1 shall return the 1x mask and Windows' line height and advance width for the line.
The advance width is the width Windows reports (`GetTextExtentPoint32A`), and it is checked on
the VM (R9).

R3.5 Stage 1 is a pure function of (line, `font_size`, weight, the prepared image it runs on). A
line drawn twice in one render shall cost one guest round trip. The cache is held for one render
only, keyed on those four inputs, and is emptied when the render ends. There is no disk cache in
version 1. A cache in `work/` is added only if real scenes are measured slow.

R3.6 Stage 1 output is never written to git, and never to a file that is committed.

### R4. Stage 2: Python makes the picture

R4.1 The picture shall be a BMP written by hand, uncompressed (`BI_RGB`), bottom-up, rows padded
to 4 bytes, with a 40-byte header. It shall pass `guestfiles.check_bmp`. The same input shall give
the same bytes. The 4-bit variant is decided by R5.6 (Q14).

R4.2 Scaling shall be whole-number and nearest-neighbour. Each mask pixel becomes a block of
`font_scale` by `font_scale` pixels. No other filter may run. A test checks the block structure.

R4.3 Padding and the band are fixed in output pixels and do not scale with `font_scale`, except
the band itself, which is 3 px x `font_scale` above and below the text (Q5). The design records
the values as constants. The values are a starting point: the owner confirms the look.

R4.4 Lines of one text share one size. Lines are spaced at Windows' line height x `font_scale`
(stage 1 supplies the line height). The subtitle is one line or more, in the same way.

R4.5 Layout per style:

- `titlebar`: the lines are flush left inside the navy band. The band grows to hold every line.
- `plain`: the lines are centred.
- The subtitle is centred in both styles.

R4.6 The default title is the first line of `text` (R1.8, open question B). A title can't hold a
line break.

R4.7 The output picture is sized to hold the padded block and nothing more. The window size is
the picture size plus the frame (R6).

### R5. Colours and depth

R5.1 The picture's background shall show the colour of the window's background, so the border
blends. `VIEW.EXE` paints its client area with `COLOR_BTNFACE` (`guest/picture_viewer/view.c`).

R5.2 The grey comes from a table by depth (Q6, measured in section 12): (184, 184, 184) at 16 bits,
(192, 192, 192) at 8 and 24 bits. No colour argument exists.

R5.3 The navy band comes from a table by depth too, if open question C is accepted. Until then the
navy is the measured value (0, 0, 128). The title bar of the active window is (0, 0, 120) on the
16-bit screen, so the band and the title bar differ. Only the grey has to blend (section 12).

R5.4 `BigText` shall build its picture after the scene's display mode is set, so the picture uses
the depth the scene runs at. A scene sets depth with a state's `display`, which is applied before
`setup`.

R5.5 A depth that the table doesn't cover shall raise `UsageError` that names the depths that work.
The VM test in R9 runs at 8, 16 and 24 bits, and each must blend.

R5.6 The 4-bit BMP (Q14) is used only if a VM test shows it blends at every depth, as the 24-bit
one does. Until then the picture is 24-bit.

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

R6.7 The default position is open question E.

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

R7.4 The `bigtext` window needs its own fields in `state.py`. The reader checks them completely,
before the guest is touched, with the same checks `BigText` uses (one home for the rules).
Unknown fields fail.

R7.5 The inputs are a nested object under a key such as `bigtext`, not at the window's top level.
The top-level `text` field is already Notepad's text file, so a `text` input there would clash.
The design fixes the key name.

R7.6 A `bigtext` entry needs an `at` and a `size`, because the reader requires both for every
window. `size` is derived from the inputs. The reader can't derive it without the guest, so
`apply_state` checks the stored size against the size made at attach. A mismatch raises an error
that says the state is out of date.

R7.7 A `bigtext` entry without a `title` takes the default from its `text` (R1.8). The current
`default_title(file)` hook takes only a file, so the design extends it for `bigtext`.

R7.8 Staleness. A change to `text`, `font_size`, `font_scale`, `style`, `subtitle` or the other
inputs in a scene changes the scene's source, which the capture hashes. The inputs also live in
the capture's state file, and the existing rule covers an edited state file. A change to
`BigText`'s own library code is not tracked, as the docs say for helper code
(`docs/scenes/scene-api.md`, "What makes a capture stale"). The design adds that to the docs list.

R7.9 `BigText` shall work in any section and in a solo `--section` run. The picture is rebuilt from
the scene's arguments or the state's inputs at each run, so no capture is needed to build it.

R7.10 Stage 1 opens no window, so no claim or section boundary check applies to it. Only the
`BigText` window itself is a prop, and the normal prop rules apply to it.

### R8. Errors

R8.1 Every user error has its own message, one line, and says what to do. The `UsageError` cases
are: a bad `font_size` (lists the sizes), a bad `font_scale` or `subtitle_font_scale`, a bad
`style`, a character outside the allowed set (named), a bad default or given title, an image larger
than the work area (gives both sizes), and an unsupported depth (R5.5).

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
  the line height x `font_scale`; the `titlebar` lines are flush left and the `plain` lines are
  centred; the band is 3 px x `font_scale` above and below the text.
- The BMP passes `check_bmp`, and its header matches the picture size.
- The same input gives the same bytes.
- Stage 2 makes no guest call and no file access (checked by a test that gives it neither).
- Stage 1 cache: a line drawn twice makes one guest round trip; a different size or weight makes
  another; the cache is empty at the start of a render.
- Every refusal in R1, R5 and R8 raises `UsageError` with its message.
- The title check and the character check reject the cases they should.
- The `bigtext` state reader accepts a good entry and lists every problem in a bad one.

VM tests (`stage` marker, releasing the VM at the end; see `CONTRIBUTING.md`):

- Font sizes: each `font_size` gives the line height in the table of R3.2, and the glyph is the
  real size, not a scaled one.
- Glyph masks: at `font_scale=1`, the mask of each glyph matches the same text drawn in the same
  font, read back from a screendump. The comparison is exact (option C matched exactly, section 12).
- Scale: at `font_scale=6`, the output is the 1x output with each pixel replaced by a 6 by 6 block.
- Width: the rendered width of a string equals the advance width Windows reports for it at 1x.
- Window size: the window opens at the derived outer size, read with `GetWindowRect` (R6.1).
- Blend: at depths 8, 16 and 24, the pixels just outside the picture and inside the window equal
  the picture's border colour, read from a screendump (section 12 says why, not `GetPixel`).
- Too big: a size above the work area raises `UsageError`, and no window is left on the guest.
- State round trip: `get_state`, then loading the file, gives the same window, and `check_state`
  passes.
- Depth change: a state captured at one depth loads at another, and the border still blends. This
  is the reason for the two-stage model (R7.1).
- Solo section run: a scene with a `BigText` in a section renders as a solo section without
  `MissingFile` or a stale error.
- Serial line: the 4-bit BMP test (R5.6), if the design measures it.

Timing: the cost of each stage and the cost of `add` are measured with the host load named, and
`/proc/pressure/cpu` is noted beside them (`docs/design/decisions.md`, section 18).

### R10. Docs, the state format and the scene-author skill

R10.1 `docs/scenes/scene-api.md` gets a `BigText` section next to `Picture`. It covers the
signature, each argument, the two styles, the font sizes, the refusals, the depth and colour note,
and the size rule.

R10.2 `docs/scenes/scene-api.md` gets the `bigtext` app in the States table and the window field
list. Its "Only `picture` and `notepad`" lines (in `scene-api.md` and `CONTRIBUTING.md`) are
updated to name `bigtext`.

R10.3 `docs/scenes/scene-api.md`, "What makes a capture stale", gets one line: `BigText`'s own library
code is not tracked.

R10.4 `docs/glossary.md` gets "big text", "stage 1" and "stage 2". It does not get "glyph atlas",
because option B is dropped.

R10.5 `docs/design/decisions.md` gets the pixel rule (Q1) and the two-stage model as a new decision
or as a note in section 11. The design phase writes it, after the owner accepts this spec.

R10.6 If an example scene is added to `recipes/scenes/`, it must render. `tools/check_docs.py`
runs on the VM. A GIF goes into `docs/scenes/gallery.md` with its source.

R10.7 The scene-author skill lives outside this repository, so this spec does not change it. The
owner should update the skill with these facts:

- The signature: `BigText(text, *, font_size=8, font_scale=6, style="titlebar", subtitle=None,
  subtitle_font_size=8, subtitle_font_scale=2, title=None, at=None)`.
- `font_size` is one of 8, 10, 12, 14, 18 or 24 (points). `font_scale` is a whole number from 1.
  These are two arguments, not one: the size is Windows' and the scale is Python's.
- `text` and `subtitle` may contain line breaks. Every other character must be printable Windows-1252.
- The title defaults to the first line of `text`. Pass `title=` to change it.
- There is no `size=` or `padding=`. The window size comes from the guest's window frame and the picture.
- A picture that is bigger than the work area is refused, and the error gives both sizes.
- The grey and navy colours depend on the depth (8, 16 or 24 bits). The author doesn't choose them.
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

Each open question has a recommended answer. The owner answers, or accepts the recommendation.

**A. Where the text renders.** The text renders inside a normal `Picture` window, under the window's
own small real title bar. *Recommended:* this. It needs no guest change, and the window is a normal
prop that moves, closes and is captured. The other options were the whole window as the picture
(needs a frameless `VIEW.EXE`, a guest change), the wallpaper (`Backdrop` only sets a colour today),
and drawing into another program's window (breaks decision 1). Question for the owner: in the
`titlebar` style this gives a title bar under a title bar. Does `titlebar` stay a style? *Recommended:*
yes, because Q1 keeps the navy band.

**B. Line layout.** Lines of `text` share one size, spaced at Windows' line height x `font_scale`.
The `titlebar` lines are flush left in the band, and the band grows to hold every line. The `plain`
lines are centred. The subtitle is centred in both styles. The default window title is the first
line of `text`, because a title can't hold a line break. *Recommended:* all of that, and no `align=`
argument.

**C. The navy band.** At 16 bits, a BMP navy (0, 0, 128) shows as (0, 0, 128). The active title bar
just above the band shows (0, 0, 120) (section 12). *Recommended:* a navy table by depth, like the grey,
measured on the VM at 8, 16 and 24 bits. Another option is to keep one navy and accept that it differs
from the title bar.

**D. Style and weight.** Today the style picks the weight: `titlebar` is bold and `plain` is regular.
*Recommended:* keep that, with no `bold=` argument, unless the owner wants bold plain text.

**E. Default position (old Q16).** The default `at` is either `Picture`'s (100, 100) or the centre of
the work area. *Recommended:* (100, 100), the same as `Picture`. A scene can move the window.

## 10. Code facts this spec relies on

Each fact was checked against the file named in this revision. Facts marked "not re-read" come from
an earlier review.

- `Picture` (`core/art98/actions/programs/picture.py`): `DEFAULT_AT` (100, 100) and `DEFAULT_SIZE`
  (320, 240). `__init__` checks the title with `guestfiles.title_problem`, and sets `source` only when
  an `image` is given. `attach` builds the `VIEW.EXE` command from `self._size` and `self._at` before
  it calls `Win.attach`, so `BigText` must set its size before `Picture.attach` runs. `to_state` writes
  `open` only when `image` is not None. `_image_data` is the bytes, and `guestfiles.ensure` copies
  bytes to the guest, so a generated picture can go down the serial line the same way.
- `APPS` (`core/art98/actions/apps.py`): `{"picture": Picture, "notepad": Notepad}`, in that order.
- `Win` (`core/art98/actions/window/win.py`): `source` defaults to None. `from_state(cls, window)`
  calls `cls(window.title, at=..., size=..., **{open_keyword: ..., "_data": ...})`. `to_state` raises
  `UsageError` on the base class. `_state_base` picks the first `APPS` entry the prop is an instance of
  (section 7, R7.3). `attach` checks `_check_min_size` only when `_size` is set, then sets `width` and
  `height`.
- `state.py`: `WindowState` has `id, app, title, at, size, show, open, text, selection`. The window
  reader requires `at` and `size`. A `text` key is a file reference, allowed only for an app whose
  `state_fields` lists `text`. `default_title` is called with the open file, or None, so it can't see
  a `bigtext` input. `DEPTHS` is (8, 16, 24, 32). `id_problem` lives in `state.py`.
- `setstate.py`: `apply_state` sets the display mode first, then calls `prepare_desktop`, then
  `APPS[window.app].from_state(window)` and `scene.add(prop, id=...)` for each window. `check_state`
  compares each window's title, place and size, and the text of a Notepad only.
- `scene.py`: `add` calls `attach`, appends the prop, and calls `_depend` only when
  `prop.source is not None`. `_depend` records the path with `_recorded_path`, and `_resolve_recorded`
  reads it back for a solo run. `get_state` calls `to_state(part_files)` for each top-level window prop.
  `Scene.work_area` is `space.work_area`.
- `guestfiles.py`: `check_bmp` (through `read_bmp_header`) accepts depths 1, 4, 8, 16, 24 and 32, so a
  4-bit BMP passes the check. It refuses JPEG and PNG compression. `not_cp1252` returns the characters
  Windows 1252 can't hold. `title_problem` refuses a double quote, a control character, a trailing
  backslash and non-cp1252 text. `name_problem` and `check_name` check a file name. `ensure` takes bytes
  and copies them in 4 KB chunks with `put_file`.
- `state.py`'s `WINDOW_FIELDS` includes `text` and `selection`. A `bigtext` input needs a nested key.
- `scene-api.md`: the States table lists `"picture"` and `"notepad"` as the apps. Its "What makes a
  capture stale" list has no entry for a generated picture, which is correct: `BigText` has no file.
  Its `BigText` line is added in R10.3.
- `decisions.md`: sections 1 (Windows draws everything), 2 (sync before every frame), 3 (a thin agent),
  and 9 and 10 are read as cited. Section 10 is the scope rule. Sections 11, 15, 18 and 19 are cited by
  `CONTRIBUTING.md` and not re-read here.
- `CONTRIBUTING.md`: "Adding to states" and "Adding a program" describe the state apps.
- `docs/scenes/scene-api.md` (Picture section): `image_size` is the picture's size or None.

## 11. Not verified

These points are not confirmed. Each needs a probe on the VM before the design relies on it.

1. The agent's reply size. Its argument limits were checked by Claude Code in
   `guest/call_proxy/agent.c`: a `bytes` or `Out` argument is at most 8192 bytes (`MAX_BLOB`), a
   request line at most 16384 characters (`MAX_LINE`). The largest reply line was not checked. One
   line of 1-bit mask is well under these limits.
2. `base/space.py` (`DesktopSpace`, `Metrics`, `check_rect`) was not read in this revision.
3. `actions/window/commands.py` (`Close`) was not read in this revision.
4. The nominal `GetSysColor` values at each depth, beyond what section 12 records.
5. The advance width: whether kerning applies. Section 9 measured `GetTextExtentPoint32A`, not kerning.
6. The image's default depth, and whether the revert restores the display mode.
7. The 4-bit BMP's blend at each depth (R5.6). It is not measured.
8. The `icons.py` branch named by the owner is not in this workspace. Its shape is not checked.
9. The steering files (`.kiro/steering/`, and the user steering folder) were not read in this
   revision. The shell was blocked for the whole session, so the folders could not be listed. The
   design-decisions text was read from `docs/design/decisions.md`.
10. `git status`, the branch name and the test suite were not run in this revision. The shell was
    blocked.
11. Timing. Stage 1 and stage 2 costs are not measured in this revision. Section 12 gives the measured
    cost of one stage 1 call and the BMP build time.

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
