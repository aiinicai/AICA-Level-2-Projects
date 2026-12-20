"""Composition root for the offline Downloads Organizer."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from storage.config import load_config
from ui.cli import run_cli


def configure_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        root.addHandler(handler)


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    cfg_path = base_dir / "config.json"
    cfg = load_config(cfg_path)
    configure_logging(cfg.resolved_log_path(base_dir))
    return run_cli(base_dir=base_dir)


if __name__ == "__main__":
    raise SystemExit(main())
