"""Where the vault and working copies live: the Initial setup page wins, then the CA_* settings."""
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError

DEFAULT_INCOMING = "Incoming Notices"


def _setup():
    from .models import AppFolders

    try:
        return AppFolders.objects.filter(pk=1).first()
    except DatabaseError:
        return None


def vault_root():
    s = _setup()
    return Path(s.vault_path) if s and s.vault_path else Path(settings.CA_VAULT_ROOT)


def staging_root():
    s = _setup()
    return Path(s.staging_path) if s and s.staging_path else Path(settings.CA_STAGING_ROOT)


def default_incoming():
    return Path(settings.BASE_DIR) / DEFAULT_INCOMING
