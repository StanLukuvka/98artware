"""Checks on the suite selection itself: every test file has an area or is a VM file, the slow
list names real tests, no test module imports another, and each suite selects what it says.
The selection tests run a tiny project in pytester that gets copies of the real root conftest.py
and core/tests/suites.py."""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path

import pytest
from suites import AREAS, SLOW, SUITES, VM_FILES, keeps, left_out_message, split

pytest_plugins = ["pytester"]

REPO = Path(__file__).resolve().parents[2]
TEST_DIRS = (REPO / "core" / "tests", REPO / "setup" / "tests")
ROOT_CONFTEST = REPO / "conftest.py"
SUITES_FILE = REPO / "core" / "tests" / "suites.py"
NINE_AREAS = frozenset(
    {"anim", "actions", "guest", "serve", "output", "cli", "setup", "docs", "meta"}
)
FACTS = ((False, False), (False, True), (True, False), (True, True))  # (is_vm, slow)
EXPECTED = {
    "quick": {
        (False, False): True,
        (False, True): False,
        (True, False): False,
        (True, True): False,
    },
    "unit": {
        (False, False): True,
        (False, True): True,
        (True, False): False,
        (True, True): False,
    },
    "vm": {
        (False, False): False,
        (False, True): False,
        (True, False): True,
        (True, True): True,
    },
    "all": dict.fromkeys(FACTS, True),
}


def _test_files() -> list[Path]:
    paths = (path for directory in TEST_DIRS for path in directory.glob("test_*.py"))
    return sorted(paths)


def _function_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def test_every_test_file_has_an_area_or_is_a_vm_file():
    known = set(AREAS) | VM_FILES
    missing = [
        path.relative_to(REPO).as_posix()
        for path in _test_files()
        if path.stem not in known
    ]
    assert not missing, (
        "test files missing from AREAS or VM_FILES in core/tests/suites.py: "
        + ", ".join(missing)
    )


def test_every_area_is_one_of_the_nine_areas():
    bad = sorted(
        f"{stem}: {area}" for stem, area in AREAS.items() if area not in NINE_AREAS
    )
    assert not bad, f"AREAS values that are not one of the nine areas: {bad}"


def test_no_test_file_is_both_an_area_and_a_vm_file():
    both = sorted(set(AREAS) & VM_FILES)
    assert not both, f"test files listed in both AREAS and VM_FILES: {both}"


def test_every_slow_entry_names_a_real_test():
    bad = []
    for entry in sorted(SLOW):
        if "::" not in entry:
            if not any(
                (directory / f"{entry}.py").is_file() for directory in TEST_DIRS
            ):
                bad.append(entry)
            continue
        path = REPO / entry.split("::")[0]
        name = entry.split("::")[-1].split("[", 1)[0]
        if not path.is_file() or name not in _function_names(path):
            bad.append(entry)
    assert not bad, f"SLOW entries that are not existing tests: {bad}"


@pytest.mark.xfail(strict=True, reason="the fakes move is Tasks 1 and 2")
def test_a_test_module_never_imports_another_test_module():
    found = []
    for path in _test_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            else:
                continue
            for module in modules:
                if module.split(".")[-1].startswith("test_"):
                    name = path.relative_to(REPO).as_posix()
                    found.append(f"{name}: {module}")
    assert not found, "test modules import other test modules: " + "; ".join(found)


@pytest.mark.parametrize(
    ("suite", "is_vm", "slow"),
    [(suite, is_vm, slow) for suite in SUITES for is_vm, slow in FACTS],
)
def test_each_suite_keeps_a_test_by_whether_it_is_a_vm_test_and_whether_it_is_slow(
    suite, is_vm, slow
):
    assert keeps(suite, is_vm, slow) == EXPECTED[suite][(is_vm, slow)]


def test_split_keeps_the_selected_tests_in_order_and_returns_the_rest():
    facts = {"plain": (False, False), "slow": (False, True), "vm": (True, False)}
    kept, left_out = split(["plain", "slow", "vm"], "quick", facts.__getitem__)
    assert kept == ["plain"]
    assert left_out == ["slow", "vm"]


@pytest.mark.parametrize(
    ("suite", "slow", "vm", "unit", "expected"),
    [
        (
            "quick",
            19,
            0,
            19,
            "quick suite: 19 slow tests left out; --suite=unit runs what CI runs",
        ),
        (
            "quick",
            0,
            42,
            100,
            "quick suite: 42 VM tests left out; --suite=unit runs what CI runs",
        ),
        (
            "quick",
            1,
            1,
            5,
            (
                "quick suite: 1 slow tests and 1 VM tests left out; "
                "--suite=unit runs what CI runs"
            ),
        ),
        (
            "unit",
            0,
            3,
            10,
            "unit suite: 3 VM tests left out; --suite=vm runs them",
        ),
        (
            "vm",
            0,
            0,
            7,
            "vm suite: 7 unit tests left out; --suite=unit runs them",
        ),
    ],
)
def test_a_suite_says_how_many_tests_it_left_out_and_which_option_runs_them(
    suite, slow, vm, unit, expected
):
    assert left_out_message(suite, slow=slow, vm=vm, unit=unit) == expected


@pytest.mark.parametrize(
    ("suite", "slow", "vm", "unit"),
    [
        ("quick", 0, 0, 10),
        ("unit", 3, 0, 10),
        ("unit", 0, 0, 10),
        ("vm", 0, 5, 0),
        ("all", 2, 5, 10),
    ],
)
def test_a_suite_that_leaves_nothing_out_prints_no_line(suite, slow, vm, unit):
    assert left_out_message(suite, slow=slow, vm=vm, unit=unit) is None


