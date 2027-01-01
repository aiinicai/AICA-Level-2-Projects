#!/usr/bin/env python3
"""One-command setup: detect OS and Python, create .venv, upgrade pip, install pinned requirements.

    python setup.py                    # create .venv and install
    python setup.py --dev              # also install pytest
    python setup.py --connectors-hint  # print the exact OS command for the optional ODBC extra (never run)
Never installs globally and never touches system packages.
"""
from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MIN_PY = (3, 11)


def fail(msg: str) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def run(cmd: list[str]) -> None:
    print("  $", " ".join(cmd))
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        fail(f"command failed ({r.returncode}): {' '.join(cmd)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true", help="also install test dependencies")
    ap.add_argument("--connectors-hint", action="store_true", help="print OS-level ODBC install command and exit")
    args = ap.parse_args()

    system = platform.system()
    if args.connectors_hint:
        sys.path.insert(0, str(ROOT))
        from src.bootstrap import connectors_hint
        print(connectors_hint(system))
        print("\nThen:  pip install -e .[connectors]")
        return
    print(f"OS: {system} {platform.release()}   Python: {platform.python_version()}")
    if sys.version_info < MIN_PY:
        fail(f"Python {MIN_PY[0]}.{MIN_PY[1]}+ is required (found {platform.python_version()}). Install a newer Python and re-run.")
    if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        print("Already inside a virtual environment; installing into it.")
        py = Path(sys.executable)
    else:
        venv = ROOT / ".venv"
        if not venv.exists():
            print("Creating virtual environment .venv")
            run([sys.executable, "-m", "venv", str(venv)])
        py = venv / ("Scripts/python.exe" if system == "Windows" else "bin/python")
    print("Upgrading pip and installing pinned requirements")
    run([str(py), "-m", "pip", "install", "--upgrade", "pip"])
    run([str(py), "-m", "pip", "install", "-r", str(ROOT / ("requirements-dev.txt" if args.dev else "requirements.txt"))])
    act = r".venv\Scripts\activate" if system == "Windows" else "source .venv/bin/activate"
    print("\nSetup complete. Start the app with:\n"
          f"  {act}\n  python app.py\n"
          "On first run the app checks optional components (kaleido/Chromium, fonts) and logs every download to .cache/bootstrap.log.")


if __name__ == "__main__":
    main()
