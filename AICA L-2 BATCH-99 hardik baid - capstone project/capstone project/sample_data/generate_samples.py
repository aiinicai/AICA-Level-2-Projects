"""Generate sample Trial Balance Excel files for 5 non-corporate entity types (Section 27)."""
from pathlib import Path
import openpyxl
from app.io.tb_template import TEMPLATE_COLUMNS


SAMPLES: dict[str, list[tuple[str, str, str, float, float, float, float, str]]] = {
    "Proprietorship_Sample_TB.xlsx": [
        ("1001", "Proprietor Capital Account", "Owners' Capital Account", 0, 1500000, 0, 1200000, "Non-MSME"),
        ("1002", "Term Loan - SBI", "Long-term Borrowings", 0, 500000, 0, 600000, "Non-MSME"),
        ("1003", "Sundry Creditors - MSME", "Trade Payables - MSME", 0, 180000, 0, 150000, "MSME"),
        ("1004", "Sundry Creditors - Others", "Trade Payables - Others", 0, 220000, 0, 200000, "Non-MSME"),
        ("1005", "GST Payable", "Other Current Liabilities", 0, 45000, 0, 30000, "Non-MSME"),
        ("2001", "Plant and Machinery", "Property, Plant and Equipment", 1200000, 0, 1200000, 0, "Non-MSME"),
        ("2002", "Office Equipment", "Property, Plant and Equipment", 150000, 0, 150000, 0, "Non-MSME"),
        ("2003", "Sundry Debtors", "Trade Receivables", 650000, 0, 520000, 0, "Non-MSME"),
        ("2004", "HDFC Bank Current Account", "Cash and Bank Balances", 380000, 0, 250000, 0, "Non-MSME"),
        ("2005", "Cash in Hand", "Cash and Bank Balances", 45000, 0, 35000, 0, "Non-MSME"),
        ("3001", "Sale of Products", "Sale of Products", 0, 4200000, 0, 3800000, "Non-MSME"),
        ("3002", "Interest on FD", "Interest Income", 0, 25000, 0, 20000, "Non-MSME"),
        ("4001", "Purchases of Stock-in-Trade", "Purchases of Stock-in-Trade", 2800000, 0, 2500000, 0, "Non-MSME"),
        ("4002", "Salaries and Wages", "Employee Benefits Expense", 620000, 0, 560000, 0, "Non-MSME"),
        ("4003", "Interest on Term Loan", "Finance Costs", 55000, 0, 65000, 0, "Non-MSME"),
        ("4004", "Depreciation Expense", "Depreciation and Amortisation", 180000, 0, 190000, 0, "Non-MSME"),
        ("4005", "Rent and Electricity", "Other Expenses", 420000, 0, 380000, 0, "Non-MSME"),
        ("4006", "Audit Fee", "Other Expenses", 25000, 0, 25000, 0, "Non-MSME"),
        ("4007", "Current Tax", "Current Tax", 145000, 0, 125000, 0, "Non-MSME"),
    ],
    "Partnership_Firm_Sample_TB.xlsx": [
        ("1001", "Partner A Capital Account", "Partners' Capital Account", 0, 1000000, 0, 1000000, "Non-MSME"),
        ("1002", "Partner B Capital Account", "Partners' Capital Account", 0, 1000000, 0, 1000000, "Non-MSME"),
        ("1003", "General Reserve", "Other Reserves", 0, 350000, 0, 250000, "Non-MSME"),
        ("1004", "Cash Credit - Axis Bank", "Short-term Borrowings", 0, 400000, 0, 350000, "Non-MSME"),
        ("1005", "Trade Payables - Others", "Trade Payables - Others", 0, 300000, 0, 280000, "Non-MSME"),
        ("2001", "Buildings", "Property, Plant and Equipment", 1800000, 0, 1800000, 0, "Non-MSME"),
        ("2002", "Trade Receivables", "Trade Receivables", 750000, 0, 680000, 0, "Non-MSME"),
        ("2003", "Axis Bank Current Account", "Cash and Bank Balances", 920000, 0, 870000, 0, "Non-MSME"),
        ("3001", "Sale of Services", "Sale of Services", 0, 3600000, 0, 3200000, "Non-MSME"),
        ("4001", "Salaries and Wages", "Employee Benefits Expense", 1200000, 0, 1050000, 0, "Non-MSME"),
        ("4002", "Partners' Remuneration", "Partners' Remuneration", 1200000, 0, 1000000, 0, "Non-MSME"),
        ("4003", "Interest on CC", "Finance Costs", 48000, 0, 42000, 0, "Non-MSME"),
        ("4004", "Legal and Professional Charges", "Other Expenses", 482000, 0, 438000, 0, "Non-MSME"),
        ("4005", "Current Tax", "Current Tax", 250000, 0, 200000, 0, "Non-MSME"),
        ("4006", "Provision for Tax", "Short-term Provisions", 0, 250000, 0, 200000, "Non-MSME"),
        ("4007", "Advance Tax", "Short-term Loans and Advances", 250000, 0, 200000, 0, "Non-MSME"),
    ],
    "HUF_Sample_TB.xlsx": [
        ("1001", "HUF Karta Capital Account", "Owners' Capital Account", 0, 800000, 0, 800000, "Non-MSME"),
        ("2001", "Non-current Investments", "Non-current Investments", 600000, 0, 600000, 0, "Non-MSME"),
        ("2002", "SBI Bank Account", "Cash and Bank Balances", 280000, 0, 250000, 0, "Non-MSME"),
        ("3001", "Dividend Income", "Dividend Income", 0, 120000, 0, 95000, "Non-MSME"),
        ("4001", "Other Expenses", "Other Expenses", 40000, 0, 45000, 0, "Non-MSME"),
    ],
    "AOP_Sample_TB.xlsx": [
        ("1001", "Members Capital Fund", "Owners' Capital Account", 0, 500000, 0, 500000, "Non-MSME"),
        ("2001", "Bank Balance", "Cash and Bank Balances", 560000, 0, 520000, 0, "Non-MSME"),
        ("3001", "Service Revenue", "Sale of Services", 0, 240000, 0, 200000, "Non-MSME"),
        ("4001", "Office Expenses", "Other Expenses", 180000, 0, 180000, 0, "Non-MSME"),
    ],
    "Trust_Sample_TB.xlsx": [
        ("1001", "Trust Corpus Fund", "Owners' Capital Account", 0, 2000000, 0, 2000000, "Non-MSME"),
        ("2001", "Buildings", "Property, Plant and Equipment", 1500000, 0, 1500000, 0, "Non-MSME"),
        ("2002", "Trust Bank Account", "Cash and Bank Balances", 650000, 0, 580000, 0, "Non-MSME"),
        ("3001", "Grants and Donations Received", "Other Operating Revenue", 0, 900000, 0, 800000, "Non-MSME"),
        ("4001", "Staff Salaries", "Employee Benefits Expense", 450000, 0, 400000, 0, "Non-MSME"),
        ("4002", "Program Expenses", "Other Expenses", 300000, 0, 320000, 0, "Non-MSME"),
    ],
}


def generate_all_samples(out_dir: Path | None = None) -> list[Path]:
    out_dir = Path(out_dir or Path(__file__).parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    for fname, rows in SAMPLES.items():
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Trial_Balance"
        ws.append(TEMPLATE_COLUMNS)
        for _code, name, grp, cydr, cycr, pydr, pycr, _msme in rows:
            cy_signed = float(cydr) - float(cycr)
            py_signed = float(pydr) - float(pycr)
            ws.append([name, cy_signed, grp, "", "", "", py_signed, grp, "", "", ""])
        p = out_dir / fname
        wb.save(str(p))
        created.append(p)
    return created


if __name__ == "__main__":
    for p in generate_all_samples():
        print("Generated:", p)
