#!/usr/bin/env python3
"""ufszero.py IMAGE [--dry] : zero every free fragment of the first 4.3BSD UFS
partition in a NeXT disk image (old-format cylinder groups, big-endian)."""
import struct, sys
img = sys.argv[1]; dry = '--dry' in sys.argv
f = open(img, 'r+b')
# find the superblock: magic 0x011954 at sb+1372, sb = partition start + 8192
part = None
for off in range(0, 4 << 20, 512):
    f.seek(off + 8192 + 1372)
    if f.read(4) == b'\x00\x01\x19\x54':
        part = off; break
assert part is not None, 'no superblock'
f.seek(part + 8192); sb = f.read(2048)
I = lambda o: struct.unpack('>i', sb[o:o+4])[0]
sblkno, cblkno, iblkno, dblkno, cgoffset, cgmask = (I(o) for o in (8, 12, 16, 20, 24, 28))
size, dsize, ncg, bsize, fsize, frag = (I(o) for o in (36, 40, 44, 48, 52, 56))
cgsize, cpg, ipg, fpg = I(160), I(180), I(184), I(188)
print('partition at', part, 'size', size, 'frags of', fsize, 'ncg', ncg, 'fpg', fpg, 'clean', sb[0x0d1 + 0])
zeroed = 0; Z = bytes(fsize)
for c in range(ncg):
    cgbase = fpg * c
    cgstart = cgbase + cgoffset * (c & ~cgmask)
    cgtod = cgstart + cblkno
    f.seek(part + cgtod * fsize); cg = f.read(cgsize)
    magic = struct.unpack('>i', cg[980:984])[0]
    assert magic == 0x090255, 'bad cg magic in cg %d' % c
    ndblk = struct.unpack('>i', cg[20:24])[0]
    freemap = cg[984:]
    nfree = 0
    run_start = None
    def flush(a, b):
        global zeroed
        if a is None: return
        if not dry:
            f.seek(part + (cgbase + a) * fsize); f.write(bytes((b - a) * fsize))
        zeroed += b - a
    for i in range(ndblk):
        isfree = freemap[i >> 3] >> (i & 7) & 1
        if isfree:
            nfree += 1
            if run_start is None: run_start = i
        elif run_start is not None:
            flush(run_start, i); run_start = None
    flush(run_start, ndblk)
    cs_nbfree, cs_nffree = struct.unpack('>ii', cg[28:36])[0:1] + struct.unpack('>i', cg[36:40])
    assert nfree == cs_nbfree * frag + cs_nffree, ('cg', c, nfree, cs_nbfree, cs_nffree)
print('zeroed frags', zeroed, '=', zeroed * fsize / 1e6, 'MB', '(dry run)' if dry else '')
