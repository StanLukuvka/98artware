# AGENTS.md

This file is for coding agents working on art98. Humans: see [CONTRIBUTING.md](CONTRIBUTING.md).
This file links to it rather than repeating it.

art98 scripts animations on a real Windows 98 SE desktop. A VM runs in QEMU inside a Docker or
Podman container as a long-lived service. A render attaches to it, restores the `ready` snapshot,
drives the guest through an agent that proxies Win32 calls, and records the screen. Terms are in
[docs/glossary.md](docs/glossary.md); the [repo tour](docs/tour.md) walks every file. Why things are
built the way they are is in [docs/design/decisions.md](docs/design/decisions.md), the authority
for design: read the section for the area you touch before changing it.
[docs/status.md](docs/status.md) says what is built and what is open.

## Quick start without a VM

You do not need Windows 98 or a prepared image to work on most of art98. Run everything from the
repository root:

```bash
uv sync
```

```bash
uv run python -m pytest -q
```

```bash
uv run python -m pytest --suite=unit -q
```

```bash
uv run ruff check . && uv run ruff format --check core setup tools
```

The plain run is the quick suite: no VM tests and no slow tests. It prints one line saying what
it left out. Run `--suite=unit` before you push, because it is what CI runs. `-m <area>` runs one
area: `anim`, `actions`, `guest`, `serve`, `output`, `cli`, `setup`, `docs` or `meta`. Slow tests
carry the `slow` mark and stay out of the quick suite.

There are no runtime dependencies; `uv sync` installs the `dev` group (pytest, pycdlib, ruff).
Tests that need a missing tool or image skip themselves. If you keep a local QEMU build outside
`PATH`, load it in each shell before running `test_qemu.py` or host-side setup. `art98 up`,
`art98 vm` and `art98 render` do not need it, because QEMU runs in the container.

## Commands

VM tests drive the real prepared image. `art98 vm start` must be running, and they skip without
`work/image.json` (or the folder `ART98_TEST_WORK` names):

```bash
uv run python -m pytest --suite=vm -m stage -q
```

`--suite=vm` runs only the VM files (`test_stage.py`, `test_stage_scenes.py`,
`test_stage_bigtext.py`, `test_qemu.py`). `-m qemu` narrows it to `test_qemu.py`:

```bash
uv run python -m pytest --suite=vm -m qemu -q
```

If `DOCKER_HOST` points at a different engine than the one that runs the VM, unset it for art98
commands. Doc samples on the real VM: `uv run python tools/check_docs.py`.

## Which tests need what

| Test files | Needs |
| --- | --- |
| `core/tests/test_stage.py`, `test_stage_scenes.py`, `test_stage_bigtext.py` | A running VM service and the prepared image in `work/` |
| `core/tests/test_qemu.py` | `qemu-system-i386` on `PATH` (no Windows) |
| `core/tests/test_agent_wine.py` | Wine |
| Everything else in `core/tests` and `setup/tests` | Nothing |

`make -C guest` needs the mingw cross-compiler.

