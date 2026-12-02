"""Phone (Web Push) delivery. Needs HTTPS (or localhost) and the pywebpush package; without them the app still
shows reminders inside the app while it is open."""
import base64
import json
import logging
import os

log = logging.getLogger("familytasks.push")
CONTACT = os.environ.get("VAPID_CONTACT", "mailto:admin@familytasks.example")

try:
    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush
    AVAILABLE = True
except Exception:          # package not installed
    AVAILABLE = False


def _get(conn, key):
    r = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else None


def _put(conn, key, value):
    conn.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def keys(conn):
    """(public key for the browser, private PEM). Created once and kept in the database."""
    if not AVAILABLE:
        return None, None
    priv, pub = _get(conn, "vapid_private_pem"), _get(conn, "vapid_public")
    if not priv or not pub:
        v = Vapid()
        v.generate_keys()
        priv = v.private_pem().decode()
        raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        pub = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
        _put(conn, "vapid_private_pem", priv)
        _put(conn, "vapid_public", pub)
    return pub, priv


def payload(n: dict) -> dict:
    actions = [{"action": "done", "title": "✔ Done"}, {"action": "snooze", "title": "⏰ Snooze 10 min"}] if n["kind"] in ("remind", "snooze") else []
    return {"title": n["title"], "body": n["body"], "tag": f"{n['kind']}-{n['task_id']}-{n['day']}",
            "actions": actions, "data": {"task_id": n["task_id"], "day": n["day"], "kind": n["kind"], "by": n["owner"], "id": n["id"]}}


def send(sub: dict, data: dict, private_pem: str) -> str:
    """Returns "ok", "gone" (subscription no longer valid) or "error"."""
    try:
        webpush(subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                data=json.dumps(data), vapid_private_key=Vapid.from_pem(private_pem.encode()),
                vapid_claims={"sub": CONTACT}, ttl=3600)
        return "ok"
    except WebPushException as e:
        code = getattr(e.response, "status_code", None)
        log.warning("push failed (%s): %s", code, e)
        return "gone" if code in (404, 410) else "error"
    except Exception as e:  # network trouble etc.
        log.warning("push failed: %s", e)
        return "error"


def deliver(conn, notifications: list[dict]) -> int:
    """Send each notification to the phones that asked for that member. Returns how many pushes went out."""
    if not AVAILABLE or not notifications:
        return 0
    _, priv = keys(conn)
    subs = [dict(r) for r in conn.execute("SELECT * FROM push_subs")]
    sent, dead = 0, set()
    for n in notifications:
        for s in subs:
            if s["endpoint"] in dead or n["member_id"] not in json.loads(s["member_ids"]):
                continue
            result = send(s, payload(n), priv)
            if result == "ok":
                sent += 1
            elif result == "gone":
                dead.add(s["endpoint"])
                conn.execute("DELETE FROM push_subs WHERE endpoint=?", (s["endpoint"],))
    return sent
