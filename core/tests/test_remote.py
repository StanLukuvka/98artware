"""Remote rendering: the CLI sends the scene file to a server and fetches the MP4.

A stub server on 127.0.0.1 stands in for it, so no VM and no network are needed.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from art98 import cli, remote
from art98.errors import MissingFile

JOB = "abc"
VIDEO = b"\x00\x00\x00 ftypmp42 not really a video"
DONE = (200, {"job": JOB, "status": "done", "render_seconds": 1.5})
RUNNING = (200, {"job": JOB, "status": "running", "render_seconds": 0})


class Stub:
    """What the server answers, and every request it got."""

    def __init__(self):
        self.submit = (202, {"job": JOB, "status": "queued"})
        self.polls = [DONE]  # the last one repeats
        self.video = (200, VIDEO)
        self.seen = []  # (method, path, headers, body)
        self.location = None  # sent as Location on a 3xx

    def answer(self, method, path):
        if method == "POST":
            return self.submit
        if path.endswith("/video"):
            return self.video
        reply = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
        return reply


def serve(state):
    """Run `state` as a server on a free port and return the server."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle_any(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(size)
            headers = {k.lower(): v for k, v in self.headers.items()}
            state.seen.append((self.command, self.path, headers, body))
            code, payload = state.answer(self.command, self.path)
            if isinstance(payload, bytes):
                data = payload
            elif isinstance(payload, str):
                data = payload.encode()
            else:
                data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            if state.location:
                self.send_header("Location", state.location)
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = handle_any

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    return server


@pytest.fixture
def stub():
    state = Stub()
    server = serve(state)
    yield state
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setattr(remote, "POLL_SECONDS", 0.01)
    monkeypatch.delenv("ART98_REMOTE", raising=False)
    monkeypatch.delenv("ART98_TRACE", raising=False)
    monkeypatch.chdir(tmp_path)  # default outputs land here


def write_config(tmp_path, url, headers=None, name="remote.json"):
    path = tmp_path / name
    data = {"url": url} if headers is None else {"url": url, "headers": headers}
    path.write_text(json.dumps(data))
    return path


@pytest.fixture
def scene(tmp_path):
    path = tmp_path / "demo.py"
    path.write_text("class Demo:\n    pass\n")
    return path


@pytest.fixture
def config(stub, tmp_path):
    return write_config(tmp_path, stub.url, {"X-Test": "yes"})


def test_a_done_job_writes_the_video(stub, config, scene, tmp_path, capsys):
    stub.polls = [RUNNING, RUNNING, DONE]
    out = tmp_path / "out.mp4"
    assert remote.render(config, scene, "Demo", out) == out
    assert out.read_bytes() == VIDEO
    assert not (tmp_path / "out.mp4.part").exists()
    assert capsys.readouterr().err == f"rendering on {stub.url} (job {JOB})\n"
    paths = [(method, path) for method, path, _, _ in stub.seen]
    assert paths[0] == ("POST", "/render")
    assert paths[-1] == ("GET", f"/jobs/{JOB}/video")
    assert paths.count(("GET", f"/jobs/{JOB}")) == 3
    assert all(headers["x-test"] == "yes" for _, _, headers, _ in stub.seen)


def test_the_scene_goes_up_as_a_multipart_form(stub, config, scene, tmp_path):
    remote.render(config, scene, "Demo", tmp_path / "out.mp4")
    _, _, headers, body = stub.seen[0]
    assert headers["content-type"].startswith("multipart/form-data; boundary=")
    assert b'name="scene"; filename="demo.py"' in body
    assert b"class Demo:\n    pass\n" in body
    assert b'name="name"\r\n\r\nDemo\r\n' in body


def test_the_name_field_is_left_out_without_a_scene_class(stub, config, scene):
    remote.render(config, scene, None, None)
    assert b'name="name"' not in stub.seen[0][3]
    assert (scene.parent / "demo.mp4").read_bytes() == VIDEO


def test_a_failed_job_raises_the_servers_error(stub, config, scene, tmp_path):
    stub.polls = [RUNNING, (200, {"job": JOB, "status": "failed", "error": "boom"})]
    with pytest.raises(remote.RemoteError, match="^boom$"):
        remote.render(config, scene, None, tmp_path / "out.mp4")
    assert not (tmp_path / "out.mp4").exists()


@pytest.mark.parametrize("code", [401, 403])
def test_access_refused_says_to_check_the_headers(stub, config, scene, code):
    stub.submit = (code, "<html>Cloudflare Access login</html>")
    with pytest.raises(remote.RemoteError, match="access refused.*headers"):
        remote.render(config, scene, None, None)


def test_a_full_queue_says_to_try_later(stub, config, scene):
    stub.submit = (503, {"error": "queue full"})
    with pytest.raises(remote.RemoteError, match="queue is full.*few minutes"):
        remote.render(config, scene, None, None)


def test_a_400_on_submit_gives_the_servers_error(stub, config, scene):
    stub.submit = (400, {"error": "scene has no Scene class"})
    with pytest.raises(remote.RemoteError, match="^scene has no Scene class$"):
        remote.render(config, scene, None, None)


