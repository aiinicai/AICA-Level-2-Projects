"""Process optimization and automation suggestions (Stage 7a).

A suggestion is a DRAFT for a person to accept, reject or defer - nothing is automated or
changed because of it. Rules:
  * The unit is the PROCESS, never the employee. Processes are listed alphabetically-stable by
    estimated saving, employees are never named or ranked here.
  * Every number is an estimate from recorded time; the formula is printed with the result.
  * Processes with too little data, or whose recognition is unconfirmed, say so.
"""
from __future__ import annotations

import datetime as dt
import statistics
import time
from collections import defaultdict

from .audit import log_action
from .config import Config
from .performance import _work_type, load_runs, percentile
from .viewer.queries import fmt_duration

# INITIAL JUDGEMENT - shown with every result and meant to be tuned after review.
AUTOMATABLE_BASE = {"data entry": 0.60, "mixed": 0.35, "review / reading": 0.10}
TRANSFER_SWITCHES = 6          # window switches per run that suggest manual copying
TRANSFER_BONUS = 0.10
MAX_SHARE = 0.85
FORMULA = ("Estimated automatable share = base for the kind of work (data entry 60%, mixed 35%, reading/review 10%) "
           "x (0.5 + 0.5 x regularity of run times) + 10% if runs switch between windows 6+ times; capped at 85%. "
           "Saving = total processing time x that share. It is an estimate, not a promise.")
LIMITS = [
    "Based on recorded screen time only; it cannot see whether a step needs judgement or approval.",
    "A process seen on one employee only, or with few runs, is marked as such.",
    "Whether a program can be driven safely by the automation engine is checked when a workflow is dry-run, "
    "not here.",
]


def candidates(conn, cfg: Config, end: dt.date, days: int | None = None) -> list[dict]:
    """Automation candidates and optimization findings for every recognised process."""
    days = days or cfg.perf_benchmark_days
    start = end - dt.timedelta(days=days - 1)
    runs = load_runs(conn, start, end, cfg.discovery_min_instance_sec)
    by: dict[int, list] = defaultdict(list)
    for r in runs:
        by[r.type_id].append(r)
    types = {t["id"]: t for t in conn.execute("SELECT * FROM process_types WHERE status <> 'ignored'")}
    decisions = {(d["process_type_id"], d["kind"]): dict(d) for d in conn.execute("SELECT * FROM suggestion_decisions")}
    conf = {r["tid"]: r["c"] for r in conn.execute(
        "SELECT process_type_id tid, AVG(confidence) c FROM process_instances WHERE day >= ? AND day <= ? "
        "GROUP BY process_type_id", (start.isoformat(), end.isoformat()))}
    out = []
    for tid, rs in by.items():
        t = types.get(tid)
        if t is None:
            continue
        n = len(rs)
        works = [r.work for r in rs]
        total = sum(works)
        med = statistics.median(works)
        emps = {r.user_l for r in rs}
        item: dict = {"process_type_id": tid, "name": t["name"], "status": t["status"], "runs": n,
                      "employees": len(emps), "total_sec": total, "median_sec": med,
                      "per_month_runs": n * 30.0 / days, "enough_data": n >= cfg.perf_min_runs,
                      "automate": None, "optimize": []}
        if n < cfg.perf_min_runs:
            out.append(item)
            continue
        regularity = max(0.0, min(1.0, 1 - (percentile(works, .75) - percentile(works, .25)) / med)) if med else 0.0
        density = statistics.median(r.density for r in rs)
        wtype = _work_type(density)
        switches = statistics.fmean(r.switches for r in rs)
        share = AUTOMATABLE_BASE[wtype] * (0.5 + 0.5 * regularity)
        if switches >= TRANSFER_SWITCHES:
            share += TRANSFER_BONUS
        share = min(MAX_SHARE, share)
        flags = []
        if regularity < 0.4:
            flags.append("run times vary a lot, so the steps probably vary")
        if wtype == "review / reading":
            flags.append("mostly reading or checking, which needs judgement")
        if len(emps) == 1:
            flags.append("seen on one employee only")
        if n < 10:
            flags.append(f"only {n} runs observed")
        if conf.get(tid, 1.0) < 0.6 or (t["app"] and t["status"] == "auto"):
            flags.append("how this process was recognised is not confirmed yet (Process groups tab)")
        if share < 0.15:
            rating = "not recommended"
        elif not flags and regularity >= 0.6 and wtype == "data entry":
            rating = "suitable"
        elif len(flags) <= 1:
            rating = "possible"
        else:
            rating = "needs review"
        item["automate"] = {
            "rating": rating, "work_type": wtype, "regularity": regularity, "share": share,
            "saving_sec": total * share, "saving_per_month_sec": total * share * 30.0 / days,
            "flags": flags, "inputs_per_min": density, "avg_switches": switches,
            "decision": decisions.get((tid, "automate")),
        }
        # ---- optimization findings (each with evidence, none naming an employee)
        def add(code: str, text: str, evidence: str) -> None:
            item["optimize"].append({"code": code, "text": text, "evidence": evidence,
                                     "decision": decisions.get((tid, f"optimize:{code}"))})
        if switches >= TRANSFER_SWITCHES:
            add("transfer", "Data is moved between windows by hand - an import, export or integration may remove it.",
                f"about {switches:.0f} window switches per run over {n} runs")
        sw = sum(r.nr for r in rs)
        if sw >= 0.10 * max(1.0, total + sw):
            add("software_delay", "A large share of the time is the program not responding - ask IT to check the "
                "application or PC.", f"{fmt_duration(sw)} of 'Not Responding' time ({sw / (total + sw):.0%})")
        per_emp = {u: statistics.median(r.work for r in rs if r.user_l == u)
                   for u in emps if sum(1 for r in rs if r.user_l == u) >= cfg.perf_min_runs}
        if len(per_emp) >= 2 and min(per_emp.values()) > 0 and max(per_emp.values()) / min(per_emp.values()) >= 1.5:
            add("method_gap", "Typical time per run differs a lot between employees - compare the methods "
                "(it may also be different cases).",
                f"slowest typical run is {max(per_emp.values()) / min(per_emp.values()):.1f}x the fastest, "
                f"across {len(per_emp)} employees")
        interrupted = sum(r.interrupted for r in rs) / max(1.0, sum(r.active for r in rs))
        if interrupted >= 0.5:
            add("interrupted", "The process is often interrupted by other work.",
                f"time in other windows is {interrupted:.0%} of task time")
        sets = defaultdict(int)
        for r in rs:
            sets[r.contexts] += 1
        top = max(sets.values())
        if len(sets) > 1 and top / n < 0.6 and n >= 6:
            add("variants", "Employees follow different sequences for the same process - standardise and document one.",
                f"only {top / n:.0%} of runs follow the most common sequence")
        out.append(item)
    # most valuable first; processes (not people) are ranked, and without enough data go last
    out.sort(key=lambda i: (-(i["automate"]["saving_sec"] if i["automate"] else -1), i["name"].lower()))
    return out


