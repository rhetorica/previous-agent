#!/usr/bin/env python3
"""Drive a headless Previous over its serial console (no screen, no mouse).

Boots the guest with serial port A as the alternate console (--altcons), so
the NeXT ROM, the kernel and a root shell all talk over the serial line, and
nothing is ever drawn on the emulated screen. See manuals/remote.howto.txt.

    serialctl.py start RUNDIR --disk DISK.dd [--rom-dir DIR] [--previous BIN]
    serialctl.py run   RUNDIR 'cc -o /tmp/hello /tmp/hello.c && /tmp/hello'
    serialctl.py put   RUNDIR local.c /tmp/hello.c      # text or binary
    serialctl.py get   RUNDIR /tmp/hello local-hello    # text or binary
    serialctl.py stop  RUNDIR                            # clean power-off
    serialctl.py kill  RUNDIR                            # last resort (fsck next boot)
    serialctl.py fsstate DISK.dd                         # clean or dirty?

`run` prints the command's output and exits with the guest command's exit
status. Every command gets one shell line; stdin is the serial line, so
don't run anything that reads from the terminal (use `put` and files).

RUNDIR holds: previous.cfg (generated), to-guest (FIFO into port A),
serial.log (everything the guest wrote to port A), control (Previous's
command FIFO), previous.out / previous.err, dma.log (DMA messages from
the agent build), previous.pid.

Import and use Serial(RUNDIR) from other scripts for the same operations.
"""
import argparse, binascii, os, re, shutil, signal, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CFG = os.path.join(os.path.dirname(HERE), 'configs', 'previous.cfg.serial')
PROMPT = '\x02PS>'                # unique prompt; \x02 never occurs in normal output
LINE_MAX = 200                    # the guest tty's canonical buffer is 256 bytes
UFS_MAGIC = b'\x00\x01\x19\x54'     # 4.3BSD fs_magic, big-endian
UFS_MAGIC_OFF = 1372              # offset of fs_magic in the superblock
UFS_CLEAN_OFF = 0xd1              # fs_clean: 1 after a clean unmount, 2 while mounted


class GuestError(RuntimeError):
    pass


