# 98artware

art98 makes animations out of a real Windows 98 desktop. You write a short Python script in the
style of [Manim](https://www.manim.community/), art98 plays it on Windows 98 SE running in a
virtual machine, and the video is what that machine's screen showed.

Python draws nothing. Every window, letter and brush stroke is drawn by Windows itself.

![Notepad types a line, Paint draws and fills a heart, Minesweeper opens with one click, a Notepad is dragged by its title bar, and a message box is answered](docs/assets/gifs/hero.gif)

That clip is one short scene, [recipes/scenes/readme/hero.py](recipes/scenes/readme/hero.py).
The [gallery](docs/scenes/gallery.md) has more, each with its source:

<table>
  <tr>
    <td align="center"><a href="docs/scenes/gallery.md#typing"><img src="docs/assets/gifs/typing.gif" width="260" alt="Notepad types three lines, deletes a few words and types new ones"></a><br>Typing into Notepad</td>
    <td align="center"><a href="docs/scenes/gallery.md#paint"><img src="docs/assets/gifs/paint-drawing.gif" width="260" alt="Paint draws a flower outline with the brush and fills it"></a><br>Drawing in Paint</td>
    <td align="center"><a href="docs/scenes/gallery.md#dialog-storm"><img src="docs/assets/gifs/dialog-storm.gif" width="260" alt="A cascade of message boxes on a teal desktop that turns dark red"></a><br>Message boxes and desktop colours</td>
  </tr>
</table>

This repository is the centre of a small family. A render server, a Kiro Crew app and two agent
plugins are built on it: see [The art98 family](#the-art98-family).

## Try it

You need:

- Linux. Other systems may work through Docker Desktop but have not been tried.
- Docker with its compose plugin, or Podman with the `podman-docker` and `docker-compose`
  packages.
- Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), and ffmpeg.
- Your own Windows 98 SE disc image (an `.iso`) and its product key. Nothing here includes them.
  Setup has been run on one OEM disc only; see
  [other discs](docs/setup/troubleshooting.md#a-different-disc).
- About 3 GB of free disk space, and 20 to 40 minutes for the one-time install.

art98 runs from a checkout with `uv run`. There is no package to install.

**1. Get the code and check your machine.**

```bash
git clone https://github.com/StanLukuvka/98artware 98artware && cd 98artware
```

```bash
uv run art98 doctor
```

**2. Install Windows, once.** This asks for your product key, installs Windows into `work/` with
no further input, and stops. If it stops part way, run it again and it resumes.

```bash
uv run art98 up --iso /path/to/win98se.iso
```

**3. Start the VM.** It stays up in the background, paused between renders.

```bash
uv run art98 vm start
```

**4. Render a scene.**

```bash
uv run art98 render recipes/scenes/hello.py Hello -o hello.mp4
```

You get `hello.mp4`. Give `-o` a `.gif` name for a GIF instead, or add `--gif hello.gif` for both.

**5. Stop the VM when you are done.**

```bash
uv run art98 vm stop
```

If the install goes wrong, see [troubleshooting](docs/setup/troubleshooting.md). To keep the key
or the disc path in a file, or to watch the install over VNC, see
[configuration](docs/setup/config.md#where-each-setting-lives).

### Before you share anything

- `art98 up` accepts the Windows 98 licence agreement on your behalf. Only run it with a disc and
  key you are licensed to use.
- **Don't publish `work/`.** It holds an installed copy of Windows 98, which is not yours to
  share, your key in clear text, and the VM token (`work/vm.token`). It is gitignored for that
  reason. See [the key on the image](docs/setup/image.md#your-product-key-is-on-the-image).

## A scene

This is the scene you just rendered, [recipes/scenes/hello.py](recipes/scenes/hello.py):

```python
from art98.anim import *


class Hello(Scene):
    desktop = Desktop("stock")  # the normal Windows desktop, with icons and a taskbar

    def construct(self):
        pad = Notepad(at=(100, 60), size=(420, 260))
        self.add(pad)
        self.pause(0.5)
        self.play(TypeWithCursor(pad, "hello from 1998"))
        self.wait(1)
        self.play(pad.animate.shift(200 * RIGHT + 120 * DOWN), run_time=2)
        self.pause(1)
        self.play(Close(pad))
        self.pause(1)
```

`Notepad()` is a **prop**: a Python handle on a real window. `self.add` starts the real Notepad,
and `self.play` runs **animations** on props, one frame at a time. Positions are screen pixels
with y running down, so `DOWN` is `(0, 1)`.

The [tutorial](docs/scenes/tutorial.md) goes on from here, step by step.

## What a scene can do

- **Use the programs Windows 98 ships with.** [`Notepad`](docs/scenes/scene-api.md#notepad),
  [`Paint`](docs/scenes/scene-api.md#paint), [`Minesweeper`](docs/scenes/scene-api.md#minesweeper),
  message boxes ([`Dialog`](docs/scenes/scene-api.md#dialog)), a
  [`Screensaver`](docs/scenes/scene-api.md#screensaver), and art98's own
  [`Picture`](docs/scenes/scene-api.md#picture) window for an image. Any other stock program can
  be started by its command; the [app catalog](docs/scenes/app-catalog.md) lists them.
- **Move the pointer and the keyboard.** Glide, click, drag, open menus, type and press keys:
  see [Animations](docs/scenes/animations.md).
- **Move windows.** Shift, resize and follow a path, or use
  [`Hop` and `Shake`](docs/scenes/animations.md#window-motion) for a jump or a jitter.
- **Choose what the desktop shows.** The default is a plain black desktop with nothing on it.
  [`Desktop`](docs/scenes/scene-api.md#desktop-options) turns the icons, the pointer, the taskbar
  and its parts on or off, and [`Backdrop`](docs/scenes/scene-api.md#backdrop) sets the colour.
  [`DesktopIcon`](docs/scenes/scene-api.md#desktopicon) puts your own icon on the desktop.
- **Show big text.** [`BigText`](docs/scenes/scene-api.md#bigtext) is Windows' own lettering at a
  whole-number scale, in a window.
- **Start from a saved desktop.** A [state](docs/scenes/scene-api.md#states) is a JSON file that
  describes a still desktop: which windows are open, where, and what they show. art98 sets it up
  off camera and checks the real desktop against it.
- **Work in sections.** Split a scene into named [sections](docs/scenes/scene-api.md#sections),
  then re-render one alone with `art98 render scene.py --section NAME`.
- **Call Win32 directly.** `self.guest` reaches any exported function of any DLL in the guest:
  see the [bridge](docs/scenes/bridge.md).

![The same Notepad on four desktops: the stock desktop, the stock desktop without icons or tray, a black desktop with only a taskbar, and a black desktop with only the pointer](docs/assets/readme/desktop-options.png)

Each of those four desktops is one `Desktop(...)` line, typed into the Notepad in its picture.

## How it works

- Windows 98 SE runs inside **QEMU**, an emulator, in a **Docker container**.
- `art98 up` installs Windows once and saves the **`ready` snapshot**: a saved moment of the
  running machine, with Windows booted and art98's helper program running.
- `art98 vm start` keeps that machine running in the background, paused between renders.
- `art98 render` restores `ready` (about a second), plays your scene, records the screen frame by
  frame, and writes the video with ffmpeg. The next render starts from `ready` again, so nothing
  carries over.

Inside Windows, a small program called the **agent** (`AGENT.EXE`) makes the Win32 calls the
script asks for. Every frame waits until Windows has finished drawing, and QEMU emulates the CPU
in software, so a scene gives the same frames on any machine.

```
Your machine: Python                  Container                    Guest: Windows 98 SE
  your scene, art98.anim
  the bridge ------ agent channel ---> relayed to COM1 ----------> AGENT.EXE: Win32 calls
  VM control ------ control channel -> QEMU: keys, revert -------> the desktop
  recorder, ffmpeg <--------------- frames ----------------------- QEMU's screenshots
```

More in [Architecture](docs/design/architecture.md) and the
[design decisions](docs/design/decisions.md). New words are in the [glossary](docs/glossary.md).

## The art98 family

`art98` is the library and the command. `98artware` is this repository and the name the others
share. Each of the others needs a 98artware checkout with its VM running; none replaces it.

| Repository | What it is |
| --- | --- |
| **98artware** (this one) | art98 itself: the library, the `art98` command, the VM and the scene docs. Start here. |
| [98artware-server](https://github.com/StanLukuvka/98artware-server) | A render server. Whoever hosts it runs the VM; everyone else sends a scene file over HTTP and gets an MP4 back, with no VM of their own. `art98 render --remote` is the client for it. |
| [98artware-kirocrew](https://github.com/StanLukuvka/98artware-kirocrew) | Artware98, a Kiro Crew app. Agents see and drive the desktop, keep scenes in git and render them. |
| [98artware-hermes](https://github.com/StanLukuvka/98artware-hermes) | A plugin for the Hermes agent: tools to drive the desktop and render scenes, a dashboard tab with a live view, and a scene-writing skill. |
| [98artware-claude](https://github.com/StanLukuvka/98artware-claude) | A plugin for Claude Code with the same tools as the Hermes plugin. |

Which art98 each one runs with:

| | The art98 it uses | The checkout its VM runs from |
| --- | --- | --- |
| Server, Crew app | The one in your checkout | Current art98, 0.4.1 |
| Hermes plugin, Claude Code plugin | Their own bundled copy, 0.1.0 | The same old commit, named in each plugin's README |

So a plugin and the Crew app cannot share one checkout. Keep two clones if you use both.

## Docs

| You want to | Read |
| --- | --- |
| Write your first scene | [Tutorial](docs/scenes/tutorial.md) |
| Look up a class or option | [Scene API](docs/scenes/scene-api.md), [Animations](docs/scenes/animations.md) |
| Copy from working examples | [Gallery](docs/scenes/gallery.md), [recipes/scenes/](recipes/scenes/) |
| Call Win32 directly | [Bridge](docs/scenes/bridge.md), [Win32 recipes](docs/scenes/win32-recipes.md) |
| Understand the install | [Part 1: preparing the VM](docs/setup/README.md) |
| Install with QEMU on the host instead | [Quick path on the host](docs/setup/README.md#quick-path-on-the-host) |
| Look up a command or setting | [CLI](docs/setup/cli.md), [Configuration](docs/setup/config.md) |
| Render from another container | [Attach from another container](docs/setup/config.md#attach-from-another-container) |
| Understand why it is built this way | [Design decisions](docs/design/decisions.md), [Architecture](docs/design/architecture.md) |
| Find your way round the code | [Repo tour](docs/tour.md) |
| Change art98 | [Contributing](CONTRIBUTING.md), and [AGENTS.md](AGENTS.md) for coding agents |

Every page is listed in [docs/README.md](docs/README.md).

## Status

The version is 0.3.0, on the `dev` branch and not tagged as a release yet. The [changelog](CHANGELOG.md) has what each release changed, and
[docs/status.md](docs/status.md) has what is built, what is next, and the
[known bugs](docs/status.md#known-bugs-on-hold).

Good to know before you start:

- Video only. Audio is not built.
- Only the programs that ship with Windows 98 SE. Installing other programs is out of scope.
- Four screen sizes: 640x480, 800x600, 1024x768 and 1280x1024.
- Renders take turns. While one runs, another fails with `busy`, unless you give it `--wait S` to
  wait up to S seconds.
- A state file can open `Picture` and `Notepad` windows. The other programs are added in the
  scene's code.
- A guest reboot ends the VM. Run `art98 vm stop` and `art98 vm start` to get it back.
- art98's own errors are one line starting with `error:`, ending with the place in your file.
  Set `ART98_TRACE=1` for the full traceback.

## Measured on real Windows 98

From a Windows 98 SE OEM disc, on QEMU 10.2.2 with software emulation. "Host QEMU" figures
were taken before the VM service, when a render could still run QEMU on the host.

| What | Result |
|------|--------|
| Full `art98 up` in the container, quiet host | About 23 min, of which Windows Setup 22 min |
| Full `art98 setup` on the host | About 36 min |
| Snapshot restore to a working agent | About 1 s |
| A Set with two windows and an image | 1.2 to 1.6 s |
| The MVP scene, 257 frames | 5.5 s on host QEMU, 6.2 s through the container |
| Frames of the MVP scene that differ, host QEMU against container, and host-built image against container-built | 0 of 257 |
| 32 scene-docs samples through the container, three at a time | 38 s |
| One recorded frame, host QEMU and through the container on Linux | 5.6 to 6.3 ms and 6.8 to 7.0 ms ([timing](docs/design/container.md#timing)) |
| `PING` round trip | About 5 ms |
| `put_file` | 100 to 190 KB/s |
| `get_file` | About 325 KB/s |
| Guest clock against host | 5004 ms over 5 s |

Times depend on how busy your machine is; [on a busy host](docs/setup/troubleshooting.md#on-a-busy-host)
a render can take about 5 times as long, with the same frames.

## Licence

art98 is under the [MIT License](LICENSE). It covers art98's own code only: Windows 98 comes
from your own disc and key, and stays under Microsoft's licence.
