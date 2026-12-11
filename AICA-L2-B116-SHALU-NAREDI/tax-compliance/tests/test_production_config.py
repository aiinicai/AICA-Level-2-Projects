from unittest.mock import Mock, patch

import pytest
from tax_core.config import Settings

from apps.api.email_service import send_email
from scripts import seed


def test_production_rejects_demo_configuration():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="production")


def test_production_accepts_explicit_secure_configuration():
    settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret="a-production-secret-with-at-least-thirty-two-characters",
        database_url="postgresql+asyncpg://app:secure@db.example/app?ssl=require",
        sync_database_url="postgresql://app:secure@db.example/app?sslmode=require",
        redis_url="rediss://cache.example:6379/0",
        cors_allowed_origins="https://app.example",
        s3_endpoint="https://objects.example",
        s3_access_key="production-access",
        s3_secret_key="production-secret",
    )

    assert settings.app_env == "production"


def test_email_is_disabled_without_explicit_opt_in():
    settings = Mock(allow_external_email=False, smtp_host="smtp.example")
    with patch("apps.api.email_service.get_settings", return_value=settings), patch(
        "apps.api.email_service.smtplib.SMTP"
    ) as smtp:
        assert send_email("user@example.com", "Subject", "Body") is False
    smtp.assert_not_called()


def test_demo_seed_is_blocked_in_production():
    settings = Mock(app_env="production")
    with (
        patch.object(seed, "get_settings", return_value=settings),
        patch.object(seed, "create_engine") as create_engine,
        pytest.raises(RuntimeError, match="disabled"),
    ):
        seed.main()
    create_engine.assert_not_called()
