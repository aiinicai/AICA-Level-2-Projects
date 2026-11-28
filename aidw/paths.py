"""Where the application keeps its files.

On Windows everything lives under C:\\ProgramData\\AIDigitalWorkforce.
Set the environment variable AIDW_HOME to use another folder (used by tests
and for development on non-Windows machines).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "AIDigitalWorkforce"


def default_home() -> Path:
    env = os.environ.get("AIDW_HOME")
    if env:
        return Path(env).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
        return Path(base) / APP_DIR_NAME
    return Path.home() / ".aidw"


class Paths:
    """All application folders/files derived from one root folder."""

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root) if root is not None else default_home()

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.json"

    @property
    def install_info(self) -> Path:
        return self.config_dir / "install_info.json"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def db_file(self) -> Path:
        return self.data_dir / "aidw.db"

    @property
    def screenshots_dir(self) -> Path:
        return self.root / "screenshots"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def workflows_dir(self) -> Path:
        return self.root / "workflows"

    def ensure_dirs(self) -> None:
        for d in (self.config_dir, self.data_dir, self.screenshots_dir,
                  self.logs_dir, self.reports_dir, self.workflows_dir):
            d.mkdir(parents=True, exist_ok=True)
