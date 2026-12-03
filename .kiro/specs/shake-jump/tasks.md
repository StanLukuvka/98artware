# Tasks: shake-jump (three window motion helpers)

Requirements and design are beside this file. Facts: `requirements.md` ("What exists today"),
`design.md` sections 2 to 5.
No task touches `docs/status.md`, `work/`, prep, the answer file, `ready.py` or the `ready`
snapshot. Nothing here runs `art98 up`, `art98 setup` or `art98 vm start` until the VM tasks at
the end. `pyproject.toml` does not change: the helpers use only the standard library.

**Task 1, the owner's approval of the new bases, is done (2026-12-02): `SEED` approved,
`motions` dropped.**

## How to read this list

- `UNIT` is the check command for every task unless it names a narrower one:

  ```bash
  uv run python -m pytest core/tests setup/tests -q --ignore=core/tests/test_stage.py --ignore=core/tests/test_stage_scenes.py --ignore=core/tests/test_qemu.py
  ```

- `Requires` names the tasks that must be done first. Tasks in one wave touch different files and
  can run in parallel. Tasks in the same file run in order.
- Every task that changes Python ends with
  `uv run ruff check . && uv run ruff format --check core setup tools` passing.
- Tests come before or with the code they test. Test names are sentences (CONTRIBUTING).
  Scene tests use `FakeGuest`, `FakeSession`, `FakeVideo` and `FakeVM` from
  `core/tests/test_anim.py`. Teach the fakes only what the real image was seen to do.
- A comment about Windows 98 behaviour cites the measured reference or says it is unmeasured.
- Do not commit, push or switch branches. The owner commits.
- The VM tasks (9 and 10) are the last ones and need a running VM and a prepared image. Without
  them, the pull request says `VM tests: not run (no prepared image on this machine)`.

## Waves

| Wave | Tasks |
| --- | --- |
| 0 | 1 (owner approval, no code) |
| 1 | 2 |
| 2 | 3 |
| 3 | 4 |
| 4 | 5 |
| 5 | 6 |
| 6 | 7, 8 |
| 7 | 9 |
| 8 | 10, 11 (need the VM) |

Tasks 3 to 8 all touch `motions.py` or the window package, so they run in order. Only task 2
touches the shared base.

## Tasks

### Wave 0

#### Task 1: Owner approval of the new bases

- [x] Done 2026-12-02. The owner approved `SEED` (`motions.py`, one seed for the three helpers,
  value 98) and dropped `motions`: the run-time registry that needed it is gone, and the design's
  section 7 row was removed. `fields` stays a plain name (owner answer 10).

### Wave 1

#### Task 2: The field clash check

Requires: 1. Requirements 1.8, 6.1 to 6.7, 1.9. Design sections 1 (clash row), 5, 8 (clash tests),
10 (`base/animation.py`, `commands.py`, `scene.py`).

- Tests first, in `core/tests/test_anim.py`, beside the existing play tests. Use small test
  animations with set `fields` and spans, and `FakeGuest` where a window is needed. Cover the
  three rules of design section 5, the Succession exemption, pairs with no common field
  (`Teleport` + `Animate` on another field, `Animate` + `Animate` on other fields), the error text, and an `Animate` pair refused when the
  second begins, with the first frame already recorded.
- `core/art98/base/animation.py`:
  - `Animation.fields` (class default `frozenset()`), `Animation.check_overrides` (a no-op;
    `Hop` and `Scatter` override it later);
  - `fields_clash(first, first_span, second, second_span, *, sequenced)` and
    `check_field_clashes(items, *, sequenced)`, as design section 5 gives them;
  - `AnimationGroup._check_overlaps` runs the field check on pairs whose `fields` are known
    (keep the claims check as it is);
  - `AnimationGroup.update` runs the late check for an `Animate` child before its `begin`;
  - `Succession.sequenced = True`; `MoveAlongPath.fields = frozenset({"x", "y"})`;
  - `Animate.fields` is `None` in `__init__`, set to `frozenset(self._end)` in `begin`.
