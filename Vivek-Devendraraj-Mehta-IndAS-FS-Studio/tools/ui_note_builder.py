"""Browser test of the note builder on the open demo company (developer use):
1) account-based rows under an existing line (GLs matched by name words) and 2) an input-table disclosure shown always.
  python tools/ui_note_builder.py URL"""
import sys

from playwright.sync_api import sync_playwright

B = sys.argv[1]
errs = []


def dlg(pg):
    return pg.locator(".q-dialog").last


def pick(pg, label, option):
    dlg(pg).get_by_label(label, exact=True).first.click()
    pg.wait_for_timeout(400)
    pg.get_by_role("option", name=option).first.click()
    pg.wait_for_timeout(400)


def nxt(pg, name="Next"):
    dlg(pg).locator("button:visible", has_text=name).first.click()
    pg.wait_for_timeout(900)


def kpis(pg):
    return [x.replace("\n", " ").lower() for x in pg.locator(".kpi").all_inner_texts()]


with sync_playwright() as p:
    pg = p.chromium.launch().new_page(viewport={"width": 1500, "height": 1000})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(B + "/map")
    pg.wait_for_timeout(3500)
    before = kpis(pg)
    # 1. account-based rows under an existing line
    pg.goto(B + "/studio")
    pg.wait_for_timeout(3500)
    pg.get_by_role("button", name="Note / disclosure").click()
    pg.wait_for_timeout(1200)
    pick(pg, "Type", "Account-based (amounts from GLs)")
    dlg(pg).get_by_label("Title (as printed)").fill("Staff advances")
    pick(pg, "Statement line", "(BS_C_OFA)")
    feeds = dlg(pg).inner_text()
    print("feeds shown:", "Balance Sheet" in feeds, "Note table" in feeds)
    nxt(pg)
    dlg(pg).get_by_role("button", name="Add row").click()
    pg.wait_for_timeout(600)
    dlg(pg).get_by_placeholder("Row caption").first.fill("Advances to employees")
    dlg(pg).get_by_placeholder("GL name words a|b").first.fill("employee")
    dlg(pg).get_by_placeholder("Row caption").first.click()
    pg.wait_for_timeout(1200)
    print("match label:", [t for t in dlg(pg).locator(".hint").all_inner_texts() if "match" in t])
    nxt(pg)
    nxt(pg, "Preview")
    pv = dlg(pg).inner_text()
    print("preview has amounts:", any(ch.isdigit() for ch in pv.split("Advances to employees")[-1][:40]))
    nxt(pg)
    dlg(pg).locator("button:visible", has_text="Save").last.click()
    pg.wait_for_timeout(4000)
    if pg.locator(".q-dialog button:visible", has_text="Save").count():  # comparatives treatment for a GL with a previous-year balance
        print("comparatives question shown")
        pg.locator(".q-dialog button:visible", has_text="Save").last.click()
        pg.wait_for_timeout(3000)
    pg.goto(B + "/map")
    pg.wait_for_timeout(3500)
    print("mapping rows before / after:", [x for x in before if "rows" in x], [x for x in kpis(pg) if "rows" in x], [x for x in kpis(pg) if "not mapped" in x])
    # 2. input-table disclosure, always shown
    pg.goto(B + "/studio")
    pg.wait_for_timeout(3500)
    pg.get_by_role("button", name="Note / disclosure").click()
    pg.wait_for_timeout(1200)
    pick(pg, "Type", "Input table")
    dlg(pg).get_by_label("Title (as printed)").fill("Capacity expansion - new rolling mill")
    nxt(pg)
    dlg(pg).get_by_role("button", name="Add row").click()
    pg.wait_for_timeout(500)
    dlg(pg).get_by_placeholder("Row caption").first.fill("Capital expenditure approved")
    nxt(pg)
    dlg(pg).get_by_text("Always", exact=True).click()
    pg.wait_for_timeout(300)
    nxt(pg, "Preview")
    nxt(pg)
    dlg(pg).locator("button:visible", has_text="Save").last.click()
    pg.wait_for_timeout(4000)
    pg.goto(B + "/studio?sec=disc")
    pg.wait_for_timeout(3500)
    print("disclosure listed:", pg.get_by_text("Capacity expansion - new rolling mill").count() > 0)
    pg.goto(B + "/review")
    pg.wait_for_timeout(4000)
    print("review:", kpis(pg)[:3])
    pg.screenshot(path="/tmp/nb_review.png")
print("page errors:", errs)
