#!/bin/sh
# Get this kit ready to run: unpack the disk image, and build the emulator
# unless build/src/previous already runs here (release tarballs include it).
# Needs python3 to drive the guest, and 7z (or python3 with py7zr) to unpack;
# building also needs cmake, a C/C++ compiler and libpng's headers.
set -e
cd "$(dirname "$0")/../.."
DISK=disks/OS42_2GB.agentic

un7z() {   # un7z ARCHIVE OUTDIR
  for z in 7z 7zz 7za; do
    if command -v $z >/dev/null 2>&1; then $z x -y -o"$2" "$1" >/dev/null; return; fi
  done
  if python3 -c 'import py7zr' 2>/dev/null; then
    python3 -c 'import py7zr, sys; py7zr.SevenZipFile(sys.argv[1]).extractall(sys.argv[2])' "$1" "$2"
  else
    echo "setup.sh: install 7-Zip (apt-get install p7zip-full) or py7zr (pip install py7zr)" >&2; exit 1
  fi
}

if [ -e $DISK.dd ]; then echo "disk: $DISK.dd is already there, left alone"
else echo "disk: unpacking (2 GB)"; un7z $DISK.7z disks; fi

runs() { build/src/previous --version 2>/dev/null | grep -q "NeXT computer emulator"; }   # it exits 1 even so
if runs; then echo "emulator: build/src/previous runs here"
else
  echo "emulator: building"
  J=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
  [ -d SDL ] || un7z agent/vendor/SDL.7z .
  rm -rf build
  cmake -S SDL -B sdl-build -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
  -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF \
  -DSDL_VULKAN=OFF -DSDL_PIPEWIRE=OFF -DSDL_PULSEAUDIO=OFF -DSDL_JACK=OFF -DSDL_ALSA=OFF \
  -DSDL_SNDIO=OFF -DSDL_CAMERA=OFF -DSDL_HIDAPI=OFF -DSDL_DBUS=OFF -DSDL_IBUS=OFF
  cmake --build sdl-build -j$J
  cmake --install sdl-build --prefix "$PWD/sdl-install"
  cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$PWD/sdl-install"
  cmake --build build -j$J
  runs || { echo "setup.sh: the build finished but build/src/previous does not run" >&2; exit 1; }
fi
echo "ready: see AGENTS.md"
