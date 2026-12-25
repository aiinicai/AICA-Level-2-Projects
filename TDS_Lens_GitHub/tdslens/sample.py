"""
sample.py - builds the practice ledger. Every name, PAN and figure is invented.
PANs start with ZZZ so that nobody mistakes them for real ones. Mistakes are planted on purpose.
"""
import random
from datetime import date

import pandas as pd

CLIENT = "Suvarna Precision Components Pvt Ltd (fictional)"
MONTHS = [4, 5, 6, 7, 8, 9, 10, 11]


def build():
    rnd = random.Random(393)
    rows, v = [], [100]

    def add(d, party, pan, ledger, narr, amt, tds=0, dep="auto", sec="", decl="", cert=None):
        v[0] += 1
        if dep == "auto":
            m = d.month + 1
            dep = date(2026, m, rnd.choice([5, 6, 7])) if tds else None
        rows.append([d, f"PV-{v[0]}", party, pan, ledger, narr, amt, tds, dep, sec, decl, cert])

    for m in MONTHS:
        D = lambda day: date(2026, m, day)
        # correct and regular
        add(D(5), "Sahyadri Estates LLP", "ZZZFS1001A", "Rent", "Factory building rent for the month", 180000, 18000, sec="1009")
        add(D(28), "Kaveri Facility Services Pvt Ltd", "ZZZCK1002B", "Housekeeping", "Housekeeping charges for the month", 62000, 1240,
            sec="194C" if m < 7 else "1024")
        add(D(28), "Trinetra Security Services", "ZZZFT1003C", "Security Charges", "Security guard services monthly bill", 88000, 1760, sec="1024")
        add(D(15), "State Electricity Board", "", "Electricity", "Electricity bill payment", 146000 + 1000 * m)
        add(D(30), "Staff Salary", "", "Salary", "Salary for the month staff", 1240000)
        add(D(12), "Himgiri Steels Pvt Ltd", "ZZZCH1004D", "Purchases", "Purchase of steel coils raw material", 1150000,
            0 if m < 9 else 1150)                                         # crosses 50 lakh in August: missed there
        add(D(18), "Rajan Transport", "ZZZPR1005E", "Freight Outward", "Freight charges paid to transporter", 46000, 0, decl="Transporter")
    Dm = lambda m, d: date(2026, m, d)
    # 1. audit fee and old rate habit
    add(Dm(6, 20), "Meenakshi Rao & Associates", "ZZZFM1006F", "Audit Fees", "Statutory audit fee first instalment", 150000, 15000, sec="194J")
    add(Dm(9, 22), "Meenakshi Rao & Associates", "ZZZFM1006F", "Audit Fees", "Tax audit fees chartered accountant", 125000, 12500, sec="1027")
    # 2. legal fees never deducted
    add(Dm(5, 9), "Adv. Nikhil Barve", "ZZZPN1007G", "Legal Charges", "Legal fees advocate for high court matter", 45000)
    add(Dm(7, 14), "Adv. Nikhil Barve", "ZZZPN1007G", "Legal Charges", "Advocate appearance fee tribunal", 60000)
    add(Dm(10, 8), "Adv. Nikhil Barve", "ZZZPN1007G", "Legal Charges", "Legal opinion on lease dispute", 40000)
    # 3. professional fee deducted at the technical rate
    add(Dm(5, 25), "Vastushilp Architects", "ZZZFV1008H", "Professional Fees", "Architect fees for new building design", 320000, 6400, sec="1026")
    # 4. contractor below 30,000 each time, crosses 1,00,000
    for m, a in zip([4, 5, 6, 7, 9], [24000, 26000, 28000, 29000, 27000]):
        add(Dm(m, 10), "Balaji Electricals", "ZZZPB1009J", "Repairs", "Electrical installation work contract", a)
    # 5. no PAN contractor
    add(Dm(8, 6), "Shree Ganesh Painters", "", "Repairs to Building", "Painting work of factory shed", 140000, 1400, sec="1023")
    # 6. rent of machinery, missed
    add(Dm(7, 3), "Dakshin Cranes Pvt Ltd", "ZZZCD1010K", "Hire Charges", "Hire charges of crane", 90000)
    add(Dm(7, 24), "Dakshin Cranes Pvt Ltd", "ZZZCD1010K", "Hire Charges", "Crane hire charges for machine shifting", 45000)
    add(Dm(10, 5), "Dakshin Cranes Pvt Ltd", "ZZZCD1010K", "Hire Charges", "Hire charges of crane", 48000)
    # 7. commission: late deposit
    add(Dm(6, 30), "Orbit Sales Agency", "ZZZFO1011L", "Sales Commission", "Sales commission to agent", 210000, 4200, dep=Dm(8, 21), sec="1006")
    add(Dm(9, 30), "Orbit Sales Agency", "ZZZFO1011L", "Sales Commission", "Selling agent commission quarterly", 185000, 3700, sec="1006")
    # 8. director's fees: thought to have a threshold
    for m, t in zip([5, 8, 11], [0, 0, 2500]):
        add(Dm(m, 27), "Smt. Lata Deshmukh", "ZZZPL1012M", "Directors Fees", "Director sitting fees board meeting", 25000, t)
    # 9. interest on loan: deducted, not deposited
    add(Dm(9, 30), "Harish Mehta", "ZZZPH1013N", "Interest Paid", "Interest on unsecured loan", 240000, 24000, dep=None, sec="1022")
    add(Dm(9, 30), "Kamala Mehta", "ZZZPK1014P", "Interest Paid", "Interest on unsecured loan", 95000, 0, decl="Form 121")
    # 10. technical services
    add(Dm(8, 18), "Nimbus Tech Support Pvt Ltd", "ZZZCN1015Q", "Software Expenses", "Technical support for ERP system", 175000, 3500, sec="1026")
    add(Dm(10, 18), "Nimbus Tech Support Pvt Ltd", "ZZZCN1015Q", "Software Expenses", "Cloud hosting technical support service", 125000, 12500, sec="1027")
    # 11. dealer trip
    add(Dm(10, 25), "Pragati Machine Tools", "ZZZFP1016R", "Sales Promotion", "Foreign trip sponsored for dealers", 185000)
    # 12. foreign payment
    add(Dm(8, 11), "Bluepeak Software Inc", "", "Software Licence", "Remittance to US software vendor USD invoice", 410000)
    # 13. late deduction caught up later
    add(Dm(4, 22), "Utkarsh Consultants LLP", "ZZZFU1017S", "Consultancy", "Consultancy fee management consultant", 80000)
    add(Dm(7, 22), "Utkarsh Consultants LLP", "ZZZFU1017S", "Consultancy", "Consultancy fee management consultant", 80000, 16000, sec="1027")
    # 14. lower deduction certificate
    add(Dm(6, 12), "Varuna Infra Projects Ltd", "ZZZCV1018T", "Building WIP", "Civil construction work running bill", 1250000, 6250, sec="1024", cert=0.5)
    # 15. same PAN, two spellings
    add(Dm(5, 16), "Akshara Printers", "ZZZPA1019U", "Printing", "Printing of brochures and catalogues", 28000)
    add(Dm(8, 16), "Akshara Printers", "ZZZPA1019U", "Printing", "Printing of brochures and catalogues", 29500)
    add(Dm(10, 16), "Akshara Printing Works", "ZZZPA1019U", "Printing", "Printing of brochures and catalogues", 47000, 470, sec="1023")
    # 16. vague narrations for the Review Desk
    add(Dm(9, 8), "Iyer Narayan", "ZZZPI1020V", "Misc Expenses", "Being amount paid for representation before CIT(A)", 75000)
    add(Dm(10, 21), "Zenith Associates", "ZZZFZ1021W", "Office Expenses", "As per bill no 77", 64000)
    # 17. items with no TDS
    add(Dm(7, 7), "Bank of Example", "", "Bank Charges", "Bank charges", 12400)
    add(Dm(8, 20), "GST Department", "", "GST", "GST payment challan", 386000)
    add(Dm(9, 3), "Suraksha General Insurance", "ZZZCS1022X", "Insurance", "Insurance premium for vehicles", 68000)
    # 18. office rent below the monthly limit
    for m in (6, 7, 8):
        add(Dm(m, 4), "Rekha Kulkarni", "ZZZPK1023Y", "Rent", "Rent of branch office premises", 38000)
    # 19. brokerage
    add(Dm(6, 2), "Navkar Realty", "ZZZPN1024Z", "Brokerage", "Brokerage paid to property broker for leasing", 38000, 760, sec="1006")
    cols = ["Date", "Voucher No", "Party", "PAN", "Ledger", "Narration", "Amount", "TDS Deducted", "TDS Deposit Date",
            "Section Quoted", "Declaration", "Certificate Rate %"]
    return pd.DataFrame(rows, columns=cols).sort_values("Date", kind="stable").reset_index(drop=True)


FILED = {"Q1": date(2026, 7, 30), "Q2": date(2026, 11, 20)}      # Q2 was due on 31 October 2026
AS_ON = date(2026, 12, 24)
