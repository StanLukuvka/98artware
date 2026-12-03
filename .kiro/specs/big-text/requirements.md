# Big text window: requirements

Status: revised with owner decisions 1 and 2. Decision 1 accepts the seven section 9 questions as
recommended. Decision 2 makes BigText a thin layer over `Picture`. This is checkpoint 2 of 2 for the
requirements. The design waits for the owner to accept this document. No design, code or VM work has
started. Section 9 has no open questions. The checks that remain are design work, listed in section 11.

**Principle.** BigText is for making windows with big text. Image effects (a branded navy band, a
tagline under a title, mixed sizes) are not text. They belong in an image window. That is why the
titlebar style and the subtitle are dropped.

## 1. Summary

Add a scene object, `BigText`, that shows Windows 98's own text at a whole-number scale in a window.
A scene author writes one line, for example `BigText("art98")`, and gets a `Picture` window that
holds the words at 6 times the size of Windows' own 8 pt text, sized to fit them. The text is black
on the window's own grey, under the window's own real title bar.

Windows makes the letters. Python multiplies the pixels, lays out the lines, colours them and
writes a BMP. The BMP goes to `VIEW.EXE`, which shows it in a normal `Picture` window. The saved
state of a BigText is an ordinary `picture` entry. BigText adds no state format.

## 2. Owner decisions

The owner's answers to A to E come first. The rows for the old question numbers follow, with each
row's current status. Decisions 1 and 2 come last. A row marked "changed" was amended by a later answer.

| Letter or old Q | Decision |
| --- | --- |
| **A** | **Where the text renders.** Inside a normal `Picture` window (`VIEW.EXE`), under the window's own real title bar. No guest change. |
| **B** | **Line layout.** Lines of `text` are centred in the image. Each line sits Windows' line height x `font_scale` below the one before (Windows' own spacing, scaled). No `align=` argument. The default window title is the first line of `text`, because a title can't hold a line break. `title=` overrides it. |
| **C** | Moot. The navy table by depth went with the titlebar style. The navy measurement stays in section 12, marked as no longer used. |
| **D** | **Weight.** A `bold: bool = False` argument. Windows draws the bold, the real MS Sans Serif bold that the caption font uses. Stage 1's weight input is this flag. Python never makes bold itself. |
| **E** | **Default position.** `at` defaults to `(100, 100)`, the same as `Picture`. |
| Titlebar style | **Dropped.** No `style=` argument. Only the plain look remains: black MS Sans Serif text on the window's own grey (the grey table by depth stays). The navy band, the white ink, the band padding (3 px x `font_scale`) and everything about matching navy are removed. |
| Subtitle | **Dropped**, because the owner called a special second block "oddly brittle". `subtitle`, `subtitle_font_size` and `subtitle_font_scale` are removed everywhere. One window has one `font_size`, one `font_scale` and one `bold` for all its lines. |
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
| Q14 (changed) | **The image goes down the serial line.** Decision 1, question 5 sets the order: test a 1-bit BMP first, then 4-bit, and keep 24-bit if neither blends at every depth. |
| Q15 | Moot. With the table in Q6, every depth blends. |
| Q16 | **Default position** is open question E: `(100, 100)`. |
| Q17 | **Characters.** All printable Windows-1252 characters are allowed, and line breaks split lines. Any other character is refused by name. |
| Decision 1 | **The seven section 9 questions are accepted as recommended.** Each is now a requirement: line breaks (R1.6, R4.4), centring on ink (R3.4, R4.5), empty titles and lines (R1.6, R1.7, R4.4), bold LOGFONTs (R3.3), the BMP depth order (R5.6), `image_size` (R2.6) and a long title (R1.7, R10.1). |
| Decision 2 | **BigText is a thin layer over `Picture`.** BigText builds the BMP and hands it to an ordinary `Picture`. Its saved state is a `picture` entry with the finished BMP. No `bigtext` app, no state field, and no rebuild at load. The accepted cost is the depth caveat (R7.7). This replaces the old two-stage state model (old Q18). |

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

- A `BigText` object for scene authors, built on `Picture`, and saved as a `Picture`.
- One look: black MS Sans Serif text on the window's grey. Regular or bold, one size and one scale
  for the whole window.
- Whole-number scales, line breaks in `text`, and a window title.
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
- A new state format, a `bigtext` state app, and any rebuild of a BigText at state load (Decision 2).
- Audio, other resolutions, and any add-on or plugin system (`docs/design/decisions.md`,
  section 10).