@pytest.mark.parametrize("code", [200, 500])
def test_a_reply_that_is_not_json_names_the_status_and_url(stub, config, scene, code):
    stub.submit = (code, "<html>sign in</html>")
    message = f"HTTP {code} from {stub.url}/render" if code == 500 else f"HTTP {code}"
    with pytest.raises(remote.RemoteError, match=message):
        remote.render(config, scene, None, None)


def test_a_redirect_is_not_followed_and_leaks_nothing(stub, config, scene):
    other = Stub()
    server = serve(other)
    try:
        stub.location = other.url + "/login"
        stub.submit = (302, "")
        with pytest.raises(remote.RemoteError, match="redirected to") as info:
            remote.render(config, scene, None, None)
    finally:
        server.shutdown()
        server.server_close()
    assert other.seen == []
    assert "yes" not in str(info.value)


def test_an_html_page_instead_of_a_video_is_refused(stub, config, scene, tmp_path):
    stub.video = (200, "<html>sign in</html>")
    out = tmp_path / "out.mp4"
    with pytest.raises(remote.RemoteError, match="isn't an MP4"):
        remote.render(config, scene, None, out)
    assert not out.exists()
    assert not (tmp_path / "out.mp4.part").exists()


def test_a_write_failure_is_one_error_and_leaves_no_part(stub, config, scene, tmp_path):
    out = tmp_path / "out.mp4"
    out.mkdir()  # a folder where the MP4 should go: the rename fails
    with pytest.raises(remote.RemoteError, match="can't write .*out.mp4"):
        remote.render(config, scene, None, out)
    assert out.is_dir()
    assert not (tmp_path / "out.mp4.part").exists()


def test_the_output_folder_is_made_before_the_render_is_sent(
    stub, config, scene, tmp_path
):
    out = tmp_path / "new" / "deeper" / "out.mp4"
    assert remote.render(config, scene, None, out) == out
    assert out.read_bytes() == VIDEO
    assert not (tmp_path / "new" / "deeper" / "out.mp4.part").exists()


def test_a_file_in_the_output_folder_is_refused_before_any_request(
    stub, config, scene, tmp_path
):
    (tmp_path / "blocked").write_bytes(b"a file")
    with pytest.raises(remote.RemoteError, match="can't write .*blocked"):
        remote.render(config, scene, None, tmp_path / "blocked" / "out.mp4")
    assert stub.seen == []


def test_a_gone_video_says_the_job_is_gone(stub, config, scene):
    stub.video = (404, "")
    with pytest.raises(remote.RemoteError, match=f"job {JOB} is gone or not ready"):
        remote.render(config, scene, None, None)


def test_an_error_while_polling_ends_with_the_job(stub, config, scene):
    stub.polls = [(503, {})]
    with pytest.raises(remote.RemoteError, match=rf"few minutes \(job {JOB}\)$"):
        remote.render(config, scene, None, None)


def test_a_server_that_is_not_there_is_cant_reach(tmp_path, scene):
    config = write_config(tmp_path, "http://127.0.0.1:1")
    with pytest.raises(remote.RemoteError, match="can't reach http://127.0.0.1:1"):
        remote.render(config, scene, None, None)


def test_a_job_that_never_finishes_gives_up_naming_the_job(stub, config, scene):
    stub.polls = [RUNNING]
    with pytest.raises(remote.RemoteError, match=f"job {JOB}"):
        remote.render(config, scene, None, None, limit=0.05)


def test_a_missing_scene_file_is_one_error(config, tmp_path):
    with pytest.raises(MissingFile, match="nope.py not found"):
        remote.render(config, tmp_path / "nope.py", None, None)


def test_a_scene_over_512_kb_is_refused_before_sending(stub, config, tmp_path):
    big = tmp_path / "big.py"
    big.write_bytes(b"#" * (512 * 1024 + 1))
    with pytest.raises(remote.RemoteError, match="over 512 KB"):
        remote.render(config, big, None, None)
    assert stub.seen == []


def test_header_values_expand_variables(monkeypatch, tmp_path):
    monkeypatch.setenv("ART98_TEST_ID", "abc123")
    path = write_config(tmp_path, "https://x.example/", {"Id": "${ART98_TEST_ID}.z"})
    assert remote.load_config(path) == ("https://x.example", {"Id": "abc123.z"})


def test_an_unset_variable_is_named(monkeypatch, tmp_path):
    monkeypatch.delenv("ART98_TEST_MISSING", raising=False)
    path = write_config(tmp_path, "https://x.example", {"Id": "${ART98_TEST_MISSING}"})
    with pytest.raises(remote.RemoteError, match="ART98_TEST_MISSING"):
        remote.load_config(path)


