"""Reminder engine: "before the task" reminders, snooze, and missed must-do alerts.

`process(conn, now)` is a pure function of the database and the clock, so it can be tested by passing any `now`.
It writes rows to `notifications` (one per person who should see it) and returns the new ones for delivery.
"""
import json
from datetime import datetime, time, timedelta

from . import wa
from .recurrence import is_due

SESSION_TIMES = {"morning": "08:00", "afternoon": "14:00", "evening": "19:00"}
DEFAULTS = {
    "default_remind_before": 15,     # minutes; -1 = no reminders unless a task asks for one
    "missed_alerts": True,
    "missed_grace": 30,              # minutes after the due time before a must-do counts as missed
    "session_times": SESSION_TIMES,  # reference time for tasks that have no time of their own
    "alert_member_ids": None,        # None = automatic: everyone whose role is Father or Mother
    "digest_enabled": True,          # daily "time to send everyone's task list on WhatsApp" prompt
    "digest_time": "05:00",
    "message_lang": "en",            # en / hi: language of the WhatsApp message
    "digest_last": "",               # internal: the day the prompt was last created
}
CATCHUP_MIN = 10        # a reminder is still sent up to 10 minutes after the due time (e.g. server was off)
DIGEST_WINDOW_H = 3    # the daily prompt is still created up to 3 hours after its time
MISSED_WINDOW_H = 3     # a missed alert is only sent within 3 hours after it became due
KEEP_DAYS = 14


# ---------- settings ----------
def get_settings(conn) -> dict:
    out = json.loads(json.dumps(DEFAULTS))
    for r in conn.execute("SELECT key, value FROM settings"):
        if r["key"] in DEFAULTS:
            out[r["key"]] = json.loads(r["value"])
    out["session_times"] = {**SESSION_TIMES, **(out["session_times"] or {})}
    return out


def save_settings(conn, patch: dict) -> None:
    for k, v in patch.items():
        if k in DEFAULTS:
            conn.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (k, json.dumps(v)))


def alert_member_ids(conn, settings: dict) -> list[int]:
    existing = [r["id"] for r in conn.execute("SELECT id FROM members ORDER BY id")]
    ids = settings["alert_member_ids"]
    if ids is None:
        ids = [r["id"] for r in conn.execute("SELECT id FROM members WHERE role IN ('Father','Mother') ORDER BY id")]
    return [i for i in ids if i in existing]


# ---------- helpers ----------
def _hhmm(text: str):
    try:
        h, m = (int(x) for x in text.split(":")[:2])
        return time(h, m)
    except (ValueError, AttributeError):
        return None


def task_time(task: dict, settings: dict) -> time:
    return _hhmm(task.get("time") or "") or _hhmm(settings["session_times"][task["session"]]) or time(8, 0)


def lead_minutes(task: dict, settings: dict):
    """Minutes before the task to remind, or None when reminders are off for it."""
    rb = task.get("remind_before")
    if rb is None:
        rb = settings["default_remind_before"]
    return None if rb < 0 else rb


def _once(conn, task_id: int, day: str, kind: str) -> bool:
    return conn.execute("INSERT OR IGNORE INTO reminder_log(task_id,day,kind) VALUES (?,?,?)", (task_id, day, kind)).rowcount == 1


def _notify(conn, member_id, kind, task, day, title, body, owner, now) -> dict:
    cur = conn.execute(
        "INSERT INTO notifications(member_id,kind,task_id,day,title,body,owner,created_at) VALUES (?,?,?,?,?,?,?,?)",
        (member_id, kind, task["id"] if task else None, day, title, body, owner, now.isoformat(timespec="seconds")))
    return {"id": cur.lastrowid, "member_id": member_id, "kind": kind, "task_id": task["id"] if task else None,
            "day": day, "title": title, "body": body, "owner": owner, "created_at": now.isoformat(timespec="seconds")}


