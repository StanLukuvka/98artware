"""Render a scene on a remote art98 server: send the file, poll, fetch the MP4."""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .errors import Art98Error, MissingFile
from .output.recorder import make_folder

POLL_SECONDS = 2.0  # tests patch this
DEFAULT_LIMIT = 900.0
MAX_SCENE_BYTES = 512 * 1024
REQUEST_TIMEOUT = 60.0


class RemoteError(Art98Error, RuntimeError):
    """The remote render failed, or its config or the server's reply is wrong."""


def load_config(path: Path) -> tuple[str, dict[str, str]]:
    """Read the remote file: the server url and the headers, with `${NAME}` expanded."""
    try:
        data = json.loads(Path(path).read_text())
    except FileNotFoundError:
        raise MissingFile(f"remote file {path} not found") from None
    except (OSError, ValueError) as error:
        raise RemoteError(f"remote file {path} is not valid JSON: {error}") from None
    if not isinstance(data, dict):
        raise RemoteError(f"remote file {path} must hold a JSON object")
    url, headers = data.get("url"), data.get("headers", {})
    if not isinstance(url, str) or urlparse(url).scheme not in ("http", "https"):
        raise RemoteError(f'{path} needs "url": "https://host" (http or https)')
    if not isinstance(headers, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in headers.items()
    ):
        raise RemoteError(f'"headers" in {path} must be an object of strings')

    def expand(match):
        if match.group(1) not in os.environ:
            raise RemoteError(f"{match.group(1)} (used in {path}) is not set")
        return os.environ[match.group(1)]

    expanded = {k: re.sub(r"\$\{(\w+)\}", expand, v) for k, v in headers.items()}
    for key, value in expanded.items():
        label = json.dumps(key)  # escapes a control character in the name
        for part, text in (("name", key), ("value", value)):
            if any(c < " " or c == "\x7f" for c in text):
                raise RemoteError(
                    f"the {part} of header {label} in {path} has a newline or other "
                    "control character (check for a trailing newline in the secret)"
                )
            try:
                text.encode("latin-1")
            except UnicodeEncodeError:
                raise RemoteError(
                    f"the {part} of header {label} in {path} has a character outside "
                    "latin-1: use plain ASCII in the header"
                ) from None
    return url.rstrip("/"), expanded


def _json(status: int, body: bytes, url: str) -> dict:
    try:
        data = json.loads(body)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise RemoteError(
            f"HTTP {status} from {url} is not an art98 reply (not JSON): check the "
            "url; Cloudflare Access may be answering with a login page"
        )
    return data


class _NoRedirect(HTTPRedirectHandler):
    """Never follow a redirect: it would re-send the secret headers to another host."""

    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = build_opener(_NoRedirect)


def _call(
    url: str, headers: dict, data: bytes | None = None, job: str | None = None
) -> tuple[int, bytes]:
    """One request. Returns (status, body) on 2xx; any other outcome is an error."""
    request = Request(url, data, {"User-Agent": "art98", **headers})
    try:
        with _OPENER.open(request, timeout=REQUEST_TIMEOUT) as reply:
            return reply.status, reply.read()
    except HTTPError as error:
        status = error.code
        location = error.headers.get("Location") or ""
        try:
            body = error.read()
        except OSError:
            body = b""
    except OSError:
        raise RemoteError(f"can't reach {url}: check the url and the network") from None
    except ValueError:  # http.client rejects a bad header, and its text holds the value
        raise RemoteError(
            f"the request to {url} was refused locally: check the headers in your file"
        ) from None
    if 300 <= status < 400:
        host = urlparse(location).hostname or "another address"
        raise RemoteError(
            f"{url} redirected to {host}: check the url, and the headers in your "
            "file (Cloudflare Access redirects to a login page when they are wrong)"
        )
    if job and status in (404, 409):
        raise RemoteError(
            f"job {job} is gone or not ready on the server "
            "(finished jobs are kept for a day)"
        )
    if status == 400 and _json(status, body, url).get("error"):
        raise RemoteError(str(_json(status, body, url)["error"]))
    if status == 503:
        raise RemoteError("the server's queue is full: try again in a few minutes")
    if status in (401, 403):
        raise RemoteError(f"access refused by {url}: check the headers in your file")
    raise RemoteError(f"unexpected reply: HTTP {status} from {url}")


def _multipart(fields: list[tuple[str, str | None, bytes]]) -> tuple[str, bytes]:
    boundary = uuid.uuid4().hex
    body = b""
    for name, filename, content in fields:
        disposition = f'form-data; name="{name}"'
        if filename:
            disposition += '; filename="' + filename.replace('"', "_") + '"'
        head = f"--{boundary}\r\nContent-Disposition: {disposition}\r\n\r\n"
        body += head.encode() + content + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return f"multipart/form-data; boundary={boundary}", body


def render(
    config_path: Path,
    file: Path,
    scene_name: str | None,
    output: Path | None,
    limit: float = 0,
) -> Path:
    """Render `file` on the server and write the MP4 to `output`; `limit` is seconds."""
    url, headers = load_config(config_path)
    if not file.is_file():
        raise MissingFile(f"{file} not found")
    source = file.read_bytes()
    if len(source) > MAX_SCENE_BYTES:
        raise RemoteError(f"{file} is over {MAX_SCENE_BYTES // 1024} KB: too big")
    output = output or Path(f"{scene_name or file.stem}.mp4")
    make_folder(output, RemoteError)  # before the scene is sent, not after it renders
    fields = [("scene", file.name, source)]
    if scene_name:
        fields.append(("name", None, scene_name.encode()))
    content_type, body = _multipart(fields)
    sent = {**headers, "Content-Type": content_type}
    status, reply = _call(f"{url}/render", sent, body)
    job = quote(str(_json(status, reply, url).get("job", "")), safe="")
    if not job:
        raise RemoteError(f"{url}/render did not return a job id")
    print(f"rendering on {url} (job {job})", file=sys.stderr)

    deadline = time.monotonic() + (limit if limit > 0 else DEFAULT_LIMIT)
    job_url = f"{url}/jobs/{job}"

    def at_job(work, *args):
        """Run `work`; a RemoteError that doesn't name the job gets it appended."""
        try:
            return work(*args)
        except RemoteError as error:
            if job in str(error):
                raise
            raise RemoteError(f"{error} (job {job})") from None

    def poll():
        return _json(*_call(job_url, headers, job=job), job_url)

    while True:
        info = at_job(poll)
        state = info.get("status")
        if state == "failed":
            raise RemoteError(str(info.get("error") or f"job {job} failed"))
        if state == "done":
            break
        if state not in ("queued", "running"):
            raise RemoteError(f"unknown job status {state!r} from {job_url}")
        if time.monotonic() >= deadline:
            raise RemoteError(f"gave up waiting for job {job}; it may still be running")
        time.sleep(POLL_SECONDS)

    video = at_job(_call, f"{job_url}/video", headers, None, job)[1]
    if video[4:8] != b"ftyp":
        raise RemoteError(
            f"the server sent something that isn't an MP4 for job {job}: check the "
            "url; Cloudflare Access may be answering with a login page"
        )
    part = output.with_name(output.name + ".part")
    try:
        part.write_bytes(video)
        part.replace(output)
    except OSError as error:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)
        raise RemoteError(
            f"can't write {output}: {error.strerror or error} "
            f"(job {job} is still on the server)"
        ) from None
    return output
