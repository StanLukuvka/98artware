"""Test selection for the whole repository: the --suite option, the area and slow marks, and
the one line that says what a suite left out. The tables live in core/tests/suites.py."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "core" / "tests"))

from suites import (
    AREAS,
    SUITES,
    VM_FILES,
    is_slow,
    left_out_message,
    split,
)


def pytest_addoption(parser):
    parser.addoption(
        "--suite",
        choices=SUITES,
        default="quick",
        help=(
            "which tests to run: quick (default: no VM and no slow tests), unit (all tests "
            "without a VM, as CI runs), vm (VM tests only), all (everything)"
        ),
    )


def _is_vm(item) -> bool:
    return (
        item.path.stem in VM_FILES
        or item.get_closest_marker("stage") is not None
        or item.get_closest_marker("qemu") is not None
    )


def _facts(item) -> tuple[bool, bool]:
    return _is_vm(item), item.get_closest_marker("slow") is not None


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    for item in items:
        stem = item.path.stem
        if stem in AREAS:
            item.add_marker(getattr(pytest.mark, AREAS[stem]))
        if is_slow(item.nodeid, stem):
            item.add_marker(pytest.mark.slow)

    suite = config.getoption("suite")
    kept, left_out = split(items, suite, _facts)
    if not left_out:
        return

    config.hook.pytest_deselected(items=left_out)
    items[:] = kept

    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is None:
        return
    vm = sum(_is_vm(item) for item in left_out)
    unit_items = [item for item in left_out if not _is_vm(item)]
    unit = len(unit_items)
    slow = sum(item.get_closest_marker("slow") is not None for item in unit_items)
    message = left_out_message(suite, slow=slow, vm=vm, unit=unit)
    if message:
        reporter.write_line(message)
