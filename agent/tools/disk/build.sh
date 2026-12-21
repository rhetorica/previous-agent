#!/bin/sh
# Runs INSIDE the guest, single-user on the serial console, booted from a
# scratch copy of the old fat disk (sd0) with a fresh copy of the clean disk
# attached as sd1. Expects /tmp/copy.dirs, /tmp/copy.ordered and /tmp/copy.fat
# (from mklist.py, sent with serialput.py).
fsck -p /dev/rsd1a || exit 1
mkdir -p /mnt; mount /dev/sd1a /mnt || exit 1
# leftovers on the clean disk that the old disk had already removed
rm -f /mnt/private/tmp/*.bom /mnt/private/spool/mqueue/qfAA00125
cd /
cpio -pdm /mnt < /tmp/copy.dirs || echo CPIO-FAIL
gnutar cfT - /tmp/copy.ordered | (cd /mnt && gnutar xpf -) || echo TAR-FAIL
# thin in place on the target; hard links share an inode, so skip what is already thin
for f in `cat /tmp/copy.fat`; do
  if lipo -info /mnt$f | grep -s 'Architectures in the fat file'; then
    lipo /mnt$f -thin m68k -output /tmp/thin.o && cat /tmp/thin.o > /mnt$f || echo THIN-FAIL $f
  fi
done
rm -f /tmp/thin.o
# rewriting an archive makes its ranlib table of contents look stale to ld
for f in `grep '\.a$' /tmp/copy.fat`; do ranlib /mnt$f; done
sync
df /mnt
umount /mnt
fsck -n /dev/rsd1a
echo BUILD-DONE
