import asyncio
import json
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from fastapi import Response

from . import achievements, auth, backup, db, importer, push, reminders, reports, wa
from .recurrence import FREQUENCIES, is_due

log = logging.getLogger("familytasks")


def tick(now: Optional[datetime] = None) -> int:
    """One scheduler pass: create due reminders / missed alerts and push them to phones."""
    now = now or datetime.now()
    with db.connect() as c:
        created = reminders.process(c, now)
        reminders.cleanup(c, now)
        push.deliver(c, created)
        try:
            wa.run(c, now, tasks_for_day)
        except Exception:
            log.exception("automatic WhatsApp failed")
    try:
        backup.ensure_daily(now)
    except Exception:
        log.exception("daily backup failed")
    return len(created)


async def _scheduler():
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception:
            log.exception("reminder tick failed")
        await asyncio.sleep(20)


@asynccontextmanager
async def lifespan(_app):
    db.init()
    task = None if os.environ.get("FAMILYTASKS_NO_SCHEDULER") else asyncio.create_task(_scheduler())
    yield
    if task:
        task.cancel()


app = FastAPI(title="Family Tasks", lifespan=lifespan)
STATIC = os.path.join(os.path.dirname(__file__), "static")
SESSIONS = ("morning", "afternoon", "evening")


# ---------- models ----------
class MemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    gender: Literal["Male", "Female", "Other"] = "Other"
    age: Optional[int] = Field(default=None, ge=0, le=120)
    role: str = Field(default="", max_length=30)
    phone: Optional[str] = Field(default=None, max_length=20)   # None = keep the saved number


class TaskIn(BaseModel):
    member_id: int
    title: str = Field(min_length=1, max_length=120)
    session: Literal["morning", "afternoon", "evening"]
    time: str = ""
    must_do: bool = True
    freq_type: str = "daily"
    freq_interval: int = 1
    freq_unit: Literal["days", "weeks", "months"] = "days"
    freq_days: str = ""
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    remind_before: Optional[int] = Field(default=None, ge=-1, le=720)   # None = family default, -1 = off


class FreqIn(BaseModel):
    freq_type: str
    freq_interval: int = Field(default=1, ge=1, le=365)
    freq_unit: Literal["days", "weeks", "months"] = "days"
    freq_days: str = ""
    effective_from: Optional[str] = None    # first due date of the new schedule (default: today)
    change_from: Optional[str] = None       # day the old schedule stops (default: effective_from)
    end_date: Optional[str] = None


class MarkIn(BaseModel):
    """Any field left out keeps its current value. status "pending" clears Yes/No."""
    day: Optional[str] = None
    status: Optional[Literal["yes", "no", "pending"]] = None
    updated_by: Optional[str] = Field(default=None, max_length=40)
    note: Optional[str] = Field(default=None, max_length=200)


def _parse_day(s: Optional[str]) -> date:
    try:
        d = date.fromisoformat(s) if s else date.today()
    except ValueError:
        raise HTTPException(400, "Date must be YYYY-MM-DD")
    if not 2000 <= d.year <= 2100:
        raise HTTPException(400, "Date must be between the years 2000 and 2100")
    return d


def _check_task_fields(time_: str, freq_type: str, freq_days: str, interval: int):
    """Reject values that would later break the day view or the reminder engine."""
    if time_ and reminders._hhmm(time_) is None:
        raise HTTPException(400, "Time must look like 07:30")
    if freq_type == "weekly" and freq_days:
        try:
            if not all(0 <= int(x) <= 6 for x in freq_days.split(",")):
                raise ValueError
        except ValueError:
            raise HTTPException(400, "Weekdays must be numbers 0-6 (Mon=0)")
    if freq_type == "custom" and not 1 <= interval <= 365:
        raise HTTPException(400, "Interval must be between 1 and 365")


# ---------- members ----------
@app.get("/api/members")
def list_members(request: Request):
    with db.connect() as c:
        pins, show_phone = auth.pin_ids(c), auth.any_ok(c, request)
        return [dict(r, has_pin=r["id"] in pins, phone=r["phone"] if show_phone else "")
                for r in c.execute("SELECT id, name, gender, age, role, COALESCE(phone, '') AS phone FROM members ORDER BY id")]


