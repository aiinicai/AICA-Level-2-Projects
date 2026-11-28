"""Administrator dashboard (Stage 6): one factual overview for a week or month.

Design rules (same as the rest of the product)
  * Facts and attention items only - no score, no ranking, no 'top/bottom performer'.
    Employees are listed alphabetically; the list is for coverage and follow-up, not comparison.
  * Every attention item says WHY it is shown and what to check; it is a prompt for a person.
  * Time totals come from recorded segments; private/excluded time is shown as time only.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import statistics
import time
from pathlib import Path

from .audit import log_action
from .config import Config
from .discovery import is_transient
from .docgen import list_types_summary
from .performance import period_bounds
from .viewer.queries import day_bounds, fmt_duration

CONTEST_OVERDUE_DAYS = 7
SOFTWARE_DELAY_ATTENTION_SEC = 600
NO_RECORDING_WEEKDAYS = 3


def _dir_size(path: Path) -> int:
    total = 0
    try:
        for f in path.rglob("*"):
            if f.is_file():
                total += f.stat().st_size
    except OSError:
        pass
    return total


def health(conn: sqlite3.Connection, cfg: Config, db_file: Path | None = None,
           screenshots_dir: Path | None = None, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    hb = conn.execute("SELECT value FROM kv WHERE key='service_heartbeat'").fetchone()
    hb_age = now - float(hb["value"]) if hb else None
    agents = [{"username": r["username"], "since": r["started_at"], "heartbeat_age": now - r["last_heartbeat"],
               "alive": (now - r["last_heartbeat"]) <= cfg.watchdog_stale_sec}
              for r in conn.execute("SELECT * FROM sessions WHERE ended_at IS NULL ORDER BY username")]
    al = {r["severity"]: r["c"] for r in conn.execute(
        "SELECT severity, COUNT(*) c FROM alerts WHERE acknowledged = 0 GROUP BY severity")}
    shots = conn.execute("SELECT COUNT(*) c, MIN(ts) oldest FROM screenshots").fetchone()
    return {
        "service_heartbeat_age": hb_age,
        "service_ok": hb_age is not None and hb_age <= cfg.watchdog_stale_sec * 3,
        "agents": agents,
        "alerts_open": {"critical": al.get("critical", 0), "warning": al.get("warning", 0),
                        "info": al.get("info", 0)},
        "screenshots": shots["c"],
        "oldest_screenshot": shots["oldest"],
        "screenshot_retention_days": cfg.screenshot_retention_days,
        "db_bytes": db_file.stat().st_size if db_file and db_file.exists() else None,
        "screenshot_bytes": _dir_size(screenshots_dir) if screenshots_dir else None,
    }


def employees(conn: sqlite3.Connection, cfg: Config, start: dt.date, end: dt.date) -> list[dict]:
    a, b = day_bounds(start)[0], day_bounds(end)[1]
    profiles = {r["username"].lower(): dict(r) for r in conn.execute("SELECT * FROM employee_profiles")}
    per: dict[str, dict] = {}
    for s in conn.execute(
            "SELECT se.username u, s.* FROM app_segments s JOIN sessions se ON se.id = s.session_id "
            "WHERE s.start_ts >= ? AND s.start_ts < ?", (a, b)):
        e = per.setdefault(s["u"].lower(), {"username": s["u"], "active": 0.0, "excluded": 0.0,
                                            "days": set(), "last": 0.0})
        dur = max(0.0, s["end_ts"] - s["start_ts"])
        e["days"].add(dt.date.fromtimestamp(s["start_ts"]).isoformat())
        e["last"] = max(e["last"], s["end_ts"])
        if s["excluded"]:
            e["excluded"] += dur
        elif not is_transient(s["app_name"], s["window_title"]):
            e["active"] += dur
    runs = {r["u"]: r for r in conn.execute(
        "SELECT lower(i.username) u, COUNT(*) n, COUNT(DISTINCT process_type_id) p FROM process_instances i "
        "WHERE i.day >= ? AND i.day <= ? AND i.active_sec >= ? AND i.process_type_id NOT IN "
        "(SELECT id FROM process_types WHERE status='ignored') GROUP BY lower(i.username)",
        (start.isoformat(), end.isoformat(), cfg.discovery_min_instance_sec))}
    contests = {r["u"]: r["c"] for r in conn.execute(
        "SELECT lower(username) u, COUNT(*) c FROM assessment_contests WHERE status='open' GROUP BY lower(username)")}
    out = []
    for ul in sorted(per):
        e = per[ul]
        p = profiles.get(ul, {})
        sw = 0.0
        for r in conn.execute(
                "SELECT s.start_ts, s.end_ts FROM app_segments s JOIN sessions se ON se.id = s.session_id "
                "WHERE se.username = ? COLLATE NOCASE AND s.start_ts >= ? AND s.start_ts < ? "
                "AND lower(s.window_title) LIKE '%not responding%'", (e["username"], a, b)):
            sw += max(0.0, r["end_ts"] - r["start_ts"])
        out.append({"username": e["username"], "display_name": p.get("display_name") or e["username"],
                    "role": p.get("role") or "", "department": p.get("department") or "",
                    "active_sec": e["active"], "excluded_sec": e["excluded"], "days": len(e["days"]),
                    "runs": runs[ul]["n"] if ul in runs else 0,
                    "processes": runs[ul]["p"] if ul in runs else 0,
                    "software_sec": sw, "last_seen": e["last"], "open_contests": contests.get(ul, 0),
                    "has_profile": ul in profiles and bool(p.get("role"))})
    return out


def processes(conn: sqlite3.Connection, cfg: Config, start: dt.date, end: dt.date) -> list[dict]:
    summary = {r["id"]: r for r in list_types_summary(conn, min_sec=cfg.discovery_min_instance_sec)}
    rows = conn.execute(
        "SELECT process_type_id tid, lower(username) u, active_sec FROM process_instances "
        "WHERE day >= ? AND day <= ? AND active_sec >= ?",
        (start.isoformat(), end.isoformat(), cfg.discovery_min_instance_sec)).fetchall()
    by: dict[int, list] = {}
    for r in rows:
        by.setdefault(r["tid"], []).append(r)
    out = []
    for tid, rs in by.items():
        s = summary.get(tid)
        if not s:
            continue
        out.append({"id": tid, "name": s["name"], "runs": len(rs), "employees": len({r["u"] for r in rs}),
                    "total_sec": sum(r["active_sec"] for r in rs),
                    "median_sec": statistics.median(r["active_sec"] for r in rs),
                    "details_filled": s["filled"], "details_total": s["of"]})
    return sorted(out, key=lambda p: p["name"].lower())     # alphabetical: a catalogue, not a league table


def daily_totals(conn: sqlite3.Connection, end: dt.date, days: int = 14) -> list[dict]:
    start = end - dt.timedelta(days=days - 1)
    a, b = day_bounds(start)[0], day_bounds(end)[1]
    tot: dict[str, dict] = {}
    for s in conn.execute("SELECT se.username u, s.* FROM app_segments s JOIN sessions se ON se.id = s.session_id "
                          "WHERE s.start_ts >= ? AND s.start_ts < ? AND s.excluded = 0", (a, b)):
        if is_transient(s["app_name"], s["window_title"]):
            continue
        d = dt.date.fromtimestamp(s["start_ts"]).isoformat()
        t = tot.setdefault(d, {"sec": 0.0, "users": set()})
        t["sec"] += max(0.0, s["end_ts"] - s["start_ts"])
        t["users"].add(s["u"].lower())
    return [{"day": (start + dt.timedelta(days=i)).isoformat(),
             "active_sec": tot.get((start + dt.timedelta(days=i)).isoformat(), {}).get("sec", 0.0),
             "employees": len(tot.get((start + dt.timedelta(days=i)).isoformat(), {}).get("users", ()))}
            for i in range(days)]


def attention(h: dict, emps: list[dict], procs: list[dict], conn: sqlite3.Connection, cfg: Config,
              start: dt.date, end: dt.date, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    items: list[dict] = []

    def add(sev: str, text: str, why: str) -> None:
        items.append({"severity": sev, "text": text, "why": why})

    if h["service_heartbeat_age"] is None:
        add("critical", "The recorder service has never reported in.", "No service heartbeat is stored. Run: run.bat status")
    elif not h["service_ok"]:
        add("critical", f"The service heartbeat is {fmt_duration(h['service_heartbeat_age'])} old.",
            f"It should be under {cfg.watchdog_stale_sec * 3} s. Check: sc query AIDWService")
    for ag in h["agents"]:
        if not ag["alive"]:
            add("warning", f"{ag['username']}'s recorder has not reported for {fmt_duration(ag['heartbeat_age'])}.",
                "The service should restart it; if this stays, check the PC.")
    if h["alerts_open"]["critical"]:
        add("critical", f"{h['alerts_open']['critical']} critical alert(s) not acknowledged.", "See the Alerts tab.")
    if h["alerts_open"]["warning"]:
        add("warning", f"{h['alerts_open']['warning']} warning alert(s) not acknowledged.", "See the Alerts tab.")
    for r in conn.execute("SELECT * FROM assessment_contests WHERE status='open' ORDER BY created_at"):
        age = (now - r["created_at"]) / 86400
        if age >= CONTEST_OVERDUE_DAYS:
            add("warning", f"Contest #{r['id']} by {r['username']} has been open {age:.0f} days.",
                "Employees are entitled to a reviewed answer. Resolve it in Performance > Contests.")
    for e in emps:
        if e["software_sec"] >= SOFTWARE_DELAY_ATTENTION_SEC:
            add("info", f"{e['username']}: software was 'Not Responding' for {fmt_duration(e['software_sec'])}.",
                "Likely an application or PC problem, not an employee delay. Ask IT to check.")
        if e["active_sec"] > 0 and e["runs"] == 0:
            add("info", f"{e['username']} has recordings but no process runs yet.",
                "Open the Processes tab and click Analyse, or the runs were all shorter than the minimum.")
        if not e["has_profile"]:
            add("info", f"{e['username']} has no role set.", "Set it in Performance > Employee role so colleagues in "
                "the same role can be compared like with like.")
    for r in conn.execute(
            "SELECT w.name, r.status, r.message, r.started_at FROM workflow_runs r JOIN workflows w ON w.id=r.workflow_id "
            "WHERE r.mode='live' AND r.trigger_kind!='manual' AND r.status IN ('failed','stopped','declined') "
            "AND r.started_at>? ORDER BY r.started_at DESC LIMIT 5", (now - 3 * 86400,)):
        add("warning", f"Scheduled workflow '{r['name']}' {r['status']}.",
            f"{(r['message'] or '')[:150]} See: run.bat workflow log \"{r['name']}\". It is never retried automatically.")
    unconfirmed = conn.execute(
        "SELECT COUNT(*) c FROM process_types t WHERE t.app IS NOT NULL AND t.status='auto' AND EXISTS "
        "(SELECT 1 FROM process_instances i WHERE i.process_type_id=t.id AND i.active_sec >= ?)",
        (cfg.discovery_min_instance_sec,)).fetchone()["c"]
    if unconfirmed:
        add("info", f"{unconfirmed} process group(s) were named automatically and not yet confirmed.",
            "Open Process groups once: confirm or rename, merge duplicates, ignore what is not a business "
            "process. It then applies to every run.")
    for p in procs:
        if p["details_filled"] == 0:
            add("info", f"Process '{p['name']}' has no details written.",
                "Documentation > Edit details (objective, inputs, rules...). It cannot be filled automatically.")
    return items


def build(conn: sqlite3.Connection, cfg: Config, kind: str, any_day: dt.date, *, db_file: Path | None = None,
          screenshots_dir: Path | None = None, now: float | None = None) -> dict:
    start, end = period_bounds(kind, any_day)
    h = health(conn, cfg, db_file, screenshots_dir, now)
    emps = employees(conn, cfg, start, end)
    procs = processes(conn, cfg, start, end)
    audit = [{"ts": r["ts"], "actor": r["actor"], "action": r["action"], "detail": r["detail"] or ""}
             for r in conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 25")]
    open_contests = conn.execute("SELECT COUNT(*) c FROM assessment_contests WHERE status='open'").fetchone()["c"]
    return {
        "kind": kind, "start": start.isoformat(), "end": end.isoformat(), "health": h,
        "totals": {"employees": len(emps), "active_sec": sum(e["active_sec"] for e in emps),
                   "excluded_sec": sum(e["excluded_sec"] for e in emps), "runs": sum(e["runs"] for e in emps),
                   "processes": len(procs), "open_contests": open_contests,
                   "software_sec": sum(e["software_sec"] for e in emps)},
        "employees": emps, "processes": procs, "daily": daily_totals(conn, end),
        "attention": attention(h, emps, procs, conn, cfg, start, end, now), "audit": audit,
        "notes": ["Employees are listed alphabetically. This page has no score or ranking and is not for "
                  "disciplinary or pay decisions.",
                  "Active time is time in non-private, non-system windows with recent input."],
    }


def acknowledge_alerts(conn: sqlite3.Connection, actor: str, alert_id: int | None = None) -> int:
    """Acknowledge one alert (or all when alert_id is None). Audited. Returns how many changed."""
    if alert_id is None:
        cur = conn.execute("UPDATE alerts SET acknowledged = 1 WHERE acknowledged = 0")
    else:
        cur = conn.execute("UPDATE alerts SET acknowledged = 1 WHERE id = ? AND acknowledged = 0", (alert_id,))
    conn.commit()
    if cur.rowcount:
        log_action(conn, actor, "alerts_acknowledged", {"id": alert_id if alert_id else "all", "count": cur.rowcount})
    return cur.rowcount


def to_text(d: dict) -> str:
    """Plain-text version for `run.bat dashboard`."""
    h, t = d["health"], d["totals"]
    L = [f"DASHBOARD - {d['kind']} {d['start']} to {d['end']}", "",
         "ATTENTION" if d["attention"] else "ATTENTION: nothing needs attention"]
    for i in d["attention"]:
        L.append(f"  [{i['severity']}] {i['text']}  ({i['why']})")
    hb = "never" if h["service_heartbeat_age"] is None else f"{h['service_heartbeat_age']:.0f}s ago"
    L += ["", "HEALTH", f"  Service heartbeat: {hb}   Agents running: {len(h['agents'])}   "
          f"Open alerts: {sum(h['alerts_open'].values())}   Screenshots stored: {h['screenshots']}",
          "", "THIS PERIOD",
          f"  {t['employees']} employee(s), active {fmt_duration(t['active_sec'])}, {t['runs']} process runs, "
          f"{t['processes']} process(es), {t['open_contests']} open contest(s)", "", "EMPLOYEES (alphabetical)"]
    for e in d["employees"]:
        L.append(f"  {e['username']:<16} active {fmt_duration(e['active_sec']):>9}  days {e['days']}  runs {e['runs']:<4} "
                 f"software delay {fmt_duration(e['software_sec'])}")
    L += ["", "PROCESSES (alphabetical)"]
    for p in d["processes"]:
        L.append(f"  {p['name'][:40]:<40} runs {p['runs']:<4} employees {p['employees']}  "
                 f"details {p['details_filled']}/{p['details_total']}")
    return "\n".join(L)


def to_json(d: dict) -> str:
    return json.dumps(d, indent=2, default=str)
