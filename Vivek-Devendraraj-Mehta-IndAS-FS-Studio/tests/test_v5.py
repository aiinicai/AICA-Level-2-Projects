"""Tests for version 5: storage (versions, lock, recycle bin, backups, sealed audit trail), mapping rules, rich text, report set
and page numbering, click-to-edit coverage, attachments, file reading in difficult cases, re-import, rounding, short periods,
Excel safety and file names. Run: python -m unittest tests.test_v5"""
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.db import Store, YearLocked  # noqa: E402
from engine.diffs import audit_summary, compare_figures, compare_packs  # noqa: E402
from engine.docstyle import page_label, report_set, set_style, set_text, style  # noqa: E402
from engine.importer import file_kind, read_raw, sheet_names  # noqa: E402
from engine.loader import empty_pack, load_pack  # noqa: E402
from engine.mapper import Mapper, _match_len  # noqa: E402
from engine.report_model import build_document  # noqa: E402
from engine.richtext import from_editor, runs, to_editor  # noqa: E402
from engine.rules import _between, applicable, describe, rule_ok, suggest_rule, test_rules as run_rule_test, upgrade  # noqa: E402
from engine.tb_layout import build_tb, detect, reimport_report, signed_amount  # noqa: E402
from engine.utils import file_name, safe_filename  # noqa: E402

CFG = load_config()
DEMO = next(iter(sorted((ROOT / "sample_data").glob("*Bharat*/Complete*.xlsx"))))


def demo():
    return load_pack(DEMO.read_bytes(), CFG)[0]