- `core/art98/actions/window/commands.py`: `Teleport.__init__` sets `fields` from `to` and `size`.
- `core/art98/anim/scene.py`: `play` calls `check_overrides` for each animation before
  `_overrides`, and `check_field_clashes` after the `begin` loop and before the first frame. Bind
  no new name in `scene.py` (the code-names check reads it).
- Existing recipes: before this task is done, check every scene in `recipes/scenes/` and every
  `play` in `docs/scenes/*.md` for two motions on one window that share a field in one `play`
  (for example two `shift` calls, or a `shift` and a `Teleport`). A match is a behaviour change to
  report, not a bug to hide. Report each match to the owner.
- Done when `uv run python -m pytest core/tests/test_anim.py core/tests/test_code_names.py core/tests/test_errors.py -q`
  passes, `UNIT` passes, and the report lists any recipe or doc that now fails.

### Wave 2

#### Task 3: The hop curve

Requires: 2. Requirements 2.2, 2.3, 2.5, 2.7, 2.9, 7.2. Design section 2 (the curve, the table in
2.3).

- Tests first, in a new `core/tests/test_motions.py`. Test `hop_offset` against the table of
  design section 2.3 (bounce on and off, to 0.01 px). Recompute the rise and fall fits in the test
  (exponents 4, 3.6 and 3.2) and check them against the table. Check the dip (frame 13 is
  -4 px) and the landing back to rest, and that frames 1 to 12 are within 1.5 px of the reference
  (requirement 2.7).
- New `core/art98/actions/window/motions.py` with `hop_offset(progress, height, bounce)` only.
  Use `smoothstep` from `base/rate_functions.py` for the landing. No `Hop` class yet.
- Done when `uv run python -m pytest core/tests/test_motions.py -q` passes, and `UNIT` passes.

### Wave 3

#### Task 4: The `Hop` class

Requires: 3. Requirements 1.1 to 1.7, 2.1, 2.4, 2.6, 2.8, 2.9, 2.10, 5.1, 5.2, 5.4, 6.1, 7.1.
Design sections 2.4, 6 (the `Hop` part).

