from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qs, urlparse

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Tax Compliance Platform"
    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    cors_allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    database_url: str = "postgresql+asyncpg://tax:tax@localhost:5432/tax_compliance"
    sync_database_url: str = "postgresql://tax:tax@localhost:5432/tax_compliance"

    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    oidc_issuer_url: str | None = None
    oidc_client_id: str | None = None
    oidc_client_secret: str | None = None
    oidc_redirect_uri: str = "http://localhost:8000/api/v1/auth/oidc/callback"
    oidc_frontend_url: str = "http://localhost:3000"

    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "tax-compliance"
    s3_region: str = "us-east-1"

    llm_api_base: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    allow_external_llm: bool = False

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "noreply@tax-compliance.local"
    allow_external_email: bool = False

    data_retention_days: int = 2555  # ~7 years

    @field_validator("oidc_issuer_url", "oidc_client_id", "oidc_client_secret", mode="before")
    @classmethod
    def normalize_empty_oidc_values(cls, value: str | None) -> str | None:
        return value or None

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.oidc_issuer_url and self.oidc_client_id and self.oidc_client_secret)

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_production_configuration(self) -> "Settings":
        errors: list[str] = []
        oidc_values = (self.oidc_issuer_url, self.oidc_client_id, self.oidc_client_secret)
        if any(oidc_values) and not all(oidc_values):
            errors.append("OIDC_ISSUER_URL, OIDC_CLIENT_ID, and OIDC_CLIENT_SECRET must all be configured")
        if all(oidc_values):
            for name, value in (
                ("OIDC_ISSUER_URL", self.oidc_issuer_url),
                ("OIDC_REDIRECT_URI", self.oidc_redirect_uri),
                ("OIDC_FRONTEND_URL", self.oidc_frontend_url),
            ):
                parsed = urlparse(value or "")
                if (
                    parsed.scheme not in {"https", "http"}
                    or not parsed.netloc
                    or parsed.query
                    or parsed.fragment
                    or parsed.username
                    or parsed.password
                ):
                    errors.append(f"{name} must be an absolute HTTP(S) URL")
                elif self.app_env == "production" and parsed.scheme != "https":
                    errors.append(f"{name} must use HTTPS in production")

        for origin in self.cors_origins:
            parsed = urlparse(origin)
            if (
                parsed.scheme not in {"https", "http"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                errors.append("CORS_ALLOWED_ORIGINS must contain only absolute origins")
                break
            if self.app_env == "production" and parsed.scheme != "https":
                errors.append("CORS_ALLOWED_ORIGINS must use HTTPS in production")
                break

        if self.app_env == "production":
            if len(self.jwt_secret) < 32 or self.jwt_secret in {
                "change-me-in-production",
                "dev-secret-change-in-production",
                "dev-compose-secret",
            }:
                errors.append("JWT_SECRET must be unique and at least 32 characters")
            if urlparse(self.s3_endpoint).scheme != "https":
                errors.append("S3_ENDPOINT must use HTTPS in production")
            if self.s3_access_key == "minioadmin" or self.s3_secret_key == "minioadmin":
                errors.append("Production S3 credentials must not use MinIO demo defaults")
            if "tax:tax@" in self.database_url or "tax:tax@" in self.sync_database_url:
                errors.append("Production database URLs must not use demo credentials")
            if "ssl" not in parse_qs(urlparse(self.database_url).query):
                errors.append("DATABASE_URL must enable TLS in production")
            if "sslmode" not in parse_qs(urlparse(self.sync_database_url).query):
                errors.append("SYNC_DATABASE_URL must enable TLS in production")
            if urlparse(self.redis_url).scheme != "rediss":
                errors.append("REDIS_URL must use TLS in production")
            if self.allow_external_llm and not (self.llm_api_base and self.llm_api_key):
                errors.append("External LLM is enabled but LLM_API_BASE or LLM_API_KEY is missing")
            if self.allow_external_email and not self.smtp_host:
                errors.append("External email is enabled but SMTP_HOST is missing")
        if errors:
            raise ValueError("; ".join(errors))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()