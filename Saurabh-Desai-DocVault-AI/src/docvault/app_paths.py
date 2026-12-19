"""Runtime directory layout. State lives in the per-user Windows application data folder.

The installation/executable directory is never assumed to be writable.
Set the environment variable DOCVAULT_HOME to relocate all runtime state (used by tests).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


def default_root() -> Path:
    env = os.environ.get("DOCVAULT_HOME")
    if env:
        return Path(env).expanduser().resolve()
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "DocVaultAI"
    return Path.home() / ".docvault_ai"


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def database(self) -> Path:
        return self.data_dir / "docvault.db"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def models(self) -> Path:
        return self.root / "models"

    @property
    def config(self) -> Path:
        return self.root / "config"

    @property
    def temp(self) -> Path:
        return self.root / "temp"

    @property
    def reports(self) -> Path:
        return self.root / "reports"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def samples(self) -> Path:
        return self.root / "samples"

    def managed_dirs(self) -> list[Path]:
        return [self.root, self.data_dir, self.logs, self.models, self.config, self.temp,
                self.reports, self.backups, self.samples]

    def ensure(self) -> "AppPaths":
        for d in self.managed_dirs():
            d.mkdir(parents=True, exist_ok=True)
        return self

    @classmethod
    def default(cls) -> "AppPaths":
        return cls(default_root()).ensure()


def resource_path(*parts: str) -> Path:
    """Locate bundled read-only assets both from source and from a PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base, "docvault", *parts)
    return Path(__file__).resolve().parent.joinpath(*parts)