def decide(conn, process_type_id: int, kind: str, status: str, note: str, actor: str) -> None:
    if status not in ("accepted", "rejected", "deferred"):
        raise ValueError("Decision must be accepted, rejected or deferred.")
    if not (kind == "automate" or kind.startswith("optimize:")):
        raise ValueError("Unknown suggestion kind.")
    if not conn.execute("SELECT 1 FROM process_types WHERE id=?", (process_type_id,)).fetchone():
        raise ValueError(f"No process with number {process_type_id}.")
    if status == "rejected" and not note.strip():
        raise ValueError("Please add a short reason when rejecting, so the decision can be reviewed later.")
    conn.execute(
        "INSERT INTO suggestion_decisions(process_type_id, kind, status, note, decided_by, decided_at) "
        "VALUES (?,?,?,?,?,?) ON CONFLICT(process_type_id, kind) DO UPDATE SET status=excluded.status, "
        "note=excluded.note, decided_by=excluded.decided_by, decided_at=excluded.decided_at",
        (process_type_id, kind, status, note.strip()[:500], actor, time.time()))
    conn.commit()
    log_action(conn, actor, "suggestion_decided", {"process": process_type_id, "kind": kind, "status": status})


def to_text(items: list[dict]) -> str:
    if not items:
        return "No processes yet. Run: run.bat discover --all"
    L = ["AUTOMATION CANDIDATES (processes, most estimated saving first)", ""]
    for i in items:
        a = i["automate"]
        head = f"[{i['process_type_id']}] {i['name']}  - {i['runs']} runs, {i['employees']} employee(s), " \
               f"{fmt_duration(i['total_sec'])} total"
        if a is None:
            L.append(head + "\n      not enough runs yet to say anything")
            continue
        dec = f"  [{a['decision']['status']}]" if a["decision"] else ""
        L.append(f"{head}\n      {a['rating'].upper()}{dec}: could save about "
                 f"{fmt_duration(a['saving_per_month_sec'])} per month ({a['share']:.0%} of its time; "
                 f"{a['work_type']}, regularity {a['regularity']:.0%})")
        for f in a["flags"]:
            L.append(f"      - caution: {f}")
        for o in i["optimize"]:
            d = f"  [{o['decision']['status']}]" if o["decision"] else ""
            L.append(f"      * improve ({o['code']}){d}: {o['text']} ({o['evidence']})")
    L += ["", FORMULA, *["Note: " + x for x in LIMITS]]
    return "\n".join(L)