# ---------- the tick ----------
def process(conn, now: datetime) -> list[dict]:
    today = now.date()
    day = today.isoformat()
    st = get_settings(conn)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM members")}
    alerts = alert_member_ids(conn, st)
    created: list[dict] = []

    rows = conn.execute(
        """SELECT t.*, c.status FROM tasks t LEFT JOIN completions c ON c.task_id=t.id AND c.day=?
           WHERE t.active=1 OR t.end_date>=?""", (day, day)).fetchall()
    for r in rows:
        t = dict(r)
        if t["status"] == "yes" or not is_due(t, today):
            continue
        owner = names[t["member_id"]]
        due = datetime.combine(today, task_time(t, st))
        at = due.strftime("%H:%M")
        answered_no = t["status"] == "no"

        # 1. reminder before the task
        lead = lead_minutes(t, st)
        if lead is not None and not answered_no and due - timedelta(minutes=lead) <= now < due + timedelta(minutes=CATCHUP_MIN):
            if _once(conn, t["id"], day, "remind"):
                mins = -int(-(due - now).total_seconds() // 60)      # round up: 33 seconds left = "1 min"
                when = f"Due in {mins} min" if mins > 0 else "Due now"
                created.append(_notify(conn, t["member_id"], "remind", t, day, f"⏰ {t['title']} at {at}",
                                       f"{owner} · {'Must do' if t['must_do'] else 'Optional'} · {when}", owner, now))

        # 2. snoozed reminder comes back
        sn = conn.execute("SELECT until, fired FROM snoozes WHERE task_id=? AND day=?", (t["id"], day)).fetchone()
        if sn and not sn["fired"] and not answered_no and datetime.fromisoformat(sn["until"]) <= now:
            conn.execute("UPDATE snoozes SET fired=1 WHERE task_id=? AND day=?", (t["id"], day))
            created.append(_notify(conn, t["member_id"], "snooze", t, day, f"⏰ Reminder again: {t['title']}",
                                   f"{owner} · due {at}", owner, now))

        # 3. missed must-do -> alert the parents (not the person themselves)
        if t["must_do"] and st["missed_alerts"]:
            missed_at = due + timedelta(minutes=st["missed_grace"])
            if missed_at <= now < missed_at + timedelta(hours=MISSED_WINDOW_H):
                targets = [m for m in alerts if m != t["member_id"]]
                if targets and _once(conn, t["id"], day, "missed"):
                    for m in targets:
                        created.append(_notify(conn, m, "missed", t, day, f"⚠️ {owner} hasn't done: {t['title']}",
                                               f"Must-do · was due {at}", owner, now))
    # 4. daily prompt: "send today's task lists" (the app opens a WhatsApp list; sending is one tap per person)
    if st["digest_enabled"] and st["digest_last"] != day and alerts and not wa.active(conn):
        at = _hhmm(st["digest_time"]) or time(7, 0)
        start = datetime.combine(today, at)
        if start <= now < start + timedelta(hours=DIGEST_WINDOW_H):
            save_settings(conn, {"digest_last": day})
            for m in alerts:
                created.append(_notify(conn, m, "digest", None, day, "📤 Send today's task lists",
                                       "Tap Open to send each person's list on WhatsApp", "", now))
    return created


def snooze(conn, task_id: int, day: str, minutes: int, now: datetime) -> str:
    until = (now + timedelta(minutes=minutes)).isoformat(timespec="seconds")
    conn.execute("INSERT INTO snoozes(task_id,day,until,fired) VALUES (?,?,?,0) "
                 "ON CONFLICT(task_id,day) DO UPDATE SET until=excluded.until, fired=0", (task_id, day, until))
    return until


def send_test(conn, member_ids: list[int], now: datetime) -> list[dict]:
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM members")}
    return [_notify(conn, m, "test", None, now.date().isoformat(), "🔔 Test reminder",
                    "If you can see this, reminders work on this phone.", names[m], now) for m in member_ids if m in names]


def cleanup(conn, now: datetime) -> None:
    cut = (now - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    conn.execute("DELETE FROM notifications WHERE created_at < ?", (cut,))
    conn.execute("DELETE FROM reminder_log WHERE day < ?", (cut[:10],))
    conn.execute("DELETE FROM snoozes WHERE day < ?", (cut[:10],))