def clean_phone(raw: str) -> str:
    """Digits with country code for WhatsApp links; a 10-digit Indian number gets 91 in front. Empty is allowed."""
    d = "".join(ch for ch in (raw or "") if ch.isdigit())
    if not d:
        return ""
    d = d.lstrip("0") if len(d) == 11 and d.startswith("0") else d
    if len(d) == 10:
        d = "91" + d
    if not 11 <= len(d) <= 15:
        raise HTTPException(400, "Please enter a valid mobile number (10 digits, or with country code)")
    return d


def _clean(m: MemberIn):
    name = m.name.strip()
    if not name:
        raise HTTPException(422, "Name is required")
    return name, m.gender, m.age, m.role.strip()


@app.post("/api/members", status_code=201)
def add_member(m: MemberIn, request: Request):
    name, gender, age, role = _clean(m)
    phone = clean_phone(m.phone or "")
    with db.connect() as c:
        auth.require_admin(c, request)
        try:
            cur = c.execute("INSERT INTO members(name, gender, age, role, phone) VALUES (?,?,?,?,?)", (name, gender, age, role, phone))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "A member with this name already exists")
        return {"id": cur.lastrowid, "name": name, "gender": gender, "age": age, "role": role, "phone": phone}


@app.put("/api/members/{member_id}")
def edit_member(member_id: int, m: MemberIn, request: Request):
    name, gender, age, role = _clean(m)
    with db.connect() as c:
        auth.require_admin(c, request)
        old = c.execute("SELECT name, phone FROM members WHERE id=?", (member_id,)).fetchone()
        if not old:
            raise HTTPException(404, "Member not found")
        phone = (old["phone"] or "") if m.phone is None else clean_phone(m.phone)
        try:
            c.execute("UPDATE members SET name=?, gender=?, age=?, role=?, phone=? WHERE id=?", (name, gender, age, role, phone, member_id))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "A member with this name already exists")
        if old["name"] != name:   # keep "updated by" history pointing at the renamed person
            c.execute("UPDATE completions SET updated_by=? WHERE updated_by=?", (name, old["name"]))
    return {"id": member_id, "name": name, "gender": gender, "age": age, "role": role, "phone": phone}


@app.delete("/api/members/{member_id}")
def delete_member(member_id: int, request: Request):
    """Removes the member together with their tasks and history."""
    with db.connect() as c:
        auth.require_admin(c, request)
        if c.execute("DELETE FROM members WHERE id=?", (member_id,)).rowcount == 0:
            raise HTTPException(404, "Member not found")
    return {"ok": True}


# ---------- tasks ----------
@app.get("/api/frequencies")
def frequencies():
    return FREQUENCIES


