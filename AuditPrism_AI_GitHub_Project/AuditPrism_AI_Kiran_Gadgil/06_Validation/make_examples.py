"""Runs a complete demo engagement on the small data set and saves the example outputs:
all PDF reports issued as FINAL, the Excel findings annexure and a saved session."""
import asyncio, os, shutil, sys, zipfile
from playwright.async_api import async_playwright
os.environ.setdefault("AP_SMALL", "1")   # these checks use the small demo data
sys.path.insert(0, os.path.dirname(__file__)); from common import setup_and_load, pick, watch_errors

import common; DATA = common.DATA
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/examples"

async def main():
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        br = await p.chromium.launch(); ctx = await br.new_context(viewport={"width": 1400, "height": 900}, accept_downloads=True)
        pg = await ctx.new_page(); errs = watch_errors(pg)
        await setup_and_load(pg, DATA + "/Raw_Data_Set_A")
        await pg.wait_for_function("S.results && S.results.D", timeout=240000)
        await pg.click("[data-view=setup]"); await pg.set_input_files("#elFile", DATA + "/Engagement_Letter/Engagement_Letter_IA-2025-26-07.pdf"); await pg.wait_for_timeout(3000)
        if not await pg.is_checked("#e_conf"): await pg.click("#e_conf")
        await pg.click("#btnSetup"); await pg.wait_for_timeout(500)
        print("letter:", await pg.evaluate("[S.eng.reference, S.eng.objectives && S.eng.objectives.slice(0, 60)].join(' | ')"))
        await pg.click("[data-view=tests]"); await pg.wait_for_function("S.results && S.results.D", timeout=240000)
        # expert report (management's actuary), recorded and evaluated
        await pg.evaluate("curReport = 'B'; openTest = 'B-EXP'; drawTests()")
        await pg.set_input_files("#xFile", DATA + "/Expert_Reports/Actuarial_Valuation_Gratuity_31-03-2026.pdf"); await pg.wait_for_timeout(3000)
        print("expert loaded:", await pg.evaluate("!!(S.experts.gratuity && S.experts.gratuity.file)"))
        # prior audit reports, an auditor's observation and a note on a red flag
        import glob
        await pg.click("[data-view=followup]")
        await pg.set_input_files("#prFile", sorted(glob.glob(DATA + "/Prior_Audit_Reports/*"))); await pg.wait_for_function("S.prior.reports.length===5", timeout=60000); await pg.wait_for_timeout(800)
        if await pg.locator("#prKeepAll").count(): await pg.click("#prKeepAll")
        await pg.screenshot(path=os.path.join(OUT, "_screen_prior.png"))
        await pg.evaluate("""() => addObservation({ title: 'Scrap sold without weighment slips', cycle: 'Inventory', dept: 'Materials / Stores', sev: 'High', amount: 0, method: 'Physical visit or count',
            detail: 'During the plant visit, scrap was loaded for sale without a weighment slip or gate pass.', rootCause: 'No written procedure for scrap sales', risk: 'Loss of revenue from scrap and possible pilferage',
            recommendation: 'Introduce weighment and a gate pass for every scrap sale, reviewed by Accounts', restricted: false })""")
        await pg.evaluate("""() => { const k = S.results.A.tests.find(t => t.id === 'A-GRN').findings[0].key; S.notes[k] = { text: 'Discussed with the purchase head: GRNs for these invoices were raised late; stores confirmed receipt.', print: true, by: 'KGG', time: nowIso() }; }""")
        await pg.click("[data-view=tests]"); await pg.evaluate("curReport = 'A'; openTest = 'A-GRN'; drawTests()"); await pg.wait_for_timeout(300)
        await pg.screenshot(path=os.path.join(OUT, "_screen_repeat.png"), full_page=False)
        # review every red flag, record a response for each action item, sign off
        await pg.evaluate("""() => { usedFiles().forEach(f => { if (f.prep) f.prep.confirmed = true; });
            const D = buildReportD();
            D.all.filter(x => x.status === 'Open').forEach(x => setFindingStatus(x.f.key, FSTATUS.internal[1], 'Verified with documents (demo)'));
            buildReportD(); respItems().forEach((x, i) => { S.responses[x.f.key] = { response: 'Accepted. Corrective action will be taken (demo response).', rootCause: 'Process gap (demo)', owner: 'Head of ' + x.f.dept, target: '2027-01-31', status: 'Accepted – action planned', time: nowIso() }; }); logEvent('Management response recorded', 'demo responses for all action items');
            Object.assign(S.msTargets, { setup: '2026-12-15', files: '2026-12-15', data: '2026-12-15', tests: '2026-12-15', review: '2026-12-16', resp: '2026-12-17', signoff: '2026-12-18', final: '2026-12-18' });
            S.signoff.otherMatters = 'We thank the management and staff of the Company for their cooperation during the audit.'; S.signoff.limits = 'The fixed asset register was not provided, so fixed assets were not covered by the analytics.'; S.signoff.partner = 'CA Engagement Partner (demo)'; S.signoff.conformance = 'full'; S.signoff.fieldwork = '2026-12-05'; S.signoff.draftDate = '2026-12-08'; S.signoff.reviewDate = '2026-12-15'; S.signoff.final = true; logEvent('Reports issued as FINAL', 'demo'); }""")
        await pg.click("[data-view=reports]")
        fin = await pg.evaluate("pdfIsFinal()"); print("FINAL:", fin)
        async with pg.expect_download() as dl: await pg.click("#pdfAll")
        zp = await (await dl.value).path(); z = zipfile.ZipFile(zp); z.extractall(OUT); print("PDFs:", len(z.namelist()))
        await pg.click("[data-view=tests]"); await pg.evaluate("curReport = 'D'; drawTests()")
        async with pg.expect_download() as dl: await pg.click("#btnAnnex")
        d = await dl.value; await d.save_as(os.path.join(OUT, d.suggested_filename))
        async with pg.expect_download() as dl: await pg.click("#btnSave")
        d = await dl.value; await d.save_as(os.path.join(OUT, d.suggested_filename))
        print("errors:", errs[:3]); await br.close()

asyncio.run(main())