@pytest.mark.parametrize(
    "data",
    [
        {"url": "ftp://x.example"},
        {"headers": {}},
        {"url": "https://x.example", "headers": ["a"]},
        {"url": "https://x.example", "headers": {"a": 1}},
        ["https://x.example"],
    ],
)
def test_a_bad_remote_file_is_one_error(tmp_path, data):
    path = tmp_path / "remote.json"
    path.write_text(json.dumps(data))
    with pytest.raises(remote.RemoteError):
        remote.load_config(path)


def test_the_headers_are_optional(tmp_path):
    path = write_config(tmp_path, "http://x.example")
    assert remote.load_config(path) == ("http://x.example", {})


def test_the_option_wins_over_the_variable(stub, config, scene, tmp_path, monkeypatch):
    monkeypatch.setenv("ART98_REMOTE", str(tmp_path / "other.json"))  # does not exist
    out = tmp_path / "out.mp4"
    argv = ["render", str(scene), "--remote", str(config), "-o", str(out)]
    assert cli.main(argv) == 0
    assert out.read_bytes() == VIDEO


def test_the_variable_alone_selects_remote(stub, config, scene, tmp_path, monkeypatch):
    monkeypatch.setenv("ART98_REMOTE", str(config))
    out = tmp_path / "out.mp4"
    assert cli.main(["render", str(scene), "-o", str(out)]) == 0
    assert out.read_bytes() == VIDEO


def test_the_class_names_the_default_output(stub, config, scene, tmp_path):
    assert cli.main(["render", str(scene), "Demo", "--remote", str(config)]) == 0
    assert (tmp_path / "Demo.mp4").read_bytes() == VIDEO


def test_with_neither_the_render_stays_local(stub, scene, tmp_path):
    with pytest.raises(SystemExit, match="not found"):
        cli.main(["render", str(tmp_path / "missing.py")])
    assert stub.seen == []


@pytest.mark.parametrize(
    "flags",
    [
        ["--gif", "x.gif"],
        ["--section", "intro"],
        ["--gif-fps", "5"],
        ["--gif-colors", "16"],
        ["--gif-scale", "0.5"],
        ["--gif-dither", "none"],
        ["-o", "x.GIF"],
    ],
)
def test_gif_and_section_are_refused_before_any_request(
    stub, config, scene, capsys, flags
):
    assert cli.main(["render", str(scene), "--remote", str(config), *flags]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: ") and err.count("\n") == 1
    assert flags[0] in err
    assert stub.seen == []


def test_a_remote_failure_is_one_error_line(stub, config, scene, capsys):
    stub.submit = (503, {})
    assert cli.main(["render", str(scene), "--remote", str(config)]) == 1
    assert capsys.readouterr().err == (
        "error: the server's queue is full: try again in a few minutes\n"
    )


def test_wait_sets_the_time_limit(stub, config, scene, capsys):
    stub.polls = [RUNNING]
    argv = ["render", str(scene), "--remote", str(config), "--wait", "0.05"]
    assert cli.main(argv) == 1
    assert f"gave up waiting for job {JOB}" in capsys.readouterr().err


@pytest.mark.parametrize("secret", ["sekret\nx", "sekret\x7fx", "sekret\u2603x"])
def test_a_bad_header_value_is_refused_without_printing_it(tmp_path, secret):
    path = write_config(tmp_path, "http://x.example", {"X-Key": secret})
    with pytest.raises(remote.RemoteError) as caught:
        remote.load_config(path)
    assert "sekret" not in str(caught.value)
    assert '"X-Key"' in str(caught.value) and str(path) in str(caught.value)


def test_a_variable_that_expands_to_a_newline_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("ART98_TEST_SECRET", "sekret\nx")
    path = write_config(tmp_path, "http://x.example", {"X-Key": "${ART98_TEST_SECRET}"})
    with pytest.raises(remote.RemoteError) as caught:
        remote.load_config(path)
    assert "sekret" not in str(caught.value)
    assert "trailing newline" in str(caught.value)


def test_a_bad_header_name_is_refused(tmp_path):
    path = write_config(tmp_path, "http://x.example", {"X\nY": "v"})
    with pytest.raises(remote.RemoteError, match="name of header"):
        remote.load_config(path)


def test_a_header_error_from_http_client_does_not_leak_the_value(monkeypatch):
    def refuse(*args, **kwargs):
        raise ValueError("Invalid header value b'sekret\\nx'")

    monkeypatch.setattr(remote._OPENER, "open", refuse)
    with pytest.raises(remote.RemoteError) as caught:
        remote._call("http://x.example/render", {"X-Key": "v"})
    assert "sekret" not in str(caught.value)
    assert "http://x.example/render" in str(caught.value)


def test_the_cli_does_not_print_a_bad_secret(
    stub, scene, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("ART98_TEST_SECRET", "sekret\nx")
    path = write_config(tmp_path, stub.url, {"X-Key": "${ART98_TEST_SECRET}"})
    assert cli.main(["render", str(scene), "--remote", str(path)]) == 1
    err = capsys.readouterr().err
    assert "sekret" not in err
    assert err.startswith("error: ") and err.count("\n") == 1
    assert stub.seen == []
