"""Read-only Gmail API service for MailMate AI (Phase 4).

Strictly uses the minimum scope:
    https://www.googleapis.com/auth/gmail.readonly

Never sends, modifies, deletes, archives, or marks messages as read.
Does not log email bodies or sensitive token contents.
"""

from __future__ import annotations

import base64
import html
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import config
from database.db import ensure_db, get_connection, now_iso

GMAIL_SCOPES: list[str] = ["https://www.googleapis.com/auth/gmail.readonly"]
DEFAULT_PAGE_SIZE = 20

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STYLE_SCRIPT_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


class GmailServiceError(RuntimeError):
    """Raised when Gmail authentication or API retrieval fails."""


@dataclass(frozen=True)
class GmailAuthStatus:
    """Current local OAuth configuration and token state."""

    credentials_present: bool
    token_present: bool
    authorized: bool
    email_address: str | None
    credentials_path: Path
    token_path: Path
    error: str | None = None


@dataclass(frozen=True)
class GmailMessage:
    """Parsed read-only Gmail message."""

    id: str
    thread_id: str
    sender: str
    recipients: str
    subject: str
    received: str
    received_iso: str | None
    snippet: str
    body: str
    labels: tuple[str, ...]
    is_unread: bool
    is_starred: bool
    is_important: bool


@dataclass(frozen=True)
class GmailPage:
    """A page of Gmail messages with optional pagination token."""

    messages: tuple[GmailMessage, ...]
    next_page_token: str | None
    result_size_estimate: int


# ---------------------------------------------------------------------------
# Path & OAuth helpers
# ---------------------------------------------------------------------------
def _resolve_path(env_var: str, default_rel: str) -> Path:
    raw = os.getenv(env_var, default_rel).strip()
    path = Path(raw).expanduser()
    return path if path.is_absolute() else config.BASE_DIR / path


def get_credentials_path() -> Path:
    """Return credentials.json path (prefers GMAIL_CREDENTIALS_PATH / secrets/credentials.json)."""
    primary = _resolve_path("GMAIL_CREDENTIALS_PATH", "secrets/credentials.json")
    if primary.exists():
        return primary
    fallback = config.BASE_DIR / "credentials.json"
    return fallback if fallback.exists() else primary


def get_token_path() -> Path:
    """Return token.json path."""
    return _resolve_path("GMAIL_TOKEN_PATH", "secrets/token.json")


def load_credentials(*, allow_refresh: bool = True) -> Credentials | None:
    """Load stored OAuth credentials from token.json without starting an interactive flow."""
    token_path = get_token_path()
    if not token_path.exists():
        return None
    try:
        creds = Credentials.from_authorized_user_file(str(token_path), GMAIL_SCOPES)
    except (ValueError, OSError):
        return None

    if creds and creds.expired and creds.refresh_token and allow_refresh:
        try:
            creds.refresh(Request())
            token_path.parent.mkdir(parents=True, exist_ok=True)
            token_path.write_text(creds.to_json(), encoding="utf-8")
        except RefreshError:
            return None
    return creds if creds and creds.valid else None


def get_auth_status(*, check_profile: bool = False) -> GmailAuthStatus:
    """Inspect Gmail OAuth readiness without prompting for interactive login."""
    cred_path = get_credentials_path()
    token_path = get_token_path()
    creds_present = cred_path.exists()
    token_present = token_path.exists()

    if not creds_present:
        return GmailAuthStatus(
            credentials_present=False,
            token_present=token_present,
            authorized=False,
            email_address=None,
            credentials_path=cred_path,
            token_path=token_path,
            error=f"Missing OAuth client file at {cred_path}.",
        )

    try:
        creds = load_credentials(allow_refresh=True)
    except Exception as exc:  # noqa: BLE001
        raise GmailServiceError(f"Gmail connection unavailable: {exc}") from exc
    if not creds:
        return GmailAuthStatus(
            credentials_present=True,
            token_present=token_present,
            authorized=False,
            email_address=None,
            credentials_path=cred_path,
            token_path=token_path,
            error="Not yet authorized. Click 'Connect Gmail (Read-Only)' in Settings.",
        )

    email_address: str | None = None
    if check_profile:
        try:
            service = build("gmail", "v1", credentials=creds, cache_discovery=False)
            profile = service.users().getProfile(userId="me").execute()
            email_address = profile.get("emailAddress")
        except Exception as exc:  # noqa: BLE001
            return GmailAuthStatus(
                credentials_present=True,
                token_present=True,
                authorized=False,
                email_address=None,
                credentials_path=cred_path,
                token_path=token_path,
                error=f"Could not verify Gmail profile: {exc}",
            )

    return GmailAuthStatus(
        credentials_present=True,
        token_present=True,
        authorized=True,
        email_address=email_address,
        credentials_path=cred_path,
        token_path=token_path,
        error=None,
    )


