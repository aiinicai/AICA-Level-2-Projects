import importlib.util
import os
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

from nim_model import SAMPLE_BASELINE, SAMPLE_SCENARIOS, Scenario, analyze
from nim_reports import write_excel, write_pdf


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.sample = analyze(SAMPLE_BASELINE, SAMPLE_SCENARIOS)

    def test_baseline_and_annualization(self):
        actual = self.sample.actual
        self.assertEqual(actual.nii, 50)
        self.assertAlmostEqual(actual.nim, 0.05)
        self.assertAlmostEqual(actual.asset_yield, 0.08)
        self.assertAlmostEqual(actual.funding_cost, 0.05)
        self.assertAlmostEqual(actual.blended_cost, 0.0375)
        self.assertEqual(self.sample.total_funding, 800)
        half = analyze(replace(SAMPLE_BASELINE, months=6, income=40, expense=15), SAMPLE_SCENARIOS)
        self.assertEqual(half.actual.nii, 25)
        self.assertAlmostEqual(half.actual.nim, actual.nim)
        self.assertAlmostEqual(half.forecasts[0].year.nii, 50)

    def test_rate_increase_and_monthly_reconciliation(self):
        base, rising, _ = self.sample.forecasts
        self.assertAlmostEqual(rising.policy, 0.075)
        self.assertAlmostEqual(rising.months[0].metrics.asset_yield, 0.09)
        for row in rising.months[:6]:
            self.assertAlmostEqual(row.metrics.expense, base.months[0].metrics.expense)
            self.assertAlmostEqual(row.metrics.funding_cost, 0.05)
        for row in rising.months[6:]:
            self.assertAlmostEqual(row.metrics.funding_cost, 0.06)
            self.assertAlmostEqual(row.metrics.expense, 3)
        self.assertAlmostEqual(rising.year.income, 90)
        self.assertAlmostEqual(rising.year.expense, 33)
        self.assertAlmostEqual(rising.year.nii, 57)
        self.assertAlmostEqual(rising.year.nim, 0.057)
        self.assertAlmostEqual(rising.months[-1].cumulative_nii, rising.year.nii)
        self.assertAlmostEqual(rising.casa_balance, 200)

    def test_rate_reduction(self):
        falling = self.sample.forecasts[2]
        self.assertAlmostEqual(falling.months[0].metrics.asset_yield, 0.07)
        self.assertAlmostEqual(falling.months[5].metrics.funding_cost, 0.05)
        self.assertAlmostEqual(falling.months[6].metrics.funding_cost, 0.04)
        self.assertAlmostEqual(falling.year.nii, 43)

    def test_casa_change(self):
        analysis = analyze(SAMPLE_BASELINE, (Scenario("CASA change", 0, 0.35),))
        f = analysis.forecasts[0]
        self.assertAlmostEqual(f.casa_balance, 280)
        self.assertAlmostEqual(f.liabilities, 520)
        self.assertAlmostEqual(f.year.expense, 26)
        self.assertAlmostEqual(f.year.nii, 54)
        self.assertAlmostEqual(f.year.nim, 0.054)

    def test_all_casa_and_new_funding(self):
        baseline = replace(SAMPLE_BASELINE, expense=0, liabilities=0, casa=1, total_if_all_casa=800)
        all_casa = Scenario("All CASA", 100, 1)
        with self.assertRaisesRegex(ValueError, "starting rate"):
            analyze(baseline, (Scenario("New funding", 100, 0.75),))
        new_funding = Scenario("New funding", 100, 0.75, new_funding_rate=0.04)
        a = analyze(baseline, (all_casa, new_funding))
        self.assertIsNone(a.actual.funding_cost)
        self.assertEqual(a.forecasts[0].year.expense, 0)
        self.assertAlmostEqual(a.forecasts[1].year.expense, 9)
        with self.assertRaisesRegex(ValueError, "zero liabilities and expense"):
            analyze(replace(baseline, expense=1), (all_casa,))

    def test_weighted_asset_mix_shift_and_validation(self):
        scenario = Scenario("Shift", 0, 0.25, (700, 300))
        a = analyze(SAMPLE_BASELINE, (scenario,))
        self.assertAlmostEqual(a.weighted_yield, 0.08)
        self.assertAlmostEqual(a.forecasts[0].mix_shift, 0.0025)
        self.assertAlmostEqual(a.forecasts[0].year.nim, 0.0525)
        with self.assertRaisesRegex(ValueError, "must sum"):
            analyze(SAMPLE_BASELINE, (replace(scenario, balances=(700, 400)),))
        with self.assertRaisesRegex(ValueError, "must be positive"):
            analyze(replace(SAMPLE_BASELINE, assets=0), (scenario,))

    def test_excel_round_trip(self):
        with TemporaryDirectory(dir=".") as directory:
            path = Path(directory) / "report.xlsx"
            write_excel(path, self.sample, "₹ crore")
            workbook = load_workbook(path, read_only=True, data_only=True)
            try:
                self.assertEqual(len(workbook.sheetnames), 8)
                rows = {row[0]: row[1:] for row in workbook["Scenario Comparison"].values}
                self.assertAlmostEqual(rows["Full-year NIM"][1], 0.057)
                self.assertAlmostEqual(rows["Interest expense"][1], 33)
                self.assertAlmostEqual(workbook["Monthly 2"]["H8"].value, 0.06)
                self.assertEqual(workbook["Asset Mix"]["A2"].value, "Retail loans")
            finally:
                workbook.close()


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "PyQt6 is required for the UI and PDF test")
class DesktopTests(unittest.TestCase):
    def test_dashboard_repricing_and_pdf(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtGui import QImage
        from PyQt6.QtWidgets import QApplication

        from app import Simulator

        qt = QApplication.instance() or QApplication([])
        window = Simulator()
        try:
            window.show()
            qt.processEvents()
            window.focus.setCurrentIndex(1)
            self.assertEqual(window.cards[1].text(), "5.70%")
            self.assertEqual(window.monthly.item(6, 7).text(), "6.00%")
            self.assertIsInstance(window.grab().toImage(), QImage)
            window.edit_revised_rate(1, "6.50")
            window.scenarios[1]["casa"].setText("35")
            self.assertTrue(window.refresh())
            self.assertEqual(window.cards[1].text(), "5.40%")
            with TemporaryDirectory(dir=".") as directory:
                path = Path(directory) / "report.pdf"
                write_pdf(path, window.analysis, "₹ crore")
                pdf = path.read_bytes()
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertGreater(len(pdf), 10_000)
                self.assertGreaterEqual(pdf.count(b"/Subtype /Image"), 4)
            window.inputs["assets"].setText("0")
            self.assertFalse(window.refresh())
            self.assertFalse(window.export_buttons[0].isEnabled())
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
