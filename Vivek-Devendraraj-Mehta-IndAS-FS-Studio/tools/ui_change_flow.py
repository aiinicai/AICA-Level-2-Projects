"""Browser test of a library change through scope, impact and apply (developer use): python tools/ui_change_flow.py URL"""
import sys

from playwright.sync_api import sync_playwright

B = sys.argv[1]
errs = []
with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1500, "height": 1000})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/library")
    pg.wait_for_timeout(4000)
    pg.get_by_placeholder("Filter (e.g. dividend, GST, lease)").fill("Advances to employees")
    pg.wait_for_timeout(1500)
    pg.locator(".ag-row .ag-cell[col-id='Statement line']").first.dblclick()
    pg.wait_for_timeout(1200)
    d = pg.locator(".q-dialog").last
    d.locator(".q-select").first.click()
    pg.wait_for_timeout(500)
    pg.get_by_role("option", name="(BS_C_OA)").first.click()
    pg.wait_for_timeout(400)
    d.get_by_role("button", name="Move").click()
    pg.wait_for_timeout(5000)
    d = pg.locator(".q-dialog").last
    body = d.inner_text()
    print("change dialog:", "This company" in body, "Years that will change" in body, "Open year" in body)
    pg.screenshot(path="/tmp/cf_dialog.png")
    d.get_by_role("button", name="Apply").click()
    pg.wait_for_timeout(6000)
    pg.goto(B + "/review")
    pg.wait_for_timeout(4000)
    print("review:", [x.replace("\n", " ") for x in pg.locator(".kpi").all_inner_texts()][:3])
    pg.goto(B + "/studio?sec=notes")
    pg.wait_for_timeout(4000)
    print("regroup paragraph in notes:", pg.get_by_text("regrouped to conform").count() > 0)
print("page errors:", errs)
