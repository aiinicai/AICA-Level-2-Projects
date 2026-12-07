"""
Self-check for the ROC Form Pre-filing Checker.

Runs every demo case through its checker (rules + saved AI responses) and confirms that each
planted problem is detected, and that the masking layer leaves no identifiers in the text that
would be sent to an AI model.

Run from the project folder:   python tests/run_tests.py
(No internet, API key or OCR engine is needed except for the scanned-deed checks, which are
skipped with a note if no OCR engine is installed.)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.ai_client import AIConfig          # noqa: E402
from core.leak_guard import scan             # noqa: E402
from core.ocr import available_backend, read_document  # noqa: E402
from core.pseudonymise import CaseVault       # noqa: E402
from core.tabular import read_table           # noqa: E402
from forms import registry                    # noqa: E402

CASES = ROOT / "demo" / "cases"

# form -> (folder, form file, {doc key: file}, settings, demo id, [(severity, words in the check name)])
EXPECTED = {
    "CHG-1": ("CHG-1 Meridian Agro Foods", "Form_CHG-1_Meridian.pdf",
              {"instrument": "Meridian Hypothecation Deed (scanned).pdf", "sanction": "Coastal Union Sanction Letter.pdf"},
              {"nominal_capital": 20000000}, "chg1_meridian",
              [("Error", "'Others' type of charge"), ("Error", "Amount secured in Sanction letter"),
               ("Warning", "Filing within 30 days"), ("Warning", "Rate of interest vs Sanction letter"),
               ("Warning", "Ranking of charge")]),
    "CHG-4": ("CHG-4 Meridian Agro Foods", "Form_CHG-4_Meridian.pdf",
              {"noc": "Eastern Progress NOC (scanned).pdf", "original": "Certificate of Registration of Charge.pdf"},
              {"nominal_capital": 20000000}, "chg4_meridian",
              [("Error", "Item 4(a)(i)"), ("Error", "Amount secured vs original"),
               ("Warning", "Date of satisfaction = repayment")]),
    "PAS-6": ("PAS-6 Kestrel Infra Projects", "Form_PAS-6_Kestrel.pdf",
              {"rta": "Alpha Registry RTA Certificate.pdf"}, {"nominal_capital": 60000000}, "pas6_kestrel",
              [("Error", "CDSL + NSDL + physical"), ("Error", "Reasons for physical holding"),
               ("Error", "CDSL shares vs RTA"), ("Warning", "Filed within 60 days")]),
    "MSME-1": ("MSME-1 Meridian Agro Foods", "Form_MSME-1_Meridian.pdf",
               {"vendors": "MSE vendor ledger Apr-Sep 2026.xlsx"}, {}, "msme1_meridian",
               [("Error", "'No.' column holds an amount"), ("Error", "Reason for delay"),
                ("Error", "vs ageing of vendor ledger"), ("Error", "missing from the form"),
                ("Warning", "Udyam registration numbers")]),
    "DPT-3": ("DPT-3 Meridian Agro Foods", "Form_DPT-3_Meridian.pdf",
              {"schedule": "Borrowings schedule FY 2025-26.xlsx"}, {"nominal_capital": 20000000}, "dpt3_meridian",
              [("Error", "Opening + received"), ("Warning", "Advances for goods / services"),
               ("Warning", "Filed by 30 June"), ("Warning", "Item 15 vs schedule: director")]),
}


def load(path: Path):
    data = path.read_bytes()
    if path.suffix.lower() in (".xlsx", ".csv"):
        return read_table(data, path.name)
    return read_document(data, path.name)


def main() -> int:
    ok = True
    ocr = available_backend()
    print(f"OCR engine: {ocr or 'none (scanned-document checks will be limited)'}\n")
    for form, (folder, fn, docs, settings, demo_id, expected) in EXPECTED.items():
        base = CASES / folder
        d = {k: load(base / v) for k, v in docs.items()}
        r = registry.checker(form).run(base / fn, d, settings)
        ai = registry.ai_checker(form)
        if ai:
            ai.run(r, d, AIConfig("cached", cache_key=demo_id))
        found = [(f.severity, f.check) for f in r.findings]
        print(f"{form}: {r.counts()}")
        for sev, words in expected:
            hit = any(s == sev and words.lower() in c.lower() for s, c in found)
            needs_ocr = any(x.scanned_pages for x in d.values() if hasattr(x, "scanned_pages")) and not ocr
            status = "PASS" if hit else ("SKIP (no OCR)" if needs_ocr else "FAIL")
            ok &= hit or needs_ocr
            print(f"   [{status}] expected {sev}: {words}")
        # masking: nothing identifying in what would be sent to the AI
        for log in r.ai_log:
            leaks = scan(log.get("sent", ""), [r.company])
            print(f"   [{'PASS' if not leaks else 'FAIL'}] no identifiers in masked AI text ({log['task']})")
            ok &= not leaks
        print()

    v = CaseVault()
    v.add_entity("COMPANY", "RAVI CHAND SAMPLE SONS PRIVATE LIMITED")
    masked = v.mask("AJIT CHAND SAMPLE | 120000000\nSAMPLE SHIPPING SERVICES PVT LTD | 110886\n"
                    "PAN AAACS1234K, CIN U63012WB1999PTC090383, mail a@b.com, Cash Credit limit")
    leaks = scan(masked, ["RAVI CHAND SAMPLE SONS PRIVATE LIMITED"])
    good = not leaks and "Cash Credit" in masked and "COMPANY_1 SHIPPING" not in masked
    print(f"[{'PASS' if good else 'FAIL'}] masking keeps directors / group companies separate and leaks nothing")
    ok &= good
    print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
