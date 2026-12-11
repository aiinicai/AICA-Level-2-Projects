"""Tally Prime export. All voucher-structure logic lives in this module.

Structure (confirmed against the sample voucher and screenshot):

Employee in the payment branch (Gurgaon)
    Voucher in the Gurgaon company, type "Journal Gurgaon":
        Dr  expense ledgers (summed per ledger, cost centre from employee, optional bill ref)
        Cr  employee payable ledger ("Payable to Employee"), bill ref "<Name> Claim" (New Ref)

Employee in another branch (Bangalore)
    1. Voucher in the Bangalore company, type "Journal Bangalore":
        Dr  expense ledgers
        Cr  payment branch ledger ("Gurgaon Branch")
    2. Voucher in the Gurgaon company, type "Journal Gurgaon":
        Dr  employee's branch ledger ("Bangalore Branch")
        Cr  employee payable ledger with bill ref "<Name> Claim"

Tally sign convention: debit entries have ISDEEMEDPOSITIVE=Yes and a negative AMOUNT.
"""
from __future__ import annotations

import json
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from lxml import etree
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import EXPORT_DIR
from .models import Branch, ExportBatch, Report
from .settings_store import get_setting

TWO = Decimal("0.01")


class ExportConfigError(ValueError):
    pass


@dataclass
class Bill:
    name: str
    bill_type: str
    amount: Decimal


@dataclass
class Entry:
    ledger: str
    amount: Decimal          # always positive
    is_debit: bool
    is_party: bool = False
    cost_centre: str = ""
    bills: list[Bill] = field(default_factory=list)


@dataclass
class Voucher:
    company: str
    voucher_type: str
    voucher_date: date
    narration: str
    party_ledger: str
    reference: str
    entries: list[Entry]

    @property
    def total_debit(self) -> Decimal:
        return sum((e.amount for e in self.entries if e.is_debit), Decimal("0"))

    @property
    def total_credit(self) -> Decimal:
        return sum((e.amount for e in self.entries if not e.is_debit), Decimal("0"))


# ------------------------------------------------------------------ narration

def default_narration(db: Session, report: Report) -> str:
    dates = [li.expense_date for li in report.lines if li.expense_date]
    types = list(OrderedDict.fromkeys(li.expense_type.name for li in report.lines if li.expense_type))
    if len(types) > 1:
        types_text = ", ".join(types[:-1]) + " and " + types[-1]
    else:
        types_text = types[0] if types else "expenses"
    template = get_setting(db, "tally.narration_template")
    from_month = min(dates).strftime("%b'%y") if dates else ""
    to_month = max(dates).strftime("%b'%y") if dates else ""
    period = f"for {from_month}" if from_month == to_month else f"from {from_month} to {to_month}"
    try:
        return template.format(
            employee=report.employee.full_name,
            types=types_text.lower(),
            period=period if dates else "",
            from_month=from_month,
            to_month=to_month,
            report=report.code,
            title=report.title,
        )
    except (KeyError, IndexError, ValueError):
        return f"Reimbursement claim for {report.employee.full_name}, report {report.code}."


# ------------------------------------------------------------------ voucher construction

