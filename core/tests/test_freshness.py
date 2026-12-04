"""Stale-build warnings: digests and git commit time in a temp tree, a fake container engine."""

import os
import subprocess

from art98.container import freshness
from art98.container.freshness import (
    agent_warnings,
    container_warning,
    digests,
    inspect_created,
    parse_created,
    stale_warnings,
)
from art98.guest.bridge import BridgeError

OLD, NEW = 1_000_000_000, 1_900_000_000


def touch(path, when):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x")
    os.utime(path, (when, when))


def digest_file(root):
    """Write guest/build/sources.sha256 for the current sources."""
    lines = [
        f"{freshness.source_digest(root / 'guest' / src)}  {src}"
        for _, src in freshness.PROGRAMS
    ]
    (root / "guest" / "build" / "sources.sha256").write_text("\n".join(lines))


def tree(tmp_path, build=NEW, image=NEW):
    root = tmp_path / "repo"
    for built, source in freshness.PROGRAMS:
        touch(root / "guest" / source, 1_500_000_000)
        touch(root / "guest" / "build" / built, build)
    touch(root / "setup" / "Dockerfile", 1_500_000_000)
    touch(tmp_path / "work" / "image.json", image)
    digest_file(root)
    return root, tmp_path / "work"


def git(root, *args, when=None):
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{when} +0000"
    subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        env=env,
    )


def committed(root, when):
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "a", when=when)


def test_current_tree_is_quiet(tmp_path):
    root, _ = tree(tmp_path)
    assert stale_warnings(root=root) == []


def test_exe_older_than_source_by_mtime_but_digest_matches_is_quiet(tmp_path):
    root, _ = tree(tmp_path, build=OLD)  # the source mtimes are newer than the exes
    assert stale_warnings(root=root) == []


def test_edited_source_warns_by_name(tmp_path):
    root, _ = tree(tmp_path)
    (root / "guest" / "picture_viewer" / "view.c").write_bytes(b"edited")
    (line,) = stale_warnings(root=root)
    assert "view.exe was built from an older picture_viewer/view.c" in line


def test_no_digest_file_is_quiet(tmp_path):
    root, _ = tree(tmp_path, build=OLD)
    (root / "guest" / "build" / "sources.sha256").unlink()
    assert stale_warnings(root=root) == []


def test_digests_parser(tmp_path):
    f = tmp_path / "s"
    f.write_text("ab12  call_proxy/agent.c\ncd34 picture_viewer/view.c\njunk\n")
    assert digests(f) == {"call_proxy/agent.c": "ab12"}  # needs sha256sum's two spaces
    assert digests(tmp_path / "missing") is None


def test_mbr_is_not_a_render_time_check(tmp_path):
    root, _ = tree(tmp_path)
    touch(root / "guest" / "build" / "mbr.bin", OLD)
    assert stale_warnings(root=root) == []


def test_a_commit_after_the_image_does_not_warn_about_the_agent(tmp_path):
    root, _ = tree(tmp_path, image=1_700_000_000)
    agent = root / "guest" / "call_proxy" / "agent.c"
    committed(root, 1_600_000_000)  # before image.json
    touch(agent, NEW)  # what a pull does: newer mtime, same content
    assert stale_warnings(root=root) == []
    agent.write_bytes(b"new agent")
    git(root, "commit", "-qam", "b", when=1_800_000_000)  # after image.json
    os.utime(agent, (OLD, OLD))
    digest_file(root)
    assert stale_warnings(root=root) == []


def test_a_newer_agent_source_does_not_warn_about_the_image(tmp_path):
    root, _ = tree(tmp_path, image=OLD)  # agent.c is 1.5e9, image.json is older
    assert stale_warnings(root=root) == []


def test_a_pure_move_is_not_a_change_but_an_edit_after_it_is(tmp_path):
    root, _ = tree(tmp_path, image=1_700_000_000)
    committed(root, 1_600_000_000)
    (root / "guest" / "moved").mkdir()
    git(root, "mv", "guest/call_proxy/agent.c", "guest/moved/agent.c")
    git(root, "commit", "-qm", "move", when=1_800_000_000)  # after image.json
    moved = root / "guest" / "moved" / "agent.c"
    os.utime(moved, (OLD, OLD))
    assert not freshness.code_changed_since(
        root, ["guest/moved/agent.c"], 1_700_000_000
    )
    moved.write_bytes(b"edited")
    git(root, "commit", "-qam", "edit", when=1_900_000_000)
    os.utime(moved, (OLD, OLD))
    assert freshness.code_changed_since(root, ["guest/moved/agent.c"], 1_700_000_000)


