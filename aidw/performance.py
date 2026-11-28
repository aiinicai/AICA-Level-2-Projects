"""Employee performance intelligence (Stage 5) - explainable, reviewable, contestable.

PRINCIPLES (from the product brief)
  * Keyboard/mouse activity is never productivity by itself. It is used only to tell
    what KIND of work a process is (data entry vs reading/review) so that expected
    pauses are judged fairly.
  * No single score and no ranking of employees. Every indicator is shown with its
    evidence, a data-confidence level, and a plain statement of how it was computed.
  * Too little data = no conclusion ("insufficient data"), never a guess.
  * Software delays ("Not Responding" windows) are separated from employee-controlled
    time and are removed from processing-time comparisons.
  * Accuracy and rework cannot be seen on screen; they come only from review records an
    administrator enters. Without them the report says "not measured".
  * Output is a draft for human review. Nothing here decides discipline or pay, and
    employees can contest any item (assessment_contests).

BENCHMARKS come from observed data: other employees' runs of the same process
(same role when enough colleagues share it) over the trailing `perf_benchmark_days`,
and the employee's own previous period. No outside targets are assumed.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import statistics
import time
from collections import Counter
from dataclasses import dataclass, field

from .audit import log_action
from .config import Config
from .discovery import is_transient, normalise_key
from .viewer.queries import day_bounds, fmt_duration

# Expected share of a task that may be pauses (>= the recorder's idle threshold),
# by kind of work. INITIAL JUDGEMENT - shown in every report and tunable after review.
PAUSE_FLOOR = {"data entry": 0.10, "mixed": 0.20, "review / reading": 0.30}
ENTRY_INPUTS_PER_MIN = 20.0
MIXED_INPUTS_PER_MIN = 5.0
LIMITS = [
    "Runs are groups of related window activity; whether a task was finished correctly is not visible on screen.",
    "Accuracy and rework are reported only from review records entered by an administrator.",
    "A pause means no keyboard or mouse input for at least the recorder's idle threshold; its cause (thinking, a call, "
    "a colleague, waiting on another person) is not known.",
    "Software delay is detected only when Windows marks a window 'Not Responding'.",
    "Comparisons use only runs of the same process by colleagues (same role when enough colleagues share it) - "
    "differences can reflect different cases, not different effort.",
    "Employees are never ranked and no overall score is produced.",
]


# ------------------------------------------------------------------ periods
def period_bounds(kind: str, day: dt.date) -> tuple[dt.date, dt.date]:
    if kind == "week":
        start = day - dt.timedelta(days=day.weekday())
        return start, start + dt.timedelta(days=6)
    if kind == "month":
        start = day.replace(day=1)
        nxt = (start + dt.timedelta(days=32)).replace(day=1)
        return start, nxt - dt.timedelta(days=1)
    raise ValueError("period must be 'week' or 'month'")


def previous_period(kind: str, start: dt.date) -> tuple[dt.date, dt.date]:
    return period_bounds(kind, start - dt.timedelta(days=1))


# -------------------------------------------------------------------- stats
def percentile(vals: list[float], p: float) -> float:
    s = sorted(vals)
    k = (len(s) - 1) * p
    f = int(k)
    c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def confidence(n: int, cfg: Config) -> str:
    if n < cfg.perf_min_runs:
        return "insufficient"
    return "low" if n < 6 else "medium" if n < 15 else "high"


# --------------------------------------------------------------------- runs
@dataclass
class Run:
    id: int
    user: str
    user_l: str
    day: dt.date
    type_id: int
    type_name: str
    active: float
    pause: float
    nr: float                 # seconds in 'Not Responding' windows (software delay)
    interrupted: float
    switches: int
    inputs: int
    contexts: frozenset[str]
    confidence: float

    @property
    def work(self) -> float:
        """Processing time excluding software delay (not the employee's doing)."""
        return max(0.0, self.active - self.nr)

    @property
    def pause_ratio(self) -> float:
        total = self.active + self.pause
        return self.pause / total if total > 0 else 0.0

    @property
    def density(self) -> float:
        return self.inputs / (self.active / 60.0) if self.active > 0 else 0.0


def _idle_intervals(conn, a: float, b: float) -> dict[str, list[tuple[float, float]]]:
    rows = conn.execute(
        "SELECT lower(se.username) u, e.session_id sid, e.ts, e.type FROM events e "
        "JOIN sessions se ON se.id = e.session_id WHERE e.type IN ('idle_start','idle_end') "
        "AND e.ts >= ? AND e.ts <= ? ORDER BY e.session_id, e.ts", (a - 86400, b + 86400)).fetchall()
    out: dict[str, list[tuple[float, float]]] = {}
    open_start: dict[int, float] = {}
    for r in rows:
        if r["type"] == "idle_start":
            open_start[r["sid"]] = r["ts"]
        elif r["sid"] in open_start:
            out.setdefault(r["u"], []).append((open_start.pop(r["sid"]), r["ts"]))
    return out


def load_runs(conn: sqlite3.Connection, d1: dt.date, d2: dt.date, min_sec: float,
              username: str | None = None) -> list[Run]:
    a, b = day_bounds(d1)[0], day_bounds(d2)[1]
    sql = ("SELECT i.*, t.name type_name FROM process_instances i JOIN process_types t "
           "ON t.id = i.process_type_id WHERE i.day >= ? AND i.day <= ? AND i.active_sec >= ? "
           "AND t.status <> 'ignored'")
    params: list = [d1.isoformat(), d2.isoformat(), min_sec]
    if username:
        sql += " AND i.username = ? COLLATE NOCASE"
        params.append(username)
    inst = conn.execute(sql, params).fetchall()
    if not inst:
        return []
    segs: dict[int, list[sqlite3.Row]] = {}
    for s in conn.execute(
            "SELECT l.instance_id iid, l.weight w, s.* FROM process_instance_segments l "
            "JOIN app_segments s ON s.id = l.segment_id JOIN process_instances i ON i.id = l.instance_id "
            "WHERE i.day >= ? AND i.day <= ?", (d1.isoformat(), d2.isoformat())):
        segs.setdefault(s["iid"], []).append(s)
    idle = _idle_intervals(conn, a, b)
    runs: list[Run] = []
    for r in inst:
        ul = r["username"].lower()
        pause = sum(max(0.0, min(r["end_ts"], e) - max(r["start_ts"], s)) for s, e in idle.get(ul, []))
        ss = segs.get(r["id"], [])
        nr = sum(max(0.0, min(s["end_ts"], r["end_ts"]) - max(s["start_ts"], r["start_ts"])) for s in ss
                 if "not responding" in (s["window_title"] or "").lower())
        inputs = round(sum(((s["click_count"] or 0) + (s["key_count"] or 0)) * s["w"] for s in ss))
        ctxs = frozenset(normalise_key(k) for k in json.loads(r["contexts"]))
        runs.append(Run(r["id"], r["username"], ul, dt.date.fromisoformat(r["day"]),
                        r["process_type_id"], r["type_name"], r["active_sec"], pause, nr,
                        r["interrupted_sec"], r["switches"], inputs, ctxs, r["confidence"]))
    return runs


# ------------------------------------------------------- people, quality, contests
def set_profile(conn, username: str, *, display_name: str = "", role: str = "",
                department: str = "", actor: str = "admin") -> None:
    username = username.strip()
    if not username:
        raise ValueError("Username is required.")
    for label, v in (("display name", display_name), ("role", role), ("department", department)):
        if len(v) > 80:
            raise ValueError(f"The {label} is too long (max 80 characters).")
    conn.execute(
        "INSERT INTO employee_profiles(username, display_name, role, department, updated_by, updated_at)"
        " VALUES (?,?,?,?,?,?) ON CONFLICT(username) DO UPDATE SET display_name=excluded.display_name,"
        " role=excluded.role, department=excluded.department, updated_by=excluded.updated_by,"
        " updated_at=excluded.updated_at",
        (username, display_name.strip(), role.strip(), department.strip(), actor, time.time()))
    conn.commit()
    log_action(conn, actor, "employee_profile_saved", {"username": username, "role": role.strip(),
                                                       "department": department.strip()})


def get_profiles(conn) -> dict[str, dict]:
    return {r["username"].lower(): dict(r) for r in conn.execute("SELECT * FROM employee_profiles")}


def add_quality_record(conn, username: str, d1: dt.date, d2: dt.date, items_checked: int,
                       errors_found: int, rework_items: int = 0, process_type_id: int | None = None,
                       note: str = "", actor: str = "admin") -> int:
    if d2 < d1:
        raise ValueError("The end date is before the start date.")
    if items_checked <= 0:
        raise ValueError("Items checked must be more than zero.")
    if not 0 <= errors_found <= items_checked:
        raise ValueError("Errors found must be between 0 and the number of items checked.")
    if not 0 <= rework_items <= items_checked:
        raise ValueError("Rework items must be between 0 and the number of items checked.")
    cur = conn.execute(
        "INSERT INTO quality_records(username, process_type_id, period_start, period_end, items_checked,"
        " errors_found, rework_items, note, entered_by, entered_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (username.strip(), process_type_id, d1.isoformat(), d2.isoformat(), items_checked,
         errors_found, rework_items, note.strip()[:500], actor, time.time()))
    conn.commit()
    log_action(conn, actor, "quality_record_added", {"username": username, "items": items_checked,
                                                     "errors": errors_found})
    return int(cur.lastrowid)


