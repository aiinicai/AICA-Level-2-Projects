"""Round 6: table fitting (PDF and Word), template update review, the three starting situations."""
import io
import sys
import unittest
from pathlib import Path

import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.diffs import sheet_changes  # noqa: E402
from engine.loader import empty_pack, load_pack, normalise_sheet  # noqa: E402
from engine.mapper import Mapper  # noqa: E402
from engine.pdf_writer import _fonts  # noqa: E402
from engine.report_model import build_document  # noqa: E402
from engine.rollforward import roll_forward  # noqa: E402
from engine.situations import of_company, todo  # noqa: E402
from engine.tablefit import PAD, fit  # noqa: E402
from engine.template import apply_section, export_template, read_template  # noqa: E402

from reportlab.pdfbase.pdfmetrics import stringWidth  # noqa: E402

CFG = load_config()
DEMO = next(iter(sorted((ROOT / "sample_data").glob("*Bharat*/Complete*.xlsx"))))
PACK = load_pack(DEMO.read_bytes(), CFG)[0]
R = build(PACK, CFG)


class TestTableFit(unittest.TestCase):
    def test_every_cell_fits_one_size(self):
        st = CFG["doc_themes"]["themes"][next(iter(CFG["doc_themes"]["themes"]))]
        reg, bold, _ = _fonts(CFG, st.get("font", "Helvetica"))
        size, mn = float(st.get("table_size", 9)), float(st.get("min_table_size", 7))
        sizes, tables = set(), 0
        blocks = [x for b in build_document(R, PACK, CFG) for x in ([b] + b.get("blocks", []))]
        for b in blocks:
            if b.get("t") != "table":
                continue
            tables += 1
            avail = (842 if len(b["cols"]) >= 8 else 595) - 2 * 50
            w, s = fit(b, avail, reg, bold, size, mn)
            sizes.add(s)
            self.assertLessEqual(sum(w), avail + 0.5)
            for r in b["rows"]:
                for i, c in enumerate(r["cells"]):
                    if i < len(w) and b["cols"][i]["align"] != "L":  # numbers must sit on one line
                        self.assertLessEqual(stringWidth(str(c), bold, s) + PAD, w[i] + 0.6, (b.get("title"), c))
                    for word in str(c).split():  # no word is ever split
                        if i < len(w):
                            self.assertLessEqual(stringWidth(word, bold, s), w[i], (b.get("title"), word))
        self.assertGreater(tables, 20)
        self.assertLessEqual(len(sizes), 2, sizes)  # one size, a second only for an unusually wide table


class TestTemplateUpdate(unittest.TestCase):
    def setUp(self):
        self.mapper = Mapper(CFG)

    def _changes(self, data):
        res = read_template(data, PACK, CFG)
        out = []
        for sec, r in res.items():
            self.assertFalse(r["errors"], (sec, r["errors"]))
            for sh, df in apply_section(PACK, sec, r["data"], CFG, self.mapper, {}).items():
                out += [(sh, c) for c in sheet_changes(PACK.get(sh), df)]
        return out

    def test_round_trip_changes_nothing_and_has_help(self):
        b = export_template(PACK, CFG, "full")
        wb = openpyxl.load_workbook(io.BytesIO(b))
        self.assertIn("Fields", wb.sheetnames)
        self.assertTrue(str(wb["TB"].cell(1, wb["TB"].max_column).value).startswith("How to update"))
        self.assertEqual(self._changes(b), [])

    def test_one_edit_shows_before_after(self):
        wb = openpyxl.load_workbook(io.BytesIO(export_template(PACK, CFG, "full")))
        ws = wb["CF_Inputs"]
        old = ws.cell(4, 3).value
        ws.cell(4, 3).value = (old or 0) - 12345
        bio = io.BytesIO()
        wb.save(bio)
        ch = self._changes(bio.getvalue())
        self.assertEqual(len(ch), 1)
        self.assertEqual(ch[0][1]["Kind"], "Changed")


