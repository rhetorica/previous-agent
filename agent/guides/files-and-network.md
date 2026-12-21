# Getting files in and out, and running commands

Everything here except `ditool` needs a multi-user boot with Ethernet connected in SLiRP mode (`bEthernetConnected = TRUE`, `nHostInterface = 0`). Previous leaves Ethernet disconnected by default; `agent/configs/previous.cfg.example.new` turns it on. In serial mode use `serialctl.py put` and `get` instead ([serial.md](serial.md)).

| Host port | Guest port | Service |
| --------- | ---------- | ------- |
| 42320     | 20         | FTP data |
| 42321     | 21         | FTP control |
| 42323     | 23         | Telnet |

(Yes, it ACTUALLY runs Telnet and FTP by default, once a password is set. Truly a different era. Since root has no password, log in with `me`:`password` and then `su` as needed.)

- **NFS** (fast; Previous's built-in server): `--nfs DIR` appears in the guest as `/Net/nfs` (an automount; `ls /Net/nfs` triggers it).
- **FTP** (host port 42321, `me`/`password`): passive mode can't work, because SLiRP forwards only ports 20 and 21. Use active mode and advertise SLiRP's host alias, `PORT 10,0,2,2,...`; `agent/tools/ftpget.py` does this.
- **Telnet** (host port 42323, `me`/`password`): `agent/tools/guestsh.py 'cc -o hello hello.c' './hello'`. Add `--su` for a root shell (root has no password, so `su` doesn't prompt). The shell is csh and the userland is 4.3BSD-era: no `mkdir -p`, use `cat > f << EOF` (unquoted) for multi-line files.
- **ditool:** in a pinch, extracts files directly from a disk image without starting the guest (`ditool -im IMAGE -p a -out DIR`).

More on networking and file sharing: `manuals/networking.howto.txt` and `manuals/filesharing.howto.txt`.
