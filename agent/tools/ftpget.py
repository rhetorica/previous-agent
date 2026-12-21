#!/usr/bin/env python3
"""Fetch a file from the guest over FTP.

    ftpget.py /me/clawd.tiff ./clawd.tiff

Passive mode cannot work through SLiRP, which forwards only guest ports 20
and 21 (host 42320/42321). So this uses active mode, listens on the host's
loopback and advertises 10.0.2.2, SLiRP's alias for the host, in PORT.
"""
import ftplib, socket, sys


def main():
    remote, local = sys.argv[1], sys.argv[2]
    ftp = ftplib.FTP()
    ftp.connect('127.0.0.1', 42321, timeout=30)
    ftp.login('me', 'password')
    ftp.set_pasv(False)

    def makeport():
        sock = socket.create_server(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        ftp.sendcmd('PORT 10,0,2,2,%d,%d' % (port >> 8, port & 255))
        return sock

    ftp.makeport = makeport
    with open(local, 'wb') as out:
        ftp.retrbinary('RETR ' + remote, out.write)
    ftp.quit()
    print('ok', local)


if __name__ == '__main__':
    main()
