"""
Start-up file used inside PDF Toolkit.app.

Puts the libraries that ship inside the app (PDF engine for Apple Silicon or
Intel, Excel writer, interface toolkit) in front of anything else installed
on the Mac, then opens the main window.
"""
import os
import platform
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(os.path.dirname(HERE), "lib")
sys.dont_write_bytecode = True
for folder in (os.path.join(LIB, "common"), os.path.join(LIB, platform.machine()), HERE):
    if os.path.isdir(folder):
        sys.path.insert(0, folder)

try:
    import pdf_toolkit_app
except Exception:
    details = traceback.format_exc()
    sys.stderr.write(details)
    if sys.platform == "darwin":
        import subprocess
        msg = ("PDF Toolkit could not start.\\n\\nDetails were saved to:\\n"
               "~/Library/Logs/PDF Toolkit.log")
        subprocess.run(["/usr/bin/osascript", "-e",
                        f'display dialog "{msg}" buttons {{"OK"}} default button 1 '
                        'with title "PDF Toolkit" with icon stop'], check=False)
    raise SystemExit(1)

pdf_toolkit_app.main()
