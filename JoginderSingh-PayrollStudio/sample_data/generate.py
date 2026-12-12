"""Generate 12 months of DUMMY payroll files (FY 2025-26) with realistic messiness.

All names, codes and bank numbers are random. Variations deliberately built in:

* title rows above the header, a labelled "Grand Total" row, and an unlabelled
  trailing total row;
* different sheet names per file and one CSV file;
* header synonyms in one month (Emp Code, Employee Name, Gross Salary ...);
* month-specific columns (GRATUITY, LON SALARY ADVANCE, SECURITY DEPOSIT);
* DOL as real dates, Excel serial numbers and dd-mm-yyyy text;
* STATUS mixing 1, 3 and "Hold"; no Month column in two months.

Usage:  python sample_data/generate.py [output_folder]
"""

from __future__ import annotations

import calendar
import csv
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import openpyxl

FIRST = ["Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Ayaan", "Krishna", "Ishaan",
         "Ananya", "Diya", "Saanvi", "Aadhya", "Kiara", "Myra", "Anika", "Navya", "Pari", "Riya",
         "Kabir", "Rohan", "Meera", "Tara", "Nikhil", "Pooja", "Rahul", "Sneha", "Varun", "Isha"]
LAST = ["Sharma", "Verma", "Gupta", "Singh", "Kumar", "Das", "Nair", "Iyer", "Rao", "Mehta"]
DEPTS = ["Nursing", "Cath Lab", "Cardiology", "Finance", "Human Resources", "Supply Chain",
         "Patient Care Services", "General Administration", "Sales & Marketing", "NIC"]
LOCS = [("Ranchi", "JHARKHAND", "CALCUTTA"), ("Patna", "BIHAR", "CALCUTTA"),
        ("Panipat", "HARYANA", "Other"), ("Ludhiana", "PUNJAB", "Other"), ("Bikaner", "RAJASTHAN", "Other")]
DESIG = ["Associate", "Executive", "Senior Executive", "Assistant Manager", "Deputy Manager",
         "Manager", "Associate Technician", "Center Head"]
BANKS = ["State Bank of India", "HDFC Bank", "ICICI Bank", "Axis Bank", "Punjab National Bank"]
PT = {"JHARKHAND": 208, "BIHAR": 200, "HARYANA": 0, "PUNJAB": 200, "RAJASTHAN": 0}
LWF = {"JHARKHAND": 0, "BIHAR": 0, "HARYANA": 34, "PUNJAB": 5, "RAJASTHAN": 0}

EARN = ["BASIC", "HRA", "SPECIAL ALLOWANCE", "NURSING SPECIALITY ALLOWANCE", "PERBON ALL",
        "SPL PERFORMANCE", "LEAVE ENCASHMENT", "HOLD SALARY", "GRATUITY", "STAT BONUS"]
DED = ["PF", "VPF", "ESI", "ITAX", "ADDTAX", "PROFTAX", "LWF", "SALARY RECOVERY",
       "LON SALARY ADVANCE", "SECURITY DEPOSIT"]
RATES = [("BASIC(R)", "BASIC"), ("HRA(R)", "HRA"), ("SPECIAL ALLOWANCE(R)", "SPECIAL ALLOWANCE"),
         ("PERBON ALL(R)", "PERBON ALL"), ("STAT BONUS(R)", "STAT BONUS")]


@dataclass
class Emp:
    code: int
    name: str
    doj: date
    gender: str
    grade: str
    loc: tuple[str, str, str]
    dept: str
    desig: str
    bank: str
    acno: str
    rates: dict[str, int] = field(default_factory=dict)
    dol: date | None = None


def _new_emp(rng: random.Random, code: int, doj: date) -> Emp:
    basic = rng.randrange(11000, 34000, 1)
    hra = round(basic * rng.choice([0.4, 0.35, 0.5]))
    spl = rng.choice([0, 0, rng.randrange(900, 30000)])
    perbon = rng.choice([0, rng.randrange(1000, 25000)])
    stat = round(basic * 0.1667) if basic <= 21000 else 0
    return Emp(
        code=code, name=f"{rng.choice(FIRST)} {rng.choice(LAST)}", doj=doj, gender=rng.choice("MF"),
        grade=rng.choice(["R1", "R2", "R3", "M1", "M2", "S1"]), loc=rng.choice(LOCS),
        dept=rng.choice(DEPTS), desig=rng.choice(DESIG), bank=rng.choice(BANKS),
        acno=str(rng.randrange(10**10, 10**13)),
        rates={"BASIC(R)": basic, "HRA(R)": hra, "SPECIAL ALLOWANCE(R)": spl,
               "PERBON ALL(R)": perbon, "STAT BONUS(R)": stat},
    )


def _serial(d: date) -> float:
    return float((datetime(d.year, d.month, d.day) - datetime(1899, 12, 30)).days)


