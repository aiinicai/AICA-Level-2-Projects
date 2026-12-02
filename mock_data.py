"""
Dummy Tally vouchers used to test the sync without a live Tally.

All names and amounts are fictitious. Amounts are in OMR (3 decimals). Supplier invoices
carry 5% input VAT, so the payable (credit to the supplier) is the gross amount.

Each test case is labelled (CASE) so the verification report can show what it proves.
Sign convention follows Tally's XML export: a credit line has a positive AMOUNT and
ISDEEMEDPOSITIVE=No; a debit line has a negative AMOUNT and ISDEEMEDPOSITIVE=Yes.
"""

VAT = 0.05


def _gross(net, vat=True):
    return round(net * (1 + VAT), 3) if vat else round(net, 3)


def purchase(company, date, vno, party, expense_ledger, net, credit="30 Days", vat=True,
             narration="", cancelled=False, case=""):
    gross = _gross(net, vat)
    entries = [
        {"ledger": party, "debit": False, "amount": gross,
         "bills": [{"name": vno, "type": "New Ref", "amount": gross, "credit": credit}]},
        {"ledger": expense_ledger, "debit": True, "amount": -round(net, 3), "bills": []},
    ]
    if vat:
        entries.append({"ledger": "Input VAT 5%", "debit": True, "amount": -round(gross - net, 3), "bills": []})
    return {"company": company, "date": date, "vtype": "Purchase", "vno": vno, "party": party,
            "narration": narration, "cancelled": cancelled, "entries": entries, "case": case}


def journal_payable(company, date, vno, party, expense_ledger, amount, credit="", narration="", case=""):
    amount = round(amount, 3)
    return {"company": company, "date": date, "vtype": "Journal", "vno": vno, "party": "",
            "narration": narration, "cancelled": False, "case": case,
            "entries": [
                {"ledger": party, "debit": False, "amount": amount,
                 "bills": [{"name": vno, "type": "New Ref", "amount": amount, "credit": credit}]},
                {"ledger": expense_ledger, "debit": True, "amount": -amount, "bills": []},
            ]}


def payment(company, date, vno, party, against_ref, amount, case=""):
    amount = round(amount, 3)
    return {"company": company, "date": date, "vtype": "Payment", "vno": vno, "party": party,
            "narration": f"Payment against {against_ref}", "cancelled": False, "case": case,
            "entries": [
                {"ledger": party, "debit": True, "amount": -amount,
                 "bills": [{"name": against_ref, "type": "Agst Ref", "amount": -amount, "credit": ""}]},
                {"ledger": "Bank Muscat - Current A/c", "debit": False, "amount": amount, "bills": []},
            ]}


A, B, C = "Unit A SAOC", "Unit B SAOC", "Unit C SAOC"

