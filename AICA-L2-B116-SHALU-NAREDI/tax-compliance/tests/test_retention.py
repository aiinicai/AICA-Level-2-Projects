from datetime import datetime, timedelta, timezone

from tax_core.retention import document_eligible_for_purge, retention_cutoff


def test_retention_cutoff_in_past():
    assert retention_cutoff() < datetime.now(timezone.utc)


def test_document_purge_old():
    old = datetime.now(timezone.utc) - timedelta(days=8000)
    assert document_eligible_for_purge(old) is True