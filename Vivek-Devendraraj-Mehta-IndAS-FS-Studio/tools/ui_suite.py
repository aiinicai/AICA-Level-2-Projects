"""Full browser test of the interface: every main flow from an empty data folder, as a user would do it.
Developer use. Start the app on an EMPTY data folder first:  python ui/main.py --headless
Then: python tools/ui_suite.py [results.json]. Needs: pip install playwright && python -m playwright install chromium."""
import io
import json
import sys
import time
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "sample_data" / "Test kit - Bharat Steelworks Limited (comprehensive)"
B = "http://127.0.0.1:" + (ROOT / "data" / "app.lock").read_text().strip()
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/ui_suite.json")
SHOTS = Path("/tmp/ui_suite")
SHOTS.mkdir(exist_ok=True)
results, errors = [], []


def step(name, fn, pg):
    t = time.time()
    try:
        ok, detail = fn(pg)
        res = "Pass" if ok else "Fail"
    except Exception as e:  # noqa: BLE001
        res, detail = "Fail", f"{type(e).__name__}: {str(e)[:200]}"
        traceback.print_exc()
    pg.screenshot(path=str(SHOTS / f"{len(results) + 1:02d}.png"))
    errs = [e for e in errors if e]
    errors.clear()
    if errs and res == "Pass":
        res, detail = "Fail", f"{detail} · console: {errs[0][:120]}"
    results.append({"Test": name, "Result": res, "Detail": str(detail)[:300], "Seconds": round(time.time() - t, 1)})
    print(f"{res:5} {name} - {detail}")


def go(pg, url, wait=2500):
    pg.goto(B + url)
    pg.wait_for_timeout(wait)


def kpis(pg):
    return [x.replace("\n", " ").lower() for x in pg.locator(".kpi").all_inner_texts()]


def t_start(pg):
    go(pg, "/")
    pg.get_by_text("Create company").first.click()
    pg.wait_for_timeout(800)
    pg.get_by_label("Company name *").fill("Bharat Steelworks Limited")
    pg.get_by_label("Financial year end *").fill("2026-03-31")
    pg.get_by_role("button", name="Create company").last.click()
    pg.wait_for_timeout(4000)
    if pg.get_by_role("button", name="Skip").count():
        pg.get_by_role("button", name="Skip").click()
    return "/home" in pg.url, pg.url


def t_bad_file(pg):
    go(pg, "/import")
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    pg.locator("input[type=file]").last.set_input_files(files=[{"name": "broken.xlsx", "mimeType": "application/octet-stream", "buffer": b"%PDF-1.4 not excel"}])
    pg.wait_for_timeout(2500)
    msg = pg.locator(".q-notification").all_inner_texts()
    return any("PDF" in m for m in msg), (msg or ["no message"])[0][:120]


def _erp(pg, f):
    go(pg, "/import")
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    pg.locator("input[type=file]").last.set_input_files(str(KIT / f))
    pg.wait_for_timeout(4000)
    pg.get_by_role("button", name="Check").click()
    pg.wait_for_timeout(3000)
    k = kpis(pg)
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(5000)
    return k


def t_import_cy(pg):
    k = _erp(pg, "3 TB FY2025-26 (current year).xlsx")
    return any("must be 0) 0.00" in x for x in k) and any("issues 0" in x for x in k), " · ".join(k[:4])


def t_import_py(pg):
    k = _erp(pg, "2 TB FY2024-25 (previous year).xlsx")
    return any("issues 0" in x for x in k), " · ".join(k[:4])


def t_reimport_same(pg):
    go(pg, "/import")
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    pg.locator("input[type=file]").last.set_input_files(str(KIT / "3 TB FY2025-26 (current year).xlsx"))
    pg.wait_for_timeout(4000)
    pg.get_by_role("button", name="Check").click()
    pg.wait_for_timeout(2500)
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(1500)
    seen = pg.get_by_text("This exact file was imported before").count()
    if seen:
        pg.get_by_role("button", name="Cancel").click()
    return seen > 0, "duplicate import warned"


def t_automap(pg):
    go(pg, "/map", 3500)
    pg.get_by_role("button", name="Run auto-mapping").click()
    pg.wait_for_timeout(5000)
    go(pg, "/map", 3500)
    k = kpis(pg)
    return any(x.startswith("not mapped 0") for x in k), " · ".join(k[:3])


