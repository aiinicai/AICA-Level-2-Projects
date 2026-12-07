from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.paths import app_root, env_file, project_root


def _env_files() -> tuple[str, ...]:
    files: list[str] = []
    for p in (env_file(), app_root() / ".env", project_root() / ".env", Path("../.env")):
        s = str(p)
        if s not in files:
            files.append(s)
    return tuple(files)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    spreadsheet_id: str = ""
    # local = JSON only | mirror = local primary + sync to Sheet | primary = Sheet is source of truth
    sheets_mode: str = "mirror"
    google_service_account_json: str = "./service-account.json"
    google_service_account_json_content: str = ""
    # Apps Script web app (preferred mirror path — no service account needed)
    gas_webapp_url: str = ""
    gas_sync_secret: str = ""
    # Password to open Google Sheet panel in the desktop app
    sheets_panel_password: str = "Prateek@1234"
    drive_folder_id: str = ""

    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    admin_username: str = "admin"
    admin_password: str = "admin123"

    cors_origins: str = (
        "http://localhost:5173,http://localhost:3000,http://localhost,"
        "http://127.0.0.1:8000,http://localhost:8000"
    )
    app_env: str = "development"
    cache_ttl_seconds: int = 60
    tz: str = "Asia/Kolkata"
    # 0.0.0.0 = reachable from phones on Wi‑Fi (Android app); use 127.0.0.1 for PC-only
    listen_host: str = "0.0.0.0"
    listen_port: int = 8000
    # Per-PC invoice series: A, B, C1… → SH/2026-27/A-0001 (not overwritten by Sheet sync)
    station_id: str = "A"

    # Public guest-facing bill links (WhatsApp). Empty = derive from request / localhost:5173
    public_base_url: str = ""
    # Days a public bill link stays valid
    public_bill_expire_days: int = 90

    # Supabase (web primary DB). When URL + secret/service key are set, web uses Postgres instead of Sheets.
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    # Newer dashboard keys (sb_secret_… / sb_publishable_…)
    supabase_secret_key: str = ""
    supabase_publishable_key: str = ""
    supabase_jwks_url: str = ""
    # local | supabase | auto — auto picks Supabase when URL+secret are present
    storage_backend: str = "auto"

    # SMTP for scheduled Excel reports (Gmail app password, etc.)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def supabase_api_key(self) -> str:
        """Server key for PostgREST (secret or legacy service_role)."""
        return (self.supabase_secret_key or self.supabase_service_role_key or "").strip()

    def supabase_configured(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_api_key())

    def use_supabase(self) -> bool:
        backend = (self.storage_backend or "auto").strip().lower()
        if backend == "local":
            return False
        if backend == "supabase":
            return self.supabase_configured()
        return self.supabase_configured()

    def resolve_sa_path(self) -> Path:
        p = Path(self.google_service_account_json)
        if not p.is_absolute():
            p = app_root() / p
        if p.is_file():
            return p
        for alt in (
            app_root() / "service-account.json",
            project_root() / "service-account.json",
        ):
            if alt.is_file():
                return alt
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
