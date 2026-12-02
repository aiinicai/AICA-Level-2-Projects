"""Generate a sample input workbook and master file in this folder.
Usage: python examples/make_sample.py"""
import csv
from pathlib import Path

import openpyxl

here = Path(__file__).parent

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Nov-2026"
ws.append(["Salary sheet - Nov 2026"])
ws.append(["Emp Code", "Employee Name", "Basic Salary", "HRA", "Special Pay", "Conveyance Allowance",
           "Days Present", "Staff Advance"])
for row in [
    (101, "Asha Verma", 30000, 12000, 8000, 0, 30, 0),
    (102, "Ravi Kumar", 12000, 4800, 1000, 1200, 26, 500),
    (103, "Meena Iyer", 9000, 3600, 0, 0, 30, 0),
    (104, "Sunil Das", 4000, 1000, 0, 0, 30, 0),
    (105, "Pooja Nair", 40000, 16000, 14000, 0, 15, 0),
    (106, "Karan Mehta", 150000, 60000, 90000, 0, 30, 0),
]:
    ws.append(list(row))
wb.save(here / "sample_input.xlsx")

cols = ["employee_code", "name", "pan", "doj", "dol", "regime", "uan", "pf_applicable", "pf_option", "eps_member",
        "esic_ip", "disability", "bank_account", "ifsc", "account_holder", "prev_income", "prev_tds",
        "ytd_gross", "ytd_tds", "ded_80c", "ded_other"]
rows = [
    [101, "Asha Verma", "ABCDE1234F", "2022-04-01", "", "NEW", "100000000001", "Y", "CEILING", "Y", "", "N",
     "111100001", "HDFC0001234", "Asha Verma", 0, 0, 350000, 0, 0, 0],
    [102, "Ravi Kumar", "BCDEF2345G", "2023-06-15", "", "NEW", "100000000002", "Y", "CEILING", "Y", "1234567890", "N",
     "111100002", "HDFC0001234", "Ravi Kumar", 0, 0, 0, 0, 0, 0],
    [103, "Meena Iyer", "CDEFG3456H", "2024-01-10", "", "OLD", "100000000003", "Y", "CEILING", "Y", "2345678901", "N",
     "111100003", "ICIC0000456", "Meena Iyer", 0, 0, 0, 0, 0, 0],
    [104, "Sunil Das", "", "2024-08-01", "", "NEW", "100000000004", "Y", "CEILING", "Y", "3456789012", "N",
     "111100004", "ICIC0000456", "Sunil Das", 0, 0, 0, 0, 0, 0],
    [105, "Pooja Nair", "DEFGH4567J", "2026-11-16", "", "NEW", "100000000005", "Y", "CEILING", "Y", "", "N",
     "111100005", "SBIN0000789", "Pooja Nair", 600000, 20000, 0, 0, 0, 0],
    [106, "Karan Mehta", "EFGHI5678K", "2019-02-01", "", "NEW", "100000000006", "Y", "ACTUAL", "Y", "", "N",
     "111100006", "SBIN0000789", "Karan Mehta", 0, 0, 2000000, 200000, 0, 0],
]
with open(here / "sample_master.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(cols)
    w.writerows(rows)
print("wrote sample_input.xlsx and sample_master.csv in", here)