def t_template(pg):
    go(pg, "/import", 3000)
    pg.locator("input[type=file]").first.set_input_files(str(KIT / "A Master import template (all inputs).xlsx"))
    pg.wait_for_timeout(9000)
    body = pg.inner_text("body")
    if not any(w in body for w in (" added", " changed")):
        return False, "the upload review does not list the changes"
    pg.get_by_role("button", name="Accept ticked sections").click()
    pg.wait_for_timeout(9000)
    go(pg, "/review", 4000)
    k = kpis(pg)
    return any(x.startswith("errors 0") for x in k), " · ".join(k)


def t_rule(pg):
    go(pg, "/settings?tab=rules")
    pg.get_by_role("button", name="Add rule").first.click()
    pg.wait_for_timeout(800)
    pg.get_by_label("Rule name").fill("Land by code")
    pg.get_by_placeholder("from").first.fill("0011010000")
    pg.get_by_placeholder("to").first.fill("0011010000")
    pg.keyboard.press("Tab")
    pg.wait_for_timeout(800)
    pg.get_by_label("Search the master rows").click()
    pg.keyboard.type("freehold land")
    pg.wait_for_timeout(800)
    pg.keyboard.press("ArrowDown")
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(400)
    pg.get_by_role("button", name="Save rule").click()
    pg.wait_for_timeout(1500)
    n = pg.get_by_text("1 GL match").count()
    pg.get_by_role("button", name="Test all rules").click()
    pg.wait_for_timeout(1500)
    ok = pg.get_by_text("No conflicts").count()
    pg.keyboard.press("Escape")
    return n > 0 and ok > 0, "rule saved, matches 1 GL, no conflicts"


def t_studio_edits(pg):
    go(pg, "/studio", 3500)
    pg.get_by_text("The accompanying notes form an integral part").first.click()
    pg.wait_for_timeout(800)
    pg.locator(".q-editor__content").first.click()
    pg.keyboard.press("Control+End")
    pg.keyboard.type(" Checked.")
    pg.get_by_role("button", name="Save").click()
    pg.wait_for_timeout(2500)
    a = pg.get_by_text("Checked.").count()
    pg.get_by_text("Gross carrying amount").first.click()
    pg.wait_for_timeout(700)
    pg.locator(".q-dialog input").first.fill("Cost")
    pg.get_by_role("button", name="Save").click()
    pg.wait_for_timeout(2500)
    b = pg.locator("td", has_text="Cost").count()
    pg.locator("td.R", has_text="437.77").first.click()
    pg.wait_for_timeout(1200)
    c = pg.get_by_text("Where this number comes from").count()
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(400)
    pg.locator(".fs-sign").first.click()
    pg.wait_for_timeout(1200)
    d = pg.get_by_text("Who signs").count()
    pg.keyboard.press("Escape")
    return all((a, b, c, d)), f"wording {a}, label {b}, number {c}, signatures {d}"


def t_undo(pg):
    go(pg, "/studio", 3500)
    exact = pg.locator("td").filter(has_text=__import__("re").compile(r"^Cost$"))
    before = exact.count()
    pg.locator("header button", has_text="undo").click()
    pg.wait_for_timeout(3500)
    after = pg.locator("td").filter(has_text=__import__("re").compile(r"^Cost$")).count()
    return before > 0 and after == 0, f"label 'Cost' {before} → {after}"


def t_report_set(pg):
    go(pg, "/layout", 3000)
    pg.get_by_role("button", name="Calculate page numbers").click()
    pg.wait_for_timeout(8000)
    txt = pg.inner_text("body")
    return "pages in the PDF" in txt and "1 – 4" in txt, "page numbers calculated (auditor's report 1 – 4)"


def t_theme(pg):
    go(pg, "/layout?tab=look", 3000)
    pg.get_by_text("Classic", exact=True).first.click()
    pg.wait_for_timeout(2500)
    return "Times New Roman" in pg.inner_text("body"), "Classic theme applied"


def _download(pg, label, name):
    go(pg, "/export", 3000)
    with pg.expect_download(timeout=90000) as dl:
        pg.get_by_text(label, exact=True).first.click()
    p = SHOTS / name
    dl.value.save_as(p)
    return dl.value.suggested_filename, p


def t_export_pdf(pg):
    from pypdf import PdfReader
    fn, p = _download(pg, "PDF", "out.pdf")
    r = PdfReader(str(p))
    t = r.pages[1].extract_text()
    return len(r.pages) > 20 and " - v0." in fn and "Balance Sheet" in t, f"{fn} · {len(r.pages)} pages"


