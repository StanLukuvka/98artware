# Design: shake-jump (three window motion helpers)

Requirements: `requirements.md` beside this file, with the owner's decisions of 2026-12-01 and
the answers of 2026-12-02 (section 11). Status: design, revised after the design review. The
new bases in section 7 need the owner's approval before any code (first task in `tasks.md`).

Read first: `docs/scenes/animations.md` ("prop.animate", "Teleport"), `docs/design/decisions.md`
(decision 1 real pixels, 2 framemd5, 19 lean first), `.kiro/specs/desktop-icons/design.md` (format).

## Overview

Three motions for a window, built from parts that already exist:

- `Hop` is an `Animation` whose `update` writes `y` from a fixed curve of progress.
- `Shake` is an `Animation` that writes `x` and `y` from a list of offsets drawn at `begin`.
- `Scatter` is an `Animation` that calls `Teleport`'s code path (`Teleport.act`) on the frame of
  each move.

No new base class. All three subclass `Animation` (`core/art98/base/animation.py`). The shared
change is a clash check on fields. Each motion declares the window fields it drives (`fields`),
and the check runs where the timing is already known: `AnimationGroup._check_overlaps` for a
group, and `Scene.play` for the animations of one `play`. There is no run-time registry. Pixels
still come from Windows: the helpers set `x`/`y`/`width`/`height` on the prop, and `Win.apply`
sends one `SetWindowPos` per frame when the place changed.

## 1. Where the code lives

| What | Where | Why |
| --- | --- | --- |
| `Hop`, `Shake`, `Scatter`, `hop_offset`, `SEED` | new `core/art98/actions/window/motions.py` | They drive a `Win` through `refresh`, `show` and `apply`. `base/` has no guest I/O (AGENTS.md), and `actions/window/` is the window family. |
| Base class | `Animation` (`base/animation.py`), directly | Decision 19. A window-only base would hold one check. |
| `fields` attribute | `Animation.fields` (class default empty), set on the motions and on `Teleport` | Plain name (owner answer 10). The check reads it. |
| Clash check | `check_field_clashes` and `fields_clash` in `base/animation.py`, called from `AnimationGroup._check_overlaps`, from `AnimationGroup.update` (for an `Animate` child), and from `Scene.play` | One home for the rule, next to the group check it extends. |
| Override refusal | `Animation.check_overrides` (section 6), called from `Scene.play` | Runs before any animation is changed. |
| Export | `actions/window/__init__.py` imports them, as it does `Teleport`; `anim/__init__.py` imports them from `..actions.window` and lists them in `__all__` in sorted order | The public names are the `art98.anim` names. `anim/__init__.py` was not read (section 12). |

## 2. The hop

### The curve