## 5. Terms

- **Glyph**: the picture of one character in a font.
- **Advance width**: how far the pen moves after a character. MS Sans Serif is proportional.
- **Ink**: the pixels a glyph actually sets. Its width can be less than the advance width (section 12).
- **Ink extent**: the width of a line's ink, in pixels: the rightmost set pixel minus the leftmost,
  plus one. A line with no set pixels has an ink extent of 0.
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
- Output: the 1x mask, Windows' line height, and the ink extent that centring uses (R3.4).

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

Where the stages run in a scene is R7.3. Stage 1 and stage 2 run when the window is added, and the
finished BMP is then a `Picture` image.

## 7. Requirements

### R1. The scene author's one-liner

R1.1 When a scene creates a `BigText` and adds it, the system shall start `VIEW.EXE` with a
window that shows `text` as Windows' own glyphs, scaled by `font_scale`. The window is a `Picture`
window, so it is a normal prop: it can move, be closed with `Close`, and be captured by
`get_state` as a `picture` entry (R7.1).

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

R1.6 `text` shall be a string with at least one character that is not a line break. Lines split on
`\n` and `\r\n`. A bare `\r` is a control character, so it is refused (R8.2). A `text` made only of
line breaks shall raise `UsageError`. An empty line in the middle of `text` is allowed (R4.4). Every
character other than a line break shall be printable Windows-1252 (R8.2). Any other character shall
raise `UsageError` that names it.

R1.7 `title` defaults to the first line of `text` (open question B). The default shall pass
`guestfiles.title_problem`, and it shall not be empty. A default that is empty, or that fails the
check, makes `BigText` raise `UsageError`, and the message shall tell the author to pass `title=`.
A given `title` shall pass the same check, and an empty given `title` is refused too. A title longer
than the title bar is allowed. Windows clips it, and the docs say so (R10.1). The look is confirmed
by a VM screendump before the docs say it (section 11).

R1.8 `at` shall work as it does for `Picture`: the top left corner of the outer window. The default
is `(100, 100)` (open question E).

R1.9 Every check that needs no guest shall run in `BigText.__init__`, before any window opens. A
bad argument shall never leave a window on the guest.

### R2. Where it lives

R2.1 `BigText` shall be a built-in object in `core/art98`, as a subclass of `Picture`. It shall
be exported from `art98.anim` and listed in `__all__`. Its name shall be documented in
`docs/scenes/scene-api.md`, because `test_anim_docs.py` requires every public name there.

R2.2 `BigText` shall not live in `recipes/helpers/`, and it shall not be a plugin. A helper
module would not be a public name and would sit outside the docs test. Decision 10 rules out an
add-on system, and a built-in object is not one.

R2.3 `BigText` is not a state app. It shall not be listed in `APPS` in
`core/art98/actions/apps.py`, and `state.py` gets no field for it. Its saved state is the `picture`
app (R7.1). `APPS` keeps its two entries, `picture` and `notepad`.

R2.4 The image building in stage 2 shall be a pure module: no guest calls, no file access, and
only the standard library. A bad input shall fail on the host with a `UsageError`. The stage 1
guest read is a separate, small module, and it makes only the guest calls it needs.

R2.5 A Win32 constant or structure layout used by `BigText` shall be defined in
`core/art98/guest/win32.py`. That includes the `SPI_GETNONCLIENTMETRICS` constant, the offsets
of the LOGFONT fields it reads, and the `WS_OVERLAPPEDWINDOW` style used for the frame (R6.1).
`test_win32.py` fails on one defined elsewhere.

R2.6 `image_size` shall be the size of the generated BMP, in pixels (Decision 1, item 6). It is set
when the BMP is built (R7.3), so the attribute is true for a BigText, as it is for a `Picture`
with an image. `scene-api.md` shall say so.

### R3. Stage 1: the glyphs come from Windows

R3.1 Each line of text shall be drawn by Windows, off screen, in MS Sans Serif, in a 1-bit memory
bitmap, with `TextOutA`, and read back with `GetDIBits`. No window shall open for stage 1. The
bitmap shall be as tall as the line height, so the rows of the ink keep their place in the line.
The design confirms the row offset on the VM (section 11).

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
stroke that Python adds. `bold=False` shall draw the regular weight that the message font uses.
Both come from one `SPI_GETNONCLIENTMETRICS` call. `bold=True` starts from the caption LOGFONT
(weight 700), and `bold=False` starts from the message LOGFONT (weight 400). A VM probe may show that
the message LOGFONT with `lfWeight = 700` gives the same bits. No design depends on that probe, so a
design may drop the caption read only after the probe passes.

