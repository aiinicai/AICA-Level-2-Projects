"""Run with:  python -m unittest discover -s tests"""
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import pipeline  # noqa: E402
from tally_xml import voucher_xml  # noqa: E402

SAMPLE = os.path.join(ROOT, "samples", "gstr2b_sample.json")


def run():
    cfg = pipeline.load_settings(os.path.join(ROOT, "settings.example.json"))
    masters = json.load(open(os.path.join(ROOT, "samples", "mock_tally_masters.json")))
    docs, _ = pipeline.load_files([SAMPLE], cfg)
    pipeline.check_against_masters(docs, cfg, masters)
    return cfg, {d["number"]: d for d in docs}


class DemoTests(unittest.TestCase):
    def test_statuses(self):
        _, d = run()
        self.assertEqual(d["HH/101"]["status"], "Ready")
        self.assertEqual(d["RTS/09"]["status"], "Skip: RCM")
        self.assertEqual(d["DS/310"]["status"], "ERROR")          # no ledger for 3 %
        self.assertEqual(d["NE/56"]["status"], "ERROR")           # value does not tie
        self.assertEqual(d["DS/311"]["status"], "Already in Tally")

    def test_party_matching(self):
        _, d = run()
        self.assertEqual(d["HH/101"]["party"], "Himalaya Hardware")   # by GSTIN
        self.assertEqual(d["DP-2026-77"]["party"], "Delhi Packaging Co")  # by name
        self.assertTrue(d["SIS/88"]["party_new"])                     # unknown supplier

    def test_every_voucher_balances(self):
        cfg, d = run()
        for doc in d.values():
            if doc["status"] != "Ready":
                continue
            xml, _ = voucher_xml(doc, cfg)
            root = ET.fromstring(xml)
            amounts = [float(e.find("AMOUNT").text) for e in root.findall("LEDGERENTRIES.LIST")]
            self.assertAlmostEqual(sum(amounts), 0, places=2, msg=doc["number"])

    def test_credit_note_becomes_debit_note(self):
        cfg, d = run()
        xml, _ = voucher_xml(d["HH/CN/05"], cfg)
        self.assertIn('VCHTYPE="Debit Note"', xml)

    def test_files_written(self):
        cfg, d = run()
        with tempfile.TemporaryDirectory() as t:
            n = pipeline.write_vouchers(list(d.values()), cfg, t)
            self.assertEqual(n, sum(1 for x in d.values() if x["status"] == "Ready"))


if __name__ == "__main__":
    unittest.main()
