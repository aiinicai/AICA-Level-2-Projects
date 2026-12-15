"""Excel working paper and Word management note."""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal

import pandas as pd
from docx import Document
from docx.shared import Pt

from . import rules
from .engine import FLAG_TEXT, Analysis, results_frame
from .note import Section, inr

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe(value: object) -> object:
    """Stop text from a register being read as a spreadsheet formula (CSV/Excel injection)."""
    if isinstance(value, str) and value.startswith(_FORMULA_START) and not value.startswith("- "):
        return "'" + value
    return value


def _sanitise(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for column in out.columns:
        if not pd.api.types.is_numeric_dtype(out[column]):
            out[column] = out[column].map(_safe)
    return out


def summary_frame(summary: dict[str, object]) -> pd.DataFrame:
    labels = {
        "wage_month": "Wage month", "employees": "Employees reviewed", "contributing": "Employees contributing",
        "add_back_count": "Employees with 50% add-back", "add_back_total": "Total add-back to wages",
        "newly_covered": "Newly covered (Rs 15,001 - 25,000)", "eps_enrolment": "EPS enrolment required",
        "compliance_gap": "Not enrolled within old ceiling", "excluded": "Excluded above ceiling",
        "age_58": "Aged 58+ (no EPS)", "epf_wages": "EPF wages", "employee_share": "Employee share 12%",
        "eps": "EPS 8.33%", "employer_epf": "Employer EPF", "edli": "EDLI 0.5%",
        "admin_payable": "Admin charges (min Rs 500)", "total_remittance": "Total remittance",
        "employer_cost_old": "Employer cost - pre-Code basis", "employer_cost_new": "Employer cost - this month",
        "employer_cost_change": "Employer cost change", "gratuity_old": "Gratuity - old basis",
        "gratuity_new": "Gratuity - Code wages", "gratuity_increase": "Gratuity increase",
        "gratuity_increase_vested": "Gratuity increase - vested", "gratuity_capped": "Employees at Rs 20 lakh cap",
        "valuation_date": "Gratuity valuation date", "rounding": "Rounding",
    }
    rows = []
    for key, label in labels.items():
        value = summary.get(key)
        rows.append({"Item": label, "Value": float(value) if isinstance(value, Decimal) else value})
    if summary.get("split_month"):
        rows.append({"Item": "Periods", "Value": " | ".join(summary["period_labels"])})
    return pd.DataFrame(rows)


def ecr_prep_frame(analysis: Analysis) -> pd.DataFrame:
    rows = []
    for r in analysis.results:
        if not r.new.contributing:
            continue
        rows.append({
            "UAN": r.record.identifiers.get("UAN", ""),
            "Member_Name": r.record.name,
            "Gross_Wages": float(r.wage.total_remuneration),
            "EPF_Wages": float(r.new.epf_wage),
            "EPS_Wages": float(r.new.eps_wage),
            "EDLI_Wages": float(r.new.edli_wage),
            "EPF_Contribution_EE": float(r.new.employee_share),
            "EPS_Contribution": float(r.new.eps),
            "EPF_EPS_Diff_ER": float(r.new.employer_epf),
        })
    return pd.DataFrame(rows)


def excel_bytes(analysis: Analysis, note: list[Section] | None = None) -> bytes:
    buffer = io.BytesIO()
    sheets = {
        "Summary": summary_frame(analysis.summary),
        "Employees": results_frame(analysis),
        "ECR_Prep_NOT_UPLOAD": ecr_prep_frame(analysis),
        "Flags_Explained": pd.DataFrame([{"Flag": k, "Meaning": v} for k, v in FLAG_TEXT.items()]),
        "Component_Treatment": pd.DataFrame(
            [{"Pay_Component": k, "Treatment": v} for k, v in analysis.settings.component_map.items()]
        ),
        "Rules_and_Sources": pd.DataFrame(
            [{"Rule": topic, "Source": source} for topic, source in rules.SOURCES]
            + [{"Rule": f"PF wage ceiling from {p.start:%d-%m-%Y}", "Source": f"Rs {p.ceiling:,.0f} - {p.source}"}
               for p in rules.PF_WAGE_CEILINGS]
        ),
    }
    if note:
        sheets["Management_Note"] = pd.DataFrame(
            [{"Section": heading, "Text": line} for heading, lines in note for line in lines]
        )
    with pd.ExcelWriter(
        buffer, engine="xlsxwriter",
        engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}},
    ) as writer:
        book = writer.book
        header = book.add_format({"bold": True, "bg_color": "#1F3A5F", "font_color": "#FFFFFF", "text_wrap": True})
        money = book.add_format({"num_format": "#,##0.00"})
        for name, frame in sheets.items():
            frame = _sanitise(frame)
            frame.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes(1, 0)
            for col, column in enumerate(frame.columns):
                sheet.write(0, col, column, header)
                width = min(60, max(12, len(str(column)) + 2,
                                    *(len(str(v)) + 2 for v in frame[column].head(200))))
                is_number = pd.api.types.is_float_dtype(frame[column])
                sheet.set_column(col, col, width, money if is_number else None)
        cover = book.add_worksheet("Read_Me")
        cover.write(0, 0, "PF Wage Ceiling and Labour Code Wage Checker - working paper", header)
        cover.write(1, 0, f"Generated {datetime.now():%d-%m-%Y %H:%M}. Review aid only - not a legal opinion.")
        cover.write(2, 0, "ECR_Prep_NOT_UPLOAD is a preparation sheet, not an EPFO upload file.")
        cover.set_column(0, 0, 100)
    return buffer.getvalue()