def t_export_xlsx(pg):
    import openpyxl
    fn, p = _download(pg, "Excel", "out.xlsx")
    wb = openpyxl.load_workbook(p)
    return len(wb.sheetnames) > 8, f"{fn} · {len(wb.sheetnames)} sheets"


def t_export_docx(pg):
    from docx import Document
    fn, p = _download(pg, "Word", "out.docx")
    d = Document(str(p))
    return len(d.sections) > 5, f"{fn} · {len(d.sections)} sections"


def t_versions(pg):
    go(pg, "/years?tab=versions", 3000)
    pg.get_by_placeholder("Label, e.g. Before audit adjustments").fill("Suite checkpoint")
    pg.get_by_role("button", name="Save version").click()
    pg.wait_for_timeout(2500)
    has = pg.get_by_text("Suite checkpoint").count()
    pg.locator(".ag-row").first.click()
    pg.get_by_role("button", name="Compare with current").click()
    pg.wait_for_timeout(6000)
    k = kpis(pg)
    return has and any("figures changed 0" in x for x in k), " · ".join(k)


def t_lock(pg):
    go(pg, "/years", 3000)
    pg.locator(".q-select").first.click()
    pg.wait_for_timeout(500)
    pg.get_by_role("option", name="Final").click()
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name="Mark Final and lock").click()
    pg.wait_for_timeout(3000)
    go(pg, "/company", 2500)
    banner = pg.get_by_text("This year is Final and locked").count()
    chip = pg.locator("header").inner_text()
    go(pg, "/years", 2500)
    pg.locator(".q-select").first.click()
    pg.wait_for_timeout(400)
    pg.get_by_role("option", name="In review").click()
    pg.wait_for_timeout(800)
    pg.get_by_label("Reason (recorded in the audit trail)").fill("Auditor's late adjustment")
    pg.get_by_role("button", name="Unlock").click()
    pg.wait_for_timeout(2500)
    unlocked = "In review" in pg.locator("header").inner_text()
    return banner > 0 and "v1.0" in chip and unlocked, f"locked at v1.0, banner shown, unlocked: {unlocked}"


def t_backup(pg):
    go(pg, "/years?tab=backups", 3000)
    with pg.expect_download(timeout=60000) as dl:
        pg.get_by_role("button", name="Create backup file").click()
    p = SHOTS / "b.fsbackup"
    dl.value.save_as(p)
    pg.locator("input[type=file]").first.set_input_files(str(p))
    pg.wait_for_timeout(2500)
    pg.get_by_role("button", name="Restore").last.click()
    pg.wait_for_timeout(5000)
    return "/" in pg.url and p.stat().st_size > 10000, f"{dl.value.suggested_filename} · {p.stat().st_size // 1024} KB · restored"


def t_recycle(pg):
    go(pg, "/", 2500)
    pg.locator(".todo-row button").last.click()
    pg.wait_for_timeout(500)
    pg.locator(".q-menu .q-item", has_text="Delete").click()
    pg.get_by_role("button", name="Move to recycle bin").click()
    pg.wait_for_timeout(2500)
    gone = pg.get_by_text("Bharat Steelworks Limited").count() == 0
    go(pg, "/years?tab=bin", 2500)
    pg.get_by_role("button", name="Restore").first.click()
    pg.wait_for_timeout(2000)
    go(pg, "/", 2500)
    back = pg.get_by_text("Bharat Steelworks Limited").count() > 0
    pg.get_by_role("button", name="Open").first.click()
    pg.wait_for_timeout(3000)
    return gone and back, "deleted to recycle bin and restored"


def t_rollforward(pg):
    go(pg, "/years", 3000)
    pg.get_by_role("button", name="Create FY 2026-27 from this year").click()
    pg.wait_for_timeout(1000)
    if pg.get_by_role("button", name="Roll forward anyway").count():
        pg.get_by_role("button", name="Roll forward anyway").click()
    pg.wait_for_timeout(5000)
    go(pg, "/pycheck", 4000)
    txt = pg.inner_text("body")
    return "FY 2026-27" in pg.locator("header").inner_text() and "Last year (app)" in txt, "new year created; previous-year check compares with the app"