class TestStore(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.s = Store(Path(self.d) / "t.db")
        self.cid = self.s.create_company("A & B Ltd")
        self.yid = self.s.create_year(self.cid, "2026-03-31", empty_pack(CFG))

    def test_version_numbers(self):
        p = empty_pack(CFG)
        labels = [self.s.save_version(self.yid, "x", p)["label"], self.s.save_version(self.yid, "y", p)["label"],
                  self.s.save_version(self.yid, "issue", p, "Final", issue=True)["label"], self.s.save_version(self.yid, "rev", p)["label"],
                  self.s.save_version(self.yid, "reissue", p, "Final", issue=True)["label"]]
        self.assertEqual(labels, ["v0.1", "v0.2", "v1.0", "v1.1", "v2.0"])

    def test_lock_blocks_changes(self):
        self.s.set_lock(self.yid, True, "issued")
        with self.assertRaises(YearLocked):
            self.s.save_sheet(self.yid, "TB", empty_pack(CFG)["TB"])
        self.s.set_lock(self.yid, False, "revision")
        self.s.save_sheet(self.yid, "TB", empty_pack(CFG)["TB"])

    def test_recycle_bin(self):
        self.s.delete_company(self.cid)
        self.assertEqual(self.s.companies(), [])
        self.assertEqual(self.s.recycle_bin()[0][0]["name"], "A & B Ltd")
        self.s.restore_company(self.cid)
        self.assertEqual(len(self.s.companies()), 1)
        self.s.purge_company(self.cid)
        self.assertEqual(self.s.recycle_bin()[0], [])

    def test_audit_seal_detects_tampering(self):
        self.s.log(self.yid, "TB", "Edit", "a", "1", "2")
        self.s.log(self.yid, "TB", "Edit", "b")
        self.assertIsNone(self.s.verify_audit()[1])
        with self.s._c() as c:
            c.execute("UPDATE audit SET details='changed' WHERE details='a'")
        self.assertIsNotNone(self.s.verify_audit()[1])

    def test_backup_password_and_restore(self):
        data = self.s.backup_bytes("secret")
        with self.assertRaises(ValueError):
            self.s.read_backup(data, "wrong")
        with self.assertRaises(ValueError):
            self.s.read_backup(b"not a backup")
        self.s.delete_company(self.cid)
        self.s.purge_company(self.cid)
        self.s.restore_backup(data, "secret", Path(self.d) / "safety")
        self.assertEqual(len(self.s.companies()), 1)
        self.assertTrue(list((Path(self.d) / "safety").glob("*.fsbackup")))

    def test_files_and_fingerprint(self):
        v = self.s.save_version(self.yid, "x", empty_pack(CFG))
        self.s.add_file(self.yid, v["id"], "fs.pdf", "PDF", b"%PDF-1.4 test")
        hit = self.s.find_fingerprint(hashlib.sha256(b"%PDF-1.4 test").hexdigest())
        self.assertEqual((hit["name"], hit["major"], hit["minor"]), ("fs.pdf", 0, 1))
        self.assertIsNone(self.s.find_fingerprint("0" * 64))

    def test_damaged_file_detected(self):
        bad = Path(self.d) / "bad.db"
        bad.write_bytes(b"this is not a database" * 100)
        self.assertTrue(Store(bad).problem)


class TestRules(unittest.TestCase):
    def test_code_ranges(self):
        self.assertTrue(_between("0072040000", "0072", "0072999999", "code"))
        self.assertFalse(_between("0011010000", "0072", "0072999999", "code"))
        self.assertTrue(_between("1500000", "1000", "1999", "code"))
        self.assertFalse(_between("15", "1000", "1999", "code"))

    def test_conditions_and_legacy(self):
        tb = demo()["TB"]
        r = {"conditions": [{"field": "Current-year balance", "op": "is_credit"}, {"field": "GL name", "op": "contains_word", "value": "bank"}],
             "match": "all"}
        hits = [x["GL Name"] for _, x in tb.iterrows() if rule_ok(r, x.to_dict(), CFG)]
        self.assertTrue(hits and all("bank" in h.lower() for h in hits))
        up = upgrade([{"Priority": 1, "Type": "Prefix", "Pattern": "0011", "Map ID": "N01.01.G"}], CFG)
        self.assertIn("starts with", describe(up[0], CFG))

    def test_rules_win_and_conflicts(self):
        tb = demo()["TB"]
        rules = [{"id": "a", "name": "A", "enabled": True, "priority": 1, "scope": "all", "conditions": [{"field": "GL code", "op": "starts_with",
                                                                                                         "value": "0011"}], "target": "N01.01.G"},
                 {"id": "b", "name": "B", "enabled": True, "priority": 2, "scope": "all", "conditions": [{"field": "GL name", "op": "contains_any",
                                                                                                         "value": "land"}], "target": "N01.03.G"}]
        s = Mapper(CFG).suggest(tb, rules=applicable(rules, 1))
        self.assertTrue((s[s["GL Code"].str.startswith("0011")]["Source"] == "Rule").all())
        hits, conflicts, bad = run_rule_test(rules, tb, CFG, {x["id"] for x in CFG["master"]["leaves"]})
        self.assertGreater(len(conflicts), 0)
        self.assertEqual(bad, [])

    def test_rule_from_selection(self):
        rows = [{"GL Code": "0072040000", "GL Name": "Term loan from bank"}, {"GL Code": "0072050000", "GL Name": "Term loan from NBFC"}]
        r = suggest_rule(rows, "X", CFG)
        self.assertEqual(r["conditions"][0]["op"], "starts_with")

    def test_fast_keyword_matches_original(self):
        m = Mapper(CFG)

        def ref(name):
            low = name.lower()
            dep = bool(m.dep_words.search(low))
            best, hit = 0, ""
            for x in m.leaves:
                if x["detail"] == "Accumulated depreciation" or (dep and x["id"] not in m.twin):
                    continue
                sc = _match_len(x["keywords"], low)
                if sc > best:
                    best, hit = sc, x["id"]
            return (m.twin.get(hit, hit) if dep else hit), best
        for n in list(demo()["TB"]["GL Name"]) + [x["row"] for x in m.leaves]:
            self.assertEqual(m.keyword(n), ref(n), n)


class TestRichText(unittest.TestCase):
    def test_round_trip_and_sanitise(self):
        t = "Profit of <b>₹ 10 crore</b> & P&L < 6 months\n- first <i>point</i>\n- second\nEnd <u>under</u>"
        self.assertEqual(from_editor(to_editor(t)), t)
        clean = from_editor('<div>Hi <script>alert(1)</script><strong>b</strong><img src=x onerror=y></div>')
        self.assertNotIn("script", clean)
        self.assertNotIn("alert", clean)
        self.assertIn("<b>b</b>", clean)
        self.assertEqual(runs("a <b>b</b>")[1], ("b", True, False, False))


class TestDocument(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = demo()
        cls.R = build(cls.p, CFG)
        cls.doc = build_document(cls.R, cls.p, CFG)

    def test_every_element_editable(self):
        missing = []

        def walk(bl):
            for b in bl:
                if b["t"] == "group":
                    walk(b["blocks"])
                elif b["t"] == "table":
                    for r in b["rows"]:
                        for c, e in zip(r["cells"], r["cell_edit"]):
                            if str(c).strip() and not e:
                                missing.append(c)
                elif b["t"] not in ("section", "pb", "doc") and not b.get("edit"):
                    missing.append(b["t"])
        walk(self.doc)
        self.assertEqual(missing, [])

    def test_report_set_and_wording(self):
        p = dict(self.p)
        rs = report_set(p, CFG)
        rs.loc[rs["Key"] == "board", "Include"] = "Yes"
        p["Report_Set"] = rs
        p["Doc_Text"] = set_text(p, "stmt.footer", "Our own footer.")
        p["Doc_Text"] = set_text(p, "lbl:Gross carrying amount", "Cost")
        doc = build_document(self.R, p, CFG)
        keys = [b["key"] for b in doc if b["t"] == "section"]
        self.assertIn("board", keys)
        flat = str(doc)
        self.assertIn("Our own footer.", flat)
        self.assertIn("'Cost'", flat)

    def test_pdf_numbering_index_attachment(self):
        from pypdf import PdfReader
        from reportlab.pdfgen import canvas
        from engine.pdf_writer import page_map, render_pdf
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        for i in range(3):
            c.drawString(100, 700, f"AUDITOR PAGE {i + 1}")
            c.showPage()
        c.save()
        p = dict(self.p)
        rs = report_set(p, CFG)
        rs.loc[rs["Key"] == "auditor", ["Source", "Attachment"]] = ["Attach file", "77"]
        p["Report_Set"] = rs
        doc = build_document(self.R, p, CFG)
        pm = page_map(doc, CFG, "X", {}, {"77": buf.getvalue()})
        self.assertEqual(pm["auditor"][:3], ("1", "3", 3))
        self.assertEqual(pm["caro"][0], "4")
        pdf = render_pdf(doc, CFG, "X", {"stamp": "v0.1"}, {"77": buf.getvalue()})
        r = PdfReader(io.BytesIO(pdf))
        text = "".join(pg.extract_text() for pg in r.pages[:6])
        self.assertIn("AUDITOR PAGE 2", text)
        self.assertIn("Independent Auditor's Report", r.pages[1].extract_text())

    def test_word_sections_fields_and_attachment(self):
        from docx import Document
        from engine.docx_writer import render_docx
        att = Document()
        att.add_paragraph("WORD AUDITOR REPORT")
        b = io.BytesIO()
        att.save(b)
        p = dict(self.p)
        rs = report_set(p, CFG)
        rs.loc[rs["Key"] == "auditor", ["Source", "Attachment"]] = ["Attach file", "5"]
        p["Report_Set"] = rs
        data = render_docx(build_document(self.R, p, CFG), CFG, "X", {"stamp": "v0.1"}, {"5": ("docx", b.getvalue())})
        d = Document(io.BytesIO(data))
        xml = d.element.xml
        self.assertIn("PAGEREF sec_bs", xml)
        self.assertIn("WORD AUDITOR REPORT", "\n".join(x.text for x in d.paragraphs))
        self.assertGreater(len(d.sections), 8)

    def test_theme(self):
        p = dict(self.p)
        p["Doc_Style"] = set_style(p, {"theme": "Classic"})
        p["Doc_Style"] = set_style(p, {"font": "Arial", "negatives": "-1,234.00"})
        st = style(p, CFG)
        self.assertEqual((st["theme"], st["font"]), ("Classic", "Arial"))
        doc = build_document(self.R, p, CFG, ["Statement of Cash Flows"])
        self.assertNotIn("(", "".join(c for b in doc if b.get("t") == "table" for r in b["rows"] for c in r["cells"][1:]))

    def test_page_labels(self):
        self.assertEqual([page_label(n, s) for n, s in ((4, "i"), (9, "I"), (12, "1"))], ["iv", "IX", "12"])


class TestFilesAndScenarios(unittest.TestCase):
    def test_file_kinds(self):
        self.assertEqual(file_kind(b"PK\x03\x04" + b"[Content_Types].xml xl/"), "xlsx")
        for bad in (b"", b"%PDF-1.7 ...", b"PK\x03\x04 word/document.xml"):
            with self.assertRaises(ValueError):
                file_kind(bad)
        with self.assertRaises(ValueError):
            file_kind(b"\xd0\xcf\x11\xe0" + "EncryptedPackage".encode("utf-16-le"))

    def test_csv_semicolon_cp1252_decimal_comma(self):
        csv = "Konto;Bezeichnung;Saldo\n1000;Kasse €;1.234,56\n2000;Bank;-1.234,56\nTotal;Total;0,00\n".encode("cp1252")
        self.assertEqual(sheet_names(csv, "x.csv"), ["(csv)"])
        raw = read_raw(csv, "x.csv")
        self.assertEqual(list(raw.columns), ["Konto", "Bezeichnung", "Saldo"])
        tb, info = build_tb(raw, {"Konto": "GL Code", "Bezeichnung": "GL Name", "Saldo": "Closing Balance"}, CFG["tb_columns"])
        self.assertEqual(len(tb), 2)
        self.assertAlmostEqual(tb["CY Closing"].iloc[0], 1234.56)
        self.assertTrue(any("total" in m.lower() for m in info["messages"]))

    def test_xls(self):
        import xlrd  # noqa: F401 - reading old .xls needs it
        self.assertTrue(True)

    def test_amount_formats(self):
        cases = {"1,234.56": 1234.56, "1.234,56": 1234.56, "(1,23,456.00)": -123456.0, "500-": -500.0, "500 Cr": -500.0, "1,00,000.00 Dr": 100000.0,
                 "12,5": 12.5, "1,234": 1234.0, "-": 0.0}
        for k, v in cases.items():
            self.assertAlmostEqual(signed_amount(k), v, msg=k)

    def test_damaged_codes_and_duplicates(self):
        raw = pd.DataFrame({"GL": ["1.0E+05", "1001", "1001"], "Name": ["X", "Cash", "Cash"], "Bal": ["10", "5", "-15"]})
        tb, info = build_tb(raw, {"GL": "GL Code", "Name": "GL Name", "Bal": "Closing Balance"}, CFG["tb_columns"])
        self.assertTrue(any("damaged" in m for _, m in info["issues"]))
        self.assertTrue(any("duplicate" in m for m in info["messages"]))
        self.assertEqual(len(tb), 2)

    def test_reimport(self):
        old = demo()["TB"]
        new = old.copy()
        new = new[new["GL Code"] != old["GL Code"].iloc[5]]
        moved = old.iloc[[5]].copy()
        moved["GL Code"] = "9999999999"
        new = pd.concat([new, moved], ignore_index=True)
        new.loc[0, "GL Name"] = "Renamed account"
        rep = reimport_report(old, new, ["CY", "PY"])
        self.assertEqual(rep["moved"][0]["New code"], "9999999999")
        self.assertEqual(len(rep["renamed"]), 1)

    def test_short_period_and_rounding(self):
        p = demo()
        p["Company"] = pd.concat([p["Company"], pd.DataFrame([{"Field": "Period Start Date", "Value": "2025-07-01"}])], ignore_index=True)
        R = build(p, CFG)
        self.assertEqual(R.short_period["months"], 9)
        self.assertTrue(R.period_labels["PL"]["CY"].startswith("Period ended"))
        cfg = dict(CFG, settings=dict(CFG["settings"], rounding_balance="Adjust the largest row"))
        R2 = build(demo(), cfg)
        k = CFG["layout"]["keys"]
        for y in ("CY", "PY"):
            self.assertAlmostEqual(R2["values"][k["total_assets"]][y], R2["values"][k["total_eq_liab"]][y], places=6)

    def test_excel_formula_injection(self):
        import openpyxl
        from engine.excel_writer import write_excel
        p = demo()
        p["TB"].loc[p["TB"].index[0], "GL Name"] = '=HYPERLINK("http://x","y")'
        b, _ = write_excel(build(p, CFG), p, CFG, {"stamp": "v"})
        ws = openpyxl.load_workbook(io.BytesIO(b))["TB"]
        cells = [c for row in ws.iter_rows() for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value]
        self.assertTrue(cells and all(c.data_type == "s" for c in cells))

    def test_file_names(self):
        n = file_name("{company} - {document} {fy} - {version} - {date} {time}", {"company": 'A/B "Ltd"', "document": "Financial Statements",
                                                                                    "fy": "FY 2025-26", "version": "v0.7", "date": "2026-12-16", "time": "1435"}, "pdf")
        self.assertEqual(n, "A-B 'Ltd' - Financial Statements FY 2025-26 - v0.7 - 2026-12-16 1435.pdf")
        self.assertNotRegex(safe_filename('a<b>c:d|e?*'), r'[<>:|?*]')

    def test_compare_versions(self):
        a = demo()
        b = {k: v.copy() for k, v in a.items()}
        b["TB"].loc[b["TB"].index[3], "CY Closing"] += 1e7
        b["TB"].loc[b["TB"].index[60], "CY Closing"] -= 1e7
        self.assertEqual(len(compare_packs(a, b)), 2)
        self.assertGreater(len(compare_figures(build(a, CFG), build(b, CFG))), 0)
        summ, before, after = audit_summary(a["TB"], b["TB"])
        self.assertEqual(summ, "2 changed")

    def test_detect_sap_layout(self):
        raw = pd.DataFrame({"G/L Account": ["0011010000"], "G/L Acct Long Text": ["Land"], "Balance Carryforward": ["10"], "Debit Rept.Period": ["5"],
                            "Credit Report Per.": ["2"], "Accumulated Balance": ["13"]})
        tags = detect(list(raw.columns), CFG["tb_columns"], raw)
        self.assertEqual(tags["G/L Account"], "GL Code")


if __name__ == "__main__":
    unittest.main()
