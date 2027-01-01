"""Direct desktop GUI entrypoint for the offline Smart File Organizer."""

from __future__ import annotations

from pathlib import Path

from main import configure_logging
from storage.config import load_config
from ui.gui import launch_gui


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    cfg_path = base_dir / "config.json"
    cfg = load_config(cfg_path)
    configure_logging(cfg.resolved_log_path(base_dir))
    return launch_gui(base_dir=base_dir, config_path=cfg_path)


if __name__ == "__main__":
    raise SystemExit(main())
