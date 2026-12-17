# Automated tests — run: python test_hr_payroll_audit_copilot.py
import os, sys, tempfile, unittest
from datetime import date
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
import hr_payroll_audit_copilot as app

PE = date(2026, 11, 30)
TMP = Path(tempfile.mkdtemp(prefix="hrcop_"))


def pipeline(pay_raw, hr_raw=None):
    pay = app.standardize(pay_raw)
    if hr_raw is not None:
        pay = app.merge_hr(pay, app.standardize(hr_raw, payroll=False))
    else:
        pay = pay.assign(in_hr=True)
    pa = app.PrivacyAgent()
    m = pa.anonymize(pay)
    return pa, m, app.AuditAgent().run(m, pa.fp, app.Rules(period_end=PE))


# ---------- core engine ----------
class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pay, cls.hr = app.demo_data(PE)
        cls.pa, cls.m, cls.exc = pipeline(cls.pay, cls.hr)

    def test_five_rules_detected(self):
        rules = set(self.exc["Rule"])
        for r in ["Ghost Employee", "Duplicate Bank IBAN", "Unapproved Salary Spike", "Friday OT Underpayment", "EOSI Accrual Gap"]:
            self.assertIn(r, rules)

    def test_no_false_positives(self):
        self.assertEqual(sorted(self.exc["Alias"].unique()), ["EMP-0003", "EMP-0005", "EMP-0010", "EMP-0014", "EMP-0018", "EMP-0022"])

    def test_kwd_math(self):
        e = self.exc.set_index("Rule")
        self.assertEqual(e.loc["Friday OT Underpayment", "Expected (KWD)"], 45.0)
        self.assertEqual(e.loc["Friday OT Underpayment", "Variance (KWD)"], 15.0)
        self.assertEqual(e.loc["Unapproved Salary Spike", "Variance (KWD)"], 450.0)
        self.assertAlmostEqual(app.eosi_required(1500, 9), 5 * 15 * 1500 / 26 + 4 * 1500, places=6)
        self.assertEqual(app.eosi_required(1000, 40), 18000)
        self.assertEqual(app.kwd(1.0005), 1.001)

    def test_duplicate_confirmed(self):
        d = self.exc[self.exc["Rule"] == "Duplicate Bank IBAN"]
        self.assertEqual(len(d), 2)
        self.assertTrue(d["Finding"].str.contains("CONFIRMED").all())

    def test_last4_collision_is_possible_only(self):
        p = self.pay.copy()
        p.loc[5, "IBAN"] = p.loc[2, "IBAN"][:-8] + "99999999"
        p.loc[6, "IBAN"] = p.loc[2, "IBAN"][:-8] + "11119999"
        _, _, exc = pipeline(p, self.hr)
        d = exc[(exc["Rule"] == "Duplicate Bank IBAN") & exc["Alias"].isin(["EMP-0006", "EMP-0007"])]
        self.assertEqual(len(d), 2)
        self.assertTrue(d["Finding"].str.contains("possible").all())

    def test_masking(self):
        dump = self.m.to_csv(index=False)
        for _, r in self.pay.iterrows():
            self.assertNotIn(r["Employee Name"], dump)
            self.assertNotIn(r["Civil ID"], dump)
            self.assertNotIn(r["IBAN"], dump)
        self.assertTrue(self.m["civil_hash"].str.fullmatch(r"[0-9a-f]{64}").all())
        self.assertTrue(self.m["iban_masked"].str.match(r"^KW\*+\d{4}$").all())
        self.assertEqual(self.pa.guard(dump.replace(",", " ")), [])

    def test_prompt_is_clean_and_guard_catches_leaks(self):
        p = app.DraftingAgent.build_prompt(self.exc, app.Rules(period_end=PE))
        self.assertEqual(self.pa.guard(p), [])
        self.assertTrue(self.pa.guard(p + " " + self.pay.loc[0, "IBAN"]))
        self.assertTrue(self.pa.guard(p + " " + self.pay.loc[0, "Civil ID"]))
        self.assertTrue(self.pa.guard(p + " " + self.pay.loc[0, "Employee Name"]))

    def test_offline_draft(self):
        q = app.DraftingAgent.offline(self.exc, app.Rules(period_end=PE))
        self.assertIn("AQ-001", q)
        self.assertIn("Art. 67", q)
        self.assertEqual(self.pa.guard(q), [])

    def test_key_from_other_run_is_rejected(self):
        pa2, m2, exc2 = pipeline(self.pay.iloc[::-1].reset_index(drop=True), self.hr)
        self.assertTrue(pa2.key_matches(pa2.vault, m2, exc2["Alias"]))
        self.assertFalse(pa2.key_matches(self.pa.vault, m2, exc2["Alias"]))

    def test_key_vault(self):
        f = TMP / "k.hrkey"
        app.KeyVault.save(f, self.pa.vault, "Str0ngPass!")
        self.assertEqual(app.KeyVault.load(f, "Str0ngPass!"), self.pa.vault)
        with self.assertRaises(ValueError):
            app.KeyVault.load(f, "wrong-pass")
        self.assertNotIn(self.pay.loc[0, "Employee Name"], f.read_text())

    def test_payroll_only_terminated_status(self):
        p = self.pay.copy()
        p["Status"] = "Active"
        p.loc[0, "Status"] = "Resigned"
        _, _, exc = pipeline(p)
        self.assertIn("EMP-0001", set(exc[exc["Rule"] == "Ghost Employee"]["Alias"]))

    def test_not_in_hr_master_is_ghost(self):
        _, _, exc = pipeline(self.pay, self.hr.drop(index=7))
        self.assertIn("EMP-0008", set(exc[exc["Rule"] == "Ghost Employee"]["Alias"]))

    def test_export_three_tabs_no_pii(self):
        from openpyxl import load_workbook
        f = TMP / "wp.xlsx"
        so = pd.DataFrame({"Ref": self.exc["Ref"], "Alias": self.exc["Alias"], "Rule": self.exc["Rule"],
                           "Severity": self.exc["Severity"], "Decision": "Cleared – valid", "Reviewer Comment": ""})
        app.ExportAgent.export(f, self.m, self.exc, app.DraftingAgent.offline(self.exc, app.Rules(period_end=PE)), so, {"Test": "1"})
        wb = load_workbook(f)
        self.assertEqual(wb.sheetnames, ["1_Masked_Payroll", "2_Audit_Exceptions", "3_AI_Queries_SignOff"])
        text = " ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
        self.assertEqual(self.pa.guard(text), [])
        self.assertEqual(wb["2_Audit_Exceptions"]["G1"].value, "Expected (KWD)")


