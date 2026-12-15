# previous-agent: scripted input and captures for headless Previous

A small patch to the [Previous](https://sourceforge.net/projects/previous/) NeXT emulator. It adds one command to the emulator's control channel, `previous-agent <command>`, so a script can drive a headless guest: move the mouse to exact pixels, click, type, wait in emulated time, and save lossless screen grabs or a frame-by-frame recording with emulated-microsecond timestamps.

It builds on Previous's own headless support (SDL3 `filesharing` branch, r1889): SDL dummy drivers, `--dialogs off`, command-line options and the `--cmd-fifo` / `--control-socket` control channel described in Previous's `remote.howto.txt`. Previous's serial-port route drives a shell inside the guest; this patch covers what the serial route can't: the mouse, the keyboard and the screen.

The patch is GPL-2 like Previous itself. Written by Claude Opus 5.5.

## Footprint

`previous-r1889-agent.patch` applies with `patch -p1` to the r1889 `filesharing` tree:

| File | Change |
| --- | --- |
| `src/agent.c`, `src/includes/agent.h` | new: command parser and an input queue that runs on the emulator thread |
| `src/control.c` | +4: dispatch `previous-agent <args>` to `Agent_Command()` |
| `src/main.c` | +2: include, and call `Agent_Tick()` once per `Main_EventHandler` tick |
| `src/grab.c`, `src/includes/grab.h` | +37: `Grab_ScreenToPath()` (PNG to a given path) and `Grab_ScreenHash()` (frame hash for the recorder), both wrappers around the existing `Grab_ScreenFormat()` |
| `src/CMakeLists.txt` | +1: `agent.c` |

Keys and mouse buttons go through the same `Keymap_KeyDown/KeyUp/MouseDown/MouseUp` calls a real SDL event would use, so ADB and tablet setups work unchanged. Mouse motion is the one place it calls `kms_mouse_move()` directly, because exact pointer placement needs control over each packet (see below).

## Files

| File | What it is |
| --- | --- |
| `previous-r1889-agent.patch` | the patch |
| `previous.cfg.example` | Cube 040 Turbo + NeXTdimension booting from SCSI disk 0 (replace `ROMDIR`, `DISK.dd`); the ND has no command-line option yet, so a config file is still needed |
| `start.sh` | starts Previous headless, with a control FIFO |
| `agentctl.py` | sends a batch of agent commands and waits until the emulator has run them |
| `previous.cfg.serial`, `serialctl.py`, `serial-selftest.sh` | serial mode: no screen, root shell on serial port A, boots in ~16 s. Needs no patch. See [SERIAL.md](SERIAL.md) |

## Build (Linux, no display)

```sh
# SDL3 with only its dummy video/audio drivers
cmake -S SDL -B sdl-build -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
  -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF \
  -DSDL_VULKAN=OFF -DSDL_PIPEWIRE=OFF -DSDL_PULSEAUDIO=OFF -DSDL_JACK=OFF -DSDL_ALSA=OFF \
  -DSDL_SNDIO=OFF -DSDL_CAMERA=OFF -DSDL_HIDAPI=OFF -DSDL_DBUS=OFF -DSDL_IBUS=OFF
cmake --build sdl-build -j8 && cmake --install sdl-build --prefix $PWD/sdl-install

cd previous-r1889-filesharing && patch -p1 < previous-r1889-agent.patch
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$PWD/../sdl-install
cmake --build build -j8          # -> build/src/previous
```

## Running

```sh
./start.sh previous-r1889-filesharing/build/src/previous ns40.cfg /tmp/run
./agentctl.py /tmp/run 'wait 240000' 'grab /tmp/run/login.png'
```

`start.sh` runs `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy previous --dialogs off -c CFG --sound off --cmd-fifo RUN/control`.
Any option can follow (`--timeout`, `--scc-a-in`, `--nfs`...).
Agent commands are written to the FIFO as `previous-agent <command>` lines.
Replies go to stdout (`out.log`), like `previous-debug` output.

Normally, Previous reads the control channel 4 times a second. Agent commands are put in a queue as they arrive, and the queue runs on every emulator tick (200 Hz of emulated time). Input, waits and grabs inside one batch therefore keep exact emulated timing whatever the host speed. With `bRealtime = FALSE` the emulated clock is the guest's clock. A 4.0 boot to the login window takes about 200-280 s of it, and about the same in wall time on a 4-core container.

| Command | Effect |
| --- | --- |
| `moveto X Y` | slam the pointer to the top-left corner, settle 100 ms, then move 1:1 to screen pixel (X, Y) |
| `move DX DY` | relative move, 1:1 with the defaults below |
| `home` | slam the pointer to (0, 0) |
| `chunk N` | max mouse counts per packet (default 1) |
| `pace N` | ticks (5 ms) between input packets (default 2) |
| `down` / `up` / `click` `[right]` | mouse button |
| `key NAME [shift ctrl alt cmd]` | press and release an SDL key name (`a`, `Return`, `Up`, `q`...) |
| `keydown` / `keyup NAME [mods]` | press or release only; `_` stands for a space (`Left_GUI`). A held modifier applies to later keys, as on a real keyboard |
| `type TEXT` | type printable ASCII |
| `wait MS` | let MS ms of emulated time pass |
| `grab PATH [SLOT]` | lossless PNG of one screen (default: first NeXTdimension, else slot 0; `-1` = all screens) |
| `record DIR [SLOT]` / `stoprecord` | write `DIR/<emulated usec>.png` every time the frame changes (checked every 5 ms) |
| `time`, `echo TEXT`, `quit` | emulated clock, sync marker, exit |

## Pointer accuracy

The NeXT kernel accelerates any mouse packet whose |dx|+|dy| is more than 1. Two 1-count packets that land in the same driver poll (one per 5 ms tick) count as one 2-count packet. Measured from (0, 0):

| Input | Pointer moved |
| --- | --- |
| 10 single-count packets, one per 5 ms | 19 px |
| 100 single-count packets, one per 5 ms | 193 px |
| one 5-count packet | 30 px |
| single-count packets 10, 20 or 50 ms apart | exactly 1 px each |
| diagonal (1, 1) packets | doubled |

So the defaults are `chunk 1` and `pace 2` (10 ms), and diagonal steps are split into an x packet and a y packet. With these, `moveto` lands exactly on the pixel asked for. This was checked at (17,5), (123,456), (300,200) and (1000,700) on r1888 and again on r1889. Typing, Cmd-key equivalents, a held Cmd (`keydown Left_GUI` ... `keyup Left_GUI`) and clicks were checked on r1889 by logging in and bringing up the Log Out panel. Typing, Cmd-key equivalents, a held Cmd (keydown Left_GUI ... keyup) and clicks were checked on r1889 by logging in and bringing up the Log Out panel. A move costs 10 ms of emulated time per pixel. Faster absolute positioning would need the guest's tablet driver with Previous' tablet emulation, or a mouse-scaling preference such as GKMouseScaler.

## Notes

- Most disks boot to the login window. `root` with an empty password logs in. Power off from the Log Out panel before `quit`, or the next boot runs fsck and takes longer.
- On a Cube with a NeXTdimension as console (`nConsoleSlot = 2`), the ND screen (32-bit, 1120x832) carries both the boot console and the desktop. Slot 0, the mono screen, stays blank gray.
- Previous runs the i860 on its own thread whenever the host has more than one CPU (`bI860Thread` is forced to `host_num_cpus() != 1` in `configuration.c`).
- Previous reads the FIFO at most 4095 bytes at a time and assumes whole commands, so `agentctl.py` writes batches in pieces of 1000 bytes or less.
