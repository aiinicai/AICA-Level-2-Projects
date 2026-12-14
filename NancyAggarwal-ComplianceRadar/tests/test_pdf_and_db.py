"""Tests for SQLite repository, PDF/Excel/JSON export, and PyQt6 MainWindow smoke test."""

import os
from pathlib import Path

from app.db.repository import ComplianceRepository, FirmSettings
from app.engine import evaluate_assessment, load_rules_for_fy
from app.models import (
    ClientAssessmentInput,
    EntityProfile,
    ExistingRegistrations,
    Financials,
    PaymentsTransactions,
    People,
)
from app.pdf import export_excel_report, export_json_report, generate_pdf_report


def _sample_client() -> ClientAssessmentInput:
    return ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Test Corp Pvt Ltd",
            pan="AABCT1234F",
            constitution="Private Ltd",
            states_of_operation=["Maharashtra"],
            nature_of_business=["Manufacturing", "Services"],
        ),
        financials=Financials(
            turnover_current_fy=75_000_000,
            turnover_previous_fy=55_000_000,
            aggregate_turnover_gst=75_000_000,
            paid_up_capital=10_000_000,
            investment_plant_machinery=20_000_000,
            msme_overdue_amount=150_000,
        ),
        people=People(total_employees=22, employees_upto_15000=10, employees_15001_to_21000=6),
        payments=PaymentsTransactions(contractor_annual=250_000, interstate_supplies=True),
        registrations=ExistingRegistrations(PAN=True, MCA_ROC=True),
    )


def test_sqlite_save_load_delete_and_settings(tmp_path: Path):
    repo = ComplianceRepository(tmp_path / "test.db")
    client = _sample_client()
    rules, _ = load_rules_for_fy("2025-26")
    summary = evaluate_assessment(rules, client)

    row_id = repo.save_assessment(client, summary, doc_progress={"GSTIN": ["Company PAN, COI, MOA & AOA"]})
    assert row_id > 0

    listed = repo.list_assessments()
    assert len(listed) == 1
    assert listed[0].client_name == "Test Corp Pvt Ltd"

    loaded = repo.load_assessment(row_id)
    assert loaded is not None
    c2, s2, prog = loaded
    assert c2.entity.pan == "AABCT1234F"
    assert s2.counts == summary.counts
    assert "GSTIN" in prog

    repo.save_firm_settings(FirmSettings(firm_name="Verma & Co.", membership_no="FRN 12345N"))
    assert repo.get_firm_settings().firm_name == "Verma & Co."

    repo.delete_assessment(row_id)
    assert repo.list_assessments() == []


def test_pdf_excel_json_exports(tmp_path: Path):
    client = _sample_client()
    rules, _ = load_rules_for_fy("2025-26")
    summary = evaluate_assessment(rules, client)
    firm = FirmSettings(firm_name="Verma & Co.", membership_no="FRN 12345N")

    pdf_path = tmp_path / "report.pdf"
    generate_pdf_report(pdf_path, client, summary, firm, doc_progress={"GSTIN": ["Company PAN, COI, MOA & AOA"]})
    assert pdf_path.exists()
    assert pdf_path.read_bytes()[:4] == b"%PDF"
    assert pdf_path.stat().st_size > 10_000

    xlsx_path = tmp_path / "report.xlsx"
    export_excel_report(xlsx_path, client, summary)
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 2_000

    json_path = tmp_path / "report.json"
    export_json_report(json_path, client, summary)
    assert json_path.exists() and "Test Corp Pvt Ltd" in json_path.read_text(encoding="utf-8")


def test_gui_offscreen_smoke():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.input_view.load_sample_data()
    assert win._run_check() is True
    assert win._last_summary is not None
    assert win._last_summary.counts["Mandatory"] > 0
    win.close()