@app.post("/api/tasks", status_code=201)
def add_task(t: TaskIn, request: Request):
    t.title = t.title.strip()
    if not t.title:
        raise HTTPException(422, "Task name is required")
    if t.freq_type not in FREQUENCIES:
        raise HTTPException(400, "Unknown frequency")
    start = _parse_day(t.start_date).isoformat()
    if t.end_date:
        if _parse_day(t.end_date).isoformat() < start:
            raise HTTPException(400, "End date is before start date")
    _check_task_fields(t.time, t.freq_type, t.freq_days, t.freq_interval)
    with db.connect() as c:
        if not c.execute("SELECT 1 FROM members WHERE id=?", (t.member_id,)).fetchone():
            raise HTTPException(404, "Member not found")
        auth.require_member(c, request, t.member_id)
        cur = c.execute(
            """INSERT INTO tasks(member_id,title,session,time,must_do,freq_type,freq_interval,
               freq_unit,freq_days,start_date,end_date,remind_before) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (t.member_id, t.title.strip(), t.session, t.time, int(t.must_do), t.freq_type,
             t.freq_interval, t.freq_unit, t.freq_days, start, t.end_date, t.remind_before),
        )
        return {"id": cur.lastrowid}


@app.delete("/api/tasks/{task_id}")
def remove_task(task_id: int, request: Request):
    """Soft delete: stops future occurrences but keeps past history for reports."""
    with db.connect() as c:
        auth.require_task(c, request, task_id)
        cur = c.execute("UPDATE tasks SET active=0, end_date=? WHERE id=? AND active=1",
                        (date.today().isoformat(), task_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Task not found")
    return {"ok": True}


@app.put("/api/tasks/{task_id}/frequency")
def change_frequency(task_id: int, f: FreqIn, request: Request):
    """New schedule whose first due date is `effective_from`. The old schedule stops on `change_from` (default: the same
    day). Days before that keep the old schedule, so reports stay correct: the old task is closed the day before and a
    new task carries on (completions from that day on move across)."""
    if f.freq_type not in FREQUENCIES:
        raise HTTPException(400, "Unknown frequency")
    eff = _parse_day(f.effective_from)
    chg = _parse_day(f.change_from) if f.change_from else eff
    if chg > eff:
        raise HTTPException(400, "change_from must not be after the due date")
    if f.end_date and _parse_day(f.end_date) < eff:
        raise HTTPException(400, "End date is before the due date")
    _check_task_fields("", f.freq_type, f.freq_days, f.freq_interval)
    fields = (f.freq_type, f.freq_interval, f.freq_unit, f.freq_days if f.freq_type == "weekly" else "")
    with db.connect() as c:
        old = c.execute("SELECT * FROM tasks WHERE id=? AND active=1", (task_id,)).fetchone()
        if not old:
            raise HTTPException(404, "Task not found")
        auth.require_member(c, request, old["member_id"])
        if chg.isoformat() <= old["start_date"]:          # no history before that day: just edit in place
            c.execute("UPDATE tasks SET freq_type=?, freq_interval=?, freq_unit=?, freq_days=?, start_date=?, end_date=? WHERE id=?",
                      (*fields, eff.isoformat(), f.end_date, task_id))
            return {"id": task_id}
        prev = (chg - timedelta(days=1)).isoformat()
        keep_end = old["end_date"] if old["end_date"] and old["end_date"] < prev else prev
        c.execute("UPDATE tasks SET end_date=? WHERE id=?", (keep_end, task_id))
        cur = c.execute(
            """INSERT INTO tasks(member_id,title,session,time,must_do,freq_type,freq_interval,freq_unit,freq_days,start_date,end_date,remind_before)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (old["member_id"], old["title"], old["session"], old["time"], old["must_do"], *fields, eff.isoformat(), f.end_date,
             old["remind_before"]))
        c.execute("UPDATE completions SET task_id=? WHERE task_id=? AND day>=?", (cur.lastrowid, task_id, chg.isoformat()))
        return {"id": cur.lastrowid}


def tasks_for_day(conn, member_id: int, day: date):
    rows = conn.execute(
        """SELECT t.*, c.status, c.updated_by, c.note FROM tasks t
           LEFT JOIN completions c ON c.task_id=t.id AND c.day=?
           WHERE t.member_id=? AND (t.active=1 OR t.end_date >= ?)""",
        (day.isoformat(), member_id, day.isoformat()),
    ).fetchall()
    out = {s: [] for s in SESSIONS}
    for r in rows:
        d = dict(r)
        if is_due(d, day):
            d["must_do"] = bool(d["must_do"])
            if d["status"] == "pending":
                d["status"] = None
            d["updated_by"] = d["updated_by"] or ""
            d["note"] = d["note"] or ""
            out[d["session"]].append(d)
    for s in SESSIONS:
        out[s].sort(key=lambda x: (x["time"] or "99:99", not x["must_do"], x["title"].lower()))
    return out


@app.get("/api/members/{member_id}/day")
def member_day(member_id: int, request: Request, day: Optional[str] = None):
    d = _parse_day(day)
    with db.connect() as c:
        auth.require_member(c, request, member_id)
        m = c.execute("SELECT * FROM members WHERE id=?", (member_id,)).fetchone()
        if not m:
            raise HTTPException(404, "Member not found")
        return {"member": dict(m), "day": d.isoformat(), "sessions": tasks_for_day(c, member_id, d)}


