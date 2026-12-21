"""Encryption for stored secrets (Gmail App Passwords, AI API keys).

The key lives in a file OUTSIDE the database (CA_SECRETS_KEY_FILE; default
C:\\ProgramData\\CANotice\\secrets.key on Windows, var/secrets.key elsewhere).
It is created on first use. Back it up with the database: without it the stored
passwords cannot be read and must be typed again. Secrets are never logged or shown.
"""
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def key_path():
    p = getattr(settings, "CA_SECRETS_KEY_FILE", "") or ""
    if p:
        return Path(p)
    if os.name == "nt":
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "CANotice" / "secrets.key"
    return Path(settings.BASE_DIR) / "var" / "secrets.key"


def _fernet():
    path = key_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "xb") as fh:  # never overwrite an existing key
            fh.write(Fernet.generate_key())
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return Fernet(path.read_bytes().strip())


def encrypt(plain):
    if not plain:
        return ""
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token):
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError("A stored password cannot be read (the secrets key changed). Enter it again.") from None
