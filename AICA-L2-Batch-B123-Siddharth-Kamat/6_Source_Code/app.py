"""
app.py - Sales Performance Studio.

  python app.py        opens the desktop app (works fully offline)
  python app.py --cli --data ../2_Excel_To_Load/ERP_Sales_Data_FY2026-27.xlsx --deck     no window, makes the files
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


LOG = os.path.join(HERE, "crash_log.txt")


def _problem_box(title, text):
    """Show a plain message even if Qt itself is the thing that failed."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)          # Windows only
    except Exception:
        print(f"\n{title}\n{text}")


def _install_safety_net():
    """If anything goes wrong, write it to crash_log.txt next to the app instead of freezing silently."""
    import faulthandler
    import traceback
    try:
        faulthandler.enable(open(LOG, "a"), all_threads=True)           # also catches hard crashes
    except Exception:
        pass

    def hook(kind, value, tb):
        text = "".join(traceback.format_exception(kind, value, tb))
        try:
            with open(LOG, "a") as f:
                f.write(text + "\n")
        except Exception:
            pass
        print(text)
        _problem_box("Sales Performance Studio hit a problem",
                     "The app hit an error. The details were saved to crash_log.txt in the app folder.\n\n" + str(value))
    sys.excepthook = hook


def _check():
    """python app.py --check : lists what is installed, so a problem can be found quickly."""
    print("Python", sys.version.split()[0], "| IDLE:", "idlelib" in sys.modules)
    for mod in ("pandas", "numpy", "openpyxl", "pptx", "PySide6"):
        try:
            m = __import__(mod)
            print(f"  ok   {mod} {getattr(m, '__version__', '')}")
        except Exception as e:
            print(f"  MISSING {mod}: {e}")


def _start_window_safely():
    """Open the window in a separate, low-priority process and watch it.
    If the window has not appeared after START_TIMEOUT seconds, stop it, so the laptop never stays stuck."""
    import subprocess
    import tempfile
    import time
    START_TIMEOUT = int(os.environ.get("STUDIO_START_TIMEOUT", "150"))
    ready = os.path.join(tempfile.gettempdir(), f"studio_ready_{os.getpid()}.flag")
    if os.path.exists(ready):
        os.remove(ready)
    flags = 0x00004000 if os.name == "nt" else 0                      # BELOW_NORMAL priority: Windows stays responsive
    cmd = [sys.executable, os.path.abspath(__file__), "--gui", "--ready-file", ready] + \
          [x for x in sys.argv[1:] if x not in ("--gui",)]
    child = subprocess.Popen(cmd, creationflags=flags)
    t0 = time.time()
    shown = False
    while child.poll() is None:
        time.sleep(0.5)
        if not shown and os.path.exists(ready):
            shown = True
        if not shown and time.time() - t0 > START_TIMEOUT:
            child.kill()
            _problem_box("Sales Performance Studio",
                         f"The window did not open within {START_TIMEOUT} seconds, so the app was stopped to keep your "
                         "laptop responsive.\n\nNext step: run  python doctor.py  in the 6_Source_Code folder. It finds which helper "
                         "is the problem and tells you what to do. You can still make the files without a window:\n"
                         "python app.py --cli --data ../2_Excel_To_Load/ERP_Sales_Data_FY2026-27.xlsx --deck")
            sys.exit(2)
    try:
        os.remove(ready)
    except OSError:
        pass
    sys.exit(child.returncode or 0)


def main():
    if "--check" in sys.argv:
        _check()
        return
    if "--gui" not in sys.argv and "--cli" not in sys.argv and not os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        print("Starting Sales Performance Studio... Please wait for the window (the very first start can take a minute).")
        _start_window_safely()
        return
    _install_safety_net()
    import cli
    args, _ = cli.parser().parse_known_args()
    if args.cli:
        if not args.data:
            cli.parser().error("--cli needs --data")
        cli.run(args)
        return
    try:
        import desktop_app
    except ImportError as e:
        print("The app needs a few helper libraries. Run  python doctor.py  to see which one is missing and how to fix it.\n"
              f"(details: {e})")
        sys.exit(1)
    ready = sys.argv[sys.argv.index("--ready-file") + 1] if "--ready-file" in sys.argv else None
    desktop_app.main(ready)


if __name__ == "__main__":
    main()
