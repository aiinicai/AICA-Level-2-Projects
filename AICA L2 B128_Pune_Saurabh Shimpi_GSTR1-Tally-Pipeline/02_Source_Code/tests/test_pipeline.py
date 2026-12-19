"""End-to-end verification tests for Aksha Formats, Duplicate Detection, Dark Mode, Live Tally, and Exports."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import SAMPLE_DATA_DIR
from database import DatabaseManager
from logic.gst_validator import compute_gstin_check_char, validate_gstin, validate_invoice
from logic.pdf_extractor import extract_invoice_from_text
from logic.pipeline_service import PipelineService
from logic.tally_xml_builder import (
    fetch_live_tally_companies,
    fetch_tally_ledger_names_only,
    parse_tally_active_company_xml,
    parse_tally_companies_xml,
    parse_tally_ledger_names_xml,
)


AKSHA_RTA_SAMPLE_TEXT = """TAX INVOICE
See Rule 46 of the CGST rules, 2017
ORIGINAL FOR RECIPIENT
Details of Supplier of Service DUPLICATE FOR SUPPLIER
Name AKSHA MONEYWORKS4U PRIVATE LIMITED ( ARN-287729 )
Date : 04/11/2026
Inv serial No. : CRTI/2026-27/007
GSTIN/Unique ID 27AAZCA8320M1ZX
Details of Recipient (Billed to)
Name Canara Robeco Mutual Fund
State Maharashtra
State Code 27
GSTIN/Unique ID 27AAATC3901G1Z5
Place of supply: Mumbai
Name of State: Maharashtra
997152 1511.73 9.00% 136.06 9.00% 136.06 0.00% 0.00
Total 1511.73 136.06 136.06 0.00
Total Invoice Value (In figure) 1783.84
Amount of Tax subject to Reverse Charge NO
"""

AKSHA_MBK_PAGE_SAMPLE_TEXT = """MF
MBKv11.70.4
GSTIN
PAN
AKSHA MONEYWORKS4U PRIVATE LIMITED
27AAZCA8320M1ZX
AAZCA8320M
:
: Distributor Code : ARN-287729
APEX SIF
One World Center, Tower 1
Maharashtra
TAX INVOICE
27AAATB0102C1ZR
:
:
Invoice No
Invoice Date
BSM/26-27/E/1
:
:
November 04, 2026
1 857.23 9 77.15 0 0
Distributor Commission for Sale of Mutual Fund Products
997152 9 77.15
Total 857.23 77.15 77.15 0
Total invoice value 1011.53
GST payable under Reverse charge No
"""


class TestPipelineEndToEnd(unittest.TestCase):
    @staticmethod
    def _write_text_pdf(path: Path, pages_text: list[str]) -> Path:
        import pymupdf

        path.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open()
        for txt in pages_text:
            page = doc.new_page()
            page.insert_text((40, 50), txt, fontsize=10)
        doc.save(str(path))
        doc.close()
        return path

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_gstr1.db"
        self.db = DatabaseManager(self.db_path)
        self.service = PipelineService(self.db)
        self.fx_dir = Path(self.tmp_dir.name) / "fixtures"
        sup_g = "27AABCU9603R1Z" + compute_gstin_check_char("27AABCU9603R1Z")
        sup_hdr = f"TAX INVOICE\nSupplier: Apex Precision Engineering Pvt Ltd\nGSTIN: {sup_g}\n"
        self.inv_01 = self._write_text_pdf(
            self.fx_dir / "INV_01_B2B_Intra_MH.pdf",
            [
                sup_hdr
                + "Invoice No: INV-26-001\nInvoice Date: 05-12-2026\n"
                "Bill To: Bharat Heavy Components Ltd\nGSTIN: 27AAACB2894G1Z"
                + compute_gstin_check_char("27AAACB2894G1Z")
                + "\nPlace of Supply: 27 - Maharashtra\n"
                "CNC Servo Drive Module 850152 NOS 2 50000 100000 18% 18000\n"
                "Taxable Value: 100000.00\nCGST @ 9%: 9000.00\nSGST @ 9%: 9000.00\nInvoice Total: 118000.00\n"
            ],
        )
        self.inv_02 = self._write_text_pdf(
            self.fx_dir / "INV_02_B2B_Inter_KA.pdf",
            [
                sup_hdr
                + "Invoice No: INV-26-002\nInvoice Date: 06-12-2026\n"
                "Bill To: Deccan Robotics Systems Pvt Ltd\nGSTIN: 29AABCD4412K1Z"
                + compute_gstin_check_char("29AABCD4412K1Z")
                + "\nPlace of Supply: 29 - Karnataka\n"
                "Planetary Gearbox 848340 NOS 1 50000 50000 18% 9000\n"
                "Taxable Value: 50000.00\nIGST @ 18%: 9000.00\nInvoice Total: 59000.00\n"
            ],
        )
        self.inv_03 = self._write_text_pdf(
            self.fx_dir / "INV_03_B2CL_Inter_DL.pdf",
            [
                sup_hdr
                + "Invoice No: INV-26-003\nInvoice Date: 07-12-2026\n"
                "Bill To: Delhi Mega Consumer Store\nPlace of Supply: 07 - Delhi\n"
                "Steel Structure 730890 NOS 1 300000 300000 18% 54000\n"
                "Taxable Value: 300000.00\nIGST @ 18%: 54000.00\nInvoice Total: 354000.00\n"
            ],
        )
        self.inv_04 = self._write_text_pdf(
            self.fx_dir / "INV_04_B2CS_Intra_MH.pdf",
            [
                sup_hdr
                + "Invoice No: INV-26-004\nInvoice Date: 08-12-2026\n"
                "Bill To: Retail Buyer Pune\nPlace of Supply: 27 - Maharashtra\n"
                "Plastic Enclosures 392690 NOS 1 10000 10000 18% 1800\n"
                "Taxable Value: 10000.00\nCGST @ 9%: 900.00\nSGST @ 9%: 900.00\nInvoice Total: 11800.00\n"
            ],
        )
        self.inv_05 = self._write_text_pdf(
            self.fx_dir / "INV_05_B2CS_Inter_GJ.pdf",
            [
                sup_hdr
                + "Invoice No: INV-26-005\nInvoice Date: 09-12-2026\n"
                "Bill To: Surat Retail Buyer\nPlace of Supply: 24 - Gujarat\n"
                "Consulting Work 998311 SER 1 20000 20000 18% 3600\n"
                "Taxable Value: 20000.00\nIGST @ 18%: 3600.00\nInvoice Total: 23600.00\n"
            ],
        )
        self.inv_06 = self._write_text_pdf(
            self.fx_dir / "INV_06_Error_GSTIN_Mismatch.pdf",
            [
                sup_hdr
                + "Invoice No: INV-26-006\nInvoice Date: 10-12-2026\n"
                "Bill To: Sunrise Switchgear Ltd\nGSTIN: 27AABCS1429B1Z0\n"
                "Place of Supply: 27 - Maharashtra\n"
                "Control Panel Enclosure 853810 NOS 2 20000 40000 18% 7200\n"
                "Taxable Value: 40000.00\nCGST @ 9%: 3600.00\nSGST @ 9%: 3600.00\nInvoice Total: 49500.00\n"
            ],
        )
        self.aksha_rta_pdf = self._write_text_pdf(self.fx_dir / "Aksha_RTA_CRTI_007.pdf", [AKSHA_RTA_SAMPLE_TEXT])
        self.aksha_mbk_pdf = self._write_text_pdf(
            self.fx_dir / "Aksha_MBK_MultiPage_Sample.pdf",
            [
                AKSHA_MBK_PAGE_SAMPLE_TEXT,
                AKSHA_MBK_PAGE_SAMPLE_TEXT.replace("BSM/26-27/E/1", "DM/26-27/E/7"),
                AKSHA_MBK_PAGE_SAMPLE_TEXT.replace("BSM/26-27/E/1", "FTSM/26-27/E/6"),
            ],
        )

    def tearDown(self) -> None:
        try:
            self.db.close()
        except Exception:
            pass
        self.tmp_dir.cleanup()

    def test_gstin_checksum_validation(self) -> None:
        prefix = "27AABCU9603R1Z"
        valid = prefix + compute_gstin_check_char(prefix)
        ok, err = validate_gstin(valid)
        self.assertTrue(ok, err)

        bad = prefix + ("0" if valid[-1] != "0" else "1")
        ok_bad, _ = validate_gstin(bad)
        self.assertFalse(ok_bad)

    def test_aksha_seeded_company_and_both_real_formats(self) -> None:
        aksha = self.service.clients.get_by_gstin("27AAZCA8320M1ZX")
        self.assertIsNotNone(aksha)
        aksha_id = int(aksha["id"])
        formats = self.service.get_company_formats(aksha_id)
        self.assertEqual(len(formats), 1)
        std_fmt = formats[0]
        self.assertEqual(std_fmt["format_name"], "Standard GST Invoice Format")

        # Verify RTA text parsing via consolidated format
        rta_payload = extract_invoice_from_text(AKSHA_RTA_SAMPLE_TEXT, "CRTI.pdf", std_fmt)
        self.assertEqual(rta_payload["invoice_number"], "CRTI/2026-27/007")
        self.assertEqual(rta_payload["recipient_name"], "Canara Robeco Mutual Fund")
        self.assertEqual(rta_payload["recipient_gstin"], "27AAATC3901G1Z5")
        self.assertAlmostEqual(rta_payload["taxable_value"], 1511.73, places=2)
        self.assertAlmostEqual(rta_payload["invoice_total"], 1783.84, places=2)

        # Verify MBKv11.70.4 OCR text parsing + November 04, 2026 normalization via same consolidated format
        from logic.pdf_extractor import _dict_to_invoice_record
        mbk_payload = extract_invoice_from_text(AKSHA_MBK_PAGE_SAMPLE_TEXT, "MBK.pdf [Page 1]", std_fmt)
        rec = _dict_to_invoice_record(mbk_payload, "MBK.pdf [Page 1]", "TEST", std_fmt["format_name"])
        validate_invoice(rec, client_state_code="27")
        self.assertEqual(rec.validation_status, "VALID")
        self.assertEqual(rec.invoice_number, "BSM/26-27/E/1")
        self.assertEqual(rec.invoice_date, "04-11-2026")
        self.assertEqual(rec.recipient_name, "APEX SIF")
        self.assertEqual(rec.recipient_gstin, "27AAATB0102C1ZR")
        self.assertEqual(rec.place_of_supply_code, "27")
        self.assertAlmostEqual(rec.invoice_total, 1011.53, places=2)

        # Verify multi-page Aksha sample PDFs ingestion + splitting via consolidated format
        mbk_recs = self.service.ingest_pdfs(aksha_id, [self.aksha_mbk_pdf], backend="COMPANY_FORMAT", format_id=std_fmt["id"])
        self.assertEqual(len(mbk_recs), 3)
        self.assertEqual({r.invoice_number for r in mbk_recs}, {"BSM/26-27/E/1", "DM/26-27/E/7", "FTSM/26-27/E/6"})

    def test_duplicate_detection_and_consider_vs_exclude_decision(self) -> None:
        aksha = self.service.clients.get_by_gstin("27AAZCA8320M1ZX")
        cid = int(aksha["id"])
        aksha_rta_pdf = self.aksha_rta_pdf
        self.assertTrue(aksha_rta_pdf.exists())

        # First ingest -> unique
        first_batch = self.service.ingest_pdfs(cid, [aksha_rta_pdf], backend="OFFLINE_HEURISTIC")
        self.assertEqual(len(first_batch), 1)
        self.assertFalse(first_batch[0].is_duplicate)
        self.assertTrue(first_batch[0].approved_for_export)

        # Second ingest of same invoice -> flagged as duplicate with PENDING_REVIEW and excluded from export
        second_batch = self.service.ingest_pdfs(cid, [aksha_rta_pdf], backend="OFFLINE_HEURISTIC")
        self.assertEqual(len(second_batch), 1)
        dup = second_batch[0]
        self.assertTrue(dup.is_duplicate)
        self.assertEqual(dup.duplicate_decision, "PENDING_REVIEW")
        self.assertFalse(dup.approved_for_export)
        self.assertEqual(len(self.service.get_exportable_invoices(cid)), 1)

        # User decides: DO_NOT_CONSIDER -> stays excluded
        self.service.set_duplicate_decision(cid, dup.id, "DO_NOT_CONSIDER")
        self.assertEqual(len(self.service.get_exportable_invoices(cid)), 1)

        # User decides: CONSIDER -> included in final dataset
        self.service.set_duplicate_decision(cid, dup.id, "CONSIDER")
        self.assertEqual(len(self.service.get_exportable_invoices(cid)), 2)

    def test_live_tally_xml_parsing_pull_and_push_guard(self) -> None:
        collection_xml = """<ENVELOPE><BODY><DATA><COLLECTION>
            <COMPANY NAME="Apex Precision - FY26"><GSTIN>27AABCU9603R1ZN</GSTIN></COMPANY>
            <COMPANY NAME="Deccan Logistics - FY26"><GSTIN>29AABCD4412K1ZP</GSTIN></COMPANY>
        </COLLECTION></DATA></BODY></ENVELOPE>"""
        companies = parse_tally_companies_xml(collection_xml)
        self.assertEqual([c["name"] for c in companies], ["Apex Precision - FY26", "Deccan Logistics - FY26"])

        active_xml = "<ENVELOPE><CURRENTCOMPANY>Apex Precision - FY26</CURRENTCOMPANY></ENVELOPE>"
        self.assertEqual(parse_tally_active_company_xml(active_xml), "Apex Precision - FY26")

        def fake_post(url, data=None, headers=None, timeout=5.0):
            body_text = data.decode("utf-8") if isinstance(data, bytes) else str(data)
            resp = MagicMock()
            resp.ok = True
            resp.status_code = 200
            if "LiveOpenCompanies" in body_text:
                resp.text = collection_xml
            elif "LiveCurrentCompanyReport" in body_text:
                resp.text = active_xml
            else:
                resp.text = "<RESPONSE><CREATED>1</CREATED><ERRORS>0</ERRORS></RESPONSE>"
            return resp

        cid = self.service.default_client_id
        sample_pdf = self.inv_01
        self.service.ingest_pdfs(cid, [sample_pdf], backend="OFFLINE_HEURISTIC")

        with patch("logic.tally_xml_builder.requests.post", side_effect=fake_post):
            status = fetch_live_tally_companies("http://localhost:9000")
            self.assertTrue(status["online"])
            self.assertEqual(status["active_company"], "Apex Precision - FY26")

            ok_unbound, msg_unbound, _ = self.service.push_tally_http(cid)
            self.assertFalse(ok_unbound)
            self.assertIn("No Tally company is bound", msg_unbound)

            self.service.bind_pulled_tally_company(cid, "Some Other Company")
            ok_wrong, msg_wrong, _ = self.service.push_tally_http(cid)
            self.assertFalse(ok_wrong)
            self.assertIn("NOT currently open/live", msg_wrong)

            self.service.bind_pulled_tally_company(cid, "Apex Precision - FY26")
            ok_live, _, cnt = self.service.push_tally_http(cid)
            self.assertTrue(ok_live)
            self.assertEqual(cnt, 1)

    def test_sample_ingestion_validation_fix_and_exports(self) -> None:
        pdfs = [self.inv_01, self.inv_02, self.inv_03, self.inv_04, self.inv_05, self.inv_06]
        self.assertEqual(len(pdfs), 6)

        cid = self.service.default_client_id
        records = self.service.ingest_pdfs(cid, pdfs, backend="OFFLINE_HEURISTIC")
        self.assertEqual(len(records), 6)

        by_name = {r.source_file: r for r in records}
        self.assertEqual(by_name["INV_01_B2B_Intra_MH.pdf"].gstr1_table, "4A_B2B")
        self.assertEqual(by_name["INV_02_B2B_Inter_KA.pdf"].gstr1_table, "4A_B2B")
        self.assertEqual(by_name["INV_03_B2CL_Inter_DL.pdf"].gstr1_table, "5_B2CL")
        self.assertEqual(by_name["INV_04_B2CS_Intra_MH.pdf"].gstr1_table, "7_B2CS")
        self.assertEqual(by_name["INV_05_B2CS_Inter_GJ.pdf"].gstr1_table, "7_B2CS")

        err_inv = by_name["INV_06_Error_GSTIN_Mismatch.pdf"]
        self.assertEqual(err_inv.validation_status, "ERROR")
        self.assertEqual(err_inv.gstr1_table, "REVIEW_REQUIRED")
        self.assertFalse(err_inv.approved_for_export)

        err_inv.recipient_gstin = "27AABCS1429B1Z" + compute_gstin_check_char("27AABCS1429B1Z")
        err_inv.invoice_total = 47200.00
        err_inv.approved_for_export = True
        fixed = self.service.update_and_revalidate(cid, err_inv, save_ledger_rule=True)
        self.assertEqual(fixed.validation_status, "VALID")
        self.assertEqual(fixed.gstr1_table, "4A_B2B")

        xml_path = Path(self.tmp_dir.name) / "out.xml"
        _, count, xml_str = self.service.export_tally_xml_file(cid, xml_path)
        self.assertEqual(count, 6)
        root = ET.fromstring(xml_str)
        vouchers = root.findall(".//VOUCHER")
        self.assertEqual(len(vouchers), 6)
        for v in vouchers:
            amounts = [float(el.text) for el in v.findall("./ALLLEDGERENTRIES.LIST/AMOUNT")]
            self.assertAlmostEqual(sum(amounts), 0.0, places=2)

        json_path = Path(self.tmp_dir.name) / "gstr1.json"
        _, j_count, json_str = self.service.export_gstr1_json_file(cid, "122026", json_path)
        self.assertEqual(j_count, 6)
        payload = json.loads(json_str)
        self.assertEqual(len(payload["b2b"]), 3)
        self.assertEqual(len(payload["b2cl"]), 1)
        self.assertEqual(len(payload["b2cs"]), 2)
        self.assertGreaterEqual(len(payload["hsn"]["data"]), 6)

    def test_separate_cgst_sgst_multiline_and_refresh_workflow(self) -> None:
        # 1. Multi-line PyMuPDF text extraction separates CGST, SGST, and IGST accurately
        multiline_mbk = """MF