def test_git_uncommitted_edit_is_a_change_to_the_code(tmp_path):
    root, _ = tree(tmp_path, image=1_700_000_000)
    agent = root / "guest" / "call_proxy" / "agent.c"
    committed(root, 1_600_000_000)
    agent.write_bytes(b"edit")
    os.utime(agent, (1_800_000_000, 1_800_000_000))
    assert freshness.code_changed_since(
        root, ["guest/call_proxy/agent.c"], 1_700_000_000
    )


def test_a_copy_inside_another_repo_does_not_read_its_history(tmp_path):
    root, _ = tree(tmp_path, image=1_700_000_000)
    committed(
        tmp_path, 1_800_000_000
    )  # the parent repo owns repo/, root is not its toplevel
    assert stale_warnings(root=root) == []  # mtime fallback: sources are older


def test_without_git_the_mtime_rule_has_a_60s_margin(tmp_path):
    root, _ = tree(tmp_path)
    agent = ["guest/call_proxy/agent.c"]
    os.utime(root / agent[0], (NEW + 30, NEW + 30))
    assert not freshness.code_changed_since(root, agent, NEW)  # within the margin
    os.utime(root / agent[0], (NEW + 120, NEW + 120))
    assert freshness.code_changed_since(root, agent, NEW)


def test_a_package_without_a_checkout_is_quiet(tmp_path):
    assert stale_warnings(root=tmp_path / "nowhere") == []


class FakeBridge:
    """Stands in for the bridge: get_file returns `data`, or raises `error`."""

    def __init__(self, data=b"", error=None):
        self.data, self.error, self.paths = data, error, []

    def get_file(self, path):
        self.paths.append(path)
        if self.error:
            raise self.error
        return self.data


def built_agent(root):
    return (root / "guest" / "build" / "agent.exe").read_bytes()


def test_matching_guest_agent_gives_no_warning(tmp_path):
    root, _ = tree(tmp_path)
    bridge = FakeBridge(built_agent(root))
    assert agent_warnings(bridge, root=root) == []
    assert bridge.paths == [r"C:\ART98\AGENT.EXE"]


def test_different_guest_agent_gives_the_one_warning(tmp_path):
    root, _ = tree(tmp_path)
    (line,) = agent_warnings(FakeBridge(b"an older agent"), root=root)
    assert line == (
        "the prepared image runs an older AGENT.EXE than guest/build/agent.exe; "
        "rebuilding the image means a full reinstall: `art98 setup --from vm`"
    )


def test_no_built_agent_gives_no_warning_and_never_reads_the_guest(tmp_path):
    root, _ = tree(tmp_path)
    (root / "guest" / "build" / "agent.exe").unlink()
    bridge = FakeBridge(b"anything")
    assert agent_warnings(bridge, root=root) == []
    assert bridge.paths == []


def test_a_bridge_error_from_the_read_gives_no_warning(tmp_path):
    root, _ = tree(tmp_path)
    bridge = FakeBridge(error=BridgeError("guest refused the read"))
    assert agent_warnings(bridge, root=root) == []


class FakeEngine:
    def __init__(self, text, code=0):
        self.text, self.code, self.calls = text, code, []

    def __call__(self, *args, **kwargs):
        self.calls.append(args)
        return subprocess.CompletedProcess(args, self.code, stdout=self.text.encode())


def test_container_image_older_than_code_warns(tmp_path):
    root, _ = tree(tmp_path)
    for created in (
        "2001-09-09T01:46:40.123456789Z",
        "2001-09-09 01:46:40.1 +0000 UTC",
    ):
        engine = FakeEngine(created)
        exists, when = inspect_created(engine, "img")
        assert exists and len(engine.calls) == 1  # one inspect
        (line,) = container_warning(when, "img", root)
        assert "art98 up --rebuild" in line


def test_container_image_newer_than_code_is_quiet(tmp_path):
    root, _ = tree(tmp_path)
    when = inspect_created(FakeEngine("2090-01-01T00:00:00Z"), "img")[1]
    assert container_warning(when, "img", root) == []


def test_unreadable_or_missing_image_is_quiet(tmp_path):
    root, _ = tree(tmp_path)
    assert (
        container_warning(inspect_created(FakeEngine("garbage"), "i")[1], "i", root)
        == []
    )
    assert inspect_created(FakeEngine("", code=1), "i") == (False, None)


def test_parse_created():
    assert parse_created("2001-09-09T01:46:40Z") == 1_000_000_000
    assert parse_created("nonsense") is None


def test_warn_prints_each_stale_line_to_stderr(monkeypatch, capsys):
    monkeypatch.setattr(freshness, "stale_warnings", lambda: ["one stale file"])
    freshness.warn()
    assert capsys.readouterr().err == "warning: one stale file\n"