def build_months(seed: int = 7, start: date = date(2025, 4, 1), months: int = 12) -> list[tuple[date, list[dict]]]:
    """Return [(period, rows)] where rows are dicts keyed by canonical header."""
    rng = random.Random(seed)
    code = 61000100
    active: list[Emp] = []
    for _ in range(70):
        code += rng.randrange(1, 4)
        active.append(_new_emp(rng, code, date(rng.randrange(2015, 2025), rng.randrange(1, 13), 1)))
    hold_code = active[5].code
    out = []
    for m in range(months):
        y, mo = start.year + (start.month - 1 + m) // 12, (start.month - 1 + m) % 12 + 1
        period = date(y, mo, 1)
        dim = calendar.monthrange(y, mo)[1]
        # appraisal in July: 8% on half the staff
        if mo == 7:
            for e in active[::2]:
                e.rates = {k: round(v * 1.08) for k, v in e.rates.items()}
        # joiners
        for _ in range(rng.randrange(3, 6)):
            code += rng.randrange(1, 4)
            active.append(_new_emp(rng, code, date(y, mo, rng.randrange(1, dim + 1))))
        # leavers this month
        stay = [e for e in active if e.dol is None and e.doj < period]
        for e in rng.sample(stay, rng.randrange(2, 5)):
            e.dol = date(y, mo, rng.randrange(1, dim + 1))
        rows = []
        for e in active:
            if e.dol is not None and e.dol < period:
                continue
            start_day = e.doj.day if (e.doj.year, e.doj.month) == (y, mo) else 1
            end_day = e.dol.day if e.dol else dim
            days = max(0, end_day - start_day + 1)
            if e.dol is None and rng.random() < 0.15:
                days = max(0, days - rng.randrange(1, 4))
            pf = days / dim
            r = dict(e.rates)
            earn = {
                "BASIC": round(r["BASIC(R)"] * pf), "HRA": round(r["HRA(R)"] * pf),
                "SPECIAL ALLOWANCE": round(r["SPECIAL ALLOWANCE(R)"] * pf),
                "NURSING SPECIALITY ALLOWANCE": round(1000 * pf) if e.dept == "Nursing" else 0,
                "PERBON ALL": round(r["PERBON ALL(R)"] * pf),
                "SPL PERFORMANCE": rng.choice([0] * 9 + [rng.randrange(1000, 8000)]),
                "LEAVE ENCASHMENT": round(r["BASIC(R)"] / 30 * rng.randrange(5, 25)) if e.dol else 0,
                "HOLD SALARY": 0,
                "GRATUITY": round(r["BASIC(R)"] * 15 / 26 * max(1, y - e.doj.year)) if e.dol and m in (0, 4, 8) and y - e.doj.year >= 5 else 0,
                "STAT BONUS": round(r["STAT BONUS(R)"] * pf),
            }
            gross = sum(earn.values())
            rate_gross = sum(r.values())
            ded = {
                "PF": round(0.12 * min(earn["BASIC"], 15000)),
                "VPF": 500 if e.code % 17 == 0 else 0,
                "ESI": -(-gross * 75 // 10000) if rate_gross <= 21000 else 0,
                "ITAX": round(gross * 0.05) if rate_gross > 60000 else 0,
                "ADDTAX": 0,
                "PROFTAX": PT[e.loc[1]] if gross > 15000 else 0,
                "LWF": LWF[e.loc[1]],
                "SALARY RECOVERY": rng.choice([0] * 15 + [rng.randrange(1000, 20000)]),
                "LON SALARY ADVANCE": rng.choice([0] * 8 + [2000]) if 1 <= m <= 6 else 0,
                "SECURITY DEPOSIT": rng.choice([0] * 10 + [1500]) if m >= 6 else 0,
            }
            status: object = 3 if e.dol else 1
            if e.code == hold_code and m in (2, 3):
                status = "Hold"
            row = {
                "CODE": e.code, "EMP NAME": e.name, "DOJ": e.doj, "GENDER": e.gender, "GRADE": e.grade,
                "ZONE": e.loc[2], "LOCATION": e.loc[0], "DEPARTMENT": e.dept, "COST CENTER": e.loc[0],
                "DESIGNATION": e.desig, "BANKNAME": e.bank, "BANKACNO": e.acno, "PAYDAYS": days,
                **{k: r[k] for k, _ in RATES}, "RATEGROSSTOTAL": rate_gross,
                **earn, "GROSSSALARY": gross, **ded, "GROSSDED": sum(ded.values()),
                "NETPAY": gross - sum(ded.values()), "DOL": e.dol, "STATE": e.loc[1],
                "STATUS": status, "Month": period,
            }
            rows.append(row)
        out.append((period, rows))
    return out


def _headers(m: int) -> list[str]:
    earn = [c for c in EARN if c != "GRATUITY" or m in (0, 4, 8)]
    ded = [c for c in DED if (c != "LON SALARY ADVANCE" or 1 <= m <= 6) and (c != "SECURITY DEPOSIT" or m >= 6)]
    h = (["SNO", "CODE", "EMP NAME", "DOJ", "GENDER", "GRADE", "ZONE", "LOCATION", "DEPARTMENT",
          "COST CENTER", "DESIGNATION", "BANKNAME", "BANKACNO", "PAYDAYS"]
         + [k for k, _ in RATES] + ["RATEGROSSTOTAL"] + earn + ["GROSSSALARY"] + ded
         + ["GROSSDED", "NETPAY", "DOL", "STATE", "STATUS"])
    if m not in (3, 10):
        h.append("Month")
    return h


RENAMES_M5 = {"CODE": "Emp Code", "EMP NAME": "Employee Name", "GROSSSALARY": "Gross Salary",
              "NETPAY": "Net Pay", "DOL": "Date of Leaving", "PAYDAYS": "Paid Days",
              "COST CENTER": "Cost Centre", "PROFTAX": "Professional Tax"}
SHEETS = ["1_Table_one", "2_Table_two", "Sheet1", "Payroll", "Salary", "Register"]


def file_name_for(m: int, p: date) -> str:
    """Varied file names so period detection is exercised."""
    styles = [f"{p:%b%y}", f"{p:%b-%y}", f"Salary_{p:%Y_%m}", f"{p:%b %Y}", f"Payroll {p:%B %Y}", f"{p:%Y-%m}"]
    return styles[m % len(styles)]


def write_files(folder: Path, seed: int = 7) -> list[Path]:
    """Write the dummy month files; returns their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for m, (period, rows) in enumerate(build_months(seed)):
        heads = _headers(m)
        shown = [RENAMES_M5.get(h, h) if m == 5 else h for h in heads]

        def val(row: dict, h: str, i: int):
            if h == "SNO":
                return i + 1
            v = row.get(h, 0)
            if h == "DOL" and v is not None:
                if m % 2 == 1:
                    return _serial(v)
                if m == 9:
                    return v.strftime("%d-%m-%Y")
            return v

        body = [[val(r, h, i) for h in heads] for i, r in enumerate(rows)]
        stem = file_name_for(m, period)
        if m == 2:
            path = folder / f"{stem}.csv"
            with path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(shown)
                for row in body:
                    w.writerow([x.strftime("%d-%m-%Y") if isinstance(x, date) else ("" if x is None else x) for x in row])
            paths.append(path)
            continue
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = SHEETS[m % len(SHEETS)]
        if m % 3 == 1:
            ws.append(["Dummy Healthcare Pvt Ltd"])
            ws.append([f"Salary Register for {period:%B %Y}"])
            ws.append([])
        ws.append(shown)
        for row in body:
            ws.append(row)
        nums = [i for i, h in enumerate(heads) if h not in ("SNO", "CODE", "DOJ", "DOL", "Month", "STATUS", "BANKACNO")
                and isinstance(rows[0].get(h, 0), (int, float))]
        if m % 3 == 1:
            tot = [""] * len(heads)
            tot[2] = "Grand Total"
            for i in nums:
                tot[i] = sum(b[i] for b in body)
            ws.append(tot)
        if m == 7:
            tot = [None] * len(heads)
            for i in nums:
                tot[i] = sum(b[i] for b in body)
            ws.append(tot)
        if m == 4:
            wb.create_sheet("Notes").append(["Prepared from dummy data"])
        path = folder / f"{stem}.xlsx"
        wb.save(path)
        paths.append(path)
    return paths


WORKBOOK_NAME = "Payroll register FY 2025-26.xlsx"


def write_workbook(folder: Path, seed: int = 7) -> Path:
    """Write the same dummy months as ONE workbook with one sheet per month.

    Sheet names carry the month (Apr-25 ... Mar-26); two months have no Month
    column, so their period comes from the sheet name. A cover "Summary" sheet
    and a "Notes" sheet are added - the studio should leave both out.
    """
    folder.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary.append(["Dummy Healthcare Pvt Ltd - payroll register FY 2025-26"])
    summary.append(["Month", "Headcount", "Gross salary"])
    for m, (period, rows) in enumerate(build_months(seed)):
        heads = _headers(m)
        sheet = wb.create_sheet(f"{period:%b-%y}")
        if m % 4 == 1:
            sheet.append([f"Salary Register for {period:%B %Y}"])
            sheet.append([])
        sheet.append(heads)
        for i, r in enumerate(rows):
            sheet.append([i + 1 if h == "SNO" else r.get(h, 0) for h in heads])
        summary.append([f"{period:%b-%y}", len(rows), sum(r.get("GROSSSALARY", 0) or 0 for r in rows)])
    wb.create_sheet("Notes").append(["Prepared from dummy data. No real people."])
    path = folder / WORKBOOK_NAME
    wb.save(path)
    return path


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "files"
    for p in write_files(target):
        print(p)
