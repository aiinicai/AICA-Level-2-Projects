"""
doctor.py - finds out why the app will not start, without ever freezing your laptop.
Uses only what comes with Python. Run:   python doctor.py

Each helper is tested in its own small process with a time limit. If one hangs, it is stopped and named.
"""
import subprocess
import sys

NEEDED = [("pandas", "pandas"), ("numpy", "numpy"), ("openpyxl", "openpyxl"), ("pptx", "python-pptx"),
          ("PySide6", "PySide6-Essentials")]
LIMIT = 90


def try_import(mod):
    try:
        r = subprocess.run([sys.executable, "-c", f"import {mod}; print(getattr({mod}, '__version__', ''))"],
                           capture_output=True, text=True, timeout=LIMIT)
        if r.returncode == 0:
            return "ok", r.stdout.strip()
        return "missing", (r.stderr.strip().splitlines() or ["?"])[-1]
    except subprocess.TimeoutExpired:
        return "hang", f"took more than {LIMIT} seconds"


def main():
    v = sys.version_info
    print(f"Python {v.major}.{v.minor}.{v.micro} at {sys.executable}\n")
    bad = []
    for mod, pipname in NEEDED:
        state, info = try_import(mod)
        print(f"  {state.upper():8} {mod:11} {info}")
        if state != "ok":
            bad.append(pipname)
    print()
    if not bad:
        print("Everything the app needs is installed and loads quickly. Start the app with:  python app.py")
        return
    print("Not ready. Missing or stuck:", ", ".join(bad), "\n")
    print("What to do, in this order:")
    print("  1. Install the missing helpers WITHOUT compiling anything (this cannot hang the laptop):")
    print(f'       "{sys.executable}" -m pip install --only-binary=:all: --timeout 30 ' + " ".join(bad))
    print("  2. If pip says 'No matching distribution found', the helper has no ready-made package for your")
    print(f"     Python {v.major}.{v.minor} yet. Install Python 3.13 (64-bit) from python.org next to this one, then run:")
    print("       py -3.13 -m pip install --only-binary=:all: -r requirements.txt")
    print("       py -3.13 app.py")
    print("  3. Run python doctor.py again.")


if __name__ == "__main__":
    main()
