"""Browser run of the presentation, exactly as the presenter will click it (developer use).

  python tools/ui_presentation_flow.py URL finalise          Bharat FY 2024-25: mark Final, export Excel / Word / PDF; Navya: export
  python tools/ui_presentation_flow.py URL fy26 <files dir>  Bharat FY 2025-26 from the raw files: roll forward, import TB, map, entries,
                                                              company / checklist / notes / schedules, review, export
Screenshots go to /tmp/pres_*.png."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

B, MODE = sys.argv[1], sys.argv[2]
FILES = Path(sys.argv[3]) if len(sys.argv) > 3 else None
OUT = Path("/tmp/pres_dl")
OUT.mkdir(exist_ok=True)
errs = []


def go(pg, path, wait=3000):
    pg.goto(B + path)
    pg.wait_for_timeout(wait)


def kpis(pg):
    return [x.replace("\n", " ").lower() for x in pg.locator(".kpi").all_inner_texts()]


def shot(pg, name):
    pg.screenshot(path=f"/tmp/pres_{name}.png", full_page=False)


def close_popups(pg):
    for b in ("Later", "Close", "OK", "Skip"):
        if pg.get_by_role("button", name=b, exact=True).count():
            pg.get_by_role("button", name=b, exact=True).first.click()
            pg.wait_for_timeout(700)


def open_company(pg, name):
    go(pg, "/", 3000)
    if pg.get_by_text("Close company").count():
        pg.get_by_text("Close company").first.click()
        pg.wait_for_timeout(2500)
    row = pg.locator(".todo-row", has_text=name).first
    row.get_by_role("button", name="Open").click()
    pg.wait_for_timeout(4000)
    close_popups(pg)


def export_all(pg, tag):
    got = []
    for label, ext in (("Excel", "xlsx"), ("Word", "docx"), ("PDF", "pdf")):
        go(pg, "/export", 3500)
        with pg.expect_download(timeout=180000) as dl:
            pg.get_by_text(label, exact=True).first.click()
        p = OUT / f"{tag}.{ext}"
        dl.value.save_as(p)
        got.append(f"{dl.value.suggested_filename} ({p.stat().st_size // 1024} KB)")
    return got


def progress(pg):
    go(pg, "/home", 4000)
    rows = pg.locator(".todo-row").all_inner_texts()
    icons = pg.locator(".todo-row i.q-icon").all_inner_texts()
    return list(zip([r.split("\n")[-1] for r in rows], icons))


def finalise(pg):
    open_company(pg, "Bharat Steelworks")
    go(pg, "/years", 3000)
    pg.locator(".q-select").first.click()
    pg.wait_for_timeout(500)
    pg.get_by_role("option", name="Final").click()
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name="Mark Final and lock").click()
    pg.wait_for_timeout(4000)
    print("Bharat exports:", export_all(pg, "bharat_fy25"))
    print("Bharat progress:", progress(pg))
    shot(pg, "bharat_home")
    open_company(pg, "Navya")
    print("Navya exports:", export_all(pg, "navya_fy26"))
    print("Navya progress:", progress(pg))
    shot(pg, "navya_home")


def import_template(pg, f):
    go(pg, "/import", 3000)
    pg.locator("input[type=file]").first.set_input_files(str(f))
    pg.wait_for_timeout(9000)
    shot(pg, "tpl_" + f.name[:1])
    pg.get_by_role("button", name="Accept ticked sections").click()
    pg.wait_for_timeout(9000)
    close_popups(pg)


def fy26(pg):
    open_company(pg, "Bharat Steelworks")
    go(pg, "/years", 3000)
    shot(pg, "years")
    pg.get_by_role("button", name="Create FY 2025-26 from this year").click()
    pg.wait_for_timeout(1500)
    if pg.get_by_role("button", name="Roll forward anyway").count():
        pg.get_by_role("button", name="Roll forward anyway").click()
    pg.wait_for_timeout(6000)
    close_popups(pg)
    print("header:", pg.locator("header").inner_text().replace("\n", " ")[:120])
    # 1 trial balance from the ERP
    go(pg, "/import", 2500)
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    pg.locator("input[type=file]").last.set_input_files(str(next(FILES.glob("1 *"))))
    pg.wait_for_timeout(5000)
    shot(pg, "tb_file")
    pg.get_by_role("button", name="Check", exact=True).click()
    pg.wait_for_timeout(4000)
    shot(pg, "tb_check")
    print("TB check:", kpis(pg)[:6])
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(6000)
    shot(pg, "tb_imported")
    close_popups(pg)
    # 2 chart of accounts and mapping
    go(pg, "/coa", 3500)
    shot(pg, "coa")
    print("chart:", kpis(pg)[:4])
    go(pg, "/map", 3500)
    shot(pg, "map_before")
    print("map before:", kpis(pg)[:4])
    if pg.get_by_role("button", name="Run auto-mapping").count():
        pg.get_by_role("button", name="Run auto-mapping").click()
        pg.wait_for_timeout(6000)
    go(pg, "/map", 3500)
    shot(pg, "map_after")
    print("map after:", kpis(pg)[:4])
    go(pg, "/coa", 3500)
    print("chart after mapping:", kpis(pg)[:4])
    # 3 year-end entries, then company / checklist / notes / schedules
    import_template(pg, next(FILES.glob("2 *")))
    go(pg, "/adjustments", 3500)
    shot(pg, "adjustments")
    print("adjustments:", kpis(pg)[:5])
    import_template(pg, next(FILES.glob("3 *")))
    go(pg, "/checklist", 3500)
    print("checklist:", kpis(pg)[:3])
    # 4 review and sign-off
    go(pg, "/pycheck", 4000)
    shot(pg, "pycheck")
    print("pycheck:", kpis(pg)[:4])
    go(pg, "/studio?sec=notes", 4000)
    pg.get_by_role("button", name="Mark all reviewed").click()
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name="Mark reviewed").click()
    pg.wait_for_timeout(4000)
    go(pg, "/review", 5000)
    shot(pg, "review")
    print("review:", kpis(pg)[:4])
    print("FY 2025-26 exports:", export_all(pg, "bharat_fy26"))
    print("progress:", progress(pg))
    shot(pg, "fy26_home")
    print("home:", kpis(pg)[:5])
    print("to do:", pg.locator(".todo-row").all_inner_texts()[-6:])


with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 950})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    (finalise if MODE == "finalise" else fy26)(pg)
print("page errors:", errs)
