"""SIA 240 para 4.2 / A2(b): validate the build against known outcomes.
Runs the app on Set A (answer key with planted anomalies) and Set B (alternate formats),
checks every planted anomaly was detected, and writes tests/validation.json for the build."""
import asyncio, json, re, sys, datetime, os
import pandas as pd
from playwright.async_api import async_playwright
sys.path.insert(0, os.path.dirname(__file__)); from common import setup_and_load, watch_errors
from common import DATA as OUT
# planted anomaly -> (test id, regex over key + title + detail; None = any finding of that test)
MAP = {"A01": ("A-SPL", None), "A02": ("A-DUP", None), "A03": ("A-RND", r"RKSHARMA"), "A04": ("A-WKD", None), "A05": ("A-VEN", r"^coi:"),
  "A06": ("A-VEN", r"^share:bank"), "A07": ("A-RPT", None), "A08": ("A-RTP", None), "A09": ("A-GRN", None), "A10": ("A-BEN", r"Repairs"),
  "A11": ("A-NEG", None), "A12": ("A-WOF", None), "A13": ("A-TOT", r"typed|formula"), "B01": ("B-CHN", r"Revenue"), "B02": ("B-CUT", None),
  "B03": ("B-PCE", None), "B04": ("B-REG", None), "B05": ("B-SUS", None), "B06": ("B-SGN", r"[Cc]reditor|V\d{4}"), "B07": ("B-SGN", r"[Dd]ebtor|C\d{4}"),
  "B08": ("B-STK", None), "B09": ("B-BRS", r"not recorded in the books|not suppo|unrecorded|Unrecorded"), "B10": ("B-BRS", r"[Ss]tale"), "B11": ("B-CNF", None),
  "B12": ("B-CRT", None), "C01": ("C-SLO", r"non-moving"), "C02": ("C-PV", r"Components")}

BYTEST = {"Near-duplicate vendors": ("A-NDV", None), "Price variance by item": ("A-PRC", None), "Duplicate payments": ("A-DPY", None),
  "Narration keyword search": ("A-KEY", r"personal|to be identified|adjust later|details awaited"), "MSME payments": ("B-MSM", r"V0010|V0016"),
  "ITC vs GSTR-2B": ("B-2B", None), "Expert report": ("B-EXP", r"provision in the books|valuation covers")}
OLD = [("Threshold", "A-SPL", None), ("Duplicate testing", "A-DUP", None), ("Round-sum", "A-RND", r"RKSHARMA"), ("Weekend", "A-WKD", None),
  ("Related-party", "A-RPT", None), ("Bank: same party", "A-RTP", None), ("Invoice without goods", "A-GRN", None), ("Benford", "A-BEN", r"Repairs"),
  ("Negative stock", "A-NEG", None), ("Stock adjustments before", "A-WOF", None), ("Manipulated totals", "A-TOT", r"typed|formula"),
  ("MIS vs books", "B-CHN", r"Revenue"), ("Year-end cut-off", "B-CUT", None), ("Post-closing", "B-PCE", None), ("Register vs ledger", "B-REG", None),
  ("Suspense", "B-SUS", None), ("Stock ledger vs TB", "B-STK", None), ("BRS re-performance (stale", "B-BRS", r"[Ss]tale"),
  ("BRS re-performance", "B-BRS", r"not recorded in the books|not suppo"), ("Confirmations vs books", "B-CNF", None), ("Bank certificate", "B-CRT", None),
  ("Slow", "C-SLO", r"non-moving"), ("Book vs physical", "C-PV", r"Components")]
def bytest(r):
    t, a = str(r["Test that should catch it"]), str(r["Planted anomaly"])
    if t.startswith("Vendor master red flags"): return ("A-VEN", r"^coi:" if "employee" in a.lower() else r"^share:bank")
    if t.startswith("Sign anomalies"): return ("B-SGN", r"[Cc]reditor|V\d{4}" if "Creditor" in a else r"[Dd]ebtor|C\d{4}")
    for k, tid, rx in OLD:
        if t.startswith(k): return (tid, rx)
    if t.startswith("Gap and sequence"): return ("A-GAP", r"Cheque" if "Cheque" in a else r"Sales invoices")
    if t.startswith("GST compliance"): return ("B-GST", r"GSTIN|PAN inside" if "GSTIN" in a else r"charged")
    for k, v in BYTEST.items():
        if t.startswith(k): return v
    return ("?", None)

