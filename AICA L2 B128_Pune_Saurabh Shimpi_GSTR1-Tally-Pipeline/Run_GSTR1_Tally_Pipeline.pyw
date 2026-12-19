"""Single-click windowed Python launcher (no terminal window)."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "02_Source_Code"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from bootstrap import ensure_required_libraries

ensure_required_libraries()

from main_app import main

if __name__ == "__main__":
    raise SystemExit(main())
