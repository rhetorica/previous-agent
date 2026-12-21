import os, sys, hashlib, struct
A, C, OUT = sys.argv[1:4]
EXCL = ['NextLibrary/Documentation/NextDev', 'NextDeveloper/Source', 'lib/i386', 'lib/sparc', 'lib/hppa',
        'private/vm', 'private/tmp', 'private/adm', 'private/spool', 'lost+found', '.nfsd__CASE__TEST__',
        'private/etc/mtab', 'private/etc/utmp', 'private/etc/lookupd.pid', 'private/etc/nibindd.pid', 'NextLibrary/Receipts/DeveloperDoc.pkg', 'NextLibrary/Receipts/GNUSource.pkg']
def excluded(rel):
    return any(rel == e or rel.startswith(e + '/') for e in EXCL)
def md5(p):
    with open(p, 'rb') as f: return hashlib.md5(f.read()).hexdigest()
TOPLINKS = set()
entries = []; fat = []; nbytes = 0
for root, dirs, files in os.walk(A):
    relroot = os.path.relpath(root, A)
    for d in sorted(dirs):
        p = os.path.join(root, d); rel = os.path.normpath(os.path.join(relroot, d))
        if excluded(rel): continue
        q = os.path.join(C, rel)
        if os.path.islink(p):
            if not (os.path.islink(q) and os.readlink(q) == os.readlink(p)): entries.append(rel)
            continue
        if not os.path.isdir(q) or os.path.islink(q): entries.append(rel)
    dirs[:] = sorted(d for d in dirs if not os.path.islink(os.path.join(root, d)) and not excluded(os.path.normpath(os.path.join(relroot, d))))
    for fn in sorted(files):
        p = os.path.join(root, fn); rel = os.path.normpath(os.path.join(relroot, fn))
        if excluded(rel): continue
        q = os.path.join(C, rel)
        if os.path.islink(p):
            if not (os.path.islink(q) and os.readlink(q) == os.readlink(p)): entries.append(rel)
            continue
        if os.path.isfile(q) and not os.path.islink(q) and os.path.getsize(q) == os.path.getsize(p) and md5(p) == md5(q):
            continue
        entries.append(rel); nbytes += os.path.getsize(p)
        with open(p, 'rb') as f:
            if f.read(4) == b'\xca\xfe\xba\xbe': fat.append(rel)
with open(OUT + '.list', 'w') as f: f.write(''.join('./' + e + '\n' for e in entries))
with open(OUT + '.fat', 'w') as f: f.write(''.join('/' + e + '\n' for e in fat))
print(len(entries), 'entries', nbytes / 1e6, 'MB,', len(fat), 'fat')
