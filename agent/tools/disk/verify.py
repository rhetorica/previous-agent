import os, sys, struct, hashlib
NX, A, C, LST = sys.argv[1:5]
def rd(p): return open(p,'rb').read()
def m68k(b):
    if b[:4] != b'\xca\xfe\xba\xbe': return b
    n = struct.unpack('>I', b[4:8])[0]
    for i in range(n):
        ct, cs, off, size, al = struct.unpack('>iiIII', b[8+20*i:28+20*i])
        if ct == 6: return b[off:off+size]
bad = 0; n = 0
copied = set()
for l in open(LST):
    rel = l.strip()[2:]; copied.add(rel)
    p, q = os.path.join(NX, rel), os.path.join(A, rel)
    if os.path.islink(q):
        ok = os.path.islink(p) and os.readlink(p) == os.readlink(q)
    elif os.path.isdir(q): ok = os.path.isdir(p)
    else:
        ok = os.path.isfile(p) and rd(p) == m68k(rd(q))
        if rel == '.NeXT/.NeXTdefaults.L': ok = True
    n += 1
    if not ok: bad += 1; print('MISMATCH', rel)
# untouched clean files should be identical
for root, ds, fs in os.walk(C):
    for fn in fs:
        q = os.path.join(root, fn); rel = os.path.relpath(q, C)
        if rel in copied or os.path.islink(q): continue
        p = os.path.join(NX, rel)
        if not os.path.exists(p): print('MISSING-CLEAN', rel); continue
        if rd(p) != rd(q) and not rel.startswith(('etc/', 'private/')): print('CHANGED-CLEAN', rel)
fat = sum(1 for r, ds, fs in os.walk(NX) for f in fs if not os.path.islink(os.path.join(r, f)) and open(os.path.join(r, f), 'rb').read(4) == b'\xca\xfe\xba\xbe')
print('checked', n, 'bad', bad, 'fat files left', fat)