R3.4 Stage 1 shall return the 1x mask, Windows' line height, and the ink extent of the line (open
question 2). Centring and the width test use the ink extent, not the advance width. The advance
width that `GetTextExtentPoint32A` reports is not used. Section 12 measured 205 px of advance and
203 px of ink for one regular line. A line with no set pixels, such as one of spaces, has an ink
extent of 0 and draws nothing.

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
empty between two others takes its line height and draws nothing. A trailing line break makes an
empty last line, which takes its line height in the same way.

R4.5 Every line is centred in the text block by its ink. Let `W` be the widest line's ink extent in
output pixels, which is its 1x ink extent x `font_scale`, and `w` the same for one line. Before
placing, the line's mask is cut to its ink columns, from the leftmost to the rightmost set pixel, so
its ink starts at the line's left edge. That line starts at `12 + (W - w) // 2` output pixels from
the left edge of the picture. Any odd pixel goes to the right. At `font_scale` 6 every difference of
two scaled extents is even, so no odd pixel appears. At an odd scale such as 7, a 1 px difference at
1x makes an odd output difference, and the extra pixel goes right. A test checks this.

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

R5.4 `BigText` shall build its picture in `attach`, which `Scene.add` calls. A scene sets its depth
with a state's `display`, and `apply_state` applies that before the state's windows are added
(`setstate.py`). So the picture uses the depth the scene runs at.

R5.5 A depth that the table doesn't cover shall raise `UsageError` that names the depths that work.
The VM test in R9 runs at 8, 16 and 24 bits, and each must blend.

R5.6 The picture is 24-bit until a smaller BMP is measured to blend. The order is Decision 1, question 5:
test a 1-bit BMP first, then a 4-bit one. A BMP that blends at every depth (8, 16 and 24 bits, the
screendump of R9) is used. If neither blends, the picture stays 24-bit. `check_bmp` accepts 1 and 4
bits (section 10). The two colours of R5.3 fit in a 1-bit BMP.

### R6. Window size and placement

R6.1 The outer size is the picture's size plus the window frame. The frame comes from a guest
call made at attach, `AdjustWindowRectEx` with the `WS_OVERLAPPEDWINDOW` style, after the display
mode is set. Neither the call nor the style constant exists in `win32.py` yet, so R2.5 adds them. The
measured frame is (8, 27) at every depth (section 12). The fixed `(20, 32)` of the prototype shall not
be used.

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

### R7. The thin layer: state, sections and attach

R7.1 `add(BigText(...), id="x")` shall work as it does for a `Picture`. `get_state` shall write the
window as an ordinary `picture` entry. Its `open` file is the finished BMP, named `bigtext.bmp`, and
its bytes are under `files/windows/<id>/`. Loading that state gives an ordinary `Picture` with the
same title, place and size, and `check_state` passes. The state format does not change.

R7.2 `BigText` is a subclass of `Picture`. Its `__init__` runs the checks that need no guest (R1.9),
then calls `Picture.__init__` with no image and the title and place. It keeps its inputs in memory.
Nothing about the BMP exists until attach. `Picture` never sees a host path for a BigText.

R7.3 The BMP is built at attach, because stage 1 needs the guest. In `BigText.attach(scene)`, in this
order:

1. Stage 1 reads the glyphs (R3), and stage 2 builds the BMP bytes at the current depth (R4).
2. The work-area check and the frame read set the outer size `self._size` (R6.1, R6.3).
3. `self.image = Path("bigtext.bmp")`, `self._image_data = <the BMP bytes>` and `self.image_size`
   are set together (R2.6).
4. `super().attach(scene)` runs `Picture.attach`. That builds the `VIEW.EXE` command from `_size`,
   `_at` and the title, and copies the BMP to the guest with `guestfiles.ensure`.

Step 3 must set the name and the bytes together. `Picture.attach` reads `self.image.name` whenever
`_image_data` is set, so bytes without a name would fail there.

R7.4 `source` stays `None`. `Scene.add` calls `attach`, appends the prop, and then reads
`prop.source`. It records a dependency only when `source` is not `None` (`scene.py`). BigText sets no
path, so nothing is recorded for it. A recorded path that doesn't exist would break every solo run:
`_start_from_capture` reads each recorded path, and a missing one raises "was moved or deleted". So
a fake path would make the capture always stale.

