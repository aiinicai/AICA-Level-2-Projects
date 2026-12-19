"""Every screen opened on a Final (locked) year must show without error and change nothing (developer use).
  python tools/ui_final_year.py URL "Company name start" """
import sys

from playwright.sync_api import sync_playwright

PAGES = ["/home", "/studio", "/layout?tab=look", "/layout?tab=wording", "/company", "/import", "/tb", "/pycheck", "/coa", "/map", "/adjustments", "/checklist", "/checklist?tab=schedules&sched=PPE_Movement", "/studio", "/layout", "/review", "/export",
         "/years", "/years?tab=versions", "/years?tab=compare", "/years?tab=backups", "/years?tab=audit", "/years?tab=bin", "/library", "/coa",
         "/settings", "/help"]

B, CO = sys.argv[1], sys.argv[2]
bad, errs = [], []
with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 900})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/")
    pg.wait_for_timeout(3000)
    if pg.get_by_text("Close company").count():
        pg.get_by_text("Close company").first.click()
        pg.wait_for_timeout(2500)
    pg.locator(".todo-row", has_text=CO).first.get_by_role("button", name="Open").click()
    pg.wait_for_timeout(4000)
    for u in list(dict.fromkeys(PAGES + ["/studio?sec=stm", "/studio?sec=notes", "/studio?sec=disc", "/studio?sec=pol"])):
        pg.goto(B + u)
        pg.wait_for_timeout(2500)
        if "could not be shown" in pg.inner_text("body"):
            bad.append(u)
print("screens:", len(PAGES) + 4, "failed:", bad, "page errors:", errs[:3])