- Tests first, in `core/tests/test_motions.py`:
  - frames 15, 19, 38 at 24, 30, 60 fps; `run_time` 1.25 gives 30 frames at 24 fps, the same
    phase shares;
  - the left edge never moves; the window ends at its rest place to the pixel; the bounce-off
    option ends at rest;
  - `rate_func` refused in the constructor and in `play(..., rate_func=)`, and nothing changed
    when `play` refuses;
  - a plain `Box` (not a `Win`) refused; a minimized window refused; a height of 0 or less refused;
  - a hop near the top of the work area is not clamped and not refused;
  - the hop and a resize `Animate` in one `play` are allowed; a hop and a shift `Animate` are
    refused (this uses task 2's check).
  - the guest keeps the window still when the fake does not move it: `settle` raises `GuestError`.
- `Hop` in `motions.py`: `Hop(target, *, height=30, bounce=True, **kwargs)`, with
  `fields = frozenset({"x", "y"})`, `begin` (`refresh`, the `Win` and `normal` checks, rest read,
  `Animation.begin`), `update` (writes `target.y` only), `check_overrides` (refuses `rate_func`),
  and `finish` (the inherited `settle`).
- `Win` only: `Box` targets are refused with `UsageError` (Requirement 5.2). Use `Win` from
  `actions/window/win.py`.
- `core/art98/actions/window/__init__.py` exports `Hop`.
- Done when `uv run python -m pytest core/tests/test_motions.py core/tests/test_anim.py -q` passes,
  and `UNIT` passes.

### Wave 4

#### Task 5: The `Shake` class

Requires: 4. Requirements 1.4, 4.1 to 4.7, 5.1, 5.2, 5.4, 6.1 (Shake fields). Design section 3.

- Tests first, in `core/tests/test_motions.py`:
  - frames 14, 18, 36 at 24, 30, 60 fps;
  - the end place is the rest place; the same seed gives the same offsets and a different seed a
    different sequence; every offset is within the amplitude;
  - the window stays inside the work area when the window is at an edge (the reduction);
  - `axes="x"` never changes `y`; `fields` follows `axes`;
  - `amplitude <= 0`, an unknown `axes` and a window outside the work area are refused;
  - `rate_func` is accepted and applies through `interpolate` (linear by default, so the offsets
    are not bunched); `run_time` stretches it;
  - `Shake(axes="x")` and an `Animate(shift y)` in one `play` are allowed.
- `Shake` in `motions.py`: `__init__(target, *, amplitude=3, duration=0.6, axes="xy", seed=SEED,
  **kwargs)`, `run_time` from `duration`, `rate_func` class default linear, `begin` (draws offsets
  with the edge reduction), `interpolate(alpha)` (index by `units.count`).
- Done when `uv run python -m pytest core/tests/test_motions.py -q` passes, and `UNIT` passes.

### Wave 5

#### Task 6: `Scatter` timing

Requires: 5. Requirements 1.4, 1.5, 3.2, 3.3, 3.7, 3.9, 7.3. Design section 4 (move list, frames,
`run_time`, and the `update` rule).

- Tests first, in `core/tests/test_motions.py`:
  - list times put each move on its frame (`max(1, frames(t))`), and a move at time 0 is on frame 1;
  - each cumulative time is rounded once: a list of gaps that would drift with per-gap rounding
    gives the frame of the running sum;
  - range gaps with the same seed give the same frames; a different seed gives different ones;
  - `times` with `count` raises `UsageError`; `count` missing with a range raises `UsageError`;
  - a list not in ascending order, two moves on one frame, and a gap under one frame at 24 fps
    (the message gives the frame length) raise `UsageError`;
  - `run_time` is the unrounded last time; `Scatter(..., run_time=...)` raises `UsageError`;
  - `play(..., run_time=)` and `play(..., rate_func=)` with a `Scatter` raise `UsageError`
    before anything changes.
- `Scatter` in `motions.py`: `__init__(target, *, times=None, gaps=(0.13, 1.1), count=None,
  region=None, seed=SEED, **kwargs)`, the move list and frames (no positions yet: the region and
  window size are read at `begin`), `fields = frozenset({"x", "y"})`, `check_overrides` refusing
  `run_time` and `rate_func`, `update` applying moves by `units.count(progress, n)` with
  `n = max(1, frames(run_time))`, and `finish` sending any move still waiting, then `settle`.
  Moves are sent with `Teleport(self.target, (x, y), aligned_edge=UL).act()`.
- Done when `uv run python -m pytest core/tests/test_motions.py -q` passes, and `UNIT` passes.

#### Task 7: `Scatter` positions and the region

Requires: 6. Requirements 3.1, 3.4 to 3.6, 3.8, 3.10, 1.10, 5.2. Design sections 4.1, 4.2, 4.3.

- Tests first, in `core/tests/test_motions.py`:
  - each move is at least 30 px from the previous one (the rest place for the first);
  - a region that is not inside the work area, a region smaller than the window, and a corner
    box with less than 60 px of travel on both sides are refused with `UsageError`;
  - a move is never outside the area; the window size does not change;
  - the redraw loop gives a valid move where the first draws are close (use a seed chosen by
    search in the test, not a fixed magic value);
  - the window stays where its last move put it; no other window is moved;
  - a `Scatter` inside `Succession` starts when its turn comes, and its moves do not depend on
    when it starts (same seed, same moves);
  - a plain `Box` refused; a minimized window refused.
- Positions are drawn in `begin` with a fresh `Random(seed)` after the gaps (same first draws),
  per design section 4.1.
- Done when `uv run python -m pytest core/tests/test_motions.py -q` passes, and `UNIT` passes.

### Wave 6

#### Task 8: Exports and the public names

Requires: 7. Requirements 1.11 (names), 8.1 (names checked). Design section 1 (export row), 7.

- `core/art98/actions/window/motions.py` is imported by `actions/window/__init__.py` (`Hop`,
  `Shake`, `Scatter`).
- `core/art98/anim/__init__.py`: `from ..actions.window.motions import Hop, Scatter, Shake` (or
  through the window package, as `Teleport` is), and the three names in `__all__`, in sorted order.
  `anim/__init__.py` was not read in the design pass: read it first.
- Tests first: a test in `core/tests/test_motions.py` that `from art98.anim import *` exposes the
  three names, and that each name is in `__all__`.
- Done when `uv run python -m pytest core/tests/test_motions.py core/tests/test_anim.py -q` passes,
  `UNIT` passes, and `test_code_names.py` passes.

### Wave 7

#### Task 9: Docs and the unit check

Requires: 8. Requirements 7.4, 8.3, 2.10 (the docs part), 1.11. Design section 9.

- `docs/scenes/animations.md`: a "Window motion" section with `Hop`, `Shake`, `Scatter` and the
  measured values, a link to `docs/design/inspiration.md`, the per-field rule with its worked
  cases, the `rate_func` refusal, the note that a hop near the top can go partly off the work
  area, and the "Frame rate" paragraph (requirement 7.4). Every ```` ```python ```` block defines
  exactly one `Scene` (`test_anim_docs.py`).
- `docs/scenes/scene-api.md`: a line under "Playing" about fields, and that a `Teleport` counts
  for the whole `play`.
- `docs/glossary.md`: "Driven field", "Instant", "Seed".
- Run the unit check (`UNIT`), the docs test, and the lint line. Do not run `tools/check_docs.py`
  here: it needs the VM (task 10).
- Done when `uv run python -m pytest core/tests/test_anim_docs.py -q` passes and `UNIT` passes.
  Every public name in `art98.anim.__all__` appears in `scene-api.md` or `animations.md`.

### Wave 8

#### Task 10: VM tests

Requires: 9. Requirement 8.2. Design section 8 (VM tests). **Needs the VM.**

- Start the VM with `art98 vm start` (`. .tools/env.sh` for a host QEMU). Note
  `/proc/pressure/cpu` beside any timing.
- Add to `core/tests/test_stage.py`, marked `stage`, each test releasing the VM at its end
  (`with attach()` or the `booted` fixture):
  - a hop at 24 fps: the top edge of each frame is read (how is decided in this task, design
    section 12), frames 1 to 12 are within 1.5 px of the curve (with the 0.5 px pixel rounding),
    frames 13 to 15 match, and the window ends at its rest place;
  - a shake ends at rest (`window_rect`);
  - a scatter with a list of times changes the place only on the move frames;
  - a hop and a resize `Animate` in one `play` on the guest.
- Run `uv run python -m pytest core/tests/test_stage.py -q -k "hop or shake or scatter"`. Stop the
  VM with `art98 vm stop`, not `pkill`.
- Done when those tests pass on the real image.

#### Task 11: Gallery scene and the docs check

Requires: 9. Requirement 1.11, 8.4. Design section 9. **Needs the VM.**

- `recipes/scenes/gallery/shake_jump.py`: one short scene that shows the three helpers. It must
  render.
- Run `uv run python tools/check_docs.py` (renders the doc samples on the real VM) and
  `uv run python tools/render_all.py` (gallery GIFs, when it applies). Commit nothing; add the
  GIF to `docs/scenes/gallery.md` only if the owner asks.
- Done when the gallery scene renders, the doc samples pass on the VM, and `UNIT` passes.
  The report says the VM tests and gallery were run, with the VM's state.

## Requirement coverage

| Requirement | Tasks |
| --- | --- |
| 1 What the three share | 2, 4, 5, 6, 7, 9, 10 |
| 2 The hop | 3, 4, 10 |
| 3 Random instant moves | 6, 7, 10 |
| 4 The shake | 5, 10 |
| 5 What a window can be | 4, 5, 7 |
| 6 Two motions on one window | 2, 4, 5, 6, 7, 10 |
| 7 Frame rate | 3, 4, 6, 9 |
| 8 Documentation and tests | 2 to 9, 10, 11 |
