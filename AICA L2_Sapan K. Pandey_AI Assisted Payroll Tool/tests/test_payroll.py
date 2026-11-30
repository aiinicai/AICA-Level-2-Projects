import csv
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from payroll_tool.engine import compute_employee, DEFAULT_CONFIG, esic_period, months_remaining  # noqa: E402
from payroll_tool.excel_io import FileError, read_table  # noqa: E402
from payroll_tool.mapping import suggest_mapping  # noqa: E402
from payroll_tool.money import ceil_rupee, rnd, to_dec  # noqa: E402
from payroll_tool.pipeline import ApprovalError, approve_run, run_payroll  # noqa: E402
from payroll_tool.rates import RateTable  # noqa: E402
from payroll_tool.store import Store  # noqa: E402
from payroll_tool.tax import annual_tax, monthly_tds  # noqa: E402

RT = RateTable.load()
EX = ROOT / "examples"


def master(**kw):
    m = {"employee_code": "X1", "name": "T", "pan": "ABCDE1234F", "uan": "100000000001", "esic_ip": "1234567890",
         "bank_account": "123", "ifsc": "HDFC0001234", "account_holder": "T", "doj": None, "dol": None,
         "regime": "NEW", "pf_applicable": "Y", "eps_member": "Y", "disability": "N", "pf_option": "CEILING",
         "prev_income": D(0), "prev_tds": D(0), "ytd_gross": D(0), "ytd_tds": D(0), "ded_80c": D(0), "ded_other": D(0)}
    m.update(kw)
    return m


def calc(earn, days, m=None, year=2026, month=11, locked=False, ytd=(D(0), D(0)), cfg=None):
    emp = {"code": "X1", "name": "T", "earn": {k: D(v) for k, v in earn.items()}, "ded": {}, "days": D(days)}
    ctx = {"year": year, "month": month, "rates": RT, "config": {**DEFAULT_CONFIG, **(cfg or {})},
           "ytd_gross": ytd[0], "ytd_tds": ytd[1], "esic_locked": locked}
    return compute_employee(emp, m or master(), ctx)


class Money(unittest.TestCase):
    def test_rounding(self):
        self.assertEqual(rnd(D("2082.5")), D("2083"))
        self.assertEqual(rnd(D("0.5")), D("1"))
        self.assertEqual(ceil_rupee(D("123.01")), D("124"))
        self.assertEqual(ceil_rupee(D("123")), D("123"))

    def test_to_dec(self):
        self.assertEqual(to_dec("1,23,456.50"), D("123456.50"))
        self.assertEqual(to_dec(None), D(0))
        for bad in ("abc", "NaN", "inf", True):
            with self.assertRaises(ValueError):
                to_dec(bad)


class Calendar(unittest.TestCase):
    def test_months_remaining(self):
        self.assertEqual([months_remaining(m) for m in (4, 11, 12, 1, 3)], [12, 5, 4, 3, 1])
        self.assertEqual(months_remaining(8, exiting=True), 1)

    def test_esic_period(self):
        self.assertEqual(esic_period(2026, 4), "2026-04")
        self.assertEqual(esic_period(2026, 9), "2026-04")
        self.assertEqual(esic_period(2026, 10), "2026-10")
        self.assertEqual(esic_period(2027, 3), "2026-10")


class Epf(unittest.TestCase):
    def test_ceiling_and_eps_split(self):
        r, _ = calc({"basic": 30000, "hra": 12000}, 30)
        e = r["epf"]
        self.assertEqual(e["epf_base"], D(25000))          # ceiling 25,000 from 17-Sep-2026
        self.assertEqual(e["epf_emp"], D(3000))
        self.assertEqual(e["eps"], D(2083))                # 8.33% x 25,000 = 2082.5 -> 2083
        self.assertEqual(e["epf_er_diff"], D(917))         # 3000 - 2083
        self.assertEqual(e["edli"], D(125))

    def test_old_ceiling_before_change(self):
        r, _ = calc({"basic": 30000}, 30, month=8)
        self.assertEqual(r["epf"]["epf_base"], D(15000))

    def test_actual_option(self):
        r, _ = calc({"basic": 40000}, 30, m=master(pf_option="ACTUAL"))
        self.assertEqual(r["epf"]["epf_emp"], D(4800))
        self.assertEqual(r["epf"]["eps"], D(2083))

    def test_fifty_percent_rule(self):
        r, msgs = calc({"basic": 10000, "hra": 5000, "special_allowance": 35000}, 30, cfg={"pf_wage_mode": "labour_code"})
        self.assertEqual(r["epf"]["pf_wage"], D(25000))    # 50% of 50,000 > basic 10,000
        self.assertIn("W-09", [m.code for m in msgs])

    def test_default_uses_basic_only(self):
        r, msgs = calc({"basic": 10000, "hra": 5000, "special_allowance": 35000}, 30)
        self.assertEqual(r["epf"]["pf_wage"], D(10000))
        self.assertNotIn("W-09", [m.code for m in msgs])

    def test_not_applicable(self):
        r, _ = calc({"basic": 30000}, 30, m=master(pf_applicable="N"))
        self.assertEqual(r["epf"]["epf_emp"], D(0))


