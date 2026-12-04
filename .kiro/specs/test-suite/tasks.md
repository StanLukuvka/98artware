# Tasks: test suite runs part by part

Not approved yet. Tasks run only after the owner approves `requirements.md` and `design.md`.
The owner decisions were answered on 2026-12-04. Under decision 4, Tasks 1 and 2 wait until
`spec/desktop-options` has merged into `dev`, because its feature branch edits `test_desktop.py` and
`test_stage.py`. No task touches `requirements.md`, `design.md`,
`docs/status.md`, `.shortcuts.local`, `work/` or the VM. Nothing here runs `art98 up`,
`art98 setup` or a VM test.

## How to read this list

- `UNIT` is the check command until Task 3 lands:

  ```bash
  uv run python -m pytest core/tests setup/tests -q --ignore=core/tests/test_stage.py --ignore=core/tests/test_stage_scenes.py --ignore=core/tests/test_stage_bigtext.py --ignore=core/tests/test_qemu.py
  ```

  After Task 3, it is `uv run python -m pytest --suite=unit -q`.
- **Baseline:** 1220 passed, 36 skipped at a362453. Record the counts before and after each task.
  A task that changes them must say why (only Task 3's new tests may add to them).
- `Requires` names the tasks that must be finished first. Tasks in one wave touch different files
  and can run in parallel.
- Every task that changes Python ends with `uv run ruff check . && uv run ruff format --check core setup tools`
  passing.
- Test names are sentences (CONTRIBUTING). No new fakes: this spec moves the existing ones.
- Note `/proc/pressure/cpu` next to any timing.
- Do not commit, push or switch branches unless the owner asks.

## Waves

| Wave | Tasks | Requires |
| --- | --- | --- |
| 1 | 3, 5 | — |
| 2 | 4 | 3 |
| 3 | 6 | 4 |
| 4 | 7 | 5, 6 |
| 5 | 8 | 7 |
| Later | 2, then 1 | 8, and `spec/desktop-options` merged into `dev` |

## Tasks

- [ ] 1. Move the shared fakes into `core/tests/fakes.py`
  - Requirements: 4.1, 4.2, 4.3, 4.5
  - Files: new `core/tests/fakes.py`; `core/tests/conftest.py`; `test_anim.py`, `test_picture.py`,
    `test_desktop.py`, `test_backdrop.py`, `test_state.py`, `test_icons.py`, `test_service.py`,
    `test_freshness.py`, and every file that imports from them (`test_space.py`,
    `test_dialog.py`, `test_programs.py`, `test_desktop_icon.py`, `test_bigtext.py`,
    `test_drift.py`, `test_notepad.py`, `test_text_mask.py`, `test_wallpaper_state.py`).
  - Move verbatim: no behaviour change and no renames. `guest`, `scene` and `fake_viewer` become
    `conftest.py` fixtures. `fake_viewer` stays opt-in through `pytestmark = pytest.mark.usefixtures(...)`
    in the three files that use it today.
  - Compare the two `FakeEngine` copies first. If they differ in behaviour, stop and report rather
    than merging.
  - Remove the `noqa: F401` fixture imports.
  - Runs last, after `spec/desktop-options` has merged into `dev` (owner decision 4). Re-read
    the fakes then, because that branch changes `DesktopGuest`.
  - Also: remove the `xfail` from Task 4's import check. Update the stand-in guests' home in
    `AGENTS.md`, `CONTRIBUTING.md` "Writing tests" and `.kiro/steering/tests.md` to `fakes.py`,
    `vm_helpers.py` and `conftest.py`.
  - Done when `uv run python -m pytest --suite=unit -q` gives the same counts as before the move,
    and Task 4's import check passes without its `xfail`.

- [ ] 2. Move the VM test helpers into `core/tests/vm_helpers.py`
  - Requirements: 4.4
  - Runs after `spec/desktop-options` has merged into `dev` (owner decision 4), before Task 1.
  - Files: new `core/tests/vm_helpers.py`; `test_stage.py`, `test_stage_scenes.py`,
    `test_stage_bigtext.py`.
  - Move `HERE`, `WORK`, `SETTINGS`, `attached` and the stage `pytestmark` list. Each stage file
    imports them from `vm_helpers`.
  - Done when the three files collect and skip as before without a VM:
    `uv run python -m pytest core/tests/test_stage.py core/tests/test_stage_scenes.py core/tests/test_stage_bigtext.py -q`
    with `ART98_TEST_WORK` pointed at an empty temporary folder. Say in the report that the owner
    should run `vmtest` once on the real VM.

- [ ] 3. Suites, areas and slow marks
  - Requirements: 1.1–1.8, 2.1–2.3, 2.5, 2.6
  - Files: new root `conftest.py`; new `core/tests/suites.py`; `pyproject.toml` (markers only).
  - `suites.py` holds `SUITES`, `VM_FILES`, `AREAS`, `SLOW` and `split()`. The root `conftest.py`
    adds `--suite` (default `quick`) and the `tryfirst` `pytest_collection_modifyitems` described
    in the design, and prints the one left-out line.
  - Fill `AREAS` with every unit test file; the design's split is the starting point. Fill `SLOW`
    from `uv run python -m pytest --suite=unit -q --durations=0` (the first run after the option
    exists): every test at 0.3 s or more, with the CPU pressure recorded in a comment above the
    table.
  - Done when:
    - `uv run python -m pytest -q` runs no VM test and no slow test, and prints the left-out line;
    - `--suite=unit` gives the baseline counts;
    - `-m anim` runs only anim tests;
    - `pytest core/tests/test_stage.py` (default suite) runs nothing and says why.

- [ ] 4. `core/tests/test_suites.py`: tables, imports and selection
  - Requirements: 2.4, 4.4, and checks for 1.1–1.6
  - Requires: 3
  - Files: new `core/tests/test_suites.py`; add it to `AREAS` as `meta`.
  - Tests:
    - every `test_*.py` under `core/tests` and `setup/tests` is in `AREAS` or `VM_FILES`, and the
      failure names the file;
    - every `SLOW` entry is a real node id or stem;
    - no test module imports another `test_*` module (an `ast` scan). Until Tasks 1 and 2 land, mark
      this one test `xfail(strict=True)` with the reason "the fakes move is Tasks 1 and 2", so it shows
      as expected to fail and turns red once it passes;
    - `pytester` cases for each suite, for `-m` narrowing, for the left-out line, and for a named
      VM file under `quick`.
  - Done when the tests pass, and each fails when its rule is broken by hand (say how you checked).

- [ ] 5. `ATTACH_TIMEOUT` read at call time
  - Requirements: 5.1, 5.2, 5.3
  - Requires: nothing. Task 1 edits `test_service.py` later.
  - Files: `core/art98/container/service.py`, `core/tests/test_service.py`.
  - `_read_status(..., timeout=None)` resolves to `ATTACH_TIMEOUT` at call time. Add an elapsed-time
    bound under 2 s to `test_a_silent_listener_is_not_running_after_the_attach_timeout`.
  - Done when that test takes under 1 s, `test_service.py` drops from about 4.4 s to about 1.8 s
    (note the CPU pressure), and the test fails if the default argument is put back.

- [ ] 6. Kiro's Stop hook runs the changed areas
  - Requirements: 3.1–3.6
  - Requires: 4
  - Files: `.kiro/scripts/hooks.py`; `core/tests/test_suites.py` (add the `areas_for` tests,
    importing `hooks.py` by path).
  - Add `RULES` and `areas_for()` as in the design. Drop `UNIT_TESTS`' `--ignore` flags. The
    failure text names the areas.
  - Done when `areas_for` returns:
    - `{"anim"}` for `core/art98/anim/scene.py`;
    - `None` for `core/art98/guest/bridge.py`, for `core/tests/fakes.py` and for an unknown path;
    - `{"guest", "serve"}` for `guest/call_proxy/agent.c`;

    and the docs-only case still runs `DOCS_TEST`.

- [ ] 7. Docs and CI use the suites
  - Requirements: 6.1, 6.2, 6.3
  - Requires: 5, 6
  - Files: `.github/workflows/tests.yml`, `AGENTS.md`, `CONTRIBUTING.md`,
    `.kiro/steering/tests.md`, `docs/tour.md` (only if it names the command).
  - CI runs `uv run python -m pytest --suite=unit -q`. Every place that names a test command uses
    `pytest -q`, `--suite=unit` and `--suite=vm`, and mentions `-m <area>`. Leave the stand-in
    guests' home as it is. Task 1 updates it. `test_stage_bigtext.py` joins every "Which tests need what"
    table.
  - Done when `grep -rn -- "--ignore=core/tests" AGENTS.md CONTRIBUTING.md .kiro .github` finds
    nothing, and `test_anim_docs.py` passes.

- [ ] 8. Final check
  - Requires: 7
  - Run, and report counts and times with the CPU pressure:
    - `uv run python -m pytest -q` (quick);
    - `--suite=unit`;
    - `-m anim`;
    - ruff.

    The `--suite=unit` counts must equal the baseline plus Task 4's new tests.
  - Report the `.shortcuts.local` lines for the owner to change (Requirement 6.4):
    - `test` → `uv run python -m pytest -q "$@"`
    - `check` → ruff and `--suite=unit`
    - `vmtest` → `--suite=vm -m stage`
    - `qemutest` → `. .tools/env.sh && uv run python -m pytest --suite=vm -m qemu -q "$@"`
  - List anything found but not fixed as follow-ups.

## Requirement coverage

| Requirement | Tasks |
| --- | --- |
| 1 Plain run is quick | 3, 4 |
| 2 Areas and slow marks | 3, 4 |
| 3 Stop hook by area | 6 |
| 4 Shared fakes | 4, then 2 and 1 |
| 5 Attach timeout | 5 |
| 6 Docs and CI agree | 7, 8 |
