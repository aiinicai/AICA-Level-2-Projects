"""Self-test: python tests/test_engine.py  (runs in CI before the exe is built)."""
import glob
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.heads import derive
from engine.project import run_project, loan_schedule
from engine.cc_renewal import run_cc
from engine.extractor import extract_file, merge_extractions, write_template, extract_from_excel
from engine.excel_writer import write_project_excel, write_cc_excel
from engine.word_writer import write_project_report, write_cc_note


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok -", msg)


def main():
    out = tempfile.mkdtemp()
    print("Module 1 - project report")
    sched = loan_schedule(100, 12, 5, 6)
    check(abs(sum(r["principal"] for r in sched) - 100) < 1e-6, "term loan fully repaid within tenure")
    r = run_project({})
    check(all(abs(derive(s)["bs_difference"]) < 0.01 for s in r["statements"]), "projected balance sheets tally")
    check(r["avg_dscr"] and r["avg_dscr"] > 1, "DSCR computed")
    check(abs(sum(v for _, v in r["means_table"]) - r["project_cost"]) < 0.01, "means of finance = project cost")
    write_project_excel(os.path.join(out, "p.xlsx"), r)
    write_project_report(os.path.join(out, "p.docx"), r)
    check(os.path.getsize(os.path.join(out, "p.docx")) > 10000, "project report written")

    print("Module 2 - CC renewal from audited PDFs")
    pdfs = sorted(glob.glob(os.path.join(ROOT, "sample_data", "XYZ_Traders_Audited_*.pdf")))
    check(len(pdfs) == 2, "two sample audit reports present")
    m = merge_extractions([extract_file(f) for f in pdfs])
    check(m["labels"] == ["FY 2022-23", "FY 2023-24", "FY 2024-25"], "three years identified")
    check([s["sales"] for s in m["statements"]] == [380, 452, 540], "sales extracted")
    check(all(abs(derive(s)["bs_difference"]) < 0.01 for s in m["statements"]), "extracted balance sheets tally")
    check(any("emphasis of matter" in q for q in m["qualifications"]), "audit remark detected")
    c = run_cc(m["statements"], m["labels"], {"existing_limit": 50, "requested_limit": 75, "drawings": 2,
                                              "creditor_days": 35, "debtor_days": 60, "inventory_days": 55},
               m["qualifications"])
    check(0 < c["recommended"] <= 75, f"recommended limit {c['recommended']}")
    write_cc_excel(os.path.join(out, "c.xlsx"), c, m)
    write_cc_note(os.path.join(out, "c.docx"), c)

    print("T-format (proprietorship) PDF")
    t = extract_file(os.path.join(ROOT, "sample_data", "Sharma_Enterprises_TFormat_FY2024-25.pdf"))
    d = derive(t["statements"][0])
    check(abs(d["pat"] - 22.7) < 0.01, "net profit from T-format accounts")
    check(abs(d["bs_difference"]) < 0.01, "T-format balance sheet tallies")

    print("Scanned PDF (OCR)")
    from engine.ocr import OcrUnavailable
    try:
        sc = extract_file(os.path.join(ROOT, "sample_data", "XYZ_Traders_SCANNED_FY2024-25.pdf"))
        check(abs(sc["statements"][-1]["sales"] - 540) < 0.01, f"sales read from scanned PDF by {sc.get('ocr')}")
    except (ValueError, OcrUnavailable) as e:
        print("  skipped - no OCR engine on this machine:", str(e).splitlines()[0])

    print("Module 4 - provisional financials from ITR u/s 44AD")
    from engine.itr44ad import run_44ad, sample_case, parse_itr_json, BALANCING_OPTIONS
    from engine.itr_writer import write_44ad_excel, write_44ad_word
    for bal in BALANCING_OPTIONS:
        case = sample_case()
        case["general"]["balancing"] = bal
        for y in case["years"]:
            y["drawings"] = 5
        a = run_44ad(case)
        check(all(abs(derive(s)["bs_difference"]) < 0.01 for s in a["statements"]), f"balance sheets tally ({bal})")
        check(all(abs(derive(s)["pat"] - y["net_profit"]) < 0.001 for s, y in zip(a["statements"], a["years"])),
              "net profit equals presumptive income")
        check(all(abs(itr - st) < 0.001 for y in a["years"] for _, itr, st in y["recon"]), "ITR figures locked")
    write_44ad_excel(os.path.join(out, "i.xlsx"), a)
    write_44ad_word(os.path.join(out, "i.docx"), a)
    fa = a["years"][1]["fa_rows"]
    comp = next(x for x in fa if x["asset"] == "Computer")
    check(comp["carried"] and abs(comp["opening"] - 0.68) < 1e-6, "fixed asset WDV carried forward to next year")
    case = sample_case()
    case["years"][1]["purchases"] = 175
    b = run_44ad(case)
    check(abs(b["years"][1]["purchases"] - 175) < 1e-9 and abs(derive(b["statements"][1])["pat"] - 13.6) < 1e-6,
          "purchases option keeps declared profit")
    fy, vals, _ = parse_itr_json(os.path.join(ROOT, "sample_data", "Dummy_ITR4_FY2024-25.json"))
    check(fy == "FY 2024-25" and abs(vals["net_profit"] - 13.6) < 0.001, "ITR JSON imported")
    cc = run_cc(a["statements"], a["labels"], {"existing_limit": 25, "requested_limit": 35, "drawings": 5})
    check(cc["method_used"] == "Turnover", "44AD figures flow into CC assessment (turnover method)")

    print("Excel template round trip")
    path = write_template(os.path.join(out, "t.xlsx"), m["labels"], m["statements"])
    back = extract_from_excel(path)
    check(back["statements"][-1]["receivables"] == m["statements"][-1]["receivables"], "template re-read")
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
