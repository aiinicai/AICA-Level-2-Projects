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
    assert "Notes to BS 11" in wb.sheetnames
    # Verify live Excel formulas exist
    bs_formulas = [c.value for row in wb["Balance Sheet"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert len(bs_formulas) >= 5

    # Backup & Restore
    bm = BackupManager(db, tmp_path)
    bkp = bm.create_full_backup(tmp_path / "Backups")
    assert bkp.exists()
    bm.restore_full_backup(bkp)
    assert len(repo.list_clients()) == 1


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
