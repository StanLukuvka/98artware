# Requirements: shake-jump (three window motion helpers)

Status: requirements, accepted at the requirements review (2026-12-01) and revised with the
owner's answers to the design questions (2026-12-02). The design follows in `design.md`.

## Introduction

Scenes need three motions for a window, taken from the reference video that inspired art98
(see [docs/design/inspiration.md](../../../docs/design/inspiration.md), which says where this
motion comes from):

1. **A hop**: the window rises, hangs, falls and lands, with a short bounce on landing. Name:
   `Hop`.
2. **Random instant moves**: the window jumps to many places, each move in one frame, at times
   given by the scene or at irregular gaps that repeat for a given seed. Name: `Scatter`.
3. **A shake**: the window jitters around its place and ends where it started. Name: `Shake`.

Today a scene can do most of this with code it writes itself. The helpers add a named,
tested shape, exact frame timing, a seed, and a single animation that composes with `play`,
`AnimationGroup`, `Succession` and `LaggedStart`. The "What exists today" section says what
is already possible and what each helper adds.

Art98 draws nothing from Python. Every motion here is a real window moved by Windows through
`SetWindowPos`, so the output stays real (decision 1 in
[docs/design/decisions.md](../../../docs/design/decisions.md)).

## Measured reference (the hop)

Measured frame by frame from the reference video: 24 fps, 1280x720 video, one message box,
its top edge in video pixels. The left edge never moves. The video is scaled up from the
guest screen, so these numbers are video pixels, not guest pixels.

| Phase | Frames | Top edge (video px) | Offset from rest, up is positive |
| --- | --- | --- | --- |
| Rest | 1 | 245 | 0 |
| Rise | 6 | 221, 212, 207, 203, 202, 201 | 24, 33, 38, 42, 43, 44 |
| Hang | 3 | 201, 201, 201 | 44 |
| Fall | 4 | 202, 206, 218, 243 | 43, 39, 27, 2 |
| Land | 2 | 240, 239 | 5, 6 |

Step sizes: rise -24, -9, -5, -4, -1, -1 (fast first, slowing to the top). Fall +1, +4, +12,
+25 (slow first, then faster). The airborne part (rise, hang, fall) is 13 frames, which is
0.54 s at 24 fps.

In the video the box lands 6 px above its starting place (245 to 239), and the frame before
the landing is 4 px below the landing spot (243 against 239). The helper does not copy that
landing. Requirement 2 defines the helper's own landing, which ends at rest.

Scale to guest pixels: the video is 1280x720 and the guest modes are 4:3, so the vertical
scale is probably 720/480 = 1.5 (not verified, see "Not verified"). At 1.5, 44 video px is
about 29 guest px, which is close to the owner's default of 30 guest px. Requirements use
guest pixels throughout. The reference offsets scaled to a 30 guest px hop are 16.36, 22.50,
25.91, 28.64, 29.32, 30 for the rise, and 29.32, 26.59, 18.41, 1.36 for the fall.

Random moves, from the same video (video px): left edge 403, 602, 364; top edge 239, about
110, 251. Moves range from a 40 px nudge to about 280 px. Gaps between moves run from about
0.13 s to 1.1 s, irregular, probably timed to a beat. The old copy stays for 1 or 2 frames
after a move in the video. That is the reference's Windows repaint and is not a requirement.
art98 already repaints a window after a move (`win.py`, `_send` calls
`win32.place_window`, which repaints), so no ghost frame is expected on the guest.

## What exists today

Checked by reading the named code. Nothing was run (see "Not verified").

