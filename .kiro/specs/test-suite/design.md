# Design: test suite runs part by part

Status: owner decisions answered 2026-12-04. The requirements and design still need the owner's
approval before tasks run. No code is changed by this document.

## Overview

One new file at the repository root, `conftest.py`, owns selection. It holds the `--suite`
option, the area table, the slow list and the list of VM test files, and one collection hook that
marks and filters. Kiro's Stop hook gains a table of path rules that turns changed files into
`-m` areas. The shared fakes move, unchanged, into `core/tests/fakes.py` and `vm_helpers.py`. A
two-line fix makes `ATTACH_TIMEOUT` patchable. Docs and CI switch to the suite names.

Nothing changes in `core/art98/` except `container/service.py` (Requirement 5).

## Current code this design rests on

- `pyproject.toml` `[tool.pytest.ini_options]`: `testpaths = ["core/tests", "setup/tests"]`,
  `pythonpath = ["core", "setup"]`, and the markers `qemu`, `container` and `stage`.
- `core/tests/conftest.py` has three autouse fixtures (`stock_desktop`, `quiet_freshness`,
  `no_repo_settings`). `setup/tests/` has no conftest.
- VM tests mark themselves: `test_stage.py:25` and `test_qemu.py:19` set `pytestmark`;
  `test_stage_scenes.py` and `test_stage_bigtext.py` import `pytestmark` (and `attached`, `HERE`)
  from `test_stage.py`.
- `.kiro/scripts/hooks.py` `stop()` collects `changed_files()`, runs ruff and `make -C guest`, then
  `UNIT_TESTS` (the full unit suite with three `--ignore`s, `-x`) or `DOCS_TEST`.
- `core/art98/container/service.py:82`: `def _read_status(address, token, timeout=ATTACH_TIMEOUT)`,
  with callers at `:144`, `:190`, `:228` and `:264` that pass no timeout.

## Where selection lives: a root `conftest.py`

`pytest_addoption` only works in a plugin or a conftest that pytest loads before parsing options.
`core/tests/conftest.py` is not loaded for `pytest setup/tests`. A `-p` plugin named in `addopts`
may be imported before `pythonpath` is applied. A `conftest.py` at the repository root is loaded
for every invocation whose rootdir is the repository, so selection goes there. It imports nothing
from `art98`.

```python
SUITES = ("quick", "unit", "vm", "all")
VM_FILES = {"test_stage", "test_stage_scenes", "test_stage_bigtext", "test_qemu"}
AREAS = {            # test file stem -> area; every unit test file appears once
    "test_anim": "anim", "test_space": "anim", ...,
    "test_bridge": "guest", "test_protocol": "guest", ...,
    "test_serve": "serve", "test_service": "serve", "test_container": "serve", ...,
    "test_recorder": "output", "test_cli": "cli", "test_setup": "setup", "test_up": "setup",
    "test_anim_docs": "docs",
    "test_code_names": "meta", "test_win32": "meta", "test_units": "meta", "test_errors": "meta",
    "test_anim_boundary": "meta", "test_suites": "meta",
}
SLOW = {             # node ids (or a file stem for a whole file), measured >= 0.3 s
    "core/tests/test_recorder.py::test_a_run_without_cuts_writes_one_file_under_its_own_name", ...
}
```

The task that writes the tables fills `AREAS` by reading what each test file exercises; the
starting point is the per-area split measured in the audit. It fills `SLOW` from a
`--durations=0` run under `--suite=unit`, with CPU pressure noted.

The hook:

```python
def pytest_addoption(parser):
    parser.addoption("--suite", choices=SUITES, default="quick", help=...)

@pytest.hookimpl(tryfirst=True)       # before -m is applied, so -m sees the area marks
def pytest_collection_modifyitems(config, items):
    for item in items:
        stem = item.path.stem
        if stem in AREAS:
            item.add_marker(getattr(pytest.mark, AREAS[stem]))
        if item.nodeid in SLOW or stem in SLOW:
            item.add_marker(pytest.mark.slow)
    keep, out = split(items, config.getoption("suite"))
    if out:
        config.hook.pytest_deselected(items=out)
        items[:] = keep
        report_left_out(config, out)   # one line via the terminal reporter
```

`split` decides by two facts per item: whether it is a VM test (its file stem is in `VM_FILES`, or
it carries `stage` or `qemu`), and whether it is slow. `quick` keeps the items that are neither,
`unit` keeps those that aren't VM tests, `vm` keeps only VM tests, and `all` keeps everything.
Because the hook runs `tryfirst`, pytest's own `-m` and `-k` filtering runs afterwards on what is
left, so they can only narrow the selection (1.6). Leaving tests out through `pytest_deselected`
means they count as "deselected" in pytest's summary, and the extra line says which suite and how
to widen it (1.4, 1.5).

A file missing from `AREAS` gets no area mark. The new `core/tests/test_suites.py` fails on it
(2.4) by listing `core/tests/test_*.py` and `setup/tests/test_*.py` and checking each stem is in
`AREAS` or `VM_FILES`. The same file checks Requirement 4.4: it parses every test module with `ast`
and fails on an import of another `test_*` module. It also checks that every name in `SLOW` is a
real node id or stem, so a renamed test doesn't silently stop being slow.

