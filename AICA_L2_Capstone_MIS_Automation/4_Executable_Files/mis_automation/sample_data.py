"""Generate the fictitious sample trial balance workbook (deterministic, seeded).

Output workbook sheets
    README        - how the input file is structured
    Config        - company / period parameters
    Profit_Centers
    Mapping       - chart of accounts -> FS caption -> MIS line
    TB            - monthly P&L movements + opening / closing balance-sheet balances
    Budget        - monthly budget by GL and profit centre
    Prior_Year    - prior-year (Jan-Nov 2025) actuals by GL and profit centre
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import config as C

MONTHS = list(range(1, 12))  # Jan..Nov
SEASON = [0.92, 0.94, 1.00, 1.02, 1.03, 0.98, 0.95, 0.97, 1.04, 1.07, 1.08]

BASE_REV = {"FAB": 850_000, "LOG": 520_000, "FMS": 410_000, "EQR": 330_000, "TRD": 290_000}
REV_GL = {"FAB": 4010, "LOG": 4020, "FMS": 4030, "EQR": 4040, "TRD": 4050}

# direct cost ratios (GL -> % of revenue) - the "normal" ratio that budgets are built on
DIRECT = {
    "FAB": {5010: .36, 5020: .14, 5030: .10, 5040: .01, 5050: .03},
    "LOG": {5040: .22, 5020: .17, 5030: .08, 5050: .13},
    "FMS": {5020: .46, 5010: .12, 5030: .07, 5040: .01},
    "EQR": {5050: .20, 5020: .10, 5040: .05},
    "TRD": {5060: .83, 5020: .03},
}
# profit-centre level overheads (% of revenue)
PC_OH = {6010: .035, 6012: .008, 6030: .008, 6040: .010, 6060: .004, 6100: .003}
# corporate overheads (OMR per month)
CORP_OH = {6010: 150_000, 6012: 9_000, 6020: 38_000, 6030: 12_000, 6040: 8_000, 6050: 24_000,
           6060: 14_000, 6070: 22_000, 6080: 16_000, 6090: 26_000, 6110: 12_000}
DEP = {"FAB": 28_000, "LOG": 24_000, "FMS": 6_000, "EQR": 36_000, "TRD": 2_000, "CORP": 4_000}

# storyline adjustments (actual vs normal) so the variance analysis has something to say
ACT_ADJ = {("FAB", 5030): 1.15, ("LOG", 5040): 0.93, ("CORP", 6070): 1.18, ("CORP", 6090): 1.10}
BUDGET_BIAS = {"FAB": 1.04, "LOG": 0.95, "FMS": 1.00, "EQR": 1.09, "TRD": 1.02}
PY_GROWTH = {"FAB": 0.88, "LOG": 0.84, "FMS": 0.93, "EQR": 0.90, "TRD": 0.80}

CAPEX = [80_000, 120_000, 150_000, 90_000, 200_000, 110_000, 140_000, 95_000, 130_000, 85_000, 100_000]

OPEN = {  # opening balance sheet 31-Dec-2025 (Dr +, Cr -) ; retained earnings is the balancing figure
    1010: 1_850_000, 1100: 4_100_000, 1110: 310_000, 1200: 1_650_000,
    1500: 14_800_000, 1590: -5_900_000,
    2010: -2_300_000, 2020: -780_000, 2040: -420_000, 2100: -900_000, 2110: -3_600_000, 2200: -640_000,
    3010: -4_000_000, 3020: -1_000_000,
}
TAX_RATE = C.COMPANY["tax_rate"]
DIVIDEND = 900_000
LOAN_REPAID = 825_000
EOSB_PAID = 90_000


def _r(x) -> int:
    return int(round(x))


def _is_income(gl: int) -> bool:
    return C.GL_TYPE[gl] == "I"


def build_frames(seed: int = 2026) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    def noise(sd):
        return float(np.clip(rng.normal(0, sd), -2.2 * sd, 2.2 * sd))

    act: dict[tuple, int] = {}     # (month, pc, gl) -> natural amount (income +, expense +)
    bud: dict[tuple, int] = {}
    py: dict[tuple, int] = {}

    # ------------------------------------------------------------------ operating PCs
    for pc in C.OPERATING_PCS:
        for m in MONTHS:
            trend = 1 + 0.006 * (m - 1)
            rev = BASE_REV[pc] * SEASON[m - 1] * trend * (1 + noise(0.015))
            act[(m, pc, REV_GL[pc])] = _r(rev)
            for gl, ratio in DIRECT[pc].items():
                adj = ACT_ADJ.get((pc, gl), 1.0)
                act[(m, pc, gl)] = _r(rev * ratio * adj * (1 + noise(0.012)))
            for gl, ratio in PC_OH.items():
                act[(m, pc, gl)] = _r(rev * ratio * (1 + noise(0.02)))
            act[(m, pc, 6200)] = DEP[pc]

            # budget
            brev = rev * BUDGET_BIAS[pc] * (1 + noise(0.015))
            bud[(m, pc, REV_GL[pc])] = _r(brev)
            for gl, ratio in DIRECT[pc].items():
                bud[(m, pc, gl)] = _r(brev * ratio * (1 + noise(0.008)))
            for gl, ratio in PC_OH.items():
                bud[(m, pc, gl)] = _r(brev * ratio * (1 + noise(0.01)))
            bud[(m, pc, 6200)] = _r(DEP[pc] * 1.03)

            # prior year
            prev = rev * PY_GROWTH[pc] * (1 + noise(0.02))
            py[(m, pc, REV_GL[pc])] = _r(prev)
            for gl, ratio in DIRECT[pc].items():
                py[(m, pc, gl)] = _r(prev * ratio * 1.02 * (1 + noise(0.012)))
            for gl, ratio in PC_OH.items():
                py[(m, pc, gl)] = _r(prev * ratio * 1.03 * (1 + noise(0.02)))
            py[(m, pc, 6200)] = _r(DEP[pc] * 0.90)

    # ------------------------------------------------------------------ corporate
    for m in MONTHS:
        for gl, amt in CORP_OH.items():
            act[(m, "CORP", gl)] = _r(amt * ACT_ADJ.get(("CORP", gl), 1.0) * (1 + noise(0.02)))
            bud[(m, "CORP", gl)] = _r(amt * (1 + noise(0.01)))
            py[(m, "CORP", gl)] = _r(amt * 0.92 * (1 + noise(0.02)))
        act[(m, "CORP", 4900)] = _r(9_000 * (1 + noise(0.2)))
        bud[(m, "CORP", 4900)] = 8_000
        py[(m, "CORP", 4900)] = _r(7_500 * (1 + noise(0.2)))
        act[(m, "CORP", 4910)] = _r(3_000 * (1 + noise(0.1)))
        bud[(m, "CORP", 4910)] = 3_000
        py[(m, "CORP", 4910)] = _r(2_600 * (1 + noise(0.1)))
        act[(m, "CORP", 7010)] = _r(26_000 * (1 - 0.012 * (m - 1)) * (1 + noise(0.01)))
        bud[(m, "CORP", 7010)] = _r(27_000 * (1 - 0.012 * (m - 1)))
        py[(m, "CORP", 7010)] = _r(30_000 * (1 - 0.01 * (m - 1)))
        act[(m, "CORP", 7020)] = _r(4_000 * (1 + noise(0.05)))
        bud[(m, "CORP", 7020)] = 4_000
        py[(m, "CORP", 7020)] = 4_200
        act[(m, "CORP", 6200)] = DEP["CORP"]
        bud[(m, "CORP", 6200)] = _r(DEP["CORP"] * 1.03)
        py[(m, "CORP", 6200)] = _r(DEP["CORP"] * 0.90)

    # ------------------------------------------------------------------ tax (15% of monthly PBT)
    def pbt(book, m):
        tot = 0
        for (mm, pc, gl), v in book.items():
            if mm != m or gl == 8010:
                continue
            tot += v if _is_income(gl) else -v
        return tot

    for book in (act, bud, py):
        for m in MONTHS:
            book[(m, "CORP", 8010)] = max(0, _r(pbt(book, m) * TAX_RATE))

    # ------------------------------------------------------------------ balance sheet
    def tot(book, gls, months=MONTHS):
        return sum(v for (m, pc, g), v in book.items() if g in gls and m in months)

    last2 = [10, 11]
    revenue_all = {4010, 4020, 4030, 4040, 4050}
    rev_l2 = tot(act, revenue_all, last2)
    purch_l2 = tot(act, {5010, 5060, 5030, 5040, 5050}, last2)
    mats_l2 = tot(act, {5010, 5060}, last2)
    dep_ytd = tot(act, {6200})
    tax_ytd = tot(act, {8010})
    eosb_ytd = tot(act, {6012})
    capex = sum(CAPEX)

    closing = {
        1100: _r(rev_l2 / 61 * 58),
        1110: 340_000,
        1200: _r(mats_l2 / 61 * 70),
        1500: OPEN[1500] + capex,
        1590: OPEN[1590] - dep_ytd,
        2010: -_r(purch_l2 / 61 * 52),
        2020: -820_000,
        2040: -_r(tax_ytd * 0.45),
        2100: OPEN[2100],
        2110: OPEN[2110] + LOAN_REPAID,
        2200: OPEN[2200] - eosb_ytd + EOSB_PAID,
        3010: OPEN[3010],
        3020: OPEN[3020],
        3040: DIVIDEND,
    }
    open_bs = dict(OPEN)
    open_bs[3030] = -(sum(OPEN.values()))          # balancing figure -> opening RE (credit)
    closing[3030] = open_bs[3030]

    pl_net = 0                                      # Dr+ : expenses positive, income negative
    for (m, pc, gl), v in act.items():
        pl_net += -v if _is_income(gl) else v
    closing[1010] = -(sum(closing.values()) + pl_net)   # cash is the balancing figure
    assert closing[1010] > 500_000, f"closing cash implausibly low: {closing[1010]}"
    assert abs(sum(closing.values()) + pl_net) == 0

    # ------------------------------------------------------------------ frames
    names = C.GL_NAME
    tb_rows = []
    for (m, pc, gl), v in sorted(act.items()):
        dr, cr = (0, v) if _is_income(gl) else (v, 0)
        tb_rows.append((f"{C.COMPANY['fy']}-{m:02d}", "Movement", gl, names[gl], pc, dr, cr))
    for gl, v in sorted(open_bs.items()):
        tb_rows.append((f"{C.COMPANY['fy'] - 1}-12", "Opening", gl, names[gl], "CORP", max(v, 0), max(-v, 0)))
    for gl, v in sorted(closing.items()):
        tb_rows.append((f"{C.COMPANY['fy']}-11", "Closing", gl, names[gl], "CORP", max(v, 0), max(-v, 0)))
    tb = pd.DataFrame(tb_rows, columns=["Period", "Balance Type", "GL Code", "GL Name", "Profit Center", "Debit", "Credit"])

    def book_df(book, year):
        rows = [(f"{year}-{m:02d}", gl, names[gl], pc, v) for (m, pc, gl), v in sorted(book.items())]
        return pd.DataFrame(rows, columns=["Period", "GL Code", "GL Name", "Profit Center", "Amount"])

    mapping = pd.DataFrame(C.COA, columns=["GL Code", "GL Name", "Account Type", "FS Statement", "FS Caption",
                                           "FS Group", "MIS Line", "MIS Section"])
    pcs = pd.DataFrame([(k, v[0], v[1]) for k, v in C.PROFIT_CENTERS.items()],
                       columns=["Profit Center", "Name", "Type"])
    cfg = pd.DataFrame([
        ("Company name", C.COMPANY["name"]), ("Country", C.COMPANY["country"]),
        ("Currency", C.COMPANY["currency"]), ("Financial year", C.COMPANY["fy"]),
        ("Reporting month (1-12)", C.COMPANY["report_month"]), ("Income tax rate", C.COMPANY["tax_rate"]),
        ("Basis of preparation", C.COMPANY["basis"]),
    ], columns=["Parameter", "Value"])
    return {"Config": cfg, "Profit_Centers": pcs, "Mapping": mapping, "TB": tb,
            "Budget": book_df(bud, C.COMPANY["fy"]), "Prior_Year": book_df(py, C.COMPANY["fy"] - 1)}


README_LINES = [
    ("INPUT FILE FORMAT - Trial Balance workbook for the Orion Peak MIS Automation", True),
    ("All data is FICTITIOUS (AICA Level 2 capstone).  Replace the sheets below with your own data to run the tool on a real TB.", False),
    ("", False),
    ("TB            : Period (YYYY-MM) | Balance Type (Movement / Opening / Closing) | GL Code | GL Name | Profit Center | Debit | Credit", False),
    ("                 Movement = monthly P&L activity;  Opening / Closing = balance-sheet balances (incl. the P&L is NOT in Closing).", False),
    ("Budget        : Period | GL Code | GL Name | Profit Center | Amount   (natural sign: income +, expense +)", False),
    ("Prior_Year    : same layout as Budget, for the comparative year", False),
    ("Mapping       : GL Code -> FS Caption (IFRS statements) and MIS Line (management view)", False),
    ("Profit_Centers: Profit Center code | Name | Type", False),
    ("Config        : company name, currency, financial year, reporting month, tax rate", False),
    ("", False),
    ("Control rule  : Opening balances must balance; Closing balances + YTD P&L movements must balance (Debits = Credits).", False),
]


def write_sample(path: Path | str, seed: int = 2026) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = build_frames(seed)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame([(t,) for t, _ in README_LINES], columns=["README"]).to_excel(xw, sheet_name="README", index=False)
        for name, df in frames.items():
            df.to_excel(xw, sheet_name=name, index=False)
    wb = load_workbook(path)
    hdr_fill = PatternFill("solid", fgColor=C.NAVY)
    for ws in wb.worksheets:
        for cell in ws[1]:
            cell.font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
            cell.fill = hdr_fill
            cell.alignment = Alignment(vertical="center")
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.font = Font(name="Arial", size=10)
                if isinstance(cell.value, (int, float)) and cell.column_letter in ("F", "G", "E") and ws.title in ("TB", "Budget", "Prior_Year"):
                    cell.number_format = "#,##0"
        for i in range(1, ws.max_column + 1):
            letter = get_column_letter(i)
            width = max(len(str(c.value)) if c.value is not None else 0 for c in ws[letter][:200])
            ws.column_dimensions[letter].width = min(max(width + 3, 12), 90 if ws.title == "README" else 44)
        ws.freeze_panes = "A2"
    wb["README"]["A1"].value = "README"
    wb.save(path)
    return path


if __name__ == "__main__":
    p = write_sample(Path("Sample_TB_Nov2026.xlsx"))
    print("written", p)