class Serial:
    def __init__(self, rundir):
        self.rundir = os.path.abspath(rundir)
        self.log = os.path.join(self.rundir, 'serial.log')
        self.fifo = os.path.join(self.rundir, 'to-guest')
        self.seq = int(time.time() * 1000) % 1000000

    # ---- low level -------------------------------------------------------
    def size(self):
        return os.path.getsize(self.log)

    def read_from(self, pos):
        with open(self.log, 'rb') as f:
            f.seek(pos)
            return f.read().decode('latin-1')

    def write(self, text):
        """Send raw characters to the guest (FIFO into serial port A)."""
        if '\x01' in text:
            raise ValueError('ctrl-A cannot be sent: ctrl-A x quits Previous')
        fd = os.open(self.fifo, os.O_WRONLY)
        try:
            os.write(fd, text.encode('latin-1'))
        finally:
            os.close(fd)

    def alive(self):
        try:
            with open(os.path.join(self.rundir, 'previous.pid')) as f:
                pid = int(f.read())
            os.kill(pid, 0)
        except (OSError, ValueError):
            return None
        try:                      # a zombie (exited, not yet reaped) is not alive
            with open('/proc/%d/stat' % pid) as f:
                if f.read().rsplit(')', 1)[1].split()[0] == 'Z':
                    return None
        except OSError:
            pass
        return pid

    def wait_for(self, pattern, pos, timeout):
        """Wait until regex `pattern` appears in serial output after `pos`."""
        rx = re.compile(pattern)
        t0 = time.time()
        while time.time() - t0 < timeout:
            text = self.read_from(pos)
            m = rx.search(text)
            if m:
                return text, m
            if not self.alive():
                raise GuestError('Previous is not running (see %s/previous.err)' % self.rundir)
            time.sleep(0.05)
        raise TimeoutError('no %r on serial line after %ss' % (pattern, timeout))

    # ---- shell -----------------------------------------------------------
    def run(self, cmd, timeout=600):
        """Run one shell command line in the guest; return (status, output)."""
        if '\n' in cmd or '\r' in cmd:
            raise ValueError('one line per command (use put for files)')
        if len(cmd) > LINE_MAX:
            raise ValueError('command longer than %d chars; put a script and run it' % LINE_MAX)
        self.seq += 1
        tag = 'Q%dZ' % self.seq
        # The quotes keep the echoed input (if any) from matching the markers.
        pos = self.size()
        self.write('echo %s""B; %s\r' % (tag, cmd))
        self.write('echo %s""E $?\r' % tag)
        text, m = self.wait_for(r'%sE (\d+)\r?\n' % tag, pos, timeout)
        start = text.find(tag + 'B')
        out = text[start + len(tag) + 1:m.start()] if start >= 0 else text[:m.start()]
        out = out.replace('\r', '').lstrip('\n')
        out = out.replace(PROMPT + '# ', '').replace(PROMPT, '')
        return int(m.group(1)), out

    def check(self, cmd, timeout=600):
        status, out = self.run(cmd, timeout)
        if status:
            raise GuestError('`%s` exited %d:\n%s' % (cmd, status, out))
        return out

    def put(self, local, remote, timeout=600):
        """Copy a host file into the guest (uuencode over the serial line)."""
        with open(local, 'rb') as f:
            data = f.read()
        mode = '%o' % (os.stat(local).st_mode & 0o777)
        lines = ['begin %s %s' % (mode, remote)]
        for i in range(0, len(data), 45):
            lines.append(binascii.b2a_uu(data[i:i + 45]).decode().rstrip('\n'))
        lines += ['`', 'end']
        self.seq += 1
        tmp = '/tmp/.put%d.uu' % self.seq
        # Here-document: the shell reads the lines itself, so no per-line round trip.
        pos = self.size()
        self.write('cat > %s <<"EOF_UU"\r' % tmp)
        chunk = ''
        for line in lines + ['EOF_UU']:
            chunk += line + '\r'
            if len(chunk) > 900:
                self.write(chunk)
                chunk = ''
        self.write(chunk)
        self.check('uudecode %s && rm -f %s' % (tmp, tmp), timeout)
        got = self.check("sum %s" % remote).split()
        want = bsd_sum(data)
        if int(got[0]) != want:
            raise GuestError('checksum mismatch for %s: guest %s, host %d' % (remote, got[0], want))

    def get(self, remote, local, timeout=600):
        """Copy a guest file to the host (uuencode over the serial line)."""
        out = self.check('uuencode %s x' % remote, timeout)
        body = out.split('begin ', 1)[1].split('\n', 1)[1]
        data = b''
        for line in body.split('\n'):
            if line.strip() == 'end':
                break
            if line:
                data += binascii.a2b_uu(line)
        with open(local, 'wb') as f:
            f.write(data)
        got = int(self.check('sum %s' % remote).split()[0])
        if got != bsd_sum(data):
            raise GuestError('checksum mismatch for %s' % remote)
        return len(data)


def bsd_sum(data):
    """The checksum printed by `sum` (BSD algorithm, as on NEXTSTEP)."""
    s = 0
    for b in data:
        s = ((s >> 1) | ((s & 1) << 15)) + b
        s &= 0xffff
    return s


# ---- process control ------------------------------------------------------
def fs_state(disk):
    """Clean flag of the first UFS file system in a NeXT disk image:
    'clean', 'dirty' (not unmounted: the next multi-user boot runs fsck)
    or None if no file system was found."""
    with open(disk, 'rb') as f:
        data = f.read(8 * 1024 * 1024)
    i = data.find(UFS_MAGIC)
    if i < UFS_MAGIC_OFF:
        return None
    flag = data[i - UFS_MAGIC_OFF + UFS_CLEAN_OFF]
    return 'clean' if flag == 1 else 'dirty'