R7.5 BigText is a subclass, not a function that returns a `Picture`. A function has no guest, and
the BMP can only be built with one. The subclass's `attach` is the place for that. The subclass
writes as `picture`, without any change to `APPS`. `Win._state_base` picks the first `APPS` entry
the prop is an instance of, and a `Picture` subclass matches `picture` (`win.py`, `apps.py`). Because
of that, `isinstance(BigText(...), Picture)` is true, and that is intended.

R7.6 A saved BigText loads through the `picture` reader. The reader's checks for `picture` apply
unchanged, including the BMP check. A state's BMP is not rebuilt at load, so the BigText inputs are
not stored anywhere.

R7.7 Depth caveat. The BMP is built once, at the depth of the guest at attach. A captured state
keeps that BMP, so it shows the grey it was built with. If a scene loads the state at another
depth, a faint border can show around the text (for example 184 built at 16 bits, shown at 24 bits
where the brush is 192). This is accepted in version 1: no check, no rebuild, no warning.

The caveat is narrower than the owner's example suggests. `get_state` always writes a `display`
entry, and `apply_state` sets the display from it before the windows are added (`setstate.py`). So a
captured state loads at its own depth. The caveat shows only when the `display` in a state file is
edited to another depth, or when a state has no `display` and the scene runs at another depth.

R7.8 Staleness. A capture's check reads `setup` and each earlier section method (`scene.py`,
`_hashes`). So a change to `text`, `font_size`, `font_scale`, `bold` or `title` in the code that
makes the BigText changes the source hash, and the next solo run reports the section as stale. The
BMP bytes inside a capture are checked by the capture's state file (`load_state` checks each file's
sha256), and that file's own hash is in the capture's meta file. BigText's own library code is not
tracked, as the docs say for helper code (`docs/scenes/scene-api.md`, "What makes a capture stale").
The design adds that to the docs list.

R7.9 A BigText works in any section and in a solo `--section` run. A solo run that starts from a
capture loads the `picture` entry. A solo run of the section that makes the BigText runs `attach` at
the state's depth, as any section does.

R7.10 Stage 1 opens no window, so no claim or section boundary check applies to it. Only the
`BigText` window itself is a prop, and the normal prop rules apply to it.

R7.11 Stage 1 and stage 2 outputs stay in memory. No host file is written for them, so nothing
goes to the repo. If a debugging run needs a file on the host, it goes under `work/`, never into
git (R3.6).

### R8. Errors

R8.1 Every user error has its own message, one line, and says what to do. The `UsageError` cases
are: a bad `font_size` (lists the sizes), a bad `font_scale`, a `bold` that isn't `True` or `False`,
a character outside the allowed set (named), a bare `\r` or any other control character (named), a
`text` made only of line breaks, an empty or unusable default or given title, an image larger than
the work area (gives both sizes), and an unsupported depth (R5.5).

R8.2 Allowed characters are printable Windows-1252. `guestfiles.not_cp1252` finds characters that
Windows 1252 can't hold. A control character other than a line break (for example a tab, or a bare
`\r`) is refused by name. The codec has no mapping for bytes 0x81, 0x8D, 0x8F, 0x90 and 0x9D, so the
characters that would need them are refused as not Windows-1252.

R8.3 A stage 1 read that fails on the guest shall raise `GuestError` that says which read failed.
A bad BMP shall still raise `UsageError` from `check_bmp`.

R8.4 A captured BigText is a `picture` entry, so a bad entry is refused by the existing `Picture`
rules in `state.py` and `guestfiles.py`. No `bigtext` checks exist, so no `StateError` is raised for a
BigText.

### R9. Tests and VM checks

Unit tests (no VM, stand-in guests where needed):

- Stage 2 with hand-made masks: each block is `font_scale` by `font_scale`; the lines are spaced at
  the line height x `font_scale`; every line is centred by its ink as R4.5 says, including the odd
  pixel at an odd scale; the padding is 12 px on each side.
- The BMP passes `check_bmp`, and its header matches the picture size (R4.7). `image_size` equals
  that size (R2.6).
- The same input gives the same bytes.
- Stage 2 makes no guest call and no file access (checked by a test that gives it neither).
- Stage 1 cache: a line drawn twice makes one guest round trip; a different size or weight makes
  another; the cache is empty at the start of a render.
- Every refusal in R1, R5 and R8 raises `UsageError` with its message, including a `bold` that is
  not a bool, a `font_scale` that is a `float`, a bare `\r`, and a `text` made only of line breaks.
