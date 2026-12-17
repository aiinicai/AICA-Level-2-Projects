"""Final checks for the Stage 8 fixes and the claims made by the app.

1. No network traffic: every request the app makes during a full run is file:, data: or blob:.
2. Standards banner and page: 13 of 18 SIAs and QSIA 1; SIA 140, 150, 220, 320, 330 and QSIA 2 shown as not addressed;
   the internal-controls statement is shown and printed in the reports.
3. Progress strip fits a narrow window without a scroll bar; DRAFT badge has a tip; tagline.
4. Milestone and sign-off dates use Day / Month / Year dropdowns.
5. Issue as FINAL with blank milestone dates: Cancel goes back, OK marks them "Not set (actual date used)".
6. Unsaved-work marker and the warning when the window is closed.
Run:  python tests/test_final_checks.py   (uses the small demo data)
"""
import asyncio, io, os, re, subprocess, sys, tempfile, zipfile
from playwright.async_api import async_playwright
os.environ.setdefault("AP_SMALL", "1")   # these checks use the small demo data
sys.path.insert(0, os.path.dirname(__file__)); from common import setup_and_load, pick, watch_errors

import common; DATA = os.path.join(common.DATA, "Raw_Data_Set_A")
results = []
def check(name, ok, info=""):
    results.append((name, bool(ok))); print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if info and not ok else ""))

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        ctx = await br.new_context(viewport={"width": 1000, "height": 760}, accept_downloads=True)
        pg = await ctx.new_page(); errs = watch_errors(pg); reqs = []
        pg.on("request", lambda r: reqs.append(r.url))
        await setup_and_load(pg, DATA)
        await pg.click("#btnRun"); await pg.wait_for_function("S.results && S.results.D", timeout=240000)

        # 2. standards claims
        await pg.click("[data-view=setup]")
        banner = await pg.inner_text(".stdbanner")
        check("Banner: helps with 13 of 18 SIAs and QSIA 1", "specific requirements of 13 of 18 SIAs and QSIA 1" in banner, banner[:200])
        off = await pg.eval_on_selector_all(".stdbanner .chip.off", "els => els.map(e => e.textContent)")
        check("Banner: not-addressed standards struck through", sorted(off) == sorted(["QSIA 2", "SIA 140", "SIA 150", "SIA 220", "SIA 320", "SIA 330"]), str(off))
        await pg.click("[data-view=standards]")
        std = await pg.inner_text("#view-standards")
        check("Standards page: internal controls statement", "does not evaluate the design, adequacy or operating effectiveness of internal controls" in std)
        for sid in ["SIA 140", "SIA 150", "SIA 220"]:
            row = await pg.inner_text(f"#std-{sid.replace(' ', '')}")
            check(f"Standards page: {sid} marked Not addressed", "Not addressed" in row, row[:120])
        unsupported = await pg.evaluate("""() => { const off = STANDARDS.filter(s => !s.support).map(s => s.id);
            return Object.entries(TEST_META).filter(([id, m]) => m.sia.some(x => off.includes(x))).map(([id]) => id).concat(MS.filter(m => off.some(o => m.sia.includes(o))).map(m => m.id)); }""")
        check("No test or milestone cites a standard that is not addressed", not unsupported, str(unsupported))
        obj = await pg.evaluate("DEFAULT_OBJ.internal")
        check("Default objective does not claim a controls evaluation", "internal controls" not in obj and "operating effectiveness" not in obj, obj)

        # 3. strip, badge, tagline
        ov = await pg.evaluate("(() => { const m = document.querySelector('#msStrip .ms'); return [m.scrollWidth, m.clientWidth]; })()")
        check("Progress strip fits a 1000 px window (no scroll bar)", ov[0] <= ov[1] + 1, str(ov))
        last = await pg.evaluate("(() => { const a = [...document.querySelectorAll('#msStrip .msi')].pop().getBoundingClientRect(), s = document.querySelector('#msStrip').getBoundingClientRect(); return a.right <= s.right; })()")
        check("Last milestone ('Final reports issued') is fully visible", last)
        tip = await pg.get_attribute("#draftBadge", "title")
        check("DRAFT badge has an explanation", tip and "Review & sign-off" in tip, str(tip))
        check("Tagline is 'Internal audit analytics'", (await pg.inner_text(".brand-sub")).strip() == "Internal audit analytics")
        check("Report D is not described as AI", "AI Risk" not in await pg.evaluate("JSON.stringify(REPORT_TITLES)"))

        # 4. milestone dates with dropdowns
        await pg.click("[data-view=setup]")
        check("Milestone dates use dropdowns (no dd-mm-yyyy boxes)", await pg.locator("input[type=date]").count() == 0)
        await pick(pg, "mst_files", 10, 12, 2026)
        check("Milestone target saved from the dropdowns", await pg.evaluate("S.msTargets.files") == "2026-12-10")

        # 6a. unsaved marker
        check("Save button shows unsaved work", "•" in await pg.inner_text("#btnSave"))
        async with pg.expect_download() as dl: await pg.click("#btnSave")
        await dl.value
        check("Saving the session clears the unsaved marker", "•" not in await pg.inner_text("#btnSave") and not await pg.evaluate("unsaved"))

        # 7. prior reports, auditor's observation, note on a red flag, report-level remarks
        import glob
        await pg.click("[data-view=followup]")
        await pg.set_input_files("#prFile", sorted(glob.glob(os.path.join(common.DATA, "Prior_Audit_Reports", "*"))))
        await pg.wait_for_function("S.prior.reports.length===5", timeout=60000); await pg.wait_for_timeout(800)
        if await pg.locator("#prKeepAll").count(): await pg.click("#prKeepAll")
        nrep = await pg.evaluate("S.results.D.all.filter(x => x.repeat.length).length")
        check("Prior reports read and repeat observations linked", await pg.evaluate("S.prior.items.filter(i=>i.confirmed).length") == 17 and nrep > 0, str(nrep))
        rx = await pg.evaluate("(() => { const x = S.results.D.all.find(x => x.repeat.length); return [x.parts.some(p => /Repeat/.test(p[0]) && p[1] === 10), repeatText(x)]; })()")
        check("Repeat adds +10 and a comment quoting the earlier report", rx[0] and rx[1].startswith("Repeat of an earlier observation"), rx[1][:120])
        await pg.fill("#obTitle", "Scrap sold without weighment slips"); await pg.select_option("#obCycle", "Inventory"); await pg.select_option("#obSev", "High")
        await pg.select_option("#obMethod", "Physical visit or count"); await pg.fill("#obDetail", "During the plant visit on 10-Dec-2026, scrap was loaded for sale without a weighment slip or gate pass.")
        await pg.fill("#obRoot", "No procedure for scrap sales"); await pg.fill("#obRisk", "Loss of revenue from scrap"); await pg.fill("#obRec", "Introduce weighment and gate pass for every scrap sale")
        await pg.click("#obSave"); await pg.wait_for_timeout(300)
        o = await pg.evaluate("(() => { const x = S.results.D.all.find(x => x.f.obs); return x ? [x.ref, x.priority, x.status] : null; })()")
        check("Auditor's observation joins the risk register", o and o[0] == "O1", str(o))
        await pg.click("[data-view=tests]"); await pg.evaluate("curReport = 'A'; openTest = 'A-GRN'; drawTests()")
        await pg.fill("[data-note^='grn']", "Discussed with the purchase head; GRNs were raised late for two of these invoices.")
        await pg.dispatch_event("[data-note^='grn']", "change"); await pg.check("[data-noteprint^='grn']")
        check("Auditor's note saved with the print option", await pg.evaluate("Object.values(S.notes).some(n => n.print && /purchase head/.test(n.text))"))

        # 5. issue as FINAL with blank milestone dates
        await pg.evaluate("""() => { usedFiles().forEach(f => { if (f.prep) f.prep.confirmed = true; });
            buildReportD().all.filter(x => x.status === 'Open').forEach(x => setFindingStatus(x.f.key, FSTATUS.internal[1], 'Reviewed in test'));
            S.signoff.partner = 'CA Partner'; S.signoff.conformance = 'full'; }""")
        await pg.click("[data-view=reports]")
        await pick(pg, "soDate", 30, 12, 2026)
        check("Review date rejects a future date", await pg.evaluate("S.signoff.reviewDate") != "2026-12-30" and await pg.is_visible("#toast:not(.hidden)"))
        await pick(pg, "soField", 5, 12, 2026); await pick(pg, "soDate", 15, 12, 2026)
        await pg.fill("#soOther", "The cooperation of the finance team is acknowledged."); await pg.dispatch_event("#soOther", "change")
        await pg.fill("#soLimits", "The fixed asset register was not provided."); await pg.dispatch_event("#soLimits", "change")
        await pg.fill("#soUdin", "26123456ABCDEF1234"); await pg.dispatch_event("#soUdin", "change")
        await pg.fill("#soPlace", "Pune"); await pg.dispatch_event("#soPlace", "change")
        check("Sign-off dates saved from the dropdowns", await pg.evaluate("[S.signoff.fieldwork, S.signoff.reviewDate].join()") == "2026-12-05,2026-12-15")
        check("UDIN saved", await pg.evaluate("S.signoff.udin") == "26123456ABCDEF1234")
        check("Place saved", await pg.evaluate("S.signoff.place") == "Pune")
        msgs = []
        async def on_dialog(d):
            msgs.append(d.message); await (d.dismiss() if len(msgs) == 1 else d.accept())
        pg.on("dialog", on_dialog)
        await pg.click("#soFinal"); await pg.wait_for_timeout(300)
        check("Reminder lists the blank milestone dates", msgs and "milestone target date(s) are not filled in" in msgs[0] and "Files received" not in msgs[0].split(":")[1].split(".")[0], msgs[0][:160] if msgs else "")
        check("Cancel keeps DRAFT and returns to the Engagement page", not await pg.evaluate("S.signoff.final") and await pg.is_visible("#view-setup"))
        await pg.click("[data-view=reports]"); await pg.click("#soFinal"); await pg.wait_for_timeout(300)
        check("OK issues the reports as FINAL", await pg.evaluate("pdfIsFinal()") and (await pg.inner_text("#draftBadge")) == "FINAL")
        rows = await pg.evaluate("timelineRows()")
        check("Blank targets shown as 'Not set (actual date used)'", sum(r[2] == "Not set (actual date used)" for r in rows) == 7 and any(r[2] == "10-Dec-2026" for r in rows), str([r[2] for r in rows]))
        pg.remove_listener("dialog", on_dialog)

        # reports: download all PDFs and read the consolidated Board report
        async with pg.expect_download() as dl: await pg.click("#pdfAll")
        path = await (await dl.value).path(); z = zipfile.ZipFile(path); names = z.namelist()
        check("All PDF reports generated", len(names) >= 10, str(len(names)))
        board = [n for n in names if "Board" in n][0]
        tmp = tempfile.mkdtemp(); z.extract(board, tmp)
        txt = re.sub(r"\s+", " ", subprocess.run(["pdftotext", os.path.join(tmp, board), "-"], capture_output=True, text=True).stdout)
        check("Board report: no DRAFT in file name once FINAL", "_DRAFT" not in board, board)
        check("Board report: internal controls statement in limitations", "does not evaluate the design, adequacy or operating effectiveness of internal controls" in txt)
        check("Board report: Annexure D lists paragraphs and standards not addressed", "Not addressed by the tool" in txt and "SIA 140 Internal Controls" in txt)
        check("Board report: timeline marks blank targets", "Not set (actual date used)" in txt)
        rest = txt.replace("risk management (SIA 140, SIA 150)", "").split("Not addressed by the tool")[0]
        check("Board report: auditor's observation, repeat marks, note and prior status", all(t in txt for t in ["Auditor's observation: Scrap sold", "REPEAT OF AN EARLIER OBSERVATION", "Repeat of an earlier observation (same type of issue", "Auditor's note: Discussed with the purchase head", "Status of prior audit observations"]))
        check("Board report: other matters and limitations encountered", "Other matters" in txt and "Limitations encountered during the audit: The fixed asset register was not provided" in txt)
        check("Board report: UDIN printed on cover and sign-off page", txt.count("26123456ABCDEF1234") == 2, txt.count("26123456ABCDEF1234"))
        check("Board report: Place printed on cover and sign-off page", "Place Pune" in txt and "Place: Pune" in txt, txt.count("Pune"))
        check("Board report: one processing statement, including online AI services", txt.count("No data was sent to any online service, including online AI services") == 1 and "Scoring is rule-based" not in txt)
        check("Use of Tools Memorandum generated", any("Use_of_Tools_Memorandum" in n for n in names), str([n for n in names if "Tool" in n]))
        check("Board report: SIA 140/150/220 named only where the report says they are not addressed", not re.search(r"SIA (140|150|220)\b", rest), re.findall(r".{60}SIA (?:140|150|220).{20}", rest)[:2])

        # validation card wording (Standards page)
        await pg.click("[data-view=standards]"); vt = await pg.inner_text("#view-standards")
        check("Validation card says these are not engagement results, with SIA ref. and red flag no.", "These are not results for your engagement" in vt and "SIA ref." in vt and "Red flag no. (validation run)" in vt and "1 are statistical" not in vt)
        # session round trip keeps prior points, observations and notes
        async with pg.expect_download() as dl: await pg.click("#btnSave")
        sess = await (await dl.value).path()
        await pg.evaluate("S.prior = { reports: [], items: [], learn: { cycles: {}, tests: {}, rejected: [] } }; S.obs = []; S.notes = {};")
        await pg.set_input_files("#sessionFile", sess); await pg.wait_for_timeout(500)
        if await pg.locator("#modalBtns button", has_text="Keep them").count(): await pg.click("#modalBtns button:has-text('Keep them')")
        await pg.wait_for_timeout(1000)
        check("Saved session restores prior points, observations and notes", await pg.evaluate("S.prior.items.length === 17 && S.obs.length === 1 && Object.keys(S.notes).length >= 1"))

        # 1. network
        bad = [u for u in reqs if not u.startswith(("file:", "data:", "blob:"))]
        check(f"No network requests during the whole run ({len(reqs)} requests, all local)", not bad, str(bad[:5]))
        check("No page errors", not errs, str(errs[:3]))

        # 6b. closing with unsaved work shows the browser's warning (any recorded change counts as unsaved work)
        await pg.evaluate("logEvent('Test change', 'after the session was saved')")
        dlg = []
        pg.on("dialog", lambda d: (dlg.append(d.type), asyncio.ensure_future(d.dismiss())))
        await pg.close(run_before_unload=True); await asyncio.sleep(1)
        check("Closing with unsaved work asks before leaving", "beforeunload" in dlg, str(dlg))
        await br.close()
    print(f"\n{sum(ok for _, ok in results)} of {len(results)} checks passed")
    sys.exit(0 if all(ok for _, ok in results) else 1)

asyncio.run(main())