| Need | Available now | What the helper adds |
| --- | --- | --- |
| Hop | `Animate` (`win.animate.shift(...)`) with a custom `rate_func` that goes above 1 or below 0. `Animate.interpolate` passes the rate function's output to `units.lerp`, which does not clamp (`base/animation.py`, `base/units.py`), so the window moves past its end and back. Built-in rate functions stay in 0..1 (`base/rate_functions.py`; `smooth` clamps), so this needs a custom one. `MoveAlongPath` is the other route: its `along` function clamps the input with `clamp(t, 0.0, 1.0)`, so it cannot run past the ends of its path, and a bounce needs a path point beyond rest. A hand-written `Animation` subclass can set `x`/`y` in `interpolate`. `Win._send` passes the window's rect to `DesktopSpace.check_rect` and uses only the size it returns (`actions/window/win.py`). `base/space.py` was not read, so whether `check_rect` ever moves a position is unchecked. | The measured shape by default, phase timing in seconds, a height option, a bounce that can be turned off, a refusal of a `rate_func` override, and a refusal of a second motion on the same window. A hop with an overshooting rate function works today only if the scene writes that function itself and gets the shape right by hand. |
| Random instant moves | A loop of `self.play(Teleport(win, (x, y)))` with `self.pause(...)` between moves, and a `random.Random(seed)` in the scene. `Teleport` is an `Instant` that moves in one frame (`actions/window/commands.py`). `dialog_storm.py` already seeds a loop this way (`random.Random(98)`). | One animation instead of a loop, a seed argument, a placement rule (on the work area, minimum distance), a gap list or range, and composition in `play`/`Succession`. |
| Shake | A hand-written `Animation` subclass with a sine or noise offset in `interpolate`, and a return to the start. | Named options, a seed, a guarantee that the window ends exactly where it started, and the refusal of a second motion on the same window. |

Lean first (decision 19) applies. The owner asked for these helpers, so this spec proposes
them. The loop-based version is the baseline a helper must beat on clarity, not on speed.

## Existing parts the helpers rely on

- `Animation` (`base/animation.py`): `run_time` (class default 1.0 s), `rate_func` (class
  default `smooth`), `play(..., run_time=, rate_func=)` overrides both for that call only,
  for every animation given (`_overrides` in `anim/scene.py`). `play` gives `progress` exactly
  1 on the last frame, then `finish`, which calls `settle` on a window target. A `Box` target
  that is not a window, and `None`, have no `settle`, so `finish` does nothing for them.
- `Instant`: `run_time` 0, one `act()` on the first frame. `Teleport` is an `Instant`, and its
  `claims` are copied from its target.
- `AnimationGroup`, `Succession` (`lag_ratio` 1), `LaggedStart` (`lag_ratio` 0.05 default).
  A child's `begin` runs when its turn comes. Children that share a `claims` name and overlap
  in time raise `UsageError` (`AnimationGroup._check_overlaps`). Its spans are computed at
  construction from each child's `run_time`.
- `Scene.play` runs `_check_claims` on its own arguments: two top-level animations with the
  same claim name raise `UsageError`. It does not look inside groups or check timing.
- `Box` layout methods (`base/props.py`): `shift`, `move_to`, `center`, `to_edge`,
  `to_corner`, `next_to`, `resize`, `set_rect`, `scale`. `Animate` (`prop.animate`) only
  allows names in `Box.LAYOUT`.
- Frames: `units.frames(seconds, fps)` is `pixel(seconds * fps)`, rounded half up. `play`
  uses `max(1, frames(total, output_fps))` frames and sets each frame's progress from
  `index / count * total`, then divides by each animation's own length, capped at 1.
- `Scene.output_fps` is 30 by default. The reference recipe sets 24 (`dialog_storm.py`).
- Placement: `Win._send` sends `SetWindowPos` only when the place changed, and `settle` reads
  the place back at the end of an animation.
- Claims today: `Box.claims` is `()`, and `Win` does not set `claims` (checked in
  `base/props.py` and `actions/window/win.py`). `Animate` and `Teleport` copy their target's
  claims, so for a window they are always empty. `Close` sets `("pointer",)` only when it has a
  `via` or its target is a `Screensaver` (`actions/window/commands.py`). The pointer and
  keyboard actions were not re-read, so their claims are assumed. So nothing stops two
  motions on one window today, and Requirement 6 needs new code.
- Pixels are rounded with `base/units.py` `pixel()`, not Python's `round`.
- `Dialog` (`actions/programs/dialog.py`) subclasses `Win`, so it has the same placement and
  `Animate` path as a `Win`. This was read in the earlier pass, not in this one.
- Tests stand in for the guest with `FakeGuest`, `FakeVM`, `FakeSession` and `FakeVideo` in
  `test_anim.py` (AGENTS.md, "Tests"). All four exist there.

