"""
Unit tests for the sync engine. Run:  python -m unittest test_engine -v
Expected values are worked out by hand from mock_data.py (30-day default, VAT 5%, as-of 30-Nov-2026).
"""
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path

import mock_data
import mock_tally_server as mts
import tally_cashflow_sync as t

HERE = Path(__file__).parent
CFG = json.loads((HERE / "config.json").read_text())
AS_OF = dt.date(2026, 11, 30)
D = dt.date


def feed_via_xml(vouchers=None, **kw):
    """Full XML path: mock server response -> parser -> engine."""
    saved = mock_data.VOUCHERS
    if vouchers is not None:
        mock_data.VOUCHERS = vouchers
    try:
        out = []
        for company in CFG["companies"]:
            xml = mts.build_response(t.voucher_request(company, D(2026, 6, 1), AS_OF))
            out += t.parse_tally_xml(xml, company, CFG)
    finally:
        mock_data.VOUCHERS = saved
    return t.build_feed(out, CFG, AS_OF, **kw)


class TestCreditPeriod(unittest.TestCase):
    def test_formats(self):
        v = D(2026, 11, 10)
        self.assertEqual(t.parse_credit_period("30 Days", v), (30, None))
        self.assertEqual(t.parse_credit_period("45", v), (45, None))
        self.assertEqual(t.parse_credit_period("2 Weeks", v), (14, None))
        self.assertEqual(t.parse_credit_period("1 Month", v), (30, None))
        self.assertEqual(t.parse_credit_period("25-Dec-2026", v), (45, D(2026, 12, 25)))
        self.assertEqual(t.parse_credit_period("", v), (None, None))
        self.assertEqual(t.parse_credit_period("on receipt", v), (None, None))

    def test_add_months_clamps(self):
        self.assertEqual(t.add_months(D(2026, 1, 31), 1), D(2026, 2, 28))


class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows, exc = feed_via_xml()
        cls.rows = {r["Ref"]: r for r in rows}
        cls.exc = exc

    def test_counts(self):
        self.assertEqual(len(self.rows), 18)                      # 21 vouchers - 3 payments... minus cancelled
        self.assertNotIn("PUR/A/0415", self.rows)                 # cancelled voucher ignored
        self.assertEqual(sum(r["Status"] == "Open" for r in self.rows.values()), 17)
        self.assertAlmostEqual(sum(r["Outstanding"] for r in self.rows.values()), 84797.500, places=3)

    def test_default_30_days_and_bucket(self):
        r = self.rows["PUR/A/0412"]                     # 30 Days stated in Tally's bill allocation
        self.assertEqual((r["Invoice"], r["Credit Days"], r["Credit Source"]), (4410.000, 30, "Tally"))
        self.assertEqual((r["Due Date"], r["Month"]), (D(2026, 12, 3), D(2026, 12, 1)))
        r = self.rows["JV/A/0091"]                      # no credit period in Tally -> 30-day default
        self.assertEqual((r["Invoice"], r["Credit Days"], r["Credit Source"]), (1850.000, 30, "Default"))
        self.assertEqual((r["Due Date"], r["Month"]), (D(2026, 12, 15), D(2026, 12, 1)))

    def test_credit_period_from_tally(self):
        r = self.rows["PUR/A/0413"]
        self.assertEqual((r["Credit Days"], r["Credit Source"], r["Due Date"]), (45, "Tally", D(2026, 12, 25)))
        self.assertEqual(self.rows["PUR/A/0421"]["Month"], D(2027, 1, 1))      # 60 days -> 29-Jan-2027

    def test_overdue_pulled_into_current_month(self):
        r = self.rows["PUR/A/0398"]
        self.assertEqual((r["Due Date"], r["Overdue"], r["Month"]), (D(2026, 10, 20), "Yes", D(2026, 11, 1)))
        self.assertIn("OVERDUE", r["flags"])

    def test_settlement(self):
        self.assertEqual((self.rows["PUR/A/0405"]["Status"], self.rows["PUR/A/0405"]["Outstanding"]), ("Settled", 0.0))
        r = self.rows["PUR/A/0407"]
        self.assertEqual((r["Status"], r["Outstanding"]), ("Open", 5400.000))
        self.assertIn("PART-PAID", r["flags"])

    def test_classification(self):
        self.assertEqual(self.rows["JV/A/0091"]["Category"], "Freelancers / Part timers")
        self.assertEqual(self.rows["PUR/A/0419"]["Category"], "Admin Costs")
        self.assertEqual(self.rows["PUR/B/0153"]["Category"], "Admin Costs")        # 'Office Expenses'
        self.assertEqual(self.rows["PUR/C/0222"]["Category"], "Admin Costs")        # 'Municipality Charges'
        self.assertEqual(self.rows["PUR/A/0412"]["Category"], "Trade Payables")
        r = self.rows["JV/A/0093"]                                                   # unclassifiable journal
        self.assertEqual(r["Category"], "Trade Payables")
        self.assertIn("CATEGORY DEFAULTED", r["flags"])

    def test_three_decimal_omr(self):
        self.assertEqual(self.rows["JV/A/0092"]["Invoice"], 640.500)

    def test_duplicate_flag(self):
        self.assertIn("POSSIBLE DUPLICATE", self.rows["PUR/A/0414"]["flags"])
        self.assertNotIn("POSSIBLE DUPLICATE", self.rows["PUR/A/0413"]["flags"])

    def test_outside_horizon(self):
        r = self.rows["PUR/B/0160"]
        self.assertEqual(r["Month"], D(2028, 1, 1))
        self.assertIn("OUTSIDE MODEL HORIZON", r["flags"])
        self.assertTrue(any(e["Severity"] == "High" and e["Ref"] == "PUR/B/0160" for e in self.exc))


class TestSources(unittest.TestCase):
    def test_csv_and_xml_give_identical_feed(self):
        rows_xml, _ = feed_via_xml()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.csv")
            mock_data.export_csv(p)
            rows_csv, _ = t.build_feed(t.read_from_csv(p, CFG), CFG, AS_OF)
        key = lambda r: (r["Key"], r["Category"], r["Outstanding"], r["Due Date"], r["Month"], r["Status"])  # noqa: E731
        self.assertEqual(sorted(map(key, rows_xml)), sorted(map(key, rows_csv)))

    def test_ai_fallback_only_for_unclassified(self):
        calls = []

        def stub(v, party, cfg):
            calls.append(v["vno"])
            return "Admin Costs", "AI: stub (conf 0.90)"
        rows, _ = feed_via_xml(use_ai=True, ai_fn=stub)
        r = {x["Ref"]: x for x in rows}
        self.assertEqual(r["JV/A/0093"]["Category"], "Admin Costs")
        self.assertEqual(r["PUR/A/0412"]["Category"], "Trade Payables")     # rules still win
        self.assertNotIn("PUR/A/0412", calls)

    def test_ai_without_key_falls_back_quietly(self):
        os.environ.pop("ANTHROPIC_API_KEY", None)
        self.assertEqual(t.ai_classify({"vtype": "Journal", "debit_ledgers": [], "narration": ""}, "x", CFG), (None, None))


class TestSafety(unittest.TestCase):
    def test_unreachable_tally_stops_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            src = HERE.parent / "5_Supporting_Data" / "Anonymised_Consolidated_Cashflow.xlsx"
            if not src.exists():
                self.skipTest("original workbook not in package")
            out = os.path.join(d, "out.xlsx")
            rc = t.main(["--workbook", str(src), "--output", out, "--tally-url", "http://127.0.0.1:1", "--as-of", "2026-11-30"])
            self.assertEqual(rc, 2)
            self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()
