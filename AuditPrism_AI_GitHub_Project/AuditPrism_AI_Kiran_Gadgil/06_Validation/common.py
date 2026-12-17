"""Shared Playwright helpers for the AuditPrism browser tests."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
def first(*paths):
    """The first path that exists (the scripts work both in the development folder and in the GitHub project folder)."""
    for p in paths:
        if p and os.path.exists(p): return os.path.abspath(p)
    raise SystemExit("Not found: " + " / ".join(p for p in paths if p))
APP = "file://" + first(os.environ.get("AP_APP"), os.path.join(HERE, "..", "build", "AuditPrism_AI.html"), os.path.join(HERE, "..", "01_App", "AuditPrism_AI.html"))
# data folders: set AP_DATA, or extract the data zips from 05_Data next to them
SMALL = bool(os.environ.get("AP_SMALL"))
DATA = first(os.environ.get("AP_DATA"), "/home/claude/stage0/output" + ("_small" if SMALL else ""),
             os.path.join(HERE, "..", "05_Data", "AuditPrism_Demo_Data_Small" if SMALL else "AuditPrism_Raw_Data_Full"))

async def pick(pg, pid, d, m, y):
    await pg.select_option(f"#{pid}_d", str(d)); await pg.select_option(f"#{pid}_m", str(m)); await pg.select_option(f"#{pid}_y", str(y))

async def setup_and_load(pg, folder, reviewer="CA Reviewer"):
    await pg.goto(APP)
    await pg.fill("#e_entity", "Shreeyash Engineering Pvt Ltd")
    await pick(pg, "e_from", 1, 4, 2025); await pick(pg, "e_to", 31, 3, 2026)
    await pg.fill("#e_prep", "KGG"); await pg.fill("#e_rev", reviewer)
    await pg.click("[data-scope=full]"); await pg.click("#e_conf"); await pg.click("#btnSetup")
    await pg.set_input_files("#inFolder", folder)
    await pg.wait_for_function("document.querySelector('#progLabel') && document.querySelector('#progLabel').textContent.startsWith('Done')", timeout=120000)
    await pg.click("[data-view=tests]"); await pg.wait_for_function("document.querySelector('#btnRun')", timeout=240000)

def watch_errors(pg):
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    return errs
