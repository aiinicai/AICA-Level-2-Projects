import base64
import hashlib
import secrets
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from jose import JWTError, jwt
from tax_core.config import Settings


class OIDCError(Exception):
    pass


def create_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge.rstrip(b"=").decode("ascii")


async def _get_json(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    try:
        response = await client.get(url)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OIDCError("The identity provider could not be reached") from exc
    if not isinstance(data, dict):
        raise OIDCError("The identity provider returned invalid metadata")
    return data


async def _discover(client: httpx.AsyncClient, settings: Settings) -> dict[str, Any]:
    issuer = settings.oidc_issuer_url
    if not issuer:
        raise OIDCError("OIDC is not configured")
    metadata = await _get_json(
        client,
        f"{issuer.rstrip('/')}/.well-known/openid-configuration",
    )
    if metadata.get("issuer") != issuer:
        raise OIDCError("The identity provider issuer did not match configuration")
    return metadata


def _endpoint(metadata: dict[str, Any], name: str, settings: Settings) -> str:
    value = metadata.get(name)
    if not isinstance(value, str):
        raise OIDCError("The identity provider metadata is incomplete")
    parsed = urlparse(value)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise OIDCError("The identity provider returned an invalid endpoint")
    if settings.app_env == "production" and parsed.scheme != "https":
        raise OIDCError("Identity provider endpoints must use HTTPS")
    return value


async def get_authorization_url(
    settings: Settings,
    state: str,
    nonce: str,
    code_challenge: str,
) -> str:
    async with httpx.AsyncClient(timeout=10) as client:
        metadata = await _discover(client, settings)
    endpoint = _endpoint(metadata, "authorization_endpoint", settings)
    params = urlencode(
        {
            "client_id": settings.oidc_client_id or "",
            "redirect_uri": settings.oidc_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{endpoint}{'&' if '?' in endpoint else '?'}{params}"


def validate_id_token(
    encoded_token: str,
    jwks: dict[str, Any],
    nonce: str,
    settings: Settings,
) -> dict[str, Any]:
    try:
        header = jwt.get_unverified_header(encoded_token)
    except JWTError as exc:
        raise OIDCError("The identity provider returned an invalid ID token") from exc

    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
        raise OIDCError("The identity provider used an unsupported signing key")
    keys = jwks.get("keys")
    if not isinstance(keys, list):
        raise OIDCError("The identity provider returned invalid signing keys")
    key = next(
        (
            candidate
            for candidate in keys
            if isinstance(candidate, dict)
            and candidate.get("kid") == header["kid"]
            and candidate.get("kty") == "RSA"
            and candidate.get("use", "sig") == "sig"
            and candidate.get("alg") in (None, "RS256")
        ),
        None,
    )
    if key is None:
        raise OIDCError("The identity provider signing key was not found")

    try:
        claims = jwt.decode(
            encoded_token,
            key,
            algorithms=["RS256"],
            audience=settings.oidc_client_id,
            issuer=settings.oidc_issuer_url,
            options={"require_exp": True, "require_iat": True, "require_sub": True},
        )
    except JWTError as exc:
        raise OIDCError("The identity provider returned an invalid ID token") from exc

    audience = claims.get("aud")
    if claims.get("nonce") != nonce:
        raise OIDCError("The ID token nonce did not match")
    if claims.get("azp") not in (None, settings.oidc_client_id):
        raise OIDCError("The ID token was issued to a different client")
    if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != settings.oidc_client_id:
        raise OIDCError("The ID token authorized-party claim did not match")
    if claims.get("email_verified") is not True:
        raise OIDCError("The identity provider did not verify the email address")
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise OIDCError("The identity provider did not provide a subject")
    if not isinstance(claims.get("email"), str) or not claims["email"].strip():
        raise OIDCError("The identity provider did not provide an email address")
    return claims


async def exchange_code_for_claims(
    code: str,
    code_verifier: str,
    nonce: str,
    settings: Settings,
) -> dict[str, Any]:
    if not settings.oidc_client_id or not settings.oidc_client_secret:
        raise OIDCError("OIDC is not configured")

    async with httpx.AsyncClient(timeout=10) as client:
        metadata = await _discover(client, settings)
        token_endpoint = _endpoint(metadata, "token_endpoint", settings)
        jwks_uri = _endpoint(metadata, "jwks_uri", settings)
        try:
            response = await client.post(
                token_endpoint,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.oidc_redirect_uri,
                    "code_verifier": code_verifier,
                },
                auth=(settings.oidc_client_id, settings.oidc_client_secret),
            )
            response.raise_for_status()
            token_data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OIDCError("The authorization code could not be exchanged") from exc
        if not isinstance(token_data, dict) or not isinstance(token_data.get("id_token"), str):
            raise OIDCError("The identity provider did not return an ID token")
        jwks = await _get_json(client, jwks_uri)

    return validate_id_token(token_data["id_token"], jwks, nonce, settings)