- The title check and the character check reject the cases they should, including an empty first
  line and an empty given `title`.
- Line breaks: `\n` and `\r\n` split the same way; a trailing break gives an empty last line.
- A BigText's `source` is `None`, and `attach` sets the image name and the bytes together.
- `APPS` has no `bigtext` entry.
- A saved BigText, read by `load_state`, has app `picture` and an `open` file that passes
  `check_bmp`.

VM tests (`stage` marker, releasing the VM at the end; see `CONTRIBUTING.md`):

- Font sizes: each `font_size` gives the line height in the table of R3.2, and the glyph is the
  real size, not a scaled one.
- Glyph masks: at `font_scale=1`, the mask of each glyph matches the same text drawn in the same
  font, read back from a screendump. The comparison is exact (option C matched exactly, section 12).
- Bold: with `bold=True`, the mask matches the same text in a dialog's title bar, and with
  `bold=False` it matches the dialog's message area (section 12 measured both).
- Scale: at `font_scale=6`, the output is the 1x output with each pixel replaced by a 6 by 6 block.
- Width: the ink extent of a line at 1x equals the extent R3.4 returns. It is not compared with the
  advance width, which is 2 px wider in the measured case.
- Window size: the window opens at the derived outer size, read with `GetWindowRect` (R6.1).
- Blend: at depths 8, 16 and 24, the pixels just outside the picture and inside the window equal
  the picture's border colour, read from a screendump (section 12 says why, not `GetPixel`). The
  ink black is checked in the same screendump.
- Too big: a size above the work area raises `UsageError`, and no window is left on the guest.
- State round trip: a BigText saved with `get_state` loads as a `picture` with the same title, place
  and size, and `check_state` passes.
- Depth caveat: a captured state whose `display` is edited to another depth loads, and its BMP shows
  the grey it was built with. The test records that accepted cost. It does not assert a blend.
- Long title: a title wider than the title bar is shown clipped, as R1.7 says, in a screendump,
  before the docs say so.
- Solo section run: a scene with a `BigText` in a section renders as a solo section without
  `MissingFile` or a stale error.
- Smaller BMP (R5.6): a 1-bit BMP is tested for blending at 8, 16 and 24 bits. A 4-bit BMP is tested
  only if the 1-bit one fails.

Timing: the cost of each stage and the cost of `add` are measured with the host load named, and
`/proc/pressure/cpu` is noted beside them (`docs/design/decisions.md`, section 18).

### R10. Docs and the scene-author skill

R10.1 `docs/scenes/scene-api.md` gets a `BigText` section next to `Picture`. It covers the
signature, each argument (including `bold`), the font sizes, the refusals, the depth and colour
note, and the size rule. It also says what BigText is for, and that image effects belong in an
image window (the principle at the top of this spec). It says three more things:

- A BigText is saved as an ordinary `picture` entry, and loads as a `Picture`.
- Its `image_size` is the size of the generated BMP.
- A long title is clipped by Windows, and the window keeps the whole string.
- The depth caveat (R7.7), in plain words.

R10.2 `docs/scenes/scene-api.md` gets no new state app. Its States table and the Prop section's line
that the state apps "hold `picture` and `notepad`" stay as they are, because there is no `bigtext`
app. The BigText section says that a saved BigText is a `picture`. `CONTRIBUTING.md` needs no
change for BigText, and its copy of the app list was not re-read (section 11). The `state.py`
docstring is unchanged.

R10.3 `docs/scenes/scene-api.md`, "What makes a capture stale", gets one line: `BigText`'s own
library code is not tracked (R7.8).

R10.4 `docs/glossary.md` gets "big text", "stage 1" and "stage 2". It does not get "glyph atlas",
because option B is dropped.

R10.5 `docs/design/decisions.md` gets the pixel rule (Q1), the principle at the top of this spec, and
Decision 2 as a new decision: BigText is a thin layer over `Picture`, with its depth caveat. The
two-stage model goes in as a note in section 11 of that file. The design phase writes it, after the
owner accepts this spec.

R10.6 If an example scene is added to `recipes/scenes/`, it must render. `tools/check_docs.py`
runs on the VM. A GIF goes into `docs/scenes/gallery.md` with its source.

R10.7 The scene-author skill lives outside this repository, so this spec does not change it. The
owner should update the skill with these facts:

- The signature: `BigText(text, *, font_size=8, font_scale=6, bold=False, title=None, at=None)`.
- `font_size` is one of 8, 10, 12, 14, 18 or 24 (points). `font_scale` is a whole number from 1.
  These are two arguments, not one: the size is Windows' and the scale is Python's.