`test_suites.py` also tests the selection itself, with `pytester` (pytest's own fixture, so no new
dependency): a tiny project containing the root conftest's logic, one plain, one slow and one
`stage` test. It asserts what each `--suite` selects, that `-m` narrows, that the left-out line
appears, and that naming a VM file under `quick` runs nothing and says so. To make the logic
testable without copying it, the tables and `split` live in `core/tests/suites.py`. The root
`conftest.py` imports them with a `sys.path` insert of `core/tests`, which `pythonpath` would
otherwise only provide after option parsing. That makes `suites.py` a helper module, like
`fakes.py`.

`pyproject.toml` gains ten marker lines (`slow` and the nine areas). `--strict-markers` is not
turned on by this spec.

## Kiro's Stop hook

`hooks.py` gets a `RULES` list of `(regex, areas)` pairs, where `areas` is a tuple of names or
`ALL`, plus one function:

```python
def areas_for(paths: list[str]) -> set[str] | None:   # None = run the whole quick suite
```

For each changed path, the first matching rule wins. Shared files (3.2) and unmatched paths (3.3)
return `None`. Source paths map by package: `core/art98/anim/` and `base/animation.py` to `anim`;
`core/art98/actions/` to `actions` and `anim` (the scene tests drive actions); `container/` to
`serve`; `output/` to `output`; `cli.py` to `cli`; `setup/` to `setup`; `desktop.py` and `state.py`
to `anim` and `actions`. A changed test file maps to its own area through `AREAS`, imported from
`core/tests/suites.py` (one home for the table). The non-Python rules are those in 3.4. The
docs-only case keeps `DOCS_TEST` (3.5).

The unit command becomes `[*PYTEST, "core/tests", "setup/tests", "-x"]`, with
`-m "anim or actions"` when `areas_for` returns a set. The default suite is `quick`, so the hook no
longer needs any `--ignore`. The failure text starts with `The quick unit tests for anim, actions`
or `The quick unit tests (all areas)` (3.6).

## Shared fakes

This is a move, not a rewrite. `fakes.py` takes the classes and functions listed in 4.1, verbatim.
The original test files import them from `fakes`. The fixtures that other files import by name
move into `core/tests/conftest.py`: `guest` and `scene` from `test_anim.py`, and `fake_viewer`
from `test_picture.py`. `fake_viewer` is autouse today, and only in the files that import it, so
in `conftest.py` it stays opt-in. It becomes a plain fixture that `test_picture.py`,
`test_notepad.py` and `test_bigtext.py` turn on with `pytestmark = pytest.mark.usefixtures(
"fake_viewer")`, which keeps behaviour identical (4.5). There are two `FakeEngine` copies; the move
keeps one, and the task compares them first and stops to ask if they differ in behaviour.

`vm_helpers.py` takes `HERE`, `WORK`, `SETTINGS`, `attached` and the stage `pytestmark` list
from `test_stage.py`. All three stage files import them from there.

Done means the same pass and skip counts under `--suite=unit` as before the move. That is 1220
passed and 36 skipped at a362453, and the task records the before and after numbers.

## ATTACH_TIMEOUT

```python
def _read_status(address, token: str, timeout: float | None = None) -> dict:
    timeout = ATTACH_TIMEOUT if timeout is None else timeout
```

The other readers of the constant (`:270`, `:282`) already read it at call time. The test gains
`assert time.monotonic() - began < 2`: the patched timeout plus margin, below the unpatched 3 s.

## Docs and CI

- CI: `uv run python -m pytest --suite=unit -q` on both Python versions. `testpaths` provides the
  paths.
- `AGENTS.md` "Quick start" and "Commands", `CONTRIBUTING.md` "Tests" and "Which tests a change
  needs", and `.kiro/steering/tests.md` get the same three commands: `uv run python -m pytest -q`
  (quick), `--suite=unit` (as CI), `--suite=vm` (VM). They also get a sentence on `-m <area>`, a
  line on `slow`, and the fakes' new home in "Writing tests". Every "Which tests need what" table
  gains `test_stage_bigtext.py`.
- The final report lists the `.shortcuts.local` changes for the owner (6.4).

## Risks

- **A wrong area.** If a test is mapped to the wrong area, the Stop hook can skip a test it
  needed. Mitigations: shared files run everything, unknown files run everything, the failure
  message names the areas, and CI runs the whole unit suite.
- **Leaving out slow tests by default** hides ffmpeg and socket failures until `--suite=unit` or
  CI. This is owner decision 1 in the requirements.
- **The hook order.** If a future pytest applies `-m` before `tryfirst` conftest hooks, area
  selection breaks. `test_suites.py` covers `-m anim` through `pytester`, so it would fail loudly.
- **Moving the fakes** touches the files that `spec/desktop-options` (in flight) also edits, mainly
  `test_desktop.py`'s `DesktopGuest`. `feat/desktop-options` also edits `test_stage.py`. So Tasks 1 and 2 run
  after that branch merges (owner decision 4).

## Testing

- `core/tests/test_suites.py`: the table checks, the import check and the `pytester` selection tests
  above.
- `test_service.py`: the elapsed-time bound.
- Before and after counts for the fakes move.
- The hook's `areas_for`: plain unit tests in `test_suites.py`, which imports `hooks.py` by path,
  covering a shared file, an unknown file, a `.c` file, a test file and the docs-only case.

## Owner decisions

Answered on 2026-12-04; see the list at the end of `requirements.md`. Decision 4 puts the two moves
last (Tasks 2 and 1 in `tasks.md`). Decision 5 means the stage files get no area marks.
