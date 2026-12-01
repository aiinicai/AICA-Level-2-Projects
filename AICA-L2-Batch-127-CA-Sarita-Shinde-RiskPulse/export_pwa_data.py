"""Runs the loop on the demo workbook (both cycles, all proposals approved, as in the demo) and writes the data the pocket app reads.

    python export_pwa_data.py                       ->  pwa/data/riskpulse_data.js (+ .json)
    python export_pwa_data.py my_workbook.xlsx --currency OMR
"""
import argparse
import sys
from pathlib import Path

from riskpulse import engine, loader, pwa, theme
from riskpulse.config import Params

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workbook", nargs="?", default="demo_data/northgate_dummy_data.xlsx")
    ap.add_argument("--out", default="pwa/data")
    ap.add_argument("--currency", default="USD")
    a = ap.parse_args()
    book, _ = loader.load_path(a.workbook)
    bad = loader.check_sheets(book)
    if bad:
        sys.exit("Input problem:\n  " + "\n  ".join(bad))
    p = Params(currency=a.currency)
    plan = book["AuditPlan"].assign(base_hours=book["AuditPlan"].hours, status="Planned")
    c1 = engine.run_cycle(book, engine.prepare_register(book["Risks"]), plan, p, 1)
    ids = {x["risk_id"] for x in c1.reg_proposals if x["action"] in ("Raise", "Cool")}
    reg2, _ = engine.apply_register(c1.register, c1.reg_proposals, ids, "Demo approver", p.as_of, 1, c1.tests_run)
    props = engine.propose_audit(c1.plan, reg2, c1.cases, p)
    plan2 = engine.apply_audit(c1.plan, props, {x["audit_id"] for x in props if x["action"] in ("Change", "Add")})
    c2 = engine.run_cycle(book, reg2, plan2, p, 2)
    size = pwa.write_payload(pwa.build_payload([c1, c2], notes="Demo: cycle 2 follows approval of every cycle-1 proposal."), a.out)
    (Path(a.out).parent / "hero.svg").write_text(theme.hero_svg(), encoding="utf-8")      # keeps the pocket app's banner identical to the main app's
    print(f"Wrote {Path(a.out).resolve()}  ({size / 1024:.0f} KB): {len(c1.cases)} cases in cycle 1, {len(c2.cases)} in cycle 2")


if __name__ == "__main__":
    main()