- `bold` is `True` or `False`. Windows draws the bold, and Python never adds one.
- `text` may contain line breaks (`\n` or `\r\n`). Every other character must be printable
  Windows-1252.
- The title defaults to the first line of `text`. Pass `title=` to change it. A long title is clipped
  by Windows.
- There is no `size=` or `padding=`. The window size comes from the guest's window frame and the picture.
- A picture that is bigger than the work area is refused, and the error gives both sizes.
- The text is black on the window's grey. The grey depends on the depth (8, 16 or 24 bits). The
  author doesn't choose it.
- A saved BigText is a `picture` entry with the finished BMP. Loading it gives a `Picture`, not a
  rebuilt BigText.
- The depth caveat: a state loaded at another depth than it was built at can show a faint border
  around the text.
- BigText is for windows with big text. For a navy band, a tagline or mixed sizes, use an image window.

## 8. Rules this spec follows

- Windows draws every pixel of text. Python scales Windows' own 1x pixels and places them. It never
  draws a letter. This is the reading of decision 1 that the owner accepted (Q1).
- The output is the same on every render. Stage 1 is idempotent, the window size comes from the
  guest, and nothing depends on wall-clock timing or on a file left by an earlier render. A
  saved BigText is a fixed BMP, so a loaded state shows the same bits at its depth.
- Big files go on the CD, not down the serial line (decision 15). Q14 keeps the picture on the
  serial line. The design measures the picture size and the send time, and reopens the question if a
  large text is too slow.
- No runtime dependency. The picture is built in pure Python.
- No guest change: stage 1 uses the calls the `gdi32` proxy already makes, unless the design finds a
  reason for a new verb (decision 3).
- Git and `work/`: MS Sans Serif is Microsoft's font. Stage 1 output is never committed (R3.6).
- Errors say what to do (AGENTS.md, product rules). A bad input is a `UsageError`. A bad state file
  is a `StateError`, from the existing reader.
- No new state format and no new state app (Decision 2).

## 9. Open questions for the owner

None. The seven questions from the last checkpoint are accepted as recommended, and each is now a
requirement (Decision 1, listed in section 2). The checks that remain are about Windows behaviour,
not product choices. They are in section 11 and are for the design phase to run.

## 10. Code facts this spec relies on

Each fact was checked against the file named in this revision. Facts marked "not re-read" come from
an earlier review, or were not read in this revision.

- `Picture` (`core/art98/actions/programs/picture.py`): `DEFAULT_AT` (100, 100) and `DEFAULT_SIZE`
  (320, 240). `__init__` checks the title with `guestfiles.title_problem`. It sets `image`, `image_size`
  and `source` only when an `image` is given, and `source` is `(image.resolve(), bytes)`. `attach`
  builds the `VIEW.EXE` command from `self._size`, `self._at` and the title. When `_image_data` is set,
  it also reads `self.image.name` and copies the bytes with `guestfiles.ensure`. Then it calls
  `Win.attach`. `to_state` writes `open` only when `image` is not None. `_image_data` is the bytes.
- `Win` (`core/art98/actions/window/win.py`): `source` defaults to None. `from_state(cls, window)` is a
  classmethod with no guest argument. It calls `cls(window.title, at=..., size=..., **{open_keyword:
  ..., "_data": ...})`. `to_state` raises `UsageError` on the base class. `_state_base` picks the first
  `APPS` entry the prop is an instance of, so a `Picture` subclass is written as `picture`. `attach`
  checks `_check_min_size` only when `_size` is set, then sets `width` and `height`.
- `APPS` (`core/art98/actions/apps.py`): `{"picture": Picture, "notepad": Notepad}`, in that order.
  It has no `bigtext` entry, and this spec adds none.
- `state.py` (`core/art98/state.py`): `WindowState` has `id, app, title, at, size, show, open, text,
  selection`. The window reader requires `at` and `size`. A `text` key is a file reference, allowed only
  for an app whose `state_fields` lists `text`. `default_title` is called with the open file, or None.
  `DEPTHS` is (8, 16, 24, 32). `WINDOW_FIELDS` has the window keys, and the module docstring lists the
  apps as `"picture" | "notepad"`. None of these change for BigText.
