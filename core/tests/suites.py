"""Which tests each suite runs: the tables (areas, VM test files, slow tests) and the pure
selection rule. The root conftest.py applies it at collection time. This module imports
neither pytest nor art98, so the tests of the selection rule and the Kiro hook can load it
without a test session."""

from __future__ import annotations

from collections.abc import Callable, Iterable

SUITES = ("quick", "unit", "vm", "all")

# Test files that need the running VM service, the prepared image or host QEMU.
VM_FILES = frozenset(
    {"test_stage", "test_stage_scenes", "test_stage_bigtext", "test_qemu"}
)

# Test file stem -> area. Every unit test file under core/tests and setup/tests appears once.
AREAS = {
    "test_agent_wine": "guest",
    "test_anim": "anim",
    "test_anim_boundary": "meta",
    "test_anim_docs": "docs",
    "test_backdrop": "actions",
    "test_bigtext": "actions",
    "test_bigtext_image": "actions",
    "test_bridge": "guest",
    "test_cli": "cli",
    "test_code_names": "meta",
    "test_container": "serve",
    "test_desktop": "anim",
    "test_desktop_icon": "actions",
    "test_desktop_options": "anim",
    "test_dialog": "actions",
    "test_disc": "guest",
    "test_drift": "anim",
    "test_errors": "meta",
    "test_freshness": "serve",
    "test_guestfiles": "guest",
    "test_icons": "guest",
    "test_legacy": "cli",
    "test_meta_properties": "anim",
    "test_motions": "actions",
    "test_notepad": "actions",
    "test_picture": "actions",
    "test_programs": "actions",
    "test_protocol": "guest",
    "test_qemu_lifecycle": "guest",
    "test_recorder": "output",
    "test_remote": "cli",
    "test_scene_deps_properties": "anim",
    "test_serve": "serve",
    "test_service": "serve",
    "test_settings": "cli",
    "test_setup": "setup",
    "test_space": "anim",
    "test_state": "anim",
    "test_suites": "meta",
    "test_text_mask": "guest",
    "test_units": "meta",
    "test_up": "setup",
    "test_wallpaper_state": "actions",
    "test_win32": "meta",
}

# Slow tests: every call at 0.30 s or more, measured by Claude Code on 2026-12-04 with
# `--durations=0` under `--suite=unit`. CPU pressure some avg10 3.11 before the run and 0.54
# after; another job was running. The attach-timeout test is here, although Task 5 makes it
# fast, because it was measured before that change.
SLOW = frozenset(
    {
        "core/tests/test_recorder.py::test_a_gif_render_makes_one_gif_and_keeps_the_clips_as_mp4",
        "core/tests/test_recorder.py::test_clip_numbers_follow_position_when_named_and_numbered_cuts_mix[True]",
        "core/tests/test_recorder.py::test_clip_numbers_follow_position_when_named_and_numbered_cuts_mix[False]",
        "core/tests/test_meta_properties.py::test_a_malformed_meta_file_never_crashes_the_reader",
        "core/tests/test_recorder.py::test_a_gif_and_mp4_render_with_keep_clips_false",
        "core/tests/test_recorder.py::test_cuts_number_the_clips_after_the_output",
        "core/tests/test_recorder.py::test_a_successful_render_replaces_the_earlier_files_with_final_names",
        "core/tests/test_recorder.py::test_render_joins_the_clips_and_keeps_them_beside_the_output",
        "core/tests/test_recorder.py::test_a_failed_clip_encode_leaves_the_earlier_render_alone",
        "core/tests/test_container.py::test_on_a_unix_socket_screenshots_go_through_the_shared_folder",
        "core/tests/test_serve.py::test_serve_exits_when_the_vm_dies",
        "core/tests/test_service.py::test_wait_raises_busy_when_the_first_never_releases",
        "core/tests/test_recorder.py::test_a_run_without_cuts_writes_one_file_under_its_own_name",
        "core/tests/test_recorder.py::test_render_records_on_a_given_session_and_does_not_close_it",
        "core/tests/test_recorder.py::test_stale_clips_are_reported_not_deleted",
        "core/tests/test_recorder.py::test_render_keep_clips_false_leaves_only_the_output",
        "core/tests/test_service.py::test_wait_retries_busy_until_the_first_attach_releases",
        "core/tests/test_service.py::test_a_failed_ping_after_the_revert_frees_the_slot",
        "core/tests/test_serve.py::test_close_returns_only_after_the_slot_is_free",
        # core/tests/test_suites.py: measured by Claude Code on 2026-12-04, CPU pressure
        # some avg10 1.26 before and 0.84 after; each took 0.30-0.40 s.
        "core/tests/test_suites.py::test_a_default_run_takes_only_the_quick_tests",
        "core/tests/test_suites.py::test_a_marker_narrows_the_default_suite_to_one_area",
        "core/tests/test_suites.py::test_the_vm_suite_takes_only_the_vm_tests",
        "core/tests/test_suites.py::test_naming_a_vm_file_under_the_quick_suite_runs_nothing_and_says_why",
        "core/tests/test_suites.py::test_the_all_suite_takes_everything_and_prints_no_left_out_line",
        "core/tests/test_suites.py::test_the_unit_suite_takes_every_test_without_a_vm",
        "core/tests/test_suites.py::test_an_area_marker_works_within_the_unit_suite",
    }
)


def is_slow(nodeid: str, stem: str) -> bool:
    """True when the test id or its whole file is in SLOW."""
    return nodeid in SLOW or stem in SLOW


def keeps(suite: str, is_vm: bool, slow: bool) -> bool:
    """Whether `suite` runs a test with these two facts."""
    if suite == "all":
        return True
    if suite == "vm":
        return is_vm
    if suite == "unit":
        return not is_vm
    if suite == "quick":
        return not is_vm and not slow
    raise ValueError(f"unknown suite {suite!r}; expected one of {SUITES}")


def split(items: Iterable, suite: str, facts: Callable[[object], tuple[bool, bool]]):
    """Split `items` into (kept, left_out) for `suite`. `facts(item)` returns (is_vm, slow)."""
    kept, left_out = [], []
    for item in items:
        is_vm, slow = facts(item)
        (kept if keeps(suite, is_vm, slow) else left_out).append(item)
    return kept, left_out


def left_out_message(suite: str, slow: int, vm: int, unit: int) -> str | None:
    """The one line that says what a suite left out, or None when it left nothing out.
    `slow` counts slow unit tests, `vm` VM tests, and `unit` every non-VM test."""
    if suite == "quick" and (slow or vm):
        parts = []
        if slow:
            parts.append(f"{slow} slow tests")
        if vm:
            parts.append(f"{vm} VM tests")
        return (
            f"quick suite: {' and '.join(parts)} left out; "
            "--suite=unit runs what CI runs"
        )
    if suite == "unit" and vm:
        return f"unit suite: {vm} VM tests left out; --suite=vm runs them"
    if suite == "vm" and unit:
        return f"vm suite: {unit} unit tests left out; --suite=unit runs them"
    return None
