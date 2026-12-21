# Serial mode: fast, headless, shell-only

The `previous.cfg.example.*` configs and `agentctl.py` are built for driving the desktop: mouse,
keyboard, NeXTdimension color, screen grabs. For bare-metal work (compile,
run, read output) that is all overhead. Serial mode boots the same disk with
the console on serial port A, gets a root shell in about 19 s, and talks to it
over the serial line as described in `manuals/remote.howto.txt`. Nothing is
drawn and the WindowServer never starts. It uses only Previous's own options,
so it does not depend on the agent patches. The Turbo config needs r1893 or later.

| File | What it is |
| --- | --- |
| `agent/configs/previous.cfg.serial` | config template: NeXTstation Turbo, 128 MB, 68040 in variable-speed mode, console on serial port A, no ND/DSP/sound/POT |
| `agent/tools/serialctl.py` | boots, runs commands, copies files, shuts down (Python 3, standard library only) |
| `agent/tools/serial-selftest.sh` | end-to-end check: boot, Hello World in C, clean power-off, next boot skips fsck |

## Quick start

Build first ([building.md](building.md)), then from the top of the repository:

```sh
(cd disks && 7z x OS42_2GB.agentic.7z)
S=agent/tools/serialctl.py
$S start /tmp/ser --disk disks/OS42_2GB.agentic.dd --previous build/src/previous
$S put   /tmp/ser hello.c /tmp/hello.c
$S run   /tmp/ser 'cd /tmp && cc -o hello hello.c && ./hello'      # prints Hello, World!
$S get   /tmp/ser /tmp/hello hello.m68k
$S stop  /tmp/ser                      # powered off after 13.2s; file system clean
```

`--rom-dir` defaults to the `src/` directory of the Previous tree the binary
was built in (where the ROMs ship); pass it if the binary lives elsewhere.
Anything after `--` on `start` is passed to Previous (for example
`-- --nfs /some/dir`).

| Command | Effect |
| --- | --- |
| `start RUNDIR --disk D [--previous BIN] [--rom-dir DIR] [--cfg CFG]` | boot to a root shell; returns when the shell answers |
| `run RUNDIR 'CMD' [--timeout S]` | run one shell line; prints its output and exits with its status |
| `put RUNDIR LOCAL REMOTE` | copy a file in (uuencode over the line, checked with `sum`) |
| `get RUNDIR REMOTE LOCAL` | copy a file out (same) |
| `stop RUNDIR` | `sync; halt -q -p`; waits for Previous to exit and reports the file system state |
| `kill RUNDIR` | kill Previous (leaves the disk dirty) |
| `fsstate DISK` | `clean` or `dirty`, read from the superblock on the host |

From Python, `serialctl.Serial(RUNDIR)` has `run()`, `check()` (raises on a
non-zero status), `put()`, `get()` and `write()` (raw characters).

## How it works

- `--altcons on` (`bSerialConsole`) moves the console to serial port A. The
  ROM then skips the power-on test and boots `sd -s`: single-user mode, root
  shell on the serial line, no WindowServer, no network daemons. `rc.boot`
  remounts `/` read-write.
- Port A input is a FIFO (`RUNDIR/to-guest`); output is appended to
  `RUNDIR/serial.log`. Previous reads and writes them without blocking, so
  `serialctl.py` can come and go between commands while the guest keeps
  running.
- `start` turns echo off, sets a unique prompt, and turns swapping on
  (`mach_swapon -a`; single-user mode does not), so big builds can't run
  out of memory.
- `run` sends `echo <tag>B; CMD` and `echo <tag>E $?` and returns what lies
  between the two markers. The command's stdin is the serial line, so avoid
  anything that reads from the terminal; `put` a file instead.
- Command lines are limited to 200 characters (the tty's line buffer is
  256). Put longer scripts with `put` and run them.
- Ctrl-A followed by `x` on the line quits Previous at once, so `write()`
  refuses Ctrl-A.
- Output to the host has the 8th bit cleared, which is why `put` and `get`
  use uuencode.

## Shutting down cleanly

`stop` runs `sync; /usr/etc/halt -q -p`. halt syncs, writes the superblock
with the clean flag set and powers the machine off, and Previous exits by
itself. `-q` skips halt's kill-every-process round, which only costs time in
single-user mode (13 s instead of 20 s). `stop` then reads the clean flag
back from the image and exits non-zero if the disk is still dirty.

A single-user boot never runs fsck. So if `start` finds a dirty disk (killed
emulator, crash), it runs `fsck -y /dev/rsd0a` first, powers off without
syncing (fsck marked the disk clean, and the BSD rule after repairing a
mounted root is "no sync"), and boots again. That takes about 95 s instead
of 19. (A guest `reboot` drops into the ROM monitor under Previous, so the
second boot is started from the host.)

`serial-selftest.sh` proves the next normal boot is fast: it boots a scratch
copy of the disk multi-user from the ROM monitor (`bsd`, still on the serial
console) and checks that `rc.boot` prints
`/dev/rsd0a: file system clean: skipping check`.

## Speed

Measured on a 4-core cloud container (wall-clock seconds):

| Setting | Boot to shell | `cc -O` hello + small program | Power-off |
| --- | --- | --- | --- |
| this config (Turbo, 128 MB, variable speed, 100 MHz base), r1893 | 19 | 1.1 (hello only) | 13 |
| non-Turbo NeXTstation, 32 MB, otherwise the same | 16 | 2.1 | 13 |
| non-Turbo, 25 MHz base | 23 | 4.3 | 14 |
| non-Turbo, cycle-counted (`bRealtime = FALSE`) | 24 | 10.1 | 23 |
| non-Turbo, 500 MHz base | 43 | 2.5 | 37 |

For comparison, the desktop config takes 200-280 s to reach the login
window. In variable-speed mode the base clock only paces the emulator's timer
checks; 100-150 MHz was fastest and anything from 500 up is slower.

## Limits

- Before r1893, Turbo machines (Cube or Station) hung during the kernel's
  device probe when the console was on serial port A. With an older build,
  set `bTurbo = FALSE` and 16 MB banks (a 32 MB NeXTstation, which boots
  about 3 s faster).
- With `--altcons on`, r1893 turns off the video retrace interrupt and the
  ADB devices, so nothing is drawn and there is no keyboard or mouse.
- Single-user mode has no network services: no Telnet, FTP or NFS inside the
  guest. Use `put`/`get`, or boot the desktop config when you need them.
- A multi-user boot (`--boot none`, then `bsd` at the `NeXT>` prompt) works
  on the serial console too, but `/etc/ttys` then starts the loginwindow and
  WindowServer on the screen and no shell appears on the serial line.
