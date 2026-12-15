"""Create the synthetic salary registers used for the demo and the tests.

Every name, PAN, UAN, phone number and e-mail here is made up. PANs use the
fictitious 'AAAPZ' series, UANs the '100999' series, phones the '90000000xx'
series and e-mails the reserved example.com domain.

Run:  python sample_data/make_sample_data.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent

# (id, name, dept, doj, dob, type, pf, eps, higher, pay components for a full month, remarks, what it tests)
EMPLOYEES = [
    ("E001", "Raka Joshi", "Accounts", "01-06-2019", "14-02-1990", "Permanent", "Y", "Y", "N",
     dict(Basic=9000, HRA=6000, Conveyance=3000, LTA=2000), "", "50% rule: add-back Rs 1,000"),
    ("E002", "Punam JJkai", "Finance", "15-07-2004", "03-11-1978", "Permanent", "Y", "Y", "N",
     dict(Basic=30000, HRA=12000, Conveyance=3000, Special_Allowance=15000), "",
     "Wages above Rs 25,000 - capped; long service"),
    ("E003", "Anil Mehta", "Stores", "10-01-2023", "21-08-1994", "Permanent", "N", "N", "N",
     dict(Basic=17000, Special_Allowance=3000, HRA=4000), "", "Newly covered from 17-9-2026 (EPFO Q7 scenario A)"),
    ("E004", "Sneha Kulkarni", "HR", "01-04-2018", "09-09-1991", "Permanent", "Y", "N", "Y",
     dict(Basic=20000, HRA=8000), "", "Higher-wage member, EPS from 17-9-2026 (scenario B)"),
    ("E005", "Vikram Rao", "Sales", "01-08-2016", "30-12-1988", "Permanent", "Y", "Y", "N",
     dict(Basic=20000, HRA=5000), "", "Member capped at Rs 15,000 then Rs 20,000 (scenario C)"),
    ("E006", "Farhan Shaikh", "IT", "05-02-2020", "12-05-1987", "Permanent", "Y", "N", "N",
     dict(Basic=35000, HRA=10000, Special_Allowance=5000), "", "Above ceiling, not in EPS"),
    ("E007", "Suresh Pillai", "Admin", "01-03-2001", "18-06-1967", "Permanent", "Y", "Y", "N",
     dict(Basic=18000, HRA=7000), "", "Aged 58+ - no EPS"),
    ("E008", "Meera Iyer", "Projects", "01-05-2025", "25-01-1996", "Fixed-Term", "Y", "Y", "N",
     dict(Basic=10000, HRA=8000, Conveyance=4000), "", "Fixed-term: gratuity after 1 year; add-back"),
    ("E009", "Arjun Nair", "Accounts", "01-04-2022", "07-07-1995", "Permanent", "Y", "Y", "N",
     dict(Basic=15000, HRA=6000), "", "4 years 8 months - counted 5 years but not vested"),
    ("E010", "Kavita Deshmukh", "Front Office", "01-11-2024", "02-02-1999", "Permanent", "N", "N", "N",
     dict(Basic=12000, HRA=3000), "", "Not enrolled though within Rs 15,000 - past default"),
    ("E011", "Rohan Gupta", "Management", "01-09-2021", "11-11-1985", "Permanent", "N", "N", "N",
     dict(Basic=40000, HRA=15000), "", "Excluded employee above Rs 25,000"),
    ("E012", "Deepa Menon", "Quality", "15-03-2022", "19-04-1993", "Permanent", "N", "N", "N",
     dict(Basic=25000, HRA=5000), "", "Boundary: exactly Rs 25,000 - covered"),
    ("E013", "Imran Qureshi", "Quality", "15-03-2022", "23-10-1992", "Permanent", "N", "N", "N",
     dict(Basic=25001, HRA=5000), "", "Boundary: Rs 25,001 - excluded"),
    ("E014", "Pooja Bansal", "Sales", "01-01-2021", "06-03-1994", "Permanent", "Y", "Y", "N",
     dict(Basic=12000, HRA=6000, Conveyance=3000, Commission=9000), "", "Commission pushes add-back Rs 3,000"),
    ("E015", "Harish Patel", "Plant", "01-07-2017", "15-05-1983", "Permanent", "Y", "Y", "N",
     dict(Basic=11000, HRA=4400, Conveyance=1600, Overtime=6000), "", "Overtime pushes add-back Rs 500"),
    ("E016", "Lakshmi Narayanan", "Management", "01-04-1995", "01-01-1970", "Permanent", "N", "N", "N",
     dict(Basic=150000, HRA=60000, Special_Allowance=40000), "", "Gratuity capped at Rs 20 lakh"),
    ("E017", "Ganesh Yadav", "Plant", "20-09-2026", "10-10-2000", "Permanent", "Y", "Y", "N",
     dict(Basic=15000, HRA=5000), "", "Joined 20-9-2026 - paid days fall in period 2 only"),
    ("E018", "Nisha Verma", "Accounts", "01-12-2015", "28-02-1989", "Permanent", "Y", "Y", "N",
     dict(Basic=14000, DA=2000, HRA=6400, Conveyance=1600), "", "Basic + DA Rs 16,000 - capped under old rules"),
    ("E019", "Tarun Malhotra", "Sales", "01-06-2020", "31-03-1992", "Permanent", "Y", "Y", "N",
     dict(Basic=10000, HRA=5000, Conveyance=1500, LTA=2000, Statutory_Bonus=1500), "",
     "Excluded items exactly 50% - no add-back"),
    ("E020", "Ayesha Khan", "Legal", "01-02-2019", "16-08-1990", "Permanent", "Y", "Y", "N",
     dict(Basic=22000, HRA=8800),
     "Address change pending; reach Ayesha Khan on 9000000020 or ayesha.khan@example.com, PAN AAAPZ0020A",
     "Remarks contain personal data - used to show masking"),
]

COMPONENTS = ["Basic", "DA", "Special_Allowance", "HRA", "Conveyance", "LTA",
              "Overtime", "Commission", "Statutory_Bonus"]


def build(month: str) -> pd.DataFrame:
    rows = []
    for n, (eid, name, dept, doj, dob, etype, pfm, eps, higher, pay, remarks, test) in enumerate(EMPLOYEES, 1):
        row = {
            "Emp_ID": eid, "Employee_Name": name, "Department": dept,
            "Date_of_Joining": doj, "Date_of_Birth": dob, "Employment_Type": etype,
            "PF_Member": pfm, "EPS_Member": eps, "Higher_Wage_Contribution": higher,
            "PAN": f"AAAPZ{n:04d}A", "UAN": f"100999{n:06d}",
            "Mobile": f"90000000{n:02d}", "Email": f"{name.split()[0].lower()}@example.com",
        }
        factor = 1.0
        row["Paid_Days_P1"], row["Paid_Days_P2"] = "", ""
        if month == "sep" and eid == "E017":
            factor = 11 / 30                      # joined on 20 September
            row["Paid_Days_P1"], row["Paid_Days_P2"] = 0, 11
        for comp in COMPONENTS:
            row[comp] = round(pay.get(comp, 0) * factor, 2)
        row["Remarks"] = remarks
        row["Test_Case"] = test
        rows.append(row)
    frame = pd.DataFrame(rows)
    if month == "oct":
        frame = frame.drop(columns=["Paid_Days_P1", "Paid_Days_P2"])
    return frame


def main() -> None:
    for month, label in (("sep", "Sep_2026"), ("oct", "Oct_2026")):
        frame = build(month)
        # Test_Case is documentation for the demo; the app treats it as a note column.
        frame.to_excel(HERE / f"Salary_Register_{label}.xlsx", index=False)
        frame.to_csv(HERE / f"Salary_Register_{label}.csv", index=False)
    print("Sample registers written to", HERE)


if __name__ == "__main__":
    main()
