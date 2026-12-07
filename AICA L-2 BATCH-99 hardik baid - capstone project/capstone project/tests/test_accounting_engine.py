"""Comprehensive pytest suite for Genius Financial Statement Preparation Utility."""
from decimal import Decimal
from pathlib import Path
import openpyxl

from app.db.database import DatabaseManager
from app.db.repository import Repository
from app.engine.mapping_engine import auto_map_trial_balance, suggest_classification
from app.engine.inventory_engine import compute_inventory_summary
from app.engine.depreciation_engine import calculate_asset_depreciation, compute_note11_schedule
from app.engine.fs_engine import FinancialStatementEngine
from app.engine.as_applicability_engine import assess_msme_status
from app.engine.cashflow_engine import compute_cash_flow
from app.engine.validation_engine import ValidationEngine
from app.io.tb_template import generate_tb_template
from app.io.tb_importer import read_tb_file, auto_detect_columns, parse_and_validate_tb
from app.io.pdf_exporter import export_financial_statements_pdf
from app.io.excel_exporter import export_financial_statements_excel
from app.io.backup_manager import BackupManager
from app.utils.decimal_utils import ZERO, format_indian_number, to_decimal
from sample_data.generate_samples import generate_all_samples


def test_decimal_and_indian_formatting():
    assert to_decimal("1,23,456.78") == Decimal("123456.78")
    assert to_decimal("(5,000.50)") == Decimal("-5000.50")
    assert format_indian_number(Decimal("1234567.89")) == "12,34,567.89"
    assert format_indian_number(Decimal("-50000"), negative_parens=True) == "(50,000.00)"
    assert format_indian_number(Decimal("1500000"), unit="Lakhs") == "15.00"


def test_tb_template_and_sample_import(tmp_path: Path):
    tpl = generate_tb_template(tmp_path / "template.xlsx")
    assert tpl.exists()

    samples = generate_all_samples(tmp_path / "samples")
    assert len(samples) == 5

    for sp in samples:
        df = read_tb_file(sp)
        col_map = auto_detect_columns(list(df.columns))
        res = parse_and_validate_tb(df, col_map)
        assert res["errors"] == [], f"Errors in {sp.name}: {res['errors']}"
        assert res["cy_diff"] == ZERO
        assert res["py_diff"] == ZERO


def test_tb_importer_catches_unbalanced_and_duplicates(tmp_path: Path):
    import pandas as pd
    df = pd.DataFrame([
        {"Ledger Code": "C1", "Ledger Name": "Cash", "CY Debit": "1000", "CY Credit": "0"},
        {"Ledger Code": "C1", "Ledger Name": "Capital", "CY Debit": "0", "CY Credit": "900"},
    ])
    col_map = auto_detect_columns(list(df.columns))
    res = parse_and_validate_tb(df, col_map)
    assert any("Duplicate ledger code" in e for e in res["errors"])
    assert any("does not tally" in e for e in res["errors"])


def test_ambiguous_ledger_never_silently_classified():
    cls, status = suggest_classification("Suspense Account")
    assert cls == "Unmapped"
    assert status == "Unmapped"

    cls2, status2 = suggest_classification("HDFC Bank Current Account")
    assert cls2 == "Cash and Bank Balances"
    assert status2 == "Auto-Mapped"


def test_inventory_calculations():
    items = [
        {"category": "Raw Material", "opening_value": "100000", "purchases_value": "500000", "closing_value": "150000", "prev_closing_value": "100000"},
        {"category": "Packing Material", "opening_value": "20000", "purchases_value": "30000", "closing_value": "10000", "prev_closing_value": "20000"},
        {"category": "Finished Goods", "opening_value": "80000", "closing_value": "120000", "prev_closing_value": "80000"},
    ]
    res = compute_inventory_summary(items)
    # RM consumed = 100k + 500k - 150k = 450k; PM consumed = 20k + 30k - 10k = 40k => 490k
    assert res["total_material_consumed_cy"] == Decimal("490000")
    # Changes in FG = 80k - 120k = -40k
    assert res["total_changes_cy"] == Decimal("-40000")
    # Closing stock = 150k + 10k + 120k = 280k
    assert res["total_closing_cy"] == Decimal("280000")


