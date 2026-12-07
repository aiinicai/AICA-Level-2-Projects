"""Command-line runner: same engine, no screen.   python run_riskpulse.py demo_data/northgate_dummy_data.xlsx --approve-all
Handy for Windows Task Scheduler or an n8n 'Execute Command' node."""
import argparse
import sys
from pathlib import Path

from riskpulse import engine, loader, report
from riskpulse.config import Params

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def summary(cy):
    return dict(n=cy.n, tests=cy.tests_run, flagged=sum(f["status"] == "flagged" for f in cy.findings),
                cleared=sum(f["status"] == "cleared" for f in cy.findings), cases=len(cy.cases), exposure=sum(c["exposure"] for c in cy.cases),
                records=sum(c["records"] for c in cy.cases))


def main():
    ap = argparse.ArgumentParser(description="RiskPulse Forensic Engine from a workbook on this computer")
    ap.add_argument("workbook", nargs="?", default="demo_data/northgate_dummy_data.xlsx")
    ap.add_argument("--out", default="output")
    ap.add_argument("--currency", default="USD", help="display label for amounts (the data is not converted)")
    ap.add_argument("--approve-all", action="store_true", help="demo only: approve every proposal and run the second cycle")
    a = ap.parse_args()
    book, log = loader.load_path(a.workbook)
    bad = loader.check_sheets(book)
    if bad:
        sys.exit("Input problem:\n  " + "\n  ".join(bad))
    p = Params(currency=a.currency)
    reg = engine.prepare_register(book["Risks"])
    plan = book["AuditPlan"].assign(base_hours=book["AuditPlan"].hours, status="Planned")
    cy = engine.run_cycle(book, reg, plan, p, 1, lambda s, d: print(f"[{s}] {d}"))
    history, changes, cycles = [summary(cy)], [], [cy]
    if a.approve_all:
        ids = {x["risk_id"] for x in cy.reg_proposals if x["action"] in ("Raise", "Cool")}
        reg2, changes = engine.apply_register(cy.register, cy.reg_proposals, ids, "Demo approver", p.as_of, 1, cy.tests_run)
        props = engine.propose_audit(cy.plan, reg2, cy.cases, p)
        plan2 = engine.apply_audit(cy.plan, props, {x["audit_id"] for x in props if x["action"] in ("Change", "Add")})
        cy = engine.run_cycle(book, reg2, plan2, p, 2, lambda s, d: print(f"[{s}] {d}"))
        history.append(summary(cy))
        cycles.append(cy)
    eff, _ = engine.apply_register(cy.register, cy.reg_proposals, set(), "", p.as_of, cy.n, cy.tests_run)
    props = engine.propose_audit(cy.plan, eff, cy.cases, p)
    state = dict(reg_dec={}, aud_props=props, aud_dec={}, changes=changes, approver="Demo approver", file_log=log, history=history,
                 reg_before=cy.register, reg_after=eff)
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    (out / f"RiskPulse_workpaper_cycle{cy.n}.xlsx").write_bytes(report.excel_bytes(cy, state))
    (out / f"RiskPulse_memo_cycle{cy.n}.docx").write_bytes(report.docx_bytes(cy, state))
    (out / f"RiskPulse_dashboard_cycle{cy.n}.html").write_bytes(report.html_bytes(cy, state))
    (out / f"RiskPulse_findings_cycle{cy.n}.csv").write_bytes(report.csv_bytes(cy))
    (out / f"riskpulse_alerts_cycle{cy.n}.log").write_text(engine.alert_log_text(cy), encoding="utf-8")
    print(f"\nCycle {cy.n}: {len(cy.cases)} cases, exposure {sum(c['exposure'] for c in cy.cases):,.0f}; "
          f"{sum(x['action'] in ('Raise', 'Cool') for x in cy.reg_proposals)} register changes proposed")
    for c in cy.cases:
        print(f"  {c['id']} {c['title']}: {c['exposure']:,.0f}" + (f", {c['records']:,} personal records" if c["records"] else "") + f" ({', '.join(c['risks'])})")
    print(f"Reports written to {out.resolve()}")


if __name__ == "__main__":
    main()
