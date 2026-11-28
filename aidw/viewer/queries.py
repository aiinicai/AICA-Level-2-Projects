"""Read-only queries behind the viewer (no GUI code, fully testable)."""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path


def open_readonly(db_file: Path | str) -> sqlite3.Connection:
    db_file = Path(db_file)
    if not db_file.exists():
        raise FileNotFoundError(
            f"No database at {db_file}. Run install.bat first, or check the data folder.")
    conn = sqlite3.connect(db_file.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def day_bounds(day: dt.date) -> tuple[float, float]:
    start = dt.datetime.combine(day, dt.time.min).timestamp()
    nxt = dt.datetime.combine(day + dt.timedelta(days=1), dt.time.min).timestamp()
    return start, nxt          # next midnight, so DST days are handled


def fmt_duration(seconds: float) -> str:
    s = int(round(max(0, seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {sec:02d}s"
    return f"{sec}s"


def fmt_time(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def list_users(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT DISTINCT username FROM sessions ORDER BY username COLLATE NOCASE")
    return [r["username"] for r in rows]


def days_with_data(conn: sqlite3.Connection, user: str | None = None) -> list[dt.date]:
    sql = ("SELECT DISTINCT date(s.start_ts, 'unixepoch', 'localtime') d FROM app_segments s "
           "JOIN sessions se ON se.id = s.session_id")
    params: list = []
    if user:
        sql += " WHERE se.username = ? COLLATE NOCASE"
        params.append(user)
    return [dt.date.fromisoformat(r["d"]) for r in conn.execute(sql + " ORDER BY d", params)]


def _user_clause(user: str | None, alias: str = "se") -> tuple[str, list]:
    if user:
        return f" AND {alias}.username = ? COLLATE NOCASE", [user]
    return "", []


def day_segments(conn, day: dt.date, user: str | None = None) -> list[sqlite3.Row]:
    a, b = day_bounds(day)
    uc, up = _user_clause(user)
    return conn.execute(
        "SELECT s.*, se.username FROM app_segments s JOIN sessions se ON se.id = s.session_id "
        "WHERE s.start_ts >= ? AND s.start_ts < ?" + uc + " ORDER BY s.start_ts",
        [a, b, *up]).fetchall()


def app_summary(conn, day: dt.date, user: str | None = None) -> list[dict]:
    """Time per application for the day, largest first."""
    a, b = day_bounds(day)
    uc, up = _user_clause(user)
    rows = conn.execute(
        "SELECT s.app_name, SUM(MAX(0, s.end_ts - s.start_ts)) secs, SUM(s.click_count) clicks, "
        "SUM(s.key_count) keys, COUNT(*) segments, MAX(s.excluded) excluded "
        "FROM app_segments s JOIN sessions se ON se.id = s.session_id "
        "WHERE s.start_ts >= ? AND s.start_ts < ?" + uc + " GROUP BY s.app_name ORDER BY secs DESC",
        [a, b, *up]).fetchall()
    return [dict(r) for r in rows]


def day_events(conn, day: dt.date, user: str | None = None) -> list[sqlite3.Row]:
    a, b = day_bounds(day)
    uc, up = _user_clause(user)
    return conn.execute(
        "SELECT e.*, se.username FROM events e JOIN sessions se ON se.id = e.session_id "
        "WHERE e.ts >= ? AND e.ts < ? AND e.type NOT IN ('click','key_summary')" + uc +
        " ORDER BY e.ts", [a, b, *up]).fetchall()


@dataclass
class Shot:
    ts: float
    file_path: str
    trigger: str
    username: str
    app_name: str
    window_title: str
    segment_id: int | None


def day_screenshots(conn, day: dt.date, user: str | None = None) -> list[Shot]:
    a, b = day_bounds(day)
    uc, up = _user_clause(user)
    rows = conn.execute(
        "SELECT sh.ts, sh.file_path, sh.trigger, se.username, e.app_name, e.window_title, "
        "e.segment_id FROM screenshots sh JOIN sessions se ON se.id = sh.session_id "
        "LEFT JOIN events e ON e.id = sh.event_id "
        "WHERE sh.ts >= ? AND sh.ts < ?" + uc + " ORDER BY sh.ts", [a, b, *up]).fetchall()
    return [Shot(r["ts"], r["file_path"], r["trigger"], r["username"],
                 r["app_name"] or "", r["window_title"] or "", r["segment_id"]) for r in rows]


def day_alerts(conn, day: dt.date) -> list[sqlite3.Row]:
    a, b = day_bounds(day)
    return conn.execute("SELECT * FROM alerts WHERE ts >= ? AND ts < ? ORDER BY ts",
                        (a, b)).fetchall()


def day_totals(conn, day: dt.date, user: str | None = None) -> dict:
    segs = day_segments(conn, day, user)
    active = sum(max(0, s["end_ts"] - s["start_ts"]) for s in segs)
    ev = day_events(conn, day, user)
    count = lambda t: sum(1 for e in ev if e["type"] == t)  # noqa: E731
    return {"active_sec": active, "segments": len(segs),
            "apps": len({s["app_name"] for s in segs}),
            "screenshots": len(day_screenshots(conn, day, user)),
            "interruptions": count("interruption"), "time_gaps": count("time_gap"),
            "alerts": len(day_alerts(conn, day))}


def safe_screenshot_path(root: Path | str, rel: str) -> Path | None:
    """Resolve a stored relative path; refuse anything outside the screenshot folder."""
    root = Path(root).resolve()
    target = (root / rel).resolve()
    if root not in target.parents or not target.is_file():
        return None
    return target