- `setstate.py` (`core/art98/anim/setstate.py`): `apply_state` sets the display mode first, when
  `state.display` differs from the guest, then calls `prepare_desktop`. It then calls
  `APPS[window.app].from_state(window)` and `scene.add(prop, id=...)` for each window. `check_state`
  compares each window's title, place and size, and the text of a window that has a `text` file. It
  doesn't compare the BMP pixels, except one wallpaper sample.
- `scene.py`: `add` calls `attach`, appends the prop, and calls `_depend` only when `prop.source is not
  None`. `_depend` records the path with `_recorded_path`. `_hashes` covers `setup` and each earlier
  section method. `_start_from_capture` checks each recorded path, and a missing one raises "was moved or
  deleted". `get_state` calls `to_state(part_files)` for each top-level window prop. `Scene.work_area` is
  `space.work_area`.
- `guestfiles.py`: `check_bmp` (through `read_bmp_header`) accepts depths 1, 4, 8, 16, 24 and 32
  (`BMP_DEPTHS`), so a 1-bit or 4-bit BMP passes the check. It refuses JPEG and PNG compression.
  `not_cp1252` returns the characters Windows 1252 can't hold. `title_problem` refuses a double quote, a
  control character, a trailing backslash and non-cp1252 text. `name_problem` and `check_name` check a
  file name. `ensure` takes bytes, copies them with `put_file`, and names the folder by the first 7 hex
  digits of the hash.
- `win32.py` (`core/art98/guest/win32.py`): no `SPI_GETNONCLIENTMETRICS` constant, no LOGFONT offsets,
  no `WS_OVERLAPPEDWINDOW` constant, and no `AdjustWindowRectEx` helper exist yet. R2.5 and R6.1 add
  them. `COLOR_DESKTOP`, `BITSPIXEL`, `BI_RGB`, `DISPLAY_SIZES`, `window_rect`, `normal_rect`,
  `place_window` and `colourref`/`rgb` are there.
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
6. The image's default depth, and whether the revert restores the display mode. This matters for R5.4
   when a scene has no `display`.
7. Whether a 1-bit or 4-bit BMP blends at each depth (R5.6). Not measured. For a palette BMP on an
   8-bit screen, the palette entries may map to system colours differently, which is not measured
   either.