def add_contest(conn, username: str, kind: str, period_start: dt.date, subject: str, comment: str,
                actor: str) -> int:
    if not comment.strip():
        raise ValueError("Please say what you disagree with.")
    if not subject.strip():
        raise ValueError("Please say which item is contested.")
    cur = conn.execute(
        "INSERT INTO assessment_contests(username, period_kind, period_start, subject, comment,"
        " created_by, created_at) VALUES (?,?,?,?,?,?,?)",
        (username.strip(), kind, period_start.isoformat(), subject.strip()[:200],
         comment.strip()[:1000], actor, time.time()))
    conn.commit()
    log_action(conn, actor, "assessment_contested", {"username": username, "subject": subject})
    return int(cur.lastrowid)


def resolve_contest(conn, contest_id: int, status: str, note: str, actor: str) -> None:
    if status not in ("upheld", "adjusted", "withdrawn"):
        raise ValueError("Resolution must be upheld, adjusted or withdrawn.")
    if not note.strip():
        raise ValueError("A resolution note is required so the decision can be reviewed.")
    row = conn.execute("SELECT status FROM assessment_contests WHERE id=?", (contest_id,)).fetchone()
    if row is None:
        raise ValueError(f"No contest with id {contest_id}.")
    if row["status"] != "open":
        raise ValueError("This contest has already been resolved.")
    conn.execute("UPDATE assessment_contests SET status=?, resolved_by=?, resolved_at=?, "
                 "resolution_note=? WHERE id=?", (status, actor, time.time(), note.strip()[:1000], contest_id))
    conn.commit()
    log_action(conn, actor, "contest_resolved", {"id": contest_id, "status": status})