The curve is a function of `progress` in 0..1, the same value `play` passes on each frame
(`index / count * total`, divided by the hop's own run time, capped at 1). Phase edges are
fractions of the run time, so `run_time` stretches or shrinks every phase together (Requirement
2.3, decision 4):

| Phase | Progress | Length at 0.625 s |
| --- | --- | --- |
| rise | 0 to 0.4 | 0.25 s, 6 frames at 24 fps |
| hang | 0.4 to 0.6 | 0.125 s, 3 frames |
| fall | 0.6 to 13/15 (0.8667) | 4/15 of the run, 4 frames |
| landing | 13/15 to 1 | 2/15 of the run, 2 frames |

With `H` the height in guest px (default 30), `R(u)` the rise shape and `v`, `w` the local
progress of the fall and the landing:

```
R(u)  = (1 - e^(-4u)) / (1 - e^(-4))                    u in 0..1, fit to the reference rise
rise:    offset = H * R(p / 0.4)                        p <= 0.4
hang:    offset = H                                     0.4 < p <= 0.6
fall:    v = (p - 0.6) / (4/15)
         bounce on:  offset = H - (H + 4) * v^3.6        fits the reference fall, ends at -4
         bounce off: offset = H * (1 - v^3.2)            ends at 0
landing: w = (p - 13/15) / (2/15)
         bounce on:  offset = -4 * (1 - smoothstep(w))   -2 at the middle, 0 at the end
         bounce off: offset = 0
```

`smoothstep` is `base/rate_functions.py`, which was read. The 4 px dip is a fixed 4 guest px,
so it does not change with `height` (Requirement 2.5). Offsets are positive up. The window's y
is `rest_y - offset` on the guest, where `rest_y` is read at `begin`. Each frame writes
`target.y = rest_y - offset`, and `Win.apply` rounds it with `units.pixel` (`Box.rect` uses
`pixel`, which was read in `props.py`).

The power 3.6 is a least-squares-style pick over the three measured fall points (scaled to
30 px): the fit of `H - (H+4) v^p` to 29.32, 26.59, 18.41 at v = 0.25, 0.5, 0.75 is best near
p = 3.6, with residuals +0.45, +0.61, -0.48. The bounce-off power 3.2 gives +0.32, +0.14,
-0.36 against the same points. The rise uses one exponent: at a = 4 the residuals are -1.49,
0.00, +0.51, -0.20, +0.15 px at frames 1 to 5 (section 2.3 table).

These fits were computed by hand, because the shell was refused in this session. A test must
recompute them before the code is final (section 8).

### 2.2 Phase timing at 24 fps (the default)

Frames are `k / 15` of progress, `k` = 1..15, so frame `k` is at `k / 24` s.

### 2.3 Values at 24 fps, height 30 guest px

Reference = the measured video top edge, offset up from rest (video px, from the requirements),
times 30/44. The video lands above rest, so the landing is not compared. Deviation = ours minus
the reference.

| Frame | Phase | Ours, bounce on | Ours, bounce off | Reference scaled to 30 px | Deviation (on) |
| --- | --- | --- | --- | --- | --- |
| 1 | rise | 14.87 | 14.87 | 16.36 | -1.49 |
| 2 | rise | 22.50 | 22.50 | 22.50 | 0.00 |
| 3 | rise | 26.42 | 26.42 | 25.91 | +0.51 |
| 4 | rise | 28.44 | 28.44 | 28.64 | -0.20 |
| 5 | rise | 29.47 | 29.47 | 29.32 | +0.15 |
| 6 | rise | 30.00 | 30.00 | 30.00 | 0.00 |
| 7 | hang | 30.00 | 30.00 | 30.00 | 0.00 |
| 8 | hang | 30.00 | 30.00 | 30.00 | 0.00 |
| 9 | hang | 30.00 | 30.00 | 30.00 | 0.00 |
| 10 | fall, v=0.25 | 29.77 | 29.64 | 29.32 | +0.45 |
| 11 | fall, v=0.5 | 27.20 | 26.73 | 26.59 | +0.61 |
| 12 | fall, v=0.75 | 17.93 | 18.05 | 18.41 | -0.48 |
| 13 | fall, v=1 (last fall frame) | -4.00 | 0.00 | 1.36 | -5.36 |
| 14 | landing, w=0.5 | -2.00 | 0.00 | n/a (video lands above rest) | n/a |
| 15 | landing, w=1 | 0.00 | 0.00 | n/a | n/a |

Count: 15 frames at 24 fps, 19 at 30 fps and 38 at 60 fps (`frames(0.625, fps)`: 15, 19, 38).

Requirement 2.7 excludes frame 13 (the dip, decision 3) and the landing. Frames 1 to 12 are
within 1.5 px of the reference: the largest is frame 1 at -1.49. Each frame's rounding error is
at most 0.5 px (`pixel`), which satisfies Requirement 2.9.

### 2.4 Behaviour

- `fields` is `frozenset({"x", "y"})`, a class attribute, so the check sees it at construction.
- `begin`: `refresh()`, then the checks of Requirement 5.2 and 5.4 (a `Win` in `normal` show
  state). `rest_x` and `rest_y` are read from the prop. A `Hop` that begins after a `Teleport`
  of the same window in the same `play` is refused by the check (section 5), so `rest_y` is
  never read from the old place.
- `update(progress)`: overrides `Animation.update`, so no rate function runs. It writes
  `target.y` from `hop_offset(progress, height, bounce)`. `x` is not written.
- `x` is driven (for the clash check), but never written, so the left edge stays put.
- `finish`: `settle()` (inherited), which reads the place back once (Requirement 1.6).
- Hop does not clamp to the work area. A hop near the top edge can go up to `height` px past
  it (Requirement 2.10, owner answer 8).
- `Hop.__init__(target, *, height=30, bounce=True, **kwargs)` refuses a `rate_func` keyword
  with `UsageError`, the same message as the `play` refusal (section 6).

## 3. The shake

### Offsets

`count = max(1, frames(self.run_time, output_fps))`, where `run_time` is `duration` (default 0.6
s, so 14 frames at 24 fps, 18 at 30, 36 at 60). At `begin`, a private `random.Random(seed)`
draws, for each frame `1..count-1` in order, `x` then `y` (only the axes in `axes`), each as
`randint(-amplitude, amplitude)`. Frame `count` is `(0, 0)`, so the end is exactly at rest
(Requirement 4.2, decision 11).

### Edge reduction

Each offset is drawn first, then reduced to the work area: `dx` is clamped into
`[left - rest_x, right - rest_x - width]` and `dy` into `[top - rest_y, bottom - rest_y -
height]`, with `units.clamp`. Both bounds contain 0 when the window starts inside the work area,
so the rest place is always valid. `begin` refuses a window that starts outside the work area
(`UsageError`). Drawing before clamping keeps the random sequence independent of the place, so
the reduction does not change later offsets (Requirement 4.4).

### Behaviour

- `fields` is set in `__init__` from `axes`: `{"x"}`, `{"y"}` or `{"x", "y"}`.
- `update(progress)` is the default `Animation.update`, so the rate function applies:
  `interpolate(alpha)` sets the index `i = units.count(alpha, count)`, then `x`, `y` set to
  rest plus `offsets[i - 1]` for the axes in `axes` (index 0 means rest). With the default
  linear rate function, the index is exact when `Shake` is the longest animation of its play.
- `Shake`'s class `rate_func` is `linear`, not `smooth`, so the offsets are not bunched at the
  ends (assumption, section 11).
- `width` and `height` are not touched (Requirement 4.6).
- `Shake` accepts `run_time` (decision 22): a longer `run_time` gives more frames with the same
  amplitude, and the same seed gives the same offsets for the same count.

## 4. Scatter

### Building the move list

`Scatter(target, *, times=None, gaps=(0.13, 1.1), count=None, region=None, seed=SEED)`, with
`run_time` refused as a keyword (`UsageError`):

- With `times` (a list of seconds from the start of the helper): the list is the move list.
  `count` must be `None`, or `UsageError` is raised (owner answer 5). The times must be
  ascending, or `UsageError` is raised (Requirement 3.7). The first move is at time 0 or later.
- Without `times`: `count` is required, or `UsageError` (decision 19). `Random(seed)` draws
  `count` gap lengths `uniform(lo, hi)` from `gaps`. The move times are their running sums.
  The gap draws happen in `__init__`, so `run_time` is known when a `Succession` or a
  `LaggedStart` builds its spans (section 4.4).
- `run_time` is the last move time in seconds, unrounded (Requirement 3.9, owner answer 3).

Frames: each move time `t` is rounded once from the start, `f = max(1, units.frames(t,
output_fps))` (owner answer 4). The frame count of the helper is `n = max(1, frames(run_time,
output_fps))`. A pair of moves on one frame, or a gap that is under one frame at the scene rate,
is refused at `begin` with `UsageError` that gives the frame length (Requirement 7.3).

### Positions, drawn at begin

At `begin`, a fresh `Random(seed)` draws the gaps again (same first draws, so the same times)
and then each move's position. A position is the top left corner `(x, y)` of the window:

- The area is the work area, or `region` (guest px, `(left, top, right, bottom)`). A `region`
  must lie inside the work area, and the window must fit inside it (both `UsageError`).
- The corner box is `x` in `[left, right - width]`, `y` in `[top, bottom - height]`.
- The corner box must allow 60 px of travel along at least one side, `max(box width, box
  height) >= 60`, or `begin` refuses (`UsageError`: "the area leaves no room for moves 30 px
  apart"). This is the rule of Requirement 3.5 (owner answer 7).

The rest place is the first "previous" centre. Each position is drawn with `randint` in the box
and accepted when `hypot(x - px, y - py) >= 30` (`units.distance`, Requirement 3.4). Positions
are drawn inside the box, so a move never leaves the area.

### 4.2 The redraw rule and its limit

A draw that is closer than 30 px to the previous position is drawn again from the same
generator. The loop allows 1000 draws per move. The 60 px rule guarantees a valid point for any
previous position: along the side with at least 60 px of travel, one end of the box is at least
30 px from the previous position. So a valid point always exists. A random draw finds one with
high probability, and the 1000-draw limit is a loop bound. If it is reached, `begin` raises
`UsageError` that names the area. The worst case is a box 60 px long and 1 px thick, which
accepts about 2 of 61 draws per move, so the limit is reached with negligible probability.

### 4.3 Playing it

- `begin` builds the whole move list (positions and frames) before any frame is recorded, so a
  refusal happens before the video starts.
- `update(progress)`: `done = units.count(progress, n)`. Every move whose frame `f <= done` and
  not yet applied is sent with `Teleport(self.target, (x, y), aligned_edge=UL).act()`.
  `Teleport.act` runs `refresh`, `move_to` and `apply`, so each move is one `SetWindowPos`
  (only when the place changed, which it does by at least 30 px). No frame shows a place between
  two moves (Requirement 3.1).
  - When `Scatter` is the longest animation of its play, `progress * n` is exactly the frame
    index, so each move lands on its own frame.
  - When a longer animation sets the play's length, `progress` is the share of this helper's
    run time, and the moves are spread over the same share of the play. The frame of each move
    is then approximate by up to one frame (assumption, section 11).
- `finish`: sends any move still waiting, then `settle()`. The window stays at its last move
  (Requirement 3.8).
- `Scatter` drives `{"x", "y"}`, and never width or height (Requirement 3.6).
- A move with `Teleport` needs `show == "normal"`, checked at `begin` (Requirement 5.4).

### 4.4 Timing inside a group

`AnimationGroup` reads `run_time` at construction, in seconds, unrounded. A `Scatter` inside a
`Succession` is therefore placed by its unrounded last time, and its frames are computed at
`begin` at the scene rate. The difference from the rounded value is under one frame, and
`play` frames the total the same way it does for every animation.

## 5. The clash check on fields

### What each motion declares

`Animation.fields` is a frozenset of field names, empty by default, read at construction for
fixed motions:

| Motion | `fields` | Set when |
| --- | --- | --- |
| `Hop` | `{"x", "y"}` | class attribute |
| `Shake` | `{"x"}`, `{"y"}` or `{"x", "y"}` | `__init__`, from `axes` |
| `Scatter` | `{"x", "y"}` | class attribute |
| `Teleport` (in `commands.py`) | `{"x", "y"}` if `to`; `{"width", "height"}` if `size`; both if both | `__init__` |
| `MoveAlongPath` | `{"x", "y"}` | class attribute |
| `Animate` (in `base/animation.py`) | `None` until `begin`, then `frozenset(self._end)` (the fields that differ) | `begin` |

A motion with empty `fields` never clashes on fields. `None` means "not known yet", so the check
skips the pair until the `Animate` begins. A layout call that changes nothing drives nothing.

### The rule

Two motions `first` (earlier in the group's list, or in `play`'s argument list) and `second`
clash when all of these hold:

1. they have the same `target` (identity), and their `fields` share a name;
2. timing: with spans `(s, e)` in the group's time,
   - if both have positive length: `first.s < second.e` and `second.s < first.e`;
   - if one is an instant at time t (zero length): the other has `s <= t < e`, or the other is an
     instant at the same t;
3. not sequenced: the group is a `Succession`, and the instant comes before the other child.

Rule 3 keeps `Succession(Teleport, Hop)` legal (requirement 6.5). The Teleport acts in the
group's update before the Hop begins, so the Hop reads the new place. In any other group, and in
`play`, an instant that starts with another motion is refused even if the other motion begins
first, because `play` begins all its animations before the first frame.

`check_field_clashes(items, *, sequenced)` takes `(animation, start, end)` triples in list order
and calls `fields_clash` on each pair (earlier, later). The error text:

`"{A} and {B} both drive {fields} of {window}: put them in a Succession, or in separate play calls"`.
`A` and `B` are the class names, `{window}` is `target._name()` for a `Win`, else `repr(target)`,
and `{fields}` is the sorted common names.

### Where it runs

- `AnimationGroup._check_overlaps` runs in `__init__` (existing place). It checks every pair
  whose `fields` are both known, with spans from `self._spans`. `Succession` passes
  `sequenced=True`; `LaggedStart` and `AnimationGroup` pass `False`.
- `AnimationGroup.update` runs the late check when an `Animate` child is about to begin. It
  checks that child against every other child whose `fields` are known. The error is raised in
  the frame where the child begins. Frames recorded before that frame stay in the clip.
- `Scene.play` runs `check_field_clashes` on its animations after the `begin` loop and before
  the first frame. Every top-level animation starts at 0, so it is the same check as a group
  with lag 0 (`sequenced=False`). An `Animate` has begun by then, so its fields are known.
- `play` calls `check_overrides` before `_overrides` (section 6).

### Worked cases (one `play`, same window, unless noted)

| Pair | Result |
| --- | --- |
| `Hop` + `Animate(resize)` | allowed: fields `{x, y}` and `{width, height}` |
| `Hop` + `Shake` | refused on `x`, `y` |
| `Hop` + `Animate(shift)` | refused on `x`, `y` |
| `Shake(axes="x")` + `Animate(shift y)` | allowed: `{x}` and `{y}` |
| `Hop` on A + `Hop` on B | allowed: different targets |
| `Hop` + `Hop` in a `Succession` | allowed: spans do not overlap |
| `Hop` + `Teleport(to=...)` | refused on `x`, `y`: the Teleport is an instant inside the hop's span |
| `Teleport` then `Hop` in a `Succession` | allowed: the instant comes first in the Succession |
| `Hop` then `Teleport` in a `Succession` | allowed: the Teleport is at the hop's end |
| `Teleport` + `Teleport` (same window, same `to`) in one `play` | refused: two instants at the same time |

The writes of two allowed motions do not interfere: each sets its own fields on the prop, and
`_apply` runs once per frame, so `Win.apply` sends one `SetWindowPos` with both changes.

### Behaviour change for existing code

Before this change two `Animate` calls on one window in one `play` were allowed, whatever they
drove. Now two that drive a common field are refused. This is what Requirement 6 asks for, but
it can break a recipe that plays two shifts on one window together. The task list checks the
recipes (task 2).

## 6. Refusing rate_func for Hop, and play overrides

`Animation.check_overrides(*, run_time, rate_func)` is a no-op on `Animation`. `Hop` overrides
it to refuse `rate_func`, and `Scatter` refuses `run_time` and `rate_func` (decision 22).
`Scene.play` calls it for every animation given, before `_overrides` runs. That order matters:
`_overrides` sets attributes as it goes and restores them only in its `finally`, so a refusal
after the first assignment would leave the earlier animations changed. Refusing first means
nothing is modified.

`Hop.__init__` also refuses a `rate_func` argument with the same message, because the hop's
shape is fixed and `run_time` is the way to change its timing (Requirement 2.8). `Scatter`'s
constructor refuses a `run_time` argument the same way.

A group given `rate_func` in `play` shapes only the group's time (`_overrides` sets the
group's attribute, not its children's), so the hop inside it keeps its own shape. This matches
how `_overrides` works today.

## 7. Names

Checked modules in `docs/design/code-names.md`: `desktop.py`, `anim/scene.py`, `anim/setstate.py`.
`scene.py` changes only by calling `check_field_clashes` and `check_overrides`. It binds no new
name, so the code-names rules do not change there. `base/animation.py` is not a checked module.

| Name | Where | Base | Status |
| --- | --- | --- | --- |
| `SEED = 98` | `motions.py` | `SEED`, **new base** | Approved by the owner (2026-12-02). One seed for all three helpers (decision 24). 98 is the seed `dialog_storm.py` already uses. |
| `fields` | `Animation.fields`, and the parameter of `fields_clash` | none | Plain name (owner answer 10). |
| `check_field_clashes`, `fields_clash` | `base/animation.py` | none | Public bare names, not in `__all__`. |
| `hop_offset(progress, height, bounce)` | `motions.py` | none | Public function, bare name. |
| `Hop`, `Shake`, `Scatter` | `motions.py` | none | Public classes, bare. |
| `check_overrides` | `Animation` in `base/animation.py` | none | Public hook, bare. |

The run-time values are in seconds on the public names (`run_time`, `duration`); gap times are
`gaps` and `times`, in seconds.

## 8. Tests

### Unit tests (no VM)

Clash tests (`core/tests/test_anim.py`, beside the existing play tests) use `FakeGuest` and
`FakeSession`, and small test animations with set `fields` and spans. They cover:

- the three rule cases of section 5 (positive overlap, instant inside a span, two instants at one
  time) and the Succession exemption;
- `Hop` + `Animate(shift)` refused; `Hop` + `Animate(resize)` allowed, with one `play` that ends
  with the new size and the window's y back at rest;
- `Hop` + `Teleport` in one `play` refused, and the same pair in a `Succession` allowed;
- an `Animate` pair refused when the second begins, with the first frame already recorded (the
  frame count of the fake video is checked);
- two windows, and a `Succession` of two motions on one window, allowed;
- the error names the window, the field, and both animations.

New file `core/tests/test_motions.py` covers the helpers. It uses the same fakes:

- frame counts: hop 15, 19, 38 at 24, 30, 60 fps; shake 14, 18, 36 at the same rates.
- hop phase values at 24 fps: the table of section 2.3, to 0.01 px, for bounce on and off; the
  end at rest; the 4 px dip at frame 13 and the landing back to rest at frame 15; the recomputed
  fits (the exponent 4 of the rise, and 3.6 and 3.2 of the fall) match the values in section 2.3.
- `run_time` stretching: 1.25 s gives 30 frames at 24 fps with the same phase proportions.
- the hop's `rate_func` refusal, in the constructor and in `play(..., rate_func=)`, and that
  nothing is changed when `play` refuses.
- a hop near the top of the work area is not clamped and is not refused.
- shake: the end place is the rest place; the same seed gives the same offsets; offsets are
  within the amplitude; the edge reduction keeps the window inside the work area; `axes="x"`
  never changes `y`.
- scatter: list times put each move on the right frame; range gaps with the same seed give the
  same frames; each move is at least 30 px from the last; a region too small is refused; a
  region outside the work area is refused; a 60 px-short region is refused; a gap under one frame
  at 24 fps is refused with the frame length; `times` with `count` is refused; a `run_time`
  argument and a `run_time` or `rate_func` override are refused.
- the redraw loop: a region where the first draws are close still gives a valid move.
- `UsageError` cases: non-window target, minimized window, a `Scatter` list that is not
  ascending, two times on one frame, `amplitude <= 0`, an empty gap list, a height of 0 or less,
  and `min > max`.

### VM tests (`core/tests/test_stage.py`, marked `stage`)

- A hop on the real image at 24 fps: the window's top edge after each frame is read. Frames 1 to
  12 are within 1.5 px of the curve (the recorded edge, which is rounded to a pixel, may differ
  from the unrounded curve by up to 0.5 px). Frames 13 to 15 match the formula. The window ends
  at its rest place. How the edge is read per frame is decided in that task (section 12).
- A shake ends at rest on the guest (read back with `window_rect`).
- A scatter with a list of times: each move is one frame and the window's place changes only
  on the move frames.
- A hop and a resize `Animate` in one `play` on the guest.
- The tests release the VM at their end (`with attach()` or `booted`).

### Scene docs

`core/tests/test_anim_docs.py` runs every new `python` block in `animations.md`, each defining
exactly one `Scene`, and checks that `Hop`, `Shake` and `Scatter` appear in `animations.md`
(they are in `__all__`).

## 9. Docs

- `docs/scenes/animations.md`: a "Window motion" section with `Hop`, `Shake`, `Scatter`, the
  measured values (section 2.3 in short form), a link to `docs/design/inspiration.md` for where
  the motion comes from, the per-field rule with the worked cases of section 5, the `rate_func`
  refusal, the note that a hop near the top of the work area can go partly off it, and a "Frame
  rate" paragraph that says a `pause` is in seconds, and a 2-frame pause in an old scene is 2
  frames at the scene's rate (Requirement 7.4).
- `docs/scenes/scene-api.md`: a line under "Playing" that two motions on one window in one
  `play` must not share a field, and that a `Teleport` counts for the whole `play` (link to
  animations.md).
- `docs/glossary.md`: "Driven field", "Instant", and "Seed".
- `recipes/scenes/gallery/shake_jump.py` shows the three helpers. Its GIF and gallery entry
  come from `tools/render_all.py` when a VM is available. Not run here.
- `tools/check_docs.py` renders the samples on the real VM when the helpers ship (Requirement 8.4).

## 10. Files touched

| File | Change |
| --- | --- |
| `core/art98/actions/window/motions.py` | new: `Hop`, `Shake`, `Scatter`, `hop_offset`, `SEED` |
| `core/art98/actions/window/__init__.py` | export the three |
| `core/art98/actions/window/commands.py` | `Teleport.__init__` sets `fields` |
| `core/art98/base/animation.py` | `Animation.fields` and `check_overrides`; `fields_clash` and `check_field_clashes`; `AnimationGroup._check_overlaps` runs the field check; `AnimationGroup.update` runs the late check for an `Animate`; `Succession.sequenced`; `Animate.fields` set in `begin`; `MoveAlongPath.fields` |
| `core/art98/anim/scene.py` | `play` calls `check_overrides` before `_overrides` and `check_field_clashes` after the `begin` loop |
| `core/art98/anim/__init__.py` | import and `__all__` |
| `core/tests/test_motions.py` | new unit tests for the helpers |
| `core/tests/test_anim.py` | clash tests |
| `core/tests/test_stage.py` | VM tests |
| `docs/scenes/animations.md`, `scene-api.md`, `glossary.md` | section 9 |
| `recipes/scenes/gallery/shake_jump.py` | gallery scene |

## 11. Decisions at design review

The owner answered the design questions on 2026-12-02. Each answer is applied in the spec as
listed:

1. **Hop accuracy.** The curve is within 1.5 guest px of the measured shape, scaled to 30 px. The
   last fall frame and the landing follow decision 3 (Requirements 2.5 and 2.7).
2. **`run_time` on Scatter.** Decision 22 holds. `Scatter` refuses `run_time`, and Requirement
   1.1 has the note (section 4, section 6).
3. **Scatter's run time.** `Scatter` keeps its unrounded last time as `run_time`, and `play`
   rounds it (Requirement 3.9, section 4).
4. **Move frames.** Each cumulative move time is rounded once from the start, so gaps do not
   drift (Requirement 3.2, section 4).
5. **`times` with `count`.** Refused with `UsageError` (Requirement 3.3, section 4).
6. **Teleport clashes.** A `Teleport` clashes with any motion in the same `play` on a common
   field of the same window, not only on its frame. Hop reads its rest place at `begin`, so
   the old place would be used otherwise (Requirement 6.5, section 5).
7. **The 60 px rule.** Accepted, and it is Requirement 3.5 text (section 4).
8. **Hop near the top.** Not clamped and may go partly off the work area. The requirements and
   the docs say so (Requirement 2.10, section 9).
9. **Hop drives x and y.** Accepted in the check (Requirement 6.1, section 5).
10. **New bases.** `SEED` is approved (2026-12-02). `motions` is dropped, since the registry that
    needed it is gone. `fields` stays a plain name.

Changes from the design review that the owner did not ask for, to confirm:

- **Run-time registry dropped.** The first draft checked clashes at each motion's `begin`, with
  a registry on `Scene`. The owner asked for the check in `_check_overlaps` up front, and that
  works for fixed fields, so the registry is gone. Only `Animate` is checked late. The owner
  dropped the `motions` base it needed (2026-12-02).
- **Clash check reach.** The check runs in groups and in `play`. It does not cover `Close`, the
  pointer and keyboard actions, or other animations that have no `fields`.
- **Late clashes.** A clash involving an `Animate` in a group is found when it begins, so the
  frames before it are already in the clip. Raising before the next frame is recorded is what
  the design promises. Whether a render keeps or drops the partial clip is not read (section 12).
- **Shake's rate function.** `Shake` accepts `rate_func`, defaulting to linear. The owner did not
  answer this. Refusing it would be the other choice.
- **Scatter with a longer animation.** When another animation sets the play's length, moves fall
  on frames by share, up to one frame off. Scatter as the longest animation is exact.
- **Instant rule inside a group.** The Succession exemption (section 5, rule 3) is the design's
  reading of owner answer 6. Two instants at one time are refused in any group except as
  sequenced in a `Succession`.

## 12. Not verified

- **Shell.** The shell was refused for most of this session, and for the earlier revision.
  Nothing was run: no test, no lint, no Python.
- **Hop coefficients.** The exponent 4 of the rise, the exponent 3.6 and 3.2 of the fall, and the
  residuals in section 2.3 were computed by hand, to two decimals. A test must recompute them.
- **Reference scale.** The 30/44 scale is the requirement's rule. The video-to-guest scale is
  still a guess (requirements, "Not verified"). Video px are quantised to 1 px, which is about
  0.34 guest px.
- **Pointer and keyboard claims.** `actions/pointer.py` and `actions/keyboard.py` were not read.
  The claims check for them is assumed.
- **`Win.apply` one call per frame.** `win.py` was read: `_send` calls `place_window` only when
  the place changed. Whether `place_window` sends exactly one `SetWindowPos` (`win32.py`) was not
  read.
- **`DesktopSpace.check_rect`.** `space.py` was not read. `win.py` shows that `_send` uses only
  the size `check_rect` returns. Whether it can move a place is unchecked.
- **Group clash timing and partial output.** A late clash is raised in `update`, after earlier
  frames were recorded. What a render keeps when a `play` raises mid-way was not read
  (`output/recorder.py`, `renderer.py`).
- **Recipes.** Whether any recipe in `recipes/scenes/` plays two motions on one window, or two
  shifts, in one `play` (now refused) was not checked. Task 2 checks it.
- **`anim/__init__.py` and `actions/window/__init__.py`.** Not read in this pass. An earlier pass
  read `actions/window/__init__.py` and found it exports `Teleport` and `Win`.
- **Hop reading the frame count.** The VM test needs per-frame window positions. How to read them
  (a recorder hook, or pixel rows) was not decided, so the VM test in section 8 is not yet
  designed in detail.
- **No VM was run.** Nothing was rendered or measured on the guest.