8. The `icons.py` branch named by the owner is not in this workspace. Its shape is not checked.
9. Steering. Only `.kiro/steering/design-decisions.md` was read in this revision, and it loads
   `docs/design/decisions.md`. Listing the steering folders failed (the path is a directory, and the read
   tool can't list it), so no other steering file was read.
10. `git status`, the branch name and the test suite were not run in this revision. This run has no
    shell.
11. Timing. Stage 1 and stage 2 costs are not measured in this revision. Section 12 gives the measured
    cost of one stage 1 call and the BMP build time.
12. The source path of `VIEW.EXE` cited in R5.1 (`guest/picture_viewer/view.c`). AGENTS.md names
    `view.exe` in the top-level `guest/` folder, and the path was not checked.
13. The `put_file` chunk size. Not re-read. It affects timing only.
14. The exact LOGFONT fields of the caption and message fonts, and whether they differ in anything but
    weight and face (R3.3).
15. How Windows shows leading or trailing spaces in a title, and whether a line with them centres as
    expected. A line of spaces has no ink, so it takes an ink extent of 0 (R3.4).
16. Whether `CONTRIBUTING.md` lists the state apps as "picture and notepad", as R10.2 assumes.
17. How Windows clips a title wider than the title bar, and whether the window's title can be matched
    with it (R1.7). This needs a screendump before the docs say it.
18. The placement of the ink rows inside the line height bitmap (R3.1). Section 12 measured the ink as
    203x11 pixels, and the line height as 13. The row offset is not measured.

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
  2 px wider than the regular ink, which R3.4 relies on.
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
  and the 24-bit size stay as measured facts. The sizes and the 0-pixel result are why the smaller-BMP test
  in R5.6 exists.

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

## 13. Implications of the owner's decisions

Each entry says what follows, where it is in the code or docs, and whether it needs a requirement
change, a design note, or nothing. Anything not checked in the code is marked "not verified".

1. **BigText is a `Picture` subclass (R7.2, R7.5).** A function can't build the BMP, because it has no
   guest when it runs. A subclass has `attach`, which has the guest. `_state_base` writes any `Picture`
   subclass as `picture` (`win.py`), so no state code changes. *Requirement*, already in R7.5.
2. **The BMP is built at attach, and the order is fixed (R7.3).** `Scene.add` calls `attach`, then
   reads `source`, then `to_state` runs at `get_state`. So the BMP exists from `attach` until the prop
   is dropped. *Design note*: `attach` sets the image name and the bytes together, because
   `Picture.attach` reads the name whenever the bytes are set (`picture.py`).
3. **`source` is `None` (R7.4).** Nothing is recorded for a BigText, so a capture has no file
   dependency for it. A fake path would break every solo run, because `_start_from_capture` raises on a
   missing recorded path. *Requirement*, in R7.4.
4. **No state app and no state code change (R2.3, R10.2).** `APPS`, `state.py`, `default_title`, the
   state docs and `setstate.py` stay as they are. The removed items are: the `bigtext` app, its
   `WINDOW_FIELDS` and `_ORDER` entries, the nested `bigtext` key, the exact-class match, the size check
   at load, and the state-rebuild tests. *Requirement change*, made in this revision.
5. **The depth caveat is narrower than first stated (R7.7).** `get_state` always writes `display`, and
   `apply_state` sets it before the windows open (`setstate.py`). So the caveat shows only for an edited
   `display`, or a state with no `display`. *Requirement*, in R7.7. The owner should know this, since the
   example in the decision (saved at 16, loaded at 24) happens only through an edit.
6. **Staleness is the source hash of the methods (R7.8).** A BigText's arguments live in `setup` or an
   earlier section method, so an edit there is caught by `_hashes`. The BMP bytes are caught by the state
   file's sha256. BigText's library code is not tracked, which the docs say (R10.3).
7. **Win32 additions (R2.5, R6.1).** `win32.py` has no `SPI_GETNONCLIENTMETRICS`, no LOGFONT offsets, no
   `WS_OVERLAPPEDWINDOW`, and no `AdjustWindowRectEx` helper. The values come from the Windows SDK. Their
   use is checked only by the VM tests in R9. *Design note*.
8. **The bold source is the caption LOGFONT for bold, the message LOGFONT for regular (R3.3).** One
   `SPI_GETNONCLIENTMETRICS` call gives both. Whether `lfWeight = 700` on the message LOGFONT gives the same
   bits is a probe, not a design input (section 11, item 14). *Requirement*, in R3.3.
9. **The BMP depth order (R5.6).** `check_bmp` accepts 1 and 4 bits (`guestfiles.py`). Whether either
   blends at every depth is not measured (section 11, item 7). *Requirement*, in R5.6.
10. **Centring on the ink (R3.4, R4.5).** Stage 1 returns the ink extent. Stage 2 cuts each line's mask to
    its ink columns before it places it. Section 12 measured 203 px of ink and 205 px of advance for one
    regular line. *Requirement*, in R3.4 and R4.5.
11. **Line breaks and empty text (R1.6, R4.4).** `\n` and `\r\n` split. A bare `\r` is refused as a
    control character. A `text` made only of line breaks is refused. A trailing break gives an empty last
    line. *Requirement*, in R1.6 and R4.4.
12. **`image_size` (R2.6).** Set at attach to the generated BMP's size. `scene-api.md` says so (R10.1).
    *Requirement*.
13. **Long titles (R1.7).** Windows clips a long title. The stored title is the whole string, and
    `check_state` compares it whole (`setstate.py`). The look needs a screendump before the docs say it
    (section 11, item 17). *Requirement*, in R1.7 and R10.1.
14. **Empty titles (R1.7).** `title_problem` accepts an empty string, and `Picture` doesn't refuse one. So
    the refusal is BigText's own check: an empty default or given title raises `UsageError`. *Requirement*,
    in R1.7.
15. **The docs and the skill (R10).** The docs gain a `BigText` section, a depth caveat and the `picture`
    note. The states table does not change. The skill's list is in R10.7. *Requirement*, in R10.
16. **No host file (R7.11).** Stage 1 and stage 2 output stay in memory. If a debug run needs a file, it goes
    under `work/` (R3.6). *Requirement*, in R7.11.
17. **The old rebuild and its tests (R9).** The unit tests for the `bigtext` reader and the state rebuild
    are gone. A saved BigText is tested as a `picture` (R9). No code exists yet, so nothing in the repo needs
    removing.
18. **Nothing in the code needs a change for the dropped look.** `Picture`, `Win`, `apps.py`, `scene.py`,
    `setstate.py`, `state.py`, `win32.py` and `guestfiles.py` hold no navy, subtitle or style code. A search
    of the whole repo (by Claude Code, 2026-12-03) for `subtitle` and `style=` found only an archived plan
    (`docs/archive/MANIM_MAPPING_PLAN.md`, about video subtitles).
