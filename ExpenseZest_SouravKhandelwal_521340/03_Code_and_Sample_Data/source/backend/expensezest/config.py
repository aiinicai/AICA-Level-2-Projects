"""ExpenseZest configuration. Values come from environment variables or backend/.env."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
BASE_DIR = BACKEND_DIR  # kept for modules that reference it


def _load_env_file() -> None:
    env_path = BACKEND_DIR / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file()

DATA_DIR = Path(os.environ.get("EZ_DATA_DIR", PROJECT_DIR / "data"))
ATTACH_DIR = DATA_DIR / "attachments"
EXPORT_DIR = DATA_DIR / "exports"
MODEL_DIR = DATA_DIR / "models"
BRANDING_DIR = DATA_DIR / "branding"
for _d in (DATA_DIR, ATTACH_DIR, EXPORT_DIR, MODEL_DIR, BRANDING_DIR):
    _d.mkdir(parents=True, exist_ok=True)

FRONTEND_DIST = Path(os.environ.get("EZ_FRONTEND_DIST", PROJECT_DIR / "frontend" / "dist"))

DATABASE_URL = os.environ.get("EZ_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'expensezest.db').as_posix()}")


def _secret_key() -> str:
    if os.environ.get("EZ_SECRET_KEY"):
        return os.environ["EZ_SECRET_KEY"]
    key_file = DATA_DIR / "secret.key"
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


SECRET_KEY = _secret_key()
BASE_URL = os.environ.get("EZ_BASE_URL", "http://localhost:8000").rstrip("/")
COOKIE_SECURE = os.environ.get("EZ_COOKIE_SECURE", "0") == "1"
SESSION_MAX_AGE = int(os.environ.get("EZ_SESSION_HOURS", "8")) * 3600

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
LOCKOUT_ATTEMPTS = int(os.environ.get("EZ_LOCKOUT_ATTEMPTS", "5"))
LOCKOUT_MINUTES = int(os.environ.get("EZ_LOCKOUT_MINUTES", "15"))
MIN_PASSWORD_LENGTH = 10

# Microsoft Graph (optional) for email notifications
GRAPH_TENANT_ID = os.environ.get("EZ_GRAPH_TENANT_ID", "")
GRAPH_CLIENT_ID = os.environ.get("EZ_GRAPH_CLIENT_ID", "")
GRAPH_CLIENT_SECRET = os.environ.get("EZ_GRAPH_CLIENT_SECRET", "")
GRAPH_SENDER = os.environ.get("EZ_GRAPH_SENDER", "")


def graph_configured() -> bool:
    return all([GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET, GRAPH_SENDER])