def authorize_gmail() -> GmailAuthStatus:
    """Run interactive OAuth 2.0 Desktop flow with read-only scope and save token.json."""
    cred_path = get_credentials_path()
    token_path = get_token_path()
    if not cred_path.exists():
        raise GmailServiceError(
            f"OAuth credentials file not found at '{cred_path}'. "
            "Download your Desktop OAuth client JSON from Google Cloud Console and place it there."
        )

    try:
        creds = load_credentials(allow_refresh=True)
    except Exception:  # noqa: BLE001 - fall back to interactive flow if refresh fails
        creds = None
    if not creds or not creds.valid:
        try:
            flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), GMAIL_SCOPES)
            creds = flow.run_local_server(port=0)
        except Exception as exc:  # noqa: BLE001
            raise GmailServiceError(f"Gmail OAuth authorization failed: {exc}") from exc
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return get_auth_status(check_profile=True)


def disconnect_gmail() -> bool:
    """Remove local token.json so Gmail access is disconnected."""
    token_path = get_token_path()
    if token_path.exists():
        token_path.unlink()
        return True
    return False


def _get_service(service: Any = None) -> Any:
    """Return an authorized Gmail API resource (or an injected mock for tests)."""
    if service is not None:
        return service
    try:
        creds = load_credentials(allow_refresh=True)
    except Exception as exc:  # noqa: BLE001
        raise GmailServiceError(f"Gmail connection unavailable: {exc}") from exc
    if not creds:
        raise GmailServiceError(
            "Gmail is not authorized. Please place credentials.json in secrets/ and authorize in Settings."
        )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


# ---------------------------------------------------------------------------
# MIME & message parsing
# ---------------------------------------------------------------------------
def _decode_base64url(data: str | None) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return ""


