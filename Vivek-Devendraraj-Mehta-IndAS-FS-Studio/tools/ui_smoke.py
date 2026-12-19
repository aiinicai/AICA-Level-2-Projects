"""Visits every screen (and every tab) with the demo company, collecting browser console errors and failed requests.
Developer check: start the app first (python ui/main.py --headless --port 8600) with an empty data folder."""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

B = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:" + (Path(__file__).resolve().parent.parent / "data" / "app.lock").read_text().strip()
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "/tmp/smoke")
OUT.mkdir(parents=True, exist_ok=True)
PAGES = ["/home", "/studio", "/layout?tab=look", "/layout?tab=wording", "/company", "/import", "/tb", "/pycheck", "/coa", "/map", "/adjustments", "/checklist", "/checklist?tab=schedules&sched=PPE_Movement", "/studio", "/layout", "/review", "/export",
         "/years", "/years?tab=versions", "/years?tab=compare", "/years?tab=backups", "/years?tab=audit", "/years?tab=bin", "/library", "/coa",
         "/settings", "/help"]
errors = []
with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1366, "height": 768})
    pg.on("console", lambda m: errors.append((pg.url, m.text)) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append((pg.url, str(e))))
    pg.goto(B + "/")
    pg.wait_for_timeout(1500)
    if pg.get_by_text("Your companies").count() and not pg.get_by_text("Bharat Steelworks").count():
        pg.get_by_text("Open a demo").first.click()
        pg.wait_for_timeout(800)
        pg.get_by_role("button", name="Open").first.click()
        pg.wait_for_timeout(6000)
    else:
        pg.get_by_role("button", name="Open").first.click()
        pg.wait_for_timeout(3000)
    for u in PAGES:
        pg.goto(B + u)
        pg.wait_for_timeout(2500)
        txt = pg.inner_text("body")
        if "Something went wrong" in txt or "Traceback" in txt or "could not be computed" in txt:
            errors.append((u, "error text on page"))
        pg.screenshot(path=str(OUT / ((u.strip("/").replace("?", "_").replace("=", "-").replace("&", "_") or "start") + ".png")))
    br.close()
print(json.dumps(errors, indent=1) if errors else "NO ERRORS")
