import json, os, tempfile, unittest
from pathlib import Path
from openpyxl import Workbook, load_workbook
from payroll_tool import clients


def xl(path, rows):
    wb = Workbook(); ws = wb.active
    for r in rows: ws.append(r)
    wb.save(path)


class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.dd = self.d / "data"
        p = clients.new_profile("APFT", self.dd)
        p["output_root"] = str(self.d / "out"); p["out_format"] = "csv"; p["company"] = "APFT Ltd"
        clients.save_profile(p, self.dd)
        self.mf = self.d / "m.xlsx"
        xl(self.mf, [["Employee ID", "Employee Name", "Employee PAN", "Date of Joining", "UAN", "BANK", "IFSC",
                      "Basic Salary", "HRA", "Special Pay"],
                     ["APFT001", "Asha Rao", "ABCDE1234F", "01-04-2022", 100123456789, 12345678901, "HDFC0001234", 20000, 8000, 2000],
                     ["APFT002", "Ravi Kumar", "", "01-04-2023", "", 998877, "SBIN0000123", 12000, 4000, 0]])

    def test_flow(self):
        r = clients.import_master("APFT", str(self.mf), lambda a, b: True, self.dd)
        self.assertEqual(r["status"], "OK", r)
        self.assertEqual(r["count"], 2)
        af = self.d / "a.xlsx"
        clients.write_attendance_template("APFT", "2026-11", str(af), self.dd)
        wb = load_workbook(af); ws = wb["Attendance"]
        self.assertEqual(ws.max_row, 3)
        ws["C3"] = 25; ws["D2"] = 150; ws["E3"] = 500
        wb.save(af)
        res = clients.prepare("APFT", "2026-11", str(af), "Sapan", lambda a, b: True, today=None, dd=self.dd)
        self.assertEqual(res["status"], "DRAFT", [m.text for m in res.get("messages", [])])
        self.assertEqual(res["totals"]["employees"], 2)
        # second run with same layout reuses mapping (callback must not be needed)
        res2 = clients.prepare("APFT", "2026-11", str(af), "Sapan", lambda a, b: False, dd=self.dd)
        self.assertEqual(res2["status"], "DRAFT")

    def test_missing_employee_warns(self):
        clients.import_master("APFT", str(self.mf), lambda a, b: True, self.dd)
        af = self.d / "a.xlsx"
        xl(af, [["Employee ID", "Days Worked"], ["APFT001", 30]])
        res = clients.prepare("APFT", "2026-11", str(af), "S", lambda a, b: True, dd=self.dd)
        self.assertEqual(res["status"], "DRAFT")
        self.assertTrue(any(m.code == "W-12" for m in res["messages"]))

    def test_designation_dob_sex(self):
        f = self.d / "n.xlsx"
        xl(f, [["Employee ID", "Employee Name", "Designation", "Date of Birth", "Sex", "Basic Salary"],
               ["A1", "Asha", "Accountant", "15-08-1990", "F", 20000],
               ["A2", "Ravi", "Pilot", "02-01-1985", "Male", 30000]])
        r = clients.import_master("APFT", str(f), lambda a, b: True, self.dd)
        self.assertEqual(r["status"], "OK", r)
        rows = clients.load_master_rows("APFT", self.dd)
        self.assertEqual((rows[0]["designation"], rows[0]["dob"], rows[0]["sex"]), ("Accountant", "15-08-1990", "F"))
        bad = self.d / "bad.xlsx"
        xl(bad, [["Employee ID", "Employee Name", "Sex", "Basic Salary"], ["A1", "X", "Other", 100]])
        r = clients.import_master("APFT", str(bad), lambda a, b: True, self.dd)
        self.assertEqual(r["status"], "ERRORS")

    def test_incentive_bonus_not_prorated(self):
        clients.import_master("APFT", str(self.mf), lambda a, b: True, self.dd)
        af = self.d / "i.xlsx"
        xl(af, [["Employee ID", "Days Worked", "Incentive", "Bonus"], ["APFT001", 15, 5000, 2000], ["APFT002", 30, None, None]])
        res = clients.prepare("APFT", "2026-11", str(af), "S", lambda a, b: True, dd=self.dd)
        self.assertEqual(res["status"], "DRAFT", [m.text for m in res.get("messages", [])])
        from payroll_tool import app
        rows = {r["employee_code"]: r for r in app.load_register(res["folder"])}
        # 30,000 gross full month, 15/30 days -> 15,000 + 5,000 + 2,000 (not reduced)
        self.assertEqual(rows["APFT001"]["gross_earnings"], "22000.00")
        self.assertEqual(rows["APFT002"]["gross_earnings"], "16000.00")

    def test_epf_on_basic_only(self):
        f = self.d / "da.xlsx"
        xl(f, [["Employee ID", "Employee Name", "UAN", "BANK", "IFSC", "Basic Salary", "DA", "HRA"],
               ["D1", "Dee", "100123456789", "12345", "HDFC0001234", 10000, 5000, 3000]])
        clients.import_master("APFT", str(f), lambda a, b: True, self.dd)
        af = self.d / "d.xlsx"
        xl(af, [["Employee ID", "Days Worked"], ["D1", 30]])
        res = clients.prepare("APFT", "2026-11", str(af), "S", lambda a, b: True, dd=self.dd)
        from payroll_tool import app
        row = app.load_register(res["folder"])[0]
        self.assertEqual(row["epf_employee"], "1200.00")   # 12% of Basic 10,000 only; DA excluded

    def test_epf_is_12pct_of_actual_basic(self):
        f = self.d / "hb.xlsx"
        xl(f, [["Employee ID", "Employee Name", "UAN", "BANK", "IFSC", "Basic Salary"],
               ["H1", "High", "100123456789", "12345", "HDFC0001234", 40000]])
        clients.import_master("APFT", str(f), lambda a, b: True, self.dd)
        af = self.d / "h.xlsx"
        xl(af, [["Employee ID", "Days Worked"], ["H1", 30]])
        res = clients.prepare("APFT", "2026-11", str(af), "S", lambda a, b: True, dd=self.dd)
        from payroll_tool import app
        self.assertEqual(app.load_register(res["folder"])[0]["epf_employee"], "4800.00")  # 40,000 x 12%, no ceiling

    def test_professional_tax_slabs(self):
        f = self.d / "pt.xlsx"
        rows = [["Employee ID", "Employee Name", "UAN", "BANK", "IFSC", "Basic Salary"]]
        for code, basic in (("P1", 15000), ("P2", 15001), ("P3", 20000), ("P4", 20001)):
            rows.append([code, code, "100123456789", "12345", "HDFC0001234", basic])
        xl(f, rows)
        clients.import_master("APFT", str(f), lambda a, b: True, self.dd)
        af = self.d / "p.xlsx"
        xl(af, [["Employee ID", "Days Worked"]] + [[c, 30] for c in ("P1", "P2", "P3", "P4")])
        res = clients.prepare("APFT", "2026-11", str(af), "S", lambda a, b: True, dd=self.dd)
        from payroll_tool import app
        pt = {r["employee_code"]: r["professional_tax"] for r in app.load_register(res["folder"])}
        self.assertEqual(pt, {"P1": "0.00", "P2": "150.00", "P3": "150.00", "P4": "200.00"})
        self.assertEqual(int(res["totals"]["professional_tax"]), 500)

    def test_delete_client(self):
        clients.import_master("APFT", str(self.mf), lambda a, b: True, self.dd)
        af = self.d / "a.xlsx"
        clients.write_attendance_template("APFT", "2026-11", str(af), self.dd)
        clients.prepare("APFT", "2026-11", str(af), "S", lambda a, b: True, dd=self.dd)
        out = Path(self.d / "out" / "APFT")
        self.assertTrue(out.exists())
        clients.delete_client("APFT", delete_output=False, dd=self.dd)
        self.assertEqual(clients.list_clients(self.dd), [])
        self.assertTrue(out.exists())          # payroll history kept unless asked
        clients.save_profile({**clients.new_profile("APFT", self.dd), "output_root": str(self.d / "out")}, self.dd)
        clients.delete_client("APFT", delete_output=True, dd=self.dd)
        self.assertFalse(out.exists())

    def test_bad_master_not_imported(self):
        bad = self.d / "b.xlsx"
        xl(bad, [["Employee ID", "Employee Name", "Basic Salary", "UAN"], ["X1", "A", 1000, "123"]])
        r = clients.import_master("APFT", str(bad), lambda a, b: True, self.dd)
        self.assertEqual(r["status"], "ERRORS")
        self.assertFalse(clients.master_path("APFT", self.dd).exists())


if __name__ == "__main__":
    unittest.main()
