# previous-agent

This is a kit for setting up a Previous installation with OPENSTEP 4.2, configured for control by an AI agent. The configuration file is oriented around mouse and keyboard usage, and optimized for visual fidelity. However, robust facilities also exist for pure terminal access over Telnet or serial emulation.

For bare-metal work there is also a serial mode (`agent/SERIAL.md`): a second config with no screen, color or sound that boots to a root shell on the serial console in about 16 seconds, plus `agent/serialctl.py` to run commands, copy files and shut down cleanly over that line.

| Item   | Content |
|--------|---------|
| upstream/SDL.7z | required for the emulator |
| upstream/previous-r1893-filesharing.7z | the emulator (SourceForge `branches/branch_filesharing`, r1893) |
| agent/\* | patches and harness for emulator to allow agent control |
| disk/OS42_2GB.agentic.7z | OPENSTEP 4.2 hard disk image, prepared for agent control |

Further documentation (build instructions, other prerequisites, advice, Python harness) is included in the individual directories and archives.

Previous's primary repo is SVN-only, via SourceForge: `svn checkout -r 1893 https://svn.code.sf.net/p/previous/code/branches/branch_filesharing previous`
SDL is available at https://github.com/libsdl-org/SDL/
This kit is available from https://github.com/rhetorica/previous-agent/

Last updated: 2026-12-20
