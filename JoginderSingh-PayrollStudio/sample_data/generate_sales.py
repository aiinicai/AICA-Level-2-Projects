"""Dummy monthly sales files for the *generic* profile (no payroll fields at all).

All customers, codes and amounts are random. Variations built in:
- header case and spacing differ between months ("NET SALES" / "Net Sales");
- a title row above the header in one file;
- FREIGHT exists only from Jun-25 (month-specific column);
- customers are gained and lost from month to month (keys change).

Run ``python -m sample_data.generate_sales <folder>`` to write the files.
"""

from __future__ import annotations

import random
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook

REGIONS = ["North", "South", "East", "West"]
CATEGORIES = ["Consumables", "Implants", "Devices", "Services"]
FIRST = ["Apex", "Bharat", "City", "Delta", "Eastern", "Fortis", "Global", "Healthline", "Indus", "Jeevan"]
LAST = ["Hospital", "Clinic", "Diagnostics", "Pharma", "Care", "Labs"]


def build_sales_months(seed: int = 11, start: date = date(2025, 4, 1), months: int = 6) -> list[tuple[date, list[dict]]]:
    """Rows per month: one row per active customer."""
    rng = random.Random(seed)
    customers = {}
    next_code = 1001

    def new_customer():
        nonlocal next_code
        code = f"C{next_code}"
        next_code += 1
        customers[code] = {"name": f"{rng.choice(FIRST)} {rng.choice(LAST)}", "region": rng.choice(REGIONS),
                           "category": rng.choice(CATEGORIES), "size": rng.uniform(0.5, 3.0)}
        return code

    active = [new_customer() for _ in range(30)]
    out = []
    for m in range(months):
        y, mo = start.year + (start.month - 1 + m) // 12, (start.month - 1 + m) % 12 + 1
        p = date(y, mo, 1)
        if m:
            lost = rng.sample(active, rng.randint(1, 3))
            active = [c for c in active if c not in lost] + [new_customer() for _ in range(rng.randint(1, 4))]
        rows = []
        for code in sorted(active):
            c = customers[code]
            units = int(rng.randint(5, 60) * c["size"])
            price = {"Consumables": 850, "Implants": 12500, "Devices": 6400, "Services": 3000}[c["category"]]
            gross = float(units * price)
            disc = float(round(gross * rng.choice([0, 0.02, 0.05, 0.08])))
            row = {"MONTH": p.strftime("%b-%Y"), "CUSTOMER CODE": code, "CUSTOMER NAME": c["name"],
                   "REGION": c["region"], "CATEGORY": c["category"], "UNITS": units, "GROSS SALES": gross,
                   "DISCOUNT": disc, "NET SALES": gross - disc}
            if m >= 2:
                row["FREIGHT"] = float(rng.choice([0, 250, 500, 750]))
            rows.append(row)
        out.append((p, rows))
    return out


def write_sales_files(folder: Path, seed: int = 11) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, (p, rows) in enumerate(build_sales_months(seed)):
        heads = list(rows[0].keys())
        shown = [h.title() if i % 2 else h for h in heads]  # "Net Sales" vs "NET SALES"
        wb = Workbook()
        ws = wb.active
        ws.title = "Sales"
        if i == 1:
            ws.append([f"Sales register for {p:%B %Y}"])
            ws.append([])
        ws.append(shown)
        for r in rows:
            ws.append([r[h] for h in heads])
        path = folder / f"Sales_{p:%b%y}.xlsx"
        wb.save(path)
        paths.append(path)
    return paths


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "files_sales"
    for f in write_sales_files(target):
        print(f)
