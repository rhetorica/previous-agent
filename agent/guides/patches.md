# The agent patches, and following upstream

The patches in `agent/patch/` are already applied to `src/`. They are kept as the ground truth: if upstream changes so much that merging stops making sense, start from a clean upstream tree and apply them again. They are GPL-2 like Previous itself. Written by Claude Opus 5.5.

They were last checked against `branches/branch_filesharing` at r1894, where both apply with `patch -p1` and no fuzz.

## What they change

`01-agent-control.patch` adds the `previous-agent` commands:

| File | Change |
| --- | --- |
| `src/agent.c`, `src/includes/agent.h` | new: command parser and an input queue that runs on the emulator thread |
| `src/control.c` | +4: dispatch `previous-agent <args>` to `Agent_Command()` |
| `src/main.c` | +2: include, and call `Agent_Tick()` once per `Main_EventHandler` tick |
| `src/grab.c`, `src/includes/grab.h` | +37: `Grab_ScreenToPath()` (PNG to a given path) and `Grab_ScreenHash()` (frame hash for the recorder), both wrappers around the existing `Grab_ScreenFormat()` |
| `src/CMakeLists.txt` | +1: `agent.c` |

`02-dma-log.patch` is for agent builds only (upstream keeps these messages as they are). It moves every log message from `src/dma.c` out of the main log, where a desktop boot adds a `[DMA] Channel SCSI: Starting with N residual bytes in DMA buffer.` line per transfer, into the file named by the `PREVIOUS_DMA_LOG` environment variable (appended, same level filter as the main log). With the variable unset they are dropped. `start.sh` and `serialctl.py` set it to `RUNDIR/dma.log`.

| File | Change |
| --- | --- |
| `src/debug/log.c`, `src/debug/log.h` | +48: `Log_DmaPrintf()` |
| `src/dma.c` | +3: `#define Log_Printf Log_DmaPrintf` |

Keys and mouse buttons go through the same `Keymap_KeyDown/KeyUp/MouseDown/MouseUp` calls a real SDL event would use, and modifiers are pressed and released as their own keys, the way SDL reports a keyboard. With a plain mouse, motion calls `kms_mouse_move()` directly, because exact pointer placement needs control over each packet (see below). Once the guest has attached the emulated tablet, motion goes through `Keymap_MouseMove()` as an absolute position, like a host mouse would, so the pen and the clicks stay together.

Everything else we add lives outside upstream's files: `AGENTS.md`, `README.md`, `LICENSE`, `.gitignore`, `agent/` and `disks/OS42_2GB.agentic.7z`.

## Taking in a new upstream revision

`rhetorica/previous` mirrors the upstream SVN repository, and this repository's history continues from its `filesharing` branch.

```sh
git remote add upstream https://github.com/rhetorica/previous
git fetch upstream filesharing
git merge upstream/filesharing
agent/tools/patches.sh check upstream/filesharing    # does src/ still equal upstream + patches?
```

If the merge touched lines near ours, `check` fails. Look at the difference, then rewrite the patches from the tree:

```sh
agent/tools/patches.sh regen upstream/filesharing
agent/tools/patches.sh check upstream/filesharing
```

Then rebuild and run `agent/tools/serial-selftest.sh`. If the change touched input or the screen, also run a desktop boot ([desktop.md](desktop.md)). Update the revision above.

To reapply the patches to a clean tree by hand: `for p in agent/patch/*.patch; do patch -p1 < $p; done`