def build_vouchers(db: Session, report: Report, voucher_date: date | None = None) -> list[Voucher]:
    emp = report.employee
    branch = report.branch or emp.branch
    if branch is None:
        raise ExportConfigError("The employee has no branch.")
    payment_branch = db.scalar(select(Branch).where(Branch.is_payment_branch.is_(True), Branch.active.is_(True)))
    if payment_branch is None:
        raise ExportConfigError("No payment branch is configured (Admin > Branches).")
    vdate = voucher_date or (report.ap_approved_at.date() if report.ap_approved_at else date.today())
    narration = report.narration or default_narration(db, report)
    payable_ledger = emp.party_ledger or get_setting(db, "tally.payable_ledger")
    payable_bill = get_setting(db, "tally.payable_bill_format").replace("{name}", emp.tally_name)
    payable_bill_type = get_setting(db, "tally.payable_bill_type")
    expense_bill_type = get_setting(db, "tally.expense_bill_type")

    # Sum debits per ledger; bill references per ledger and suffix
    ledgers: "OrderedDict[str, dict]" = OrderedDict()
    for line in report.lines:
        et = line.expense_type
        if et is None or not et.ledger_name:
            raise ExportConfigError(f"Expense type '{et.name if et else '?'}' has no Tally ledger mapping.")
        amt = Decimal(line.amount_base or 0).quantize(TWO)
        slot = ledgers.setdefault(et.ledger_name, {"amount": Decimal("0"), "bills": OrderedDict()})
        slot["amount"] += amt
        if et.bill_suffix:
            name = f"{emp.tally_name}#{et.bill_suffix}"
            slot["bills"][name] = slot["bills"].get(name, Decimal("0")) + amt
    total = sum((s["amount"] for s in ledgers.values()), Decimal("0")).quantize(TWO)

    expense_entries = [
        Entry(ledger=name, amount=s["amount"].quantize(TWO), is_debit=True, cost_centre=emp.cost_centre,
              bills=[Bill(b, expense_bill_type, a.quantize(TWO)) for b, a in s["bills"].items()])
        for name, s in ledgers.items()
    ]

    if branch.id == payment_branch.id:
        return [Voucher(
            company=branch.tally_company, voucher_type=branch.voucher_type, voucher_date=vdate,
            narration=narration, party_ledger=payable_ledger, reference=report.code,
            entries=expense_entries + [Entry(payable_ledger, total, False, True,
                                             bills=[Bill(payable_bill, payable_bill_type, total)])],
        )]

    for needed, label in ((payment_branch.inter_branch_ledger, f"{payment_branch.name} inter-branch ledger"),
                          (branch.inter_branch_ledger, f"{branch.name} inter-branch ledger"),
                          (branch.tally_company, f"{branch.name} Tally company")):
        if not needed:
            raise ExportConfigError(f"Missing configuration: {label} (Admin > Branches).")

    suffix = get_setting(db, "tally.transfer_narration_suffix").replace("{branch}", branch.name)
    return [
        Voucher(company=branch.tally_company, voucher_type=branch.voucher_type, voucher_date=vdate,
                narration=narration, party_ledger=payment_branch.inter_branch_ledger, reference=report.code,
                entries=expense_entries + [Entry(payment_branch.inter_branch_ledger, total, False, True)]),
        Voucher(company=payment_branch.tally_company, voucher_type=payment_branch.voucher_type,
                voucher_date=vdate, narration=narration + suffix, party_ledger=payable_ledger,
                reference=report.code,
                entries=[Entry(branch.inter_branch_ledger, total, True),
                         Entry(payable_ledger, total, False, True,
                               bills=[Bill(payable_bill, payable_bill_type, total)])]),
    ]


# ------------------------------------------------------------------ XML

def _sub(parent, tag: str, text: str | None = None, **attrs):
    el = etree.SubElement(parent, tag, **attrs)
    if text is not None:
        el.text = text
    return el


def _amt(value: Decimal, is_debit: bool) -> str:
    v = value.quantize(TWO)
    return f"{-v if is_debit else v:.2f}"


def vouchers_to_xml(company: str, vouchers: list[Voucher],
                    cost_category: str = "Primary Cost Category") -> bytes:
    env = etree.Element("ENVELOPE")
    header = _sub(env, "HEADER")
    _sub(header, "TALLYREQUEST", "Import Data")
    body = _sub(env, "BODY")
    imp = _sub(body, "IMPORTDATA")
    desc = _sub(imp, "REQUESTDESC")
    _sub(desc, "REPORTNAME", "Vouchers")
    sv = _sub(desc, "STATICVARIABLES")
    _sub(sv, "SVCURRENTCOMPANY", company)
    data = _sub(imp, "REQUESTDATA")
    for v in vouchers:
        msg = _sub(data, "TALLYMESSAGE")
        vch = _sub(msg, "VOUCHER", VCHTYPE=v.voucher_type, ACTION="Create", OBJVIEW="Accounting Voucher View")
        d = v.voucher_date.strftime("%Y%m%d")
        _sub(vch, "DATE", d)
        _sub(vch, "EFFECTIVEDATE", d)
        _sub(vch, "VOUCHERTYPENAME", v.voucher_type)
        _sub(vch, "REFERENCE", v.reference)
        _sub(vch, "NARRATION", v.narration)
        _sub(vch, "PARTYLEDGERNAME", v.party_ledger)
        _sub(vch, "PERSISTEDVIEW", "Accounting Voucher View")
        _sub(vch, "VCHENTRYMODE", "As Voucher")
        _sub(vch, "ISINVOICE", "No")
        for e in v.entries:
            le = _sub(vch, "ALLLEDGERENTRIES.LIST")
            _sub(le, "LEDGERNAME", e.ledger)
            _sub(le, "ISDEEMEDPOSITIVE", "Yes" if e.is_debit else "No")
            _sub(le, "ISPARTYLEDGER", "Yes" if e.is_party else "No")
            _sub(le, "ISLASTDEEMEDPOSITIVE", "Yes" if e.is_debit else "No")
            _sub(le, "AMOUNT", _amt(e.amount, e.is_debit))
            if e.cost_centre:
                cat = _sub(le, "CATEGORYALLOCATIONS.LIST")
                _sub(cat, "CATEGORY", cost_category)
                _sub(cat, "ISDEEMEDPOSITIVE", "Yes" if e.is_debit else "No")
                cc = _sub(cat, "COSTCENTREALLOCATIONS.LIST")
                _sub(cc, "NAME", e.cost_centre)
                _sub(cc, "AMOUNT", _amt(e.amount, e.is_debit))
            for b in e.bills:
                bl = _sub(le, "BILLALLOCATIONS.LIST")
                _sub(bl, "NAME", b.name)
                _sub(bl, "BILLTYPE", b.bill_type)
                _sub(bl, "AMOUNT", _amt(b.amount, e.is_debit))
    return etree.tostring(env, pretty_print=True, xml_declaration=False, encoding="UTF-8")


