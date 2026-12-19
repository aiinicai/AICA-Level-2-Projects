"""Browser test of the raw SAP and Tally files (sample_data/ERP test kit) through the real Import screen, as a user would do it.
Developer use: start the app on an EMPTY data folder (python ui/main.py --headless), then python tools/ui_erp_kit.py."""
import sys
from pathlib import Path

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "sample_data" / "ERP test kit"
B = "http://127.0.0.1:" + (ROOT / "data" / "app.lock").read_text().strip()
res = []


def go(pg, url, wait=2500):
    pg.goto(B + url)
    pg.wait_for_timeout(wait)


def kpis(pg):
    return [x.replace("\n", " ").lower() for x in pg.locator(".kpi").all_inner_texts()]


def create(pg, name, unit):
    go(pg, "/")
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


def erp(pg, path, py=False, strip=False):
    go(pg, "/import")
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    if py:
        pg.get_by_label("This file is for").click()
        pg.get_by_role("option", name="Previous year").click()
    pg.locator("input[type=file]").last.set_input_files(str(path))
    pg.wait_for_timeout(4500)
    if strip:
        pg.get_by_text("Remove leading zeros from GL codes").click()
    pg.get_by_role("button", name="Check").click()
    pg.wait_for_timeout(3500)
    k = kpis(pg)
    body = pg.inner_text("body")
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(5000)
    return k, body


def expected(kit):
    ws = load_workbook(kit / "Answer key - expected results and correct mapping.xlsx")["Expected figures"]
    return {str(r[0]).strip(): r[1] for r in ws.iter_rows(min_row=2, values_only=True) if r[0]}


def company(pg, name, unit, kit, cy, py, strip):
    create(pg, name, unit)
    k1, b1 = erp(pg, kit / cy, strip=strip)
    k2, b2 = erp(pg, kit / py, py=True)
    go(pg, "/map", 3500)
    pg.get_by_role("button", name="Run auto-mapping").click()
    pg.wait_for_timeout(6000)
    go(pg, "/map", 3500)
    km = kpis(pg)
    go(pg, "/home", 3500)
    kh = kpis(pg)
    home = pg.inner_text("body")
    exp = expected(kit)
    ta = f"{exp['TOTAL ASSETS']:,.2f}"
    ok = all("issues 0" in " ".join(k) or "issues" not in " ".join(k) for k in (k1, k2)) and any(x.startswith("not mapped 0") for x in km)
    ok = ok and any(ta.replace(",", "") in x.replace(",", "") for x in kh)
    res.append((name, ok, f"CY check: {' · '.join(k1[:4])} | PY check: {' · '.join(k2[:3])} | map: {' · '.join(km[:3])} | "
                          f"home: {' · '.join(kh[:4])} | expected total assets {ta}"))
    return home


with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1366, "height": 768})
    company(pg, "Sahyadri Precision Castings Limited", "Crores", KIT / "SAP - Sahyadri Precision Castings Limited",
            "1 SAP S_ALR_87012277 GL balances FY2025-26 (company codes 1000 and 2000).xlsx", "2 SAP Fiori Trial Balance FY2024-25.xlsx", True)
    home = company(pg, "Kaveri Agro Foods Private Limited", "Lakhs", KIT / "Tally - Kaveri Agro Foods Private Limited",
                   "1 Tally Prime Trial Balance 2025-26 (detailed, with groups).xlsx", "2 Tally Prime Trial Balance 2024-25 (ledger-wise, closing only).xlsx", False)
    res.append(("Tally: wrong-side party balances flagged on Home", "opposite side" in home, [ln for ln in home.splitlines() if "opposite" in ln][:1]))
    br.close()
for n, ok, d in res:
    print("Pass" if ok else "Fail", n, "-", d)
sys.exit(0 if all(ok for _, ok, _ in res) else 1)