def _html_to_text(raw_html: str) -> str:
    cleaned = _STYLE_SCRIPT_RE.sub("", raw_html)
    cleaned = re.sub(r"<(br|p|div|li|tr)\b[^>]*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = _HTML_TAG_RE.sub("", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [line.strip() for line in cleaned.splitlines()]
    text = "\n".join(lines)
    return _MULTI_NEWLINE_RE.sub("\n\n", text).strip()


def extract_body(payload: dict[str, Any] | None) -> str:
    """Recursively extract readable text body from a Gmail MIME payload."""
    if not payload:
        return ""

    plain_parts: list[str] = []
    html_parts: list[str] = []

    def _walk(part: dict[str, Any]) -> None:
        mime = (part.get("mimeType") or "").lower()
        body_data = (part.get("body") or {}).get("data")
        if mime == "text/plain" and body_data:
            plain_parts.append(_decode_base64url(body_data))
        elif mime == "text/html" and body_data:
            html_parts.append(_html_to_text(_decode_base64url(body_data)))

        for child in part.get("parts") or []:
            _walk(child)

    _walk(payload)

    if plain_parts:
        return "\n\n".join(p.strip() for p in plain_parts if p.strip()).strip()
    if html_parts:
        return "\n\n".join(h.strip() for h in html_parts if h.strip()).strip()
    return ""


def _parse_headers(headers: list[dict[str, str]] | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for header in headers or []:
        name = (header.get("name") or "").lower()
        value = header.get("value") or ""
        if name and name not in result:
            result[name] = value
    return result


def _format_received(date_header: str | None, internal_ms: str | None) -> tuple[str, str | None]:
    dt: datetime | None = None
    if date_header:
        try:
            dt = parsedate_to_datetime(date_header)
        except (TypeError, ValueError):
            dt = None
    if dt is None and internal_ms:
        try:
            dt = datetime.fromtimestamp(int(internal_ms) / 1000.0)
        except (TypeError, ValueError):
            dt = None
    if dt is None:
        return (date_header or "Unknown date", None)
    return (dt.strftime("%d %b %Y, %I:%M %p"), dt.isoformat(timespec="seconds"))


def parse_gmail_message(raw: dict[str, Any]) -> GmailMessage:
    """Convert a raw Gmail API message resource into a GmailMessage."""
    payload = raw.get("payload") or {}
    headers = _parse_headers(payload.get("headers"))
    labels = tuple(raw.get("labelIds") or ())
    label_set = set(labels)
    received_str, received_iso = _format_received(headers.get("date"), raw.get("internalDate"))
    body = extract_body(payload) or html.unescape(raw.get("snippet") or "")

    return GmailMessage(
        id=str(raw.get("id", "")),
        thread_id=str(raw.get("threadId", "")),
        sender=headers.get("from", "(Unknown sender)"),
        recipients=headers.get("to", ""),
        subject=headers.get("subject", "(No subject)"),
        received=received_str,
        received_iso=received_iso,
        snippet=html.unescape(raw.get("snippet") or ""),
        body=body,
        labels=labels,
        is_unread="UNREAD" in label_set,
        is_starred="STARRED" in label_set,
        is_important="IMPORTANT" in label_set,
    )


# ---------------------------------------------------------------------------
# Search query builder & metadata cache
# ---------------------------------------------------------------------------
def build_search_query(
    *,
    sender: str = "",
    subject: str = "",
    keyword: str = "",
    after_date: date | None = None,
    before_date: date | None = None,
    unread_only: bool = False,
    starred_only: bool = False,
    important_only: bool = False,
) -> str:
    """Build a Gmail search query string from structured UI filters."""
    parts: list[str] = []
    if sender.strip():
        parts.append(f"from:({sender.strip()})")
    if subject.strip():
        parts.append(f"subject:({subject.strip()})")
    if keyword.strip():
        parts.append(keyword.strip())
    if after_date is not None:
        parts.append(f"after:{after_date.strftime('%Y/%m/%d')}")
    if before_date is not None:
        # Gmail 'before:' is exclusive, so add 1 day to make the UI end-date inclusive
        inclusive_end = before_date + timedelta(days=1)
        parts.append(f"before:{inclusive_end.strftime('%Y/%m/%d')}")
    if unread_only:
        parts.append("is:unread")
    if starred_only:
        parts.append("is:starred")
    if important_only:
        parts.append("is:important")
    return " ".join(parts)


def _cache_email_metadata(messages: tuple[GmailMessage, ...], db_path: str | Path | None = None) -> None:
    """Store non-body email metadata in SQLite email_metadata table."""
    if not messages:
        return
    try:
        ensure_db(db_path)
        ts = now_iso()
        with get_connection(db_path) as conn:
            for msg in messages:
                conn.execute(
                    """
                    INSERT INTO email_metadata (
                        gmail_message_id, gmail_thread_id, sender, recipients,
                        subject, snippet, received_at, labels, is_read, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(gmail_message_id) DO UPDATE SET
                        gmail_thread_id = excluded.gmail_thread_id,
                        sender = excluded.sender,
                        recipients = excluded.recipients,
                        subject = excluded.subject,
                        snippet = excluded.snippet,
                        received_at = excluded.received_at,
                        labels = excluded.labels,
                        is_read = excluded.is_read,
                        updated_at = excluded.updated_at
                    """,
                    (
                        msg.id,
                        msg.thread_id,
                        msg.sender,
                        msg.recipients,
                        msg.subject,
                        msg.snippet,
                        msg.received_iso,
                        ",".join(msg.labels),
                        0 if msg.is_unread else 1,
                        ts,
                        ts,
                    ),
                )
    except Exception:  # noqa: BLE001 - metadata cache must not block inbox viewing
        pass


# ---------------------------------------------------------------------------
# Read-only Inbox & Thread retrieval
# ---------------------------------------------------------------------------
def list_messages(
    *,
    max_results: int = DEFAULT_PAGE_SIZE,
    page_token: str | None = None,
    query: str = "",
    label_ids: list[str] | None = None,
    service: Any = None,
    db_path: str | Path | None = None,
) -> GmailPage:
    """Retrieve a page of emails (default 50) in read-only mode."""
    svc = _get_service(service)
    params: dict[str, Any] = {
        "userId": "me",
        "maxResults": max(1, min(int(max_results), 100)),
    }
    if page_token:
        params["pageToken"] = page_token
    if query and query.strip():
        params["q"] = query.strip()
    if label_ids is not None:
        params["labelIds"] = label_ids
    elif not (query and query.strip()):
        params["labelIds"] = ["INBOX"]

    try:
        listing = svc.users().messages().list(**params).execute()
        stubs = listing.get("messages") or []
        messages: list[GmailMessage] = []
        for stub in stubs:
            raw = svc.users().messages().get(userId="me", id=stub["id"], format="full").execute()
            messages.append(parse_gmail_message(raw))
    except HttpError as exc:
        raise GmailServiceError(f"Gmail API error ({exc.resp.status}): {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise GmailServiceError(f"Failed to retrieve Gmail messages: {exc}") from exc

    msg_tuple = tuple(messages)
    _cache_email_metadata(msg_tuple, db_path=db_path)

    return GmailPage(
        messages=msg_tuple,
        next_page_token=listing.get("nextPageToken"),
        result_size_estimate=int(listing.get("resultSizeEstimate", len(msg_tuple))),
    )


def get_thread(thread_id: str, *, service: Any = None) -> list[GmailMessage]:
    """Retrieve all messages in a conversation thread in read-only mode."""
    if not thread_id or not thread_id.strip():
        raise GmailServiceError("Thread ID is required.")
    svc = _get_service(service)
    try:
        thread = svc.users().threads().get(userId="me", id=thread_id, format="full").execute()
    except HttpError as exc:
        raise GmailServiceError(f"Gmail API thread error ({exc.resp.status}): {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        raise GmailServiceError(f"Failed to retrieve conversation thread: {exc}") from exc

    return [parse_gmail_message(raw) for raw in (thread.get("messages") or [])]