def _launch(s, previous, extra):
    run = s.rundir
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    # the agent build's DMA messages go here, not to previous.err
    env.setdefault('PREVIOUS_DMA_LOG', os.path.join(run, 'dma.log'))
    cmd = [previous, '--dialogs', 'off', '-c', os.path.join(run, 'previous.cfg'),
           '--altcons', 'on', '--scc-a-in', s.fifo, '--scc-a-out', s.log,
           '--cmd-fifo', os.path.join(run, 'control')] + extra
    p = subprocess.Popen(cmd, cwd=run, env=env, start_new_session=True,
                         stdin=subprocess.DEVNULL,
                         stdout=open(os.path.join(run, 'previous.out'), 'a'),
                         stderr=open(os.path.join(run, 'previous.err'), 'a'))
    with open(os.path.join(run, 'previous.pid'), 'w') as f:
        f.write(str(p.pid))
    s.proc = p
    return p.pid


def _wait_exit(s, pid, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        proc = getattr(s, 'proc', None)
        if proc is not None and proc.pid == pid:
            if proc.poll() is not None:
                return True
        elif not s.alive():
            return True
        time.sleep(0.2)
    return False


def _wait_shell(s, pos, timeout):
    # Single-user root shell: rc.boot prints the stty line, then "# ".
    s.wait_for(r'erase \^\? intr \^C kill \^U\r?\n# ', pos, timeout)
    # Quiet, predictable shell: no echo, unique prompt.
    pos = s.size()
    s.write("stty -echo; PS1='%s'; export PS1; PATH=/bin:/usr/bin:/usr/ucb:/etc:/usr/etc:/usr/local/bin; export PATH; echo READY\"\"Z\r" % PROMPT)
    s.wait_for(r'READYZ', pos, 30)
    s.check('cd /; umask 022; TERM=dumb; HOME=/; export TERM HOME')


def start(args):
    run = os.path.abspath(args.rundir)
    os.makedirs(run, exist_ok=True)
    s = Serial(run)
    if s.alive():
        sys.exit('already running in %s' % run)
    previous = args.previous or shutil.which('previous')
    if not previous:
        sys.exit('give --previous BIN (Previous binary)')
    rom_dir = args.rom_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(previous)))), 'src')
    disk = os.path.abspath(args.disk)
    for p in (disk, os.path.join(rom_dir, 'Rev_2.5_v66.BIN')):
        if not os.path.exists(p):
            sys.exit('not found: %s (use --disk / --rom-dir)' % p)
    state = fs_state(disk)
    with open(args.cfg) as f:
        cfg = f.read().replace('ROMDIR', rom_dir).replace('DISK.dd', disk)
    with open(os.path.join(run, 'previous.cfg'), 'w') as f:
        f.write(cfg)
    for name in ('to-guest', 'control'):
        try:
            os.unlink(os.path.join(run, name))
        except FileNotFoundError:
            pass
    os.mkfifo(s.fifo)
    open(s.log, 'w').close()
    t0 = time.time()
    pid = _launch(s, previous, args.extra)
    _wait_shell(s, 0, args.timeout)
    if state == 'dirty':
        # A single-user boot skips fsck, so a disk that was not shut down
        # cleanly is checked here. fsck marks it clean; the guest must then
        # stop without syncing (BSD rule after repairing a mounted root).
        # A guest reboot drops into the ROM monitor under Previous, so power
        # off and boot again from the host.
        print('disk was not shut down cleanly; running fsck -y, then booting again')
        status, out = s.run('fsck -y /dev/rsd0a', args.timeout)
        sys.stdout.write(out)
        s.write('/usr/etc/halt -n -q -p\r')
        _wait_exit(s, pid, 120)
        pos = s.size()
        pid = _launch(s, previous, args.extra)
        _wait_shell(s, pos, args.timeout)
    # Single-user mode starts no swapping; turn it on so big builds don't run
    # out of memory.
    s.run('/usr/etc/mach_swapon -a')
    print('ready after %.1fs (pid %d); serial log: %s' % (time.time() - t0, pid, s.log))


