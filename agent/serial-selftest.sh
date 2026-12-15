#!/bin/sh
# End-to-end check of the serial setup:
#   serial-selftest.sh PREVIOUS_BINARY DISK.dd RUNDIR
# 1. boots DISK.dd to a root shell on the serial console,
# 2. writes, compiles and runs Hello World in C over the serial line,
# 3. powers off cleanly and checks that the file system is marked clean,
# 4. boots a scratch copy of the disk multi-user through the ROM monitor
#    (still on the serial console) and shows that rc.boot skips fsck.
# DISK.dd is written to (steps 1-3); step 4 never touches it.
set -e
BIN=${1:?previous binary}; DISK=${2:?disk image}; RUN=${3:?run dir}
HERE=$(cd "$(dirname "$0")" && pwd); S="python3 $HERE/serialctl.py"
now() { date +%s; }

T=$(now); $S start "$RUN" --disk "$DISK" --previous "$BIN"
cat > "$RUN/hello.c" <<'C'
#include <stdio.h>

int main(void)
{
    printf("Hello, World!\n");
    return 0;
}
C
$S put "$RUN" "$RUN/hello.c" /tmp/hello.c
OUT=$($S run "$RUN" 'cd /tmp && cc -o hello hello.c && ./hello')
echo "guest says: $OUT"
[ "$OUT" = "Hello, World!" ] || { echo "FAIL: unexpected output"; exit 1; }
$S stop "$RUN"
$S fsstate "$DISK"
echo "steps 1-3 took $(( $(now) - T ))s"

# Step 4: what the next normal boot does. Copy the disk, boot it from the
# ROM monitor ("bsd" = boot SCSI disk, multi-user) and read rc.boot's
# disk-check line off the serial console. Then throw the copy away.
CHK="$RUN/bootcheck"; rm -rf "$CHK"; mkdir -p "$CHK"
cp "$DISK" "$CHK/disk.dd"
sed "s#^szImageName0 = .*#szImageName0 = $CHK/disk.dd#" "$RUN/previous.cfg" > "$CHK/previous.cfg"
mkfifo "$CHK/to-guest"; : > "$CHK/serial.log"
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$BIN" --dialogs off -c "$CHK/previous.cfg" \
  --altcons on --boot none --scc-a-in "$CHK/to-guest" --scc-a-out "$CHK/serial.log" \
  > "$CHK/previous.out" 2> "$CHK/previous.err" &
PID=$!
i=0; until grep -q 'NeXT>' "$CHK/serial.log"; do sleep 1; i=$((i+1)); [ $i -lt 60 ] || break; done
printf 'bsd\r' > "$CHK/to-guest"
i=0; until grep -q 'Setting up root mount entries' "$CHK/serial.log"; do sleep 1; i=$((i+1)); [ $i -lt 180 ] || break; done
kill $PID 2>/dev/null || true; wait $PID 2>/dev/null || true
LINE=$(tr -d '\r' < "$CHK/serial.log" | grep -A1 '^Checking disks' | tail -n 1)
rm -f "$CHK/disk.dd"
echo "next boot: $LINE"
case "$LINE" in
  *"file system clean: skipping check"*) echo PASS ;;
  *) echo "FAIL: next boot would run fsck"; exit 1 ;;
esac