class TestSituations(unittest.TestCase):
    def test_existing_first_time(self):
        self.assertEqual(of_company(R.company, CFG)["id"], "existing_first")

    def test_next_year_after_first_year(self):
        p = {k: v.copy() for k, v in PACK.items()}
        co = p["Company"].set_index("Field")["Value"].to_dict()
        co.update({"First Financial Year": "Yes", "Period Start Date": "2025-06-01", "Auditor UDIN": "X"})
        p["Company"] = pd.DataFrame({"Field": list(co), "Value": list(co.values())})
        p2, _ = roll_forward(p, build(p, CFG), CFG)
        p2 = {k: normalise_sheet(v, k, CFG) for k, v in p2.items() if k in CFG["schema"]["sheets"]}
        c2 = p2["Company"].set_index("Field")["Value"]
        self.assertEqual(c2["First Financial Year"], "No")
        self.assertEqual(str(c2["Period Start Date"] or ""), "")
        R2 = build(p2, CFG)
        self.assertIsNone(R2.short_period)
        self.assertEqual(of_company(R2.company, CFG)["id"], "next_year")
        self.assertTrue(any("trial balance" in t for _, t, _ in todo(R2, p2, PACK, CFG)))

    def test_new_company_uses_incorporation_date(self):
        e = empty_pack(CFG)
        e["Company"] = pd.DataFrame({"Field": ["Company Name", "Financial Year End", "First Financial Year", "Date of Incorporation", "Starting Situation"],
                                     "Value": ["New Co", "2026-03-31", "Yes", "2025-08-01", "New company - first financial year"]})
        R3 = build(e, CFG)
        self.assertEqual(of_company(R3.company, CFG)["id"], "new")
        self.assertIsNotNone(R3.short_period)
        self.assertEqual(todo(R3, e, None, CFG), [])


if __name__ == "__main__":
    unittest.main()


class TestReviewTools(unittest.TestCase):
    def test_variance_and_consistency(self):
        from engine.review import consistency, variance_rows
        v = variance_rows(R, PACK, CFG)
        self.assertTrue(any(x["Needs comment"] for x in v))
        self.assertEqual(consistency(R, PACK, CFG), [])
        p = {k: x.copy() for k, x in PACK.items()}
        b = p["Narratives"]
        b.at[b.index[0], "Text"] = str(b.at[b.index[0], "Text"]) + " As at 31 March 2023 it had ₹ 9,999.99 crores. {compny_name}"
        issues = {x["Issue"] for x in consistency(R, p, CFG)}
        self.assertEqual(issues, {"Unknown field", "Year-end date from another year", "Amount not found in the statements"})

    def test_redline(self):
        from engine.redline import changes, redline_docx
        p = {k: x.copy() for k, x in PACK.items()}
        p["Adjustments"] = p["Adjustments"].iloc[2:].reset_index(drop=True)
        A, B = build_document(R, PACK, CFG), build_document(build(p, CFG), p, CFG)
        self.assertEqual(changes(A, A), [])
        data, n = redline_docx(A, B, "X", "v1", "v2")
        self.assertGreater(n, 5)
        self.assertTrue(data[:2] == b"PK")

    def test_review_notes(self):
        import tempfile
        from engine.db import Store
        s = Store(Path(tempfile.mkdtemp()) / "t.db")
        y = s.create_year(s.create_company("N Ltd"), "2026-03-31", PACK)
        s.add_note(y, "General", "Check PPE additions", "rev")
        self.assertEqual(s.open_notes(y), 1)
        s.set_note(s.notes(y)[0]["id"], "Cleared", "prep", "Invoices seen")
        self.assertEqual(s.open_notes(y), 0)
        self.assertTrue(s.verify_audit()[0] if isinstance(s.verify_audit(), tuple) else s.verify_audit())
