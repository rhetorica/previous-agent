#!/usr/bin/env python3
"""Drive a headless Previous through its control FIFO.

    python3 agentctl.py [--timeout SECONDS] RUNDIR 'moveto 30 31' 'click' 'wait 500' 'grab /tmp/a.png'

--timeout is wall-clock seconds for the whole batch (default 300); a batch that
waits for a boot needs more. Expects Previous to have been started by start.sh (control FIFO at
RUNDIR/control, stdout in RUNDIR/out.log). Sends each command as
"previous-agent <command>", adds an echo marker, and waits until the
emulator has run them all. Prints the replies for this batch. Import and call
send() from scripts.
"""
import itertools, os, sys, time

_seq = itertools.count(int(time.time() * 1000))
CHUNK = 1000        # Previous reads the FIFO 4x a second, at most 4095 bytes a read


def _write(fifo, text):
    fd = os.open(fifo, os.O_WRONLY)
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


def send(rundir, cmds, timeout=300):
    tag = 'batch-done-%d' % next(_seq)
    log = os.path.join(rundir, 'out.log')
    start = os.path.getsize(log) if os.path.exists(log) else 0
    lines = ['previous-agent ' + c for c in list(cmds) + ['echo ' + tag]]
    buf = ''
    for line in lines:
        if buf and len(buf) + len(line) + 1 > CHUNK:
            _write(os.path.join(rundir, 'control'), buf)
            buf = ''
            time.sleep(0.3)
        buf += line + '\n'
    _write(os.path.join(rundir, 'control'), buf)
    t0 = time.time()
    while time.time() - t0 < timeout:
        with open(log) as f:
            f.seek(start)
            text = f.read()
        if tag in text:
            out = text[:text.index(tag)].splitlines()
            return [l for l in out if l.startswith(('ok', 'err', 't='))]
        time.sleep(0.2)
    raise TimeoutError('emulator did not finish batch %s' % tag)


if __name__ == '__main__':
    args = sys.argv[1:]
    timeout = 300
    if args and args[0] == '--timeout':
        timeout = float(args[1])
        args = args[2:]
    for line in send(args[0], args[1:], timeout=timeout):
        print(line)
