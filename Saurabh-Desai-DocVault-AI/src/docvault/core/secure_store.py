"""Protect the optional automatic-backup password with Windows DPAPI (current-user scope).

The password is never stored in plaintext; DPAPI ties the protected blob to the signed-in
Windows account. On non-Windows systems this feature is unavailable.
"""
from __future__ import annotations

import base64
import ctypes
import os

if os.name == "nt":
    from ctypes import wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def available() -> bool:
    return os.name == "nt"


def _to_blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def protect(secret: str) -> str:
    if not available():
        raise RuntimeError("Windows DPAPI is not available on this system")
    blob_in, _keep = _to_blob(secret.encode("utf-8"))
    blob_out = _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(blob_in), "DocVault AI", None, None, None, 0x1,
                                                  ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return base64.b64encode(ctypes.string_at(blob_out.pbData, blob_out.cbData)).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def unprotect(token: str) -> str:
    if not available():
        raise RuntimeError("Windows DPAPI is not available on this system")
    blob_in, _keep = _to_blob(base64.b64decode(token))
    blob_out = _BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0x1,
                                                    ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)
