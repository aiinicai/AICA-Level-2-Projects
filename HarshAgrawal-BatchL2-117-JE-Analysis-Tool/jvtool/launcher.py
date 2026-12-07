"""Opens the tool in its own application window (no address bar or tabs) using
Microsoft Edge or Google Chrome "app mode". Falls back to the default browser."""

import os
import shutil
import subprocess
import sys
import webbrowser


def _candidates():
    pf = [os.environ.get(k) for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    for base in filter(None, pf):
        yield os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        yield os.path.join(base, "Google", "Chrome", "Application", "chrome.exe")
    for name in ("msedge", "google-chrome", "chrome", "chromium"):
        p = shutil.which(name)
        if p:
            yield p


def open_app_window(url, width=1400, height=900):
    for exe in _candidates():
        if os.path.isfile(exe):
            try:
                flags = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
                subprocess.Popen([exe, f"--app={url}", f"--window-size={width},{height}"],
                                 creationflags=flags, close_fds=True)
                return True
            except OSError:
                continue
    webbrowser.open(url)
    return False
