"""RiskPulse engine: one cycle = plan -> test -> clear -> connect -> alert -> propose.

  1. Planner          register residual score -> depth (Baseline / Standard / Deep) -> which tests run
  2. Tester           runs the tests the plan allows
  3. Clearer          a deeper test can clear a shallower flag, with the reason recorded
  4. Case builder     connects findings that share strong links (account, vendor, actor) into cases
  5. Alert maker      local alert log
  6. Proposer         proposes register changes and audit-programme changes. People approve them.

Everything is fixed Python rules. No AI runs inside the tool and no data leaves the computer.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import pandas as pd

from . import tests as T
from . import config
from .config import (DEPTH_NAMES, FREQUENCY_DAYS, FREQUENCY_NAMES, Params, cur, depth_of, rating_of)

STRONG = {"subject", "buyer", "changer", "poster", "vendor", "customer", "owner", "account"}   # approvers link weakly
QUARTERS = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}


def mny(x):
    return f"{cur()} {x:,.0f}"


def prepare_register(reg: pd.DataFrame) -> pd.DataFrame:
    r = reg.copy()
    if "counted" not in r.columns:
        r["counted"] = ""
    r["counted"] = r["counted"].fillna("").astype(str)
    r["likelihood"], r["impact"] = r.likelihood.astype(int), r.impact.astype(int)
    r["score"] = r.likelihood * r.impact
    r["rating"] = r.score.map(rating_of)
    r["depth"] = r.score.map(depth_of)
    r["depth_name"] = r.depth.map(DEPTH_NAMES)
    r["frequency"] = r.depth.map(FREQUENCY_NAMES)
    return r


@dataclass
class Cycle:
    n: int
    params: Params
    register: pd.DataFrame
    plan: pd.DataFrame
    tests_run: list
    findings: list
    cases: list
    observations: list
    alerts: list
    reg_proposals: list
    book: dict
    ctx: object
    seconds: float = 0.0
    names: dict = field(default_factory=dict)
    agent_log: list = field(default_factory=list)


# The six agents, in the order they work. Each follows fixed rules; none is an AI model.
AGENTS = [
    ("Planner", "Reads the register and decides which of the tests each risk gets."),
    ("Tester", "Runs those tests across the data and records what each one finds."),
    ("Clearer", "Clears false alarms and records why, for example a written delegation or approved sick leave."),
    ("Case builder", "Connects findings that share an account, vendor or person, and writes the story."),
    ("Alert maker", "Grades alerts as critical, high, due or gap and writes them to a local log."),
    ("Proposer", "Proposes changes to the register and the audit programme, for people to approve."),
]


# ------------------------------------------------------------------ planner
def plan_tests(register: pd.DataFrame):
    rows = []
    for t in T.TESTS:
        tid, name, risk, depth, sources, fn = t
        r = register[register.risk_id == risk]
        if r.empty:
            continue
        rd = int(r.iloc[0].depth)
        rows.append(dict(test=tid, name=name, risk=risk, depth=depth, depth_name=DEPTH_NAMES[depth], sources=sources,
                         risk_depth=rd, run=rd >= depth, fn=fn, kind=T.KIND[tid]))
    return rows


# ------------------------------------------------------------------ cases
def _find(parent, x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def build_cases(findings, ctx, p):
    live = [f for f in findings if f["status"] == "flagged"]
    parent = {}
    for f in live:
        keys = [k for k, role in f["entities"] if role in STRONG]
        for k in keys:
            parent.setdefault(k, k)
        for k in keys[1:]:
            parent[_find(parent, k)] = _find(parent, keys[0])
    comps = {}
    for f in live:
        keys = [k for k, role in f["entities"] if role in STRONG]
        root = _find(parent, keys[0]) if keys else f"solo:{f['id']}"
        comps.setdefault(root, []).append(f)
    cases, obs = [], []
    for root, fs in comps.items():
        money, recs = {}, {}
        for f in fs:
            money.update(f["money"])
            recs.update(f.get("records", {}))
        exposure, sev, records = sum(money.values()), max(f["sev"] for f in fs), sum(recs.values())
        strong = sorted(k for f in fs for k, role in f["entities"] if role in STRONG)
        c = dict(findings=fs, exposure=exposure, money=money, records=records, sev=sev, risks=sorted({f["risk"] for f in fs}),
                 tests=sorted({f["test"] for f in fs}), root=root, key=strong[0] if strong else root)
        (cases if (sev >= 2 or exposure >= p.materiality or records >= p.records_material) else obs).append(c)
    cases.sort(key=lambda c: (-c["sev"], -c["exposure"], -c["records"]))
    obs.sort(key=lambda c: -c["exposure"])
    for i, c in enumerate(cases, 1):
        c["id"] = f"CASE-{i:02d}"
        _describe(c, ctx)
    for i, c in enumerate(obs, 1):
        c["id"] = f"OBS-{i:02d}"
        _describe(c, ctx)
    return cases, obs


def _describe(c, ctx):
    fs = sorted(c["findings"], key=lambda f: (f["dates"][0] if f["dates"] else pd.Timestamp("2100-01-01"), f["test"]))
    ents, roles = {}, {}
    for f in c["findings"]:
        for k, role in f["entities"]:
            ents[k] = ents.get(k, 0) + 1
            roles.setdefault(k, set()).add(role)
    c["entities"] = {k: dict(label=ctx.label(k), roles=sorted(roles[k]), n=n) for k, n in ents.items()}
    top = max(c["findings"], key=lambda f: (f["sev"], len(f["money"])))
    c["headline"] = top["title"] if len(c["findings"]) == 1 else f"{top['title']} + {len(c['findings']) - 1} linked findings"
    people = [v["label"].split(" (")[0] for k, v in c["entities"].items() if k.startswith("emp:") and v["roles"] != ["approver"]]
    vendors = [v["label"] for k, v in c["entities"].items() if k.startswith("vendor:")]
    custs = [v["label"] for k, v in c["entities"].items() if k.startswith("cust:")]
    syss = [v["label"] for k, v in c["entities"].items() if k.startswith("sys:") and k[4:] not in ctx.owner]
    parties = len([k for k, v in c["entities"].items() if v["roles"] != ["approver"]])
    c["title"] = ((vendors[0] if vendors else custs[0] if custs else syss[0] if len(syss) == 1 else top["title"])
                  + (f" ({parties} linked parties)" if parties > 3 else ""))
    c["owner_edges"] = [(f"emp:{ctx.owner[k[4:]]}", k, "account owner") for k in c["entities"]
                        if k.startswith("sys:") and k[4:] in ctx.owner and f"emp:{ctx.owner[k[4:]]}" in c["entities"]]
    c["narrative"] = [f"{f['detail']}" for f in fs]
    n_ctrl = sum(f["kind"] == "Control signal" for f in c["findings"])
    c["kinds"] = {"control": n_ctrl, "forensic": len(c["findings"]) - n_ctrl}
    c["pattern"] = ("Control gap with evidence of misuse" if n_ctrl and len(c["findings"]) > n_ctrl
                    else "Control signals only" if n_ctrl else "Forensic indicators only")
    c["summary"] = (f"{len(c['findings'])} finding(s) from {len(c['tests'])} test(s) across {len(c['risks'])} risk(s) "
                    f"({', '.join(c['risks'])}) point to the same parties; exposure {mny(c['exposure'])}"
                    + (f"; {c['records']:,} personal records involved" if c["records"] else "")
                    + f". Mix: {c['kinds']['control']} control signal(s) and {c['kinds']['forensic']} forensic indicator(s).")
    c["questions"] = _questions(c)
    c["steps"] = _steps(c)


def _questions(c):
    t = set(c["tests"])
    q = []
    if t & {"B1", "S1", "D1", "S2"}:
        q.append("Provide the vendor-change request, the written instruction from the vendor and the call-back record for each flagged bank change. Who asked for it?")
    if t & {"D1", "D3"}:
        q.append("Who authorised the approver to act while the primary approver was on leave, and where is the delegation recorded?")
    if t & {"B2", "D3"}:
        q.append("Why were these purchase orders each kept just under the approval limit, and what was delivered against each?")
    if t & {"D2", "B4"}:
        q.append("Explain why one bank account receives vendor payments and employee salary. Which employee gave the account details?")
    if t & {"S3", "D4"}:
        q.append("Provide proof of identity, contract, attendance and work performed for each employee flagged as having no attendance.")
    if t & {"B5", "S4", "D5"}:
        q.append("Provide the approval, the physical evidence and the count reconciliation for each night-time write-off.")
    if t & {"B6"}:
        q.append("Why does this user hold conflicting rights, and who reviews their activity?")
    if t & {"B7", "S5"}:
        q.append("Why were these credit limits overridden at quarter-end, and why were the sales reversed by credit notes soon after?")
    if t & {"B3"}:
        q.append("Why was the same amount paid twice, and has a refund been requested?")
    if t & {"B10", "S7"}:
        q.append("Why does this privileged or external account have no multi-factor authentication, and who approved it? Where is the exception recorded?")
    if t & {"B11", "D8"}:
        q.append("Who investigated the failed-login burst and the login that followed it? Was the account's password reset and the session reviewed?")
    if t & {"S6", "D6"}:
        q.append("Why were these leavers' accounts still active, and who used the account after the person left?")
    if t & {"D7"}:
        q.append("Was the account owner contacted while on leave? Who held the credentials, and was the access approved?")
    if t & {"B12", "S8"}:
        q.append("What business purpose and approval support each bulk export of personal data? Who received the file and where is it now?")
    if t & {"B15", "D9"}:
        q.append("Why was the breach detected and notified to the regulator so long after the data left? Who decided, and what monitoring should have caught it?")
    if t & {"B13"}:
        q.append("Why did these data-subject requests miss the deadline, and what is the backlog process?")
    if t & {"B14"}:
        q.append("Why is personal data being kept beyond the retention period, and who owns the deletion?")
    return q


def _steps(c):
    t = set(c["tests"])
    s = []
    if t & {"B1", "S1", "D1", "S2"}:
        s.append("Obtain the vendor-master change log and bank-detail change forms; confirm the new account with the vendor using contact details from the original contract.")
    if t & {"D2", "B4"}:
        s.append("Compare the account holder (via the bank) with the employee and vendor registers; check HR records of who supplied the details.")
    if t & {"B2", "D3"}:
        s.append("Trace each purchase order to delivery notes and receipts; test whether goods or services were received.")
    if t & {"S3", "D4"}:
        s.append("Verify the employee physically (identity, contract, manager confirmation) and review payroll amendments for the period.")
    if t & {"D5", "S4", "B5"}:
        s.append("Re-perform the stock count for the written-off items and review who held the keys and system access at night.")
    if t & {"S5", "B7"}:
        s.append("Test cut-off: shipping documents for each override order and the support for each credit note.")
    if t & {"B3"}:
        s.append("Confirm the duplicate with the vendor statement and pursue recovery.")
    if t & {"B10", "B11", "S6", "S7", "D6", "D7"}:
        s.append("Review the identity and access records for the account: MFA status, password resets, sessions, source locations and who held the credentials.")
    if t & {"B12", "S8", "D8", "D9", "B15"}:
        s.append("Establish what data left, to whom and when; check the breach log and the regulator-notification record; confirm containment and consider notification duties.")
    if t & {"B13", "B14"}:
        s.append("Re-perform the data-subject request log and the retention schedule against the data held; sample deletion evidence.")
    s.append("Extend testing to all transactions with the same people, accounts and vendors in the prior and following periods.")
    return s


# ------------------------------------------------------------------ alerts
def make_alerts(cases, tests_run, register, plan_rows, p):
    out = []
    asof = pd.Timestamp(p.as_of)
    for c in cases:
        big = c["exposure"] >= p.materiality or c["records"] >= p.records_material
        if c["sev"] >= 3 or big:
            level = "CRITICAL" if (c["sev"] >= 3 and big) else "HIGH"
            out.append(dict(date=asof, level=level, risk=", ".join(c["risks"]), case=c["id"],
                            message=f"{c['id']} {c['title']}: {len(c['findings'])} linked findings, exposure {mny(c['exposure'])}"
                                    + (f", {c['records']:,} personal records" if c["records"] else "")))
    for r in register.itertuples():
        due = FREQUENCY_DAYS[r.depth]
        days = (asof - pd.Timestamp(r.last_tested)).days
        if days >= due and any(t["risk"] == r.risk_id for t in plan_rows):
            out.append(dict(date=asof, level="DUE", risk=r.risk_id, case="",
                            message=f"{r.risk_id} {r.risk}: {r.depth_name} testing is {r.frequency.lower()}; last tested {pd.Timestamp(r.last_tested):%d %b %Y} ({days} days ago)"))
        if not any(t["risk"] == r.risk_id for t in plan_rows):
            out.append(dict(date=asof, level="GAP", risk=r.risk_id, case="",
                            message=f"{r.risk_id} {r.risk}: no automated test exists, so this risk relies on manual audit"))
    order = {"CRITICAL": 0, "HIGH": 1, "DUE": 2, "GAP": 3}
    return sorted(out, key=lambda a: (order[a["level"]], a["risk"]))


# ------------------------------------------------------------------ register proposals
def sig_of(f):
    return f"{f['test']}|{','.join(sorted(k for k, _ in f['entities']))}|{','.join(sorted(f['money']))}"


def propose_register(register, findings, tests_run, p):
    out = []
    for r in register.itertuples():
        ran = [t for t in tests_run if t["risk"] == r.risk_id and t["ran"]]
        live = [f for f in findings if f["risk"] == r.risk_id and f["status"] == "flagged"]
        counted = set(x for x in r.counted.split("~~") if x)
        new = [f for f in live if f["sig"] not in counted]
        base = dict(risk_id=r.risk_id, risk=r.risk, owner=r.owner, area=r.area, L=r.likelihood, I=r.impact, score=r.score,
                    rating=r.rating, depth=r.depth, depth_name=r.depth_name, finding_ids=[f["id"] for f in live], sigs=[],
                    new_L=r.likelihood, reasons=[], action="No change")
        if not ran:
            base.update(action="Not covered", reasons=["No automated test exists for this risk; manual audit coverage only."])
        elif new:
            sev3 = any(f["sev"] == 3 for f in new)
            money, recs = {}, {}
            for f in new:
                money.update(f["money"])
                recs.update(f.get("records", {}))
            exposure, records = sum(money.values()), sum(recs.values())
            big = exposure >= p.materiality or records >= p.records_material
            step = int(sev3) + int(big)
            reasons = [f"{len(new)} new flagged finding(s): {', '.join(sorted({f['test'] for f in new}))}"]
            if sev3:
                reasons.append("includes a high-severity (3) finding")
            if exposure >= p.materiality:
                reasons.append(f"exposure {mny(exposure)} is at or above materiality ({mny(p.materiality)})")
            if records >= p.records_material:
                reasons.append(f"{records:,} personal records involved (materiality {p.records_material:,})")
            new_L = min(5, r.likelihood + step)
            if step == 0:
                base.update(action="No change", reasons=reasons + ["below severity and materiality thresholds, so no rating change"])
            elif new_L == r.likelihood:
                base.update(action="No change", reasons=reasons + ["likelihood is already at the maximum"], sigs=[f["sig"] for f in new])
            else:
                base.update(action="Raise", new_L=new_L, reasons=reasons + [f"likelihood {r.likelihood} to {new_L}"],
                            sigs=[f["sig"] for f in new])
        elif live:
            base.update(action="No change", reasons=["Findings already reflected in the current rating; no new evidence this cycle."])
        elif r.rating != "Low":
            floor = 2 if r.impact >= 4 else 1
            new_L = max(floor, r.likelihood - 1)
            if new_L < r.likelihood:
                base.update(action="Cool", new_L=new_L, reasons=[f"{len(ran)} test(s) run with nothing flagged", f"likelihood {r.likelihood} to {new_L} (one step per cycle)"])
            else:
                base.update(reasons=["Tested with nothing flagged; already at the floor."])
        else:
            base.update(reasons=["Tested with nothing flagged; already Low."])
        base["new_score"] = base["new_L"] * r.impact
        base["new_rating"] = rating_of(base["new_score"])
        base["new_depth_name"] = DEPTH_NAMES[depth_of(base["new_score"])]
        out.append(base)
    return out


def apply_register(register, proposals, approved_ids, approver, as_of, cycle_no, tests_run):
    """Returns (new register, change-log rows). Only approved proposals change the register."""
    reg = register.copy()
    log = []
    for pr in proposals:
        if pr["risk_id"] in approved_ids and pr["action"] in ("Raise", "Cool"):
            i = reg.index[reg.risk_id == pr["risk_id"]][0]
            log.append(dict(cycle=cycle_no, risk_id=pr["risk_id"], risk=pr["risk"], action=pr["action"], likelihood_from=pr["L"],
                            likelihood_to=pr["new_L"], score_from=pr["score"], score_to=pr["new_score"], rating_from=pr["rating"],
                            rating_to=pr["new_rating"], approved_by=approver, date=pd.Timestamp(as_of), reason="; ".join(pr["reasons"]),
                            evidence=", ".join(pr["finding_ids"])))
            reg.loc[i, "likelihood"] = pr["new_L"]
            reg.loc[i, "counted"] = "~~".join(sorted(set(x for x in reg.loc[i, "counted"].split("~~") if x) | set(pr["sigs"])))
    tested = {t["risk"] for t in tests_run if t["ran"]}
    reg.loc[reg.risk_id.isin(tested), "last_tested"] = pd.Timestamp(as_of)
    return prepare_register(reg.drop(columns=["score", "rating", "depth", "depth_name", "frequency"], errors="ignore")), log


# ------------------------------------------------------------------ audit programme
AUDIT_MULT = {"Critical": 1.6, "High": 1.4, "Medium": 1.0, "Low": 0.75}
AUDIT_PRIO = {"Critical": "High", "High": "High", "Medium": "Medium", "Low": "Low"}


def audit_outcome(planned_quarter, base_hours, rating):
    """The programme rule in one place: where an engagement lands, and how many hours it gets, for a given risk rating.
    The pocket app (PWA) uses these results too, so the rule is never written twice."""
    cur = QUARTERS[planned_quarter]
    tgt = {"Critical": min(cur, 1), "High": min(cur, 2), "Medium": cur, "Low": max(cur, 4)}[rating]
    return f"Q{tgt}", AUDIT_PRIO[rating], int(round(base_hours * AUDIT_MULT[rating]))


def propose_audit(plan, register, cases, p):
    rows = []
    existing_keys = set(plan["case_key"].dropna()) if "case_key" in plan.columns else set()
    n_existing = int(plan.audit_id.astype(str).str.startswith("SI-").sum())
    for a in plan.itertuples():
        if str(a.audit_id).startswith("SI-"):
            rows.append(dict(audit_id=a.audit_id, title=a.title, risk_id=a.risk_id, rating=register[register.risk_id == a.risk_id].iloc[0].rating,
                             q_from=a.planned_quarter, q_to=a.planned_quarter, prio_from=a.priority, prio_to=a.priority, hrs_from=int(a.hours),
                             hrs_to=int(a.hours), action="No change", reason="Special review already in the programme", kind="New"))
            continue
        r = register[register.risk_id == a.risk_id].iloc[0]
        q_to, prio_to, hours = audit_outcome(a.planned_quarter, a.base_hours, r.rating)
        linked = [c["id"] for c in cases if a.risk_id in c["risks"]]
        why = f"{a.risk_id} is {r.rating} (score {r.score}, {r.depth_name} testing)"
        if linked:
            why += f"; linked to {', '.join(linked)}"
        change = (q_to != a.planned_quarter) or (prio_to != a.priority) or (hours != a.hours)
        rows.append(dict(audit_id=a.audit_id, title=a.title, risk_id=a.risk_id, rating=r.rating, q_from=a.planned_quarter,
                         q_to=q_to, prio_from=a.priority, prio_to=prio_to, hrs_from=int(a.hours), hrs_to=hours,
                         action="Change" if change else "No change", reason=why, kind="Existing"))
    n = n_existing
    for c in cases:
        if c["sev"] >= 3 and (c["exposure"] >= p.materiality or c["records"] >= p.records_material) and c["key"] not in existing_keys:
            n += 1
            top = register[register.risk_id.isin(c["risks"])].sort_values("score", ascending=False).iloc[0]
            rows.append(dict(audit_id=f"SI-{n:02d}", title=f"Special review ({c['id']}): {c['headline'].split(' + ')[0]}", risk_id=top.risk_id, rating=top.rating,
                             q_from="-", q_to="Q1", prio_from="-", prio_to="High", hrs_from=0,
                             hrs_to=160 if (c["exposure"] >= 75000 or c["records"] >= 10000) else 120, action="Add",
                             reason=f"{c['id']}: {len(c['findings'])} linked findings, exposure {mny(c['exposure'])}"
                                    + (f", {c['records']:,} personal records" if c["records"] else ""), kind="New", case_key=c["key"]))
    return rows


def apply_audit(plan, proposals, approved_ids):
    rows = []
    for a in plan.itertuples():
        pr = next((x for x in proposals if x["audit_id"] == a.audit_id), None)
        if pr and a.audit_id in approved_ids and pr["action"] == "Change":
            rows.append(dict(audit_id=a.audit_id, title=a.title, risk_id=a.risk_id, planned_quarter=pr["q_to"],
                             priority=pr["prio_to"], hours=pr["hrs_to"], base_hours=a.base_hours, status="Replanned"))
        else:
            rows.append(a._asdict() | {})
    new = [dict(audit_id=x["audit_id"], title=x["title"], risk_id=x["risk_id"], planned_quarter=x["q_to"], priority=x["prio_to"],
                hours=x["hrs_to"], base_hours=x["hrs_to"], status="New", case_key=x.get("case_key")) for x in proposals
           if x["action"] == "Add" and x["audit_id"] in approved_ids]
    df = pd.DataFrame(rows + new)
    return df.drop(columns=["Index"], errors="ignore")


# ------------------------------------------------------------------ one cycle
def run_cycle(book, register, plan, p: Params, n=1, progress=None) -> Cycle:
    agent_log = []

    def say(step, detail):
        agent_log.append((step, detail))
        if progress:
            progress(step, detail)
    t0 = time.time()
    config.CUR["code"] = p.currency
    reg = prepare_register(register)
    ctx = T.Ctx(book, p)
    rows = plan_tests(reg)
    say("Planner", f"Risk register sets the depth: {int((reg.depth == 3).sum())} Deep, {int((reg.depth == 2).sum())} Standard, {int((reg.depth == 1).sum())} Baseline risks")
    findings, clearances, tests_run = [], [], []
    for r in rows:
        if not r["run"]:
            tests_run.append(dict(test=r["test"], name=r["name"], risk=r["risk"], depth=r["depth"], depth_name=r["depth_name"],
                                  sources=r["sources"], ran=False, flagged=0, cleared=0, kind=r["kind"]))
            continue
        f, cl = r["fn"](ctx)
        for x in f:
            x.update(risk=r["risk"], depth=r["depth"], test_name=r["name"], kind=r["kind"], sig="")
        findings += f
        clearances += cl
        tests_run.append(dict(test=r["test"], name=r["name"], risk=r["risk"], depth=r["depth"], depth_name=r["depth_name"],
                              sources=r["sources"], ran=True, flagged=sum(x["status"] == "flagged" for x in f),
                              cleared=sum(x["status"] == "cleared" for x in f), kind=r["kind"]))
    say("Tester", f"{sum(t['ran'] for t in tests_run)} of {len(tests_run)} tests ran; {sum(f['status'] == 'flagged' for f in findings)} findings flagged")
    for cl in clearances:                           # deeper tests clear shallower flags, with the reason recorded
        by_depth = next(t[3] for t in T.TESTS if t[0] == cl["by"])
        for f in findings:
            if f["status"] == "flagged" and f["test"] in cl["tests"] and cl["entity"] in [k for k, _ in f["entities"]] and f["depth"] < by_depth:
                f["status"], f["reason"] = "cleared", f"Cleared by {cl['by']}: {cl['reason']}"
    findings.sort(key=lambda f: (f["depth"], f["test"], str(f["dates"][0]) if f["dates"] else ""))
    for i, f in enumerate(findings, 1):
        f["id"], f["sig"] = f"F-{i:03d}", ""
    for f in findings:
        f["sig"] = sig_of(f)
    say("Clearer", f"{sum(f['status'] == 'cleared' for f in findings)} flags cleared, each with its reason recorded")
    cases, obs = build_cases(findings, ctx, p)
    say("Case builder", f"{len(cases)} connected cases and {len(obs)} minor observations")
    alerts = make_alerts(cases, tests_run, reg, [t for t in tests_run if t["ran"]], p)
    say("Alert maker", f"{len(alerts)} alerts graded and written to the local alert log")
    proposals = propose_register(reg, findings, tests_run, p)
    say("Proposer", f"{sum(x['action'] in ('Raise', 'Cool') for x in proposals)} register changes proposed for approval")
    return Cycle(n=n, params=p, register=reg, plan=plan, tests_run=tests_run, findings=findings, cases=cases, observations=obs,
                 alerts=alerts, reg_proposals=proposals, book=book, ctx=ctx, seconds=time.time() - t0, agent_log=agent_log)


def alert_log_text(cycle) -> str:
    return "\n".join(f"{a['date']:%Y-%m-%d} [{a['level']}] {a['risk']} {a['message']}" for a in cycle.alerts)
