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

- [x] Done 2026-12-02. The owner approved `SEED` (`motions.py`, one seed for `Shake`,
  value 98) and dropped `motions`: the run-time registry that needed it is gone, and the design's
  section 7 row was removed. `fields` stays a plain name (owner answer 10).

### Wave 1

#### Task 2: The field clash check

Requires: 1. Requirements 1.8, 6.1 to 6.7, 1.9. Design sections 1 (clash row), 5, 8 (clash tests),
10 (`base/animation.py`, `commands.py`, `scene.py`).

- [x] Done: the field check, its tests in `core/tests/test_anim.py`, and the recipe and doc audit (no matches).
- Tests first, in `core/tests/test_anim.py`, beside the existing play tests. Use small test
  animations with set `fields` and spans, and `FakeGuest` where a window is needed. Cover the
  three rules of design section 5, the Succession exemption, pairs with no common field
  (`Teleport` + `Animate` on another field, `Animate` + `Animate` on other fields), the error text, and an `Animate` pair refused when the
  second begins, with the first frame already recorded.
- `core/art98/base/animation.py`:
  - `Animation.fields` (class default `frozenset()`), `Animation.check_overrides` (a no-op;
    `Hop` overrides it);
  - `fields_clash(first, first_span, second, second_span, *, sequenced)` and
    `check_field_clashes(items)` over `(animation, span, chain)` items from `timed_leaves`, as
    design section 5 gives them (updated to the built check);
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

- [x] Done: `hop_offset` in `motions.py`, tested against the design table in `test_motions.py`.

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

- [x] Done: `Hop` in `motions.py`, exported from `actions/window`. The settle check raises a
  `PlacementWarning`, not `GuestError` (see the report).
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

- [x] Done: `Shake` and `SEED` in `motions.py`, tested in `test_motions.py`.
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

#### Task 6: `Scatter` timing (dropped)

Dropped on 2026-12-04 (Owner decision 25). `Scatter` added little over a loop of `Teleport` calls,
so its timing, positions and tests are gone with it. Nothing to do. The heading stays so the task
numbers hold.

#### Task 7: `Scatter` positions and the region (dropped)

Dropped on 2026-12-04 (Owner decision 25), with task 6. Nothing to do. Random jumps are written
with `Teleport` in the docs sample and the gallery scene.

### Wave 6

#### Task 8: Exports and the public names

Requires: 7. Requirements 1.11 (names), 8.1 (names checked). Design section 1 (export row), 7.

- [x] Done: `Hop` and `Shake` are exported from `art98.anim` and listed in `__all__`, with tests in
  `test_motions.py`. `test_code_names.py` passes. `Scatter` was dropped on 2026-12-04 (decision 25).
- `core/art98/actions/window/motions.py` is imported by `actions/window/__init__.py` (`Hop`,
  `Shake`).
- `core/art98/anim/__init__.py`: `from ..actions.window.motions import Hop, Shake` (or through the
  window package, as `Teleport` is), and the two names in `__all__`, in sorted order.
- Tests first: a test in `core/tests/test_motions.py` that `from art98.anim import *` exposes the
  two names, and that each name is in `__all__`.
- Done when `uv run python -m pytest core/tests/test_motions.py core/tests/test_anim.py -q` passes,
  `UNIT` passes, and `test_code_names.py` passes.

### Wave 7

#### Task 9: Docs and the unit check

Requires: 8. Requirements 7.4, 8.3, 2.10 (the docs part), 1.11. Design section 9.

- [x] Done: the "Window motion" section in `docs/scenes/animations.md`, the field line in
  `scene-api.md` "Playing", and the three glossary terms. `test_anim_docs.py` and UNIT pass.
  `tools/check_docs.py` was not run (task 10).

- `docs/scenes/animations.md`: a "Window motion" section with `Hop` and `Shake` and the measured
  values, a link to `docs/design/inspiration.md`, the per-field rule with its worked cases, the
  `rate_func` refusal, the note that a hop near the top can go partly off the work area, a "Random
  jumps" paragraph (a seeded `Teleport` loop; added 2026-12-04 when `Scatter` was dropped), and the
  "Frame rate" paragraph (requirement 7.4). Every ```` ```python ```` block defines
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

- [x] Done (2026-12-04, before `Scatter` was dropped): on the real image, the hop and shake tests passed. The hop reads each frame's window rect with GetWindowRect: every top edge is within 0.5 px of `hop_offset`, and frames 1 to 12 are within 2 px of the reference. The shake ends at rest. A hop and a resize share a play. The scatter test was removed with `Scatter` (dropped, decision 25). Re-run after that removal (2026-12-04): the full `core/tests/test_stage.py` suite passed, 45 of 45 (including the hop, shake and hop-with-resize tests).

- Start the VM with `art98 vm start` (`. .tools/env.sh` for a host QEMU). Note
  `/proc/pressure/cpu` beside any timing.
- Add to `core/tests/test_stage.py`, marked `stage`, each test releasing the VM at its end
  (`with attach()` or the `booted` fixture):
  - a hop at 24 fps: the top edge of each frame is read (how is decided in this task, design
    section 12), frames 1 to 12 are within 1.5 px of the curve (with the 0.5 px pixel rounding),
    frames 13 to 15 match, and the window ends at its rest place;
  - a shake ends at rest (`window_rect`);
  - a hop and a resize `Animate` in one `play` on the guest.
- Run `uv run python -m pytest core/tests/test_stage.py -q -k "hop or shake"`. Stop the
  VM with `art98 vm stop`, not `pkill`.
- Done when those tests pass on the real image.

#### Task 11: Gallery scene and the docs check

Requires: 9. Requirement 1.11, 8.4. Design section 9. **Needs the VM.**

- [x] Done (2026-12-04, before `Scatter` was dropped): `tools/check_docs.py` rendered 47 of 47 doc samples on the real VM, including Hops, Rumble, Jumps and Relay. The gallery scene then had a Scatter beat and rendered (153 frames at 30 fps, 800x600). The GIF was not added to `docs/scenes/gallery.md` (owner's call).
- [x] Done (2026-12-04, after `Scatter` was dropped): `tools/check_docs.py` rendered 47 of 47 doc
  samples on the real VM, including RandomJumps. `recipes/scenes/gallery/shake_jump.py` rendered
  with its Teleport jumps.

- `recipes/scenes/gallery/shake_jump.py`: one short scene that shows `Hop`, `Shake` and a seeded
  loop of `Teleport` jumps (the dropped `Scatter` beat is replaced). It must render.
- Run `uv run python tools/check_docs.py` (renders the doc samples on the real VM) and
  `uv run python tools/render_all.py` (gallery GIFs, when it applies). Commit nothing; add the
  GIF to `docs/scenes/gallery.md` only if the owner asks.
- Done when the gallery scene renders, the doc samples pass on the VM, and `UNIT` passes.
  The report says the VM tests and gallery were run, with the VM's state.

## Requirement coverage

| Requirement | Tasks |
| --- | --- |
| 1 What the two share | 2, 4, 5, 6, 9, 10 |
| 2 The hop | 3, 4, 10 |
| 3 Random instant moves (dropped, decision 25) | 6, 7 (both dropped) |
| 4 The shake | 5, 10 |
| 5 What a window can be | 4, 5, 7 |
| 6 Two motions on one window | 2, 4, 5, 6, 7, 10 |
| 7 Frame rate | 3, 4, 6, 9 |
| 8 Documentation and tests | 2 to 9, 10, 11 |
