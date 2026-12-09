"""Runtime network guard.

MedCompare never talks to a network. ``install()`` replaces the socket entry points
that start an outbound connection (connect, connect_ex, create_connection, sendto,
DNS lookups) with functions that raise :class:`NetworkBlockedError`.
Loopback is blocked too: nothing in the app needs it.
"""
from __future__ import annotations

import socket

_ACTIVE = False
_ORIGINALS: dict[str, object] = {}


class NetworkBlockedError(OSError):
    """Raised for any attempt to open an outbound connection."""


def _blocked(*_a, **_k):
    raise NetworkBlockedError("MedCompare runs offline: network access is disabled.")


def install() -> None:
    global _ACTIVE
    if _ACTIVE:
        return
    s = socket.socket
    for name in ("connect", "connect_ex", "sendto"):
        _ORIGINALS[f"socket.{name}"] = getattr(s, name)
        setattr(s, name, _blocked)
    for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
        _ORIGINALS[name] = getattr(socket, name)
        setattr(socket, name, _blocked)
    _ACTIVE = True


def uninstall() -> None:
    """Only for tests that need to restore the process; never called by the app."""
    global _ACTIVE
    if not _ACTIVE:
        return
    for key, fn in _ORIGINALS.items():
        if key.startswith("socket."):
            setattr(socket.socket, key.split(".", 1)[1], fn)
        else:
            setattr(socket, key, fn)
    _ORIGINALS.clear()
    _ACTIVE = False


def is_active() -> bool:
    """True when the guard is installed AND really blocks a connection attempt."""
    if not _ACTIVE:
        return False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(0.2)
            s.connect(("127.0.0.1", 9))
        finally:
            s.close()
    except NetworkBlockedError:
        return True
    except OSError:
        return False
    return False
