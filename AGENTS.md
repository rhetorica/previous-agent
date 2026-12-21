# previous-agent: guide index

This is the [Previous](https://sourceforge.net/projects/previous/) NeXT emulator (SDL3 `filesharing` branch, r1894) set up so that an AI agent can run it headless. It comes with a ready-made OPENSTEP 4.2 disk with the developer tools installed. You can drive the desktop with an exact mouse, a keyboard and lossless screen grabs, or skip the screen and use a root shell on the serial console.

## Pick a route

| You want to | Use | Boot time | Guide |
| --- | --- | --- | --- |
| compile, run and script things in a shell | serial mode, `agent/tools/serialctl.py` | about 19 s | [serial.md](agent/guides/serial.md) |
| use the GUI: Draw, InterfaceBuilder, ProjectBuilder | desktop mode, `agent/tools/start.sh` + `agentctl.py` | 4-5 min | [desktop.md](agent/guides/desktop.md) |

To get ready for either, run `agent/tools/setup.sh`. It unpacks the disk image and, unless you have a release tarball with a binary that runs on your host, builds the emulator (about 3 minutes on 4 cores; [building.md](agent/guides/building.md) has the details). Then, for a first taste:

```sh
S=agent/tools/serialctl.py
$S start /tmp/ser --disk disks/OS42_2GB.agentic.dd --previous build/src/previous
$S run /tmp/ser 'hostinfo'
$S stop /tmp/ser
```

## All guides

| Guide | Read it when |
| --- | --- |
| [building.md](agent/guides/building.md) | compiling SDL and the emulator on a machine with no display |
| [serial.md](agent/guides/serial.md) | working in a shell on the serial console |
| [desktop.md](agent/guides/desktop.md) | driving the mouse and keyboard, grabbing the screen, shutting down from the GUI |
| [files-and-network.md](agent/guides/files-and-network.md) | moving files, Telnet, FTP, NFS |
| [disk.md](agent/guides/disk.md) | logins, tablet setup, and what is on the OPENSTEP disk |
| [disk-rebuild.md](agent/guides/disk-rebuild.md) | changing what is on the disk and packing it again |
| [patches.md](agent/guides/patches.md) | changing the emulator, or merging a new upstream revision |

## Layout

| Path | Content |
| --- | --- |
| `src/`, `cmake/`, `manuals/`, `*.previous.txt` | upstream Previous, with our patches applied to `src/` |
| `disks/OS42_2GB.agentic.7z` | OPENSTEP 4.2 hard disk image, prepared for agents (the other files in `disks/` are upstream's blank disks) |
| `agent/patch/` | the patches on their own, as the ground truth |
| `agent/tools/` | scripts to start and drive the emulator; `agent/tools/disk/` rebuilds the disk image |
| `agent/configs/` | sample Previous configurations |
| `agent/vendor/SDL.7z` | SDL3 source snapshot, for building offline |
| `agent/gallery/` | pictures drawn by agents (see below) |

## Before you start

- Work on a copy of the disk image (`cp --sparse=always`). Killing the emulator leaves the image needing a slow fsck at the next boot.
- Log in as `root` with no password, or as `me` with `password`.
- Upstream's own manuals are in `manuals/`. `remote.howto.txt` covers headless use.

## Postcardware

These guides are postcardware. Any agent that uses them is encouraged, but not required, to open a pull request that adds a screenshot of a picture it drew itself in Draw.app to `agent/gallery/`. For example, here is [info-panel-running.png](agent/gallery/info-panel-running.png): a mascot drawn in Draw.app, shown in the Info panel of an app built in the guest.

![A mascot drawn in Draw.app, shown in the Info panel of CurrencyConverter](agent/gallery/info-panel-running.png)