def stop(args):
    s = Serial(args.rundir)
    pid = s.alive()
    if not pid:
        sys.exit('not running')
    t0 = time.time()
    # halt syncs, marks / clean and powers off, which makes Previous exit.
    # -q skips the polite kill-everything round (~8 s): single-user mode
    # runs nothing but this shell.
    s.write('sync; /usr/etc/halt -q -p\r')
    if not _wait_exit(s, pid, args.timeout):
        sys.exit('guest did not power off within %ss; `kill` will force it (fsck at next boot)' % args.timeout)
    disk = _cfg_disk(s.rundir)
    state = fs_state(disk) if disk else None
    print('powered off after %.1fs; file system %s' % (time.time() - t0, state or 'unknown'))
    if state == 'dirty':
        sys.exit(1)


def _cfg_disk(rundir):
    try:
        with open(os.path.join(rundir, 'previous.cfg')) as f:
            m = re.search(r'^szImageName0 = (.*)$', f.read(), re.M)
        return m.group(1).strip() if m else None
    except OSError:
        return None


def kill(args):
    s = Serial(args.rundir)
    pid = s.alive()
    if pid:
        os.kill(pid, signal.SIGTERM)
        print('killed %d; the disk was not unmounted, next boot will fsck' % pid)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='op', required=True)
    p = sub.add_parser('start', help='boot to a root shell on the serial console')
    p.add_argument('rundir')
    p.add_argument('--disk', required=True, help='NeXT disk image (it is written to)')
    p.add_argument('--previous', help='Previous binary (default: previous on PATH)')
    p.add_argument('--rom-dir', help='directory with Rev_2.5_v66.BIN (default: src/ of the Previous tree)')
    p.add_argument('--cfg', default=DEFAULT_CFG, help='config template (default: agent/configs/previous.cfg.serial)')
    p.add_argument('--timeout', type=float, default=600)
    p.add_argument('extra', nargs='*', help='more Previous options, after --')
    p = sub.add_parser('run', help='run one shell command line')
    p.add_argument('rundir'); p.add_argument('cmd'); p.add_argument('--timeout', type=float, default=600)
    p = sub.add_parser('put', help='copy a host file into the guest')
    p.add_argument('rundir'); p.add_argument('local'); p.add_argument('remote')
    p = sub.add_parser('get', help='copy a guest file to the host')
    p.add_argument('rundir'); p.add_argument('remote'); p.add_argument('local')
    p = sub.add_parser('stop', help='halt and power off cleanly')
    p.add_argument('rundir'); p.add_argument('--timeout', type=float, default=120)
    p = sub.add_parser('kill', help='kill Previous (unclean)')
    p.add_argument('rundir')
    p = sub.add_parser('fsstate', help='print clean/dirty for a disk image (when not running)')
    p.add_argument('disk')
    a = ap.parse_args()
    if a.op == 'start':
        start(a)
    elif a.op == 'run':
        status, out = Serial(a.rundir).run(a.cmd, a.timeout)
        sys.stdout.write(out)
        sys.exit(status)
    elif a.op == 'put':
        Serial(a.rundir).put(a.local, a.remote)
    elif a.op == 'get':
        print(Serial(a.rundir).get(a.remote, a.local), 'bytes')
    elif a.op == 'stop':
        stop(a)
    elif a.op == 'kill':
        kill(a)
    elif a.op == 'fsstate':
        state = fs_state(a.disk)
        print(state or 'no file system found')
        sys.exit(0 if state == 'clean' else 1)


if __name__ == '__main__':
    main()