MBKv11.70.4
AKSHA MONEYWORKS4U PRIVATE LIMITED
GSTIN : 27AAZCA8320M1ZX
Distributor Code : ARN-287729
Mahindra Manulife Mutual Fund
GSTIN : 27AAETM4106F1ZU
Invoice Date : November 06, 2026
Invoice No : MMSM/26-27/E/1
997152
865.40
9
77.89
9
77.89
0
0
Total
865.40
77.89
77.89
0
Total invoice value 1021.18
"""
        parsed = extract_invoice_from_text(multiline_mbk, "MMSM.pdf")
        self.assertAlmostEqual(parsed["taxable_value"], 865.40, places=2)
        self.assertAlmostEqual(parsed["cgst_amount"], 77.89, places=2)
        self.assertAlmostEqual(parsed["sgst_amount"], 77.89, places=2)
        self.assertAlmostEqual(parsed["igst_amount"], 0.00, places=2)
        self.assertAlmostEqual(parsed["cgst_rate"], 9.0, places=2)
        self.assertAlmostEqual(parsed["sgst_rate"], 9.0, places=2)

        # 2. Geometric drawn table PDF (merged CGST/SGST/IGST headers) + Refresh re-apply rules
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

        tbl_pdf = Path(self.tmp_dir.name) / "drawn_table_mbk.pdf"
        doc = SimpleDocTemplate(str(tbl_pdf), pagesize=A4)
        styles = getSampleStyleSheet()
        table_data = [
            ["Sl", "Description", "HSN", "Taxable Value", "CGST", "", "SGST", "", "IGST", ""],
            ["", "", "", "", "Rate", "Amount", "Rate", "Amount", "Rate", "Amount"],
            ["1", "Brokerage Oct-2026", "997152", "865.40", "9", "77.89", "9", "77.89", "0", "0"],
            ["", "Total", "", "865.40", "", "77.89", "", "77.89", "", "0"],
        ]
        tbl = Table(table_data)
        tbl.setStyle(
            TableStyle(
                [
                    ("SPAN", (4, 0), (5, 0)),
                    ("SPAN", (6, 0), (7, 0)),
                    ("SPAN", (8, 0), (9, 0)),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ]
            )
        )
        doc.build(
            [
                Paragraph("AKSHA MONEYWORKS4U PRIVATE LIMITED", styles["Normal"]),
                Paragraph("GSTIN : 27AAZCA8320M1ZX", styles["Normal"]),
                Paragraph("Distributor Code : ARN-287729", styles["Normal"]),
                Paragraph("Mahindra Manulife Mutual Fund", styles["Normal"]),
                Paragraph("GSTIN : 27AAETM4106F1ZU", styles["Normal"]),
                Paragraph("Invoice Date : November 06, 2026", styles["Normal"]),
                Paragraph("Invoice No : MMSM/26-27/E/1", styles["Normal"]),
                tbl,
                Paragraph("Total invoice value 1021.18", styles["Normal"]),
            ]
        )

        aksha = self.service.clients.get_by_gstin("27AAZCA8320M1ZX")
        cid = int(aksha["id"])
        ingested = self.service.ingest_pdfs(cid, [tbl_pdf], backend="OFFLINE_HEURISTIC")
        self.assertEqual(len(ingested), 1)
        inv = ingested[0]
        self.assertEqual(inv.validation_status, "VALID")
        self.assertAlmostEqual(inv.cgst_amount, 77.89, places=2)
        self.assertAlmostEqual(inv.sgst_amount, 77.89, places=2)
        self.assertAlmostEqual(inv.igst_amount, 0.00, places=2)
        self.assertIn("AKSHA", inv.raw_text)

        # Save a new ledger mapping rule + format and trigger Refresh across all working invoices
        self.service.mappings.upsert_rule(
            client_id=cid,
            rule_key="CUSTOM_MF_18",
            supply_type="INTRA",
            gst_rate=18.0,
            party_ledger="Mahindra MF Receivable",
            sales_ledger="MF Brokerage Income @ 18%",
            cgst_ledger="CGST Output 9%",
            sgst_ledger="SGST Output 9%",
            party_gstin="27AAETM4106F1ZU",
            source="USER_CONFIRMED",
        )
        refreshed = self.service.refresh_working_invoices(cid)
        self.assertEqual(len(refreshed), 1)
        self.assertEqual(refreshed[0].sales_ledger, "MF Brokerage Income @ 18%")
        self.assertEqual(refreshed[0].party_ledger, "Mahindra MF Receivable")

    def test_pyqt6_themes_duplicate_dialog_and_pull_only_tally(self) -> None:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PyQt6.QtWidgets import QApplication, QHeaderView
        from main_app import ClientDialog, DuplicateReviewDialog, MainWindow

        app = QApplication.instance() or QApplication([])
        win = MainWindow(db_path=self.db_path)
        win.resize(1366, 820)
        win.show()
        app.processEvents()

        self.assertEqual(win.pages.count(), 7)
        self.assertEqual(win.inv_table.columnCount(), 19)
        self.assertEqual(win.inv_table.horizontalHeaderItem(13).text(), "CGST (₹)")
        self.assertEqual(win.inv_table.horizontalHeaderItem(14).text(), "SGST (₹)")
        self.assertEqual(win.inv_table.horizontalHeaderItem(15).text(), "IGST (₹)")
        self.assertEqual(win.inv_table.horizontalHeaderItem(18).text(), "Error / Note")
        self.assertTrue(win.tp_bound_company_edit.isReadOnly())
        self.assertEqual(
            win.inv_table.horizontalHeader().sectionResizeMode(4),
            QHeaderView.ResizeMode.Interactive,
        )

        # Verify symbol-only theme button (no text) and theme toggle
        self.assertIn(win.theme_btn.text(), ("🌙", "☀"))
        initial_dark = win.dark_mode
        win._toggle_theme()
        self.assertEqual(win.dark_mode, not initial_dark)
        self.assertEqual(win.theme_btn.text(), "☀" if win.dark_mode else "🌙")
        win._toggle_theme()
        self.assertEqual(win.dark_mode, initial_dark)

        # Verify Inspector shows top & bottom row fields simultaneously on Step 3 Verify page
        win._switch_page(2)
        app.processEvents()
        self.assertGreater(win.inv_table.width(), 900)
        self.assertTrue(win.ed_inv_no.isVisible())
        self.assertTrue(win.ed_total.isVisible())
        self.assertTrue(win.ed_cgst_ledger.isVisible())
        self.assertLess(win.ed_inv_no.geometry().bottom(), win.ed_cgst_ledger.geometry().top())

        dlg = ClientDialog(self.service, win, self.service.get_client(self.service.default_client_id))
        self.assertFalse(dlg.tally_company_combo.isEditable())
        dlg.close()

        dup_dlg = DuplicateReviewDialog([], win)
        dup_dlg.close()

        # Verify 5-Step Staged Workflow + Parser Details editing & raw text tagging (Page 5)
        sample_pdf = self.inv_01
        win.staged_invoices = win.service.collect_invoices_staged(
            win.current_client_id, [sample_pdf], backend="OFFLINE_HEURISTIC"
        )
        win.staged_invoices = win.service.map_staged_invoices_with_tally(
            win.current_client_id, win.staged_invoices, reclassify_formats=False
        )
        win._switch_page(2)
        win._refresh_all()
        win.inv_table.selectRow(0)
        app.processEvents()
        win._switch_page(5)
        win.parser_raw_text.setPlainText("CUSTOM_TAGGED_INV_999")
        cursor = win.parser_raw_text.textCursor()
        cursor.select(cursor.SelectionType.Document)
        win.parser_raw_text.setTextCursor(cursor)
        inv_idx = win.tag_field_combo.findData("invoice_number")
        win.tag_field_combo.setCurrentIndex(inv_idx)
        with patch("PyQt6.QtWidgets.QMessageBox.information"):
            win._tag_raw_text_to_field()
            win._save_parser_details_edits()
        self.assertEqual(win.ed_inv_no.text(), "CUSTOM_TAGGED_INV_999")

        # Verify Apply-Selection-to-Remaining across Step 2 Rules & Step 3 Verify Grid
        win._switch_page(1)
        if win.rules_table.rowCount() >= 2:
            win.rules_table.item(0, 7).setText("Uniform Sales @ 18%")
            with patch("PyQt6.QtWidgets.QMessageBox.information"):
                filled = win._fill_table_selection_to_remaining(win.rules_table, {7}, all_rows=False, row=0, col=7)
            self.assertGreater(filled, 0)
            self.assertEqual(win.rules_table.item(1, 7).text(), "Uniform Sales @ 18%")

        from logic.models import InvoiceRecord
        inv_extra = InvoiceRecord(
            id=-99,
            source_file="INV_02_B2C_Inter_KA.pdf",
            recipient_name="Test Party B",
            invoice_number="INV-EXTRA-2",
            invoice_date="16-11-2026",
            place_of_supply_code="27",
            taxable_value=1000.0,
            cgst_amount=90.0,
            sgst_amount=90.0,
            invoice_total=1180.0,
            sales_ledger="Old Ledger",
        )
        win.staged_invoices.append(inv_extra)
        win._switch_page(2)
        win._refresh_all()
        win.inv_table.selectRow(0)
        win.ed_sales_ledger.setText("Broadcast Sales @ 18%")
        with patch("PyQt6.QtWidgets.QMessageBox.information"):
            win._apply_invoice_selection_to_remaining(
                win.inv_table, is_db=False, mode="SALES_TAX_LEDGERS", from_inspector=True, only_below=True
            )
        self.assertEqual(win.staged_invoices[1].sales_ledger, "Broadcast Sales @ 18%")
        win.staged_invoices.pop()

        # Verify Step 4 saves without duplicating data
        commit1 = win.service.commit_staged_to_database(win.current_client_id, win.staged_invoices)
        commit2 = win.service.commit_staged_to_database(win.current_client_id, win.staged_invoices)
        self.assertEqual(commit1["saved"], 1)
        self.assertEqual(commit2["saved"], 0)
        self.assertEqual(commit2["skipped_duplicates"], 1)

        win.service.db.close()
        win.close()
        app.processEvents()

    def test_tally_ledger_names_only_pull_and_column_mapping(self) -> None:
        ledger_xml = """<ENVELOPE><BODY><DATA><COLLECTION>
            <LEDGER NAME="MF Commission Sales 18%"><PARENT>Sales Accounts</PARENT><CLOSINGBALANCE>-999999</CLOSINGBALANCE></LEDGER>
            <LEDGER NAME="Output CGST 9%"><PARENT>Duties &amp; Taxes</PARENT></LEDGER>
            <LEDGER NAME="Output SGST 9%"><PARENT>Duties &amp; Taxes</PARENT></LEDGER>
        </COLLECTION></DATA></BODY></ENVELOPE>"""
        parsed = parse_tally_ledger_names_xml(ledger_xml)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(set(parsed[0].keys()), {"ledger_name", "parent_group"})
        self.assertEqual(parsed[0]["ledger_name"], "MF Commission Sales 18%")
        self.assertEqual(parsed[0]["parent_group"], "Sales Accounts")

        def fake_post(url, data=None, headers=None, timeout=8.0):
            resp = MagicMock()
            resp.ok = True
            resp.status_code = 200
            resp.text = ledger_xml
            # Verify the XML query fetches ONLY NAME and PARENT (no balances/vouchers)
            req_str = data.decode("utf-8") if isinstance(data, bytes) else str(data)
            self.assertIn("<FETCH>NAME, PARENT</FETCH>", req_str)
            self.assertNotIn("BALANCE", req_str.upper())
            return resp

        cid = self.service.default_client_id
        sample_pdf = self.inv_01
        self.service.ingest_pdfs(cid, [sample_pdf], backend="OFFLINE_HEURISTIC")

        with patch("logic.tally_xml_builder.requests.post", side_effect=fake_post):
            res = self.service.pull_tally_ledger_names_only(cid)
            self.assertTrue(res["online"])
            self.assertEqual(res["count"], 3)

        self.service.save_tally_column_mappings(
            cid,
            [
                {
                    "tally_field": "SALES_LEDGER",
                    "invoice_source_col": "taxable_value",
                    "default_tally_ledger": "MF Commission Sales 18%",
                    "notes": "Mapped from Tally",
                },
                {
                    "tally_field": "NARRATION",
                    "invoice_source_col": "line_items.description",
                    "default_tally_ledger": "",
                    "notes": "Item description",
                },
            ],
        )
        updated = self.service.apply_tally_mappings_to_working_invoices(cid)
        self.assertEqual(updated, 1)
        invs = self.service.get_invoices(cid)
        self.assertEqual(invs[0].sales_ledger, "MF Commission Sales 18%")

        xml_path = Path(self.tmp_dir.name) / "mapped_tally.xml"
        _, _, xml_str = self.service.export_tally_xml_file(cid, xml_path)
        self.assertIn("MF Commission Sales 18%", xml_str)
        self.assertIn("CNC Servo Drive Module", xml_str)

        # Verify mappings are remembered across restarts & auto-apply to newly ingested PDFs
        self.service.save_party_ledger_mapping_rule(
            client_id=cid,
            party_name="Bharat Heavy Components Ltd",
            party_gstin=invs[0].recipient_gstin,
            supply_type="INTRA",
            gst_rate=18.0,
            party_ledger="Bharat Heavy Tally Ledger",
            sales_ledger="MF Commission Sales 18%",
        )
        restarted_service = PipelineService(DatabaseManager(self.db_path))
        self.assertEqual(len(restarted_service.get_tally_ledgers(cid)), 3)
        sample_pdf2 = self.inv_01
        re_ingested = restarted_service.ingest_pdfs(cid, [sample_pdf2], backend="OFFLINE_HEURISTIC")
        self.assertEqual(re_ingested[0].party_ledger, "Bharat Heavy Tally Ledger")
        self.assertEqual(re_ingested[0].sales_ledger, "MF Commission Sales 18%")

    def test_10_compliance_sequencing_duplicate_index_and_ui_upgrades(self) -> None:
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QApplication
        from logic import InvoiceRecord, build_gstr1_json_string, build_tally_sales_xml, push_xml_to_tally
        from logic.duplicate_detector import DuplicateIndex, detect_duplicate_against_pool
        from ui_dialogs import EditableComboBox
        from main_app import MainWindow

        cid = self.service.save_client(
            gstin="27AABCA1234B1Z5",
            legal_name="Apex Engineering Pvt Ltd",
            state_code="27",
            tally_company_name="Apex Tally",
            gross_turnover=65000000.0,
        )
        client = self.service.get_client(cid)
        self.assertEqual(float(client["gross_turnover"]), 65000000.0)

        # 1. Deterministic REMOTEID / GUID and Tally ERRORS count regex check
        valid_rec_gstin = "27AAACD1234E1Z" + compute_gstin_check_char("27AAACD1234E1Z")
        inv = InvoiceRecord(
            source_file="INV-9001.pdf",
            invoice_number="INV-9001",
            invoice_date="15-05-2026",
            recipient_name="Delta Motors Pvt Ltd",
            recipient_gstin=valid_rec_gstin,
            supplier_gstin="27AABCA1234B1Z" + compute_gstin_check_char("27AABCA1234B1Z"),
            supplier_state_code="27",
            place_of_supply_code="27",
            taxable_value=10000.0,
            cgst_amount=900.0,
            sgst_amount=900.0,
            invoice_total=11800.0,
            approved_for_export=True,
            validation_status="VALID",
        )
        validate_invoice(inv, client_state_code="27")
        xml1, _ = build_tally_sales_xml([inv], "Apex Tally")
        xml2, _ = build_tally_sales_xml([inv], "Apex Tally")
        self.assertEqual(xml1, xml2)
        self.assertIn("REMOTEID=", xml1)
        self.assertIn("<GUID>", xml1)

        with patch("logic.tally_xml_builder.requests.post") as mock_post:
            bad_resp = MagicMock(status_code=200, text="<RESPONSE><ERRORS>2</ERRORS><CREATED>0</CREATED></RESPONSE>")
            bad_resp.raise_for_status = MagicMock()
            ok_resp = MagicMock(status_code=200, text="<RESPONSE><ERRORS>0</ERRORS><CREATED>1</CREATED></RESPONSE>")
            ok_resp.raise_for_status = MagicMock()
            mock_post.side_effect = [bad_resp, ok_resp]
            ok_bad, _ = push_xml_to_tally(xml1)
            ok_good, _ = push_xml_to_tally(xml1)
            self.assertFalse(ok_bad)
            self.assertTrue(ok_good)

        # 2. GSTR-1 Table 12 HSN fallback when line_items is empty + gross_turnover
        gstr_json = json.loads(
            build_gstr1_json_string([inv], supplier_gstin="27AABCA1234B1Z5", filing_period="052026", gross_turnover=65000000.0)
        )
        self.assertEqual(float(gstr_json["gt"]), 65000000.0)
        self.assertGreaterEqual(len(gstr_json["hsn"]["data"]), 1)
        self.assertEqual(float(gstr_json["hsn"]["data"][0]["txval"]), 10000.0)

        # 3. DuplicateIndex O(1) parity check
        idx = DuplicateIndex([inv])
        cand_dup = InvoiceRecord.from_dict(inv.to_dict())
        cand_dup.id = 999
        self.assertEqual(idx.find_duplicate(cand_dup), detect_duplicate_against_pool(cand_dup, [inv]))

        # 4. Step 2 must NOT auto-persist rules prior to Step 3 verification
        rules_before = len(self.service.get_ledger_rules(cid))
        staged_rec = InvoiceRecord.from_dict(inv.to_dict())
        staged_rec.id = -1
        mapped = self.service.map_staged_invoices_with_tally(cid, [staged_rec], reclassify_formats=False)
        self.assertEqual(len(self.service.get_ledger_rules(cid)), rules_before)
        mapped[0].approved_for_export = True
        mapped[0].party_ledger = "Delta Motors Tally"
        mapped[0].sales_ledger = "Sales @ 18%"
        res_commit = self.service.commit_staged_to_database(cid, mapped)
        self.assertEqual(res_commit["saved"], 1)
        self.assertGreater(len(self.service.get_ledger_rules(cid)), rules_before)

        # 5. Offscreen GUI checks: EditableComboBox, Collect Month combo, and Auto-Apply remaining
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        win = MainWindow(db_path=self.db_path)
        self.assertIsInstance(win.ed_party_ledger, EditableComboBox)
        self.assertIsInstance(win.s1_collect_month_edit, EditableComboBox)
        self.assertEqual(win._parse_collect_month_filter("All Months"), "")

        # Verify Auto-Apply remaining propagates checkbox toggles in DB table
        inv2 = InvoiceRecord.from_dict(inv.to_dict())
        inv2.id = None
        inv2.invoice_number = "INV-9002"
        inv2.approved_for_export = True
        self.service.invoices.save_invoice(cid, inv2.to_dict())
        win.current_client_id = cid
        win._load_clients()
        win._refresh_all()
        win._switch_page(3)
        win.auto_apply_remaining_chk.setChecked(True)
        chk0 = win.db_table.item(0, 0)
        chk1 = win.db_table.item(1, 0)
        self.assertIsNotNone(chk0)
        self.assertIsNotNone(chk1)
        chk0.setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(chk1.checkState(), Qt.CheckState.Unchecked)
        win.service.db.close()
        win.close()
        app.processEvents()

    def test_11_bootstrap_auto_installs_missing_libraries(self) -> None:
        import subprocess
        import bootstrap

        # When all runtime modules already exist, no pip subprocess is called
        called_cmds: list[list[str]] = []

        def fake_runner(cmd, **_kwargs):
            called_cmds.append(list(cmd))
            return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

        installed_fast = bootstrap.ensure_required_libraries(runner=fake_runner, notify_on_failure=False)
        self.assertEqual(installed_fast, [])
        self.assertEqual(called_cmds, [])

        # Missing runtime module triggers automatic pip install at initiation
        fake_reqs = (("PyQt6", "PyQt6>=6.6.0"), ("_nonexistent_mod_xyz_99", "openpyxl>=3.1.0"))
        installed_missing = bootstrap.ensure_required_libraries(
            requirements=fake_reqs, runner=fake_runner, notify_on_failure=False
        )
        self.assertEqual(installed_missing, ["openpyxl>=3.1.0"])
        self.assertEqual(len(called_cmds), 2)
        self.assertEqual(called_cmds[0][1:4], ["-m", "pip", "--version"])
        self.assertEqual(called_cmds[1][1:4], ["-m", "pip", "install"])
        self.assertIn("openpyxl>=3.1.0", called_cmds[1])

        # Frozen PyInstaller binary bypasses runtime pip checks completely
        with patch.object(sys, "frozen", True, create=True):
            called_cmds.clear()
            self.assertEqual(
                bootstrap.ensure_required_libraries(requirements=fake_reqs, runner=fake_runner, notify_on_failure=False),
                [],
            )
            self.assertEqual(called_cmds, [])

    def test_12_column_order_defaults_and_persistence(self) -> None:
        from PyQt6.QtWidgets import QApplication
        from main_app import MainWindow

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        win = MainWindow(db_path=self.db_path)

        # Source (4) & Format (5) are placed at the back visually by default; Error/Note (18) right after Status (1)
        hdr = win.collect_table.horizontalHeader()
        self.assertTrue(hdr.sectionsMovable())
        self.assertEqual(hdr.visualIndex(18), 2)
        self.assertEqual(hdr.visualIndex(4), 17)
        self.assertEqual(hdr.visualIndex(5), 18)
        self.assertEqual(hdr.visualIndex(6), 5)

        # User drags a column -> saved to grid_columns.json & restored on next launch
        hdr.moveSection(hdr.visualIndex(6), 1)
        self.assertEqual(hdr.visualIndex(6), 1)
        win.service.db.close()
        win.close()

        win2 = MainWindow(db_path=self.db_path)
        self.assertEqual(win2.collect_table.horizontalHeader().visualIndex(6), 1)
        win2._reset_grid_column_order(win2.collect_table, "collect")
        self.assertEqual(win2.collect_table.horizontalHeader().visualIndex(4), 17)
        win2.service.db.close()
        win2.close()
        app.processEvents()

    def test_13_tally_ledger_reconciliation_heals_missing_tax_and_roundoff(self) -> None:
        from logic import InvoiceRecord, push_xml_to_tally

        cid = self.service.default_client_id
        self.service.clients.update_tally_company(cid, "AKSHA MONEYWORKS4U PRIVATE LIMITED")
        self.service.tally_ledgers.replace_for_client(
            cid,
            [
                {"ledger_name": "Canara Robeco Mutual Fund", "parent_group": "Sundry Debtors"},
                {"ledger_name": "Commission", "parent_group": "Indirect Expenses"},
                {"ledger_name": "Commission Income", "parent_group": "Sales Accounts"},
                {"ledger_name": "CGST 9%", "parent_group": "Duties & Taxes"},
                {"ledger_name": "SGST 9%", "parent_group": "Duties & Taxes"},
                {"ledger_name": "IGST", "parent_group": "Duties & Taxes"},
                {"ledger_name": "ROUNDOFF", "parent_group": "Indirect Expenses"},
            ],
        )
        inv = InvoiceRecord(
            source_file="test.pdf",
            invoice_number="INV-HEAL-1",
            invoice_date="15-11-2026",
            recipient_name="Canara Robeco Mutual Fund",
            recipient_gstin="27AAATC3901G1Z5",
            supplier_gstin="27AAZCA8320M1ZX",
            supplier_state_code="27",
            place_of_supply_code="27",
            supply_type="INTRA",
            taxable_value=1000.0,
            cgst_amount=90.0,
            sgst_amount=90.0,
            invoice_total=1180.40,
            party_ledger="Canara Robeco Mutual Fund",
            sales_ledger="Commission",
            cgst_ledger="Output CGST @ 9%",
            sgst_ledger="Output SGST @ 9%",
            round_off_ledger="Round Off",
            validation_status="VALID",
            approved_for_export=True,
        )
        self.service.invoices.save_invoice(cid, inv.to_dict())

        posted_xml: list[str] = []

        def fake_post(_url, data=None, headers=None, timeout=10):
            txt = data.decode("utf-8") if isinstance(data, bytes) else str(data)
            posted_xml.append(txt)
            resp = MagicMock(status_code=200)
            resp.raise_for_status = MagicMock()
            if "Vouchers" in txt and "ENVELOPE" in txt and "CREATED" not in txt and "REPORTNAME" in txt:
                if "Company" in txt:
                    resp.text = "<ENVELOPE><BODY><DATA><COLLECTION><COMPANY NAME='AKSHA MONEYWORKS4U PRIVATE LIMITED'/></COLLECTION></DATA></BODY></ENVELOPE>"
                else:
                    resp.text = "<RESPONSE><CREATED>1</CREATED><ERRORS>0</ERRORS><EXCEPTIONS>0</EXCEPTIONS></RESPONSE>"
            return resp

        with patch("logic.tally_xml_builder.fetch_live_tally_companies") as mock_live, patch(
            "logic.tally_xml_builder.requests.post", side_effect=fake_post
        ):
            mock_live.return_value = {
                "online": True,
                "open_companies": ["AKSHA MONEYWORKS4U PRIVATE LIMITED"],
                "active_company": "AKSHA MONEYWORKS4U PRIVATE LIMITED",
                "company_details": [{"name": "AKSHA MONEYWORKS4U PRIVATE LIMITED", "is_active": True}],
                "message": "Online",
            }
            # Patch pipeline_service reference too
            with patch("logic.pipeline_service.fetch_live_tally_companies", return_value=mock_live.return_value):
                ok, _summary, cnt = self.service.push_tally_http(cid, verify_live_company=True)
        self.assertTrue(ok)
        self.assertEqual(cnt, 1)
        self.assertIn("Commission Income", posted_xml[0])
        self.assertIn("CGST 9%", posted_xml[0])
        self.assertIn("SGST 9%", posted_xml[0])
        self.assertIn("ROUNDOFF", posted_xml[0])
        self.assertIn("<ISINVOICE>Yes</ISINVOICE>", posted_xml[0])
        self.assertIn("<ISPARTYLEDGER>Yes</ISPARTYLEDGER>", posted_xml[0])
        self.assertIn("<BILLALLOCATIONS.LIST>", posted_xml[0])
        self.assertIn("<RATEDETAILS.LIST>", posted_xml[0])
        self.assertNotIn("Output CGST @ 9%", posted_xml[0])

        # Pre-flight catches genuinely nonexistent ledger cleanly + HTML unescapes &apos;
        bad_inv = InvoiceRecord.from_dict(inv.to_dict())
        bad_inv.id = None
        bad_inv.invoice_number = "INV-MISSING-PARTY"
        bad_inv.party_ledger = "Nonexistent Party Pvt Ltd"
        self.service.invoices.save_invoice(cid, bad_inv.to_dict())
        with patch(
            "logic.pipeline_service.fetch_live_tally_companies",
            return_value={
                "online": True,
                "open_companies": ["AKSHA MONEYWORKS4U PRIVATE LIMITED"],
                "active_company": "AKSHA MONEYWORKS4U PRIVATE LIMITED",
                "company_details": [{"name": "AKSHA MONEYWORKS4U PRIVATE LIMITED", "is_active": True}],
                "message": "Online",
            },
        ):
            ok_miss, msg_miss, _ = self.service.push_tally_http(cid, verify_live_company=True)
        self.assertFalse(ok_miss)
        self.assertIn("Nonexistent Party Pvt Ltd", msg_miss)

        with patch("logic.tally_xml_builder.requests.post") as mock_err:
            r = MagicMock(status_code=200, text="<RESPONSE><LINEERROR>Ledger &apos;X&apos; missing!</LINEERROR><EXCEPTIONS>1</EXCEPTIONS></RESPONSE>")
            r.raise_for_status = MagicMock()
            mock_err.return_value = r
            ok_e, msg_e = push_xml_to_tally("<ENVELOPE/>")
        self.assertFalse(ok_e)
        self.assertIn("Ledger 'X' missing!", msg_e)

    def test_14_single_parser_box_error_display_and_edit_persistence(self) -> None:
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from logic import InvoiceRecord
        from main_app import MainWindow

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        win = MainWindow(db_path=self.db_path)

        # Verify Page 5 uses ONE unified editable table box (no duplicate line items table)
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QPushButton, QSizePolicy
        self.assertFalse(hasattr(win, "parser_items_table"))
        self.assertTrue(hasattr(win, "parser_issue_banner"))
        self.assertEqual(win.layoutDirection(), Qt.LayoutDirection.LeftToRight)
        add_btn = next(b for b in win.findChildren(QPushButton) if b.text() == "+ Add PDFs / Images")
        self.assertEqual(add_btn.sizePolicy().horizontalPolicy(), QSizePolicy.Policy.Fixed)

        bad_inv = InvoiceRecord(
            id=-1,
            source_file="scan_01.pdf",
            extraction_method="IMAGE_PREVIEW_NEEDED",
            invoice_number="",
            invoice_date="",
            invoice_total=0.0,
        )
        validate_invoice(bad_inv, client_state_code="27")
        self.assertEqual(bad_inv.validation_status, "ERROR")
        err_summary = win._error_summary_for_invoice(bad_inv)
        self.assertIn("Scanned/non-text PDF", err_summary)

        win.staged_invoices = [bad_inv]
        win._refresh_all()
        win.selected_invoice = bad_inv
        win._populate_parser_details(bad_inv)
        self.assertIn("Processing Error", win.parser_issue_banner.text())

        # Edit fields in the single unified table & save -> persists across Step 2 re-map & Step 4 DB save
        edits = {
            "invoice_number": "NC/04/2026",
            "invoice_date": "24-11-2026",
            "recipient_name": "Lean Design Consultancy & Services",
            "place_of_supply_code": "27",
            "line_hsn": "998311",
            "line_description": "Consulting Service",
            "line_uqc": "NOS",
            "line_qty": "1",
            "line_rate": "18",
            "taxable_value": "1000.00",
            "cgst_amount": "90.00",
            "sgst_amount": "90.00",
            "igst_amount": "0.00",
            "invoice_total": "1180.00",
        }
        for r_idx in range(win.parser_fields_table.rowCount()):
            key = win.parser_fields_table.item(r_idx, 1).text()
            if key in edits:
                win.parser_fields_table.item(r_idx, 2).setText(edits[key])

        with patch.object(QMessageBox, "information"):
            win._save_parser_details_edits()

        self.assertEqual(win.selected_invoice.invoice_number, "NC/04/2026")
        self.assertAlmostEqual(win.selected_invoice.taxable_value, 1000.00, places=2)
        self.assertEqual(win.selected_invoice.line_items[0].hsn_sac, "998311")
        self.assertAlmostEqual(win.selected_invoice.line_items[0].taxable_value, 1000.00, places=2)

        # Re-running Step 2 with reclassify_formats=True must NOT wipe saved manual edits
        win.staged_invoices = win.service.map_staged_invoices_with_tally(
            win.current_client_id, win.staged_invoices, reclassify_formats=True
        )
        self.assertEqual(win.staged_invoices[0].invoice_number, "NC/04/2026")
        self.assertAlmostEqual(win.staged_invoices[0].taxable_value, 1000.00, places=2)

        # Verify Excel export from table works without f-string/walrus NameError
        from PyQt6.QtWidgets import QFileDialog
        win._switch_page(2)
        xlsx_out = Path(self.tmp_dir.name) / "review_grid_test.xlsx"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(xlsx_out), "Excel Files (*.xlsx)")), patch.object(
            QMessageBox, "information"
        ), patch.object(QMessageBox, "warning") as mock_warn:
            win._export_excel_from_table(win.inv_table, win._staged_by_id, "Staging Verify")
        self.assertFalse(mock_warn.called)
        self.assertTrue(xlsx_out.exists())

        win.service.db.close()
        win.close()
        app.processEvents()

    def test_15_licensing_and_24_key_non_repeat(self) -> None:
        from datetime import date, timedelta
        from license_key_generator import LicenseHistoryStore
        from logic.licensing import (
            NON_REPEAT_WINDOW,
            build_license_key_from_parts,
            generate_unique_license_key,
            validate_license_key,
        )

        hist_db = Path(self.tmp_dir.name) / "lic_gen_history.db"
        store = LicenseHistoryStore(hist_db)

        # Generate 30 sequential keys -> all 30 must be cryptographically valid and strictly unique
        issued = [store.issue_key(plan="STANDARD", validity_days=365, client_name=f"Client {i}") for i in range(30)]
        keys = [r["license_key"] for r in issued]
        self.assertEqual(len(keys), len(set(keys)))
        for k in keys:
            res = validate_license_key(k)
            self.assertTrue(res.valid, f"Expected valid key: {k} ({res.reason})")
            self.assertEqual(res.plan_code, "STANDARD")

        # Tampered signature must fail
        tampered = keys[0][:-1] + ("A" if keys[0][-1] != "A" else "B")
        self.assertFalse(validate_license_key(tampered).valid)

        # Expired key must be rejected
        old_key = build_license_key_from_parts(
            plan="TRIAL", validity_days=30, issue_date=date.today() - timedelta(days=60)
        )
        self.assertEqual(validate_license_key(old_key).status, "EXPIRED")

        # Lifetime key must remain valid
        lt_key = build_license_key_from_parts(plan="LIFETIME", validity_days=0)
        lt_res = validate_license_key(lt_key)
        self.assertTrue(lt_res.valid)
        self.assertEqual(lt_res.expiry_date, "LIFETIME")

        # Forced-collision test against the 24-key window:
        # Construct 24 sequential deterministic keys with fixed nonces, then pass a colliding nonce first.
        fixed_date = date(2026, 12, 16)
        nonces = [(1000 + i).to_bytes(4, "big") for i in range(NON_REPEAT_WINDOW)]
        prev_24 = [
            build_license_key_from_parts(plan="PRO", validity_days=365, issue_date=fixed_date, nonce_bytes=n)
            for n in nonces
        ]
        # Candidate nonces start with repeating nonce #0 and nonce #23 inside prev_24, before fresh nonce
        fresh_nonce = (99999).to_bytes(4, "big")
        next_key = generate_unique_license_key(
            plan="PRO",
            validity_days=365,
            recent_keys=prev_24,
            issue_date=fixed_date,
            candidate_nonces=[nonces[0], nonces[-1], fresh_nonce],
        )
        self.assertNotIn(next_key, prev_24)
        self.assertTrue(validate_license_key(next_key).valid)

    def test_16_login_dialog_and_license_activation_and_generator_gui(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from license_key_generator import LicenseGeneratorWindow, LicenseHistoryStore
        from ui_dialogs import LoginDialog

        app = QApplication.instance() or QApplication([])

        # 1. Generate key via standalone generator GUI / Store
        gen_win = LicenseGeneratorWindow(db_path=Path(self.tmp_dir.name) / "gen_gui.db")
        gen_win.client_name_edit.setText("Aksha Test Firm")
        gen_win.batch_spin.setValue(3)
        gen_win._on_generate()
        generated_key = gen_win.generated_key_edit.text().strip()
        self.assertTrue(generated_key.startswith("GSTR-"))
        self.assertEqual(gen_win.history_table.rowCount(), 3)
        gen_win.close()

        # 2. Startup LoginDialog without license must block login cleanly
        login = LoginDialog(self.service)
        self.assertFalse(login.windowIcon().isNull())
        login.username_edit.setText("admin")
        login.password_edit.setText("admin123")
        login._on_sign_in()
        self.assertIsNone(login.authenticated_user)
        self.assertFalse(login.auth_error_lbl.isHidden())
        self.assertIn("License Key", login.auth_error_lbl.text())

        # 3. Bad license key rejected cleanly
        login.license_key_edit.setText("GSTR-AAAAAA-AAAAAA-AAAAAA-AAAAAA")
        self.assertFalse(login._activate_entered_key())

        # 4. Valid generated key activates and permits sign-in with default admin/admin123
        login.license_key_edit.setText(generated_key)
        login.licensed_to_edit.setText("Aksha Test Firm")
        with patch.object(login, "accept") as mock_accept:
            login._on_sign_in()
            self.assertTrue(mock_accept.called)
        self.assertIsNotNone(login.authenticated_user)
        self.assertEqual(login.authenticated_user["username"], "admin")
        self.assertIsNotNone(login.active_license)
        self.assertTrue(login.active_license.valid)

        # 5. Password change & custom user creation work cleanly
        self.service.change_user_password("admin", "admin123", "Str0ngPass!")
        self.assertFalse(self.service.is_using_default_admin_password())
        with self.assertRaises(ValueError):
            self.service.authenticate_user("admin", "admin123")
        self.assertEqual(self.service.authenticate_user("admin", "Str0ngPass!")["username"], "admin")

        new_u = self.service.register_user("ca_staff", "staffpass", "Staff Member", "STAFF")
        self.assertEqual(self.service.authenticate_user(new_u["username"], "staffpass")["role"], "STAFF")

        login.close()
        app.processEvents()

    def test_17_state_code_with_name_display_and_parsing(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from config import extract_state_code, format_state_code_name
        from ui_dialogs import ClientDialog
        from main_app import MainWindow

        self.assertEqual(format_state_code_name("27"), "27 - Maharashtra")
        self.assertEqual(extract_state_code("27 - Maharashtra"), "27")
        self.assertEqual(extract_state_code("Karnataka"), "29")

        app = QApplication.instance() or QApplication([])
        client = self.service.get_client(self.service.default_client_id)
        dlg = ClientDialog(self.service, None, client)
        self.assertIn(" - ", dlg.state_edit.text())
        dlg.gstin_edit.setText("29AABCD4412K1Z0")
        self.assertEqual(dlg.state_edit.text(), "29 - Karnataka")
        self.assertEqual(dlg.get_values()["state_code"], "29")
        dlg.close()

        win = MainWindow(db_path=self.db_path)
        self.assertIn("27 - Maharashtra", win.client_combo.itemText(0))
        staged = win.service.collect_invoices_staged(
            win.current_client_id, [self.inv_01, self.inv_02], backend="OFFLINE_HEURISTIC"
        )
        win.staged_invoices = staged
        win._refresh_all()
        win._switch_page(2)
        pos_cells = [win.inv_table.item(r, 10).text() for r in range(win.inv_table.rowCount())]
        self.assertTrue(any("27 - Maharashtra" in p for p in pos_cells))
        win._populate_inspector_from_invoice(staged[0])
        self.assertIn(" - ", win.ed_pos.text())
        win.service.db.close()
        win.close()
        app.processEvents()

    def test_18_flexible_parser_arbitrary_pdf_layouts(self) -> None:
        from logic.pdf_extractor import extract_invoices_from_pdf

        sup_g = "27AABCU9603R1Z" + compute_gstin_check_char("27AABCU9603R1Z")
        rec_mh = "27AAACB2894G1Z" + compute_gstin_check_char("27AAACB2894G1Z")
        rec_ka = "29AABCD4412K1Z" + compute_gstin_check_char("29AABCD4412K1Z")

        # Layout A: Borderless Particulars/Qty/Rate/Amount table + Sub Total + Central/State Tax + ISO date
        txt_a = (
            f"Billed By: CloudOps Studio LLP\n"
            f"GSTIN: {sup_g}\n"
            f"Doc No: ZOH/26/884\n"
            f"Date of Issue: 2026-12-18\n"
            f"Billed To: Bharat Heavy Components Ltd\n"
            f"GSTIN: {rec_mh}\n"
            f"Delivery State: 27 - Maharashtra\n\n"
            f"Particulars  |  HSN  |  Qty  |  Unit Price  |  Amount\n"
            f"Cloud Architecture Advisory  |  998314  |  2  |  15000.00  |  30000.00\n"
            f"DevOps Retainer  |  998315  |  1  |  20000.00  |  20000.00\n\n"
            f"Sub Total: 50,000.00\n"
            f"Central Tax @ 9%: 4,500.00\n"
            f"State Tax @ 9%: 4,500.00\n"
            f"Net Payable: 59,000.00\n"
        )
        p_a = extract_invoice_from_text(txt_a, "custom_saas.pdf")
        self.assertEqual(p_a["invoice_number"], "ZOH/26/884")
        self.assertEqual(p_a["invoice_date"], "18-12-2026")
        self.assertEqual(p_a["supplier_gstin"], sup_g)
        self.assertEqual(p_a["recipient_gstin"], rec_mh)
        self.assertEqual(p_a["place_of_supply_code"], "27")
        self.assertAlmostEqual(p_a["taxable_value"], 50000.0, places=2)
        self.assertAlmostEqual(p_a["cgst_amount"], 4500.0, places=2)
        self.assertAlmostEqual(p_a["sgst_amount"], 4500.0, places=2)
        self.assertAlmostEqual(p_a["invoice_total"], 59000.0, places=2)
        self.assertEqual(len(p_a["line_items"]), 2)

        # Layout B: Buyer block BEFORE Supplier block + IGST synthesized from total + Abbr date
        txt_b = (
            f"Buyer Name: Deccan Logistics Pvt Ltd\n"
            f"Buyer GSTIN: {rec_ka}\n"
            f"Bill No: BL-992   Bill Date: 18 Dec 2026\n"
            f"Supply State: Karnataka\n"
            f"Taxable Amt: 50000.00\n"
            f"Amount Payable: 59000.00\n"
            f"Seller: Apex Precision Engineering Pvt Ltd\n"
            f"Seller GSTIN: {sup_g}\n"
        )
        p_b = extract_invoice_from_text(txt_b, "buyer_first.pdf")
        self.assertEqual(p_b["supplier_gstin"], sup_g)
        self.assertEqual(p_b["recipient_gstin"], rec_ka)
        self.assertEqual(p_b["invoice_number"], "BL-992")
        self.assertEqual(p_b["invoice_date"], "18-12-2026")
        self.assertEqual(p_b["place_of_supply_code"], "29")
        self.assertAlmostEqual(p_b["igst_amount"], 9000.0, places=2)
        self.assertAlmostEqual(p_b["cgst_amount"], 0.0, places=2)

        # Layout C: Real PyMuPDF PDF with drawn geometric table WITHOUT a Total row inside grid
        import pymupdf
        pdf_c = Path(self.tmp_dir.name) / "drawn_grid_no_total_row.pdf"
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text(
            (40, 50),
            f"TAX INVOICE\nSold By: Apex Precision\nGSTIN: {sup_g}\nVoucher No: VCH-401\nDated: 18.12.2026\n"
            f"Buyer: Deccan Corp\nGSTIN: {rec_ka}\nPlace of Supply: 29 - Karnataka\n",
            fontsize=10,
        )
        # Draw a bordered 4-col table (no Total row inside the table itself)
        xs = [40, 260, 340, 420, 520]
        ys = [190, 215, 240]
        for y in ys:
            page.draw_line((xs[0], y), (xs[-1], y))
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]))
        hdrs = ["Particulars", "SAC", "Qty", "Amount"]
        vals = ["IT Audit Service", "998221", "1", "25000.00"]
        for idx, h in enumerate(hdrs):
            page.insert_text((xs[idx] + 6, 206), h, fontsize=9)
            page.insert_text((xs[idx] + 6, 231), vals[idx], fontsize=9)
        page.insert_text((320, 275), "IGST @ 18%: 4500.00\nGrand Total: 29500.00", fontsize=10)
        doc.save(str(pdf_c))
        doc.close()

        recs = extract_invoices_from_pdf(pdf_c, backend="OFFLINE_HEURISTIC")
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual(r.invoice_number, "VCH-401")
        self.assertEqual(r.invoice_date, "18-12-2026")
        self.assertAlmostEqual(r.taxable_value, 25000.0, places=2)
        self.assertAlmostEqual(r.igst_amount, 4500.0, places=2)
        self.assertAlmostEqual(r.invoice_total, 29500.0, places=2)

    def test_19_software_name_custom_branding(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication, QMessageBox
        from main_app import MainWindow
        from ui_dialogs import LoginDialog

        app = QApplication.instance() or QApplication([])
        win = MainWindow(db_path=self.db_path)
        self.assertEqual(win.windowTitle(), "GSTR-1 & TallyPrime Pipeline")

        win.brand_name_edit.setText("Aksha TaxPro Enterprise")
        win.brand_tagline_edit.setText("Aksha Practice Edition")
        with patch.object(QMessageBox, "information"):
            win._save_software_branding()

        self.assertEqual(win.windowTitle(), "Aksha TaxPro Enterprise")
        self.assertEqual(win.brand_lbl.text(), "Aksha TaxPro Enterprise")
        self.assertEqual(win.service.get_software_branding()["name"], "Aksha TaxPro Enterprise")

        login = LoginDialog(win.service)
        self.assertIn("Aksha TaxPro Enterprise", login.windowTitle())
        login.close()

        win._reset_software_branding()
        self.assertEqual(win.windowTitle(), "GSTR-1 & TallyPrime Pipeline")
        win.service.db.close()
        win.close()
        app.processEvents()

    def test_20_ui_inspector_layout_and_no_tally_xml_buttons(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication, QPushButton
        from main_app import MainWindow

        app = QApplication.instance() or QApplication([])
        win = MainWindow(db_path=self.db_path)
        try:
            win.resize(1280, 760)
            win.show()
            win._switch_page(2)
            app.processEvents()
            app.processEvents()

            btn_texts = {b.text() for b in win.findChildren(QPushButton)}
            self.assertNotIn("Tally XML", btn_texts)
            self.assertNotIn("Tally XML File", btn_texts)
            self.assertIn("Push Live to Tally", btn_texts)
            self.assertIn("GSTR-1 JSON", btn_texts)

            for btn in (win.save_reval_btn, win.insp_fill_btn, win.delete_inv_btn, win.open_parser_btn):
                self.assertGreaterEqual(btn.width(), btn.sizeHint().width())
            self.assertGreaterEqual(win.items_table.width(), 240)
            self.assertGreaterEqual(win.ed_inv_no.x(), 0)
        finally:
            win.service.db.close()
            win.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
