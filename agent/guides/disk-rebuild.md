# Rebuilding the agentic disk

How `disks/OS42_2GB.agentic.7z` was made, so it can be made again. All of it runs on a Linux host with the emulator and `ditool` built as in [building.md](building.md). The scripts are in `agent/tools/disk/`.

Why not just delete files from the old image: a UFS image keeps the bytes of deleted files in its free blocks, so a disk that has had 300 MB installed and then removed still compresses as if it held them. Copying only the wanted files onto a fresh copy of the clean disk, then zeroing every free fragment, is what makes it small.

1. Extract both images with `ditool -im IMAGE -p a -out DIR` and list what differs:

       python3 mklist.py old/ clean/ copy      # writes copy.list and copy.fat

   `EXCL` at the top of `mklist.py` is what gets left out (GNU source, NextDev docs, cross compilers, logs, swap, tmp). Split `copy.list` into directories (`copy.dirs`) and the rest, and put the files listed in `copy.fat` last (`copy.ordered`), so the space they free when thinned sits at the end.

2. Boot a scratch copy of the old disk single-user on the serial console, with a copy of the clean disk as SCSI 1:

       previous --dialogs off -c run.cfg --sound off --altcons true --boot scsi \
           --scsi 0=old-copy.dd --scsi 1=new.dd --scc-a-in to-guest --scc-a-out from-guest --cmd-fifo control

   (`run.cfg` is `agent/configs/previous.cfg.example.real` with the NeXTdimension off and `bRealtime = FALSE`. Keep `cat from-guest >> serial.log` running and a writer holding `to-guest` open.) `serialput.py` sends the lists and `build.sh` to the guest; `serialsh.py RUNDIR TIMEOUT 'sh /tmp/build.sh'` runs it, about 10 minutes.

3. Any changes to root's defaults: `dwrite` writes to the home directory of the user running it, not `$HOME`, so copy `/mnt/.NeXT/.NeXTdefaults.{L,D}` over root's, `dwrite`, and copy them back. Then `sync; halt` and quit Previous.

4. On the host:

       python3 ufszero.py new.dd                        # zero every free fragment (reads the cylinder group maps)
       python3 verify.py new/ old/ clean/ copy.list     # after extracting new.dd with ditool: every copied file matches, m68k slice for fat ones
       B=https://github.com/rhetorica/previous-agent/blob/main/agent/guides
       sed "s#](\([a-z-]*\.md\))#]($B/\1)#g" agent/guides/disk.md > OS42_2GB.agentic.dd.md   # the guide, with links that work outside the repository
       7z a -mx9 -md=1024m -mfb=273 OS42_2GB.agentic.7z OS42_2GB.agentic.dd.md OS42_2GB.agentic.dd

Do not zero the free space from inside the guest by filling the disk with a file: when the disk fills, Mach's pager hangs the machine.