@pytest.fixture
def project(pytester, monkeypatch):
    # The outer session imported these modules under their basenames. The tiny project has
    # modules with the same names, so the outer copies are dropped while it runs.
    for name in ("suites", "test_anim", "test_cli", "test_stage"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    pytester.path.joinpath("conftest.py").write_text(
        ROOT_CONFTEST.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    tests = pytester.path / "core" / "tests"
    tests.mkdir(parents=True)
    tests.joinpath("suites.py").write_text(
        SUITES_FILE.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    markers = [
        "slow: a unit test that takes 0.3 s or more",
        "stage: a test that needs the running VM service",
        "qemu: a test that needs host QEMU",
        *(f"{area}: the {area} area" for area in sorted(NINE_AREAS)),
    ]
    marker_lines = "".join(f'    "{marker}",\n' for marker in markers)
    pytester.path.joinpath("pyproject.toml").write_text(
        f"[tool.pytest.ini_options]\nmarkers = [\n{marker_lines}]\n",
        encoding="utf-8",
    )
    tests.joinpath("test_anim.py").write_text(
        "def test_plain_anim():\n    pass\n",
        encoding="utf-8",
    )
    tests.joinpath("test_cli.py").write_text(
        "import pytest\n\n\ndef test_plain_cli():\n    pass\n\n\n"
        "@pytest.mark.slow\ndef test_slow_cli():\n    pass\n",
        encoding="utf-8",
    )
    tests.joinpath("test_stage.py").write_text(
        "def test_stage_vm():\n    pass\n",
        encoding="utf-8",
    )
    return pytester


def test_a_default_run_takes_only_the_quick_tests(project):
    result = project.runpytest()
    result.assert_outcomes(passed=2, deselected=2)
    result.stdout.fnmatch_lines(
        ["quick suite: 1 slow tests and 1 VM tests left out*"],
    )


def test_the_unit_suite_takes_every_test_without_a_vm(project):
    result = project.runpytest("--suite=unit")
    result.assert_outcomes(passed=3, deselected=1)
    result.stdout.fnmatch_lines(
        ["unit suite: 1 VM tests left out; --suite=vm runs them"],
    )


def test_the_vm_suite_takes_only_the_vm_tests(project):
    result = project.runpytest("--suite=vm")
    result.assert_outcomes(passed=1, deselected=3)


def test_the_all_suite_takes_everything_and_prints_no_left_out_line(project):
    result = project.runpytest("--suite=all")
    result.assert_outcomes(passed=4)
    result.stdout.no_fnmatch_line("*left out*")


def test_a_marker_narrows_the_default_suite_to_one_area(project):
    result = project.runpytest("-m", "anim")
    result.assert_outcomes(passed=1, deselected=3)


def test_an_area_marker_works_within_the_unit_suite(project):
    result = project.runpytest("--suite=unit", "-m", "cli")
    result.assert_outcomes(passed=2, deselected=2)


def test_naming_a_vm_file_under_the_quick_suite_runs_nothing_and_says_why(project):
    result = project.runpytest("core/tests/test_stage.py")
    result.assert_outcomes(passed=0, deselected=1)
    result.stdout.fnmatch_lines(
        ["quick suite: 1 VM tests left out*"],
    )


HOOKS_FILE = REPO / ".kiro" / "scripts" / "hooks.py"


def _load_hooks():
    spec = importlib.util.spec_from_file_location("kiro_hooks", HOOKS_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hooks = _load_hooks()


@pytest.mark.parametrize(
    ("paths", "areas"),
    [
        (["core/art98/anim/scene.py"], {"anim"}),
        (["core/art98/actions/pointer.py"], {"actions", "anim"}),
        (["core/art98/cli.py"], {"cli"}),
        (["guest/call_proxy/agent.c"], {"guest", "serve"}),
        (["docs/design/code-names.md"], {"meta"}),
        (["docs/tour.md"], {"docs", "serve"}),
        (["core/tests/test_recorder.py"], {"output"}),
        (["core/tests/test_stage.py"], set()),
        (["core/art98/cli.py", "core/tests/test_recorder.py"], {"cli", "output"}),
        (["core/art98/guest/bridge.py"], None),
        (["core/tests/fakes.py"], None),
        (["conftest.py"], None),
        (["notes/odd.txt"], None),
    ],
)
def test_a_changed_path_maps_to_the_areas_it_touches(paths, areas):
    assert hooks.areas_for(paths) == areas


@pytest.mark.parametrize(
    ("paths", "expected"),
    [
        (["docs/scenes/tutorial.md"], True),
        (["docs/scenes/tutorial.md", "core/art98/cli.py"], False),
        (["docs/tour.md"], False),
        ([], False),
    ],
)
def test_the_docs_only_check_passes_only_for_scene_pages(paths, expected):
    assert hooks.docs_only(paths) is expected


def test_a_changed_cli_module_runs_only_the_cli_area():
    command, label = hooks.unit_command(["core/art98/cli.py"])
    assert command[-2:] == ["-m", "cli"]
    assert label == "The quick unit tests for cli"


def test_a_shared_file_runs_every_quick_test_and_says_all_areas():
    command, label = hooks.unit_command(["core/tests/fakes.py"])
    assert command == hooks.UNIT_TESTS
    assert label == "The quick unit tests (all areas)"


def test_only_a_vm_test_file_changed_runs_no_unit_tests():
    assert hooks.unit_command(["core/tests/test_stage.py"]) is None