# ---------- file ingestion ----------
class Loaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pay, _ = app.demo_data(PE)

    def roundtrip(self, f):
        df = app.standardize(app.load_any(f))
        self.assertEqual(len(df), len(self.pay))
        self.assertAlmostEqual(df["basic"].sum(), self.pay["Basic Salary"].sum(), places=3)
        self.assertEqual(df.loc[0, "civil_id"], self.pay.loc[0, "Civil ID"])
        return df

    def test_csv(self):
        f = TMP / "p.csv"
        self.pay.to_csv(f, index=False)
        self.roundtrip(f)

    def test_xlsx_with_title_rows_and_numeric_ids(self):
        f = TMP / "p.xlsx"
        p = self.pay.copy()
        p["Civil ID"] = p["Civil ID"].astype("int64")
        with pd.ExcelWriter(f) as xw:
            pd.DataFrame([["ACME Co — Payroll Register Nov 2026"], [""]]).to_excel(xw, index=False, header=False)
            p.to_excel(xw, index=False, startrow=3)
        self.roundtrip(f)

    def test_json(self):
        f = TMP / "p.json"
        self.pay.to_json(f, orient="records")
        self.roundtrip(f)

    def test_pdf_table(self):
        from reportlab.lib.pagesizes import A3, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
        cols = ["Employee ID", "Employee Name", "Civil ID", "IBAN", "Basic Salary", "Net Pay", "Hire Date"]
        f = TMP / "p.pdf"
        SimpleDocTemplate(str(f), pagesize=landscape(A3)).build([Table([cols] + self.pay[cols].astype(str).values.tolist(),
                                                                         style=TableStyle([("GRID", (0, 0), (-1, -1), 0.5, "black")]))])
        try:
            df = app.standardize(app.load_any(f))
        except RuntimeError as e:
            self.skipTest(str(e))
        self.assertEqual(len(df), len(self.pay))

    def test_image_is_handled(self):
        from PIL import Image
        f = TMP / "p.jpg"
        Image.new("RGB", (400, 100), "white").save(f)
        with self.assertRaises((RuntimeError, ValueError)):
            app.load_any(f)

    def test_image_ocr_scan(self):
        from PIL import Image, ImageDraw, ImageFont
        cols = ["Employee ID", "Employee Name", "Civil ID", "IBAN", "Status", "Hire Date", "Basic Salary", "Net Pay"]
        rows = [cols] + [[f"{v:.3f}" if isinstance(v, float) else str(v) for v in r] for r in self.pay[cols].values.tolist()]
        try:
            font = ImageFont.truetype("arial.ttf", 20)
        except OSError:
            self.skipTest("Arial font not available")
        cw = [max(int(font.getlength(r[i])) for r in rows) + 40 for i in range(len(cols))]
        img = Image.new("RGB", (sum(cw) + 60, len(rows) * 36 + 60), "white")
        d = ImageDraw.Draw(img)
        for i, r in enumerate(rows):
            x = 30
            for j, c in enumerate(r):
                d.text((x, 30 + i * 36), c, fill="black", font=font)
                x += cw[j]
        f = TMP / "scan.png"
        img.save(f)
        try:
            df = app.standardize(app.load_any(f))
        except RuntimeError as e:
            self.skipTest(f"no OCR engine: {e}")
        self.assertEqual(len(df), len(self.pay))
        self.assertGreaterEqual((df["civil_id"] == self.pay["Civil ID"]).mean(), 0.95)
        self.assertGreaterEqual((df["iban"] == self.pay["IBAN"]).mean(), 0.95)
        self.assertAlmostEqual(df["basic"].sum(), self.pay["Basic Salary"].sum(), delta=1)

    def test_ocr_fix(self):
        cases = {"EIOOI": "E1001", "KWI8BBYN6915640410423468535606": "KW18BBYN6915640410423468535606",
                 "2018- 04—04": "2018-04-04", "1,5OO.OOO": "1,500.000", "Ahmad Al-Sabah": "Ahmad Al-Sabah",
                 "EOSI": "EOSI", "Active": "Active", "Sales": "Sales"}
        for raw, want in cases.items():
            self.assertEqual(app.ocr_fix(raw), want, raw)

    def test_bad_inputs_give_clear_errors(self):
        f = TMP / "x.docx"
        f.write_text("x")
        with self.assertRaises(ValueError):
            app.load_any(f)
        with self.assertRaises(FileNotFoundError):
            app.load_any(TMP / "missing.xlsx")
        with self.assertRaises(ValueError):
            app.standardize(pd.DataFrame({"foo": [1], "bar": [2]}))

    def test_messy_values(self):
        df = pd.DataFrame({"Emp No": ["A1", "A2", None], "Name": ["X Y", "Z W", None],
                           "Basic": ["KWD 1,200.500", "500", None], "IBAN": ["kw81 cbku 0000 1234 5678 9012 3456 78", "", None],
                           "Hire Date": ["15/03/2019", "garbage", None], "Friday OT Hours": ["4", "", None], "EOSI Accrued": ["0", "0", None]})
        pa, m, exc = pipeline(df)
        self.assertEqual(len(m), 2)
        self.assertEqual(pa.vault["EMP-0001"]["iban"], "KW81CBKU0000123456789012345678")
        self.assertAlmostEqual(m.loc[0, "basic"], 1200.5)
        self.assertIn("EOSI Data Gap", set(exc["Rule"]))


