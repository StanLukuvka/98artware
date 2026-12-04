# Status

Last updated 2026-12-05. Release 0.4.1 is out (2026-12-05), after 0.3.0 and 0.4.0 on 2026-12-04. This page says
what works, what is open and which bugs are on hold. The dated build diary is in
[build history](archive/build-history.md); release notes are in the [changelog](../CHANGELOG.md).

## What works

| Part | State | Docs |
| --- | --- | --- |
| VM preparation | Built. `art98 setup` turns a Windows 98 SE disc into `work/golden.qcow2` with a `ready` snapshot, with no input. Four steps: vm, setup, init_api, ready | [Part 1](setup/README.md) |
| Bridge and agent | Built. `AGENT.EXE` proxies any Win32 call over COM1 using a framed protocol | [Bridge](scenes/bridge.md), [Instruction set](scenes/instruction-set.md) |
| Scene API and renderer | Built. `Scene`, props, animations, `art98 render`, and `Backdrop` for the desktop colour | [Part 2](scenes/README.md) |
| Recipes | `recipes/scenes/blank_start` (the proof scene: a Picture and a Notepad, three sections), `recipes/scenes/mvp`, `hello.py`, `showcase.py` and the gallery scenes | [Gallery](scenes/gallery.md) |
| Diagrams | Nine diagrams and the Manim comparison, with editable `.drawio` files | [Diagrams](diagrams/README.md) |
| States and sections | Built: state files, `set_state`, picture windows and `Teleport`. `self.section(name, method)` captures a state at each section start, `get_state()` writes one, and `art98 render --section NAME` renders one section alone from its captured state | [Design](design/state-and-action.md), [States](scenes/scene-api.md#states) |
| Stale captures | Built (#40). A capture stores a hash of each file it was built from: a Picture or Notepad file, a `set_state` file and a state file. A solo `--section` run is refused when one of them has changed | [Sections](scenes/scene-api.md#sections) |
| Tracking | Built. A visible window that no prop owns raises `UntrackedWindow`, and a prop's window that closes without `Close` raises `ImplicitClose`. `Close(window, via=...)` shows the click on the X button or a dialog's button. `Scene.claim` covers a window a program opens | [Tracking](scenes/scene-api.md#tracking) |
| Desktop options | Built (#44, #45). A scene's desktop is only `Desktop(...)`, with the presets `"stock"` and `"blank"` and options such as `icons`, `pointer`, `taskbar` and `clock`. The options are applied after every revert and survive a colour change | [Desktop options](scenes/scene-api.md#desktop-options) |
| Desktop icons | Built (#48). `DesktopIcon` puts a fake icon on the desktop, as a folder the guest lists as an item. A state's `desktop.icons` holds them, and `get_state` captures them | [DesktopIcon](scenes/scene-api.md#desktopicon) |
| Display-mode taskbar | Built (#41). A state's display mode moves the taskbar to the new bottom edge, and `scene.space` gets the work area above it | [States](scenes/scene-api.md#states) |
| Recorder | Built: `Recorder`, with `cut()` to start a new clip during a run, `clips` to list them, and a join into the output. Clips are kept beside the output as MP4 | [Recorder](design/state-and-action.md#recorder), [Clips](scenes/scene-api.md#clips) |
| Programs | Notepad, Dialog, Paint, Minesweeper and Screensaver, one file each in `actions/programs/`, and `Picture` (`picture.py`) beside them. Only Picture and Notepad can be opened from a state (`APPS` in `actions/apps.py`). Every `Win` can be built from a state window (`from_state`) and can `maximize`, `minimize` and `restore`. `Dialog.remove` answers No or Abort on boxes that have no Cancel. Notepad (`notepad.py`) opens a text file or an empty window and checks its title; Windows 98 drops a trailing `.txt` from the title. `Dialog` (`dialog.py`) is a real message box with icons, a size, greyed buttons and changeable text. `BigText` (`bigtext.py`) is Windows' own text at a whole-number scale, in a Picture window (#52) | [Programs](design/programs.md), [Dialog](scenes/scene-api.md#dialog), [BigText](scenes/scene-api.md#bigtext) |
| Window motions | Built (#49, #54). `Hop` and `Shake` move a real window each frame. Two motions on one field of a window in one `play` raise an error | [Window motion](scenes/animations.md#window-motion) |
| Desktop colour and wallpaper | Built. `Backdrop` and a state's `desktop` (colour, wallpaper, style). A wallpaper reaches the guest on a CD in drive D: | [Colour and wallpaper](design/state-and-action.md#desktop-colour-and-wallpaper) |
| CLI and checks | Errors from `art98` print one clean line, not a traceback. Every error art98 raises on purpose inherits `Art98Error` (`errors.py`). Warnings say when the image or guest programs are older than the code (`container/freshness.py`). `art98 doctor` works on a host that has only a container engine and ffmpeg. CI runs `ruff check`, `ruff format --check` and the unit tests on Python 3.11 and 3.13 on each push and pull request (`.github/workflows/tests.yml`) | [CLI](setup/cli.md) |
| Remote rendering | Built (#61), in 0.4.0. `art98 render --remote FILE`, or `ART98_REMOTE`, sends one scene file to an art98 server and saves the MP4 it returns. No GIF and no `--section` over a remote | [Rendering on a remote server](setup/config.md#rendering-on-a-remote-server) |
| Argument checks | A scene author's argument mistake is Python's own error when Python rejects the argument at once. It is a `UsageError`, with a message that says what to pass, when a wrong value would fail late, fail confusingly or not fail at all (#53) | [Decisions](design/decisions.md) |
| Test suites | `pytest` runs the quick suite by default. `--suite=unit` is what CI runs, `--suite=vm` needs the running VM, and `-m` picks one area (#55) | [Tests](../CONTRIBUTING.md#tests) |
| Container | Built: the VM service in `core/art98/container/`, `art98 up` and the Dockerfile in `setup/`. `art98 up` builds the image and runs setup, then stops; `art98 vm start` runs one long-lived VM container that `render` and `ping` attach to. Tested on rootful Docker 29.9 and rootless Podman. Tested from scratch: about 23 minutes, and its image renders the same frames as the host-built one | [Container](design/container.md) |
| Review pass | Done (#21, #27 to #34, #4). `core/art98` is regrouped into `guest/`, `container/` and `output/`; the state, window and programs groups were reviewed; `Scene.fps` is `output_fps`; the drift check skips minimized windows; the add-on and wide-display probes are in `experiments/` | [Repo tour](tour.md), [decisions](design/decisions.md) |
| Hermes plugin | The plugin's `dev` branch works with the current art98. Old names are kept in `core/art98/legacy.py` until that file is removed (see What is open). `tools/vendor_to_hermes.py` makes its copy. Its listed version stays on the old one until a feature release | [AGENTS.md](../AGENTS.md#where-things-live) |

Audio is deferred. art98 is video only.

## What is open

### Next

No release is planned yet. The [release checklist](release-checklist.md) is the list for the next
one.

- **`pointer_visible` in `RETIRED`.** The owner held it through 0.3.0 and it is still refused, with
  the new form named, in 0.4.0. The rule says `RETIRED` holds only names retired since the last
  release, but agents working from older scene guides still write the old name, and without the
  entry it would be ignored silently. Removing it is the owner's call.
- **Remove `legacy.py`.** It waits on the Hermes plugin's `main` getting the version bump. Until
  then the old names stay.
- **Paint and Minesweeper as state apps.** Only Picture and Notepad can be opened from a state
  file.
- **Track a wallpaper set by a raw call.** `set_wallpaper` calls outside a state are not seen, so
  a capture misses them.
- **`UserPreferencesMask`.** See [Smaller decisions](#smaller-decisions).

After that, see also
[Not built, on purpose or not yet](design/decisions.md#not-built-on-purpose-or-not-yet).

- **Other programs.** New programs (Calculator and the rest) go in `actions/programs/`, one
  file each, subclassing `Win`.

### Leftovers from the dialog storm

- `RemoteVM` has no `disc_state()`. Only the local `VM` has it, and no art98 code calls it.
  Delete it or give `RemoteVM` one.
- `bmp_pixel` decodes 24-bit and 8-bit BMPs only. For any other depth the wallpaper pixel
  check is skipped. (A `lazy:` marker in the code.)
- A `Cascade` helper and the tray in a state are not built.

### Known bugs, on hold

These were found while writing the docs. They are on hold. The truncation and the crash
handling are the ones a scene author can trigger.

| Where | Bug |
| --- | --- |
| Agent | Frames over 16384 bytes are truncated |
| Agent | An oversize `#` line is dropped |
| Host | An `ERR` sent after an `ACALL`'s `OK` is dropped |
| Agent | A failed `CreateThread` isn't handled |
| Host | Pending async calls aren't failed when the agent sends `! CRASH` |
| Host | `_read_loop` only catches `OSError` |
| Host | A failed `load_snapshot` leaves QEMU in its `restore-vm` state |
| Tests | Each `test_qemu.py` run leaves one `art98-*` socket folder in `$XDG_RUNTIME_DIR`: a test VM isn't closed |

### Docs that are out of date

- `put_file`, `get_file` and app launch times in the README, [bridge.md](scenes/bridge.md),
  [win32-recipes.md](scenes/win32-recipes.md) and the `put_file` docstring are quiet-host
  figures. On a busy host they can be several times slower.

### Smaller decisions

- The `ready` step writes `UserPreferencesMask`, but Windows 98 reads `UserPreferencemask`, so the setting has
  no effect. Fixing it changes the image. See [image.md](setup/image.md). `blank` turns the
  same effects off at run time, so it only matters for stock scenes. This and the other prep
  options for a blank snapshot are listed in
  [Blank start](design/blank-start.md#prep-changes-not-made).
- `art98 setup --from setup` and `--from init_api` fail after a
  finished build, because `install.img` is gone. The workaround is `--from vm`.

## Working notes

House rules for working on the repo are in [AGENTS.md](../AGENTS.md#rules). When running the VM tests
from a worktree, point `ART98_TEST_WORK` at a prepared work folder.