CI (`.github/workflows/tests.yml`) runs the ruff and unit-test commands above on Python 3.11 and
3.13, with no VM, after `make -C guest` so the guest-program checks run. CI runs `--suite=unit`,
which leaves out the VM files. Which tests a change needs:
[CONTRIBUTING.md](CONTRIBUTING.md#which-tests-a-change-needs).

## Rules

- **`work/` stays out of git.** It holds installed copies of Windows 98, which are not ours to
  share. Never copy, commit or upload anything from `work/`, including `work/runs/`. Reading your
  own setup logs and screenshots there is fine. `.gitignore` and `.dockerignore` keep it out;
  keep them that way.
- **Windows 98 product keys** are public and reusable, not secrets; still never put one in the
  repo, in any file, test or doc: you supply your own. A key lives in `ART98_PRODUCT_KEY`, the
  `art98 up` prompt, or a key file named in `compose.override.yaml` (`product-key.txt` by
  convention). Both files are in `.gitignore` and `.dockerignore`; keep them there.
- **Prep and the `ready` snapshot need an issue first**, as in
  [CONTRIBUTING.md](CONTRIBUTING.md#scope). That means `setup/art98_setup/` steps that change the
  image, the answer file, `ready.py`, and anything that would need a new `art98 setup` run. Do at
  run time what can be done at run time (the blank start and the CD wallpaper are built that way).
- **Don't run `art98 up` or `art98 setup`, delete `work/`, or download Windows media** unless
  your user asks. Setup takes a long time and needs their own disc and key.
- **Scope.** Only base Windows 98 SE programs (plus art98's own `VIEW.EXE`): no programs that need
  their own install, no named snapshots for them, no add-on or plugin system. Audio is deferred:
  don't build, document as a feature, or render it. The VM keeps its Sound Blaster because
  removing it would change the image. Resolutions are fixed to the four Cirrus modes (640x480,
  800x600, 1024x768, 1280x1024); custom or 16:9 resolutions, upscaling and a different display
  driver are out of scope (see [decisions.md](docs/design/decisions.md)).
- **No AI credit lines** in commits, PRs or code: see [CONTRIBUTING.md](CONTRIBUTING.md#commits-and-pull-requests).
- **Git safety.** Don't commit, push, switch branches or reset unless your user asked you to.
  Never discard changes you did not make.
- **Branches.** Branch off `dev` and open PRs against `dev`; they are squash-merged. Never
  commit to `main`; it only moves at a release, through a pull request from a `release/*`
  branch.
- **Kill a stray VM with `art98 vm stop`, or by its PID**, never `pkill -f qemu-system-i386`: the
  pattern can match the shell that runs it.
- `lazy:` comments mark a known shortcut with its limit. Keep them true; remove one only when you
  fix what it describes.

## Where things live

| Path | What |
| --- | --- |
| `core/art98/anim/` | What scenes import (`from art98.anim import *`). `scene.py` is `Scene`; `setstate.py` applies and checks a state on the guest (`Scene.set_state` runs the Set); `renderer.py` is `render()` |
| `core/art98/base/` | Building blocks with no guest I/O of their own: `Animation` and groups, rate functions, vectors, `Box`/`Prop`/`Spot`, `DesktopSpace` (`space.py`) |
| `core/art98/actions/` | Action families: `pointer.py`, `keyboard.py`, `backdrop.py`, `desktop_icon.py` (`DesktopIcon`, a fake icon on the desktop), `window/` (`Win`, commands, `Menu`) and `programs/` (one file per program, each a `Win` subclass, `Picture` included) |
| `core/art98/guest/` | The Python side of talking to the VM (not the C programs in the top-level `guest/`): `qemu.py`, `bridge.py`, `protocol.py`, `win32.py`, `guestfiles.py`, `disc.py` |
| `core/art98/guest/win32.py` | Win32 constants and small named guest reads. Put a new constant or a repeated guest read here, not inline |
| `core/art98/guest/icons.py` | Turns a host `.ico` or 32x32 `.png` into the one icon Windows 98 draws well as a desktop icon. Pure Python |
| `core/art98/guest/bridge.py`, `protocol.py` | The host side of the agent protocol. Transport only |
| `core/art98/session.py` | `Session`: a VM and a bridge, with `revert`. `boot_local`/`stage` are host QEMU for experiments only |
| `core/art98/container/` | The VM service: `service.py` has `start`, `stop`, `status`, and `attach()` for Python callers; `serve.py` runs inside the container (`entry.py` is its entry point), `host.py` and `compose.py` are on the host, `freshness.py` warns about an old image |
| `compose.yaml`, `compose.tcp.yaml` | How the containers run (`vm`, and `setup` behind a profile). A new mount, port or container variable goes here, not in Python; every published port stays on `127.0.0.1` |
| `compose.override.example.yaml` | The start for a user's own `compose.override.yaml` (gitignored): key file, disc, VNC |
| `core/art98/output/` | `recorder.py` is `Recorder` (frames to clips, `cut()`, the join); `gif.py` is `write_gif` and `GifOptions` |
| `core/art98/state.py` | Reading and checking state JSON files |
| `core/art98/errors.py` | `Art98Error` and its base classes (`UsageError`, `NotFound`, `GuestError`, `MissingFile`) |
| `core/art98/legacy.py` | Old names kept only for the Hermes agent plugin. Only `art98/__init__.py` and `anim/scene.py` import it. Deleted once the plugin's `dev` branch reaches its `main` with a version bump |
| `core/art98/desktop.py` | `Desktop` and its options (`icons`, `pointer`, `taskbar`, and so on), and the blank start |
| `core/art98/settings.py` | `art98.toml` |
| `core/art98/cli.py` | The `art98` command |
| `setup/art98_setup/` | `art98 setup` (four steps) and `art98 up`; `setup/Dockerfile` |
| `guest/` | C built with `make -C guest` into `guest/build/` (gitignored): `agent.exe`, `view.exe`, `mbr.bin` |
| `core/tests/`, `setup/tests/` | Tests. `pythonpath` in `pyproject.toml` puts `core` and `setup` on the path |
| `recipes/scenes/` | Maintained scenes the docs embed. Keep them rendering |
| `recipes/helpers/` | Action modules that scenes import (`from helpers.<module> import ...`) |
| `tools/` | `render_all.py` (gallery GIFs), `check_docs.py` (renders doc samples on the real VM), `vendor_to_hermes.py` (the copy of art98 for the Hermes plugin) |
| `experiments/` | Throwaway probes. No tests, not imported by art98. On `dev` only |
| `docs/` | Every page; index in `docs/README.md`. `docs/status.md` is the pick-up point |
| `work/` | The prepared image. **Never copy, commit or upload anything from it** |


## Conventions

Formatting is ruff's: `uv run ruff format core setup tools`.

**Code**

- Python 3.11+. Modules with code start with a docstring that says what the module is for, then
  `from __future__ import annotations`.
- Variable names follow [CONTRIBUTING.md](CONTRIBUTING.md#variable-names): `<scope>_<base>`, with
  the bases in `docs/design/code-names.md`.
- No runtime dependencies. Don't add any to `[project] dependencies`.
- One home per thing. A guest read used twice becomes one helper (in `win32.py`, or on `Win`); a
  Win32 constant goes in `win32.py`, and `test_win32.py` fails on one defined elsewhere; pixel and frame rounding and distance live in
  `base/units.py`, and `test_units.py` fails on a built-in `round` or `math.hypot` elsewhere in the scene layer; the
  programs a state can open are listed once, in `APPS` in `actions/apps.py`. No compatibility shims or old import paths when something moves (the one exception is `core/art98/legacy.py`: old names kept only for the Hermes agent plugin, pinned at 94f0fd3. Only `core/art98/__init__.py` and `core/art98/anim/scene.py` may import it. It is deleted once the plugin's `dev` branch reaches its `main` with a version bump, and nothing else may import from it),
  and no commented-out or parked code: delete what you replace and move its callers. A renamed or removed Scene setting goes in `RETIRED` in `anim/scene.py`, which only refuses it and never maps an old name to a new one, and holds only the names retired since the last release (each release removes the older ones). `fps` is the Hermes plugin's alias in `legacy.py`, not a retired name.
- Lean first: one module and one code path, and more only when a measurement or a real use
  asks for it.
- New action code goes in its family's folder: a program in `actions/programs/<name>.py`
  subclassing `Win`, never in a shared grab-bag module.
- Props mirror the guest; the guest is the truth. Read back before acting (`refresh`), and
  check after (`check_state`, the placement read-back). Don't cache what Windows can change.
- Errors a user can cause get their own exception class with a message that says what to do.
  Every error art98 raises on purpose inherits `Art98Error` from `art98/errors.py` (with its
  built-in base second, `class X(Art98Error, ValueError)`), which is how the CLI prints one
  `error:` line; `test_errors.py` fails on one that doesn't. A plain Python exception means
  art98 has a bug and keeps its traceback, or that a scene passed an argument Python rejects at
  once, on the author's own line. Check an argument yourself, with a `UsageError` that says what
  to pass, only when a wrong value would otherwise fail late (after guest work starts), fail
  somewhere confusing (deep in art98 or in a Windows call), or not fail at all (`bold="no"` is
  truthy). Don't add a check for anything else, and don't add a shared helper for checks: each
  one stays an inline `if ... raise UsageError(...)`.
- Write about measured behaviour: a comment or docstring that states a Windows 98 fact says it
  was checked on the real image, or doesn't state it.

**Tests**

- The authoritative rules (stand-in guests, test names as sentences, tools that skip, the `stage`
  marker) are in [CONTRIBUTING.md](CONTRIBUTING.md#writing-tests). Beyond them: other stand-ins
  are `FakeVM` in `test_anim.py`, `FakeEngine` in `test_service.py`/`test_freshness.py`, and
  `serve_harness.py` for the container server. Extend those rather than writing new fakes.
- `conftest.py` pins scenes to `desktop = Desktop("stock")` (the fakes don't model the blank start) and
  silences freshness warnings. `test_desktop.py` covers the blank start.
- VM tests must release the VM when they end (`with attach()` or the `booted` fixture), so a
  failure never holds the lock.
- `test_anim_docs.py` keeps the scene docs honest: every ```` ```python ```` block in
  `docs/scenes/README.md`, `tutorial.md`, `scene-api.md` and `animations.md` must run and define
  exactly one `Scene`; every name in `art98.anim.__all__` must appear in `scene-api.md` or
  `animations.md`; the gallery must show each source file exactly; links must resolve. Use
  ```` ```text ```` or ```` ```bash ```` for anything that is not a whole scene.

**Docs**

Follow [CONTRIBUTING.md](CONTRIBUTING.md#docs). Docs follow the code: if they disagree, fix the
doc or report the bug. On Linux, note `/proc/pressure/cpu` next to any timing. Don't edit
`docs/status.md` in a feature PR.

## Pull requests

Follow [CONTRIBUTING.md](CONTRIBUTING.md#commits-and-pull-requests), including the
`VM tests: not run (no prepared image on this machine)` line when it applies.