@app.post("/api/tasks/{task_id}/mark")
def mark(task_id: int, m: MarkIn, request: Request):
    d = _parse_day(m.day)
    with db.connect() as c:
        auth.require_task(c, request, task_id)
        row = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Task not found")
        if not is_due(dict(row), d):
            raise HTTPException(400, "Task is not scheduled on that day")
        cur = c.execute("SELECT status, updated_by, note FROM completions WHERE task_id=? AND day=?",
                        (task_id, d.isoformat())).fetchone()
        status = m.status if m.status is not None else (cur["status"] if cur else "pending")
        by = m.updated_by.strip() if m.updated_by is not None else (cur["updated_by"] if cur else "")
        note = m.note.strip() if m.note is not None else (cur["note"] if cur else "")
        c.execute(
            "INSERT INTO completions(task_id,day,status,updated_by,note,marked_at) VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(task_id,day) DO UPDATE SET status=excluded.status, updated_by=excluded.updated_by, "
            "note=excluded.note, marked_at=excluded.marked_at",
            (task_id, d.isoformat(), status, by, note, datetime.now().isoformat(timespec="seconds")),
        )
    return {"ok": True}


# ---------- testing-week feedback ----------
class FeedbackIn(BaseModel):
    member_id: Optional[int] = None
    kind: Literal["bug", "idea", "question"] = "bug"
    text: str = Field(min_length=1, max_length=1000)
    screen: str = Field(default="", max_length=60)


class FeedbackStatus(BaseModel):
    status: Literal["open", "done"]


@app.post("/api/feedback", status_code=201)
def add_feedback(f: FeedbackIn):
    text = f.text.strip()
    if not text:
        raise HTTPException(422, "Please write something")
    with db.connect() as c:
        if f.member_id is not None and not c.execute("SELECT 1 FROM members WHERE id=?", (f.member_id,)).fetchone():
            raise HTTPException(404, "Member not found")
        cur = c.execute("INSERT INTO feedback(member_id,kind,text,screen,created_at) VALUES (?,?,?,?,?)",
                        (f.member_id, f.kind, text, f.screen.strip(), datetime.now().isoformat(timespec="seconds")))
    return {"id": cur.lastrowid}


@app.get("/api/feedback")
def list_feedback(request: Request):
    with db.connect() as c:
        auth.require_any(c, request)
        rows = c.execute("SELECT f.*, m.name AS member FROM feedback f LEFT JOIN members m ON m.id=f.member_id "
                         "ORDER BY f.status='done', f.id DESC").fetchall()
    return {"items": [dict(r, member=r["member"] or "") for r in rows]}


