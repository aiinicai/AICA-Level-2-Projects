import json
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any, TYPE_CHECKING

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from app.core.config import get_settings

if TYPE_CHECKING:
    import gspread

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _credentials() -> Credentials:
    settings = get_settings()
    if settings.google_service_account_json_content.strip():
        info = json.loads(settings.google_service_account_json_content)
        return Credentials.from_service_account_info(info, scopes=SCOPES)
    path = settings.resolve_sa_path()
    if not path.is_file():
        raise FileNotFoundError(
            f"Service account JSON not found at {path}. "
            "Set GOOGLE_SERVICE_ACCOUNT_JSON or GOOGLE_SERVICE_ACCOUNT_JSON_CONTENT."
        )
    return Credentials.from_service_account_file(str(path), scopes=SCOPES)


@lru_cache
def get_gspread_client() -> Any:
    import gspread

    return gspread.authorize(_credentials())


def get_spreadsheet() -> Any:
    settings = get_settings()
    if not settings.spreadsheet_id:
        raise ValueError("SPREADSHEET_ID is not set in environment.")
    return get_gspread_client().open_by_key(settings.spreadsheet_id)


@lru_cache
def get_drive_service() -> Any:
    return build("drive", "v3", credentials=_credentials(), cache_discovery=False)


def reset_clients() -> None:
    get_gspread_client.cache_clear()
    get_drive_service.cache_clear()


def write_temp_sa_file_if_needed() -> Path | None:
    """If JSON content is provided via env, materialise a temp file for libraries that need a path."""
    settings = get_settings()
    if not settings.google_service_account_json_content.strip():
        return None
    fd, name = tempfile.mkstemp(suffix=".json")
    Path(name).write_text(settings.google_service_account_json_content, encoding="utf-8")
    return Path(name)
