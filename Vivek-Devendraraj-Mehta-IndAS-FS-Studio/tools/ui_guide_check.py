"""Follows the presentation guide (Part B) row by row from the start point and records what each screen shows (developer use).
  python tools/ui_guide_check.py URL <presentation files folder>  ->  /tmp/guide_check.json and /tmp/gc_*.png"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

B, FILES = sys.argv[1], Path(sys.argv[2])
OUT, rows, errs = Path("/tmp/gc_dl"), [], []
OUT.mkdir(exist_ok=True)
PAGES = ["/home", "/company", "/import", "/tb", "/pycheck", "/coa", "/map", "/adjustments", "/checklist", "/studio", "/studio?sec=stm",
         "/studio?sec=notes", "/studio?sec=disc", "/studio?sec=pol", "/layout", "/review", "/export", "/years", "/years?tab=versions",
         "/years?tab=compare", "/years?tab=backups", "/years?tab=audit", "/library", "/settings", "/help"]


def rec(step, seen, ok=None):
    rows.append({"step": step, "seen": seen, "ok": ok})
    print(step, "|", str(seen)[:230], "|", ok)


def go(pg, path, w=3000):
    pg.goto(B + path)
    pg.wait_for_timeout(w)


def kpis(pg):
    return [x.replace("\n", " ") for x in pg.locator(".kpi").all_inner_texts()]


def body(pg):
    return pg.inner_text("body")


def popups(pg):
    for b in ("Later", "Close", "OK"):
        if pg.get_by_role("button", name=b, exact=True).count():
            pg.get_by_role("button", name=b, exact=True).first.click()
            pg.wait_for_timeout(700)


def crawl(pg, tag):
    bad = []
    for u in PAGES:
        go(pg, u, 2500)
        if "could not be shown" in body(pg):
            bad.append(u)
    rec(f"{tag}: every screen opens", f"{len(PAGES)} screens, failed {bad}", not bad)


def template(pg, f):
    go(pg, "/import")
    pg.locator("input[type=file]").first.set_input_files(str(f))
    pg.wait_for_timeout(9000)
    pg.get_by_role("button", name="Accept ticked sections").click()
    pg.wait_for_timeout(9000)
    popups(pg)


with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 950})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    # ---------------- B1
    go(pg, "/")
    if pg.get_by_text("Close company").count():
        pg.get_by_text("Close company").first.click()
        pg.wait_for_timeout(2500)
    rec("Start screen lists", [n for n in ("Bharat Steelworks Limited", "Navya Demo Industries") if n in body(pg)])
    pg.locator(".todo-row", has_text="Bharat").first.get_by_role("button", name="Open").click()
    pg.wait_for_timeout(4500)
    popups(pg)
    rec("B1.1 header + Home", [pg.locator("header").inner_text().replace("\n", " ")[:90]] + kpis(pg)[:4])
    icons = pg.locator(".todo-row i.q-icon").all_inner_texts()
    rec("B1.2 progress + to do", f"green {icons.count('check_circle')} · All done shown: {'All done' in body(pg)}")
    go(pg, "/years")
    t = body(pg)
    rec("B1.3 Years tab", f"FY 2024-25 Final: {'Final' in t} · FY 2025-26 exists: {'FY 2025-26' in t.replace('Create FY 2025-26', '')} · "
                          f"create button: {pg.get_by_role('button', name='Create FY 2025-26 from this year').count()}")
    crawl(pg, "Final year FY 2024-25")
    go(pg, "/home")
    rec("Final year unchanged after visiting every screen", pg.locator("header").inner_text().replace("\n", " ")[:90])
    # ---------------- B2
    go(pg, "/years")
    pg.get_by_role("button", name="Create FY 2025-26 from this year").click()
    pg.wait_for_timeout(1500)
    asked = pg.get_by_role("button", name="Roll forward anyway").count()
    if asked:
        pg.get_by_role("button", name="Roll forward anyway").click()
    pg.wait_for_timeout(6000)
    popups(pg)
    rec("B2 roll forward", f"asked 'Roll forward anyway': {bool(asked)} · header: {pg.locator('header').inner_text().replace(chr(10), ' ')[:110]}")
    # ---------------- B3
    go(pg, "/import")
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    pg.locator("input[type=file]").last.set_input_files(str(next(FILES.glob("1 *"))))
    pg.wait_for_timeout(5000)
    pg.get_by_role("button", name="Check", exact=True).click()
    pg.wait_for_timeout(4000)
    rec("B3.2 Check", kpis(pg)[:4])
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(6000)
    d = pg.locator(".q-dialog").last
    rec("B3.3 pop-up", (d.inner_text()[:160] if d.count() else "no pop-up").replace("\n", " "))
    popups(pg)
    go(pg, "/map", 3500)
    rec("B3.4 Map TB", kpis(pg)[:4])
    pg.get_by_role("button", name="Run auto-mapping").click()
    pg.wait_for_timeout(6000)
    go(pg, "/map", 3500)
    rec("B3.5 after auto-mapping", kpis(pg)[:4])
    go(pg, "/coa", 3500)
    rec("B3.6 Chart of accounts", kpis(pg)[:4])
    # ---------------- B4
    template(pg, next(FILES.glob("2 *")))
    go(pg, "/adjustments", 3500)
    rec("B4.2 Adjustments", kpis(pg)[:6])
    # ---------------- B5
    template(pg, next(FILES.glob("3 *")))
    go(pg, "/checklist", 3500)
    rec("B5.2 Checklist", kpis(pg)[:5])
    tabs = [t for t in ("Disclosure checklist", "Note forms", "Schedules") if pg.get_by_role("tab", name=t).count()]
    rec("B5.3 tabs", tabs)
    if "Note forms" in tabs:
        pg.get_by_role("tab", name="Note forms").click()
        pg.wait_for_timeout(2500)
        rec("B5.3 net debt form listed", "liabilities to cash flows arising from financing" in body(pg))
    go(pg, "/studio", 3500)
    pg.get_by_role("button", name="Note / disclosure").click()
    pg.wait_for_timeout(1500)
    d = pg.locator(".q-dialog").last
    d.get_by_label("Type", exact=True).first.click()
    pg.wait_for_timeout(400)
    pg.get_by_role("option", name="Text only").click()
    d.get_by_label("Title (as printed)").fill("Capacity expansion - new rolling mill")
    for _ in range(6):
        if d.locator("button:visible", has_text="Save").count():
            break
        d.locator("button:visible", has_text="Next").or_(d.locator("button:visible", has_text="Preview")).first.click()
        pg.wait_for_timeout(900)
    d.locator("button:visible", has_text="Save").last.click()
    pg.wait_for_timeout(4000)
    go(pg, "/studio?sec=disc", 3500)
    rec("B5.4 note builder text note", "Capacity expansion - new rolling mill" in body(pg))
    # ---------------- B6
    go(pg, "/pycheck", 4000)
    rec("B6.1 Previous-year check", kpis(pg)[:5])
    go(pg, "/studio?sec=notes", 4000)
    pg.get_by_role("button", name="Mark all reviewed").click()
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name="Mark reviewed").click()
    pg.wait_for_timeout(4000)
    go(pg, "/review", 5000)
    rec("B6.3 Review & cast", kpis(pg)[:4])
    go(pg, "/home", 4000)
    rec("B6 Home", kpis(pg)[:5])
    # ---------------- B7
    go(pg, "/studio?sec=stm", 4000)
    t = body(pg)
    rec("B7 statement names", [s for s in ("Balance Sheet", "Statement of Profit and Loss", "Statement of Changes in Equity", "Statement of Cash Flows") if s in t])
    rec("B7 figures present", {k: k in t for k in ("2,345.33", "2,843.40", "326.58", "487.10", "1,413.37")})
    pg.screenshot(path="/tmp/gc_stm.png", full_page=False)
    # ---------------- B8
    got = {}
    for label, ext in (("Excel", "xlsx"), ("Word", "docx"), ("PDF", "pdf")):
        go(pg, "/export", 3500)
        with pg.expect_download(timeout=180000) as dl:
            pg.get_by_text(label, exact=True).first.click()
        dl.value.save_as(OUT / f"fy26.{ext}")
        got[ext] = dl.value.suggested_filename
    rec("B8 exports", got)
    go(pg, "/home", 4000)
    rec("Home at the end", kpis(pg)[:5] + [f"green {pg.locator('.todo-row i.q-icon').all_inner_texts().count('check_circle')}"])
    crawl(pg, "FY 2025-26")
rec("page errors", errs[:3], not errs)
Path("/tmp/guide_check.json").write_text(json.dumps(rows, indent=1))
