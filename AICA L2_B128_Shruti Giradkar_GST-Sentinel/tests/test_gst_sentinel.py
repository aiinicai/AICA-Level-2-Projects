"""
tests/test_gst_sentinel.py
Automated verification suite ensuring all seeded GST compliance scenarios,
DRC-01C (> Rs. 25,00,000) breach detection & ready reconciliation pack,
ML anomaly detection, SQLite persistence, RAG retrieval, and report exports pass.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from data_processing import validate_workbook, load_gst_data
from gst_rules import detect_drc01c_risk, build_drc01c_reconciliation, DRC01C_THRESHOLD_DEFAULT
from risk_engine import build_risk_register
from anomaly_detection import detect_anomalies, build_vendor_intelligence
from database import create_database, log_upload, save_risks, get_risks, update_risk_status
from ai_assistant import generate_gst_guidance
from reports import (
    generate_excel_report,
    generate_drc01c_reconciliation_excel,
    generate_markdown_summary,
)

SYNTHETIC_XLSX = ROOT / "data" / "GST_Sentinel_Synthetic_Dataset.xlsx"


class TestGSTSentinelEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.val = validate_workbook(SYNTHETIC_XLSX)
        cls.sales, cls.purchases, cls.gstr1, cls.gstr2b, cls.gstr3b = load_gst_data(SYNTHETIC_XLSX)
        cls.anomalies = detect_anomalies(cls.gstr3b)
        cls.drc_summary = detect_drc01c_risk(cls.gstr3b, cls.gstr2b, threshold=DRC01C_THRESHOLD_DEFAULT)
        cls.drc_recon = build_drc01c_reconciliation(cls.purchases, cls.gstr2b, cls.gstr3b, threshold=DRC01C_THRESHOLD_DEFAULT)
        cls.risks = build_risk_register(
            cls.sales, cls.purchases, cls.gstr1, cls.gstr2b, cls.gstr3b,
            anomalies_df=cls.anomalies,
            source_file=SYNTHETIC_XLSX.name,
        )

    def test_workbook_validation(self):
        self.assertTrue(self.val["is_valid"])
        self.assertEqual(len(self.sales), 90)
        self.assertEqual(len(self.purchases), 110)

    def test_drc01c_threshold_breach_and_reconciliation(self):
        breached = self.drc_summary[self.drc_summary["drc01c_triggered"]]
        self.assertEqual(breached["period"].tolist(), ["2026-07"])
        july_excess = float(breached["excess_itc"].iloc[0])
        self.assertGreater(july_excess, 2500000.0)

        # Risk Register must include DRC-01C Threshold Breach (High, Score 95)
        drc_risk = self.risks[self.risks["risk_type"] == "DRC-01C Threshold Breach (Rule 88D)"]
        self.assertEqual(len(drc_risk), 1)
        self.assertEqual(drc_risk.iloc[0]["period"], "2026-07")
        self.assertEqual(drc_risk.iloc[0]["risk_level"], "High")
        self.assertEqual(int(drc_risk.iloc[0]["review_score"]), 95)

        # Invoice-level reconciliation must tie out exactly to July's excess ITC
        july_recon = self.drc_recon[self.drc_recon["period"] == "2026-07"]
        self.assertIn("VEN/2026/07/019", july_recon["invoice_no"].values)
        self.assertAlmostEqual(float(july_recon["variance_amount"].sum()), july_excess, places=2)

    def test_duplicate_purchase_detected(self):
        dups = self.risks[self.risks["risk_type"] == "Potential Duplicate ITC"]
        self.assertIn("VEN/2026/06/008", dups["invoice_no"].values)

    def test_missing_gstr2b_detected(self):
        missing = self.risks[self.risks["risk_type"] == "Missing Invoice in GSTR-2B"]
        for inv in ["VEN/2026/05/014", "VEN/2026/07/011", "VEN/2026/07/019", "VEN/2026/09/016"]:
            self.assertIn(inv, missing["invoice_no"].values)

    def test_gstr2b_tax_mismatch_detected(self):
        mismatches = self.risks[self.risks["risk_type"] == "GSTR-2B Tax Mismatch"]
        self.assertIn("VEN/2026/08/013", mismatches["invoice_no"].values)

    def test_gstr1_missing_invoice_detected(self):
        missing = self.risks[self.risks["risk_type"] == "Missing Invoice in GSTR-1"]
        self.assertIn("PRC/2026/06/005", missing["invoice_no"].values)

    def test_gstr1_taxable_value_mismatch_detected(self):
        mismatches = self.risks[self.risks["risk_type"] == "GSTR-1 Taxable Value Mismatch"]
        self.assertIn("PRC/2026/08/009", mismatches["invoice_no"].values)

    def test_gstr3b_september_understatement_detected(self):
        liab = self.risks[self.risks["risk_type"] == "GSTR-3B Liability Mismatch"]
        self.assertIn("2026-09", liab["period"].values)
        sept_amt = liab.loc[liab["period"] == "2026-09", "risk_amount"].iloc[0]
        self.assertAlmostEqual(sept_amt, 25000.0, places=2)

    def test_anomaly_detection_flags_july_spike(self):
        flagged = self.anomalies[self.anomalies["anomaly"] == -1]
        self.assertIn("2026-07", flagged["period"].values)

    def test_sqlite_persistence_and_status_update(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "test.db")
            create_database(db_path)
            run_id = log_upload("demo.xlsx", len(self.sales), len(self.purchases), len(self.risks), db_path=db_path)
            save_risks(self.risks, run_id, "demo.xlsx", db_path=db_path)
            stored = get_risks(db_path)
            self.assertEqual(len(stored), len(self.risks))
            first_id = int(stored.iloc[0]["id"])
            update_risk_status(first_id, "Resolved", "Verified with supplier", db_path=db_path)
            updated = get_risks(db_path)
            row = updated[updated["id"] == first_id].iloc[0]
            self.assertEqual(row["status"], "Resolved")

    def test_rag_assistant_drc01c_and_reports(self):
        drc_finding = self.risks[self.risks["risk_type"] == "DRC-01C Threshold Breach (Rule 88D)"].iloc[0].to_dict()
        res = generate_gst_guidance("Explain DRC-01C Rule 88D and Part B steps", finding_context=drc_finding)
        self.assertTrue(any("DRC-01C" in s or "88D" in s for s in res["sources"]))
        self.assertIn("Disclaimer", res["answer"])

        vendor_intel = build_vendor_intelligence(self.purchases, self.risks)
        xl_bytes = generate_excel_report(
            self.risks, vendor_intel, self.anomalies, "demo.xlsx",
            drc01c_summary_df=self.drc_summary, drc01c_recon_df=self.drc_recon,
        )
        self.assertTrue(len(xl_bytes) > 1000)

        drc_xl = generate_drc01c_reconciliation_excel(self.drc_summary, self.drc_recon, "demo.xlsx")
        self.assertTrue(len(drc_xl) > 1000)

        md_text = generate_markdown_summary(self.risks, "demo.xlsx")
        self.assertIn("DRC-01C", md_text)


if __name__ == "__main__":
    unittest.main()
