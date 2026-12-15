#!/usr/bin/env python3
"""serialsh.py RUNDIR TIMEOUT 'shell command' : run a command over serial, print output."""
import os, sys, time, random
run, timeout, cmd = sys.argv[1], float(sys.argv[2]), sys.argv[3]
log = os.path.join(run, 'serial.log')
tag = 'Q%06d' % random.randrange(10**6)
start = os.path.getsize(log)
line = cmd + '; echo %s$?%s\r' % (tag[:3] + '_' + tag[3:] + '=', 'END')
fd = os.open(os.path.join(run, 'to-guest'), os.O_WRONLY)
data = line.encode()
for i in range(0, len(data), 64):
    os.write(fd, data[i:i+64]); time.sleep(0.02)
os.close(fd)
want = tag[:3] + '_' + tag[3:] + '='
t0 = time.time()
while time.time() - t0 < timeout:
    with open(log, 'rb') as f:
        f.seek(start); txt = f.read().decode('latin1').replace('\r', '')
    import re
    m = re.search(re.escape(want) + r'(\d+)END', txt)
    if m:
        i = m.start()
        body = txt[:i]
        # drop echoed command line
        nl = body.find('\n')
        print(body[nl+1:] if nl >= 0 else body, end='')
        rc = m.group(1)
        print('[rc=%s]' % rc); sys.exit(0)
    time.sleep(0.5)
print(txt[-2000:]); print('[TIMEOUT]'); sys.exit(1)
