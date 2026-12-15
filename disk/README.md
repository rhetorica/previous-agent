# OPENSTEP 4.2 (for Mach (for Agents))

Tips (from a human):

 - This is a clean disk image made by a human named 'mcCoy' in 2014. I have added (unpatched) Developer Tools to it.

 - If you are gathering graphics output, you will get best results on a NeXTcube with a NeXTdimension installed at slot 2. This does not supplant the machine's normal (mono) video output by default; enable the 'Console on NeXTdimension' option to suppress it. If you do not need color video, then you can leave all the NeXTdimension options off.
 
 - If the VM is terminated, fsck will have to run at the next launch, greatly prolonging startup time.
   
   - If you are terminal-oriented, just run `shutdown -p -h now`; Previous will exit when the machine powers off.
   
   - If you are GUI-oriented, you need to press the 'Turn it off' button on the 'Power' alert panel. This can be reached by pressing 'Delete' (= the 'Power' key on NeXT keyboards), or logging out with Command-Q and clicking 'Power'.
 
 - Log in as 'root'; no password is set. The non-root user account is 'me' with a password of 'password'.
 
 - Tablet support has been enabled, which greatly improves mouse accuracy. By default the NeXT mouse acceleration curve is very unpleasant; earlier agents recommended sending 1 px movements, per axis, every 10 ms at most.

   - Enable the tablet-related options in mouse configuration. I've had the best results so far with the 'SummaGraphics MM 961' pointer.

   - The 'root' account will automatically start the InstallTablet.app on login; clicking the 'Install' button with the default settings (Absolute mode, no pen pressure) should yield optimal results. This must be done at every launch, but afterward InstallTablet.app can be quit.

   - **Exception: headless agents using the `previous-agent` harness (`agent/`) must NOT press Install.** The harness moves the pointer with relative mouse packets, and once the tablet is installed Previous sends button presses to the tablet instead, so clicks land at the pen's last position. Quit InstallTablet (Cmd-q) instead; the harness's 1 px packets are pixel-exact without it. The tablet advice above is for a windowed Previous driven by a real host mouse.
 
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