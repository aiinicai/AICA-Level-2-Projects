#!/usr/bin/env python3
"""MIS Automation Dashboard (desktop application) - START HERE.

Double-click START_DASHBOARD_Windows.bat  or run:   python app.py
A window opens: browse for the trial-balance Excel, press Generate, review the results in the
window and download each output (MIS pack, financial statements, PPT) to your Downloads folder.

Options:  --check (self-test and exit)   --skip-install   --demo (auto-run the built-in sample)
"""
import argparse
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main() -> int:
    ap = argparse.ArgumentParser(description="MIS Automation Dashboard")
    ap.add_argument("--skip-install", action="store_true")
    ap.add_argument("--demo", action="store_true", help="Run the built-in sample as soon as the window opens")
    ap.add_argument("--check", action="store_true", help="Self-check (libraries, sample run, window support) and exit")
    args = ap.parse_args()

    from mis_automation.bootstrap import ensure_packages  # stdlib only
    print(f"Python {sys.version.split()[0]}  |  folder: {HERE}")
    if not args.skip_install:
        ensure_packages()

    try:
        import tkinter  # noqa: F401
    except ImportError:
        print("\nThis Python installation has no 'Tk' window support (tkinter).\n"
              "Fix: run the Python installer again -> Modify -> tick 'tcl/tk and IDLE' -> Next -> Install.\n"
              "(Download Python from https://www.python.org/downloads/ if you no longer have the installer.)")
        return 1

    if args.check:
        import tempfile
        from mis_automation import sample_data, summary
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "tb.xlsx"
            sample_data.write_sample(src, 2026)
            res = summary.generate(src, Path(tmp) / "out", make_ppt=True)
            if not res["ok"]:
                print("SELF-CHECK FAILED:", res["message"])
                return 1
            print(f"SELF-CHECK OK - Tk {tkinter.TkVersion}; {len(res['files'])} output files created in {res['seconds']}s")
        return 0

    from mis_automation import gui
    print("Opening the dashboard window ... (you can minimise this console window)")
    return gui.run(demo=args.demo)


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if exc.code not in (0, None):
            print(f"\n{exc.code}")
    except Exception:  # keep the window open so the message can be read
        traceback.print_exc()
        code = 1
    if code:
        try:
            input("\nSomething went wrong - read the message above, then press Enter to close...")
        except (EOFError, OSError):
            pass
    sys.exit(code)
