"""Screenshots for each step of the presentation guide, taken while running it from the start point (developer use).
  python tools/ui_guide_shots.py URL <presentation files folder>  ->  /tmp/shots/sNN.png"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

B, FILES = sys.argv[1], Path(sys.argv[2])
S = Path("/tmp/shots")
S.mkdir(exist_ok=True)


def go(pg, path, w=3500):
    pg.goto(B + path)
    pg.wait_for_timeout(w)


def shot(pg, n):
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(S / f"s{n:02d}.png"))


def later(pg):
    for b in ("Later", "Close", "OK"):
        if pg.get_by_role("button", name=b, exact=True).count():
            pg.get_by_role("button", name=b, exact=True).first.click()
            pg.wait_for_timeout(700)


def template(pg, f, n):
    go(pg, "/import")
    pg.locator("input[type=file]").first.set_input_files(str(f))
    pg.wait_for_timeout(9000)
    shot(pg, n)
    pg.get_by_role("button", name="Accept ticked sections").click()
    pg.wait_for_timeout(9000)
    later(pg)


with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1440, "height": 860})
    go(pg, "/")
    if pg.get_by_text("Close company").count():
        pg.get_by_text("Close company").first.click()
        pg.wait_for_timeout(2500)
    pg.locator(".todo-row", has_text="Bharat").first.get_by_role("button", name="Open").click()
    pg.wait_for_timeout(4500)
    later(pg)
    shot(pg, 1)
    pg.mouse.wheel(0, 250)
    shot(pg, 2)
    go(pg, "/years")
    shot(pg, 3)
    pg.get_by_role("button", name="Create FY 2025-26 from this year").click()
    pg.wait_for_timeout(1500)
    if pg.get_by_role("button", name="Roll forward anyway").count():
        pg.get_by_role("button", name="Roll forward anyway").click()
    pg.wait_for_timeout(6000)
    later(pg)
    shot(pg, 4)
    go(pg, "/import")
    pg.get_by_role("tab", name="Trial balance from ERP file").click()
    pg.wait_for_timeout(800)
    pg.locator("input[type=file]").last.set_input_files(str(next(FILES.glob("1 *"))))
    pg.wait_for_timeout(5000)
    shot(pg, 5)
    pg.get_by_role("button", name="Check", exact=True).click()
    pg.wait_for_timeout(4000)
    shot(pg, 6)
    pg.get_by_role("button", name="Import into the trial balance").click()
    pg.wait_for_timeout(6000)
    shot(pg, 7)
    later(pg)
    go(pg, "/map")
    shot(pg, 8)
    pg.get_by_role("button", name="Run auto-mapping").click()
    pg.wait_for_timeout(6000)
    go(pg, "/map")
    shot(pg, 9)
    go(pg, "/coa")
    shot(pg, 10)
    template(pg, next(FILES.glob("2 *")), 11)
    go(pg, "/adjustments")
    shot(pg, 12)
    template(pg, next(FILES.glob("3 *")), 13)
    go(pg, "/checklist")
    shot(pg, 14)
    go(pg, "/studio")
    pg.get_by_role("button", name="Note / disclosure").click()
    pg.wait_for_timeout(1500)
    d = pg.locator(".q-dialog").last
    d.get_by_label("Type", exact=True).first.click()
    pg.wait_for_timeout(400)
    pg.get_by_role("option", name="Text only").click()
    d.get_by_label("Title (as printed)").fill("Capacity expansion - new rolling mill")
    shot(pg, 15)
    for _ in range(6):
        if d.locator("button:visible", has_text="Save").count():
            break
        d.locator("button:visible", has_text="Next").or_(d.locator("button:visible", has_text="Preview")).first.click()
        pg.wait_for_timeout(900)
    d.locator("button:visible", has_text="Save").last.click()
    pg.wait_for_timeout(4000)
    go(pg, "/pycheck", 4500)
    shot(pg, 16)
    go(pg, "/studio?sec=notes", 4000)
    pg.get_by_role("button", name="Mark all reviewed").click()
    pg.wait_for_timeout(900)
    shot(pg, 17)
    pg.get_by_role("button", name="Mark reviewed").click()
    pg.wait_for_timeout(4000)
    go(pg, "/review", 5000)
    shot(pg, 18)
    go(pg, "/studio?sec=stm", 4000)
    pg.get_by_text("Balance Sheet", exact=True).first.click()
    pg.wait_for_timeout(2500)
    shot(pg, 19)
    pg.get_by_text("2,345.33").first.click()
    pg.wait_for_timeout(2500)
    shot(pg, 20)
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(800)
    for n, s in ((21, "Statement of Profit and Loss"), (22, "Statement of Changes in Equity"), (23, "Statement of Cash Flows")):
        pg.get_by_text(s, exact=True).first.click()
        pg.wait_for_timeout(2500)
        shot(pg, n)
    go(pg, "/studio?sec=notes", 4000)
    shot(pg, 24)
    go(pg, "/export")
    shot(pg, 25)
    shot(pg, 26)
    go(pg, "/home", 4000)
    shot(pg, 27)
print("shots:", sorted(x.name for x in S.glob("s*.png")))