def test_fixed_asset_depreciation_slm_and_wdv():
    wdv_asset = {
        "asset_code": "FA-1",
        "asset_class": "Plant and Equipment",
        "asset_nature": "Tangible",
        "opening_gross_block": "1000000",
        "additions": "200000",
        "disposals": "0",
        "dep_method": "WDV",
        "dep_rate": "15",
        "opening_acc_dep": "200000",
    }
    calc = calculate_asset_depreciation(wdv_asset)
    # WDV base = 12,00,000 - 2,00,000 = 10,00,000; 15% = 1,50,000
    assert calc["current_year_dep"] == Decimal("150000.00")
    assert calc["closing_net_block"] == Decimal("850000.00")


def test_msme_applicability_criteria():
    msme = assess_msme_status(False, False, "2000000000", "400000000", False)
    assert msme["is_msme"] is True
    large = assess_msme_status(False, False, "2600000000", "100000000", False)
    assert large["is_msme"] is False


def test_end_to_end_pipeline_db_fs_validation_exports_backup(tmp_path: Path):
    db_path = tmp_path / "Database" / "genius_fs.db"
    db = DatabaseManager(db_path)
    repo = Repository(db)

    cid = repo.create_client("M/s Alpha Partnership", "Partnership Firm – Registered", clients_root=tmp_path / "Clients")
    fy_id = repo.create_financial_year(cid, "2025-26", clients_root=tmp_path / "Clients")

    repo.replace_owners_partners(fy_id, [
        {"serial_no": 1, "name": "Partner A", "psr_percent": "60.00", "capital_opening": "1000000", "remuneration": "600000"},
        {"serial_no": 2, "name": "Partner B", "psr_percent": "40.00", "capital_opening": "1000000", "remuneration": "600000"},
    ])

    samples = generate_all_samples(tmp_path / "samples")
    part_tb = [p for p in samples if "Partnership" in p.name][0]
    df = read_tb_file(part_tb)
    parsed = parse_and_validate_tb(df, auto_detect_columns(list(df.columns)))
    repo.replace_trial_balance(fy_id, parsed["rows"], source_file=part_tb.name)

    tb_saved = repo.get_trial_balance(fy_id)
    mappings = auto_map_trial_balance(tb_saved)
    repo.save_ledger_mappings(fy_id, mappings)

    # Post balanced year-end adjustment
    repo.create_adjustment(
        fy_id, "ADJ-001", "2026-03-31", "Outstanding Expenses", "Current Year", "Audit fee payable", "", "Approved",
        [
            {"ledger_name": "Audit Fee", "classification": "Other Expenses", "debit_amount": "50000", "credit_amount": "0"},
            {"ledger_name": "Audit Fee Payable", "classification": "Other Current Liabilities", "debit_amount": "0", "credit_amount": "50000"},
        ],
    )

    fs_engine = FinancialStatementEngine(
        entity_info=repo.get_entity_info(fy_id),
        owners_partners=repo.get_owners_partners(fy_id),
        tb_lines=repo.get_trial_balance(fy_id),
        mappings=repo.get_ledger_mappings(fy_id),
        adjustments=repo.list_adjustments(fy_id),
        inventory_items=repo.get_inventory_items(fy_id),
        fixed_assets=repo.get_fixed_assets(fy_id),
        accounting_policies=repo.get_accounting_policies(fy_id),
        disclosures=repo.get_disclosures(fy_id),
        as_app=repo.get_as_applicability(fy_id),
    )
    fs = fs_engine.generate()
    assert fs["balance_sheet"]["difference"]["cy"] == ZERO
    assert fs["balance_sheet"]["difference"]["py"] == ZERO

    cf = compute_cash_flow(fs, repo.get_cash_flow_inputs(fy_id))
    val = ValidationEngine(
        repo.get_entity_info(fy_id), repo.get_owners_partners(fy_id),
        repo.get_trial_balance(fy_id), repo.get_ledger_mappings(fy_id),
        repo.list_adjustments(fy_id), repo.get_fixed_assets(fy_id), fs,
    ).run_all_checks()
    assert all(i["status"] != "Error" for i in val)

    # PDF Export
    pdf_path = export_financial_statements_pdf(
        tmp_path / "out.pdf", repo.get_entity_info(fy_id), repo.get_fy(fy_id),
        fs, repo.get_owners_partners(fy_id), cash_flow=cf,
    )
    assert pdf_path.exists() and pdf_path.stat().st_size > 2000

    # Formula-driven Excel Export
    xl_path = export_financial_statements_excel(
        tmp_path / "out.xlsx", repo.get_entity_info(fy_id), repo.get_fy(fy_id),
        fs, val, cash_flow=cf,
    )
    assert xl_path.exists()
    wb = openpyxl.load_workbook(xl_path, data_only=False)
    assert "Balance Sheet" in wb.sheetnames
    assert "Statement of P&L" in wb.sheetnames
    n11_sheet_txt = " ".join(str(c.value or "") for row in wb[f"Note {fs['note_map']['11']}"].iter_rows() for c in row)
    assert "Net Block (Current Year)" in n11_sheet_txt and "Net Block (Previous Year)" in n11_sheet_txt
    # Verify live Excel formulas exist
    bs_formulas = [c.value for row in wb["Balance Sheet"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert len(bs_formulas) >= 5

    # Backup & Restore
    bm = BackupManager(db, tmp_path)
    bkp = bm.create_full_backup(tmp_path / "Backups")
    assert bkp.exists()
    bm.restore_full_backup(bkp)
    assert len(repo.list_clients()) == 1


def test_delete_export_grouping_renumber_notes_cf_order_and_signatures(tmp_path: Path):
    from app.io.tb_template import export_tb_for_grouping
    db = DatabaseManager(tmp_path / "db2.db")
    repo = Repository(db)
    cid = repo.create_client("Renumber Demo", "Proprietorship", pan="ABCDE1234F", clients_root=tmp_path / "Clients")
    fy_id = repo.create_financial_year(cid, "2025-26", clients_root=tmp_path / "Clients")
    repo.save_fy_auditor(fy_id, {
        "ca_name": "CA Test", "designation": "Partner", "membership_no": "123456",
        "firm_name": "Test & Co.", "frn": "001122N", "place_of_signing": "Jaipur", "date_of_signing": "2026-09-30",
    })

    # Minimal balanced TB so many notes (5, 6, 7, 8, 9, 10, 12..16, etc.) are blank
    rows = [
        {"ledger_code": "1", "ledger_name": "Proprietor Capital Account", "imported_group": "Owners' Capital Account", "cy_debit": "0", "cy_credit": "500000"},
        {"ledger_code": "2", "ledger_name": "HDFC Bank Current Account", "imported_group": "Cash and Bank Balances", "cy_debit": "600000", "cy_credit": "0"},
        {"ledger_code": "3", "ledger_name": "Sale of Products", "imported_group": "Sale of Products", "cy_debit": "0", "cy_credit": "200000"},
        {"ledger_code": "4", "ledger_name": "Rent Expense", "imported_group": "Other Expenses", "cy_debit": "100000", "cy_credit": "0"},
    ]
    repo.replace_trial_balance(fy_id, rows, source_file="manual.xlsx")
    tb = repo.get_trial_balance(fy_id)
    repo.save_ledger_mappings(fy_id, auto_map_trial_balance(tb))

    # 1. Export TB for grouping and re-import
    grp_xlsx = export_tb_for_grouping(tmp_path / "for_grouping.xlsx", repo.get_trial_balance(fy_id), repo.get_ledger_mappings(fy_id))
    assert grp_xlsx.exists()
    df = read_tb_file(grp_xlsx)
    parsed = parse_and_validate_tb(df, auto_detect_columns(list(df.columns)))
    assert parsed["errors"] == []

    # 2. Delete existing TB and re-import
    deleted = repo.delete_trial_balance(fy_id)
    assert deleted == 4
    assert repo.get_trial_balance(fy_id) == []
    repo.replace_trial_balance(fy_id, parsed["rows"], source_file="for_grouping.xlsx")
    repo.save_ledger_mappings(fy_id, auto_map_trial_balance(repo.get_trial_balance(fy_id)))

    # 3. Verify blank notes are suppressed & succeeding notes renumbered sequentially
    fs = FinancialStatementEngine(
        entity_info=repo.get_entity_info(fy_id),
        owners_partners=repo.get_owners_partners(fy_id),
        tb_lines=repo.get_trial_balance(fy_id),
        mappings=repo.get_ledger_mappings(fy_id),
        adjustments=[],
        inventory_items=[],
        fixed_assets=[],
        accounting_policies=repo.get_accounting_policies(fy_id),
        disclosures=[],
    ).generate()

    active = fs["active_notes"]
    new_nums = [n[0] for n in active]
    assert new_nums == [str(i) for i in range(1, len(active) + 1)]
    # Note 17 (Cash) & Note 19 (Revenue) & Note 26 (Other Expenses) must be renumbered < 10
    assert int(fs["note_map"]["17"]) < 10
    assert int(fs["note_map"]["19"]) < 10

    # 4. Verify Excel: Cash Flow immediately after Statement of P&L, blank note sheets omitted, signatures present
    cf = compute_cash_flow(fs, {"is_applicable": 1, "exemption_availed": 0, "opening_cash_py": "150000.00"})
    cf_rows = {r["label"]: r for r in cf["rows"]}
    comp_end = cf_rows["Cash and Cash Equivalents at End of Year (Computed)"]
    bs_cash = cf_rows[f"Cash and Bank Balances per Balance Sheet (Note {fs['note_map']['17']})"]
    assert comp_end["cy"] == bs_cash["cy"]
    assert comp_end["py"] == bs_cash["py"]
    xl_path = export_financial_statements_excel(
        tmp_path / "renum.xlsx", repo.get_entity_info(fy_id), repo.get_fy(fy_id),
        fs, [], cash_flow=cf, owners_partners=repo.get_owners_partners(fy_id), auditor=repo.get_fy_auditor(fy_id),
    )
    wb = openpyxl.load_workbook(xl_path, data_only=False)
    assert wb.sheetnames.index("Cash Flow Statement") == wb.sheetnames.index("Statement of P&L") + 1
    assert "Notes to BS 7 to 10" not in wb.sheetnames  # All notes 7..10 were blank
    assert wb.sheetnames[-1] == "Annexures"  # Separate Annexures at the last
    assert fs["notes"]["26"]["rows"][0]["label"] == "Rent"  # ICAI Illustrative Format particulars without prefix
    bs_text = " ".join(str(c.value or "") for row in wb["Balance Sheet"].iter_rows() for c in row)
    assert "Jaipur" in bs_text and "Test & Co." in bs_text

    # 5. Verify PDF exports cleanly with CF after P&L and no blank notes
    pdf_path = export_financial_statements_pdf(
        tmp_path / "renum.pdf", repo.get_entity_info(fy_id), repo.get_fy(fy_id),
        fs, repo.get_owners_partners(fy_id), auditor=repo.get_fy_auditor(fy_id), cash_flow=cf,
    )
    assert pdf_path.exists() and pdf_path.stat().st_size > 2000


def test_pdf_single_page_bs_pl_cf_and_formatting_fixes(tmp_path: Path):
    import fitz
    db = DatabaseManager(tmp_path / "pdf_fix.db")
    repo = Repository(db)
    cid = repo.create_client("HR METALS", "Partnership Firm – Unregistered", pan="AHBFH1234E", clients_root=tmp_path / "Clients")
    fid = repo.create_financial_year(cid, "2025-26", clients_root=tmp_path / "Clients")
    repo.replace_owners_partners(fid, [
        {"serial_no": 1, "name": "PC", "designation": "Partner", "psr_percent": "50", "capital_opening": "8193332.12"},
        {"serial_no": 2, "name": "DC", "designation": "Partner", "psr_percent": "50", "capital_opening": "7211562.06"},
    ])
    repo.save_fy_auditor(fid, {
        "ca_name": "Rohit Mehra", "designation": "Chartered Accountant", "membership_no": "668811",
        "firm_name": "ABC & Associates", "frn": "0128956W", "place_of_signing": "Surat", "date_of_signing": "25/08/2026",
    })
    rows = [
        {"ledger_name": "PC Cap", "imported_group": "Partners' Capital Account", "cy_debit": "0", "cy_credit": "8193332.12"},
        {"ledger_name": "DC Cap", "imported_group": "Partners' Capital Account", "cy_debit": "0", "cy_credit": "7211562.06"},
        {"ledger_name": "BOB Loan", "imported_group": "Long-term Borrowings", "cy_debit": "0", "cy_credit": "37770456.00"},
        {"ledger_name": "Creditors", "imported_group": "Trade Payables - Others", "cy_debit": "0", "cy_credit": "1400669.00"},
        {"ledger_name": "TDS Payable", "imported_group": "Other Current Liabilities", "cy_debit": "0", "cy_credit": "201825.00"},
        {"ledger_name": "Buildings", "imported_group": "Property, Plant and Equipment", "cy_debit": "13427584.00", "cy_credit": "0"},
        {"ledger_name": "ICICI FD", "imported_group": "Non-current Investments", "cy_debit": "942226.00", "cy_credit": "0"},
        {"ledger_name": "Debtors", "imported_group": "Trade Receivables", "cy_debit": "27263.00", "cy_credit": "0"},
        {"ledger_name": "Cash", "imported_group": "Cash and Bank Balances", "cy_debit": "199831.92", "cy_credit": "0"},
        {"ledger_name": "Deposits", "imported_group": "Short-term Loans and Advances", "cy_debit": "5558222.40", "cy_credit": "0"},
        {"ledger_name": "Other CA", "imported_group": "Other Current Assets", "cy_debit": "34999202.64", "cy_credit": "0"},
        {"ledger_name": "Interest Income", "imported_group": "Interest Income", "cy_debit": "0", "cy_credit": "1019110.00"},
        {"ledger_name": "Loan Charges", "imported_group": "Finance Costs", "cy_debit": "234960.00", "cy_credit": "0"},
        {"ledger_name": "Insurance", "imported_group": "Other Expenses", "cy_debit": "407664.22", "cy_credit": "0"},
    ]
    repo.replace_trial_balance(fid, rows, "tally")
    repo.save_ledger_mappings(fid, auto_map_trial_balance(repo.get_trial_balance(fid)))
    repo.replace_fixed_assets(fid, [{"asset_code": "B1", "description": "Buildings", "asset_class": "Buildings", "asset_nature": "Tangible", "opening_gross_block": "10981102.00", "dep_method": "WDV", "dep_rate": "0"}])
    repo.save_cwip_schedule(fid, {"opening_cy": "0", "additions_cy": "276001.00", "capitalized_cy": "0", "closing_cy": "276001.00"})

    ent_info = repo.get_entity_info(fid)
    ent_info["principal_activity"] = "Metal Trading"
    ent_info["address"] = "Surat, Gujarat"
    ent_info["note1_narrative"] = "HR METALS is engaged in trading of ferrous and non-ferrous metals."
    repo.save_note3_py_figures(fid, {
        "opening": "14431838.18",
        "capital_introduced": "0.00",
        "remuneration": "0.00",
        "interest": "0.00",
        "withdrawals": "0.00",
        "share_of_profit": "973056.00",
        "closing": "15404894.18",
    })

    fs = FinancialStatementEngine(
        ent_info, repo.get_owners_partners(fid), repo.get_trial_balance(fid),
        repo.get_ledger_mappings(fid), [], [], repo.get_fixed_assets(fid),
        repo.get_accounting_policies(fid), [], cwip_schedule=repo.get_cwip_schedule(fid),
        note3_py=repo.get_note3_py_figures(fid),
    ).generate()
    cf = compute_cash_flow(fs, {"is_applicable": 1, "exemption_availed": 0, "opening_cash_py": "150000.00"})
    cf_rows = {r["label"]: r for r in cf["rows"]}
    comp_end = cf_rows["Cash and Cash Equivalents at End of Year (Computed)"]
    bs_cash = cf_rows[f"Cash and Bank Balances per Balance Sheet (Note {fs['note_map']['17']})"]
    assert comp_end["cy"] == bs_cash["cy"]
    assert comp_end["py"] == bs_cash["py"]
    pdf = export_financial_statements_pdf(
        tmp_path / "hr.pdf", ent_info, repo.get_fy(fid),
        fs, repo.get_owners_partners(fid), auditor=repo.get_fy_auditor(fid), cash_flow=cf,
    )
    doc = fitz.open(pdf)
    p1, p2, p3, p4 = doc[0].get_text(), doc[1].get_text(), doc[2].get_text(), doc[3].get_text()
    assert "BALANCE SHEET" in p1 and "For HR METALS" in p1
    assert "31-03-2026" in p1 and "25-08-2026" in p1
    assert "STATEMENT OF PROFIT AND LOSS" in p2 and "For HR METALS" in p2
    assert "CASH FLOW STATEMENT" in p3 and "For HR METALS" in p3
    assert "NOTES TO ACCOUNTS" in p4
    assert "NOTE 3" not in p4
    n3_pages = [pg.get_text() for pg in doc if "NOTE 3" in pg.get_text()]
    assert len(n3_pages) == 1
    assert "NOTE 1" not in n3_pages[0] and "NOTE 4" not in n3_pages[0]
    assert "1,54,04,894.18" in n3_pages[0]  # Both Opening and Previous Year (PY) Closing Balance
    assert "1,44,31,838.18" in n3_pages[0] and "9,73,056.00" in n3_pages[0]  # Editable Note 3 PY figures in PDF
    all_txt = "".join(pg.get_text() for pg in doc)
    assert "Generated by Genius" not in all_txt
    assert "Source" not in all_txt
    assert "Sub-total (" in all_txt  # Note header-wise grouping with sub-totals in PDF Annexures
    norm_txt = " ".join(all_txt.split())
    assert "Net Block (Current Year)" in norm_txt and "Net Block (Previous Year)" in norm_txt
    assert "Deferred Tax Liabilities" not in p1
    assert "Authorised Signatory" not in all_txt

    # Verify matching Excel export rules (zero-row removal, 1-page fit, signature spacing, Note 1, separate Note 3 sheet)
    xl = export_financial_statements_excel(
        tmp_path / "hr.xlsx", ent_info, repo.get_fy(fid),
        fs, [], cash_flow=cf, owners_partners=repo.get_owners_partners(fid), auditor=repo.get_fy_auditor(fid),
    )
    wb = openpyxl.load_workbook(xl, data_only=False)
    assert "Notes 1 & 2" in wb.sheetnames and "Note 3" in wb.sheetnames
    n1_text = " ".join(str(c.value or "") for row in wb["Notes 1 & 2"].iter_rows() for c in row)
    n3_text = " ".join(str(c.value or "") for row in wb["Note 3"].iter_rows() for c in row)
    assert "PC" in n3_text and "DC" in n3_text and "PC" not in n1_text
    assert "15404894.18" in n3_text or "=D8+E8+F8+G8-H8+I8" in n3_text  # Previous Year (PY) Closing Balance in Note 3 Excel sheet
    assert "14431838.18" in n3_text and "973056" in n3_text  # Editable Note 3 PY figures in Excel
    # Verify Notes 1 & 2 has no FY amount columns and note sheets are named by actual note numbers
    n1_headers = [str(wb["Notes 1 & 2"].cell(row=4, column=c).value or "") for c in range(1, 5)]
    assert "FY 2025-26" not in " ".join(n1_headers)
    n11_sheet_txt = " ".join(str(c.value or "") for row in wb[f"Note {fs['note_map']['11']}"].iter_rows() for c in row)
    assert "Net Block (Current Year)" in n11_sheet_txt and "Net Block (Previous Year)" in n11_sheet_txt
    # Verify Balance Sheet note numbers appear in non-decreasing sequential order
    bs_notes_seq = [
        int(str(wb["Balance Sheet"].cell(row=r_i, column=2).value).split("(")[0])
        for r_i in range(5, wb["Balance Sheet"].max_row + 1)
        if wb["Balance Sheet"].cell(row=r_i, column=2).value not in (None, "")
    ]
    assert bs_notes_seq == sorted(bs_notes_seq)
    # Verify Cash Flow references renumbered Cash Note (not hardcoded Note 17)
    cf_text = " ".join(str(c.value or "") for row in wb["Cash Flow Statement"].iter_rows() for c in row)
    assert f"(Note {fs['note_map']['17']})" in cf_text
    # Verify cross-sheet formula links: Annexures -> Notes -> BS & P&L -> Cash Flow
    bs_formula_strs = [str(c.value) for row in wb["Balance Sheet"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert any("'Note 3'!" in f for f in bs_formula_strs)
    assert any("'Notes 4 to 6'!" in f for f in bs_formula_strs)
    pl_formula_strs = [str(c.value) for row in wb["Statement of P&L"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert any("Notes " in f for f in pl_formula_strs)
    cf_formula_strs = [str(c.value) for row in wb["Cash Flow Statement"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert any("'Statement of P&L'!" in f for f in cf_formula_strs)
    assert any("'Balance Sheet'!" in f for f in cf_formula_strs)
    anx_links = [
        str(c.value)
        for s in wb.sheetnames if s.startswith("Note") and s not in ("Notes 1 & 2", "Note 3")
        for row in wb[s].iter_rows() for c in row
        if isinstance(c.value, str) and "'Annexures'!" in c.value
    ]
    assert len(anx_links) >= 3
    anx_text = " ".join(str(c.value or "") for row in wb["Annexures"].iter_rows() for c in row)
    assert "Sub-total (" in anx_text
    assert "Metal Trading" in n1_text
    assert "Surat, Gujarat" in n1_text
    assert "HR METALS is engaged in trading of ferrous and non-ferrous metals." in n1_text
    for sname in ("Balance Sheet", "Statement of P&L", "Cash Flow Statement"):
        ws = wb[sname]
        assert ws.sheet_properties.pageSetUpPr.fitToPage is True
        assert ws.page_setup.fitToWidth == 1 and ws.page_setup.fitToHeight == 1
    bs_vals = [str(c.value or "") for row in wb["Balance Sheet"].iter_rows() for c in row]
    bs_joined = " ".join(bs_vals)
    assert "Deferred Tax Liabilities" not in bs_joined
    assert "For HR METALS" in bs_joined
    assert "31-03-2026" in bs_joined and "25-08-2026" in bs_joined
    assert "(Assessee)" not in bs_joined
    assert "Authorised Signatory" not in bs_joined
    # Verify 5 blank rows between "For HR METALS" and partner names in right box
    ws_bs = wb["Balance Sheet"]
    for_row = next(c.row for row in ws_bs.iter_rows() for c in row if c.value == "For HR METALS")
    assert ws_bs.cell(row=for_row + 6, column=3).value in ("PC", "DC")
    # Verify 4 blank rows between "Chartered Accountants (FRN: ...)" and "Rohit Mehra" in left box
    ca_frn_row = next(c.row for row in ws_bs.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("Chartered Accountants"))
    assert ws_bs.cell(row=ca_frn_row + 5, column=1).value == "Rohit Mehra"


def test_single_ledger_crud_updates_fs(tmp_path: Path):
    db = DatabaseManager(tmp_path / "crud.db")
    repo = Repository(db)
    cid = repo.create_client("CRUD Traders", "Proprietorship", clients_root=tmp_path / "Clients")
    fid = repo.create_financial_year(cid, "2025-26", clients_root=tmp_path / "Clients")

    # 1. Add Ledger
    tb_id = repo.add_trial_balance_ledger(fid, {
        "ledger_name": "Domestic Sales",
        "cy_credit": "100000.00",
        "final_classification": "Sale of Products",
        "note_grouping_cy": "Sale of products",
    })
    assert tb_id > 0
    fs1 = FinancialStatementEngine(
        repo.get_entity_info(fid), repo.get_owners_partners(fid), repo.get_trial_balance(fid),
        repo.get_ledger_mappings(fid), [], [], [], [], [],
    ).generate()
    assert fs1["profit_and_loss"]["net_profit_cy"] == Decimal("100000.00")

    # 2. Edit Ledger Name, Amount, and Grouping
    repo.update_trial_balance_ledger(tb_id, fid, {
        "ledger_name": "Consultancy Income",
        "cy_credit": "250000.00",
        "final_classification": "Sale of Services",
        "note_grouping_cy": "Sale of services",
    })
    mappings = repo.get_ledger_mappings(fid)
    assert len(mappings) == 1
    assert mappings[0]["ledger_name"] == "Consultancy Income"
    assert mappings[0]["final_classification"] == "Sale of Services"
    fs2 = FinancialStatementEngine(
        repo.get_entity_info(fid), repo.get_owners_partners(fid), repo.get_trial_balance(fid),
        mappings, [], [], [], [], [],
    ).generate()
    assert fs2["profit_and_loss"]["net_profit_cy"] == Decimal("250000.00")

    # 3. Delete Ledger
    repo.delete_trial_balance_ledger(tb_id, fid)
    assert repo.get_trial_balance(fid) == []
    assert repo.get_ledger_mappings(fid) == []
    fs3 = FinancialStatementEngine(
        repo.get_entity_info(fid), repo.get_owners_partners(fid), repo.get_trial_balance(fid),
        repo.get_ledger_mappings(fid), [], [], [], [], [],
    ).generate()
    assert fs3["profit_and_loss"]["net_profit_cy"] == Decimal("0.00")


def test_as_disclosures_selection_and_exports(tmp_path: Path):
    import fitz
    db = DatabaseManager(tmp_path / "as_disc.db")
    repo = Repository(db)
    cid = repo.create_client("AS Demo Firm", "Partnership Firm – Unregistered", clients_root=tmp_path / "Clients")
    fid = repo.create_financial_year(cid, "2025-26", clients_root=tmp_path / "Clients")

    all_as = repo.get_as_disclosures(fid)
    assert len(all_as) == 27
    assert all_as[0]["as_code"] == "AS 1" and all_as[-1]["as_code"] == "AS 29"

    # Only AS 18 is both selected AND filled; AS 2 is selected but blank; AS 10 is filled but unselected
    for row in all_as:
        if row["as_code"] == "AS 18":
            row["is_selected"] = 1
            row["disclosure_text_cy"] = "Remuneration paid to Partner PC"
            row["disclosure_text_py"] = "Remuneration paid in PY"
            row["cy_amount"] = "500000.00"
            row["py_amount"] = "300000.00"
        elif row["as_code"] == "AS 2":
            row["is_selected"] = 1
        elif row["as_code"] == "AS 10":
            row["is_selected"] = 0
            row["disclosure_text_cy"] = "Should not be disclosed"

    repo.save_as_disclosures(fid, all_as)
    active = repo.get_active_as_disclosures(fid)
    assert [a["as_code"] for a in active] == ["AS 18"]

    repo.replace_trial_balance(fid, [
        {"ledger_name": "Capital", "imported_group": "Partners' Capital Account", "cy_debit": "0", "cy_credit": "100000"},
        {"ledger_name": "Cash", "imported_group": "Cash and Bank Balances", "cy_debit": "100000", "cy_credit": "0"},
    ], "manual")
    repo.save_ledger_mappings(fid, auto_map_trial_balance(repo.get_trial_balance(fid)))

    fs = FinancialStatementEngine(
        repo.get_entity_info(fid), repo.get_owners_partners(fid), repo.get_trial_balance(fid),
        repo.get_ledger_mappings(fid), [], [], [], [], [],
        as_disclosures=active,
    ).generate()
    assert [a["as_code"] for a in fs["as_disclosures"]] == ["AS 18"]

    pdf = export_financial_statements_pdf(
        tmp_path / "as_demo.pdf", repo.get_entity_info(fid), repo.get_fy(fid),
        fs, repo.get_owners_partners(fid),
    )
    doc = fitz.open(pdf)
    full_pdf = "\n".join(pg.get_text() for pg in doc)
    assert "ACCOUNTING STANDARDS DISCLOSURES (AS 1 TO AS 29)" in full_pdf
    assert "Remuneration paid to Partner PC" in full_pdf
    assert "Remuneration paid in PY" in full_pdf
    assert "Should not be disclosed" not in full_pdf
    assert full_pdf.index("NOTES TO ACCOUNTS") < full_pdf.index("ACCOUNTING STANDARDS DISCLOSURES") < full_pdf.index("ANNEXURES TO FINANCIAL STATEMENTS")

    xl = export_financial_statements_excel(
        tmp_path / "as_demo.xlsx", repo.get_entity_info(fid), repo.get_fy(fid),
        fs, [], owners_partners=repo.get_owners_partners(fid),
    )
    wb = openpyxl.load_workbook(xl, data_only=False)
    assert "AS Disclosures" in wb.sheetnames
    assert wb.sheetnames.index("Notes 1 & 2") < wb.sheetnames.index("AS Disclosures") < wb.sheetnames.index("Annexures")
    as_text = " ".join(str(c.value or "") for row in wb["AS Disclosures"].iter_rows() for c in row)
    assert "AS 18" in as_text and "Remuneration paid to Partner PC" in as_text and "Remuneration paid in PY" in as_text
    assert "Should not be disclosed" not in as_text


if __name__ == "__main__":
    import tempfile
    test_decimal_and_indian_formatting()
    with tempfile.TemporaryDirectory() as td1:
        test_tb_template_and_sample_import(Path(td1))
    with tempfile.TemporaryDirectory() as td2:
        test_tb_importer_catches_unbalanced_and_duplicates(Path(td2))
    test_ambiguous_ledger_never_silently_classified()
    test_inventory_calculations()
    test_fixed_asset_depreciation_slm_and_wdv()
    test_msme_applicability_criteria()
    with tempfile.TemporaryDirectory() as td3:
        test_end_to_end_pipeline_db_fs_validation_exports_backup(Path(td3))
    print("ALL 8 TESTS PASSED!")
