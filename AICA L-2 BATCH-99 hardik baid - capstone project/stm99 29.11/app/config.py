"""Application configuration, paths, and logging setup."""
import logging
import os
from pathlib import Path

APP_TITLE = "GENIUS FINANCIAL STATEMENT PREPARATION UTILITY"
APP_SHORT_NAME = "Genius FS Utility"
APP_VERSION = "1.0.0"

# Base workspace directory inside user's local data or project directory
DEFAULT_DATA_ROOT = Path(os.environ.get("GENIUS_FS_DATA_DIR", Path.cwd() / "Genius_FS_Data"))


def get_data_paths(base_dir: Path | None = None) -> dict[str, Path]:
    root = Path(base_dir) if base_dir else DEFAULT_DATA_ROOT
    paths = {
        "root": root,
        "database_dir": root / "Database",
        "db_file": root / "Database" / "genius_fs.db",
        "clients_dir": root / "Clients",
        "backups_dir": root / "Backups",
        "logs_dir": root / "Logs",
        "templates_dir": root / "Templates",
    }
    for key, p in paths.items():
        if key != "db_file":
            p.mkdir(parents=True, exist_ok=True)
    return paths


def setup_logging(logs_dir: Path) -> logging.Logger:
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "genius_fs.log"
    logger = logging.getLogger("genius_fs")
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(formatter)
        logger.addHandler(fh)
        ch = logging.StreamHandler()
        ch.setFormatter(formatter)
        logger.addHandler(ch)
    return logger
