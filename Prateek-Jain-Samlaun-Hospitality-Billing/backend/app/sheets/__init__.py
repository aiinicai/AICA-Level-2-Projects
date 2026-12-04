"""Sheets package — import submodules directly to avoid eager gspread load failures."""

__all__ = ["get_spreadsheet", "get_drive_service", "SheetsRepository", "get_repo"]


def __getattr__(name: str):
    if name in ("get_spreadsheet", "get_drive_service"):
        from app.sheets import client as _client

        return getattr(_client, name)
    if name == "SheetsRepository":
        from app.sheets.repository import SheetsRepository

        return SheetsRepository
    if name == "get_repo":
        from app.sheets.repository import get_repo

        return get_repo
    raise AttributeError(name)
