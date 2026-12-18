"""Passwords, encryption key handling for the TDB Application Assistant.

- Passwords: PBKDF2-HMAC-SHA256 with a random salt per user.
- Case data: encrypted with Fernet (AES-128-CBC + HMAC-SHA256) using a random key.
- The key is kept in data.key, protected by Windows DPAPI (machine scope), so the
  database cannot be read if copied to another computer without the recovery key.
"""
import base64
import hashlib
import hmac
import os
import secrets
import sys

from cryptography.fernet import Fernet

PBKDF2_ITER = 240_000
KEY_FILE = "data.key"
RESTORE_FILE = "restore.key"


def hash_password(pw):
    salt = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, PBKDF2_ITER)
    return "pbkdf2_sha256$%d$%s$%s" % (PBKDF2_ITER, base64.b64encode(salt).decode(), base64.b64encode(h).decode())


def verify_password(pw, stored):
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), base64.b64decode(salt), int(it))
        return hmac.compare_digest(calc, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


def password_problem(pw, username=""):
    if len(pw) < 10:
        return "Password must be at least 10 characters."
    if not any(ch.isalpha() for ch in pw) or not any(ch.isdigit() for ch in pw):
        return "Password must contain both letters and digits."
    if username and username.lower() in pw.lower():
        return "Password must not contain the username."
    return None


def derive_key(password, salt):
    """Fernet key from a password (used for case packages sent between client and CA)."""
    raw = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITER, dklen=32)
    return base64.urlsafe_b64encode(raw)


def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    flags = 0x1 | 0x4  # CRYPTPROTECT_UI_FORBIDDEN | CRYPTPROTECT_LOCAL_MACHINE
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(blob_in), None, None, None, None, flags, ctypes.byref(blob_out)):
        raise OSError("Windows could not %s the encryption key." % ("protect" if protect else "unlock"))
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def protect(raw):
    if sys.platform == "win32":
        return b"DPAPI1:" + _dpapi(raw, True)
    return b"PLAIN1:" + raw   # test mode on non-Windows systems only


def unprotect(blob):
    if blob.startswith(b"DPAPI1:"):
        return _dpapi(blob[7:], False)
    if blob.startswith(b"PLAIN1:"):
        return blob[7:]
    raise ValueError("Unrecognised key file.")


def key_protection():
    return "Windows DPAPI (this computer)" if sys.platform == "win32" else "not protected (test mode, non-Windows)"


def load_or_create_key(folder):
    path = os.path.join(folder, KEY_FILE)
    if os.path.exists(path):
        with open(path, "rb") as f:
            return unprotect(f.read())
    restore = os.path.join(folder, RESTORE_FILE)
    if os.path.exists(restore):
        with open(restore, "rb") as f:
            key = f.read().strip()
    else:
        key = Fernet.generate_key()
    Fernet(key)  # validates format
    with open(path, "wb") as f:
        f.write(protect(key))
    return key
