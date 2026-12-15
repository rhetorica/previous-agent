#!/usr/bin/env python3
"""Run shell commands in the guest over Telnet and print their output.

    guestsh.py [--su] [--timeout S] 'cd /tmp' 'cc -o hello hello.c' './hello'

Logs in as me/password through SLiRP's forward (host port 42323), optionally
becomes root with su (root has no password), and runs each argument as one
command line (it may hold newlines, e.g. a "cat > f << EOF" here-document).
The guest shell is csh.
"""
import argparse, re, socket, sys, time

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
PROMPT = '@@P@@ '


class Telnet:
    def __init__(self, host='127.0.0.1', port=42323):
        self.sock = socket.create_connection((host, port), timeout=10)
        self.sock.settimeout(0.3)
        self.buf = ''

    def _recv(self):
        try:
            data = self.sock.recv(4096)
        except socket.timeout:
            return ''
        if not data:
            raise EOFError('connection closed')
        out, i = bytearray(), 0
        while i < len(data):
            c = data[i]
            if c == IAC and i + 1 < len(data):
                cmd = data[i + 1]
                if cmd in (DO, DONT, WILL, WONT) and i + 2 < len(data):
                    opt = data[i + 2]
                    if cmd == DO:
                        self.sock.send(bytes([IAC, WONT, opt]))
                    elif cmd == WILL:   # accept echo and suppress-go-ahead only
                        self.sock.send(bytes([IAC, DO if opt in (1, 3) else DONT, opt]))
                    i += 3
                    continue
                if cmd == SB:
                    j = data.find(bytes([IAC, SE]), i)
                    i = j + 2 if j >= 0 else len(data)
                    continue
                i += 2
                continue
            out.append(c)
            i += 1
        return out.decode('latin1')

    def until(self, pattern, timeout=60):
        rx, t0 = re.compile(pattern), time.time()
        while time.time() - t0 < timeout:
            self.buf += self._recv()
            m = rx.search(self.buf)
            if m:
                text, self.buf = self.buf[:m.end()], self.buf[m.end():]
                return text
        raise TimeoutError(self.buf[-500:])

    def send(self, line):
        self.sock.send(line.encode('latin1') + b'\r\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--user', default='me')
    ap.add_argument('--password', default='password')
    ap.add_argument('--su', action='store_true')
    ap.add_argument('--timeout', type=float, default=300, help='seconds per command')
    ap.add_argument('--port', type=int, default=42323)
    ap.add_argument('cmds', nargs='*')
    a = ap.parse_args()
    t = Telnet(port=a.port)
    t.until(r'login: ?$')
    t.send(a.user)
    t.until(r'assword: ?$')
    t.send(a.password)
    t.until(r'[#%>$] $')
    if a.su:
        t.send('su')
        if 'assword' in t.until(r'(assword: ?|# )$'):
            t.send('')
            t.until(r'# $')
    # no terminal echo, so the output is exactly what the command printed
    # built from two halves so the echo of this line can't match the prompt
    t.send('stty -echo; set p1="%s"; set prompt="${p1}%s"' % (PROMPT[:3], PROMPT[3:]))
    t.until(re.escape(PROMPT) + '$')
    for cmd in a.cmds:
        t.send(cmd)
        out = t.until(re.escape(PROMPT) + '$', a.timeout)[:-len(PROMPT)].replace('\r', '')
        sys.stdout.write(out)
        sys.stdout.flush()
    t.send('exit')


if __name__ == '__main__':
    main()
