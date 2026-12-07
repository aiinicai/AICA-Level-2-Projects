"""WFO planner (balanced 2-days-a-week office plan) and month-end defaulter notices.

Planner
-------
Every employee is given 2 office days per Monday-Friday week. The 10 possible
weekday pairs are handed out round-robin over all employees (sorted by team),
so each weekday gets the same office headcount (+/-1) across the organisation
and within every team. Pairs rotate every 4 weeks so nobody is always on a
Monday or a Friday. If a company holiday falls on a planned day, that day
moves to the least-busy free working day of the same week, keeping the load even.
"""
from collections import Counter, defaultdict
from datetime import timedelta

import reports as R

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# Ordered so that every 5 consecutive pairs cover each weekday about twice.
PAIRS = [(0, 1), (2, 3), (4, 0), (1, 2), (3, 4), (0, 2), (1, 3), (2, 4), (3, 0), (4, 1)]
ROTATE_EVERY_WEEKS = 4
PLAN_WEEKS = 13  # ~3 months


# --------------------------------------------------------------------------- planner
def plan_start(today=None):
    """Monday of the coming week (today if today is Monday)."""
    t = today or R.today()
    return t if t.weekday() == 0 else R.week_start(t) + timedelta(days=7)


def company_holidays(conn, start, end):
    """Days an admin has declared a holiday for (most of) the company."""
    active = conn.execute("SELECT COUNT(*) FROM employees WHERE role='employee' AND active=1").fetchone()[0]
    rows = conn.execute(
        "SELECT day, COUNT(*) n, MAX(note) note FROM attendance WHERE type='HOL' AND day BETWEEN ? AND ? GROUP BY day",
        (start.isoformat(), end.isoformat())).fetchall()
    return {r["day"]: (r["note"] or "Company holiday") for r in rows if r["n"] >= max(5, active // 2)}


def _ordered_employees(conn):
    order = {t: i for i, t in enumerate(R.TEAMS)}
    return sorted(R.employees(conn), key=lambda e: (order.get(e["department"], 99), e["id"]))


def build_plan(conn, start=None, weeks=PLAN_WEEKS):
    start = start or plan_start()
    end = start + timedelta(weeks=weeks) - timedelta(days=1)
    emps = _ordered_employees(conn)
    hols = company_holidays(conn, start, end)
    plan = defaultdict(dict)              # emp_id -> {week_start: [dates]}
    week_info = []
    for w in range(weeks):
        ws = start + timedelta(weeks=w)
        workdays = [ws + timedelta(days=i) for i in range(7) if R.is_workday(ws + timedelta(days=i))]
        open_days = [d for d in workdays if d.isoformat() not in hols]
        need = min(R.MIN_WFO_PER_WEEK, len(open_days))
        load = Counter()
        moved = []
        rot = w // ROTATE_EVERY_WEEKS
        for i, e in enumerate(emps):
            pair = PAIRS[(i + rot) % len(PAIRS)]
            days = [ws + timedelta(days=d) for d in pair]
            keep = sorted(d for d in days if d in open_days)
            plan[e["id"]][ws] = keep
            load.update(keep)
            if len(keep) < need:
                moved.append(e["id"])
        for eid in moved:  # re-home days lost to a holiday onto the least-busy open day
            mine = plan[eid][ws]
            while len(mine) < need:
                d = min((x for x in open_days if x not in mine), key=lambda x: (load[x], x))
                mine.append(d)
                load[d] += 1
            mine.sort()
        week_info.append({"start": ws, "workdays": workdays, "load": load,
                          "holidays": {d: hols[d.isoformat()] for d in workdays if d.isoformat() in hols}})
    return {"start": start, "end": end, "weeks": week_info, "plan": plan, "emps": emps, "holidays": hols}


def employee_plan(full, emp_id):
    """Weeks for one employee plus a month-grouped calendar."""
    mine = full["plan"].get(emp_id, {})
    weeks = []
    for wk in full["weeks"]:
        weeks.append({"start": wk["start"], "office": mine.get(wk["start"], []),
                      "workdays": wk["workdays"], "holidays": wk["holidays"]})
    office = {d for w in weeks for d in w["office"]}
    months = []
    d = full["start"]
    while d <= full["end"]:
        ym = R.month_key(d)
        if not months or months[-1]["ym"] != ym:
            months.append({"ym": ym, "cells": []})
        d += timedelta(days=1)
    for m in months:
        ms, me_ = R.month_bounds(m["ym"])
        for day in R.daterange(R.week_start(ms), R.week_start(me_) + timedelta(days=6)):
            m["cells"].append({
                "day": day, "in_month": day.month == ms.month,
                "in_plan": full["start"] <= day <= full["end"],
                "office": day in office, "weekend": not R.is_workday(day),
                "holiday": full["holidays"].get(day.isoformat())})
    blocks = []  # pattern per rotation block, e.g. "Tuesday & Thursday"
    for w in weeks:
        names = " & ".join(DAY_NAMES[x.weekday()] for x in w["office"]) or "—"
        if not blocks or blocks[-1]["pattern"] != names:
            blocks.append({"from": w["start"], "to": w["start"] + timedelta(days=4), "pattern": names,
                           "short": " & ".join(DAY_NAMES[x.weekday()][:3] for x in w["office"]) or "—"})
        else:
            blocks[-1]["to"] = w["start"] + timedelta(days=4)
    return {"weeks": weeks, "months": months, "blocks": blocks, "total": len(office)}


def plan_load_summary(full, dept=None):
    """Average planned office headcount per weekday, overall and per team."""
    team_of = {e["id"]: e["department"] for e in full["emps"]}
    ids = [e["id"] for e in full["emps"] if not dept or e["department"] == dept]
    per_day = []          # every planned working day with its headcount
    by_weekday = defaultdict(list)
    team_wd = defaultdict(lambda: defaultdict(list))
    for wk in full["weeks"]:
        for d in wk["workdays"]:
            label = d.strftime("%a %d %b")
            if d in wk["holidays"]:
                per_day.append({"day": d.isoformat(), "label": label, "count": 0, "holiday": wk["holidays"][d]})
                continue
            people = [i for i in ids if d in full["plan"][i].get(wk["start"], [])]
            per_day.append({"day": d.isoformat(), "label": label, "count": len(people), "holiday": None})
            by_weekday[d.weekday()].append(len(people))
            tc = Counter(team_of[i] for i in people)
            for t in R.TEAMS:
                team_wd[t][d.weekday()].append(tc.get(t, 0))
    avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else 0
    counts = [p["count"] for p in per_day if not p["holiday"]]
    return {
        "per_day": per_day,
        "weekday_avg": {DAY_NAMES[k][:3]: avg(v) for k, v in sorted(by_weekday.items())},
        "team_weekday": {t: {DAY_NAMES[k][:3]: avg(v) for k, v in sorted(team_wd[t].items())} for t in R.TEAMS},
        "min": min(counts) if counts else 0, "max": max(counts) if counts else 0, "avg": avg(counts),
        "headcount": len(ids),
    }


def first_week_pattern(conn, ym):
    """{emp_id: 'Tuesday and Thursday'} - suggested office days for the first week of month `ym`."""
    start = R.weeks_for_month(ym)[0]["start"]
    full = build_plan(conn, start, weeks=1)
    return {eid: " and ".join(DAY_NAMES[d.weekday()] for d in weeks[start]) for eid, weeks in full["plan"].items()}


# --------------------------------------------------------------------------- notices
def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def defaulter_notice(row, ym, suggested_days=None):
    """Professional month-end notice for one row of reports.defaulters()."""
    emp = row["emp"]
    first = emp["name"].split()[0]
    month = R.month_label(ym).replace(" ", " ")
    month_full = R.month_bounds(ym)[0].strftime("%B %Y")
    next_full = R.month_bounds(R.shift_month(ym, 1))[0].strftime("%B %Y")
    n, judged = row["current"], row["judged"][ym]
    bad_weeks = [w for w in row["weeks"] if w["default"]]
    week_list = "; ".join(f"week of {w['start']:%d %b} – {w['wfo']} of {w['required']} days" for w in bad_weeks)
    if n >= 3:
        tone = ("This is a significant shortfall against the policy and is a matter of serious concern. "
                "We expect immediate corrective action.")
    elif n == 2:
        tone = "This is a noticeable gap from the expected norm, and we request your prompt attention to it."
    else:
        tone = "We understand that occasional exceptions happen; however, we request you to ensure this does not recur."
    repeat = ""
    if row["months_defaulted"] >= 3:
        repeat = (f"\n\nWe also note that {month_full} is the {_ordinal(row['months_defaulted'])} month in the last six "
                  "with a shortfall. Continued non-compliance next month will be escalated to your reporting manager "
                  "and HR for review.")
    plan_line = (f" To make this easier, your suggested office days are {suggested_days}"
                 " — see the WFO planner in Your Presence for your full 3-month plan." if suggested_days else
                 " Please use the WFO planner in Your Presence to schedule your office days in advance.")
    subject = f"Action required: Work-from-Office compliance for {month_full}"
    body = (
        f"Dear {first},\n\n"
        f"As per our hybrid working policy, every team member is expected to work from the office at least "
        f"{R.MIN_WFO_PER_WEEK} days in each Monday–Friday week (proportionately fewer when on approved leave or a holiday).\n\n"
        f"Our attendance records for {month_full} show that you worked from the office on {row['wfo_month']} "
        f"day{'s' if row['wfo_month'] != 1 else ''} against the required {row['required_month']}, falling short of the "
        f"expectation in {n} of {judged} week{'s' if judged != 1 else ''} ({week_list}).\n\n"
        f"{tone}{repeat}\n\n"
        f"We request you to meet the {R.MIN_WFO_PER_WEEK}-day office requirement in every week of {next_full}."
        f"{plan_line} If genuine circumstances prevent you from attending the office, please discuss them with your "
        f"reporting manager in advance and record approved leave in the app.\n\n"
        f"Your in-person presence makes a difference — to collaboration, teamwork, learning and your own career "
        f"visibility. Thank you for your cooperation.\n\n"
        f"Regards,\nHR & Administration\nYour Presence"
    )
    severity = "high" if n >= 3 or row["months_defaulted"] >= 3 else ("medium" if n == 2 else "low")
    return {"subject": subject, "body": body, "severity": severity, "month": month}
