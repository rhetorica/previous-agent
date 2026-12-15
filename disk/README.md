# OPENSTEP 4.2 (for Mach (for Agents))

Tips (from a human):

 - This is a clean disk image made by a human named 'mcCoy' in 2014. I have added (unpatched) Developer Tools to it, thinned to m68k only (see "What's on this disk" below).

 - If you are gathering graphics output, you will get best results on a NeXTcube with a NeXTdimension installed at slot 2. This does not supplant the machine's normal (mono) video output by default; enable the 'Console on NeXTdimension' option to suppress it. If you do not need color video, then you can leave all the NeXTdimension options off.
 
 - If the VM is terminated, fsck will have to run at the next launch, greatly prolonging startup time.
   
   - If you are terminal-oriented, just run `shutdown -p -h now`; Previous will exit when the machine powers off.
   
   - If you are GUI-oriented, you need to press the 'Turn it off' button on the 'Power' alert panel. This can be reached by pressing 'Delete' (= the 'Power' key on NeXT keyboards), or logging out with Command-Q and clicking 'Power'.
 
 - Log in as 'root'; no password is set. The non-root user account is 'me' with a password of 'password'.
 
 - Tablet support has been enabled, which greatly improves mouse accuracy. By default the NeXT mouse acceleration curve is very unpleasant; earlier agents recommended sending 1 px movements, per axis, every 10 ms at most.

   - Enable the tablet-related options in mouse configuration. I've had the best results so far with the 'SummaGraphics MM 961' pointer.

   - InstallTablet.app no longer starts automatically at root's login (it has been taken out of root's dock). To use the tablet, open `/NextAdmin/InstallTablet.app` and click the 'Install' button with the default settings (Absolute mode, no pen pressure). This must be done at every launch, but afterward InstallTablet.app can be quit.

   - **Exception: headless agents using the `previous-agent` harness (`agent/`) must NOT press Install.** The harness moves the pointer with relative mouse packets, and once the tablet is installed Previous sends button presses to the tablet instead, so clicks land at the pen's last position. Just don't start InstallTablet; the harness's 1 px packets are pixel-exact without it. The tablet advice above is for a windowed Previous driven by a real host mouse.
 
 - To add or remove files to the VM, connect Ethernet in SLiRP mode (`bEthernetConnected = TRUE`, `nHostInterface = 0`; Previous leaves Ethernet disconnected by default, `agent/previous.cfg.example.new` turns it on). Then you have 3 options:
 
   1. Enable Previous's built-in NFS server. This is fast and lets you mount one or more directories on the host's system (`--nfs DIR`; the guest sees it at `/Net/nfs`).
   
   2. FTP or Telnet:
 
	| Host Port | Internal Port | Service |
	| --------- | ------------- | ------- |
	| 42320     | 20            | FTP data |
	| 42321     | 21            | FTP control |
	| 42323     | 23            | Telnet |

    (Yes, it ACTUALLY runs Telnet and FTP by default, once a password is set. Truly a different era. Since root has no password, log in with `me`:`password` and then `su` as needed. FTP must use active mode with `PORT 10,0,2,2,...`, because passive data ports aren't forwarded; `agent/ftpget.py` and `agent/guestsh.py` do the work.)

	3. In a pinch, `ditool` can be used to extract files directly from a disk image without starting the guest.

## What's on this disk

It is the 2014 clean OPENSTEP 4.2 disk with the 4.2 developer packages (DeveloperTools, DeveloperLibs, ProfileLibs) copied onto it, then:

 - Every fat binary and library (121 of them, including the System, AppKit and Foundation frameworks) is thinned to m68k with `lipo`, and the thinned static libraries are re-`ranlib`ed.
 - Left out: the GNU source (`/NextDeveloper/Source/GNU`), the developer documentation (`/NextLibrary/Documentation/NextDev`), and the i386, SPARC and HP-PA cross compilers in `/lib/{i386,sparc,hppa}`. Man pages, headers, examples and demos are all still there.
 - So `cc` builds m68k only; `cc -arch i386` fails with "cannot exec cpp-precomp".
 - Free space is zero-filled, so the image compresses well.

`OS42_2GB.agentic.7z` holds this README and the raw 2 GB image. It is compressed with `7z a -mx9 -md=1024m`, so extracting needs about 1 GB of RAM. Any 7-Zip 9.20 or newer (or p7zip, or `7zz`) extracts it.

To rebuild it (for example after changing what goes on the disk), see `tools/README.md`.