class Esic(unittest.TestCase):
    def test_boundary(self):
        r, _ = calc({"basic": 21000}, 30)
        self.assertTrue(r["esic"]["covered"])
        r, _ = calc({"basic": 21001}, 30)
        self.assertFalse(r["esic"]["covered"])

    def test_disability_ceiling(self):
        r, _ = calc({"basic": 25000}, 30, m=master(disability="Y"))
        self.assertTrue(r["esic"]["covered"])

    def test_rounding_up(self):
        r, _ = calc({"basic": 16467}, 30)
        self.assertEqual(r["esic"]["emp"], D(124))         # 123.50 -> 124
        self.assertEqual(r["esic"]["er"], D(536))          # 535.18 -> 536

    def test_daily_exempt(self):
        r, _ = calc({"basic": 5000}, 30)                   # 166.67/day <= 176
        self.assertEqual(r["esic"]["emp"], D(0))
        self.assertGreater(r["esic"]["er"], 0)

    def test_period_lock(self):
        r, msgs = calc({"basic": 30000}, 30, locked=True)
        self.assertTrue(r["esic"]["covered"])
        self.assertIn("W-07", [m.code for m in msgs])


class Proration(unittest.TestCase):
    def test_lop(self):
        r, _ = calc({"basic": 30000}, 15)
        self.assertEqual(r["earned"]["basic"], D(15000))
        self.assertEqual(r["ncp"], D(15))

    def test_days_over_month_is_error(self):
        r, msgs = calc({"basic": 30000}, 31)
        self.assertIsNone(r)
        self.assertEqual(msgs[0].code, "E-05")

    def test_joiner_clamped(self):
        r, msgs = calc({"basic": 30000}, 30, m=master(doj=date(2026, 11, 16)))
        self.assertEqual(r["paid"], D(15))
        self.assertIn("W-06", [m.code for m in msgs])

    def test_not_employed(self):
        r, msgs = calc({"basic": 30000}, 10, m=master(doj=date(2026, 12, 1)))
        self.assertIsNone(r)
        self.assertEqual(msgs[0].code, "E-07")


class Tax(unittest.TestCase):
    def tax(self, taxable, regime="new"):
        return annual_tax(D(taxable), RT.tax_params(regime, date(2026, 11, 30)), D("0.04"))

    def test_new_regime_rebate(self):
        self.assertEqual(self.tax(1200000)["total"], D(0))

    def test_marginal_relief(self):
        self.assertEqual(self.tax(1210000)["total"], D(10400))   # 10,000 + 4% cess

    def test_new_regime_slabs(self):
        self.assertEqual(self.tax(1500000)["total"], D(int(D(105000) * D("1.04"))))

    def test_surcharge_and_cess(self):
        t = self.tax(6000000)
        self.assertEqual(t["surcharge"], (t["slab_tax"] * D("0.10")).quantize(D("0.01")))

    def test_old_regime(self):
        self.assertEqual(self.tax(500000, "old")["total"], D(0))
        self.assertEqual(self.tax(600000, "old")["total"], D(int(D(32500) * D("1.04"))))

    def test_monthly(self):
        self.assertEqual(monthly_tds(D(631800), D(200000), D(0), 5), D(86360))
        self.assertEqual(monthly_tds(D(1000), D(5000), D(0), 5), D(0))

    def test_exit_month_collects_balance(self):
        m = master(dol=date(2026, 11, 30))
        r, _ = calc({"basic": 150000, "hra": 60000, "special_allowance": 90000}, 30, m=m,
                    ytd=(D(2000000), D(200000)))
        # exiting: months remaining = 1, projected = 2,000,000 + 300,000
        self.assertEqual(r["tds_calc"]["months_remaining"], 1)
        self.assertEqual(r["tds_calc"]["projected_annual"], D(2300000))


class Mapping(unittest.TestCase):
    def test_suggest(self):
        s = {x["header"]: x for x in suggest_mapping(["Emp Code", "Name", "Basic Salary", "No of days", "Night Allowance", "Loan Recovery", "Remarks"])}
        self.assertEqual(s["Emp Code"]["canonical"], "employee_code")
        self.assertEqual(s["Basic Salary"]["canonical"], "basic")
        self.assertEqual(s["Night Allowance"]["canonical"], "other_earning_1")
        self.assertEqual(s["Loan Recovery"]["canonical"], "other_deduction_1")
        self.assertIsNone(s["Remarks"]["canonical"])