## Glossary

- **Window target**: a `Win` or a subclass, such as `Dialog`, `Picture` or `Notepad`.
- **Rest**: the place the window has when the helper starts.
- **Phase**: rise, hang, fall, land (hop only).
- **Seed**: an integer that fixes every random choice of one helper call. Same seed, same
  frames.
- **Work area**: the screen minus the taskbar when it is shown (`scene.work_area`).
- **Guest pixel**: one pixel of the guest's 640x480, 800x600, 1024x768 or 1280x1024 screen.
- **Driven field**: one of a window's four fields (x, y, width, height) that a motion writes
  during its run. Two motions that drive a common field cannot share a `play` (Requirement 6).
- **Instant**: a motion with zero run time, such as `Teleport`. It acts on one frame, and
  Requirement 6.5 says how it clashes with the motions around it.
- **Video pixel**: one pixel of the reference video. Not a unit art98 uses.

## Requirements

### Requirement 1: What the three helpers share

**User story:** As a scene author, I want the three motions to behave the same way as the
other animations, so that I can use them with `play`, groups and `run_time` without learning
new rules.

#### Acceptance criteria

1. WHEN a helper is given to `play`, THE helper SHALL be an `Animation` that accepts
   `run_time`, and `play` SHALL override it for that call only, as it does for every other
   animation. Two helpers refuse the override: `Hop` refuses a `rate_func` (Requirement 2.8),
   and `Scatter` refuses `run_time` and `rate_func`, because its length comes from its times
   (Owner decision 22). `Shake` accepts `run_time`.
2. WHEN a helper is built, durations SHALL be in seconds. THE frame count SHALL come from
   `units.frames`, so the same helper at a different `output_fps` keeps its duration and
   changes only its frame count. Example: the default hop is 0.625 s. It takes 15 frames at
   24 fps, 19 at 30 fps and 38 at 60 fps.
3. THE helpers SHALL draw nothing on the host. A position is sent to the guest through the
   window's `move_to` or `x`/`y`, and `Win` sends it with `SetWindowPos`.
4. WHEN a helper's random choices are made, THE choices SHALL come from a private
   `random.Random(seed)`, where `seed` is an argument of that helper call (Owner decision 6).
   A helper SHALL NOT read a clock, the global `random` state, or an id. Two renders of the
   same scene SHALL give the same frames (checked by comparing `framemd5` of two renders, as
   decision 2 describes).
5. WHEN a helper's arguments are wrong (a negative duration, an amplitude of 0 or less, an
   empty gap list, a height of 0 or less, a target that is not a window, a range where the
   minimum is above the maximum), THE helper SHALL raise `UsageError` with a message that says
   what to change.
6. WHEN the animation ends, THE window SHALL be read back once (`settle`), so a place the
   guest did not give is reported, as for every other move.
7. WHEN helpers are on different windows in one `play` (for example hops on three boxes),
   THEY SHALL run together with no error.
8. WHEN two animations in one `play` drive the same field of the same window in overlapping
   time, THE scene SHALL raise `UsageError` that names the window, the field and the two
   animations. A window has four fields: x, y, width and height. Each motion says which fields
   it drives (Requirement 6.1). The check is NEW code. Today `Win` has no claims, so the existing
   claims check cannot see two motions on one window (see "What exists today"). The check is
   per window and per field, so two windows moved in one play do not clash, and two motions on
   one window that drive different fields do not clash either. The existing claims mechanism
   takes names, not windows or fields, so it does not do this check (the pointer and keyboard
   claims stay as they are).
   The check runs before the first frame of the play is recorded, except that a pair with an
   `Animate` inside a group is checked when that `Animate` begins, which is still before its
   own first frame (Requirement 6.6).
   Note: this refuses two motions on one window in one `play` that share a field, such as an
   `Animate` and a `Teleport` that both move it. Requirement 1.9 tells the author what to do
   instead. The recipes were not checked for this pattern (see "Not verified").
9. WHEN two motions on one window are sequenced (a hop, then a shake, in a `Succession` or in
   separate `play` calls), THEY SHALL run with no error (Owner decision 15).