def docx_bytes(sections: list[Section], summary: dict[str, object], drafted_by: str) -> bytes:
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    document.add_heading("PF wage ceiling and Labour Codes - note to management", level=1)
    document.add_paragraph(f"Wage month: {summary['wage_month']}   |   Prepared: {datetime.now():%d-%m-%Y}   |   {drafted_by}")

    table = document.add_table(rows=1, cols=2)
    table.style = "Light Grid Accent 1"
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Key figure", "Amount / count"
    for label, key in (
        ("Employees reviewed", "employees"), ("Newly covered from 17-9-2026", "newly_covered"),
        ("Employees with 50% add-back", "add_back_count"), ("Employer cost change (month)", "employer_cost_change"),
        ("Gratuity increase (estimate)", "gratuity_increase"),
    ):
        value = summary[key]
        row = table.add_row().cells
        row[0].text, row[1].text = label, inr(value) if isinstance(value, Decimal) else str(value)

    for heading, lines in sections:
        document.add_heading(heading, level=2)
        for line in lines:
            if line.startswith("- "):
                document.add_paragraph(line[2:], style="List Bullet")
            else:
                document.add_paragraph(line)
    document.add_paragraph(
        "This note is a review aid based on the salary register provided. It is not a legal opinion; "
        "confirm positions with the applicable notifications before acting."
    ).runs[0].italic = True
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


TEMPLATE_COLUMNS = [
    ("Emp_ID", "Required. Unique employee code.", "E001"),
    ("Employee_Name", "Required.", "Sample Employee"),
    ("Department", "Optional.", "Accounts"),
    ("Date_of_Joining", "Required. DD-MM-YYYY.", "01-04-2020"),
    ("Date_of_Birth", "Optional, needed for the age-58 EPS rule. DD-MM-YYYY.", "15-08-1990"),
    ("Employment_Type", "Permanent or Fixed-Term (blank column = Permanent).", "Permanent"),
    ("PF_Member", "Required. Y or N, as at the start of the month.", "Y"),
    ("EPS_Member", "Y or N (blank column = same as PF_Member).", "Y"),
    ("Higher_Wage_Contribution", "Optional. Y if PF is paid on wages above the ceiling.", "N"),
    ("Basic", "Required. Monthly amount earned.", 12000),
    ("DA", "Pay component (wages).", 0),
    ("Special_Allowance", "Pay component (wages in full).", 3000),
    ("HRA", "Pay component (excluded item, counts in the 50% test).", 4800),
    ("Conveyance", "Pay component (excluded item).", 1600),
    ("LTA", "Pay component (excluded item).", 0),
    ("Overtime", "Pay component (excluded item).", 0),
    ("Commission", "Pay component (excluded item).", 0),
    ("Statutory_Bonus", "Pay component (excluded item).", 0),
    ("Paid_Days_P1", "Optional, Sep 2026 only: paid days 1-16 Sep.", ""),
    ("Paid_Days_P2", "Optional, Sep 2026 only: paid days 17-30 Sep.", ""),
    ("Remarks", "Optional. Masked before any AI use.", ""),
]


def template_bytes() -> bytes:
    """A blank salary-register template with one example row and a how-to sheet."""
    buffer = io.BytesIO()
    register = pd.DataFrame([{name: example for name, _, example in TEMPLATE_COLUMNS}])
    guide = pd.DataFrame([{"Column": name, "What to enter": note} for name, note, _ in TEMPLATE_COLUMNS]
                         + [{"Column": "Any other column",
                             "What to enter": "Treated as a pay component; set its treatment in the Pay components tab. "
                                              "Gross, Net Pay, PF/ESI/PT/TDS deductions and day counts are left out automatically."}])
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        register.to_excel(writer, sheet_name="Salary_Register", index=False)
        guide.to_excel(writer, sheet_name="How_to_fill", index=False)
        writer.sheets["Salary_Register"].set_column(0, len(TEMPLATE_COLUMNS), 16)
        writer.sheets["How_to_fill"].set_column(0, 0, 26)
        writer.sheets["How_to_fill"].set_column(1, 1, 90)
    return buffer.getvalue()
