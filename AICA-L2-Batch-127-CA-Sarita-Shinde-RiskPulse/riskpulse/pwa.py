"""Export for the RiskPulse pocket app (the Day 4 web app, a PWA).

Python is the local back end: it runs the engine. The pocket app is the front end: it reads this file, lets the
approver record decisions in the browser, and works offline. No server, no cloud database, no data leaves the device.
"""
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import engine
from .config import COMPANY, DEPTH_NAMES


def _clean(o):
    if isinstance(o, (pd.Timestamp, datetime)):
        return o.isoformat()
    if hasattr(o, "isoformat"):
        return o.isoformat()
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (set, tuple)):
        return list(o)
    if o is pd.NaT or (isinstance(o, float) and np.isnan(o)):
        return None
    return str(o)


def _cycle_payload(cy):
    p = cy.params
    reg = cy.register
    audit = []
    for a in cy.plan.itertuples():
        if str(a.audit_id).startswith("SI-"):
            audit.append(dict(audit_id=a.audit_id, title=a.title, risk_id=a.risk_id, q_from=a.planned_quarter, prio_from=a.priority,
                              hrs_from=int(a.hours), special=True, outcomes=None))
            continue
        outcomes = {}
        for rating in ("Low", "Medium", "High", "Critical"):
            q, pr, h = engine.audit_outcome(a.planned_quarter, a.base_hours, rating)
            outcomes[rating] = dict(q=q, p=pr, h=h)
        audit.append(dict(audit_id=a.audit_id, title=a.title, risk_id=a.risk_id, q_from=a.planned_quarter, prio_from=a.priority,
                          hrs_from=int(a.hours), special=False, outcomes=outcomes))
    special = [dict(audit_id=x["audit_id"], title=x["title"], risk_id=x["risk_id"], q_to=x["q_to"], prio_to=x["prio_to"], hrs_to=x["hrs_to"],
                    reason=x["reason"]) for x in engine.propose_audit(cy.plan, reg, cy.cases, p) if x["action"] == "Add"]
    return dict(
        n=cy.n,
        kpi=dict(tests_ran=sum(t["ran"] for t in cy.tests_run), tests_total=len(cy.tests_run),
                 flagged=sum(f["status"] == "flagged" for f in cy.findings), cleared=sum(f["status"] == "cleared" for f in cy.findings),
                 control=sum(f["status"] == "flagged" and f["kind"] == "Control signal" for f in cy.findings),
                 forensic=sum(f["status"] == "flagged" and f["kind"] == "Forensic indicator" for f in cy.findings),
                 cases=len(cy.cases), exposure=sum(c["exposure"] for c in cy.cases), records=sum(c["records"] for c in cy.cases)),
        register=[dict(id=r.risk_id, risk=r.risk, owner=r.owner, L=int(r.likelihood), I=int(r.impact), score=int(r.score), rating=r.rating,
                       depth=r.depth_name, frequency=r.frequency) for r in reg.itertuples()],
        proposals=[dict(risk_id=x["risk_id"], risk=x["risk"], owner=x["owner"], action=x["action"], L=int(x["L"]), new_L=int(x["new_L"]), I=int(x["I"]),
                        score=int(x["score"]), new_score=int(x["new_score"]), rating=x["rating"], new_rating=x["new_rating"], depth=x["depth_name"],
                        new_depth=x["new_depth_name"], reasons=x["reasons"], finding_ids=x["finding_ids"][:10]) for x in cy.reg_proposals],
        tests=[dict(test=t["test"], name=t["name"], risk=t["risk"], depth=t["depth_name"], kind=t["kind"], ran=bool(t["ran"]), flagged=int(t["flagged"]),
                    cleared=int(t["cleared"]), sources=t["sources"]) for t in cy.tests_run],
        findings=[dict(id=f["id"], test=f["test"], risk=f["risk"], depth=DEPTH_NAMES[f["depth"]], sev=int(f["sev"]), status=f["status"], kind=f["kind"],
                       title=f["title"], detail=f["detail"], reason=f["reason"]) for f in cy.findings],
        cases=[dict(id=c["id"], title=c["title"], headline=c["headline"], pattern=c["pattern"], kinds=c["kinds"], sev=int(c["sev"]), exposure=float(c["exposure"]),
                    records=int(c["records"]), risks=c["risks"], tests=c["tests"], summary=c["summary"],
                    items=[dict(test=f["test"], depth=DEPTH_NAMES[f["depth"]], kind=f["kind"], sev=int(f["sev"]), detail=f["detail"],
                                date=(f["dates"][0] if f["dates"] else None)) for f in sorted(c["findings"], key=lambda f: (str(f["dates"][0]) if f["dates"] else "9", f["test"]))],
                    entities=c["entities"],
                    edges=sorted({(a, b, lab) for f in c["findings"] for a, b, lab in f["edges"]} | set(c.get("owner_edges", []))),
                    events=[e for f in c["findings"] for e in f["events"]], bars=[b for f in c["findings"] for b in f["bars"]],
                    questions=c["questions"], steps=c["steps"]) for c in cy.cases],
        alerts=[dict(level=a["level"], risk=a["risk"], case=a["case"], message=a["message"], date=a["date"]) for a in cy.alerts],
        audit=audit, special=special)


def build_payload(cycles, notes=None):
    p = cycles[-1].params
    return dict(meta=dict(company=COMPANY, currency=p.currency, as_of=p.as_of.isoformat(), generated=datetime.now().isoformat(timespec="seconds"),
                          disclaimer=("All companies, people and figures are fictional (demo data). Findings are indicators that need inquiry; "
                                      "they are not conclusions about any person. Rules decide every finding; no AI runs in this tool."),
                          notes=notes or ""),
                cycles=[_cycle_payload(c) for c in cycles])


def payload_js(payload) -> str:
    return "window.RISKPULSE_DATA = " + json.dumps(payload, default=_clean, separators=(",", ":"), ensure_ascii=False) + ";\n"


def write_payload(payload, folder):
    """Writes data/riskpulse_data.js (loads from a double-click, no server needed) and a plain .json copy."""
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, default=_clean, separators=(",", ":"), ensure_ascii=False)
    (folder / "riskpulse_data.js").write_text(payload_js(payload), encoding="utf-8")
    (folder / "riskpulse_data.json").write_text(text, encoding="utf-8")
    return len(text)