10. WHEN a helper is used inside `AnimationGroup`, `Succession` or `LaggedStart`, THE helper
    SHALL start when its turn comes, as `Click` does, and its random sequence SHALL NOT depend
    on when it starts (its seed fixes it).
11. THE helpers SHALL have a sample in `docs/scenes/animations.md` that runs in
    `test_anim_docs.py`, and a name in `art98.anim.__all__` that appears in `scene-api.md` or
    `animations.md`. A gallery scene and GIF SHALL show each helper, under
    `recipes/scenes/gallery/` (see `CONTRIBUTING.md`, "Which tests a change needs").
12. THE helpers SHALL keep their durations and amplitudes in seconds and guest pixels at any
    `output_fps` (Requirement 6).

### Requirement 2: The hop

**User story:** As a scene author, I want to make a window hop with the timing of the
reference, so that the hop reads like the video, and the window ends where it started.

#### Acceptance criteria

1. WHEN a hop runs, THE window's left edge SHALL stay at the same guest pixel on every frame.
2. THE hop SHALL have four phases in this order: rise, hang at the top, fall, and landing.
   Rise and fall use the shapes in the measured reference: rise fast then slowing, fall slow
   then faster. Each phase's share of the time is fixed (Requirement 2.3).
3. THE default hop SHALL be 15 frames at 24 fps, which is 0.625 s: rise 6 frames (0.25 s), hang
   3 frames (0.125 s), fall 4 frames (about 0.167 s) and landing 2 frames (about 0.083 s). The
   hang is 3 frames at the top. A run time given to the hop stretches or shrinks all four
   phases together, so the phase proportions stay the same (Owner decision 4).
4. THE hop's height SHALL be an option in guest pixels, with a default of 30 guest px (Owner
   decision 2). A height of 0 or less is refused (Requirement 1.5).
5. THE fall SHALL pass 4 guest px below rest on its last frame, and the landing SHALL then
   settle back to rest (Owner decision 3). The 4 px is fixed. It does not scale with the
   height. This dip is the one place the hop leaves the measured shape, and Requirement 2.7
   excludes it. The bounce is on by default. An option SHALL turn it off (Owner decision 3).
   With the bounce off, the fall ends at rest and the two landing frames hold the window at
   rest, so the hop keeps its length of 0.625 s (Owner decision 18).
6. WHEN a hop ends, THE window SHALL be back at its rest place, to the pixel, on the last frame.
7. WHEN the hop runs at 24 fps with the default height, THE window's top edge on each rise,
   hang and fall frame, except the last fall frame, SHALL be within 1.5 guest px of the
   reference shape scaled to the chosen height (30/44 of the measured video offsets at the
   default). The last fall frame and the landing are not compared with the reference. They
   follow Requirement 2.5. The curve is compared before pixel rounding (Requirement 2.9). The
   VM check runs with `art98 render` and a frame dump (a VM test). Units: the offsets are
   guest px, and the video offsets are converted before comparing.
8. A `rate_func` given to a `Hop`, either when it is built or in `play(..., rate_func=)` when
   a `Hop` is among the animations, SHALL raise `UsageError` that says the hop's shape is
   fixed and that `run_time` is the way to change its timing (Owner decision 4).
9. Positions SHALL be rounded with `units.pixel()` on each frame. No frame SHALL differ from
   the rounded value of its own offset by more than 1 px.
10. WHEN a hop starts near the top of the work area, THE hop SHALL NOT clamp it. The window
    may go partly off the work area by up to its height (Owner answer 8). THE helper SHALL NOT
    refuse such a hop. The docs SHALL say so.

### Requirement 3: Random instant moves (`Scatter`)

**User story:** As a scene author, I want a window to jump to many places, one move per
frame, at times I choose or at a repeatable random gap, so that the window jumps in time with
a beat.

#### Acceptance criteria

1. EACH move SHALL take one frame. No frame SHALL show a position between two moves. The move
   SHALL be done by `Teleport`'s own code path (`Teleport.act`), or by an equivalent single
   `apply`, so the window is placed once per move.