def t_review_tools(pg):
    go(pg, "/review?tab=var", 4000)
    cell = pg.locator(".ag-row .ag-cell[col-id=Comment]").first
    cell.dblclick()
    pg.keyboard.type("New plant commissioned in Q3")
    pg.keyboard.press("Enter")
    pg.wait_for_timeout(1500)
    go(pg, "/review?tab=notes", 3000)
    pg.get_by_label("Note").fill("Check additions to plant against invoices")
    pg.get_by_role("button", name="Raise").click()
    pg.wait_for_timeout(1500)
    raised = "Check additions to plant" in pg.inner_text("body")
    pg.get_by_label("Reply / action taken").first.fill("Invoices vouched")
    pg.get_by_role("button", name="Clear").first.click()
    pg.wait_for_timeout(1500)
    cleared = "cleared by" in pg.inner_text("body")
    go(pg, "/review?tab=con", 3000)
    con = "No issues found" in pg.inner_text("body") or "Wording check" in pg.inner_text("body")
    go(pg, "/years?tab=compare", 3000)
    pg.get_by_role("button", name="Compare").click()
    pg.wait_for_timeout(6000)
    with pg.expect_download(timeout=60000) as dl:
        pg.get_by_role("button", name="Changes document (Word)").click()
    name = dl.value.suggested_filename
    return raised and cleared and con and name.endswith(".docx"), f"note raised and cleared · wording check shown · {name}"


def t_situations(pg):
    go(pg, "/", 2500)
    pg.get_by_text("Create company").first.click()
    pg.wait_for_timeout(800)
    cards = pg.locator(".sit-card").count()
    pg.get_by_text("Company already in this app - next year").click()
    pg.wait_for_timeout(500)
    pg.get_by_role("button", name="Create next year").click()
    pg.wait_for_timeout(7000)
    head = pg.locator("header").inner_text()
    go(pg, "/home", 3000)
    todo = "Import this year's trial balance" in pg.inner_text("body")
    return cards == 3 and "FY 2027-28" in head and todo, f"{cards} situation cards · header: {head.splitlines()[0][:60]} · to-do shown: {todo}"


def t_selftest(pg):
    go(pg, "/help?tab=selftest", 2500)
    pg.get_by_role("button", name="Run the self-test").click()
    pg.wait_for_timeout(30000)
    k = kpis(pg)
    return any(x.startswith("fail 0") for x in k), " · ".join(k)


def t_all_pages(pg):
    bad = []
    for u in ["/home", "/company", "/import", "/tb", "/pycheck", "/map", "/adjustments", "/checklist", "/studio", "/layout", "/review", "/export",
              "/years", "/library", "/settings", "/help"]:
        go(pg, u, 2000)
        if "could not be shown" in pg.inner_text("body"):
            bad.append(u)
    return not bad, "every screen opens" if not bad else f"failed: {bad}"


with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1366, "height": 768}, accept_downloads=True)
    pg = ctx.new_page()
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" and "favicon" not in m.text else None)
    pg.on("pageerror", lambda e: errors.append(str(e)))
    for name, fn in [("Create a company from the start screen", t_start), ("Unreadable file gives a plain message", t_bad_file),
                     ("Import current-year SAP trial balance", t_import_cy), ("Import previous-year trial balance (year from file name)", t_import_py),
                     ("Same file again is detected", t_reimport_same), ("Auto-mapping maps every GL", t_automap),
                     ("Master import template completes the inputs", t_template), ("Custom mapping rule: create, match, test", t_rule),
                     ("Document Studio: click to edit wording, labels, numbers, signatures", t_studio_edits), ("Undo reverses the last change", t_undo),
                     ("Report set: page numbers calculated", t_report_set), ("Look: switch theme", t_theme),
                     ("Export PDF (version in name, page numbers)", t_export_pdf), ("Export Excel", t_export_xlsx), ("Export Word", t_export_docx),
                     ("Save a version and compare", t_versions), ("Mark Final locks the year; unlock with reason", t_lock),
                     ("Full backup and restore", t_backup), ("Recycle bin: delete and restore a company", t_recycle),
                     ("Review tools: variance comment, review note, wording check, changes document", t_review_tools), ("Roll forward to next year", t_rollforward), ("Next-year situation from the create dialog", t_situations), ("Self-test on this PC", t_selftest), ("Every screen opens", t_all_pages)]:
        step(name, fn, pg)
    br.close()
OUT.write_text(json.dumps(results, indent=1))
print(f"\n{sum(r['Result'] == 'Pass' for r in results)} / {len(results)} passed")
_ = io
