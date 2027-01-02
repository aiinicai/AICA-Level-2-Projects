"""Password, recovery key and encryption of Aadhaar, PAN and bank details."""
import base64
import hashlib
import json
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken

ROUNDS = 400_000
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # no I, O, 0, 1


class WrongPassword(Exception):
    pass


def _key(text, salt):
    raw = hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"), salt, ROUNDS)
    return base64.urlsafe_b64encode(raw)


def _clean_recovery(text):
    return "".join(ch for ch in text.upper() if ch in LETTERS)


def _wrap(master, text):
    salt = os.urandom(16)
    return {"salt": salt.hex(), "box": Fernet(_key(text, salt)).encrypt(master).decode()}


def _unwrap(slot, text):
    try:
        return Fernet(_key(text, bytes.fromhex(slot["salt"]))).decrypt(slot["box"].encode())
    except InvalidToken:
        raise WrongPassword("The password or recovery key is not correct.")


def create(password):
    """First setup. Returns (data to store, master key, recovery key to show once)."""
    master = Fernet.generate_key()
    recovery = "".join(secrets.choice(LETTERS) for _ in range(20))
    shown = "-".join(recovery[i:i + 5] for i in range(0, 20, 5))
    return ({"password": _wrap(master, password), "recovery": _wrap(master, recovery)},
            master, shown)


def open_with_password(stored, password):
    return _unwrap(stored["password"], password)


def open_with_recovery(stored, recovery):
    return _unwrap(stored["recovery"], _clean_recovery(recovery))


def change_password(stored, master, new_password):
    return {**stored, "password": _wrap(master, new_password)}


def lock_away(master, details):
    return Fernet(master).encrypt(json.dumps(details).encode()).decode()


def bring_back(master, text):
    return json.loads(Fernet(master).decrypt(text.encode())) if text else {}


def masked(text):
    text = text or ""
    return text if len(text) <= 4 else "•" * (len(text) - 4) + text[-4:]