async def run(folder):
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": os.environ["AP_CHROME"]} if os.environ.get("AP_CHROME") else {}))
        pg = await b.new_page(viewport={"width": 1440, "height": 900}); errs = watch_errors(pg)
        await setup_and_load(pg, folder)
        if "Set_A" in folder:
            await pg.click("[data-rep='B']"); await pg.click("[data-test='B-EXP']")
            await pg.set_input_files("#xFile", OUT + "/Expert_Reports/Actuarial_Valuation_Gratuity_31-03-2026.pdf"); await pg.wait_for_timeout(2500)
        d = await pg.evaluate("""allResults().filter(R=>R.id!=='D').map(R=>({id:R.id,tests:R.tests.map((t,i)=>({id:t.id,ref:R.id+String(i+1).padStart(2,'0'),status:t.status,f:t.findings.map((f,j)=>({ref:R.id+String(i+1).padStart(2,'0')+'.'+(j+1),key:f.key,t:f.title,d:f.detail}))}))}))""")
        prior = None
        if "Set_A" in folder and os.path.isdir(OUT + "/Prior_Audit_Reports"):
            # prior-report follow-up: read the earlier reports, keep every suggestion, and record what was linked
            await pg.click("[data-view=followup]")
            files = sorted(os.path.join(OUT, "Prior_Audit_Reports", f) for f in os.listdir(OUT + "/Prior_Audit_Reports"))
            await pg.set_input_files("#prFile", files); await pg.wait_for_function(f"S.prior.reports.length==={len(files)}", timeout=60000); await pg.wait_for_timeout(1000)
            if await pg.locator("#prKeepAll").count(): await pg.click("#prKeepAll")
            prior = await pg.evaluate("""()=>({items:S.prior.items.map(i=>({text:i.text,tests:i.tests||[],linked:S.results.D.all.filter(x=>(x.repeat||[]).some(m=>m.item.id===i.id)).map(x=>x.ref)}))})""")
        ver = await pg.evaluate("APP_VERSION"); await b.close(); return d, errs, ver, prior

def main():
    ak = pd.read_excel(f"{OUT}/AuditPrism_Stage0_Answer_Key.xlsx", header=3).dropna(subset=["ID"])
    A, errA, ver, prior = asyncio.run(run(f"{OUT}/Raw_Data_Set_A"))
    tests = {t["id"]: t for R in A for t in R["tests"]}
    rows, used = [], set()
    for _, r in ak.iterrows():
        tid, rx = bytest(r)
        fs = tests.get(tid, {"f": []})["f"]
        hit = [f for f in fs if rx is None or re.search(rx, f"{f['key']} {f['t']} {f['d']}")]
        for f in hit: used.add(f["key"])
        rows.append({"id": r["ID"], "anomaly": r["Planted anomaly"], "test": tid, "sia": str(r.get("SIA anchor", "") or ""), "found": bool(hit), "ref": ", ".join(f["ref"] for f in hit[:3])})
    allf = [f for t in tests.values() for f in t["f"]]
    other = [f for f in allf if f["key"] not in used]
    expected = [f for f in other if re.search(r"TREAS01|CFO_ADMIN|Repairs|Om Sai|Profit|Other income|Employee cost|Finished Goods|MIS '|Mahalaxmi|C0009|normal month|margin|RKSHARMA|V0013|evaluation of the expert|data used|most unusual", f["t"] + f["d"])]
    B, errB, _, _ = asyncio.run(run(f"{OUT}/Raw_Data_Set_B_alternate_formats"))
    pv = None
    if prior:
        pk = pd.read_excel(f"{OUT}/AuditPrism_Stage0_Answer_Key.xlsx", sheet_name="Prior report follow-up", header=2).dropna(subset=["ID"])
        norm = lambda t: re.sub(r"[^a-z0-9]", "", re.sub(r"^\s*\(?[ivx]{1,5}\)(\s*\([a-h]\))?\s*", "", str(t)).lower())[:40]
        def find(start): return next((i for i in prior["items"] if norm(i["text"]).startswith(norm(start)[:35])), None)
        exp = pk[pk["ID"] != "-"]; clean = pk[pk["ID"] == "-"]
        read = [find(r["Earlier observation (start)"]) for _, r in exp.iterrows()]
        rep_exp = [(r, it) for (_, r), it in zip(exp.iterrows(), read) if r["Repeat this year?"] == "Yes"]
        rep_ok = sum(1 for r, it in rep_exp if it and it["linked"]); norep = [(r, it) for (_, r), it in zip(exp.iterrows(), read) if r["Repeat this year?"] == "No"]
        false_rep = sum(1 for r, it in norep if it and it["linked"]); clean_hit = sum(1 for _, r in clean.iterrows() if find(r["Earlier observation (start)"]))
        pv = f"{sum(1 for x in read if x)} of {len(exp)} earlier points read from 5 reports; {clean_hit} of {len(clean)} clean CARO clauses picked up; {rep_ok} of {len(rep_exp)} expected repeats linked; {false_rep} false repeats"
    perfB = sum(t["status"] == "Performed" for R in B for t in R["tests"]); totB = sum(len(R["tests"]) for R in B)
    v = {"date": datetime.date.today().strftime("%d-%b-%Y"), "version": ver, "dataset": "Shreeyash Engineering Pvt Ltd, FY 2025-26 (Set A, 21 files and an actuarial report)",
         "planted": len(rows), "detected": sum(r["found"] for r in rows), "other": len(other), "otherExpected": len(expected),
         "setB": f"{perfB} of {totB} tests performed on 5 alternate-format files, no errors" if not errB else f"errors: {errB[:2]}", "prior": pv, "rows": rows}
    json.dump(v, open(os.path.join(os.path.dirname(__file__), "validation_small.json" if os.environ.get("AP_SMALL") else "validation.json"), "w"), indent=1)
    print(f"Detected {v['detected']}/{v['planted']}; other red flags {v['other']} (expected-type {v['otherExpected']}); Set B: {v['setB']}; prior: {pv}; page errors A: {errA}")
    for r in rows:
        if not r["found"]: print("MISSED", r)
    for f in other: print("  other:", f["ref"], f["t"][:90])
main()