def list_contests(conn, username: str | None = None, status: str | None = None) -> list[sqlite3.Row]:
    sql, params = "SELECT * FROM assessment_contests WHERE 1=1", []
    if username:
        sql += " AND username = ? COLLATE NOCASE"
        params.append(username)
    if status:
        sql += " AND status = ?"
        params.append(status)
    return conn.execute(sql + " ORDER BY created_at DESC", params).fetchall()


# --------------------------------------------------------------- the assessment
def _work_type(density: float) -> str:
    return ("data entry" if density >= ENTRY_INPUTS_PER_MIN
            else "mixed" if density >= MIXED_INPUTS_PER_MIN else "review / reading")


def _status_vs(ratio: float, band: float) -> str:
    return "faster" if ratio < 1 - band else "slower" if ratio > 1 + band else "similar"


def assess(conn: sqlite3.Connection, cfg: Config, username: str, kind: str, any_day: dt.date) -> dict:
    """Full explainable assessment of one employee for one week or month (a plain dict)."""
    start, end = period_bounds(kind, any_day)
    pstart, pend = previous_period(kind, start)
    ul = username.lower()
    min_sec = cfg.discovery_min_instance_sec
    window_from = min(end - dt.timedelta(days=cfg.perf_benchmark_days), pstart)
    window = load_runs(conn, window_from, end, min_sec)
    cur = [r for r in window if r.user_l == ul and start <= r.day <= end]
    prev = [r for r in window if r.user_l == ul and pstart <= r.day <= pend]
    profiles = get_profiles(conn)
    me = profiles.get(ul, {})
    role = (me.get("role") or "").strip()

    # time totals from raw segments (independent of grouping)
    a, b = day_bounds(start)[0], day_bounds(end)[1]
    active = excluded = transient = 0.0
    days_present: set[str] = set()
    for s in conn.execute(
            "SELECT s.* FROM app_segments s JOIN sessions se ON se.id = s.session_id "
            "WHERE se.username = ? COLLATE NOCASE AND s.start_ts >= ? AND s.start_ts < ?", (username, a, b)):
        dur = max(0.0, s["end_ts"] - s["start_ts"])
        days_present.add(dt.date.fromtimestamp(s["start_ts"]).isoformat())
        if s["excluded"]:
            excluded += dur
        elif is_transient(s["app_name"], s["window_title"]):
            transient += dur
        else:
            active += dur

    procs: list[dict] = []
    obs: dict[str, list[dict]] = {k: [] for k in ("strengths", "bottlenecks", "training",
                                                  "improvements", "automation")}

    def note(group: str, text: str, evidence: str) -> None:
        obs[group].append({"text": text, "evidence": evidence})

    ratios: list[tuple[float, int]] = []
    for tid in sorted({r.type_id for r in cur}):
        mine = [r for r in cur if r.type_id == tid]
        name = mine[0].type_name
        others = [r for r in window if r.type_id == tid and r.user_l != ul]
        scope = "all colleagues"
        peers = others
        if role:
            same = [r for r in others if (profiles.get(r.user_l, {}).get("role") or "").strip() == role]
            if (len({r.user_l for r in same}) >= cfg.perf_min_peer_employees
                    and len(same) >= cfg.perf_min_peer_runs):
                peers, scope = same, f"colleagues with role '{role}'"
        peer_emps = len({r.user_l for r in peers})
        peer_ok = peer_emps >= cfg.perf_min_peer_employees and len(peers) >= cfg.perf_min_peer_runs
        my_med = statistics.median(r.work for r in mine)
        entry: dict = {"type_id": tid, "name": name, "runs": len(mine), "confidence": confidence(len(mine), cfg),
                       "median_sec": my_med, "software_sec": sum(r.nr for r in mine)}

        # benchmark vs colleagues
        peer: dict = {"scope": scope, "colleagues": peer_emps, "runs": len(peers), "status": "insufficient data"}
        if len(mine) >= cfg.perf_min_runs and peer_ok:
            pmed = statistics.median(r.work for r in peers)
            if pmed > 0:
                ratio = my_med / pmed
                peer.update(median_sec=pmed, p25=percentile([r.work for r in peers], .25),
                            p75=percentile([r.work for r in peers], .75), ratio=ratio,
                            status=_status_vs(ratio, cfg.perf_similar_band))
                ratios.append((ratio, len(mine)))
        entry["peer"] = peer

        # own trend vs previous period
        before = [r for r in prev if r.type_id == tid]
        own: dict = {"status": "insufficient data", "prev_runs": len(before)}
        if len(mine) >= cfg.perf_min_runs and len(before) >= cfg.perf_min_runs:
            pm = statistics.median(r.work for r in before)
            if pm > 0:
                change = (my_med - pm) / pm
                own.update(prev_median_sec=pm, change=change,
                           status="improving" if change <= -cfg.perf_similar_band
                           else "slower" if change >= cfg.perf_similar_band else "steady")
        entry["own"] = own

        # pauses judged against what is normal for this kind of work
        all_t = [r for r in window if r.type_id == tid]
        wtype = _work_type(statistics.median(r.density for r in all_t))
        floor = PAUSE_FLOOR[wtype]
        peer_ratio = percentile([r.pause_ratio for r in peers], .75) if peer_ok else 0.0
        expected = max(floor, peer_ratio)
        my_ratio = (sum(r.pause for r in mine) / max(1.0, sum(r.active + r.pause for r in mine)))
        entry["pause"] = {"work_type": wtype, "ratio": my_ratio, "expected": expected,
                          "flagged": len(mine) >= cfg.perf_min_runs and my_ratio > expected + cfg.perf_pause_margin,
                          "total_sec": sum(r.pause for r in mine)}

        # adherence to the usual method
        sets = Counter(r.contexts for r in all_t)
        dominant, _ = sets.most_common(1)[0]
        entry["adherence"] = None
        if len(dominant) >= 2 and len(mine) >= cfg.perf_min_runs:
            entry["adherence"] = sum(1 for r in mine if r.contexts == dominant) / len(mine)
        entry["avg_switches"] = statistics.fmean(r.switches for r in mine)
        entry["avg_interrupted_share"] = (sum(r.interrupted for r in mine)
                                          / max(1.0, sum(r.active for r in mine)))
        procs.append(entry)

        # ---- observations, each with its evidence
        ev_peer = (f"median {fmt_duration(my_med)} vs {fmt_duration(peer.get('median_sec', 0))} for "
                   f"{scope} ({len(mine)} of your runs, {len(peers)} colleague runs)")
        if peer["status"] == "faster" and confidence(len(mine), cfg) != "low":
            note("strengths", f"Faster than colleagues on {name}.", ev_peer)
        if own["status"] == "improving":
            note("strengths", f"Time on {name} improved by {abs(own['change']):.0%} compared with the previous period.",
                 f"median {fmt_duration(my_med)} now vs {fmt_duration(own['prev_median_sec'])} before")
        if entry["adherence"] is not None and entry["adherence"] >= 0.9 and len(mine) >= 5:
            note("strengths", f"Consistent method on {name}.", f"{entry['adherence']:.0%} of runs follow the usual sequence")
        if peer["status"] == "slower" and confidence(len(mine), cfg) != "low":
            note("bottlenecks", f"Takes longer than colleagues on {name}.", ev_peer)
            note("training", f"Review how {name} is done (shortcuts, templates, tool knowledge) and compare the "
                 "method with colleagues who complete it faster.", ev_peer)
        if own["status"] == "slower":
            note("bottlenecks", f"{name} is taking longer than in the previous period.",
                 f"median {fmt_duration(my_med)} now vs {fmt_duration(own['prev_median_sec'])} before")
        if entry["pause"]["flagged"]:
            note("bottlenecks", f"Longer pauses than usual during {name} (cause not known).",
                 f"pauses were {my_ratio:.0%} of task time; normal for {wtype} work here is about {expected:.0%}")
        if entry["adherence"] is not None and entry["adherence"] < 0.6:
            note("training", f"Steps for {name} vary between runs - refresh the documented procedure.",
                 f"only {entry['adherence']:.0%} of runs follow the usual sequence")
        if entry["software_sec"] >= 120:
            note("improvements", f"Software was 'Not Responding' for {fmt_duration(entry['software_sec'])} during {name}. "
                 "Ask IT to check the application or the PC - this is not an employee delay.",
                 "window title marked 'Not Responding' by Windows")
        if entry["avg_interrupted_share"] >= 0.5 and len(mine) >= cfg.perf_min_runs:
            note("improvements", f"{name} is frequently interrupted by other work.",
                 f"time in other windows during runs was {entry['avg_interrupted_share']:.0%} of the task time")
        if entry["avg_switches"] >= 8 and len(mine) >= cfg.perf_min_runs:
            note("automation", f"{name}: repeated manual switching between windows (about "
                 f"{entry['avg_switches']:.0f} per run) - possible manual data transfer worth automating.",
                 f"{len(mine)} runs in the period")
        times = [r.work for r in mine]
        if (len(mine) >= 10 and statistics.median(times) > 0 and
                (percentile(times, .75) - percentile(times, .25)) / statistics.median(times) < 0.3
                and statistics.median(r.density for r in mine) >= ENTRY_INPUTS_PER_MIN):
            note("automation", f"{name} is frequent, regular and input-heavy - a candidate for automation.",
                 f"{len(mine)} runs with very similar durations")

    total_sw = sum(r.nr for r in cur)
    qual = _quality(conn, username, start, end)

    indicators = [
        {"key": "active_time", "label": "Active work time", "value": fmt_duration(active),
         "context": f"on {len(days_present)} day(s); average {fmt_duration(active / max(1, len(days_present)))} per day",
         "confidence": "n/a", "how": "Time in non-private, non-system windows with input within the idle threshold."},
        {"key": "runs", "label": "Process runs observed", "value": str(len(cur)),
         "context": f"across {len({r.type_id for r in cur})} process(es)", "confidence": "n/a",
         "how": "Groups of related window activity of at least "
                f"{cfg.discovery_min_instance_sec} s. Completion/correctness is not visible on screen."},
        {"key": "speed", "label": "Typical processing time vs colleagues",
         **_speed(ratios, cfg), "how": "For each process, your median time divided by colleagues' median; "
         "combined weighted by number of runs. Software delay removed."},
        {"key": "pauses", "label": "Pauses during tasks",
         "value": fmt_duration(sum(r.pause for r in cur)),
         "context": f"{sum(1 for p in procs if p['pause']['flagged'])} process(es) above the normal level",
         "confidence": "n/a", "how": "No input for at least the idle threshold while a task was open; "
         "compared with a normal level learned from the data and the kind of work."},
        {"key": "software", "label": "Software delay ('Not Responding')", "value": fmt_duration(total_sw),
         "context": "not counted against the employee", "confidence": "n/a",
         "how": "Time in windows Windows marked 'Not Responding'."},
        {"key": "excluded", "label": "Private / excluded time", "value": fmt_duration(excluded),
         "context": "never analysed", "confidence": "n/a",
         "how": "Windows excluded for privacy (banking, passwords...). Only the time is known."},
    ]
    return {
        "username": username, "display_name": me.get("display_name") or username,
        "role": role, "department": me.get("department") or "",
        "kind": kind, "start": start.isoformat(), "end": end.isoformat(),
        "previous": [pstart.isoformat(), pend.isoformat()],
        "totals": {"active_sec": active, "excluded_sec": excluded, "transient_sec": transient,
                   "days_present": len(days_present), "runs": len(cur), "software_sec": total_sw,
                   "pause_sec": sum(r.pause for r in cur)},
        "indicators": indicators, "processes": procs, "observations": obs, "quality": qual,
        "contests": [dict(c) for c in conn.execute(
            "SELECT * FROM assessment_contests WHERE username = ? COLLATE NOCASE AND period_kind = ? "
            "AND period_start = ? ORDER BY created_at", (username, kind, start.isoformat()))],
        "limits": LIMITS,
        "parameters": {"benchmark_days": cfg.perf_benchmark_days, "min_runs": cfg.perf_min_runs,
                       "min_peer_employees": cfg.perf_min_peer_employees,
                       "min_peer_runs": cfg.perf_min_peer_runs, "similar_band": cfg.perf_similar_band,
                       "pause_margin": cfg.perf_pause_margin, "pause_floor": PAUSE_FLOOR},
    }


