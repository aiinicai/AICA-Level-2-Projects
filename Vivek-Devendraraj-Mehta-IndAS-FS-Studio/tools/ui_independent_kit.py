"""Browser run of the demo flow on the independent SAP company, as in the presentation:
create company -> chart of accounts (account master) -> import CY and PY trial balances -> auto-map -> review.
Developer use: start the app on an EMPTY data folder, then: python tools/ui_independent_kit.py http://127.0.0.1:PORT"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
KIT = next((ROOT / "sample_data" / "Independent ERP test data").glob("SAP*"))
B = sys.argv[1]


def kpis(pg):
    return [x.replace("\n", " ").lower() for x in pg.locator(".kpi").all_inner_texts()]


def create(pg, name, unit):
    pg.goto(B + "/")
    pg.wait_for_timeout(2500)
    pg.get_by_text("Create company").first.click()
    pg.wait_for_timeout(800)
    pg.get_by_label("Company name *").fill(name)
    pg.get_by_label("Financial year end *").fill("2026-03-31")
    pg.get_by_label("Reporting unit").click()
    pg.get_by_role("option", name=unit, exact=True).click()
    pg.get_by_role("button", name="Create company").last.click()
    pg.wait_for_timeout(4000)
    if pg.get_by_role("button", name="Skip").count():
        pg.get_by_role("button", name="Skip").click()


def tb(pg, f, py=False):
    pg.goto(B + "/import")
    pg.wait_for_timeout(2500)
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    if py:
        pg.get_by_label("This file is for").click()
        pg.get_by_role("option", name="Previous year").click()
    pg.locator("input[type=file]").last.set_input_files(str(f))
    pg.wait_for_timeout(4500)
    pg.get_by_role("button", name="Check").click()
    pg.wait_for_timeout(3500)
    k = kpis(pg)
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(5000)
    for b in ("Later", "Close", "OK"):
        if pg.get_by_role("button", name=b).count():
            pg.get_by_role("button", name=b).first.click()
            pg.wait_for_timeout(800)
    return k


errs = []
with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 950})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    create(pg, "Vindhya Auto Components Limited", "Lakhs")
    pg.goto(B + "/coa")
    pg.wait_for_timeout(2500)
    pg.locator("input[type=file]").last.set_input_files(str(next(KIT.glob("04*"))))
    pg.wait_for_timeout(4000)
    print("chart:", kpis(pg)[:2])
    print("CY TB:", tb(pg, next(KIT.glob("01*")))[:4])
    print("PY TB:", tb(pg, next(KIT.glob("02*")), py=True)[:4])
    pg.goto(B + "/map")
    pg.wait_for_timeout(3000)
    pg.get_by_role("button", name="Run auto-mapping").click()
    pg.wait_for_timeout(6000)
    pg.goto(B + "/map")
    pg.wait_for_timeout(3000)
    print("map:", kpis(pg)[:3])
    pg.screenshot(path="/tmp/flow_map.png")
    pg.goto(B + "/review")
    pg.wait_for_timeout(4000)
    pg.screenshot(path="/tmp/flow_review.png")
    print("review:", kpis(pg)[:4])
print("page errors:", errs)
