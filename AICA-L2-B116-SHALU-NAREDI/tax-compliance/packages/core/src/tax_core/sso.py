"""Optional SSO placeholder — map external identity to local user (Phase 4)."""

from dataclasses import dataclass


@dataclass
class SsoIdentity:
    email: str
    full_name: str
    external_sub: str
    issuer: str


def parse_bearer_sso_claims(_authorization_header: str | None) -> SsoIdentity | None:
    """Integrate with OIDC provider in production; returns None when SSO disabled."""
    return None