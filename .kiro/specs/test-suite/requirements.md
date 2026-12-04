# Requirements: test suite runs part by part

## Introduction

A test-suite audit on `dev` at a362453 (2026-12-04; the report is the owner's local
`.lad/test-audit/report.md`) found that the suite is neither hollow (91% branch coverage) nor
heavily overtested (about 5% duplicates). This spec deals with how it runs. A plain run, and every
change, runs all of it:

- `uv run python -m pytest` with no arguments collects both `testpaths`, VM tests included.
  `test_stage.py`, `test_stage_scenes.py` and `test_stage_bigtext.py` attach to the running VM
  service whenever `work/image.json` exists, and `test_qemu.py` boots host QEMU whenever
  `qemu-system-i386` is on `PATH`. On the owner's machine both are true, so a bare `pytest` drives
  the real VM. Avoiding that today means remembering three `--ignore` flags, and the four places
  that hold the command each spell them differently: `AGENTS.md`, CI
  (`.github/workflows/tests.yml:28` leaves out `test_stage_scenes.py`), `.kiro/steering/tests.md`
  and `.kiro/scripts/hooks.py`.
- Kiro's Stop hook (`.kiro/scripts/hooks.py` `stop`) runs the whole unit suite (1220 tests) after
  any turn that changed a Python file. The only narrower case is when only `docs/scenes` changed.
- The time is concentrated. 18 unit tests take 0.3 s or more, 12.4 s between them (measured
  under coverage). Of about 20 s without coverage, `test_recorder.py` (real ffmpeg) takes
  6.8 s, the container and service socket tests 7.0 s, and one service test 3.0 s alone. The 724
  scene-layer tests take 3.7 s.
- That 3.0 s test, `test_service.py::test_a_silent_listener_is_not_running_after_the_attach_timeout`,
  patches `service.ATTACH_TIMEOUT` to 0.3. But `_read_status` binds the constant as a default
  argument (`core/art98/container/service.py:82`), so the patch never takes, and the test waits out
  the full 3 s.
- The stand-in guests live in test modules, and other test files import them from there. Nine
  files import `FakeGuest` and the `guest`/`scene` fixtures from `test_anim.py`, two of them by name
  with `noqa: F401`. Helpers are also exported from `test_picture.py`, `test_desktop.py`,
  `test_state.py`, `test_icons.py` and `test_backdrop.py`. `FakeEngine` is written twice
  (`test_service.py:35`, `test_freshness.py:218`). So editing one test file silently changes
  others, and no area of the suite can be run on its own terms.

The owner asked for three things: a default run that does not run everything, a tag-based
part-by-part system, and fixtures where needed.

## Glossary

- **VM test**: a test marked `stage` (needs the running VM service and the prepared image) or
  `qemu` (needs host QEMU). These are the tests in `test_stage.py`, `test_stage_scenes.py`,
  `test_stage_bigtext.py` and `test_qemu.py`.
- **Slow test**: a unit test that takes 0.3 s or more on the owner's machine, measured with
  `--durations=0` (real ffmpeg, real socket timeouts, disk building, Hypothesis). Its list is fixed
  in one table (Requirement 2).
- **Area**: one part of the code with its own tests. The areas are `anim`, `actions`, `guest`,
  `serve`, `output`, `cli`, `setup`, `docs`, `meta`. `serve` covers `core/art98/container/`; it is
  not called `container`, because `container` is already a marker (`pyproject.toml:48`) meaning
  "needs docker".
- **Suite**: which tests a run selects. `quick` is the unit tests minus slow tests; `unit` is every
  unit test, as CI runs them; `vm` is the VM tests only; `all` is everything.
- **Shared fakes**: the stand-in guests and test helpers that more than one test file uses.

## Requirements

### Requirement 1: A plain run is the quick unit suite

**User story:** As a contributor or an agent, I want `pytest` with no options to run only the fast
tests that need nothing, so that a habit or a typo never drives the real VM or waits on ffmpeg.

#### Acceptance criteria

1. WHEN pytest runs with no `--suite` option, THE SYSTEM SHALL select the `quick` suite: every unit
   test except slow tests and VM tests.
2. WHEN pytest runs with `--suite=unit`, THE SYSTEM SHALL select every test that is not a VM test.
   That is the set CI runs, slow tests included.