2. THE gaps between moves SHALL come from one of two sources. A list of exact times in seconds
   from the start of the helper is one source. A random gap range `(min, max)` in seconds, drawn
   with the seed, is the other. When a list is given, the list wins and the range is ignored
   (Owner decision 7). Each move time is the running sum of the gaps, in seconds. Each move's
   frame is its time rounded once from the start of the helper, with `units.frames`, so the
   rounding does not add up over many moves (Owner answer 4). A move at time 0 is on frame 1.
   The shortest gap a helper accepts is one frame, and the default range is the measured 0.13 s
   to 1.1 s.
3. WHEN the random range is used, THE number of moves SHALL come from a `count` argument, which
   is required then (Owner decision 19). A list of times gives the number of moves itself. A
   list of times given together with `count` SHALL raise `UsageError` (Owner answer 5).
4. EACH move SHALL land the window at least 30 guest px from where it was before the move,
   measured between the centres (Owner decision 8).
5. EACH move SHALL keep the whole window inside its area. The area is the work area, or a
   region the scene passes as a rectangle in guest pixels (Owner decision 8). A region that is
   not inside the work area, or that is smaller than the window, is refused with `UsageError`
   (Owner decision 20). A move that would leave the area, or that is shorter than 30 px, SHALL be
   drawn again from the same seed, not clamped to the edge. The moves are drawn from the area
   of allowed top-left corners. That area must allow 60 px of travel along at least one side,
   so a move 30 px or more away always exists. A region or work area that does not allow it is
   refused with `UsageError` (Owner answer 7). The redraw count has a limit, so a valid area
   always gives a move.
6. THE window's size SHALL NOT change during the moves (Owner decision 9). `Scatter` takes no
   size argument.
7. WHEN the list of times is used, THE helper SHALL raise `UsageError` if the times are not
   in ascending order, or if two move onto the same frame. A gap shorter than one frame at the
   scene's rate is refused as Requirement 7.3 says.
8. THE helper SHALL end with the window where its last move put it. The window does not
   return to its start (Owner decision 8).
9. THE helper's `run_time` SHALL be the time of its last move in seconds, unrounded, set when
   the helper is built, so a group can place it. `play` rounds that time to frames, as it does
   for any animation (Owner answer 3).
10. THE helper SHALL NOT move any window that is not its target.

### Requirement 4: The shake

**User story:** As a scene author, I want a window to jitter for a short time and end where
it started, so that a shock or a rumble reads on screen.

#### Acceptance criteria

1. WHILE the shake runs, THE window SHALL move around its rest place by an offset no larger
   than the amplitude in each axis, in guest pixels. Offsets are whole pixels.
2. THE shake SHALL end with the window at its rest place, to the pixel, on the last frame. The
   end is an exact return, not a decay (Owner decision 11).
3. THE shake SHALL take these options, with the defaults the owner confirmed (Owner decision
   10): `amplitude` (guest pixels, default 3), `duration` (seconds, default 0.6), and `axes`
   (`"x"`, `"y"` or `"xy"`, default `"xy"`). Every frame gets a new offset (Owner decision 10),
   so there is no step option. `seed` is an argument with a fixed default (Owner decision 6).
4. THE offsets SHALL come from the seeded generator. The same seed SHALL give the same offsets
   on every render.
5. THE shake SHALL NOT move the window outside the work area. An offset that would do so is
   reduced to fit, and the reduction is the same on every render (Owner decision 21).
6. THE shake SHALL NOT change the window's size.
7. THE shake SHALL keep its amplitude and duration in guest pixels and seconds. It SHALL NOT
   depend on `output_fps` except through the frame count.

### Requirement 5: What a window can be

**User story:** As a scene author, I want to know which props the helpers accept, so that I
do not have to find out from a failed render.

#### Acceptance criteria

1. THE three helpers SHALL accept `Win` and its subclasses, including `Dialog` (the reference's
   message boxes), `Picture` and `Notepad` (Owner decision 12).
2. A plain `Box` that is not a window SHALL be refused, with a `UsageError` that says the
   helper needs a window (Owner decision 12).
