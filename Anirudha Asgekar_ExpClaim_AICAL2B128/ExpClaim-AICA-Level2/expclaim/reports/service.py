"""Generate report files, enforce month locks and write the report log."""
from datetime import date, datetime
from pathlib import Path

from .. import claims
from ..util import inr, month_bounds, now_iso, ym
from . import excel, pdf


class ReportError(ValueError):
    pass


def _log(con, rtype, ym_, claim_no, total, path: Path, reports_dir: Path, note=None):
    con.execute("INSERT INTO report_log (created_at, report_type, ym, claim_no, total, file_path, note) "
                "VALUES (?,?,?,?,?,?,?)",
                (now_iso(), rtype, ym_, claim_no, total, path.relative_to(reports_dir).as_posix(), note))
    con.commit()


def _stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def generate_claim(con, y, m, advance_paise, files_dir: Path, reports_dir: Path) -> dict:
    """Original claim if none exists for the month, else the next addendum. Produces PDF pack + Excel."""
    cid = claims.create_claim(con, y, m, advance_paise)       # raises if locked / nothing to claim
    d = claims.claim_data(con, cid)
    no = d["claim"]["claim_no"]
    folder = reports_dir / ym(y, m)
    pack = pdf.build_pack(d, files_dir, folder / f"{no}_claim-pack_{_stamp()}.pdf")
    xlsx = excel.claim_schedule_xlsx(d, folder / f"{no}_schedule_{_stamp()}.xlsx")
    kind = "Addendum claim" if d["parent"] else "Reimbursement claim"
    _log(con, f"{kind} pack (PDF)", ym(y, m), no, d["claim"]["total"], pack, reports_dir)
    _log(con, f"{kind} schedule (Excel)", ym(y, m), no, d["claim"]["total"], xlsx, reports_dir)
    return {"claim_no": no, "pack": pack, "xlsx": xlsx, "claim_id": cid}


def _check_period(date_from: str, date_to: str):
    """Report Engine reports (client-wise, firm expenses, personal) are allowed for locked months (only claims and addenda are blocked)."""
    if date.fromisoformat(date_from) > date.fromisoformat(date_to):
        raise ReportError("'From' date is after 'To' date.")


def generate_client_report(con, client_id, date_from, date_to, files_dir, reports_dir) -> Path:
    _check_period(date_from, date_to)
    client = con.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone()
    if not client:
        raise ReportError("Client not found.")
    lines = claims.client_lines(con, client_id, date_from, date_to)
    if not lines:
        raise ReportError("No reviewed, rechargeable lines for this client in the period.")
    firm = con.execute("SELECT * FROM firm WHERE id=1").fetchone()
    safe = "".join(ch for ch in client["name"] if ch.isalnum())[:30]
    out = pdf.client_report_pdf(client, date_from, date_to, lines, firm, files_dir,
                                reports_dir / "clients" / f"{safe}_{date_from}_{date_to}_{_stamp()}.pdf")
    excel.lines_xlsx(lines, out.with_suffix(".xlsx"), "Client recharge")
    ym_ = date_from[:7] if date_from[:7] == date_to[:7] else f"{date_from[:7]} to {date_to[:7]}"
    _log(con, "Client-wise report (PDF + Excel)", ym_, None, sum(l["amount"] for l in lines), out, reports_dir,
         note=client["name"])
    return out


def generate_personal_report(con, y, m, files_dir, reports_dir) -> Path:
    lo, hi = month_bounds(y, m)
    _check_period(lo, hi)
    lines = claims.personal_lines(con, y, m)
    if not lines:
        raise ReportError("No reviewed personal expense lines in this month.")
    out = pdf.personal_report_pdf(y, m, lines, files_dir, reports_dir / ym(y, m) / f"personal_{ym(y, m)}_{_stamp()}.pdf")
    excel.lines_xlsx(lines, out.with_suffix(".xlsx"), "Personal")
    _log(con, "Personal expense report (PDF + Excel)", ym(y, m), None, sum(l["amount"] for l in lines), out, reports_dir)
    return out


def generate_firm_report(con, date_from, date_to, files_dir, reports_dir) -> Path:
    """Firm expenses: 'Recoverable from Client' and 'Firm Admin Expenses'. PDF and Excel."""
    _check_period(date_from, date_to)
    sections = claims.firm_lines(con, date_from, date_to)
    lines = sections["recoverable"] + sections["admin"]
    if not lines:
        raise ReportError("No reviewed Firm expense lines in the period.")
    firm = con.execute("SELECT * FROM firm WHERE id=1").fetchone()
    out = pdf.firm_report_pdf(firm, date_from, date_to, sections, files_dir,
                              reports_dir / "firm" / f"firm-expenses_{date_from}_{date_to}_{_stamp()}.pdf")
    excel.firm_report_xlsx(firm, date_from, date_to, sections, out.with_suffix(".xlsx"))
    ym_ = date_from[:7] if date_from[:7] == date_to[:7] else f"{date_from[:7]} to {date_to[:7]}"
    rec = sum(l["amount"] for l in sections["recoverable"])
    _log(con, "Firm expenses report (PDF + Excel)", ym_, None, sum(l["amount"] for l in lines), out, reports_dir,
         note=f"Recoverable from Client Rs {inr(rec, symbol=False)}; "
              f"Firm Admin Expenses Rs {inr(sum(l['amount'] for l in lines) - rec, symbol=False)}")
    return out