3. WHEN pytest runs with `--suite=vm`, THE SYSTEM SHALL select only VM tests. `--suite=all` SHALL
   select everything.
4. WHEN tests are left out by the suite, THE SYSTEM SHALL say so in one line printed after
   collection, naming the suite, how many tests were left out, and the option that brings them back
   (for example `quick suite: 18 slow and 59 VM tests left out; --suite=unit runs what CI runs`).
5. WHEN a test file or test id is named on the command line, THE SYSTEM SHALL still apply the suite.
   A VM test file named under the default suite SHALL report that its tests were left out, and why,
   rather than run them.
6. THE SYSTEM SHALL keep working with `-m` and `-k`. They narrow the suite's selection and never
   widen it.
7. WHEN a VM test is selected (`--suite=vm` or `all`), THE SYSTEM SHALL keep today's skips: no
   image, no running service, no QEMU.
8. THE SYSTEM SHALL add no runtime dependency, and no dev dependency for this requirement.

### Requirement 2: Every test belongs to an area, and slow tests are marked

**User story:** As someone changing one part of art98, I want to run that part's tests by name, so
that I don't wait for the rest.

#### Acceptance criteria

1. THE SYSTEM SHALL register the nine area markers and a `slow` marker in `pyproject.toml`, next to
   `qemu`, `container` and `stage`, each with a one-line description.
2. THE SYSTEM SHALL assign areas from one table keyed by test file name. A test file SHALL NOT also
   carry its own area `pytestmark`.
3. THE SYSTEM SHALL list slow tests in one table keyed by test id or file, and mark them `slow`.
4. WHEN a unit test file is in neither the area table nor the list of VM test files, THE SYSTEM
   SHALL fail a test that names the file and says to add it to the table.
5. WHEN `-m <area>` is given, THE SYSTEM SHALL run that area's tests within the chosen suite (for
   example `pytest -m anim`, or `pytest --suite=unit -m serve`).
6. THE SYSTEM SHALL keep the existing `stage`, `qemu` and `container` markers and what they mean.

### Requirement 3: Kiro's Stop hook runs the areas a turn changed

**User story:** As the owner, I want an agent's end-of-turn check to run the tests for what it
touched, not all 1220, so that each turn costs seconds.

#### Acceptance criteria

1. WHEN the Stop hook finds changed files, THE SYSTEM SHALL map each one to areas with one table of
   path rules in `.kiro/scripts/hooks.py`, and run the `quick` suite with `-m` set to those areas.
2. WHEN a changed file is shared by every area, THE SYSTEM SHALL run the whole `quick` suite
   instead. That covers `conftest.py`, the shared fakes, `serve_harness.py`, `pyproject.toml`,
   `uv.lock`, `core/art98/__init__.py`, `errors.py`, `guest/protocol.py`, `guest/bridge.py`,
   `guest/win32.py`, `base/units.py`, `base/space.py` and `base/vectors.py`.
3. WHEN a changed file matches no rule, THE SYSTEM SHALL run the whole `quick` suite, so an unknown
   file is never untested.
4. WHEN a non-Python file that tests read changes, THE SYSTEM SHALL run the areas that read it:
   `guest/**/*.c` → `guest` and `serve`; `compose*.yaml` → `serve` and `setup`; `docs/` and
   `recipes/` → `docs` and `serve` (`test_container.py` runs `recipes/scenes/mvp/mvp.py`);
   `docs/design/code-names.md` → `meta`.
5. WHEN only `docs/scenes` changed, THE SYSTEM SHALL keep today's behaviour of running only the
   scene docs test.
6. THE SYSTEM SHALL say in its failure message which areas it ran, so the agent can widen the run
   if it suspects more.

### Requirement 4: Shared fakes have one home

**User story:** As a test writer, I want the stand-in guests in one module with fixtures, so that
changing a test file never changes another, and every area can use them.

#### Acceptance criteria

1. THE SYSTEM SHALL move every fake or helper that another test file imports into
   `core/tests/fakes.py`, unchanged in behaviour. That is `FakeDll`, `FakeGuest`, `FakeVM`,
   `FakeVideo`, `FakeSession`, `Stage`, `paint` and `notepad` from `test_anim.py`;
   `GuestWithFiles`, `Session` and `run` from `test_picture.py`; `ICONS` and `DesktopGuest` from
   `test_desktop.py`; `DiskGuest` from `test_backdrop.py`; `bmp` from `test_state.py`; and
   `bmp_entry` and `ico` from `test_icons.py`.