3. A `DesktopIcon` (see `.kiro/specs/desktop-icons/requirements.md`) SHALL NOT be accepted by
   `Hop`, `Shake` or `Scatter`. Desktop icons are out of scope for all three (Owner decision 13).
   The desktop-icons spec says an icon moves in one frame only and has no `animate` (its
   Requirement 3.4). Refusing every target that is not a `Win` (Requirement 5.2) covers it.
4. WHEN a helper is given a window that is minimized or maximized, THE helper SHALL raise
   `UsageError` that says to restore it first, because a minimized window has no place to
   move. Today nothing refuses this: `Win._send` skips a minimized window, and `settle` does
   nothing for a window that is not normal. This check is new.

### Requirement 6: Two motions on one window (new check)

**User story:** As a scene author, I want an error when two motions write the same field of one
window in the same `play`, so that I do not get a silent mix of two sets of positions, and a
move and a resize of one window can still share a `play`.

#### Acceptance criteria

1. WHEN one `play` contains two animations that drive the same field of one window at
   overlapping times, THE scene SHALL raise `UsageError`, as Requirement 1.8 says. Each motion
   says which of the window's fields it drives:
   - a place motion (`Hop`, `MoveAlongPath`, `Scatter`, and `Teleport` with `to`) drives x and y;
   - a size change (`Teleport` with `size`) drives width and height;
   - `Shake` drives x and y for the axes it moves (`"x"` drives x, `"y"` drives y, `"xy"` both);
   - `Hop` drives x and y, although it writes only y, because a move `Animate` on the same
     window would otherwise go unnoticed (Owner answer 9);
   - `Animate` drives only the fields that differ at begin: a `shift` drives x and y, a
     `resize` drives width and height, and a call that changes nothing drives nothing.

   So a hop and a resize `Animate` on one window are allowed in one `play`. A hop and a shake,
   or a hop and a move `Animate`, are refused. `Animate`'s driven fields are known only at
   `begin`, when the end state is worked out, so its pairs are checked when it begins
   (Requirement 6.6). The check covers animations inside a group that is given to `play`.
2. Sequenced motions on one window are allowed (Requirement 1.9). Two motions overlap when one
   begins before the other has finished. Inside a `Succession`, two children that do not
   overlap in time SHALL NOT be refused.
3. THE error SHALL name the window, the field, and the two animations, and SHALL say what to
   do: put the motions in a `Succession`, or in separate `play` calls.
4. THE check SHALL be per window and per field. It SHALL NOT change the behaviour of two motions
   on different windows, or of two motions on one window that drive different fields.
5. A zero-length motion, such as `Teleport`, SHALL clash with any other motion in the same
   `play` that drives a common field of the same window, not only during its one frame (Owner
   answer 6). Hop reads its rest place when it begins, before a `Teleport` acts, so a hop and a
   teleport of one window in one `play` would start from the old place. The rule is:
   - an instant at time t clashes with a motion that starts at or before t and ends after t;
   - two instants at the same time clash;
   - inside a `Succession`, an instant that comes before another child does not clash with
     that child, because the child starts after the instant has acted (sequenced motions,
     Requirement 6.2).
6. THE check for a pair with an `Animate` SHALL run when the `Animate` begins, because its
   driven fields are unknown before then. Every other pair is checked before the first frame of
   the play. A clash found when an `Animate` begins inside a group SHALL raise before the
   frame on which it begins is recorded. Frames recorded earlier in that play are not undone.
7. THE pairs of this check SHALL be checked up front for motions with fixed fields, in the
   same place as the existing group check (`AnimationGroup._check_overlaps`).

### Requirement 7: Frame rate

**User story:** As a scene author with a 30 or 60 fps scene, I want the motions to keep their
real timing, so that a hop looks the same in any video.

#### Acceptance criteria

1. THE hop, the random moves and the shake SHALL keep their durations in seconds at any
   `output_fps`. The number of frames changes with the rate.
2. THE hop's shape SHALL be sampled at each output frame from a curve in seconds, so the phases
   keep their place in time. At 30 fps the default hop has 19 frames; at 60 fps, 38.
3. A random-move gap shorter than one frame at the scene's rate SHALL be rejected with a
   `UsageError` that gives the frame length. At 24 fps one frame is 0.042 s, so the 0.13 s
   minimum gap is 3 frames; at 60 fps it is 8.