class Files(unittest.TestCase):
    def test_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.xlsx"
            p.write_bytes(b"not an excel file")
            with self.assertRaises(FileError):
                read_table(p)
            with self.assertRaises(FileError):
                read_table(Path(d) / "x.pdf")


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        sys.path.insert(0, str(EX))
        import make_sample  # noqa: F401  (regenerates sample files)
        self.mapping = self.tmp / "map.json"
        s = suggest_mapping(read_table(EX / "sample_input.xlsx")[0])
        self.mapping.write_text(json.dumps({"confirmed": True, "mapping": {x["canonical"]: x["header"] for x in s if x["canonical"]}}))
        self.root = self.tmp / "out"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_it(self, **kw):
        a = dict(root=self.root, client="ACME", month="2026-11", input_path=EX / "sample_input.xlsx",
                 master_path=EX / "sample_master.csv", user="maker", mapping_path=self.mapping,
                 today=date(2026, 11, 30))
        a.update(kw)
        return run_payroll(**a)

    def test_full_cycle(self):
        r = self.run_it()
        self.assertEqual(r["status"], "DRAFT")
        files = sorted(p.name for p in Path(r["folder"]).glob("*.csv"))
        self.assertEqual(len(files), 7)
        raw = (Path(r["folder"]) / "ACME_202611_bank_transfer_v1.csv").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", raw)
        # maker cannot approve own run
        with self.assertRaises(ApprovalError):
            approve_run(self.root, "ACME", "2026-11", "maker", acknowledge_warnings=True, today=date(2026, 11, 30))
        # warnings must be acknowledged
        with self.assertRaises(ApprovalError):
            approve_run(self.root, "ACME", "2026-11", "checker", today=date(2026, 11, 30))
        # unchecked VERIFY items older than 30 days block approval
        with self.assertRaises(ApprovalError) as cm:
            approve_run(self.root, "ACME", "2026-11", "checker", acknowledge_warnings=True, today=date(2027, 1, 15))
        self.assertIn("W-11", str(cm.exception))
        run = approve_run(self.root, "ACME", "2026-11", "checker", acknowledge_warnings=True, today=date(2026, 11, 30))
        self.assertEqual(run["status"], "APPROVED")
        with self.assertRaises(ApprovalError):  # no double approval
            approve_run(self.root, "ACME", "2026-11", "checker2", acknowledge_warnings=True, today=date(2026, 11, 30))
        st = Store(self.root, "ACME")
        self.assertIn("2026-10", st.esic_cover()["102"])
        self.assertEqual(st.ledger()["106"]["2026-11"]["tds"], "86360")
        self.assertTrue(st.verify_audit()[0])

    def test_rerun_new_version_and_supersede(self):
        self.run_it()
        approve_run(self.root, "ACME", "2026-11", "checker", acknowledge_warnings=True, today=date(2026, 11, 30))
        r2 = self.run_it()
        self.assertEqual(r2["version"], 2)
        approve_run(self.root, "ACME", "2026-11", "checker", acknowledge_warnings=True, today=date(2026, 11, 30))
        st = Store(self.root, "ACME")
        self.assertEqual(st.read_run("2026-11", 1)["status"], "SUPERSEDED")
        self.assertEqual(st.read_run("2026-11", 2)["status"], "APPROVED")

    def test_next_month_uses_ledger_ytd(self):
        self.run_it()
        approve_run(self.root, "ACME", "2026-11", "checker", acknowledge_warnings=True, today=date(2026, 11, 30))
        r = self.run_it(month="2026-12")
        with open(Path(r["folder"]) / "ACME_202612_tds_statement_v1.csv", encoding="utf-8-sig") as fh:
            row = [x for x in csv.DictReader(fh) if x["employee_code"] == "106"][0]
        # YTD = 2,000,000 opening + 300,000 (Nov ledger). Dec: 30 of 31 days -> 290,323 earned
        # (145,161 + 58,065 + 87,097); 3 further months at the full 300,000.
        self.assertEqual(row["months_remaining"], "4")
        self.assertEqual(row["projected_annual_income"], "3490323.00")

    def test_unconfirmed_mapping_blocks(self):
        self.mapping.write_text(json.dumps({"confirmed": False, "mapping": {}}))
        r = self.run_it()
        self.assertEqual(r["status"], "BLOCKED")
        self.assertEqual(r["messages"][0].code, "E-11")
        self.assertEqual(len(list(Path(r["folder"]).glob("*.csv"))), 1)  # only the exception report

    def test_bad_data_blocks(self):
        import openpyxl
        wb = openpyxl.load_workbook(EX / "sample_input.xlsx")
        ws = wb.active
        ws.append([101, "Dup", 1000, 0, 0, 0, 30, 0])          # duplicate code
        ws.append([999, "Ghost", 1000, 0, 0, 0, 30, 0])        # not in master
        ws.append([107, "Neg", -5, 0, 0, 0, 30, 0])            # negative
        bad = self.tmp / "bad.xlsx"
        wb.save(bad)
        r = self.run_it(input_path=bad)
        self.assertEqual(r["status"], "BLOCKED")
        codes = {m.code for m in r["messages"]}
        self.assertTrue({"E-02", "E-04"} <= codes)


if __name__ == "__main__":
    unittest.main()
