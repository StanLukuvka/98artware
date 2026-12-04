# Repo tour

A walk through the repository, one section at a time. Each section says what it is for, which
files to open and in what order, and which page explains it. Tick the boxes as you go.

The sections follow the order data moves: the guest-side programs are built, the setup tool
puts them on an image, the core drives that image, and scenes and samples sit on top.

| # | Section | Folder | One line |
| --- | --- | --- | --- |
| 1 | [Front door](#1-front-door) | repo root | What art98 is, how to install and run it. |
| 2 | [Guest programs](#2-guest-programs) | `guest/` | C that runs inside Windows 98. |
| 3 | [Setup tool](#3-setup-tool) | `setup/` | Builds the prepared image, once. |
| 4 | [Container and VM service](#4-container-and-vm-service) | `core/art98/container/`, `setup/` | Runs QEMU in Docker, as the long-lived VM every render uses. |
| 5 | [Core: VM and bridge](#5-core-vm-and-bridge) | `core/art98/guest/`, `core/art98/output/`, `core/art98/` | Starts the VM and talks to the agent. |
| 6 | [Core: scene layer](#6-core-scene-layer) | `core/art98/anim/` | The Manim-style API scenes are written in. |
| 7 | [Tests](#7-tests) | `*/tests/` | What is checked, and what needs a VM. |
| 8 | [Samples and experiments](#8-samples-and-experiments) | `recipes/scenes/`, `tools/`, `experiments/` | Scenes to render, the tools that render them, and throwaway probes. |
| 9 | [Docs](#9-docs) | `docs/` | Guides, design pages, diagrams, status. |

Two folders aren't in git: `work/` holds the disk images (installed copies of Windows, so it is never
committed), and `.tools/`, if you have one, holds a local QEMU build. Load it in a shell with
`. .tools/env.sh` for `art98 setup` on the host or the QEMU tests. `art98 up`, `art98 vm` and
`art98 render` don't need it. Unfamiliar words are in the [glossary](glossary.md).

## 1. Front door

- [ ] [README.md](../README.md): what art98 is, the container install with `art98 up`, a first
  render, timings.
- [ ] [pyproject.toml](../pyproject.toml): one `art98` package built from three folders, the
  `art98` command, and the pytest paths.
- [ ] [docs/README.md](README.md): the index of every doc page.
- [ ] [CONTRIBUTING.md](../CONTRIBUTING.md): setup, tests, lint, and how to add a program or a
  state feature. [AGENTS.md](../AGENTS.md) is the same for coding agents.
- [ ] [art98.toml](../art98.toml): the settings, every key shown with its default.
- [ ] [status.md](status.md): what works and what is still open. Read this before picking work up.

## 2. Guest programs

Built with `make -C guest`, into `guest/build/`.

- [ ] [call_proxy/agent.c](../guest/call_proxy/agent.c): the agent. It answers the
  host over COM1 and is a thin remote Win32 call proxy. The header comment is the wire format.
- [ ] [picture_viewer/view.c](../guest/picture_viewer/view.c): the picture window,
  a plain window showing one BMP at 1:1.
- [ ] [Makefile](../guest/Makefile): why the agent links without the mingw CRT, where
  `mbr.bin` comes from (syslinux's, since mtools writes no boot code), and `sources.sha256`, the
  hash of the sources that `freshness.py` compares.

Explained in: [Instruction set](scenes/instruction-set.md), [Win32 recipes](scenes/win32-recipes.md).

## 3. Setup tool

`art98 setup` runs four steps: vm, setup, init_api, ready. The end result is the `ready`
snapshot that every scene restores.

- [ ] [builder.py](../setup/art98_setup/builder.py): runs the steps, records progress,
  resumes with `--from`.
- [ ] [vm.py](../setup/art98_setup/vm.py): step 1, the boot floppy, Setup files and a blank disk.
- [ ] [setup.py](../setup/art98_setup/setup.py): step 2, unattended Windows Setup.
- [ ] [init_api.py](../setup/art98_setup/init_api.py): step 3, make the agent start and check it.
- [ ] [ready.py](../setup/art98_setup/ready.py): step 4, the desktop every run starts from.
- [ ] [pecheck.py](../setup/art98_setup/pecheck.py): checks an .exe can load on Windows 98.
- [ ] [__init__.py](../setup/art98_setup/__init__.py): the package's one-line docstring.
  [up.py](../setup/art98_setup/up.py) is `art98 up`, in the next section.

Explained in: [Setup overview](setup/README.md), [Steps](setup/stages.md), [CLI](setup/cli.md),
[The image](setup/image.md), [Troubleshooting](setup/troubleshooting.md).
Diagrams: [setup pipeline](diagrams/prep-pipeline.png), [install boot chain](diagrams/install-boot-chain.png).

## 4. Container and VM service

Every render uses it. QEMU, the setup tool and the guest programs are packed into one image, so a
host only needs Docker, Python and ffmpeg. The host still runs the bridge, the recorder and
ffmpeg; only QEMU moves. Building the image is part of setup; running the VM in it is the VM service
in core.

- [ ] [Dockerfile](../setup/Dockerfile): builds the guest programs, then a small Fedora image
  with QEMU 10.2.2. [.dockerignore](../.dockerignore) keeps `work/` out of the build.
- [ ] [compose.yaml](../compose.yaml): how the containers run: the `vm` service and the
  one-time `setup` service, with their mounts, secrets and healthcheck.
  [compose.tcp.yaml](../compose.tcp.yaml) swaps the socket for a loopback port, and
  [compose.override.example.yaml](../compose.override.example.yaml) is where your own key, disc
  and VNC go.
- [ ] [up.py](../setup/art98_setup/up.py): `art98 up`. Builds the image, checks the disc and
  key, runs setup in it, and stops.
- [ ] [serve.py](../core/art98/container/serve.py): runs in the container. Boots
  the run copy, relays the agent's serial port and answers screenshot, keys and revert.
- [ ] [entry.py](../core/art98/container/entry.py): the image's entry point. On a rootful
  engine it switches to your uid before running art98, so `work/` stays yours.
- [ ] [host.py](../core/art98/container/host.py): runs on the host. `Engine` runs `docker`, and
  `RemoteVM` gives the scene layer the same methods as a VM on the host would have.
- [ ] [compose.py](../core/art98/container/compose.py): the compose project, files and the
  `ART98_*` variables art98 passes from `art98.toml`.
- [ ] [service.py](../core/art98/container/service.py): `art98 vm start`, `stop` and `status`, and
  `attach()`, which takes the running VM for one render and reverts it to `ready`. It also holds
  the service errors (`NotRunning`, `Unhealthy`, `Busy`).
- [ ] [freshness.py](../core/art98/container/freshness.py): warns when the image or guest programs
  are older than the code. Warnings only.
- [ ] [`container/__init__.py`](../core/art98/container/__init__.py): says which module is the
  container side and which the host side.

Explained in: [Container](design/container.md),
[Quick path in a container](setup/README.md#quick-path-in-a-container), [CLI](setup/cli.md).

## 5. Core: VM and bridge

The plumbing under every scene. Read in this order, bottom up:

- [ ] [errors.py](../core/art98/errors.py): the error classes. Everything art98 raises on purpose is
  an `Art98Error`; `UsageError` (with `NotFound`), `GuestError` and `MissingFile` are the three
  kinds the other errors build on.
- [ ] [qemu.py](../core/art98/guest/qemu.py): starts and controls the VM (QMP, snapshots, screenshots).
- [ ] [protocol.py](../core/art98/guest/protocol.py): the host side of the wire format, and `Out`.
- [ ] [bridge.py](../core/art98/guest/bridge.py): the link to the agent, as `guest.user32.X(...)`,
  and `wait_for(look, timeout, poll)`, the one polling loop.
- [ ] [guestfiles.py](../core/art98/guest/guestfiles.py): files copied to the guest, named by content.
- [ ] [win32.py](../core/art98/guest/win32.py): Win32 constants and small named guest calls (placing and
  closing windows, the display mode, the screen's pixels, `calibrate`), so the layers above don't
  repeat them.
- [ ] [session.py](../core/art98/session.py): `Session`, a VM and a bridge together, with `revert`.
  `boot_local` and `private_stage` run QEMU on the host, for experiments only.
- [ ] [disc.py](../core/art98/guest/disc.py): builds the small CD image that carries a wallpaper to the
  guest, and waits for the drive to show it.
- [ ] [icons.py](../core/art98/guest/icons.py): turns a host .ico or 32x32 .png into the one icon Windows 98
  draws well as a desktop icon. Pure Python, so a bad file fails on the host.
- [ ] [text_mask.py](../core/art98/guest/text_mask.py): BigText's stage 1. Windows draws one line of text
  off-screen, and Python reads the bits back as a 1-bit mask.
- [ ] [recorder.py](../core/art98/output/recorder.py): `Recorder`, frames to clips with `cut()`.
  `output/__init__.py` and `guest/__init__.py` only describe their folders.
- [ ] [gif.py](../core/art98/output/gif.py): `write_gif`, `GifOptions` and the GIF defaults, kept out of `anim/` so the CLI can read them.
- [ ] [state.py](../core/art98/state.py): the JSON state files for a starting desktop.
- [ ] [desktop.py](../core/art98/desktop.py): `Desktop` and its options, and the blank start: a black, empty screen after each revert.
- [ ] [settings.py](../core/art98/settings.py): reads `art98.toml`.
- [ ] [legacy.py](../core/art98/legacy.py): old names kept for the Hermes agent plugin only. Scenes and
  docs use the current ones; delete it when the plugin is updated.
- [ ] [cli.py](../core/art98/cli.py): the `art98` command. Errors print as one `error:` line, ending
  with the scene file's line when the error came from there.

Explained in: [Bridge](scenes/bridge.md), [Blank start](design/blank-start.md),
[State and action design](design/state-and-action.md).
Diagrams: [request lifecycle](diagrams/request-lifecycle.png), [architecture](diagrams/architecture.png).

## 6. Core: scene layer

What a scene author imports with `from art98.anim import *`.

- [ ] [scene.py](../core/art98/anim/scene.py): `Scene`, `play`, `wait`, `set_state`, `desktop`.
- [ ] [animation.py](../core/art98/base/animation.py) and
  [rate_functions.py](../core/art98/base/rate_functions.py): what changes over a run time.
- [ ] [props.py](../core/art98/base/props.py): host-side handles on things in the guest.
- [ ] [vectors.py](../core/art98/base/vectors.py): screen directions, with y running down.
- [ ] [units.py](../core/art98/base/units.py): the one home of pixel, frame and progress math.
- [ ] [space.py](../core/art98/base/space.py): `DesktopSpace`, the screen, work area and metrics every
  window action places against.
- [ ] [bigtext_image.py](../core/art98/base/bigtext_image.py): BigText's stage 2. Scales the line masks into one 1-bit BMP.
- [ ] [backdrop.py](../core/art98/actions/backdrop.py): `Backdrop`, the desktop colour.
- [ ] [desktop_icon.py](../core/art98/actions/desktop_icon.py): `DesktopIcon`, a fake icon on the desktop.
- [ ] [pointer.py](../core/art98/actions/pointer.py): the pointer, and moves, clicks, drags and strokes.
- [ ] [keyboard.py](../core/art98/actions/keyboard.py): typing and key presses.
- [ ] [win.py](../core/art98/actions/window/win.py): a real window or control as a prop.
- [ ] [commands.py](../core/art98/actions/window/commands.py): minimize, maximize, restore, close, and `Teleport`.
  `window/__init__.py` and `actions/__init__.py` only list what each folder holds.
- [ ] [menu.py](../core/art98/actions/window/menu.py): open a window's menu and pick an item.
- [ ] [motions.py](../core/art98/actions/window/motions.py): `Hop` and `Shake`, window motions made of real window moves.
- [ ] [picture.py](../core/art98/actions/programs/picture.py): the picture window.
- [ ] [notepad.py](../core/art98/actions/programs/notepad.py): Notepad as a program. Programs live in
  `actions/programs/`, one file each, and subclass `Win`. `programs/__init__.py` exports them.
- [ ] [apps.py](../core/art98/actions/apps.py): `APPS`, the programs a state file can open (`picture`,
  `notepad`).
- [ ] [dialog.py](../core/art98/actions/programs/dialog.py): a real message box, opened by the agent.
- [ ] [paint.py](../core/art98/actions/programs/paint.py): Paint, with targets for its tools, palette and canvas.
- [ ] [minesweeper.py](../core/art98/actions/programs/minesweeper.py): Minesweeper, which can read its mines and win.
- [ ] [screensaver.py](../core/art98/actions/programs/screensaver.py): a screensaver, started with /s.
- [ ] [bigtext.py](../core/art98/actions/programs/bigtext.py): `BigText`, Windows' own text at a whole-number scale, in a Picture window.
- [ ] [setstate.py](../core/art98/anim/setstate.py): applies a state and checks it took (`Scene.set_state`
  calls it).
- [ ] [renderer.py](../core/art98/anim/renderer.py): VM, recorder, output file.

Explained in: [Tutorial](scenes/tutorial.md) (start here), [Scene API](scenes/scene-api.md),
[Animations](scenes/animations.md), [App catalog](scenes/app-catalog.md).
Diagrams: [frame loop](diagrams/frame-loop.png), [action stack](diagrams/action-stack.png),
[scene lifecycle](design/scene-lifecycle.png).

## 7. Tests

The unit tests run with no VM; [CONTRIBUTING.md](../CONTRIBUTING.md#tests) has the commands and
says which tests a change needs. Tests that need QEMU, Wine or the prepared image skip without them.

- [ ] [test_anim.py](../core/tests/test_anim.py) and
  [test_picture.py](../core/tests/test_picture.py): the scene layer against a stand-in guest, no VM.
- [ ] [test_desktop.py](../core/tests/test_desktop.py): the blank start against a fake guest.
- [ ] [test_bridge.py](../core/tests/test_bridge.py) and
  [test_protocol.py](../core/tests/test_protocol.py): the bridge and wire format.
- [ ] [test_state.py](../core/tests/test_state.py) and
  [test_wallpaper_state.py](../core/tests/test_wallpaper_state.py): state file mistakes are caught
  early, and a state's desktop block is read, applied and checked.
- [ ] [test_notepad.py](../core/tests/test_notepad.py), [test_dialog.py](../core/tests/test_dialog.py),
  [test_programs.py](../core/tests/test_programs.py) (Minesweeper, Paint, Screensaver) and
  [test_backdrop.py](../core/tests/test_backdrop.py): programs and the colour and CD helpers, each
  against a stand-in guest.
- [ ] [test_win32.py](../core/tests/test_win32.py), [test_guestfiles.py](../core/tests/test_guestfiles.py),
  [test_disc.py](../core/tests/test_disc.py) and [test_units.py](../core/tests/test_units.py): the
  guest helpers and the unit math.
- [ ] [test_recorder.py](../core/tests/test_recorder.py): clips, `cut()` and the ffmpeg checks, on
  the real ffmpeg.
- [ ] [test_settings.py](../core/tests/test_settings.py), [test_cli.py](../core/tests/test_cli.py),
  [test_errors.py](../core/tests/test_errors.py) and [test_legacy.py](../core/tests/test_legacy.py):
  `art98.toml`, the one-line errors, the error base, and the names the Hermes plugin uses.
- [ ] [test_freshness.py](../core/tests/test_freshness.py): the stale-build warnings.
- [ ] [test_anim_boundary.py](../core/tests/test_anim_boundary.py): scenes never boot or reach a VM.
- [ ] [test_drift.py](../core/tests/test_drift.py): the host-side drift fixes, on stand-in guests.
  [drift_check.py](../core/tests/drift_check.py) holds the checks `test_stage.py` shares with the
  drift probe.
- [ ] [serve_harness.py](../core/tests/serve_harness.py): the real server on a fake VM and agent,
  shared by `test_container.py`, `test_serve.py` and `test_service.py`.
- [ ] [test_agent_wine.py](../core/tests/test_agent_wine.py): the real agent.exe under Wine.
- [ ] [test_qemu.py](../core/tests/test_qemu.py): real QEMU, no Windows.
- [ ] [test_anim_docs.py](../core/tests/test_anim_docs.py): the docs match the code.
- [ ] [test_setup.py](../setup/tests/test_setup.py): the setup tool.
- [ ] [test_up.py](../setup/tests/test_up.py): `art98 up`'s setup run and image build, no engine.
- [ ] [test_container.py](../core/tests/test_container.py): the container's
  server and the host's end of it, on a fake VM and agent.
- [ ] [test_service.py](../core/tests/test_service.py) and [test_serve.py](../core/tests/test_serve.py):
  the VM service's start, stop, attach and lock, on a fake engine.
- [ ] [test_space.py](../core/tests/test_space.py): the desktop space and the placement check.
- [ ] [test_stage.py](../core/tests/test_stage.py): the prepared image, run on
  the running VM service, including a render. Marked `stage`.
- [ ] [test_stage_scenes.py](../core/tests/test_stage_scenes.py): several scenes rendered in one attach
  each start from a fresh `ready` desktop. Needs the VM, like `test_stage.py`.
- [ ] [conftest.py](../core/tests/conftest.py): pins test scenes to the stock desktop.
- [ ] [conftest.py](../conftest.py): test selection for the whole repository: the `--suite` option and the `slow` mark.
- [ ] [suites.py](../core/tests/suites.py): which tests each suite runs: the areas, the VM files and the slow tests.

## 8. Samples and experiments

Scene folders keep their own `assets/` (BMPs, a text file) and `states/` (the JSON state files).

- [ ] [hello.py](../recipes/scenes/hello.py): the smallest scene. Renders to `hello.mp4`.
- [ ] [showcase.py](../recipes/scenes/showcase.py): a longer tour of the desktop.
- [ ] [blank_start/blank_start.py](../recipes/scenes/blank_start/blank_start.py): the proof scene: a Picture and a
  Notepad on the blank desktop, three sections.
- [ ] [mvp/mvp.py](../recipes/scenes/mvp/mvp.py): picture windows set from
  [state files](../recipes/scenes/mvp/states/two_windows.json), then moved on camera.
- [ ] [dialog_storm/dialog_storm.py](../recipes/scenes/dialog_storm/dialog_storm.py): message boxes, the
  desktop colour and a wallpaper from a state.
- [ ] [readme/hero.py](../recipes/scenes/readme/hero.py): the README's opening clip.
- [ ] [gallery/](../recipes/scenes/gallery/): one short scene per feature (`drag_window`,
  `hover_dialog`, `menus_keys`, `minesweeper_win`, `paint_drawing`, `pointer_clicks`,
  `screensaver`, `typing`, `window_motion`); [render_all.py](../tools/render_all.py) makes the GIFs
  in `docs/assets/gifs`.
- [ ] `make_assets.py` in [mvp/](../recipes/scenes/mvp/make_assets.py) and
  [dialog_storm/](../recipes/scenes/dialog_storm/make_assets.py): draw the sample's BMPs and print
  the hashes for its state files.
- [ ] [recipes/helpers/](../recipes/helpers/__init__.py): modules that scenes import, as
  `from helpers.<module> import ...`. On the path for `uv run`; not in the wheel.
- [ ] [check_docs.py](../tools/check_docs.py): renders every sample in `docs/scenes`
  on the real image.
- [ ] [vendor_to_hermes.py](../tools/vendor_to_hermes.py): copies `core/art98` into the Hermes
  plugin's `vendor/` folder.
- [ ] [experiments/](https://github.com/StanLukuvka/98artware/tree/dev/experiments): throwaway probes behind design decisions, each with a
  README of what it found: [revert-test](https://github.com/StanLukuvka/98artware/blob/dev/experiments/revert-test/README.md) for the state design,
  [vm-service](https://github.com/StanLukuvka/98artware/blob/dev/experiments/vm-service/README.md), [drift](https://github.com/StanLukuvka/98artware/blob/dev/experiments/drift/README.md) and
  others. Not part of art98, no tests. On the `dev` branch only.

Explained in: [Gallery](scenes/gallery.md).

## 9. Docs

- [ ] [setup/](setup/README.md): Part 1, preparing the image.
- [ ] [scenes/](scenes/README.md): Part 2, writing and rendering scenes.
- [ ] [glossary.md](glossary.md): the words the docs use.
- [ ] [design/](design/decisions.md): the design decisions, architecture, the state and action
  design, the container, the blank start, programs.
- [ ] [diagrams/](diagrams/README.md): every diagram, each with an editable `.drawio`.
- [ ] [archive/](archive/PLAN.md): the original plan and the Manim mapping, kept for their reasoning.