4. THE docs SHALL say that a `pause` of 2 frames in an old scene is 2 frames at the scene's
   rate, not a fixed time (the `dialog_storm` recipe does this with `FRAME = 1/24`).

### Requirement 8: Documentation and tests

**User story:** As a contributor, I want the new helpers tested and documented the way the
other animations are.

#### Acceptance criteria

1. Unit tests SHALL run on the stand-in guest in `test_anim.py` (`FakeVM` and `FakeGuest`, as
   AGENTS.md names them) and cover: each helper's frame count at 24, 30 and 60 fps; the hop's
   phase values at 24 fps, including the 4 px fall and the return to rest; the bounce-off
   option; the hop's `rate_func` refusal; the shake's end place; the random moves' seed
   repeatability; the minimum move and the redraw rule; the `UsageError` cases in each
   requirement above; and the overlap check in Requirement 6, including the allowed pair of a
   hop and a resize `Animate` on one window in one `play` (no error, and the window ends with
   its new size and its place at rest), and the instant rule of Requirement 6.5.
2. A VM test SHALL run each helper on the real image, marked `stage`, and release the VM at its
   end (see `CONTRIBUTING.md`, "Writing tests").
3. The docs SHALL describe the helpers in `docs/scenes/animations.md` with the measured values
   and a link to `docs/design/inspiration.md` for where the motion comes from. They SHALL say
   that a hop near the top of the work area can go partly off it (Requirement 2.10).
4. The scene layer rule in `scenes-and-docs` applies: `tools/check_docs.py` runs the sample on
   the real VM when the helpers ship.

## Owner decisions

Answers given on 2026-12-01. The old question number is in brackets.

1. [Q1] Names: `Hop`, `Shake`, `Scatter`.
2. [Q2] Hop height: default 30 guest px, and it is an option.
3. [Q3] Landing: the window falls past its rest place by 4 guest px, below it, then settles
   back to rest. The bounce is on by default and can be turned off. The owner also said the
   video lands 6 px above the start (245 to 239) and that the 4 px overshoot is below that
   landing spot (243 against 239), and that the helper ends exactly where it started. The
   wording "past its rest place" and "below the landing spot" give different depths, and
   the rest-place wording is used here.
4. [Q4] `run_time` may stretch or shrink a hop, keeping the phase proportions. A `rate_func`
   override on `Hop` is refused with `UsageError`.
5. [Q5] The default hop is 15 frames at 24 fps (rise 6, hang 3, fall 4, land 2), 0.625 s.
6. [Q6] Each helper takes `seed=`, with a fixed default, so a render is the same every time.
   There is no scene-wide seed.
7. [Q7] Scatter timing: a list of exact times, or a random gap range. When a list is given,
   it wins.
8. [Q8] Scatter lands anywhere on the work area, or inside a region the scene passes. The
   minimum move is 30 guest px. A move that would leave the area is drawn again from the same
   seed, not clamped. The window stays where its last move put it.
9. [Q9] No size changes.
10. [Q10] Shake defaults: amplitude 3 px, 0.6 s, axes `"xy"`, a new offset every frame.
11. [Q11] A shake ends exactly at rest.
12. [Q12] Windows only.
13. [Q13] Desktop icons are out of scope for all three helpers.
14. [Q14] A hop and a shake on one window in the same `play` are refused. This needs new code
    (Requirement 6). It also covers `Animate`, `MoveAlongPath`, `Teleport` and the new helpers.
15. [Q15] Separate helpers, played in order, with `Succession` or separate `play` calls.
16. [Q16] Seconds-based timing at any frame rate.
17. [Q17] No delay to imitate the old copy.
18. **Bounce off.** The fall ends at rest and the landing frames hold the window at rest, so
    the hop still takes 0.625 s.
19. **Scatter count.** With a random gap range, the number of moves is given by `count`, which
    is required in that case.
20. **Scatter region.** A region must lie inside the work area and must be at least as big as
    the window, or it is refused.
21. **Shake clamp.** An offset that would leave the work area is reduced to fit, as the earlier
    draft said. Accepted at the requirements review (2026-12-01).
