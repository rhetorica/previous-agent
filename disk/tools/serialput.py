#!/usr/bin/env python3
"""serialput.py RUNDIR LOCALFILE REMOTEPATH : send a file to the guest over serial (gzip+uuencode)."""
import os, sys, time, gzip, binascii, subprocess
run, local, remote = sys.argv[1:4]
data = gzip.compress(open(local, 'rb').read(), 9)
lines = ['begin 644 x.gz']
for i in range(0, len(data), 45):
    lines.append(binascii.b2a_uu(data[i:i+45]).decode().rstrip('\n'))
lines += ['`', 'end']
fd = os.open(os.path.join(run, 'to-guest'), os.O_WRONLY)
def w(s):
    b = s.encode()
    for i in range(0, len(b), 64):
        os.write(fd, b[i:i+64]); time.sleep(0.01)
w('stty -echo; cat > /tmp/x.uu\r'); time.sleep(1)
for l in lines: w(l + '\r')
w('\x04'); time.sleep(1); w('stty echo\r')
os.close(fd)
print('sent', len(data), 'bytes gz')
G = [sys.executable, '-I', os.path.join(os.path.dirname(__file__), 'serialsh.py'), run, '600']
subprocess.run(G + ['cd /tmp && uudecode x.uu && gunzip -c x.gz > %s && rm x.uu x.gz && wc %s' % (remote, remote)])