# ---------- regression: real-world file quirks ----------
class Quirks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pay, cls.hr = app.demo_data(PE)

    def test_placeholder_term_dates_not_ghosts(self):
        h = self.hr.copy()
        h["Termination Date"] = "1900-01-01"
        _, _, exc = pipeline(self.pay, h)
        self.assertEqual(set(exc[exc["Rule"] == "Ghost Employee"]["Alias"]), {"EMP-0005"})

    def test_leading_zero_ids_join(self):
        p, h = self.pay.copy(), self.hr.copy()
        p["Employee ID"] = p["Employee ID"].str.replace("E", "00")
        h["Employee ID"] = h["Employee ID"].str.replace("E", "")
        _, _, exc = pipeline(p, h)
        self.assertEqual(set(exc[exc["Rule"] == "Ghost Employee"]["Alias"]), {"EMP-0005"})

    def test_unmatched_hr_raises(self):
        h = self.hr.copy()
        h["Employee ID"] = "X" + h["Employee ID"]
        with self.assertRaises(ValueError):
            pipeline(self.pay, h)

    def test_missing_eosi_column_skips_rule(self):
        _, _, exc = pipeline(self.pay.drop(columns=["EOSI Accrued"]), self.hr)
        self.assertNotIn("EOSI Accrual Gap", set(exc["Rule"]))

    def test_numeric_ids_do_not_block_guard(self):
        p, h = self.pay.copy(), self.hr.copy()
        p["Employee ID"] = h["Employee ID"] = [str(650 + i) for i in range(len(p))]
        pa, _, exc = pipeline(p, h)
        self.assertEqual(pa.guard(app.DraftingAgent.build_prompt(exc, app.Rules(period_end=PE))), [])

    def test_formats(self):
        df = pd.DataFrame({"Emp ID": ["A1", "A2", "TOTAL"], "Name": ["X Y", "Z W", ""], "Basic": ["K.D. 1,250.000", "900", "2150"],
                           "Basic ": ["dup", "dup", "dup"], "Approved By": ["Boss", "Boss", ""],
                           "Hire Date": ["2019-01-31T00:00:00Z", "43831", "x"], "Friday OT Hours": ["8:30", "2", ""],
                           "Friday OT Paid": ["0", "0", "0"], "Salary Change Approved": [1.0, None, None]})
        pa, m, exc = pipeline(df)
        self.assertEqual(len(m), 2)
        self.assertEqual(m.loc[0, "basic"], 1250.0)
        self.assertEqual(m.loc[0, "fri_hours"], 8.5)
        self.assertEqual(m.loc[0, "hire_date"], pd.Timestamp("2019-01-31"))
        self.assertEqual(m.loc[1, "hire_date"], pd.Timestamp("2020-01-01"))
        self.assertNotIn("Boss", m.to_csv())

    def test_formula_text_safe_in_export(self):
        from openpyxl import load_workbook
        _, m, exc = pipeline(self.pay, self.hr)
        so = pd.DataFrame({"Ref": ["AQ-001"], "Alias": ["EMP-0001"], "Rule": ["x"], "Severity": ["Low"],
                           "Decision": ["Cleared – valid"], "Reviewer Comment": ["=SUM(A1:A2)"]})
        f = TMP / "f.xlsx"
        app.ExportAgent.export(f, m, exc, "=====\n+note", so, {})
        ws = load_workbook(f)["3_AI_Queries_SignOff"]
        self.assertIn("=SUM(A1:A2)", [c.value for row in ws.iter_rows() for c in row])
        self.assertTrue(all(c.data_type != "f" for row in ws.iter_rows() for c in row))


