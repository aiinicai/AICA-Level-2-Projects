import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))
import make_sample  # noqa: E402,F401
from payroll_tool import app  # noqa: E402

EX = ROOT / "examples"


class AppLogic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.s = {"client": "APFT", "month": "2026-11", "input": str(EX / "sample_input.xlsx"),
                  "master": str(EX / "sample_master.csv"), "root": self.tmp + "/out", "user": "sapan",
                  "out_format": "csv"}

    def test_check_settings(self):
        self.assertEqual(app.check_settings(self.s), [])
        self.assertTrue(app.check_settings({**self.s, "client": "", "user": ""}))

    def test_prepare_reuses_mapping_and_self_approval(self):
        asked = []
        r = app.prepare(self.s, lambda rows, un: asked.append(1) or True)
        self.assertEqual(r["status"], "DRAFT")
        self.assertEqual(len(asked), 1)
        r = app.prepare(self.s, lambda rows, un: asked.append(1) or True)
        self.assertEqual(len(asked), 1)  # saved mapping reused, no second prompt
        self.assertTrue(app.needs_self_approval(self.s))
        run = app.approve(self.s, "sapan (self-approval)", True, today=date(2026, 11, 30))
        self.assertEqual(run["status"], "APPROVED")

    def test_pf_rule_switch(self):
        import csv, glob
        def pf(flag):
            r = app.prepare({**self.s, "client": "C" + flag, "labour_code_pf": flag}, lambda a, b: True)
            f = glob.glob(r["folder"] + "/*epf*")[0]
            with open(f, encoding="utf-8-sig") as fh:
                return {x["employee_code"]: x["pf_wage"] for x in csv.DictReader(fh)}
        self.assertEqual(pf("0")["102"], "10400.00")   # basic only

    def _with_tds_column(self):
        import openpyxl
        wb = openpyxl.load_workbook(EX / "sample_input.xlsx")
        ws = wb.active
        ws.cell(2, 9, "TDS")
        for r, v in zip(range(3, 9), (100, 0, 0, 0, 0, 5000)):
            ws.cell(r, 9, v)
        p = Path(self.tmp) / "with_tds.xlsx"
        wb.save(p)
        return str(p)

    def test_tds_taken_from_input_and_excel_output(self):
        s = {**self.s, "input": self._with_tds_column(), "out_format": "xlsx"}
        r = app.prepare(s, lambda a, b: True)
        self.assertEqual(r["status"], "DRAFT")
        reg = {x["employee_code"]: x for x in app.load_register(r["folder"])}
        self.assertEqual(float(reg["101"]["tds"]), 100.0)
        self.assertEqual(float(reg["106"]["tds"]), 5000.0)          # not the computed 86,360
        self.assertEqual(float(reg["106"]["net_pay"]), 300000 - 18000 - 200 - 5000)  # less Professional Tax 200
        self.assertTrue(list(Path(r["folder"]).glob("*.xlsx")))
        self.assertFalse(list(Path(r["folder"]).glob("*.csv")))

    def test_new_column_triggers_reconfirm(self):
        asked = []
        app.prepare(self.s, lambda a, b: asked.append(1) or True)
        app.prepare({**self.s, "input": self._with_tds_column()}, lambda a, b: asked.append(1) or True)
        self.assertEqual(len(asked), 2)   # headers changed -> mapping confirmed again

    def test_payslips(self):
        from payroll_tool.payslip import rupees_in_words
        self.assertEqual(rupees_in_words(46900), "Rupees Forty Six Thousand Nine Hundred Only")
        self.assertEqual(rupees_in_words("305780.50"), "Rupees Three Lakh Five Thousand Seven Hundred Eighty and Fifty Paise Only")
        with self.assertRaises(ValueError):          # not approved yet
            app.generate_payslips(self.s)
        app.prepare(self.s, lambda a, b: True)
        with self.assertRaises(ValueError):
            app.generate_payslips(self.s)
        app.approve(self.s, "sapan (self-approval)", True, today=date(2026, 11, 30))
        folder, n, combined = app.generate_payslips({**self.s, "company": "APFT Ltd"})
        self.assertEqual(n, 6)
        self.assertTrue(combined.exists() and combined.stat().st_size > 1000)
        self.assertEqual(len(list(folder.glob("Payslip_*.pdf"))), 6)

    def test_cancel(self):
        self.assertEqual(app.prepare(self.s, lambda r, u: False)["status"], "CANCELLED")

    def test_rate_checks(self):
        self.assertEqual(len(app.pending_rates(self.s)), 4)
        app.confirm_rate(self.s, "V1", "sapan")
        self.assertEqual(len(app.pending_rates(self.s)), 3)


if __name__ == "__main__":
    unittest.main()