# ------------------------------------------------------------------ Excel

def vouchers_to_excel(report: Report, vouchers: list[Voucher], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Vouchers"
    head_fill = PatternFill("solid", fgColor="002868")
    head_font = Font(bold=True, color="FFFFFF")
    headers = ["Company", "Voucher type", "Date", "Reference", "Ledger", "Debit", "Credit",
               "Cost centre", "Bill reference", "Bill type", "Narration"]
    ws.append(headers)
    for v in vouchers:
        for e in v.entries:
            bills = "; ".join(b.name for b in e.bills)
            btypes = "; ".join(sorted({b.bill_type for b in e.bills}))
            ws.append([v.company, v.voucher_type, v.voucher_date, v.reference, e.ledger,
                       float(e.amount) if e.is_debit else None, None if e.is_debit else float(e.amount),
                       e.cost_centre, bills, btypes, v.narration])
        ws.append([])
    lines = wb.create_sheet("Line detail")
    lines.append(["Report", "Employee", "Branch", "Expense type", "Ledger", "Expense date", "Invoice no.",
                  "Invoice date", "Currency", "Amount", "Exchange rate", "Amount (base currency)", "Policy status",
                  "Excess (base currency)", "Purpose"])
    for li in report.lines:
        lines.append([report.code, report.employee.full_name, report.branch.name if report.branch else "",
                      li.expense_type.name if li.expense_type else "",
                      li.expense_type.ledger_name if li.expense_type else "", li.expense_date,
                      li.invoice_number, li.invoice_date, li.currency, float(li.amount or 0),
                      float(li.exchange_rate) if li.exchange_rate else None, float(li.amount_base or 0),
                      li.policy_status, float(li.excess_base) if li.excess_base else None, li.purpose])
    for sheet in (ws, lines):
        for cell in sheet[1]:
            cell.fill = head_fill
            cell.font = head_font
            cell.alignment = Alignment(vertical="center")
        for col in sheet.columns:
            width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            sheet.column_dimensions[col[0].column_letter].width = min(max(12, width + 2), 60)
        for row in sheet.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, float):
                    c.number_format = "#,##,##0.00"
                elif isinstance(c.value, (date, datetime)):
                    c.number_format = "dd-mmm-yyyy"
        sheet.freeze_panes = "A2"
    wb.save(path)


# ------------------------------------------------------------------ batch

def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in name).strip("_")[:60]


def create_export(db: Session, report: Report, user_id: int, *, reexport: bool = False,
                  reason: str = "") -> ExportBatch:
    cost_category = get_setting(db, "tally.cost_category") or "Primary Cost Category"
    vouchers = build_vouchers(db, report)
    for v in vouchers:
        if v.total_debit != v.total_credit:
            raise ExportConfigError(f"Voucher for {v.company} does not balance.")
    code = f"TB-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4].upper()}"
    folder = EXPORT_DIR / code
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    by_company: "OrderedDict[str, list[Voucher]]" = OrderedDict()
    for v in vouchers:
        by_company.setdefault(v.company, []).append(v)
    tally_on = get_setting(db, "export.tally_enabled") != "0"
    for company, vs in (by_company.items() if tally_on else []):
        fname = f"{report.code}_{_safe(company)}.xml"
        (folder / fname).write_bytes(vouchers_to_xml(company, vs, cost_category))
        files.append({"name": fname, "kind": "xml", "company": company})
    xname = f"{report.code}_vouchers.xlsx"
    vouchers_to_excel(report, vouchers, folder / xname)
    files.append({"name": xname, "kind": "xlsx", "company": ""})
    batch = ExportBatch(batch_code=code, report_id=report.id, created_by_id=user_id,
                        is_reexport=reexport, reason=reason, files_json=json.dumps(files))
    db.add(batch)
    db.flush()
    return batch


def export_file_path(batch: ExportBatch, name: str) -> Path:
    allowed = {f["name"] for f in batch.files}
    if name not in allowed:
        raise FileNotFoundError(name)
    return EXPORT_DIR / batch.batch_code / name