2. THE SYSTEM SHALL provide the fixtures that other files import by name today (`guest`, `scene`,
   and `test_picture.py`'s autouse `fake_viewer`) from `core/tests/conftest.py`, so that no test
   file imports a fixture.
3. THE SYSTEM SHALL keep one `FakeEngine`, used by `test_service.py` and `test_freshness.py`.
4. WHEN the move is done, no test module SHALL import from another test module. The VM test
   helpers that `test_stage_scenes.py` and `test_stage_bigtext.py` import from `test_stage.py`
   (`attached`, `pytestmark` and the rest) SHALL move to `core/tests/vm_helpers.py`.
   `serve_harness.py`, `fakes.py` and `vm_helpers.py` are helpers, not test modules. A meta test
   SHALL check this.
5. WHEN the move is done, THE SYSTEM SHALL run the same tests with the same results: the same
   counts of passed and skipped under `--suite=unit`, and no test renamed or removed.

### Requirement 5: The attach-timeout test takes the time it patches

**User story:** As a contributor, I want the silent-listener test to wait 0.3 s, as it says.

#### Acceptance criteria

1. WHEN `service.ATTACH_TIMEOUT` is patched, THE SYSTEM SHALL use the patched value in
   `_read_status` and everywhere else that reads the constant.
2. THE SYSTEM SHALL keep 3.0 s as the real timeout, and keep `art98 vm status` and `attach()`
   behaving as before on a dead socket.
3. `test_a_silent_listener_is_not_running_after_the_attach_timeout` SHALL assert an upper bound on
   elapsed time that fails if the patch is ignored again.

### Requirement 6: Every place that names the test command agrees

**User story:** As a contributor, I want one way to run each suite, written the same everywhere.

#### Acceptance criteria

1. THE SYSTEM SHALL change CI (`.github/workflows/tests.yml`) to run `--suite=unit` and drop its
   `--ignore` flags. CI SHALL still run every unit test on Python 3.11 and 3.13, slow ones included.
2. THE SYSTEM SHALL update `AGENTS.md`, `CONTRIBUTING.md` ("Which tests a change needs", "Writing
   tests"), `.kiro/steering/tests.md`, `docs/tour.md` if it names the command, and
   `.kiro/scripts/hooks.py` to use the suites, and SHALL name the fakes' new home.
3. THE SYSTEM SHALL list `test_stage_bigtext.py` with the other VM tests in every "Which tests need
   what" table.
4. THE SYSTEM SHALL leave the owner's local `.shortcuts.local` alone, and SHALL say in the final
   report which shortcuts to change (`test` → quick, `check` → `--suite=unit`, `vmtest` →
   `--suite=vm`, `qemutest` → `--suite=vm -m qemu`).

## Out of scope

These are from the same audit and get their own specs:

- New tests where mutants survive: the Set check, minimized windows, groups, `run_time=0`, the
  `.animate(...)(run_time=)` call form, the freshness warning in `render` and `ping`, and bridge
  timeouts and split replies.
- Making the fakes model z-order, client rects, show states and failures, or raise on unhandled
  calls. This spec moves the fakes and does not change them.
- Removing or merging duplicate tests.
- `GifOptions` argument checks.
- Bugs: the `_read_loop` bug (on hold in `docs/status.md`), the `icons.py:130` traceback, and the
  failing `test_qemu.py::test_blank_partition_gets_a_message_rather_than_a_hang`.
- `pytest-xdist` and `pytest-testmon`.
- Selecting tests from `git diff` outside the Kiro hook. This spec adds no new tool for that.

## Owner decisions (answered 2026-12-04)

1. **Default suite:** the plain run is `quick`, leaving out VM tests and slow tests, as written.
2. **Wine tests:** `test_agent_wine.py` stays a unit test. `quick` and `unit` select it, and it
   skips itself without Wine.
3. **Slow list:** a fixed table of tests measured at 0.3 s or more.
4. **Fakes move:** Tasks 1 and 2 (the moves) run last. Corrected on 2026-12-04: they were held
   for `spec/desktop-options`, but desktop options had already merged into `dev` as #44 on
   2026-11-23, so nothing blocks them.
5. **VM areas:** VM test files get no area marks. They are selected by `--suite=vm` with the
   existing `stage` and `qemu` markers.