VOUCHERS = [
    # ---------------- Unit A ----------------
    purchase(A, "20261103", "PUR/A/0412", "Vendor 087", "Trade Purchases", 4200.000,
             narration="Monthly supply - Nov", case="Trade invoice, 30 days from Tally; vendor also in AM's manual forecast -> double-count flag"),
    purchase(A, "20261110", "PUR/A/0413", "Vendor 201", "Trade Purchases", 12500.000, credit="45 Days",
             narration="Equipment consumables", case="Credit period 45 days taken from Tally bill allocation"),
    purchase(A, "20261110", "PUR/A/0414", "Vendor 201", "Trade Purchases", 12500.000, credit="45 Days",
             narration="Equipment consumables (re-keyed)", case="Same party/amount/date, different voucher no -> possible duplicate"),
    purchase(A, "20260920", "PUR/A/0398", "Vendor 202", "Trade Purchases", 3000.000,
             narration="Sept delivery", case="Overdue invoice (due 20-Oct) -> pulled into current month, flagged overdue"),
    purchase(A, "20261001", "PUR/A/0405", "Vendor 203", "Trade Purchases", 5000.000,
             narration="Oct supply", case="Fully settled by payment voucher -> Status Settled, excluded from cashflow"),
    payment(A, "20261118", "PAY/A/0210", "Vendor 203", "PUR/A/0405", 5250.000),
    purchase(A, "20261015", "PUR/A/0407", "Vendor 204", "Trade Purchases", 8000.000,
             narration="Oct supply", case="Part-paid: outstanding 5,400.000 stays open"),
    payment(A, "20261120", "PAY/A/0211", "Vendor 204", "PUR/A/0407", 3000.000),
    purchase(A, "20261130", "PUR/A/0421", "Vendor 205", "Trade Purchases", 20000.000, credit="60 Days",
             narration="Annual maintenance contract", case="60-day terms -> due Jan-27 column (next year)"),
    journal_payable(A, "20261115", "JV/A/0091", "Freelancer 023", "Freelancer Fees", 1850.000,
                    narration="Design work - Nov", case="Freelancer journal, no credit period -> 30-day default"),
    journal_payable(A, "20261120", "JV/A/0092", "Freelancer 301 - Photographer", "Freelancer Fees", 640.500,
                    narration="Event photography", case="Freelancer, 3-decimal OMR amount"),
    purchase(A, "20261124", "PUR/A/0419", "Gulf Office Supplies LLC", "Admin Expenses", 380.000,
             narration="Printer toner and paper", case="Admin cost classified by expense ledger"),
    journal_payable(A, "20261127", "JV/A/0093", "Al Noor Contracting", "Sundry Adjustments", 2000.000,
                    narration="Adjustment", case="Rules cannot classify -> defaulted to Trade Payables + review flag"),
    purchase(A, "20261128", "PUR/A/0415", "Vendor 206", "Trade Purchases", 900.000,
             narration="Cancelled in Tally", cancelled=True, case="Cancelled voucher -> ignored"),

    # ---------------- Unit B ----------------
    purchase(B, "20261105", "PUR/B/0150", "Vendor 001", "Trade Purchases", 2000.000,
             narration="Nov supply", case="Trade invoice"),
    journal_payable(B, "20261112", "JV/B/0044", "Freelancer 002", "Freelancer Fees", 900.000,
                    narration="Part-time coaching", case="Freelancer"),
    purchase(B, "20261118", "PUR/B/0153", "Vendor 310", "Office Expenses", 260.000,
             narration="Office pantry", case="Admin cost (keyword 'office expense')"),
    purchase(B, "20261129", "PUR/B/0160", "Vendor 311", "Trade Purchases", 7000.000, credit="400 Days",
             narration="Long-term supply contract", case="Due date beyond Dec-27 -> outside model horizon, High exception"),

    # ---------------- Unit C ----------------
    purchase(C, "20261108", "PUR/C/0221", "Vendor 030", "Trade Purchases", 6000.000,
             narration="Nov supply", case="Trade invoice; vendor also in AM's manual forecast"),
    purchase(C, "20261114", "PUR/C/0222", "Municipality", "Municipality Charges", 1200.000, vat=False,
             narration="Municipality fee", case="Admin cost without VAT (keyword 'municipal')"),
    purchase(C, "20261122", "PUR/C/0225", "Vendor 400", "Repairs and Maintenance", 1500.000,
             narration="AC servicing", case="Purchase voucher, no rule match -> Trade Payables by default"),
]

COMPANIES = [A, B, C]


# ---- vouchers the accountants "post" AFTER the first sync (used by run_demo.py) ------------
SECOND_WAVE = [
    journal_payable(A, "20261130", "JV/A/0094", "Freelancer 305", "Freelancer Fees", 1200.000,
                    narration="Video editing - Nov", case="Demo: new freelancer bill appears in Dec-26"),
    purchase(C, "20261130", "PUR/C/0230", "Vendor 412", "Trade Purchases", 9500.000, credit="60 Days",
             narration="New equipment supply", case="Demo: new supplier invoice appears in Jan-27 (60 days)"),
    payment(A, "20261130", "PAY/A/0212", "Vendor 202", "PUR/A/0398", 3150.000,
            case="Demo: overdue invoice gets paid -> drops out of the cashflow"),
]


def export_csv(path, vouchers=None):
    """Write the vouchers in the CSV fallback format (one row per bill allocation)."""
    import csv
    vouchers = VOUCHERS if vouchers is None else vouchers
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Company", "Date", "VoucherType", "VoucherNo", "Party", "ExpenseLedger", "Narration",
                    "BillRef", "BillType", "Side", "Amount", "CreditPeriod", "Cancelled"])
        for v in vouchers:
            exp = next((e["ledger"] for e in v["entries"] if e["debit"] and "vat" not in e["ledger"].lower()
                        and e["ledger"] != v["party"] and not e["bills"]), "")
            for e in v["entries"]:
                for b in e["bills"]:
                    w.writerow([v["company"], v["date"], v["vtype"], v["vno"], e["ledger"], exp, v["narration"],
                                b["name"], b["type"], "debit" if e["debit"] else "credit", f"{abs(b['amount']):.3f}",
                                b["credit"], "Yes" if v["cancelled"] else "No"])


if __name__ == "__main__":
    import sys
    export_csv(sys.argv[1] if len(sys.argv) > 1 else "tally_export_example.csv")
