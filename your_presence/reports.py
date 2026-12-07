"""Reporting, compliance and trend analytics for Your Presence.

Working week & compliance policy
--------------------------------
The organisation works a 5-day week (Mon-Fri); Saturday and Sunday are weekly
offs (``WEEKLY_OFF``) - nobody can check in on them and they never count.
Every employee must Work from Office (WFO) at least ``MIN_WFO_PER_WEEK`` days
in each Monday-Friday work week. Working days covered by Sick leave, Leave or
Holiday reduce what is required, so a week with 4 days of leave needs only 1
WFO day and a fully-absent week needs none. Unmarked days do NOT reduce the
requirement. Only completed weeks are judged (the running week is shown as
"in progress"). A week is counted in the month that contains its Thursday,
so every week belongs to exactly one month.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

MIN_WFO_PER_WEEK = 2
# 5-day working week: Saturday (5) and Sunday (6) are weekly offs.
WEEKLY_OFF = {5, 6}
WORKDAYS_PER_WEEK = 7 - len(WEEKLY_OFF)

# Teams every employee belongs to (stored in employees.department)
TEAMS = ["Sales", "Accounts & Finance", "Commercial", "Quality", "Production"]
TEAM_COLORS = {"Sales": "#2563eb", "Accounts & Finance": "#059669", "Commercial": "#d97706",
               "Quality": "#db2777", "Production": "#7c3aed"}

TYPES = [
    # code, label, colour, icon
    ("WFO", "Work from Office", "#4f46e5", "building"),
    ("WFH", "Work from Home", "#0d9488", "home"),
    ("SL", "Sick Leave", "#e11d48", "pulse"),
    ("LV", "Leave", "#f59e0b", "plane"),
    ("HOL", "Holiday", "#8b5cf6", "star"),
]
TYPE_CODES = [t[0] for t in TYPES]
TYPE_META = {c: {"code": c, "label": l, "color": col, "icon": i} for c, l, col, i in TYPES}
ABSENCE_TYPES = {"SL", "LV", "HOL"}
NOT_MARKED = {"code": "NM", "label": "Not marked", "color": "#94a3b8", "icon": "dash"}
WEEKLY_OFF_META = {"code": "OFF", "label": "Weekly off", "color": "#94a3b8", "icon": "moon"}


# --------------------------------------------------------------------------- dates
def today():
    return date.today()


def iso(d):
    return d.isoformat()


def month_bounds(ym):
    y, m = map(int, ym.split("-"))
    start = date(y, m, 1)
    nxt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
    return start, nxt - timedelta(days=1)


def month_key(d):
    return f"{d.year:04d}-{d.month:02d}"


def month_label(ym):
    y, m = map(int, ym.split("-"))
    return date(y, m, 1).strftime("%b %Y")


def shift_month(ym, delta):
    y, m = map(int, ym.split("-"))
    idx = y * 12 + (m - 1) + delta
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


def week_start(d):
    return d - timedelta(days=d.weekday())


def daterange(start, end):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def is_workday(d):
    return d.weekday() not in WEEKLY_OFF


def step_workday(d, step=1):
    """Next (step=1) or previous (step=-1) working day after d."""
    d += timedelta(days=step)
    while not is_workday(d):
        d += timedelta(days=step)
    return d


def last_workday(upto=None):
    d = upto or today()
    return d if is_workday(d) else step_workday(d, -1)


def weekdays_between(start, end):
    """Number of working days (weekly offs excluded) in [start, end]."""
    return sum(1 for d in daterange(start, end) if is_workday(d))


# --------------------------------------------------------------------------- queries
def employees(conn, include_inactive=False, dept=None, emp_id=None):
    sql = "SELECT * FROM employees WHERE role='employee'"
    args = []
    if not include_inactive:
        sql += " AND active=1"
    if dept:
        sql += " AND department=?"
        args.append(dept)
    if emp_id:
        sql += " AND id=?"
        args.append(emp_id)
    return conn.execute(sql + " ORDER BY name", args).fetchall()


def departments(conn):
    """Teams in use, in the official TEAMS order (any extra legacy names last)."""
    rows = conn.execute(
        "SELECT DISTINCT department FROM employees WHERE role='employee' ORDER BY department"
    ).fetchall()
    used = [r[0] for r in rows if r[0]]
    return [t for t in TEAMS if t in used] + [t for t in used if t not in TEAMS]


teams = departments


def records(conn, start, end, emp_id=None, dept=None):
    sql = (
        "SELECT a.emp_id, a.day, a.type, a.note, a.marked_at, a.marked_by "
        "FROM attendance a JOIN employees e ON e.id=a.emp_id "
        "WHERE e.role='employee' AND e.active=1 AND a.day BETWEEN ? AND ?"
    )
    args = [iso(start), iso(end)]
    # weekly offs never count: sqlite %w is 0=Sunday..6=Saturday
    off = sorted(str((wd + 1) % 7) for wd in WEEKLY_OFF)
    if off:
        sql += f" AND strftime('%w', a.day) NOT IN ({','.join('?' * len(off))})"
        args += off
    if emp_id:
        sql += " AND a.emp_id=?"
        args.append(emp_id)
    if dept:
        sql += " AND e.department=?"
        args.append(dept)
    return conn.execute(sql + " ORDER BY a.day", args).fetchall()


def records_by_day(conn, emp_id, start, end):
    return {r["day"]: r for r in records(conn, start, end, emp_id=emp_id)}


# --------------------------------------------------------------------------- summaries
def daily_snapshot(conn, day, dept=None):
    emps = employees(conn, dept=dept)
    if not is_workday(day):
        return {"total": len(emps), "counts": {c: 0 for c in TYPE_CODES}, "not_marked": 0,
                "rows": [{"emp": e, "type": "OFF", "marked_at": ""} for e in emps], "off": True}
    recs = {r["emp_id"]: r for r in records(conn, day, day, dept=dept)}
    counts = Counter(r["type"] for r in recs.values())
    rows = []
    for e in emps:
        r = recs.get(e["id"])
        rows.append({"emp": e, "type": r["type"] if r else "NM",
                     "marked_at": r["marked_at"][11:16] if r else ""})
    return {
        "total": len(emps),
        "counts": {c: counts.get(c, 0) for c in TYPE_CODES},
        "not_marked": len(emps) - len(recs),
        "rows": rows,
        "off": False,
    }


def employee_summary(conn, start, end, dept=None, emp_id=None):
    """One row per employee: counts per type, unmarked working days, WFO share."""
    end = min(end, today())
    emps = employees(conn, dept=dept, emp_id=emp_id)
    by_emp = defaultdict(Counter)
    for r in records(conn, start, end, dept=dept, emp_id=emp_id):
        by_emp[r["emp_id"]][r["type"]] += 1
    wd = weekdays_between(start, end) if start <= end else 0
    out = []
    for e in emps:
        c = by_emp[e["id"]]
        worked = c["WFO"] + c["WFH"]
        out.append({
            "emp": e,
            "counts": {code: c.get(code, 0) for code in TYPE_CODES},
            "marked": sum(c.values()),
            "not_marked": max(0, wd - sum(c.values())),
            "wfo_pct": round(100 * c["WFO"] / worked) if worked else 0,
        })
    return out


def totals(rows):
    t = {code: sum(r["counts"][code] for r in rows) for code in TYPE_CODES}
    t["NM"] = sum(r["not_marked"] for r in rows)
    worked = t["WFO"] + t["WFH"]
    t["wfo_pct"] = round(100 * t["WFO"] / worked) if worked else 0
    return t


def department_summary(conn, start, end):
    rows = employee_summary(conn, start, end)
    by_dept = defaultdict(list)
    for r in rows:
        by_dept[r["emp"]["department"]].append(r)
    order = {t: i for i, t in enumerate(TEAMS)}
    return [{"dept": d, "headcount": len(rs), "totals": totals(rs)}
            for d, rs in sorted(by_dept.items(), key=lambda kv: (order.get(kv[0], 99), kv[0]))]


def team_overview(conn, ym):
    """One card per team for month `ym`: headcount, totals, compliance %, defaulters."""
    ms, me_ = month_bounds(ym)
    summary = {d["dept"]: d for d in department_summary(conn, ms, me_)}
    comp = compliance(conn, [ym])
    team_of = {e["id"]: e["department"] for e in employees(conn)}
    weeks, people = defaultdict(list), Counter()
    for eid, per_month in comp.items():
        ws = per_month[ym]
        weeks[team_of[eid]].extend(ws)
        if any(w["default"] for w in ws):
            people[team_of[eid]] += 1
    out = []
    for t in departments(conn):
        tw = weeks[t]
        s = summary.get(t, {"headcount": 0, "totals": totals([])})
        out.append({"team": t, "color": TEAM_COLORS.get(t, "#64748b"), "headcount": s["headcount"],
                    "totals": s["totals"], "defaulters": people[t],
                    "compliance": round(100 * sum(not w["default"] for w in tw) / len(tw)) if tw else None})
    return out


def team_trend(conn, start, end, gran="week"):
    """Office-share series per team, for the team comparison chart."""
    labels, series = None, {}
    for t in departments(conn):
        tr = trend(conn, start, end, gran, dept=t)
        labels = tr["labels"]
        series[t] = tr["wfo_pct"]
    return {"labels": labels or [], "series": series, "colors": TEAM_COLORS}


# --------------------------------------------------------------------------- compliance
def weeks_for_month(ym, upto=None):
    """Mon-Sun weeks whose Thursday is in the month. Each has a `complete` flag."""
    upto = upto or today()
    start, end = month_bounds(ym)
    out = []
    ws = week_start(start)
    while ws <= end:
        if start <= ws + timedelta(days=3) <= end:
            out.append({"start": ws, "end": ws + timedelta(days=6),
                        "complete": ws + timedelta(days=6) < upto,
                        "started": ws <= upto})
        ws += timedelta(days=7)
    return out


def evaluate_week(day_types, ws):
    """day_types: {iso_day: type}. Returns compliance info for the week starting ws."""
    wfo = absent = 0
    days = []
    for i in range(7):
        d = ws + timedelta(days=i)
        if not is_workday(d):
            days.append({"day": d, "type": "OFF"})
            continue
        t = day_types.get(iso(d), "NM")
        days.append({"day": d, "type": t})
        if t == "WFO":
            wfo += 1
        if t in ABSENCE_TYPES:
            absent += 1
    required = min(MIN_WFO_PER_WEEK, max(0, WORKDAYS_PER_WEEK - absent))
    return {"start": ws, "days": days, "wfo": wfo, "required": required,
            "default": wfo < required, "shortfall": max(0, required - wfo)}


def compliance(conn, months, dept=None, emp_id=None):
    """{emp_id: {month: [week evals]}} for completed weeks of the given months."""
    all_weeks = {ym: weeks_for_month(ym) for ym in months}
    starts = [w["start"] for ws in all_weeks.values() for w in ws]
    if not starts:
        return {}
    lo, hi = min(starts), max(starts) + timedelta(days=6)
    types = defaultdict(dict)
    for r in records(conn, lo, hi, dept=dept, emp_id=emp_id):
        types[r["emp_id"]][r["day"]] = r["type"]
    out = {}
    for e in employees(conn, dept=dept, emp_id=emp_id):
        joined = date.fromisoformat(e["joined_on"]) if e["joined_on"] else date.min
        out[e["id"]] = {
            ym: [evaluate_week(types[e["id"]], w["start"]) for w in weeks
                 if w["complete"] and w["start"] >= week_start(joined)]
            for ym, weeks in all_weeks.items()
        }
    return out


def month_complete(ym, upto=None):
    """True once every week that belongs to `ym` has finished."""
    weeks = weeks_for_month(ym, upto)
    return bool(weeks) and all(w["complete"] for w in weeks)


def defaulters(conn, ym, history=6, dept=None, emp_id=None):
    """Default counts per employee for `ym` and the `history-1` months before it."""
    months = [shift_month(ym, -i) for i in range(history - 1, -1, -1)]
    comp = compliance(conn, months, dept=dept, emp_id=emp_id)
    emps = {e["id"]: e for e in employees(conn, dept=dept, emp_id=emp_id)}
    rows = []
    for eid, per_month in comp.items():
        counts = {m: sum(w["default"] for w in per_month[m]) for m in months}
        judged = {m: len(per_month[m]) for m in months}
        current = per_month[ym]
        rows.append({
            "emp": emps[eid],
            "counts": counts,
            "judged": judged,
            "current": counts[ym],
            "total": sum(counts.values()),
            "months_defaulted": sum(1 for m in months if counts[m]),
            "weeks": current,
            "wfo_month": sum(w["wfo"] for w in current),
            "required_month": sum(w["required"] for w in current),
        })
    rows.sort(key=lambda r: (-r["current"], -r["total"], r["emp"]["name"]))
    weeks_judged = len([w for w in weeks_for_month(ym) if w["complete"]])
    month_totals = {m: sum(r["counts"][m] for r in rows) for m in months}
    month_people = {m: sum(1 for r in rows if r["counts"][m]) for m in months}
    return {"months": months, "rows": rows, "weeks_judged": weeks_judged,
            "month_totals": month_totals, "month_people": month_people}


def compliance_rate(conn, ym, dept=None):
    comp = compliance(conn, [ym], dept=dept)
    weeks = [w for m in comp.values() for w in m[ym]]
    if not weeks:
        return None
    return round(100 * sum(not w["default"] for w in weeks) / len(weeks))


# --------------------------------------------------------------------------- trends
def _bucket(d, gran):
    if gran == "day":
        return iso(d)
    if gran == "week":
        return iso(week_start(d))
    return month_key(d)


def _bucket_label(key, gran):
    if gran == "month":
        return month_label(key)
    d = date.fromisoformat(key)
    return ("Wk " if gran == "week" else "") + d.strftime("%d %b")


def trend(conn, start, end, gran="week", emp_id=None, dept=None):
    end = min(end, today())
    keys = []
    for d in daterange(start, end):
        if gran == "day" and not is_workday(d):
            continue
        k = _bucket(d, gran)
        if not keys or keys[-1] != k:
            keys.append(k)
    idx = {k: i for i, k in enumerate(keys)}
    series = {c: [0] * len(keys) for c in TYPE_CODES}
    for r in records(conn, start, end, emp_id=emp_id, dept=dept):
        k = _bucket(date.fromisoformat(r["day"]), gran)
        if k in idx:
            series[r["type"]][idx[k]] += 1
    wfo_pct = []
    for i in range(len(keys)):
        worked = series["WFO"][i] + series["WFH"][i]
        wfo_pct.append(round(100 * series["WFO"][i] / worked, 1) if worked else None)
    return {
        "labels": [_bucket_label(k, gran) for k in keys],
        "keys": keys,
        "series": series,
        "wfo_pct": wfo_pct,
        "meta": TYPE_META,
    }
