"""Tests for load_demo_companies.py: XML validity, balancing, master coverage, mock round trip."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

import load_demo_companies as L
import mock_data
import mock_tally_server
import tally_cashflow_sync as t


class LoaderTests(unittest.TestCase):
    def test_all_vouchers_balance(self):
        for v in mock_data.VOUCHERS + mock_data.SECOND_WAVE:
            L.check_balanced(v)

    def test_xml_well_formed_and_every_ledger_has_a_master(self):
        for company in mock_data.COMPANIES:
            cv = [v for v in L.select_vouchers(False, False, False) if v["company"] == company]
            ledgers = L.collect_ledgers(cv)
            ET.fromstring(L.masters_xml(company, ledgers))
            root = ET.fromstring(L.vouchers_xml(company, cv))
            used = {e.text for e in root.iter("LEDGERNAME")}
            self.assertTrue(used <= set(ledgers), used - set(ledgers))

    def test_parent_groups(self):
        led = L.collect_ledgers([v for v in mock_data.VOUCHERS if v["company"] == mock_data.A])
        self.assertEqual(led["Vendor 087"], "Sundry Creditors")
        self.assertEqual(led["Freelancer 023"], "Sundry Creditors")
        self.assertEqual(led["Trade Purchases"], "Purchase Accounts")
        self.assertEqual(led["Input VAT 5%"], "Duties & Taxes")
        self.assertEqual(led["Bank Muscat - Current A/c"], "Bank Accounts")
        self.assertEqual(led["Admin Expenses"], "Indirect Expenses")

    def test_cancelled_skipped_by_default(self):
        self.assertNotIn("PUR/A/0415", [v["vno"] for v in L.select_vouchers(False, False, False)])
        self.assertIn("PUR/A/0415", [v["vno"] for v in L.select_vouchers(False, True, False)])

    def test_educational_dates(self):
        for v in L.select_vouchers(False, False, True):
            self.assertIn(int(v["date"][6:]), (1, 2, 30, 31, 28, 29), v["date"])
        for v in L.select_vouchers(False, False, True, True):
            self.assertIn(int(v["date"][6:]), (1, 2), v["date"])
        self.assertEqual(L.snap_educational("20261128"), "20261130")
        self.assertEqual(L.snap_educational("20260228"), "20260228")

    def test_second_wave_adds_only_new_masters(self):
        with tempfile.TemporaryDirectory() as d:
            srv = mock_tally_server.start_mock_server(9411)
            try:
                rc = L.main(["--second-wave", "--tally-url", "http://127.0.0.1:9411", "--out", d])
            finally:
                srv.shutdown()
        self.assertEqual(rc, 0)

    def test_round_trip_against_mock_counts(self):
        with tempfile.TemporaryDirectory() as d:
            srv = mock_tally_server.start_mock_server(9412)
            try:
                rc = L.main(["--tally-url", "http://127.0.0.1:9412", "--out", d])
            finally:
                srv.shutdown()
        self.assertEqual(rc, 0)

    def test_error_response_is_reported(self):
        c, a, e, lines = L.parse_result("<RESPONSE><CREATED>1</CREATED><ERRORS>1</ERRORS>"
                                        "<LINEERROR>Ledger not found</LINEERROR></RESPONSE>")
        self.assertEqual((c, e, lines), (1, 1, ["Ledger not found"]))

    def test_manual_files_feed_the_engine_to_the_expected_totals(self):
        """Independent check: read the Alt+O import files back with the engine's own parser."""
        cfg = json.loads((Path(__file__).parent / "config.json").read_text())
        with tempfile.TemporaryDirectory() as d:
            written = L.write_manual_files(d)
            self.assertEqual(len(written), 30)
            for rel in written:
                text = (Path(d) / rel).read_text(encoding="utf-8")
                self.assertTrue(text.startswith('<?xml version="1.0" encoding="UTF-8"?>'))
                self.assertNotIn("SVCURRENTCOMPANY", text)  # imports into the company that is open
            def feed(waves, as_of):
                vs = []
                for company in mock_data.COMPANIES:
                    short = company.replace(" SAOC", "").replace(" ", "")
                    for w in waves:
                        f = Path(d) / "Standard_dates" / w / f"{short}_2_Vouchers.xml"
                        if f.exists():
                            vs += t.parse_tally_xml(f.read_text(encoding="utf-8").split("?>", 1)[1], company, cfg)
                rows, _ = t.build_feed(vs, cfg, as_of)
                return rows, None
            rows1, _ = feed(["Week1"], dt.date(2026, 11, 30))
            rows2, _ = feed(["Week1", "Week2_extra_vouchers"], dt.date(2026, 12, 7))
        def open_total(rows):
            return round(sum(r["Outstanding"] for r in rows if r["Status"] == "Open"), 3), \
                   sum(1 for r in rows if r["Status"] == "Open")
        self.assertEqual(open_total(rows1), (84797.5, 17))
        self.assertEqual(open_total(rows2), (92822.5, 18))


if __name__ == "__main__":
    unittest.main()
