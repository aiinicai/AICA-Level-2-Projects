"""Automatic daily WhatsApp message (WhatsApp Business Cloud API) to the parents at a set time, default 05:00.

Needs a free Meta WhatsApp Business account, a phone number id, an access token and one approved
message template whose body contains a single variable {{1}}. See WHATSAPP_AUTO.md.
Without those, the app falls back to the daily "send task lists" prompt (one tap per person)."""
import json
import os
import urllib.error
import urllib.request
from datetime import date, datetime, time, timedelta

DEFAULTS = {
    "wa_auto_enabled": False,
    "wa_auto_time": "05:00",
    "wa_phone_id": "",
    "wa_token": "",                  # secret: never returned by the API
    "wa_template": "daily_tasks",
    "wa_lang": "en",                 # language code the template was approved in (en, hi, ...)
    "wa_recipient_ids": None,        # None = automatic: everyone whose role is Father or Mother
    "wa_state": {"day": "", "sent": [], "errors": {}, "tries": {}, "next_try": ""},
}
WINDOW_H = 3            # still sent up to 3 hours late (e.g. the PC was off at 05:00)
RETRY_MIN = 5
MAX_TRIES = 6
API = "https://graph.facebook.com/v21.0/{pid}/messages"
SESSIONS = ("morning", "afternoon", "evening")
SESS_LABEL = {"en": {"morning": "Morning", "afternoon": "Afternoon", "evening": "Evening"},
              "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"}}


def _hm(text):
    try:
        h, m = (int(x) for x in str(text).split(":")[:2])
        return time(h, m)
    except (ValueError, TypeError):
        return None


def get(conn) -> dict:
    out = json.loads(json.dumps(DEFAULTS))
    for r in conn.execute("SELECT key, value FROM settings WHERE key LIKE 'wa_%'"):
        if r["key"] in DEFAULTS:
            out[r["key"]] = json.loads(r["value"])
    out["wa_token"] = os.environ.get("WHATSAPP_TOKEN") or out["wa_token"]
    out["wa_phone_id"] = os.environ.get("WHATSAPP_PHONE_ID") or out["wa_phone_id"]
    return out


def put(conn, patch: dict):
    for k, v in patch.items():
        if k in DEFAULTS:
            conn.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, json.dumps(v)))


def configured(st: dict) -> bool:
    return bool(st["wa_phone_id"] and st["wa_token"] and st["wa_template"])


def active(conn) -> bool:
    st = get(conn)
    return bool(st["wa_auto_enabled"] and configured(st))


def public(conn) -> dict:
    st = get(conn)
    return {**{k: v for k, v in st.items() if k not in ("wa_token", "wa_state")}, "has_token": bool(st["wa_token"]),
            "configured": configured(st), "recipients": [dict(r) for r in recipients(conn, st)], "last": last_result(st)}


def last_result(st: dict) -> dict:
    s = st["wa_state"]
    return {"day": s.get("day", ""), "sent": s.get("sent", []), "errors": s.get("errors", {})}


def recipients(conn, st: dict):
    rows = conn.execute("SELECT id, name, phone, role FROM members ORDER BY id").fetchall()
    ids = st["wa_recipient_ids"]
    if ids is None:
        return [r for r in rows if r["role"] in ("Father", "Mother")]
    return [r for r in rows if r["id"] in ids]


def build_text(conn, day: date, lang: str, tasks_for_day) -> str:
    """One line of text (WhatsApp template variables may not contain line breaks)."""
    L = SESS_LABEL.get(lang, SESS_LABEL["en"])
    head = f"{day:%a %d %b}"
    parts = []
    for m in conn.execute("SELECT id, name FROM members ORDER BY id").fetchall():
        data = tasks_for_day(conn, m["id"], day)
        items = []
        for s in SESSIONS:
            for t in data.get(s, []):
                items.append(f"{L[s]} {t['time'] + ' ' if t['time'] else ''}{t['title']}{'' if t['must_do'] else ' (optional)'}")
        parts.append(f"{m['name']}: " + (", ".join(items) if items else "no tasks"))
    text = f"{head} - " + " | ".join(parts)
    text = " ".join(text.split())
    return text if len(text) <= 900 else text[:897] + "..."


def send_cloud_api(st: dict, to_phone: str, text: str) -> None:
    """Send the template message. Raises RuntimeError with a plain message on failure."""
    body = {"messaging_product": "whatsapp", "to": "".join(ch for ch in to_phone if ch.isdigit()), "type": "template",
            "template": {"name": st["wa_template"], "language": {"code": st["wa_lang"]},
                         "components": [{"type": "body", "parameters": [{"type": "text", "text": text}]}]}}
    req = urllib.request.Request(API.format(pid=st["wa_phone_id"]), data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + st["wa_token"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status >= 300:
                raise RuntimeError(f"WhatsApp said HTTP {r.status}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        raise RuntimeError(f"WhatsApp refused: {msg or 'HTTP %d' % e.code}")
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"Could not reach WhatsApp ({getattr(e, 'reason', e)})")


def run(conn, now: datetime, tasks_for_day, sender=send_cloud_api) -> list[str]:
    """Scheduler step. Sends today's plan to each recipient once; retries failures a few times. Returns names sent now."""
    st = get(conn)
    if not (st["wa_auto_enabled"] and configured(st)):
        return []
    at = _hm(st["wa_auto_time"]) or time(5, 0)
    start = datetime.combine(now.date(), at)
    if not (start <= now < start + timedelta(hours=WINDOW_H)):
        return []
    day = now.date().isoformat()
    state = st["wa_state"] if st["wa_state"].get("day") == day else {"day": day, "sent": [], "errors": {}, "tries": {}, "next_try": ""}
    if state.get("next_try") and now.isoformat(timespec="seconds") < state["next_try"]:
        return []
    todo = [r for r in recipients(conn, st) if r["id"] not in state["sent"] and state["tries"].get(str(r["id"]), 0) < MAX_TRIES]
    if not todo:
        return []
    text = build_text(conn, now.date(), st["wa_lang"], tasks_for_day)
    done, failed = [], False
    for r in todo:
        k = str(r["id"])
        try:
            if not (r["phone"] or "").strip():
                raise RuntimeError("No phone number saved for this person")
            sender(st, r["phone"], text)
            state["sent"].append(r["id"])
            state["errors"].pop(k, None)
            done.append(r["name"])
        except RuntimeError as e:
            state["errors"][k] = str(e)
            state["tries"][k] = state["tries"].get(k, 0) + 1
            failed = True
    state["next_try"] = (now + timedelta(minutes=RETRY_MIN)).isoformat(timespec="seconds") if failed else ""
    put(conn, {"wa_state": state})
    return done
