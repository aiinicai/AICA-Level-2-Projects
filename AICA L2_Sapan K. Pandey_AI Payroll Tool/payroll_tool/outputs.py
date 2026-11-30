"""CSV writers. UTF-8 with BOM, comma, CRLF, 2-decimal money, YYYY-MM pay month."""
import csv
import re

from .engine import EARN_HEADS
from .money import ZERO, fmt2


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(header)
        w.writerows(rows)


def build_files(results, masters, month, meta, msgs):
    """Return {filetype: (header, rows)} for the seven output files."""
    f = fmt2
    reg_h = ["employee_code", "employee_name", "pay_month", "days_in_month", "paid_days", "ncp_days"] + \
            [f"{h}_earned" for h in EARN_HEADS] + \
            ["gross_earnings", "epf_employee", "esic_employee", "professional_tax", "tds", "other_deductions", "total_deductions", "net_pay"]
    reg, bank, epf, esic, tds = [], [], [], [], []
    for r in results:
        m = masters[r["code"]]
        reg.append([r["code"], r["name"], month, r["dim"], r["paid"], r["ncp"]] +
                   [f(r["earned"][h]) for h in EARN_HEADS] +
                   [f(r["gross"]), f(r["epf"]["epf_emp"]), f(r["esic"]["emp"]), f(r["pt"]), f(r["tds"]),
                    f(r["other_ded"]), f(r["total_ded"]), f(r["net"])])
        if r["net"] > 0:
            bank.append([r["code"], m["account_holder"], m["bank_account"], m["ifsc"], f(r["net"]),
                         f"SALARY {month}"])
        e = r["epf"]
        if e["pf_wage"] > 0:
            epf.append([r["code"], r["name"], m["uan"], f(r["gross"]), f(e["pf_wage"]), f(e["epf_base"]),
                        f(e["eps_wage"]), f(e["epf_emp"]), f(e["eps"]), f(e["epf_er_diff"]),
                        f(e["edli"]), f(e["admin"]), f(e["epf_emp"] + e["eps"] + e["epf_er_diff"] + e["edli"] + e["admin"]),
                        r["ncp"]])
        s = r["esic"]
        if s["covered"]:
            esic.append([r["code"], r["name"], m["esic_ip"], s["period"], s["reason"], r["paid"], f(s["wages"]),
                         f(s["emp"]), f(s["er"]), f(s["emp"] + s["er"])])
        t = r["tds_calc"]
        if t["source"] == "INPUT":
            tds.append([r["code"], r["name"], m["pan"], "", "", "", "", "", "", f(r["tds"]), "INPUT"])
        else:
            tds.append([r["code"], r["name"], m["pan"], t["regime"], t["months_remaining"], f(t["projected_annual"]),
                        f(t["deductions"]), f(t["taxable"]), f(t["annual_tax"]), f(r["tds"]), "COMPUTED"])
    exc = [[x.sev, x.code, x.emp, x.field, x.text] for x in msgs]
    return {
        "payroll_register": (reg_h, reg),
        "bank_transfer": (["employee_code", "account_holder", "bank_account", "ifsc", "net_pay", "narration"], bank),
        "epf_contribution": (["employee_code", "employee_name", "uan", "gross_wages", "pf_wage", "epf_wages",
                              "eps_wages", "epf_employee", "eps_employer", "epf_employer_diff", "edli", "epf_admin",
                              "total_epf_liability", "ncp_days"], epf),
        "esic_contribution": (["employee_code", "employee_name", "esic_ip", "contribution_period", "cover_reason",
                               "paid_days", "esic_wages", "employee_share", "employer_share", "total"], esic),
        "tds_statement": (["employee_code", "employee_name", "pan", "regime", "months_remaining",
                           "projected_annual_income", "deductions", "taxable_income", "annual_tax", "tds_this_month",
                           "tds_source"], tds),
        "exception_report": (["severity", "code", "employee_code", "field", "message"], exc),
        "run_summary": (["item", "value"], [[k, v] for k, v in meta]),
    }


def totals(results):
    z = lambda k: sum((k(r) for r in results), ZERO)
    return {"employees": len(results), "gross": z(lambda r: r["gross"]), "net": z(lambda r: r["net"]),
            "epf_employee": z(lambda r: r["epf"]["epf_emp"]), "esic_employee": z(lambda r: r["esic"]["emp"]),
            "esic_employer": z(lambda r: r["esic"]["er"]), "tds": z(lambda r: r["tds"]), "professional_tax": z(lambda r: r["pt"])}


_MONEY = re.compile(r"^-?\d+\.\d{2}$")
_NUMS = ("paid_days", "ncp_days", "days_in_month", "months_remaining")


def write_xlsx(path, header, rows, title="Sheet1"):
    """One Excel (.xlsx) file, one sheet. Money cells become numbers; codes, UAN, IFSC and
    bank account numbers stay text so no digits are lost."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        out = []
        for h, v in zip(header, r):
            if isinstance(v, str) and _MONEY.match(v):
                out.append(float(v))
            elif h in _NUMS and re.fullmatch(r"\d+(\.\d+)?", str(v)):
                out.append(float(v) if "." in str(v) else int(v))
            else:
                out.append(v)
        ws.append(out)
        for c, v in zip(ws[ws.max_row], out):
            if isinstance(v, float):
                c.number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    for i, h in enumerate(header, 1):
        w = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200]]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(max(w, 10), 45)
    wb.save(path)


def write_table(path, header, rows, title="Sheet1"):
    """Write CSV or Excel depending on the file extension."""
    if str(path).lower().endswith(".xlsx"):
        write_xlsx(path, header, rows, title=title)
    else:
        write_csv(path, header, rows)
