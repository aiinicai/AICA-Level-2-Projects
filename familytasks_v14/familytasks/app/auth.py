"""Optional PIN per family member.

No PIN set anywhere  -> the app is open (as in the testing week).
A member has a PIN    -> their tab (tasks, marks, reminders, reports) needs their PIN or a parent's PIN.
A parent has a PIN    -> family edits, settings, import, backup need a parent PIN.
A PIN login gives a token (kept on that phone for 30 days) that the app sends in the X-Tokens header.
"""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta

from fastapi import HTTPException, Request

TOKEN_DAYS = 30
FAIL_LIMIT, LOCK_SECONDS = 5, 60
_fails: dict[int, tuple[int, float]] = {}          # member_id -> (wrong tries, locked until)


def valid_format(pin: str) -> bool:
    return isinstance(pin, str) and pin.isdigit() and 4 <= len(pin) <= 6 and pin.isascii()


def _hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 100_000).hex()


def set_pin(c, member_id: int, pin: str | None):
    if pin is None:
        c.execute("DELETE FROM pins WHERE member_id=?", (member_id,))
        c.execute("DELETE FROM sessions WHERE member_id=?", (member_id,))
        return
    salt = secrets.token_hex(16)
    c.execute("INSERT INTO pins(member_id,salt,hash,updated_at) VALUES (?,?,?,?) ON CONFLICT(member_id) DO UPDATE SET "
              "salt=excluded.salt, hash=excluded.hash, updated_at=excluded.updated_at",
              (member_id, salt, _hash(pin, salt), datetime.now().isoformat(timespec="seconds")))
    c.execute("DELETE FROM sessions WHERE member_id=?", (member_id,))     # a new PIN signs the old phones out


def check_pin(c, member_id: int, pin: str) -> bool:
    row = c.execute("SELECT salt, hash FROM pins WHERE member_id=?", (member_id,)).fetchone()
    return bool(row) and hmac.compare_digest(row["hash"], _hash(pin, row["salt"]))


def login(c, member_id: int, pin: str) -> str:
    tries, until = _fails.get(member_id, (0, 0.0))
    if until > time.time():
        raise HTTPException(429, f"Too many wrong tries. Wait {int(until - time.time()) + 1} seconds.")
    if not check_pin(c, member_id, pin):
        tries += 1
        _fails[member_id] = (0, time.time() + LOCK_SECONDS) if tries >= FAIL_LIMIT else (tries, 0.0)
        raise HTTPException(401, "Wrong PIN")
    _fails.pop(member_id, None)
    token = secrets.token_urlsafe(24)
    c.execute("INSERT INTO sessions(token,member_id,expires_at) VALUES (?,?,?)",
              (token, member_id, (datetime.now() + timedelta(days=TOKEN_DAYS)).isoformat(timespec="seconds")))
    return token


def logout(c, tokens: list[str]):
    for t in tokens:
        c.execute("DELETE FROM sessions WHERE token=?", (t,))


def tokens_of(request: Request) -> list[str]:
    return [t.strip() for t in request.headers.get("x-tokens", "").split(",") if t.strip()][:12]


def principals(c, request: Request) -> set[int]:
    toks = tokens_of(request)
    if not toks:
        return set()
    c.execute("DELETE FROM sessions WHERE expires_at < ?", (datetime.now().isoformat(timespec="seconds"),))
    rows = c.execute(f"SELECT member_id FROM sessions WHERE token IN ({','.join('?' * len(toks))})", toks).fetchall()
    return {r["member_id"] for r in rows}


def pin_ids(c) -> set[int]:
    return {r["member_id"] for r in c.execute("SELECT member_id FROM pins")}


def parent_ids(c) -> set[int]:
    return {r["id"] for r in c.execute("SELECT id, role FROM members") if any(w in (r["role"] or "").lower() for w in ("father", "mother"))}


def status(c, request: Request) -> dict:
    pins, who = pin_ids(c), principals(c, request)
    parent_pins = pins & parent_ids(c)
    return {"pin_mode": bool(pins), "has_pin": sorted(pins), "unlocked": sorted(who),
            "admin": (not parent_pins) or bool(who & parent_pins), "parent_pin_set": bool(parent_pins),
            "parent_authed": bool(who & parent_pins)}


def _deny(kind: str, msg: str):
    raise HTTPException(403, msg, headers={"X-Locked": kind})


def is_admin(c, request: Request) -> bool:
    parent_pins = pin_ids(c) & parent_ids(c)
    return (not parent_pins) or bool(principals(c, request) & parent_pins)


def require_admin(c, request: Request):
    if not is_admin(c, request):
        _deny("admin", "🔒 Parents only. Enter a parent PIN.")


def is_parent_authed(c, request: Request) -> bool:
    return bool(principals(c, request) & (pin_ids(c) & parent_ids(c)))


def can_member(c, request: Request, member_id: int) -> bool:
    pins = pin_ids(c)
    return member_id not in pins or member_id in principals(c, request) or is_parent_authed(c, request)


def require_member(c, request: Request, member_id: int):
    if not can_member(c, request, member_id):
        _deny(f"member:{member_id}", "🔒 This tab is locked. Enter the PIN.")


def any_ok(c, request: Request) -> bool:
    return not pin_ids(c) or bool(principals(c, request))


def require_any(c, request: Request):
    if not any_ok(c, request):
        _deny("any", "🔒 Enter a PIN first.")


def allowed_members(c, request: Request) -> set[int]:
    return {r["id"] for r in c.execute("SELECT id FROM members") if can_member(c, request, r["id"])}


def require_task(c, request: Request, task_id: int) -> int:
    row = c.execute("SELECT member_id FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Task not found")
    require_member(c, request, row["member_id"])
    return row["member_id"]
