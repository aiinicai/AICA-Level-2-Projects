"""Direct launcher for the modern offline HTML Web Dashboard (no .bat file required).

PyInstaller-safe: when bundled as a standalone .exe, stores config.json and
data/ right beside the .exe so it is 100% portable on a USB drive.
"""

from __future__ import annotations

import sys
from pathlib import Path

from main import configure_logging
from storage.config import load_config
from ui.web_server import start_web_server


def _app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def main() -> int:
    base_dir = _app_base_dir()
    cfg_path = base_dir / "config.json"
    cfg = load_config(cfg_path)
    configure_logging(cfg.resolved_log_path(base_dir))
    return start_web_server(base_dir=base_dir, config_path=cfg_path, open_browser=True)


if __name__ == "__main__":
    raise SystemExit(main())
