# Building the agent emulator

This repository is a complete Previous source tree with the agent patches already applied, so there is nothing to patch. You need `cmake`, a C/C++ compiler and a 7-Zip that can read `.7z` (Debian/Ubuntu: `apt-get install p7zip-full cmake g++`; where that is unavailable, `pip install py7zr` works too). Previous needs SDL 3.2.12 or later; a source snapshot is included as `agent/vendor/SDL.7z`, for hosts that can't download it.

These steps are for Linux with no display. Run them from the top of the repository. On a 4-core container SDL takes about 2 minutes and Previous about 1. For macOS, or a normal desktop build, see `building.previous.txt`.

```sh
# SDL3 with only its dummy video/audio drivers
7z x agent/vendor/SDL.7z
cmake -S SDL -B sdl-build -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
  -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF \
  -DSDL_VULKAN=OFF -DSDL_PIPEWIRE=OFF -DSDL_PULSEAUDIO=OFF -DSDL_JACK=OFF -DSDL_ALSA=OFF \
  -DSDL_SNDIO=OFF -DSDL_CAMERA=OFF -DSDL_HIDAPI=OFF -DSDL_DBUS=OFF -DSDL_IBUS=OFF
cmake --build sdl-build -j8 && cmake --install sdl-build --prefix $PWD/sdl-install

cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$PWD/sdl-install
cmake --build build -j8          # -> build/src/previous
```

`SDL/`, `sdl-build/`, `sdl-install/`, `build/` and unpacked disk images in `disks/` are ignored by git.

The ROM images ship in `src/` (`Rev_*.BIN`, `ND_step1_v43.BIN`). The tools find them there as long as the binary stays in `build/src/`.

## Release tarball

`agent/tools/release.sh OUTDIR` packs the committed tree together with Linux binaries as `previous-agent-rREV-linux-ARCH.tar.gz`. SDL and libpng are linked in, so the binary only needs glibc. Whoever unpacks it runs `agent/tools/setup.sh`, which unpacks the disk image and builds the emulator only if the packed binary doesn't run on that host. `setup.sh` works in a git checkout as well.
