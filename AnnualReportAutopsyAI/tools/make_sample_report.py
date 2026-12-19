"""Create a FICTIONAL annual report PDF containing known red flags, for trying the text analysis."""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

PAGES = [
    ["SAMPLE FICTIONAL INDUSTRIES LIMITED - NOT A REAL COMPANY",
     "Annual Report 2025-26 (invented for software testing)", "CIN: L99999MH2000PLC999999"],
    ["Management Discussion and Analysis", "Risks and concerns: raw material prices and customer",
     "concentration. Receivable collection slowed during the year."],
    ["Independent Auditor's Report", "Qualified Opinion", "Except for the possible effects of the matter described below,",
     "the statements give a true and fair view.", "Basis for Qualified Opinion",
     "We could not obtain confirmations for trade receivables of Rs 410 crore."],
    ["Material Uncertainty Related to Going Concern", "Current liabilities exceed current assets.",
     "Emphasis of Matter", "We draw attention to a pending tax demand.",
     "Key Audit Matters", "Revenue recognition and recoverability of receivables."],
    ["Notes to the financial statements", "Contingent liabilities: disputed tax demands Rs 275 crore.",
     "Related party transactions: loans to promoter group entities Rs 190 crore.",
     "Litigations are pending before the High Court. Promoter shares pledged: 62%.",
     "Whistle blower policy: two complaints were received."],
]


def build(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    for lines in PAGES:
        y = 790
        for line in lines:
            c.drawString(60, y, line)
            y -= 22
        c.showPage()
    c.save()
    return path


if __name__ == "__main__":
    print(build(Path(__file__).resolve().parent.parent / "sample_data" / "FICTIONAL_sample_annual_report.pdf"))