@app.put("/api/feedback/{fid}")
def set_feedback_status(fid: int, s: FeedbackStatus, request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
        if not c.execute("UPDATE feedback SET status=? WHERE id=?", (s.status, fid)).rowcount:
            raise HTTPException(404, "Not found")
    return {"ok": True}


# ---------- monthly achievements ----------
@app.get("/api/achievements")
def month_achievements(request: Request, month: Optional[str] = None):
    """Fun monthly results for every member, plus the family ranking. month = YYYY-MM."""
    today = date.today()
    try:
        y, m = (int(x) for x in month.split("-")) if month else (today.year, today.month)
        date(y, m, 1)
    except ValueError:
        raise HTTPException(400, "Month must be YYYY-MM")
    with db.connect() as c:
        auth.require_any(c, request)
        members = [dict(r) for r in c.execute("SELECT id, name FROM members ORDER BY id")]
        stats = [achievements.month_stats(c, mm["id"], mm["name"], y, m, today) for mm in members]
    return {"month": f"{y:04d}-{m:02d}", "today": today.isoformat(), "members": stats,
            "ranking": achievements.ranking(stats)}


# ---------- reminders ----------
class ReminderSettingsIn(BaseModel):
    default_remind_before: Optional[int] = Field(default=None, ge=-1, le=720)
    missed_alerts: Optional[bool] = None
    missed_grace: Optional[int] = Field(default=None, ge=0, le=720)
    session_times: Optional[dict[str, str]] = None
    alert_member_ids: Optional[list[int]] = None        # send null to go back to "automatic (parents)"
    digest_enabled: Optional[bool] = None
    digest_time: Optional[str] = None
    message_lang: Optional[Literal["en", "hi"]] = None


class TaskReminderIn(BaseModel):
    remind_before: Optional[int] = Field(default=None, ge=-1, le=720)


class SnoozeIn(BaseModel):
    day: Optional[str] = None
    minutes: int = Field(default=10, ge=1, le=240)


class SubscribeIn(BaseModel):
    endpoint: str
    keys: dict[str, str]
    member_ids: list[int] = []


class TestIn(BaseModel):
    member_ids: list[int]


class ReadIn(BaseModel):
    ids: Optional[list[int]] = None
    members: Optional[list[int]] = None


@app.get("/api/reports")
def get_report(request: Request, kind: str = "current", member: str = "all", start: Optional[str] = None, end: Optional[str] = None,
               format: Literal["json", "pdf", "xlsx"] = "json"):
    today = date.today()
    try:
        s, e = reports.resolve_period(kind, today, _parse_day(start) if start else None, _parse_day(end) if end else None)
        with db.connect() as c:
            allm = [dict(r) for r in c.execute("SELECT id, name FROM members ORDER BY id")]
            if member == "all":
                auth.require_admin(c, request)
                ids, who = {m["id"] for m in allm}, "Family"
            else:
                pick = [m for m in allm if str(m["id"]) == member]
                if not pick:
                    raise HTTPException(404, "Member not found")
                auth.require_member(c, request, pick[0]["id"])
                ids, who = {pick[0]["id"]}, pick[0]["name"]
            rep = reports.build(c, ids, s, e, today)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    rep["who"] = who
    if format == "json":
        return rep
    safe = "".join(ch if ch.isalnum() else "_" for ch in who) or "report"
    name = f"{safe}_tasks_{rep['start']}_to_{rep['end']}"
    if format == "pdf":
        return Response(reports.to_pdf(rep, who), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(reports.to_xlsx(rep, who),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


def _settings_out(c):
    st = reminders.get_settings(c)
    return {**st, "auto_alerts": st["alert_member_ids"] is None, "alert_member_ids_resolved": reminders.alert_member_ids(c, st)}


@app.get("/api/settings/reminders")
def get_reminder_settings(request: Request):
    with db.connect() as c:
        auth.require_any(c, request)
        return _settings_out(c)


@app.put("/api/settings/reminders")
def put_reminder_settings(body: ReminderSettingsIn, request: Request):
    patch = body.model_dump(exclude_unset=True)
    if patch.get("session_times") is not None:
        for k, v in patch["session_times"].items():
            if k not in SESSIONS or reminders._hhmm(v) is None:
                raise HTTPException(400, "Session times must look like 08:00 for morning/afternoon/evening")
    if patch.get("digest_time") is not None and reminders._hhmm(patch["digest_time"]) is None:
        raise HTTPException(400, "Daily send time must look like 07:00")
    with db.connect() as c:
        auth.require_admin(c, request)
        if patch.get("alert_member_ids"):
            known = {r["id"] for r in c.execute("SELECT id FROM members")}
            if not set(patch["alert_member_ids"]) <= known:
                raise HTTPException(400, "Unknown member in alert list")
        reminders.save_settings(c, patch)
        return _settings_out(c)


@app.put("/api/tasks/{task_id}/reminder")
def set_task_reminder(task_id: int, body: TaskReminderIn, request: Request):
    with db.connect() as c:
        auth.require_task(c, request, task_id)
        if c.execute("UPDATE tasks SET remind_before=? WHERE id=? AND active=1", (body.remind_before, task_id)).rowcount == 0:
            raise HTTPException(404, "Task not found")
    return {"ok": True}


@app.post("/api/tasks/{task_id}/snooze")
def snooze_task(task_id: int, body: SnoozeIn, request: Request):
    d = _parse_day(body.day)
    with db.connect() as c:
        auth.require_task(c, request, task_id)
        row = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row or not is_due(dict(row), d):
            raise HTTPException(404, "Task is not scheduled on that day")
        until = reminders.snooze(c, task_id, d.isoformat(), body.minutes, datetime.now())
    return {"until": until}


def _member_filter(members: Optional[str]):
    if not members:
        return "", []
    try:
        ids = [int(x) for x in members.split(",") if x]
    except ValueError:
        raise HTTPException(400, "members must be a comma-separated list of ids")
    return (f" AND member_id IN ({','.join('?' * len(ids))})", ids) if ids else (" AND 0", [])


def _allowed_filter(c, request: Request, members: Optional[str]):
    """The member filter, cut down to the people this phone is allowed to see (everyone when no PINs are set)."""
    where, args = _member_filter(members)
    if not auth.pin_ids(c):
        return where, args
    allowed = auth.allowed_members(c, request)
    want = set(args) & allowed if members else allowed
    return (f" AND member_id IN ({','.join('?' * len(want))})", sorted(want)) if want else (" AND 0", [])


@app.get("/api/notifications")
def list_notifications(request: Request, members: Optional[str] = None, after: Optional[int] = None, limit: int = 30):
    """after omitted: the latest `limit` (oldest first). after=N: everything newer than N."""
    limit = max(1, min(limit, 100))
    with db.connect() as c:
        where, args = _allowed_filter(c, request, members)
        if after is None:
            rows = c.execute(f"SELECT * FROM notifications WHERE 1=1{where} ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()[::-1]
        else:
            rows = c.execute(f"SELECT * FROM notifications WHERE id>?{where} ORDER BY id LIMIT ?", (after, *args, limit)).fetchall()
        unread = c.execute(f"SELECT COUNT(*) FROM notifications WHERE read=0{where}", args).fetchone()[0]
        max_id = c.execute("SELECT COALESCE(MAX(id),0) FROM notifications").fetchone()[0]
    return {"items": [dict(r) for r in rows], "unread": unread, "max_id": max_id}


@app.post("/api/notifications/read")
def mark_notifications_read(body: ReadIn, request: Request):
    with db.connect() as c:
        where, args = _allowed_filter(c, request, ",".join(map(str, body.members)) if body.members else None)
        if body.ids:
            c.execute(f"UPDATE notifications SET read=1 WHERE id IN ({','.join('?' * len(body.ids))}){where}", (*body.ids, *args))
        else:
            c.execute(f"UPDATE notifications SET read=1 WHERE 1=1{where}", args)
    return {"ok": True}


@app.get("/api/push/key")
def push_key():
    with db.connect() as c:
        pub, _ = push.keys(c)
    return {"enabled": push.AVAILABLE, "key": pub}


@app.post("/api/push/subscribe")
def push_subscribe(s: SubscribeIn, request: Request):
    if "p256dh" not in s.keys or "auth" not in s.keys:
        raise HTTPException(400, "Subscription keys missing")
    with db.connect() as c:
        if auth.pin_ids(c):
            s.member_ids = [i for i in s.member_ids if auth.can_member(c, request, i)]
        c.execute("INSERT INTO push_subs(endpoint,p256dh,auth,member_ids,created_at) VALUES (?,?,?,?,?) "
                  "ON CONFLICT(endpoint) DO UPDATE SET p256dh=excluded.p256dh, auth=excluded.auth, member_ids=excluded.member_ids",
                  (s.endpoint, s.keys["p256dh"], s.keys["auth"], json.dumps(s.member_ids), datetime.now().isoformat(timespec="seconds")))
    return {"ok": True}


@app.post("/api/push/unsubscribe")
def push_unsubscribe(body: dict):
    with db.connect() as c:
        c.execute("DELETE FROM push_subs WHERE endpoint=?", (str(body.get("endpoint", "")),))
    return {"ok": True}


@app.post("/api/reminders/test")
def reminder_test(t: TestIn, request: Request):
    with db.connect() as c:
        for i in t.member_ids:
            auth.require_member(c, request, i)
        made = reminders.send_test(c, t.member_ids, datetime.now())
        pushed = push.deliver(c, made)
    return {"notified": len(made), "pushed": pushed}


# ---------- import existing tasks ----------
@app.get("/api/import/template")
def import_template(request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
    return Response(importer.template_xlsx(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="family_tasks_import_template.xlsx"'})


async def _upload(file: UploadFile) -> tuple[str, bytes]:
    data = await file.read(importer.MAX_BYTES + 1)
    return file.filename or "", data


@app.post("/api/import/preview")
async def import_preview(request: Request, file: UploadFile = File(...)):
    name, data = await _upload(file)
    with db.connect() as c:
        auth.require_admin(c, request)
        try:
            return importer.analyse(c, name, data)
        except importer.Bad as e:
            raise HTTPException(400, str(e))


@app.post("/api/import/commit")
async def import_commit(request: Request, file: UploadFile = File(...)):
    name, data = await _upload(file)
    with db.connect() as c:
        auth.require_admin(c, request)
        try:
            return importer.commit(c, name, data)
        except importer.Bad as e:
            raise HTTPException(400, str(e))


# ---------- automatic WhatsApp (Business Cloud API) ----------
class WaAutoIn(BaseModel):
    wa_auto_enabled: Optional[bool] = None
    wa_auto_time: Optional[str] = None
    wa_phone_id: Optional[str] = Field(default=None, max_length=40)
    wa_token: Optional[str] = Field(default=None, max_length=600)     # empty string keeps the old one; "-" clears it
    wa_template: Optional[str] = Field(default=None, max_length=80)
    wa_lang: Optional[str] = Field(default=None, max_length=10)
    wa_recipient_ids: Optional[list[int]] = None
    recipients_auto: Optional[bool] = None


@app.get("/api/wa-auto")
def get_wa_auto(request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
        return wa.public(c)


@app.put("/api/wa-auto")
def put_wa_auto(body: WaAutoIn, request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
        d = body.model_dump(exclude_none=True)
        if "wa_auto_time" in d and wa._hm(d["wa_auto_time"]) is None:
            raise HTTPException(400, "Send time must look like 05:00")
        patch = {k: v for k, v in d.items() if k in wa.DEFAULTS and k != "wa_token"}
        if "wa_phone_id" in patch:
            patch["wa_phone_id"] = patch["wa_phone_id"].strip()
            if patch["wa_phone_id"] and not patch["wa_phone_id"].isdigit():
                raise HTTPException(400, "Phone number ID is digits only")
        if "wa_template" in patch:
            patch["wa_template"] = patch["wa_template"].strip()
        if "wa_lang" in patch:
            patch["wa_lang"] = patch["wa_lang"].strip() or "en"
        tok = d.get("wa_token")
        if tok == "-":
            patch["wa_token"] = ""
        elif tok:
            patch["wa_token"] = tok.strip()
        if d.get("recipients_auto"):
            patch["wa_recipient_ids"] = None
        if patch.get("wa_auto_enabled") and not wa.configured({**wa.get(c), **patch}):
            raise HTTPException(400, "Fill in the phone number ID, access token and template name first")
        wa.put(c, patch)
        return wa.public(c)


@app.post("/api/wa-auto/test")
def test_wa_auto(request: Request):
    """Send today's plan to the recipients right now (to check the setup)."""
    with db.connect() as c:
        auth.require_admin(c, request)
        st = wa.get(c)
        if not wa.configured(st):
            raise HTTPException(400, "Fill in the phone number ID, access token and template name first")
        text = wa.build_text(c, date.today(), st["wa_lang"], tasks_for_day)
        out = []
        for r in wa.recipients(c, st):
            try:
                if not (r["phone"] or "").strip():
                    raise RuntimeError("No phone number saved for this person")
                wa.send_cloud_api(st, r["phone"], text)
                out.append({"name": r["name"], "ok": True})
            except RuntimeError as e:
                out.append({"name": r["name"], "ok": False, "error": str(e)})
        return {"results": out}


# ---------- backups ----------
class BackupSettingsIn(BaseModel):
    backup_dir: Optional[str] = Field(default=None, max_length=300)
    backup_time: Optional[str] = None
    backup_keep_days: Optional[int] = None


@app.get("/api/backup-settings")
def get_backup_settings(request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
    return {**backup.get_settings(), "folder": backup.folder()}


@app.put("/api/backup-settings")
def put_backup_settings(body: BackupSettingsIn, request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
    try:
        return backup.save_settings(body.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/backups")
def list_backups(request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
    return {"items": backup.list_all()}


@app.post("/api/backups", status_code=201)
def backup_now(request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
    return backup.make()


@app.get("/api/backups/{name}")
def download_backup(name: str, request: Request):
    with db.connect() as c:
        auth.require_admin(c, request)
    p = backup.path_for(name)
    if not p:
        raise HTTPException(404, "Backup not found")
    return FileResponse(p, media_type="application/octet-stream", filename=name)


# ---------- PINs ----------
class LoginIn(BaseModel):
    member_id: int
    pin: str


class PinIn(BaseModel):
    pin: Optional[str] = None            # null removes the PIN
    current_pin: Optional[str] = None    # needed to change your own PIN without a parent PIN


@app.get("/api/auth/status")
def auth_status(request: Request):
    with db.connect() as c:
        return auth.status(c, request)


@app.post("/api/auth/login")
def auth_login(body: LoginIn):
    with db.connect() as c:
        if body.member_id not in auth.pin_ids(c):
            raise HTTPException(400, "This person has no PIN")
        return {"token": auth.login(c, body.member_id, body.pin), "member_id": body.member_id}


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    with db.connect() as c:
        auth.logout(c, auth.tokens_of(request))
    return {"ok": True}


@app.put("/api/members/{member_id}/pin")
def set_member_pin(member_id: int, body: PinIn, request: Request):
    if body.pin is not None and not auth.valid_format(body.pin):
        raise HTTPException(400, "A PIN is 4 to 6 digits")
    with db.connect() as c:
        if not c.execute("SELECT 1 FROM members WHERE id=?", (member_id,)).fetchone():
            raise HTTPException(404, "Member not found")
        pins = auth.pin_ids(c)
        parents = auth.parent_ids(c)
        if body.pin is not None and parents and member_id not in parents and not (pins & parents):
            raise HTTPException(409, "Parents must set their own PINs first (Family tab > PINs).")
        if pins:                                   # the very first PIN needs no proof; after that you must prove who you are
            parent_ok = auth.is_parent_authed(c, request)
            if member_id in pins and not parent_ok and member_id not in auth.principals(c, request):
                if not (body.current_pin and auth.check_pin(c, member_id, body.current_pin)):
                    raise HTTPException(403, "Enter the current PIN (or a parent PIN)", headers={"X-Locked": f"member:{member_id}"})
            elif member_id not in pins and not (parent_ok or auth.is_admin(c, request)):
                auth.require_admin(c, request)
        auth.set_pin(c, member_id, body.pin)
    return {"ok": True, "has_pin": body.pin is not None}


@app.get("/sw.js")
def service_worker():
    return FileResponse(os.path.join(STATIC, "sw.js"), media_type="application/javascript", headers={"Service-Worker-Allowed": "/"})


@app.get("/.well-known/assetlinks.json")
def assetlinks():
    """Digital Asset Links for the Android app (PWABuilder). Set ASSETLINKS_JSON to the file's text."""
    raw = os.environ.get("ASSETLINKS_JSON", "").strip()
    if not raw:
        raise HTTPException(404, "Not configured")
    try:
        return JSONResponse(json.loads(raw))
    except ValueError:
        raise HTTPException(500, "ASSETLINKS_JSON is not valid JSON")


@app.get("/manifest.json")
def manifest():
    return FileResponse(os.path.join(STATIC, "manifest.json"), media_type="application/manifest+json")


# ---------- UI ----------
@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC), name="static")