22. **Rate function on Shake and Scatter.** Shake accepts `run_time`, which stretches or
    shrinks it. Scatter takes its length from its timing, so it refuses both `run_time` and
    `rate_func` overrides. Accepted at the requirements review (2026-12-01).
23. **Scatter maximum move.** No maximum length is set. The region bounds the moves. The
    reference's largest move (about 280 video px) is a fact about the reference, not a limit.
24. **Seed default.** Each helper's `seed` defaults to one named constant, the same for every
    call. The value is chosen in the design.

Corrections to the earlier "What exists today" table, from the owner's review: `Animate`
does not clamp, so a custom rate function already overshoots. Hop's value is the measured
shape, the bounce, and the refusals (Requirements 2 and 6).

Answers to the design questions, given on 2026-12-02 (the design's section 11, answered at
design review):

- Hop accuracy: Requirements 2.5 and 2.7 say that the curve is within 1.5 guest px of the
  measured shape, except the dip and the landing, which follow decision 3.
- Requirement 1.1 and decision 22 agree: `Scatter` refuses `run_time`.
- `Scatter` keeps its unrounded last time as its `run_time`, and `play` rounds it (Req. 3.9).
- Each cumulative move time is rounded once from the start (Req. 3.2).
- `times` with `count` is refused with `UsageError` (Req. 3.3).
- A `Teleport` clashes with any motion in the same `play` on a common field, not only on its
  frame (Req. 6.5).
- The 60 px travel rule is part of Requirement 3.5.
- A hop near the top of the work area is not clamped (Req. 2.10).
- Hop drives x and y in the check (Req. 6.1).
- New base `SEED` approved by the owner (2026-12-02); `motions` dropped (design section 7).

## Out of scope

- Animated desktop icons (`docs/design/decisions.md`, section 10). The owner decided this for
  all three helpers (Owner decision 13).
- Audio and any sound tied to the motion (decision 10).
- Tying the motion to a beat in the output file. The scene author writes the gap times.
- Visual effects such as blur or scanlines (post-processing, not art98; see the inspiration
  notes, blocks B15 and B16).
- Changes to `Teleport`'s behaviour. `Scatter` may call its code path, and `Teleport` stays as
  it is (its only change is the `fields` attribute the check reads).
- A new `rate_func` family. The hop uses its own shape.
- A delay to imitate the old copy in the reference (Owner decision 17).
- Close, Click and the pointer and keyboard actions in the field check. They keep the claims
  check and have no fields, so a `Close` of a window that a hop moves is not refused by this
  spec.

## Not verified

- **Shell access.** The shell was refused for this revision and for the earlier one, so no
  test, lint or Python run was done. The steering folders and the `.kiro/specs/` listing were
  not checked again in this revision.
- **Read in this revision.** `actions/window/commands.py` (all of it), `anim/scene.py` (the
  `play`, `_check_claims`, `_overrides`, `add`, `remove` and `_apply` parts), `base/animation.py`,
  `base/units.py`, `base/props.py`, `base/rate_functions.py`, `base/vectors.py`,
  `actions/window/win.py`, and the fakes in `core/tests/test_anim.py` (lines 1 to about 360).
- **Not read.** `base/space.py` (so the `check_rect` claim is unchecked), `actions/pointer.py`,
  `actions/keyboard.py`, `actions/programs/dialog.py` (earlier pass only), `win32.py` (so
  `place_window` sending one `SetWindowPos` is unchecked), `output/recorder.py`,
  `renderer.py`, `anim/__init__.py`, and every recipe in `recipes/scenes/`. Whether any recipe
  plays two motions on one window in one `play` (Requirement 6 would refuse it) was not checked.
- **Hop by `Animate` and a custom rate function.** Reasoned from `animation.py`, `units.py` and
  `win.py`. Not run, so the claim that the window reaches the overshoot on the guest is
  unproven until a test or a VM run shows it.
- **Video-to-guest scale.** The 1.5 vertical scale is a guess from 720/480. The reference's
  horizontal scale is unknown. Every guest-pixel figure above depends on it.
- **No VM was run.** Nothing here was rendered or measured on the guest.
- **Tests.** No test was run. The shell was not available.
