"""Data retention policy helpers."""

from datetime import datetime, timedelta, timezone

from tax_core.config import get_settings


def retention_cutoff() -> datetime:
    settings = get_settings()
    return datetime.now(timezone.utc) - timedelta(days=settings.data_retention_days)


def document_eligible_for_purge(created_at: datetime) -> bool:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return created_at < retention_cutoff()