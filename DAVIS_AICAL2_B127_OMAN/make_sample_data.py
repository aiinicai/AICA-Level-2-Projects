"""Create a fictional ledger with deliberately planted exceptions, plus an answer key."""
from __future__ import annotations

import csv
import datetime as dt
import random
from pathlib import Path

OUT = Path(__file__).parent / "sample_data"
HEADER = ["Voucher No", "Posting Date", "Entry Date", "GL Code", "Account Name", "Debit", "Credit",
          "Narration", "Prepared By", "Approved By", "Source"]
ACCOUNTS = {"1100": "Bank", "1200": "Trade receivables", "1300": "Inventory", "1500": "Equipment",
            "2100": "Trade payables", "2200": "Accrued expenses", "3100": "Share capital", "4100": "Sales",
            "5100": "Purchases", "5200": "Salaries", "5300": "Rent", "5400": "Utilities", "5500": "Travel",
            "5600": "Repairs", "5700": "Professional fees", "9990": "Suspense", "9995": "Directors current account"}
# (debit, credit, narration, typical amount)
PATTERNS = [("1200", "4100", "Sales invoice to customer", 28000), ("1100", "1200", "Receipt from customer", 26000),
            ("5100", "2100", "Purchase invoice from supplier", 21000), ("2100", "1100", "Payment to supplier", 19000),
            ("5200", "1100", "Monthly salary payment", 22000), ("5300", "1100", "Office rent for the month", 18000),
            ("5400", "2200", "Electricity and water bill", 6500), ("5500", "1100", "Employee travel claim", 4200),
            ("5600", "2100", "Repair and maintenance work", 7800), ("5700", "2200", "Consultancy fee accrual", 12000),
            ("1300", "2100", "Goods received into stock", 15000), ("1500", "2100", "Purchase of equipment", 29000)]
WEIGHTS = [24, 22, 14, 13, 3, 2, 5, 6, 4, 3, 3, 1]
USERS = ["anita", "bharat", "chitra", "deepak", "esha"]
APPROVERS = ["manager1", "manager2"]


def generate(seed: int = 7, normal: int = 3000):
    rng = random.Random(seed)
    start = dt.date(2025, 4, 1)
    workdays = [start + dt.timedelta(d) for d in range(365) if (start + dt.timedelta(d)).weekday() < 5]
    entries, planted = [], []

    def odd(amount):
        """Avoid accidental round sums in normal data."""
        cents = int(round(amount * 100))
        return (cents + 37 if cents % 100000 == 0 else cents) / 100

    def entry(date, pattern=None, amount=None, **kw):
        dr, cr, text, typical = pattern or rng.choices(PATTERNS, WEIGHTS)[0]
        if amount is None:
            # One decade around the typical value, evenly spread on a log scale (Benford-like).
            drawn = typical * 10 ** rng.uniform(-0.5, 0.5)
            amount = odd(drawn)
        stamp = kw.get("stamp") or dt.datetime.combine(
            date, dt.time(rng.randint(9, 17), rng.randint(0, 59)))
        return {"date": date, "stamp": stamp, "dr": dr, "cr": cr, "amount": amount,
                "cr_amount": kw.get("cr_amount", amount), "text": kw.get("text", f"{text} ref {rng.randint(10000, 99999)}"),
                "user": kw.get("user", rng.choice(USERS)), "approver": kw.get("approver", rng.choice(APPROVERS)),
                "source": kw.get("source", rng.choices(["System", "Manual"], [4, 1])[0])}

    for _ in range(normal):
        entries.append(entry(rng.choice(workdays)))

    def plant(code, note, e):
        entries.append(e)
        planted.append((code, note, e))

    day = lambda m, d: dt.date(2025 if m >= 4 else 2026, m, d)
    for d in (day(5, 14), day(9, 10)):
        e = entry(d, amount=23456.78, cr_amount=23400.00)
        plant("T01", "Debit and credit differ", e)
    original = entry(day(6, 10), PATTERNS[3], 48765.43)
    plant("T03", "Original of duplicated payment", original)
    plant("T03", "Duplicate payment", dict(original, date=day(6, 12), stamp=dt.datetime(2025, 6, 12, 11, 5)))
    for d in (day(7, 13), day(11, 16)):          # Sundays
        plant("T04", "Posted on a Sunday", entry(d))
    for d in (day(8, 6), day(1, 14)):
        plant("T06", "Recorded late at night", entry(d, stamp=dt.datetime.combine(d, dt.time(23, 41))))
    plant("T07", "Backdated by 45 days", entry(day(9, 30), stamp=dt.datetime(2025, 11, 14, 12, 0)))
    for amt, d in ((90000.0, day(10, 8)), (50000.0, day(12, 9))):
        plant("T08", "Round sum", entry(d, amount=amt))
    for amt, d in ((99500.00, day(8, 20)), (498750.25, day(2, 18))):
        plant("T09", "Just below approval limit", entry(d, amount=amt))
    plant("T10", "Self-approved", entry(day(7, 22), user="chitra", approver="chitra"))
    plant("T11", "Large and unapproved", entry(day(10, 21), PATTERNS[11], 275432.10, approver=""))
    plant("T12", "No narration", entry(day(5, 21), text=""))
    plant("T13", "Plug entry to suspense", entry(day(3, 31), ("9990", "4100", "", 0), 345678.90,
                                                 text="Balancing adjustment as per director", user="director",
                                                 approver="director", source="Manual",
                                                 stamp=dt.datetime(2026, 3, 31, 22, 15)))
    plant("T14", "Posted by a rarely seen user", entry(day(12, 18), user="intern"))
    plant("T15", "Unusual combination", entry(day(1, 22), ("9995", "1100", "Transfer to director", 0), 61234.56))
    plant("T18", "Very large for account", entry(day(11, 12), PATTERNS[7], 487213.65))

    entries.sort(key=lambda e: (e["date"], e["stamp"]))
    rows = []
    for n, e in enumerate(entries, 1):
        e["id"] = f"JV{n:05d}"
        common = [e["id"], e["date"].isoformat(), e["stamp"].strftime("%Y-%m-%d %H:%M:%S")]
        tail = [e["text"], e["user"], e["approver"], e["source"]]
        rows.append(common + [e["dr"], ACCOUNTS[e["dr"]], f"{e['amount']:.2f}", "0.00"] + tail)
        rows.append(common + [e["cr"], ACCOUNTS[e["cr"]], "0.00", f"{e['cr_amount']:.2f}"] + tail)
    key = [(code, e["id"], note) for code, note, e in planted]
    return rows, key


def main():
    OUT.mkdir(exist_ok=True)
    rows, key = generate()
    movement = {}
    for r in rows:
        movement[r[3]] = movement.get(r[3], 0) + round(float(r[5]) * 100) - round(float(r[6]) * 100)
    tb = [[code, ACCOUNTS[code], "0.00", f"{movement.get(code, 0) / 100:.2f}"] for code in sorted(ACCOUNTS)]
    for name, header, data in (("sample_ledger.csv", HEADER, rows),
                               ("answer_key.csv", ["Test", "Voucher No", "What was planted"], key),
                               ("sample_trial_balance.csv",
                                ["Account Code", "Account Name", "Opening Balance", "Closing Balance"], tb)):
        with open(OUT / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)
    print(f"Created {len(rows):,} ledger lines and {len(key)} planted exceptions in {OUT}")


if __name__ == "__main__":
    main()
