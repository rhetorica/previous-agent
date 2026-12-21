#!/bin/sh
# Pack the committed tree plus Linux binaries into a tarball:
#   release.sh OUTDIR     -> OUTDIR/previous-agent-rREV-linux-ARCH.tar.gz (and .sha256)
# REV is the upstream revision, read from AGENTS.md. SDL, libpng and libstdc++
# are linked in statically and readline is left out, so the binary needs only
# glibc, at least as new as this host's symbols require. Needs git, cmake, a
# compiler, libpng's static library and 7z or py7zr.
set -e
OUT=$(mkdir -p "${1:?output dir}" && cd "$1" && pwd)
cd "$(git rev-parse --show-toplevel)"
REV=$(sed -n 's/.*branch, \(r[0-9][0-9]*\)).*/\1/p' AGENTS.md | head -n 1)
NAME=previous-agent-$REV; J=$(getconf _NPROCESSORS_ONLN)
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
mkdir "$TMP/$NAME" && git archive HEAD | tar x -C "$TMP/$NAME"
if command -v 7z >/dev/null 2>&1; then 7z x -y -o"$TMP" agent/vendor/SDL.7z >/dev/null
else python3 -c 'import py7zr, sys; py7zr.SevenZipFile(sys.argv[1]).extractall(sys.argv[2])' agent/vendor/SDL.7z "$TMP"; fi

cmake -S "$TMP/SDL" -B "$TMP/sdl-build" -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF \
  -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF \
  -DSDL_VULKAN=OFF -DSDL_PIPEWIRE=OFF -DSDL_PULSEAUDIO=OFF -DSDL_JACK=OFF -DSDL_ALSA=OFF \
  -DSDL_SNDIO=OFF -DSDL_CAMERA=OFF -DSDL_HIDAPI=OFF -DSDL_DBUS=OFF -DSDL_IBUS=OFF
cmake --build "$TMP/sdl-build" -j$J && cmake --install "$TMP/sdl-build" --prefix "$TMP/sdl"

PNG=$(cc -print-file-name=libpng16.a); Z=$(cc -print-file-name=libz.a)
cmake -S "$TMP/$NAME" -B "$TMP/build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$TMP/sdl" \
  -DCMAKE_DISABLE_FIND_PACKAGE_Readline=ON -DPNG_LIBRARY="$PNG" -DPNG_LIBRARY_RELEASE="$PNG" -DZLIB_LIBRARY="$Z" \
  -DCMAKE_C_STANDARD_LIBRARIES="$Z" -DCMAKE_CXX_STANDARD_LIBRARIES="$Z" \
  -DCMAKE_EXE_LINKER_FLAGS="-static-libstdc++ -static-libgcc"
cmake --build "$TMP/build" -j$J

mkdir -p "$TMP/$NAME/build/src/ditool"
cp "$TMP/build/src/previous" "$TMP/$NAME/build/src/"
cp "$TMP/build/src/ditool/ditool" "$TMP/$NAME/build/src/ditool/"
strip "$TMP/$NAME/build/src/previous" "$TMP/$NAME/build/src/ditool/ditool"
T=$NAME-linux-$(uname -m).tar.gz
tar -C "$TMP" --owner=0 --group=0 --numeric-owner -czf "$OUT/$T" "$NAME"
(cd "$OUT" && sha256sum "$T" > "$T.sha256" && cat "$T.sha256")
