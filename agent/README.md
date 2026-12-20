# previous-agent: scripted input and captures for headless Previous

A small patch to the [Previous](https://sourceforge.net/projects/previous/) NeXT emulator. It adds one command to the emulator's control channel, `previous-agent <command>`, so a script can drive a headless guest: move the mouse to exact pixels, click, type, wait in emulated time, and save lossless screen grabs or a frame-by-frame recording with emulated-microsecond timestamps.

It builds on Previous's own headless support (SDL3 `filesharing` branch, r1893): SDL dummy drivers, `--dialogs off`, command-line options and the `--cmd-fifo` / `--control-socket` control channel described in Previous's `remote.howto.txt`. Previous's serial-port route drives a shell inside the guest; this patch covers what the serial route can't: the mouse, the keyboard and the screen.

The patch is GPL-2 like Previous itself. Written by Claude Opus 5.5.

## Footprint

`previous-r1893-agent.patch` applies with `patch -p1` to the r1893 `filesharing` tree (it applies unchanged to r1889 too):

| File | Change |
| --- | --- |
| `src/agent.c`, `src/includes/agent.h` | new: command parser and an input queue that runs on the emulator thread |
| `src/control.c` | +4: dispatch `previous-agent <args>` to `Agent_Command()` |
| `src/main.c` | +2: include, and call `Agent_Tick()` once per `Main_EventHandler` tick |
| `src/grab.c`, `src/includes/grab.h` | +37: `Grab_ScreenToPath()` (PNG to a given path) and `Grab_ScreenHash()` (frame hash for the recorder), both wrappers around the existing `Grab_ScreenFormat()` |
| `src/CMakeLists.txt` | +1: `agent.c` |

`previous-r1893-dma-log.patch` is a second, separate patch for agent builds only (upstream keeps these messages as they are). It moves every log message from `src/dma.c` out of the main log, where a desktop boot adds a `[DMA] Channel SCSI: Starting with N residual bytes in DMA buffer.` line per transfer, into the file named by the `PREVIOUS_DMA_LOG` environment variable (appended, same level filter as the main log). With the variable unset they are dropped. `start.sh` and `serialctl.py` set it to `RUNDIR/dma.log`.

| File | Change |
| --- | --- |
| `src/debug/log.c`, `src/debug/log.h` | +48: `Log_DmaPrintf()` |
| `src/dma.c` | +3: `#define Log_Printf Log_DmaPrintf` |

Keys and mouse buttons go through the same `Keymap_KeyDown/KeyUp/MouseDown/MouseUp` calls a real SDL event would use, and modifiers are pressed and released as their own keys, the way SDL reports a keyboard. With a plain mouse, motion calls `kms_mouse_move()` directly, because exact pointer placement needs control over each packet (see below). Once the guest has attached the emulated tablet, motion goes through `Keymap_MouseMove()` as an absolute position, like a host mouse would, so the pen and the clicks stay together.

## Files

| File | What it is |
| --- | --- |
| `previous-r1893-agent.patch` | the patch |
| `previous-r1893-dma-log.patch` | moves DMA log messages to `RUNDIR/dma.log` (see above) |
| `previous.cfg.example.new` | the config to start from: Cube 040 Turbo + NeXTdimension booting from SCSI disk 0, tablet type set, Ethernet (SLiRP) on. Replace `ROMDIR` with the `src` directory of the Previous tree (the ROMs ship there) and `DISK.dd` with the disk image. The ND has no command-line option yet, so a config file is still needed |
| `previous.cfg.example.old`, `.real` | older config and a full GUI-saved config, for reference only |
| `start.sh` | starts Previous headless, with a control FIFO |
| `agentctl.py` | sends a batch of agent commands and waits until the emulator has run them |
| `guestsh.py` | runs shell commands in the guest over Telnet (`me`/`password`, optional `--su`) and prints their output |
| `ftpget.py` | fetches a file from the guest over FTP (active mode, see below) |
| `previous.cfg.serial`, `serialctl.py`, `serial-selftest.sh` | serial mode: no screen, root shell on serial port A, boots in ~16 s. Needs no patch. See [SERIAL.md](SERIAL.md) |

## Build (Linux, no display)

Run from `upstream/`, after `7z x SDL.7z && 7z x previous-r1893-filesharing.7z` (Debian/Ubuntu: `apt-get install p7zip-full cmake g++`). On a 4-core container SDL takes about 2 minutes and Previous about 1.

```sh
# SDL3 with only its dummy video/audio drivers
cmake -S SDL -B sdl-build -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
  -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF \
  -DSDL_VULKAN=OFF -DSDL_PIPEWIRE=OFF -DSDL_PULSEAUDIO=OFF -DSDL_JACK=OFF -DSDL_ALSA=OFF \
  -DSDL_SNDIO=OFF -DSDL_CAMERA=OFF -DSDL_HIDAPI=OFF -DSDL_DBUS=OFF -DSDL_IBUS=OFF
cmake --build sdl-build -j8 && cmake --install sdl-build --prefix $PWD/sdl-install

cd previous-r1893-filesharing && patch -p1 < ../../agent/previous-r1893-agent.patch
patch -p1 < ../../agent/previous-r1893-dma-log.patch
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$PWD/../sdl-install
cmake --build build -j8          # -> build/src/previous
```

## Running

```sh
# from the kit's top directory, after unpacking disk/OS42_2GB.agentic.7z
SRC=$PWD/upstream/previous-r1893-filesharing
sed -e "s#ROMDIR#$SRC/src#g" -e "s#DISK.dd#$PWD/disk/OS42_2GB.agentic.dd#" agent/previous.cfg.example.new > /tmp/agent.cfg
mkdir -p /tmp/share
agent/start.sh $SRC/build/src/previous /tmp/agent.cfg /tmp/run --nfs /tmp/share
agent/agentctl.py --timeout 900 /tmp/run 'wait 240000' 'grab /tmp/run/login.png'
# log in as root (no password)
agent/agentctl.py /tmp/run 'moveto 600 400' 'click' 'type root' 'key Return' 'key Return' 'wait 40000' \
    'grab /tmp/run/desktop.png'
# optional: install the tablet (File Viewer > NextAdmin > InstallTablet.app > Install)
agent/agentctl.py /tmp/run 'moveto 390 438' 'click' 'wait 3000' 'moveto 550 378' 'click' 'wait 100' 'click' \
    'wait 30000' 'moveto 728 195' 'click' 'wait 15000' 'grab /tmp/run/tablet.png'
```

Keep a pristine copy of the disk image and work on a copy (`cp --sparse=always`): a killed run leaves the image needing fsck.

`start.sh` runs `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy previous --dialogs off -c CFG --sound off --cmd-fifo RUN/control`.
Any option can follow (`--timeout`, `--scc-a-in`, `--nfs`...).
Agent commands are written to the FIFO as `previous-agent <command>` lines.
Replies go to stdout (`out.log`), like `previous-debug` output. Previous's own log goes to stderr (`err.log`), DMA messages to `dma.log`.

Normally, Previous reads the control channel 4 times a second. Agent commands are put in a queue as they arrive, and the queue runs on every emulator tick (200 Hz of emulated time). Input, waits and grabs inside one batch therefore keep exact emulated timing whatever the host speed. With `bRealtime = FALSE` the emulated clock is the guest's clock. A 4.0 boot to the login window takes about 200-280 s of it, and about the same in wall time on a 4-core container.

| Command | Effect |
| --- | --- |
| `moveto X Y` | slam the pointer to the top-left corner, settle 100 ms, then move 1:1 to screen pixel (X, Y). With the tablet attached: one absolute pen move, then 100 ms settle |
| `move DX DY` | relative move, 1:1 with the defaults below |
| `home` | slam the pointer to (0, 0) |
| `chunk N` | max mouse counts per packet (default 1) |
| `pace N` | ticks (5 ms) between input packets (default 2) |
| `down` / `up` / `click` `[right]` | mouse button |
| `key NAME [shift ctrl alt cmd]` | press and release an SDL key name (`a`, `Return`, `Up`, `q`...); the modifiers are pressed first and released after. `Delete` is the NeXT Power key: use `Backspace` to delete text |
| `keydown` / `keyup NAME [mods]` | press or release only; `_` stands for a space (`Left_GUI`). A held modifier applies to later keys, as on a real keyboard |
| `type TEXT` | type printable ASCII |
| `wait MS` | let MS ms of emulated time pass |
| `grab PATH [SLOT]` | lossless PNG of one screen (default: first NeXTdimension, else slot 0; `-1` = all screens) |
| `record DIR [SLOT]` / `stoprecord` | write `DIR/<emulated usec>.png` every time the frame changes (checked every 5 ms) |
| `time`, `echo TEXT`, `quit` | emulated clock, sync marker, exit |

## Driving the GUI: what works

These were checked end to end on the agentic disk (Dec 2026): drawing in Draw.app, grabbing a selection with Grab.app, a Terminal.app session, and building an Info panel in InterfaceBuilder and running the app from ProjectBuilder.

- **The tablet is optional.** Plain mouse mode is pixel-exact. With the tablet installed (InstallTablet, Install, default Absolute mode), `moveto` and `home` become a single absolute pen move, so they cost about 100 ms instead of (X+Y) x 10 ms, and `move` steps the pen. Clicks then land where the pointer is drawn. Don't pick InstallTablet's Digitizer mode: with the MM 961 it moves the pointer twice as far vertically. Checked Dec 2026 on r1889: 10 of 10 `moveto`+`click` placements in Edit, and Draw's polygon tool.
- **The first click on an inactive window only activates it.** Click again (or click once to activate, then act). Same for a window's first drag.
- **Drags:** `down`, `wait 300`, a small `move`, then the long `move`, `wait 300`, `up`. Dragging palette items, images from the nib window's Images tab and colours from the Colors panel works this way. Dragging a window by its title bar did not work in testing; set frames numerically in IB's Size inspector (Cmd-3) instead.
- **Relative moves are cheaper** (plain mouse). `moveto` slams to (0, 0) first, so it costs (X+Y) x 10 ms. When drawing, chain `move DX DY` from the last point.
- **Text fields:** double-click selects a word, Cmd-a selects all while editing, Tab moves to the next field.
- **IB connections:** hold Control with `keydown Left_Ctrl`, drag from the source to the target, `keyup Left_Ctrl`, then pick the action in the Connections inspector and click Connect. A menu item wired to a panel's `makeKeyAndOrderFront:` gives a working Info panel with no code.
- **Menus with submenus** stay open after a click; click the item, or the menu title again to close.
- **Timing:** apps take 10-45 s of emulated time to launch (IB about 40 s); a ProjectBuilder build of CurrencyConverter about 90 s.

## Getting files in and out

- **NFS:** `--nfs DIR` appears in the guest as `/Net/nfs` (an automount; `ls /Net/nfs` triggers it).
- **FTP** (host port 42321, `me`/`password`): passive mode can't work, because SLiRP forwards only ports 20 and 21. Use active mode and advertise SLiRP's host alias, `PORT 10,0,2,2,...`; `ftpget.py` does this.
- **Telnet** (host port 42323, `me`/`password`): `guestsh.py 'cc -o hello hello.c' './hello'`. Add `--su` for a root shell (root has no password, so `su` doesn't prompt). The shell is csh and the userland is 4.3BSD-era: no `mkdir -p`, use `cat > f << EOF` (unquoted) for multi-line files.

## Shutting down

`shutdown -h now` (as root) halts to the ROM monitor (`NeXT>`) with the disks clean after about a minute (grab the screen and look for the `NeXT>` prompt), but Previous keeps running; send `quit` to the agent afterwards. From the GUI, the Power key or Log Out > Power works. A `quit` or kill without one of these means fsck on the next boot.

## Pointer accuracy

The NeXT kernel accelerates any mouse packet whose |dx|+|dy| is more than 1. Two 1-count packets that land in the same driver poll (one per 5 ms tick) count as one 2-count packet. Measured from (0, 0):

| Input | Pointer moved |
| --- | --- |
| 10 single-count packets, one per 5 ms | 19 px |
| 100 single-count packets, one per 5 ms | 193 px |
| one 5-count packet | 30 px |
| single-count packets 10, 20 or 50 ms apart | exactly 1 px each |
| diagonal (1, 1) packets | doubled |

So the defaults are `chunk 1` and `pace 2` (10 ms), and diagonal steps are split into an x packet and a y packet. With these, `moveto` lands exactly on the pixel asked for. This was checked at (17,5), (123,456), (300,200) and (1000,700) on r1888 and again on r1889. Typing, Cmd-key equivalents, a held Cmd (`keydown Left_GUI` ... `keyup Left_GUI`) and clicks were checked on r1889 by logging in and bringing up the Log Out panel. A move costs 10 ms of emulated time per pixel. For faster absolute positioning, install the tablet (see above).

## Notes

- `type` sends printable ASCII, `#` included. Shifted characters press and release Left Shift around the key, so Shift never stays down in the guest. (Before Dec 2026 it did, and the next click became a shift-click that extended the text selection.) A line whose first non-blank character is `#` is a comment; there are no trailing comments (`#` mid-line is typed). Unknown SDL key names reply `err unknown key`; the minus key is `-`, not `minus`.
- The input queue holds 65536 packets. A `moveto` with a plain mouse queues X+Y of them, so a batch of long moves fits. If the queue ever fills, the reply is `err queue full: input dropped` (it used to drop the rest of the batch silently).
- `agentctl.py` waits 300 s of wall time per batch by default; pass `--timeout SECONDS` for boot-length batches.

- Most disks boot to the login window. `root` with an empty password logs in. Power off from the Log Out panel before `quit`, or the next boot runs fsck and takes longer.
- On a Cube with a NeXTdimension as console (`nConsoleSlot = 2`), the ND screen (32-bit, 1120x832) carries both the boot console and the desktop. Slot 0, the mono screen, stays blank gray.
- Previous runs the i860 on its own thread whenever the host has more than one CPU (`bI860Thread` is forced to `host_num_cpus() != 1` in `configuration.c`).
- Previous reads the FIFO at most 4095 bytes at a time and assumes whole commands, so `agentctl.py` writes batches in pieces of 1000 bytes or less.