def _speed(ratios: list[tuple[float, int]], cfg: Config) -> dict:
    if not ratios:
        return {"value": "insufficient data", "context": "not enough runs of shared processes to compare",
                "confidence": "insufficient"}
    n = sum(w for _, w in ratios)
    idx = sum(r * w for r, w in ratios) / n
    pct = abs(1 - idx)
    word = ("about the same as" if abs(1 - idx) < cfg.perf_similar_band
            else f"{pct:.0%} {'faster' if idx < 1 else 'slower'} than")
    return {"value": f"{idx:.2f}x", "context": f"{word} colleagues across {len(ratios)} process(es), {n} runs",
            "confidence": confidence(n, cfg)}


def _quality(conn, username: str, start: dt.date, end: dt.date) -> dict:
    rows = conn.execute(
        "SELECT * FROM quality_records WHERE username = ? COLLATE NOCASE AND period_start <= ? "
        "AND period_end >= ?", (username, end.isoformat(), start.isoformat())).fetchall()
    if not rows:
        return {"measured": False, "note": "Not measured - no review records have been entered for this period."}
    items = sum(r["items_checked"] for r in rows)
    errors = sum(r["errors_found"] for r in rows)
    rework = sum(r["rework_items"] for r in rows)
    return {"measured": True, "items": items, "errors": errors, "rework": rework,
            "accuracy": 1 - errors / items, "rework_rate": rework / items,
            "reliable": items >= 20, "records": len(rows),
            "note": ("Based on reviewer records." if items >= 20 else
                     "Fewer than 20 items checked - too few to draw a conclusion.")}


def save_report_record(conn, assessment: dict, actor: str, files: list[str]) -> int:
    cur = conn.execute(
        "INSERT INTO performance_reports(username, period_kind, period_start, period_end, generated_by,"
        " generated_at, summary, files) VALUES (?,?,?,?,?,?,?,?)",
        (assessment["username"], assessment["kind"], assessment["start"], assessment["end"], actor,
         time.time(), json.dumps(assessment, default=str), json.dumps(files)))
    conn.commit()
    log_action(conn, actor, "performance_report_generated",
               {"username": assessment["username"], "period": f"{assessment['start']}..{assessment['end']}"})
    return int(cur.lastrowid)
