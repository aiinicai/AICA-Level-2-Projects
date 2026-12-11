import base64
import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from jose import jwt
from pydantic import ValidationError
from tax_core.config import Settings

from apps.api.oidc import OIDCError, create_pkce_pair, validate_id_token
from apps.api.routers import auth as auth_router


def _b64url(value: int) -> str:
    byte_length = (value.bit_length() + 7) // 8
    encoded = base64.urlsafe_b64encode(value.to_bytes(byte_length, "big"))
    return encoded.rstrip(b"=").decode("ascii")


@pytest.fixture
def oidc_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_numbers = private_key.public_key().public_numbers()
    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": "test-key",
                "use": "sig",
                "alg": "RS256",
                "n": _b64url(public_numbers.n),
                "e": _b64url(public_numbers.e),
            }
        ]
    }
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return private_pem, jwks


@pytest.fixture
def oidc_settings():
    return Settings(
        _env_file=None,
        oidc_issuer_url="https://identity.example",
        oidc_client_id="tax-compliance",
        oidc_client_secret="test-secret",
    )


def _signed_id_token(private_pem, **claim_overrides):
    now = datetime.now(UTC)
    claims = {
        "iss": "https://identity.example",
        "sub": "provider-user-123",
        "aud": "tax-compliance",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp()),
        "nonce": "request-nonce",
        "email": "analyst@example.com",
        "email_verified": True,
    }
    claims.update(claim_overrides)
    return jwt.encode(claims, private_pem, algorithm="RS256", headers={"kid": "test-key"})


def test_validate_id_token_accepts_verified_matching_user_claims(oidc_keys, oidc_settings):
    private_pem, jwks = oidc_keys
    token = _signed_id_token(private_pem)

    claims = validate_id_token(token, jwks, "request-nonce", oidc_settings)

    assert claims["email"] == "analyst@example.com"


@pytest.mark.parametrize(
    ("nonce", "claim_overrides"),
    [
        ("wrong-nonce", {}),
        ("request-nonce", {"email_verified": False}),
        ("request-nonce", {"aud": "another-client"}),
    ],
)
def test_validate_id_token_rejects_mismatched_or_unverified_claims(
    oidc_keys,
    oidc_settings,
    nonce,
    claim_overrides,
):
    private_pem, jwks = oidc_keys
    token = _signed_id_token(private_pem, **claim_overrides)

    with pytest.raises(OIDCError):
        validate_id_token(token, jwks, nonce, oidc_settings)


def test_pkce_pair_uses_s256_challenge():
    verifier, challenge = create_pkce_pair()

    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert challenge == expected.rstrip(b"=").decode("ascii")
    assert 43 <= len(verifier) <= 128


def test_oidc_configuration_requires_all_provider_credentials():
    with pytest.raises(ValidationError, match="must all be configured"):
        Settings(_env_file=None, oidc_issuer_url="https://identity.example")


def test_production_oidc_requires_https_callback_urls():
    with pytest.raises(ValidationError, match="OIDC_REDIRECT_URI must use HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret="a-production-secret-with-at-least-thirty-two-characters",
            database_url="postgresql+asyncpg://app:secure@db.example/app?ssl=require",
            sync_database_url="postgresql://app:secure@db.example/app?sslmode=require",
            redis_url="rediss://cache.example:6379/0",
            s3_endpoint="https://objects.example",
            s3_access_key="production-access",
            s3_secret_key="production-secret",
            oidc_issuer_url="https://identity.example",
            oidc_client_id="tax-compliance",
            oidc_client_secret="production-secret",
        )


@pytest.mark.asyncio
async def test_oidc_callback_rejects_state_mismatch(monkeypatch, oidc_settings):
    monkeypatch.setattr(auth_router, "settings", oidc_settings)
    exchange = AsyncMock()
    monkeypatch.setattr(auth_router, "exchange_code_for_claims", exchange)
    app = FastAPI()
    app.include_router(auth_router.router, prefix="/api/v1")
    app.dependency_overrides[auth_router.get_db] = lambda: AsyncMock()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={
            "oidc_state": "cookie-state",
            "oidc_nonce": "request-nonce",
            "oidc_code_verifier": "verifier",
        },
    ) as client:
        response = await client.get(
            "/api/v1/auth/oidc/callback",
            params={"code": "authorization-code", "state": "not-the-cookie-state"},
        )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/login?error=sso_failed")
    exchange.assert_not_awaited()


@pytest.mark.asyncio
async def test_oidc_callback_issues_app_token_for_existing_active_user(monkeypatch, oidc_settings):
    user = SimpleNamespace(
        id=uuid4(),
        org_id=uuid4(),
        email="Analyst@example.com",
        role=SimpleNamespace(value="analyst"),
        is_active=True,
    )
    class FakeResult:
        def scalars(self):
            return self

        def all(self):
            return [user]

    class FakeDatabase:
        async def execute(self, statement):
            return FakeResult()

    db = FakeDatabase()
    monkeypatch.setattr(auth_router, "settings", oidc_settings)
    exchange = AsyncMock(return_value={"email": "analyst@example.com"})
    monkeypatch.setattr(auth_router, "exchange_code_for_claims", exchange)
    audit = AsyncMock()
    monkeypatch.setattr(auth_router, "log_audit", audit)
    token_factory = Mock(return_value="application-jwt")
    monkeypatch.setattr(auth_router, "create_access_token", token_factory)
    app = FastAPI()
    app.include_router(auth_router.router, prefix="/api/v1")
    app.dependency_overrides[auth_router.get_db] = lambda: db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={
            "oidc_state": "cookie-state",
            "oidc_nonce": "request-nonce",
            "oidc_code_verifier": "verifier",
        },
    ) as client:
        response = await client.get(
            "/api/v1/auth/oidc/callback",
            params={"code": "authorization-code", "state": "cookie-state"},
        )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/auth/callback#access_token=application-jwt")
    exchange.assert_awaited_once_with("authorization-code", "verifier", "request-nonce", oidc_settings)
    token_factory.assert_called_once_with(user.email, str(user.org_id), "analyst")
    audit.assert_awaited_once()
