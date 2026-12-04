# Animations

An animation is one change over time. You pass it to [`Scene.play`](scene-api.md#playing).

Every animation takes `run_time` and `rate_func` as keywords. A value given to `play` overrides
both.

Most samples here use Notepad as the window to act on.

## How one runs

`play` calls `begin(scene)` once. Then it calls `update(progress)` on each frame, with `progress`
reaching exactly 1 on the last. Then it calls `finish(scene)`. An animation finishes on its own
last frame, before that frame is captured.

`begin` runs when the animation starts, not when you create it. So `Click(pad.title_bar)` aims at
where the title bar is by then.

## Rate functions

A rate function maps progress to eased progress. The formulas are Manim's.

| Name | Shape |
| --- | --- |
| `smooth` | Eases in and out. The default, except for text and keys. |
| `linear` | Constant speed. |
| `smoothstep` | A gentler ease in and out. |
| `rush_into` | Starts slowly, ends fast. |
| `rush_from` | Starts fast, ends slowly. |
| `there_and_back` | Goes there and returns, so the prop ends where it began. |

```python
from art98.anim import *


class Rates(Scene):
    def construct(self):
        pad = Notepad(at=(100, 100), size=(300, 200))
        self.add(pad)
        self.play(pad.animate.shift(320 * RIGHT), run_time=1, rate_func=rush_from)
        self.play(pad.animate.shift(200 * DOWN), run_time=1.5, rate_func=there_and_back)
        self.pause(0.5)
```

## Moving props

### prop.animate

`prop.animate.<layout call>` gives an `Animate`. Any [`Box`](scene-api.md#box) layout method
works, and calls chain. Default run time 1 s.

The end state is worked out when it begins, on a copy of the prop. Only the fields that change
are driven. A shift drives x and y and a resize drives width and height, so a shift and a resize
of one window can share a `play`. Two shifts of one window cannot. See
[Two motions on one window](#two-motions-on-one-window).

For a window, each frame is a real move or resize ([`Win`](scene-api.md#win)): the app gets
`WM_SIZE` and lays itself out again.

Call the result to set its timing, which is handy inside a group:
`pad.animate.shift(100 * DOWN)(run_time=2)`.

```python
from art98.anim import *


class Chained(Scene):
    def construct(self):
        pad = Notepad(at=(100, 80), size=(300, 200))
        self.add(pad)
        self.play(pad.animate.shift(200 * RIGHT).resize(400, 300), run_time=1.5)
        self.play(pad.animate.to_edge(DOWN, buff=10))
        self.pause(0.5)
```

![Window motion](../assets/gifs/window-motion.gif)

Source: [window_motion.py](../../recipes/scenes/gallery/window_motion.py).

### Teleport

`Teleport(target, to=None, *, aligned_edge=ORIGIN, size=None)` puts a window somewhere else in
one frame, with nothing in between. `to` and `aligned_edge` work as in `move_to`, so by default
the window's centre lands on `to`. `size` changes its outer size as well. It needs `to`, `size`
or both.

```python
from art98.anim import *


class Jump(Scene):
    def construct(self):
        pic = Picture("Jump", at=(100, 100), size=(320, 240))
        self.add(pic)
        self.pause(0.5)
        self.play(Teleport(pic, (40, 40), aligned_edge=UL, size=(240, 180)))
        self.pause(0.5)
```

### MoveAlongPath

`MoveAlongPath(target, path, *, run_time=1.0, rate_func=smooth)`

Carries a prop's centre along a path. The path is a list of points, walked at even speed, or a
function from 0..1 to a point.

```python
import math

from art98.anim import *


class Orbit(Scene):
    def construct(self):
        pad = Notepad(size=(240, 160))
        self.add(pad)

        def circle(t):
            return (
                400 + 200 * math.cos(2 * math.pi * t),
                280 + 120 * math.sin(2 * math.pi * t),
            )

        self.play(MoveAlongPath(pad, circle), run_time=3, rate_func=linear)
        self.pause(0.5)
```

## Window motion

Two helpers move a window the way the reference video does: `Hop` and `Shake`.
Each is an animation, so `play`, `AnimationGroup`, `Succession` and `LaggedStart` take them like
any other. Each one moves a real window with `SetWindowPos`, so Windows draws every frame. Where
the shapes come from is in [the inspiration notes](../design/inspiration.md).

Durations are in seconds. `Shake` takes a `seed`. The same seed gives the same frames on every
render.

### Hop

`Hop(target, *, height=30, bounce=True, run_time=0.625)`

The window rises, hangs at the top, falls and lands. Its left edge never moves. The rise is fast
and slows near the top. The fall starts slowly and speeds up.

At 24 fps, with the default height of 30 guest px, the window's top edge sits at these offsets
above its rest place (up is positive):

| Frames | Phase | Offset in guest px |
| --- | --- | --- |
| 1 to 6 | rise | 14.9, 22.5, 26.4, 28.4, 29.5, 30 |
| 7 to 9 | hang | 30 |
| 10 to 13 | fall | 29.8, 27.2, 17.9, -4 |
| 14, 15 | landing | -2, 0 |

With the bounce on, the fall passes 4 px below rest on frame 13, and the landing brings the
window back to rest. With `bounce=False` the fall ends at rest on frame 13, and frames 14 and 15
hold it there. Either way the hop takes 0.625 s.

The shape was measured on a reference video at 24 fps: a message box, with its top edge read
frame by frame. The video is 44 px higher than rest at the top of the hop, and the values above
scale that to `height`. The scale from video to guest pixels is an estimate. On the guest, a VM test reads the window's place on each frame (GetWindowRect after the frame is sent), and the top edge follows the curve to within half a pixel.

```python
from art98.anim import *


class Hops(Scene):
    def construct(self):
        pad = Notepad(at=(100, 200), size=(300, 200))
        self.add(pad)
        self.pause(0.5)
        self.play(Hop(pad))
        self.play(Hop(pad, height=60, bounce=False, run_time=1.25))
        self.pause(0.5)
```

`run_time` stretches or shrinks all four phases together, so their share of the time stays the
same. A `rate_func`, given to `Hop` or to `play`, raises `UsageError`: the shape is fixed. A hop
does not clamp to the work area. Near the top, the window can go partly off the work area, by up
to its height.

`Hop` takes any window: `Notepad`, `Picture`, `Dialog` and the others. A plain `Box`, a minimized
window, and a height of 0 or less are refused. If the guest does not put the window where the hop
asked, the hop reports it with a `PlacementWarning` when it ends.

### Shake

`Shake(target, *, amplitude=3, duration=0.6, axes="xy", seed=98, rate_func=linear)`

The window jitters around its rest place. Every frame takes a new whole-pixel offset, no further
from rest than `amplitude` guest px on each axis that `axes` names (`"x"`, `"y"` or `"xy"`). The
`amplitude` is a whole number of guest px, 1 or more: a float, a string or `True` raises
`UsageError` when the shake is made. The last frame is exactly at rest. An offset that would take
the window past the work area is cut back to fit. The window's size never changes.

The window must start inside the work area, or the shake raises `UsageError`. The default
`rate_func` is `linear`, so the offsets are spread evenly over the run.

```python
from art98.anim import *


class Rumble(Scene):
    def construct(self):
        pad = Notepad(at=(120, 120), size=(320, 220))
        self.add(pad)
        self.pause(0.4)
        self.play(Shake(pad, amplitude=4, duration=0.8, seed=7))
        self.play(Shake(pad, axes="x", run_time=0.4))
        self.pause(0.4)
```

### Random jumps

There is no separate helper for random jumps. Write them with `Teleport`, a seeded
`random.Random`, and `pause` between the jumps. Keep every position inside `self.work_area`, so
the window stays on the desktop.

```python
import random

from art98.anim import *


class RandomJumps(Scene):
    def construct(self):
        pad = Notepad(at=(100, 100), size=(260, 180))
        self.add(pad)
        rng = random.Random(98)
        left, top, right, bottom = self.work_area
        self.pause(0.4)
        for _ in range(6):
            x = rng.randint(left, right - 260)
            y = rng.randint(top, bottom - 180)
            self.play(Teleport(pad, (x, y), aligned_edge=UL))
            self.pause(rng.uniform(0.2, 0.6))
        self.pause(0.4)
```

### Two motions on one window

A `play` refuses two motions that drive the same field of one window at overlapping times. The
check reads every animation of the `play`, including those inside groups. Each motion drives these
fields:

| Motion | Fields |
| --- | --- |
| `Hop` | x and y. It writes only y, so a move of the same window is still caught. |
| `Shake` | x and y, or only the one `axes` names |
| `MoveAlongPath` | x and y |
| `Teleport(to=...)` | x and y |
| `Teleport(size=...)` | width and height |
| `.animate` | Only the fields that change. A shift drives x and y, a resize drives width and height. |

Cases, all on one window:

- A hop and a resize in one `play`: allowed.
- A shake on `axes="x"` and a shift of y in one `play`: allowed.
- A hop and a shift in one `play`: refused.
- A hop and a shake in one `play`: refused.
- A hop, then a shake, in one `Succession`: allowed, because the shake starts when the hop ends.
- A `Teleport` during a hop, in one `play`: refused. A `Teleport` at or after the moment the hop
  ends: allowed.

The error names the window, the field and the two animations. To fix it, put the motions in a
`Succession`, or in separate `play` calls:

```python
from art98.anim import *


class Relay(Scene):
    def construct(self):
        pad = Notepad(at=(100, 100), size=(300, 200))
        self.add(pad)
        self.play(Hop(pad), pad.animate.resize(360, 240))
        self.play(Succession(Hop(pad, height=20), Shake(pad, amplitude=2, duration=0.4)))
        self.pause(0.4)
```

### Frame rate

Durations are in seconds. A motion's frame count comes from the scene's `output_fps`, which is 30
by default. The hop keeps its 0.625 s: it takes 15 frames at 24 fps, 19 at 30 fps and 38 at 60 fps.

`pause` works the same way. `self.pause(0.5)` is 0.5 s at any rate. To hold for a number of
frames, divide by the rate: `self.pause(2 / self.output_fps)` holds 2 frames at any rate. A
`pause(2 / 24)` in a 30 fps scene holds 2.5 frames, which rounds to 3.

## Combining

### Wait

`Wait(run_time=1.0)` does nothing for a while. It is for use inside a `Succession`.

### AnimationGroup

`AnimationGroup(*animations, lag_ratio=0.0, run_time=None, rate_func=None)`

Runs animations together, or staggered. With `lag_ratio` 0 they all start at once. With 1 each
starts as the one before it ends. A child begins when its turn comes, so a `Click` starts from
wherever the pointer is by then.

The default run time is what the children need. The group's `rate_func` shapes the group's time
and defaults to `linear`.

Children that overlap can't drive the same thing. That raises `UsageError`.

### Succession

`Succession(*animations)` is a group with `lag_ratio=1`: one after another, as one animation.

```python
from art98.anim import *


class InOrder(Scene):
    desktop = Desktop(pointer=True)

    def construct(self):
        pad = Notepad(at=(120, 100), size=(420, 260))
        self.add(pad)
        self.play(
            Succession(
                Glide((300, 400)),
                Wait(0.3),
                Click(pad.client(40, 40)),
                TypeWithCursor(pad, "one after another"),
            )
        )
        self.pause(0.5)
```

### LaggedStart

`LaggedStart(*animations, lag_ratio=0.05)` starts each animation a fraction of the way through
the one before.

```python
from art98.anim import *


class Staggered(Scene):
    def construct(self):
        pads = [Notepad(at=(30 + 180 * i, 40), size=(170, 120)) for i in range(4)]
        self.add(*pads)
        self.play(
            LaggedStart(*(pad.animate.shift(300 * DOWN) for pad in pads), lag_ratio=0.3)
        )
        self.pause(0.5)
```

## The pointer

These are real input ([Pointer](scene-api.md#pointer)), so Windows decides what each press
means. A target is a point, a [`Spot`](scene-api.md#spot) or a prop. Only one pointer animation
can run in a `play`; a second raises `UsageError`.

![Pointer and clicks](../assets/gifs/pointer-clicks.gif)

Source: [pointer_clicks.py](../../recipes/scenes/gallery/pointer_clicks.py).

### Glide

`Glide(target, *, run_time=0.5, rate_func=smooth)`

Moves the pointer with no buttons held.

### Hover

`Hover(target, *, hold=1.0, travel_time=0.5)`

Moves to a target and stays for `hold` seconds. Tooltips are timed by the guest, so these frames
follow the host clock to give the tooltip real time to appear. The run time is the travel plus
the hold. The tooltip is the guest's window, not a prop, so move the pointer away and let it go
before the scene ends or a section starts; the [tracking check](scene-api.md#tracking) refuses one
that is still up.

```python
from art98.anim import *


class Tooltip(Scene):
    desktop = Desktop("stock")  # it uses the desktop icons or the taskbar

    def construct(self):
        self.play(Hover((768, 587), hold=1.5))
        self.play(Glide((400, 300)))
        self.pause(1)
```

### Click

`Click(target, *, button=None, run_time=0.65, rate_func=smooth)`

Travels to the target, presses, and releases. The press is at 74% of the run time and the release
at 84%, so the button shows pressed for a few frames. `button` is `"left"`, `"right"` or
`"middle"`. Default `"left"`.

### RightClick

`RightClick(target, *, menu=True, run_time=0.65, rate_func=smooth)`

`Click` with the right button. A context menu opens on the release, and it stays up until
something dismisses it, such as `Keys("esc")`. Until then the scene's
[tracking check](scene-api.md#tracking) lets it be. Pass `menu=False` for a right click that
opens no menu, such as a flag in Minesweeper.

### DoubleClick

`DoubleClick(target, *, run_time=0.75, rate_func=smooth)`

Two clicks, a few frames apart. Windows times a double click by its own clock (500 ms), so both
fall in the same short stretch of the run time. The real gap also includes the time to capture
those frames, so keep the run time short.

```python
from art98.anim import *


class OpenMyComputer(Scene):
    desktop = Desktop("stock")  # it uses the desktop icons or the taskbar

    def construct(self):
        # My Computer opens on the double click, before the scene has a prop for it.
        with self.claim("the icon's window", lambda w: w.title == "My Computer"):
            self.play(DoubleClick((38, 22)))
            my_computer = Win("My Computer")
            self.add(my_computer)
        self.wait(1)
        self.play(RightClick((640, 300)))
        self.wait(0.5)
        self.play(Keys("esc"))
        self.play(Close(my_computer))
        self.pause(0.5)
```

### Drag

`Drag(source, to=None, *, by=None, button="left", run_time=1.2, rate_func=smooth)`

Travels to `source`, presses, carries the pointer, and lets go. Give `to` for a target or `by` for
an offset, not both. Windows moves whatever was grabbed, so a title bar drags its window and a
frame corner resizes it. Afterwards every prop reads its real position back.

![Drag](../assets/gifs/drag-window.gif)

Source: [drag_window.py](../../recipes/scenes/gallery/drag_window.py).

```python
from art98.anim import *


class DragAndResize(Scene):
    desktop = Desktop(pointer=True)

    def construct(self):
        pad = Notepad(at=(90, 60), size=(340, 240))
        self.add(pad)
        self.play(Drag(pad.title_bar, by=(280, 150)))
        self.play(Drag(pad.corner(DR), by=(-60, 100)))
        self.pause(0.5)
```

### Stroke

`Stroke(path, *, button="left", steps_per_frame=4, travel_time=0.4, run_time=2.0, rate_func=smooth)`

Holds a button down along a path, as a pen does. The path is a list of points or a function from
0..1 to a point. The pointer first travels to the start for `travel_time` seconds (at most half
the run time), and `rate_func` shapes only the drawing.

Each frame moves the pointer `steps_per_frame` times and waits for the guest after each move.
Windows keeps only the latest pointer position, so without the wait an app sees a few corners
instead of a curve. More steps give a smoother line and a slower render.

```python
from art98.anim import *


class Line(Scene):
    desktop = Desktop(pointer=True)

    def construct(self):
        paint = Paint(at=(120, 40), size=(520, 480))
        self.add(paint)
        self.play(Click(paint.tool("pencil")))
        self.play(
            Stroke(
                [paint.canvas(40, 60), paint.canvas(360, 60), paint.canvas(200, 240)]
            )
        )
        self.pause(0.5)
```

### Menu

`Menu(window, *labels, step=0.45)`

Opens a window's menu with real clicks, and picks an item. It is a `Succession` of one `Click` per
label, `step` seconds each. Labels are matched in the live menu, ignoring case and `&` marks.

Windows only knows where a menu item is once its menu is open, so each click is aimed when its
turn comes. An unknown label raises `NotFound` (a `LookupError`) listing what is there.

![Menus and keys](../assets/gifs/menus-keys.gif)

Source: [menus_keys.py](../../recipes/scenes/gallery/menus_keys.py).

```python
from art98.anim import *


class WordWrap(Scene):
    desktop = Desktop(pointer=True)

    def construct(self):
        pad = Notepad(at=(120, 90), size=(300, 220))
        self.add(pad)
        pad.set_text("A line long enough to reach past the right edge of this window.")
        self.pause(0.5)
        self.play(Menu(pad, "Edit", "Word Wrap"))
        self.pause(1)
```

## Text and keys

There are two routes for text.

| | `TypeWithCursor` | `Keys`, `TypeKeys` |
| --- | --- | --- |
| Reaches | One known control | Whatever has the focus |
| Route | `WM_CHAR` through the bridge | QMP `send-key` to the guest's keyboard |
| Focus | Not needed | Needed |
| Works in | Notepad and Edit controls | Dialogs, games, the MS-DOS Prompt |
| Characters | cp1252 | US keyboard, printable ASCII, `\n`, `\t` |

Use `TypeWithCursor` when you can. Real keys take host time for each press.

### TypeWithCursor

`TypeWithCursor(target, text, *, run_time=None, rate_func=linear)`

Types into a Notepad or Edit control, one `WM_CHAR` per letter, so the real caret moves. The
default run time gives ten letters a second. `\n` starts a new line.

### UntypeWithCursor

`UntypeWithCursor(target, count, *, run_time=None, rate_func=linear)`

Deletes `count` letters from the caret, with Backspace.

```python
from art98.anim import *


class Retype(Scene):
    def construct(self):
        pad = Notepad(at=(120, 90), size=(480, 300))
        self.add(pad)
        self.play(TypeWithCursor(pad, "Today the computer wrote back."))
        self.play(UntypeWithCursor(pad, 11, run_time=0.8))
        self.play(TypeWithCursor(pad, "typed by itself."))
        self.pause(0.5)
```

### Keys

`Keys(*combos, run_time=None, rate_func=linear)`

Presses keys or chords, evenly over the run time. Each argument is one press, such as `"alt+tab"`,
`"shift+home"`, `"enter"` or `"f5"`. This is Windows 98: Notepad has no Ctrl+A, for one. The default gives 0.25 s a key. Names are QEMU's, plus `enter`,
`escape`, `space`, `del`, `win`, `pageup` and `pagedown`.

### TypeKeys

`TypeKeys(text, *, run_time=None, rate_func=linear)`

Types on the real keyboard, at 0.15 s a key by default. It raises `UsageError` for a character
the US layout can't type.

```python
from art98.anim import *


class RealKeys(Scene):
    def construct(self):
        pad = Notepad(at=(120, 90), size=(480, 300))
        self.add(pad)
        self.play(TypeKeys("Real keys: (1 + 2) = 3!"))
        self.play(Keys("shift+home", "del"))
        self.pause(0.5)
```

## Window state

These post `WM_SYSCOMMAND`, so Windows does what its own title bar buttons do. Each takes one
frame.

### Minimize, Maximize, RestoreWindow

`Minimize(window)` sends it to the taskbar. `Maximize(window)` fills the desktop.
`RestoreWindow(window)` brings it back. The same commands are `window.minimize()`,
`window.maximize()` and `window.restore()` for use between animations. Afterwards the prop holds
the place Windows gave the window, and `window.show` says which state it is in.

```python
from art98.anim import *


class States(Scene):
    def construct(self):
        pad = Notepad(at=(160, 110), size=(360, 240))
        self.add(pad)
        self.pause(0.5)
        self.play(Maximize(pad))
        self.pause(0.5)
        self.play(RestoreWindow(pad))
        self.pause(0.5)
        self.play(Minimize(pad))
        self.pause(0.5)
        self.play(RestoreWindow(pad))
        self.pause(0.5)
```

### Close

`Close(window, via=None, *, run_time=None, rate_func=None)`

`Close` is the only way a window ends. It ends the program through the prop's own ending (a
`WM_CLOSE`, a box's decline or chosen button, a screensaver stopping), waits for the window to
go, and takes the prop off stage. For Notepad that skips the save prompt. A window that goes any
other way (the X button, a menu's Exit, Alt+F4, a click on a dialog's button) raises
`ImplicitClose` at the next [tracking check](scene-api.md#tracking).

Without `via` it takes one frame and leaves the pointer alone. With `via`, a spot or a control,
the pointer glides there (run time 0.65 s) and shows the press, and the program ends on the
release. No mouse
button event reaches the guest. A control is drawn pressed with `BM_SETSTATE`. For a dialog
button, `Close(box, via=box.button("Yes"))` sends it `BM_CLICK`, so the box returns the real
answer and `box.answer` reads it. A `Screensaver` is ended by moving the pointer and putting it
back, so it claims the pointer; so does any `Close` with `via`.

If the window doesn't go (a save prompt came up), `GuestError` says so and names the window that
appeared.

```python
from art98.anim import *


class Goodbye(Scene):
    def construct(self):
        box = Dialog("Quit?", icon="question", buttons="yesno", at=(280, 200))
        self.add(box)
        self.pause(0.5)
        self.play(Close(box, via=box.button("Yes")))
        self.pause(0.5)
```

## Writing your own

Subclass `Animation`.

`Animation(target=None, *, run_time=None, rate_func=None)`

| Member | Meaning |
| --- | --- |
| `run_time` | Class default 1.0 s. |
| `rate_func` | Class default `smooth`. |
| `begin(scene)` | Once, at the start. Adds a `target` prop if it isn't on stage, and sets `self.scene`. |
| `interpolate(alpha)` | Each frame, with `alpha` after the rate function. Override this. |
| `update(progress)` | Each frame, before the rate function. It calls `interpolate`. Override this instead for timed stages. |
| `finish(scene)` | Once, at the end. |
| `claims` | Names only one animation may drive, such as `("pointer",)`. |
| `live` | `True` makes `play` follow the host clock. |

For something Windows does at once, subclass `Instant` and write `act()`. It runs once.

```python
from art98.anim import *

SW_HIDE, SW_SHOW = 0, 5


class Hide(Instant):
    def act(self):
        self.target.guest.user32.ShowWindow(self.target.hwnd, SW_HIDE)


class Blink(Animation):
    def interpolate(self, alpha):
        command = SW_HIDE if int(alpha * 6) % 2 else SW_SHOW
        self.target.guest.user32.ShowWindow(self.target.hwnd, command)


class Blinking(Scene):
    def construct(self):
        pad = Notepad(at=(200, 120), size=(320, 200))
        self.add(pad)
        self.play(Blink(pad, run_time=2, rate_func=linear))
        self.play(Hide(pad))
        self.pause(0.5)
```
