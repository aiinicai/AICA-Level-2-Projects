"""Fictitious demonstration data."""
from rules import SCHEMA

A, B, C, D, E = "22AAAFS1111A1Z5", "22AABCM2222B1Z3", "27AACCP3333C1Z1", "22AADFK4444D1Z9", "22AAEFR5555E1Z7"
RAW = {
    "books": [[A, "Sample Steel Traders", "SST/0101", "03-10-2026", 100000, 0, 9000, 9000],
              [A, "Sample Steel Traders", "SST/0118", "21-10-2026", 250000, 0, 22500, 22500],
              [B, "Demo Cement Pvt Ltd", "DC-552", "08-10-2026", 180000, 0, 25200, 25200],
              [C, "Pune Polymers (Sample)", "PP/26-27/077", "12-10-2026", 60000, 10800, 0, 0],
              [D, "Test Packaging Co", "TP-89", "15-10-2026", 42000, 0, 3780, 3780],
              [E, "Example Electricals", "EE/450", "18-10-2026", 35500, 0, 3195, 3195],
              [E, "Example Electricals", "EE-450", "18-10-2026", 35500, 0, 3195, 3195],
              [B, "Demo Cement Pvt Ltd", "DC-601", "28-10-2026", 90000, 0, 12600, 12600]],
    "gstr2b": [[A, "Sample Steel Traders", "SST-101", "03-10-2026", 100000, 0, 9000, 9000],
               [A, "Sample Steel Traders", "SST/0118", "21-10-2026", 250000, 0, 22500, 22500],
               [B, "Demo Cement Pvt Ltd", "DC-552", "08-10-2026", 160000, 0, 22400, 22400],
               [C, "Pune Polymers (Sample)", "77", "12-10-2026", 60000, 10800, 0, 0],
               [E, "Example Electricals", "EE/450", "18-10-2026", 35500, 0, 3195, 3195],
               [D, "Test Packaging Co", "TP-95", "30-10-2026", 15000, 0, 1350, 1350]],
    "msme": [["Shree Fabricators (Sample)", "Micro", "No", "SF/21", "01-08-2026", 0, 185000, ""],
             ["Demo Engineering Works", "Small", "No", "DEW-310", "10-09-2026", 45, 420000, "20-11-2026"],
             ["Sample Tools", "Micro", "No", "ST/77", "05-10-2026", 30, 96000, "28-10-2026"],
             ["Test Castings", "Small", "No", "TC-14", "20-10-2026", 60, 275000, ""],
             ["Example Print House", "Micro", "No", "EPH/9", "25-11-2026", 30, 38000, ""],
             ["Demo Traders", "Micro", "Yes", "DT/501", "02-08-2026", 30, 150000, ""],
             ["Large Supplies Ltd (Sample)", "Medium", "No", "LS-8", "01-09-2026", 45, 500000, ""]],
    "cash": [["02-11-2026", "Ramesh (sample vendor)", "payment", "cash", 8000, "No"],
             ["02-11-2026", "Ramesh (sample vendor)", "payment", "cash", 7500, "No"],
             ["04-11-2026", "Sample Roadlines", "payment", "cash", 32000, "Yes"],
             ["07-11-2026", "Demo Hardware", "payment", "cash", 10000, "No"],
             ["09-11-2026", "Walk-in customer A", "receipt", "cash", 120000, "No"],
             ["09-11-2026", "Walk-in customer A", "receipt", "cash", 95000, "No"],
             ["12-11-2026", "Director relative (sample)", "loan_accepted", "cash", 50000, "No"],
             ["18-11-2026", "Sample Financier", "loan_repaid", "cash", 20000, "No"],
             ["20-11-2026", "Test Stationers", "payment", "bank", 45000, "No"]],
    "tds": [["Sample Contractor", "Contract", 20000, "10-08-2026", "10-08-2026", "07-09-2026"],
            ["Demo Consultants", "Professional fees", 50000, "15-07-2026", "31-08-2026", "25-10-2026"],
            ["Example Landlord", "Rent", 36000, "30-09-2026", "30-09-2026", ""],
            ["Test Agency", "Commission", 8000, "20-10-2026", "", ""],
            ["Sample Architect", "Professional fees", 15000, "25-11-2026", "25-11-2026", ""]],
}


def sample(key):
    return [dict(zip(SCHEMA[key], row)) for row in RAW[key]]
