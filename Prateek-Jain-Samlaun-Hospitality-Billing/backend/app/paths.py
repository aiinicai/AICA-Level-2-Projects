"""Resolve filesystem roots for dev vs frozen (PyInstaller) portable EXE."""
from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Writable install folder: next to the .exe, or the `backend` folder in dev."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    # backend/
    return Path(__file__).resolve().parents[1]


def project_root() -> Path:
    """Repo root in dev; same as app_root when frozen."""
    if is_frozen():
        return app_root()
    return Path(__file__).resolve().parents[2]


def bundle_root() -> Path:
    """Read-only bundled resources (_MEIPASS when frozen)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))  # type: ignore[arg-type]
    return Path(__file__).resolve().parents[1]  # backend/


def data_dir() -> Path:
    d = app_root() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def env_file() -> Path:
    # Prefer .env next to exe / project root
    for candidate in (app_root() / ".env", project_root() / ".env"):
        if candidate.is_file():
            return candidate
    return app_root() / ".env"


def web_dir() -> Path:
    """Built frontend (Vite dist)."""
    candidates = [
        app_root() / "web",
        bundle_root() / "web",
        project_root() / "frontend" / "dist",
    ]
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return app_root() / "web"


def templates_dir() -> Path:
    candidates = [
        bundle_root() / "app" / "templates",
        Path(__file__).resolve().parents[1] / "templates",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return Path(__file__).resolve().parents[1] / "templates"