# ---------- AI credentials ----------
class Credentials(unittest.TestCase):
    def setUp(self):
        self.env = {k: os.environ.pop(k) for k in ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"] if k in os.environ}

    def tearDown(self):
        os.environ.update(self.env)

    def test_missing_key_gives_clear_error(self):
        if app.has_credentials():
            self.skipTest("an Anthropic CLI profile exists on this machine")
        with self.assertRaises(app.NoCredentials) as cm:
            app.DraftingAgent.claude("hi", "", "claude-opus-5-5")
        self.assertIn("No Anthropic API key", str(cm.exception))
        self.assertNotIn("outdated", str(cm.exception))

    def test_rejected_key_gives_clear_error(self):
        try:
            app.DraftingAgent.claude("hi", "sk-ant-invalid-test-key", "claude-opus-5-5")
        except app.NoCredentials as e:
            self.assertIn("rejected", str(e))
        except RuntimeError as e:
            self.skipTest(f"no network: {e}")

    def test_dpapi_roundtrip(self):
        if sys.platform != "win32":
            self.skipTest("Windows only")
        old, app.KEY_FILE = app.KEY_FILE, TMP / "k.dpapi"
        try:
            app.save_api_key("sk-ant-example")
            self.assertNotIn(b"sk-ant-example", app.KEY_FILE.read_bytes())
            self.assertEqual(app.load_api_key(), "sk-ant-example")
            app.forget_api_key()
            self.assertEqual(app.load_api_key(), "")
        finally:
            app.KEY_FILE = old


# ---------- expert findings & Word reports ----------
def docx_text(f):
    from docx import Document
    d = Document(f)
    return ("\n".join(p.text for p in d.paragraphs) + "\n" + "\n".join(c.text for t in d.tables for r in t.rows for c in r.cells),
            sum(p.style.name == "Heading 2" for p in d.paragraphs))


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pay, cls.hr = app.demo_data(PE)
        cls.pa, cls.m, cls.exc = pipeline(cls.pay, cls.hr)
        cls.rules = app.Rules(period_end=PE)
        cls.F = app.R.build_findings(cls.exc, cls.m, cls.rules, issued=date(2026, 12, 3))
        cls.ctx = dict(org="Test Co.", period_end=PE, population=len(cls.m), prepared_by="IA", rules=cls.rules,
                       hr_loaded=True, issued=date(2026, 12, 3), params={"Spike": "10%"})

    def test_findings_complete_and_cited(self):
        self.assertEqual(len(self.F), len(self.exc))
        for f in self.F:
            for k in ("condition", "effect", "causes", "recs", "evidence", "criteria", "to"):
                self.assertTrue(f[k], f"{f['ref']} missing {k}")
            for c in f["criteria"]:
                self.assertIn(c, app.R.CITES.values())
        cites = {f["rule"]: " ".join(c[0] for c in f["criteria"]) for f in self.F}
        self.assertIn("Art. 51", cites["EOSI Accrual Gap"])
        self.assertIn("Art. 67", cites["Friday OT Underpayment"])
        self.assertIn("Art. 80", cites["Ghost Employee"])
        self.assertIn("Arts. 56–57", cites["Duplicate Bank IBAN"])

    def test_condition_restates_computation(self):
        f = {x["rule"]: x for x in self.F}
        self.assertIn("45.000", f["Friday OT Underpayment"]["condition"])
        self.assertIn("1.5", f["Friday OT Underpayment"]["condition"])
        self.assertIn("37.5%", f["Unapproved Salary Spike"]["condition"])
        self.assertIn("5,400.000", f["Unapproved Salary Spike"]["condition"])
        self.assertIn("11,358.486", f["EOSI Accrual Gap"]["condition"])
        self.assertIn("16-Sep-2026", f["Ghost Employee"]["condition"])
        e = f["EOSI Accrual Gap"]["condition"]
        self.assertIn("4,759.615", e)
        self.assertIn("6,598.871", e)

    def test_eosi_cap_is_explained(self):
        m = self.m.copy()
        i = m.index[m["alias"] == "EMP-0022"][0]
        m.loc[i, "hire_date"] = pd.Timestamp("1990-01-01")
        exc = app.AuditAgent().run(m, self.pa.fp, self.rules)
        f = [x for x in app.R.build_findings(exc, m, self.rules) if x["rule"] == "EOSI Accrual Gap"][0]
        self.assertIn("capped at 18 months", f["condition"])
        self.assertEqual(f["expected"], 18 * 1650)

    def test_due_dates_skip_kuwait_weekend(self):
        for f in self.F:
            self.assertNotIn(f["due"].weekday(), (4, 5))
        self.assertEqual(app.R.business_days(date(2026, 12, 3), 2), date(2026, 12, 7))

    def test_queries_text(self):
        q = app.R.queries_text(self.F, self.ctx)
        for f in self.F:
            self.assertIn(f"AUDIT QUERY {f['ref']}", q)
        for t in ("Observation (Condition)", "Criteria", "Evidence Requested", "Recommended Action", "SUMMARY", "Unsatisfactory"):
            self.assertIn(t, q)
        self.assertEqual(self.pa.guard(q), [])
        self.assertNotRegex(q, r"\b(nan|None|NaT)\b")

    def test_prompt_has_library_and_no_pii(self):
        p = app.DraftingAgent.build_prompt(self.exc, self.rules, self.m)
        self.assertIn("REFERENCE LIBRARY", p)
        self.assertIn("Art. 51", p)
        self.assertEqual(self.pa.guard(p), [])
        self.assertNotIn("Sales", p)

    def test_draft_docx(self):
        f = TMP / "draft.docx"
        app.R.export_docx(f, self.F, self.ctx, queries=app.R.queries_text(self.F, self.ctx))
        text, h2 = docx_text(f)
        self.assertGreaterEqual(h2, len(self.F))
        for t in ("Executive Summary", "Regulatory and Control Framework", "Detailed Findings", "Management response",
                  "Appendix A", "Appendix C", "DRAFT", "Kuwait Law No. 6 of 2010, Art. 51", "IAS 19"):
            self.assertIn(t, text)
        self.assertEqual(self.pa.guard(text), [])
        self.assertNotRegex(text, r"\b(nan|None|NaT)\b")

    def test_final_docx(self):
        f = TMP / "final.docx"
        so = {x["ref"]: ("Hold payment" if x["severity"] == "High" else "Cleared – valid", "Checked") for x in self.F}
        app.R.export_docx(f, self.F, {**self.ctx, "officer": "HR Lead", "released": "APPROVED by HR Lead", "signed_on": "04-Dec-2026"},
                          signoff=so)
        text, _ = docx_text(f)
        for t in ("Final Audit Report", "Human-in-the-Loop Sign-Off", "APPROVED by HR Lead", "Hold payment", "Salaries on hold",
                  "Outstanding actions", "Overall Conclusion", "HR Lead"):
            self.assertIn(t, text)
        self.assertEqual(self.pa.guard(text), [])
        self.assertNotRegex(text, r"\b(nan|None|NaT)\b")

    def test_ot_narrative_when_nothing_paid(self):
        m = self.m.copy()
        m.loc[m["alias"] == "EMP-0018", "fri_paid"] = 0.0
        exc = app.AuditAgent().run(m, self.pa.fp, self.rules)
        f = [x for x in app.R.build_findings(exc, m, self.rules) if x["rule"] == "Friday OT Underpayment"][0]
        self.assertIn("no rest-day payment was made", f["condition"])
        self.assertNotIn("ordinary rate", f["condition"])

    def test_formula_cells_in_masked_and_exceptions_are_text(self):
        from openpyxl import load_workbook
        m = self.m.copy()
        m.loc[0, "dept"] = '=HYPERLINK("http://x","c")'
        exc = self.exc.copy()
        exc.loc[0, "Department"] = "=1+1"
        f = TMP / "formula.xlsx"
        so = pd.DataFrame(columns=["Ref", "Alias", "Rule", "Severity", "Decision", "Reviewer Comment"])
        app.ExportAgent.export(f, m, exc, "", so, {})
        wb = load_workbook(f)
        for ws in (wb["1_Masked_Payroll"], wb["2_Audit_Exceptions"]):
            self.assertFalse([c for r in ws.iter_rows() for c in r if c.data_type == "f"])

    def test_no_exceptions_report(self):
        f = TMP / "empty.docx"
        empty = self.exc.iloc[0:0]
        app.R.export_docx(f, app.R.build_findings(empty, self.m, self.rules), self.ctx, signoff={})
        text, _ = docx_text(f)
        self.assertIn("Satisfactory", text)
        self.assertIn("No exceptions", app.R.queries_text([], self.ctx))


# ---------- GUI end-to-end ----------
class GUI(unittest.TestCase):
    def test_full_workflow(self):
        from PyQt5.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox
        qa = QApplication.instance() or QApplication([])
        qa.setStyleSheet(app.QSS)
        errors = []
        QMessageBox.critical = staticmethod(lambda *a, **k: errors.append(a[2]))
        QMessageBox.information = staticmethod(lambda *a, **k: None)
        QMessageBox.warning = staticmethod(lambda *a, **k: errors.append(a[2]))
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
        key, wp = str(TMP / "gui.hrkey"), str(TMP / "gui.xlsx")
        dr, fr = str(TMP / "gui_draft.docx"), str(TMP / "gui_final.docx")
        QInputDialog.getText = staticmethod(lambda *a, **k: ("Str0ngPass!", True))
        pick = lambda t: key if "key" in t else dr if "draft" in t else fr if "final" in t else wp
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (pick(a[1].lower()), ""))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (key, ""))
        w = app.MainWindow()
        w.period.setDate(PE)
        w.run_audit()
        self.assertTrue(errors and "anonymization" in errors.pop().lower())
        w.load_demo(); w.run_anon(); w.save_key(); w.run_audit()
        self.assertGreaterEqual(int(w.kpis["exc"].text()), 6)
        w.api_key.clear()
        if not app.has_credentials():
            w.draft_ai()
            self.assertIn("AQ-001", w.query_edit.toPlainText())
        w.build_prompt(); w.draft_offline()
        self.assertIn("PASSED", w.guard_lbl.text())
        self.assertIn("Art. 67", w.query_edit.toPlainText())
        w.export_draft_docx()
        self.assertEqual(errors, [])
        self.assertIn("Draft Audit Report", docx_text(dr)[0])
        self.assertNotIn("Appendix C", docx_text(dr)[0])
        w.export_final()
        self.assertTrue(errors and "officer" in errors.pop().lower())
        for i in range(w.pages.count()):
            w.go(i)
        self.assertTrue(w.key_saved and Path(w.key_path).exists())
        w.unlock_key()
        self.assertNotIn("locked", w.sign_table.item(0, 5).text())
        self.assertNotIn("locked", w.id_table.item(0, 3).text())
        self.assertNotIn(w.id_table.item(0, 3).text(), w.prompt_edit.toPlainText() + w.query_edit.toPlainText())
        w.relock()
        self.assertIn("locked", w.id_table.item(0, 3).text())
        w.unlock_key()
        w.officer.setText(w.privacy.vault["EMP-0007"]["name"])
        self.assertEqual(w.privacy.guard(w._signatories("Approved by " + w.officer.text())), [])
        w.officer.setText("Test Officer")
        w.approve_release()
        self.assertTrue(errors and "Pending" in errors.pop())
        for i in range(w.sign_table.rowCount()):
            w.sign_table.cellWidget(i, 6).setCurrentIndex(1)
        w.approve_release()
        self.assertTrue(w.released)
        w.export_wp()
        self.assertEqual(errors, [])
        self.assertTrue(Path(wp).exists())
        from openpyxl import load_workbook
        text = " ".join(str(c.value) for ws in load_workbook(wp) for row in ws.iter_rows() for c in row if c.value)
        self.assertEqual(w.privacy.guard(text), [])
        self.assertIn("APPROVED by Test Officer", text)
        w.export_final()
        self.assertEqual(errors, [])
        ftext = docx_text(fr)[0]
        self.assertIn("APPROVED by Test Officer", ftext)
        self.assertIn("Cleared – valid", ftext)
        self.assertEqual(w.privacy.guard(ftext), [])
        self.assertTrue((TMP / "gui_final_Workpaper.xlsx").exists())
        self.assertIn("Overall assessment", w.preview.toPlainText())
        w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
