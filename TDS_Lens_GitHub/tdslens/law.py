"""
law.py - the TDS law, written as data.

Every rate, threshold and payment code used by the app sits in this one file, so a
Chartered Accountant can check it against the Act without reading the program logic.

Sources (publications supplied for this project):
  ACT   - Income-tax Act, 2025 as amended by the Finance Act, 2026 (ICAI, May 2026 edition)
  RULES - Income-tax Rules, 2026 (ICAI). Payment codes are from the notes to Form 140.
Page numbers are the PRINTED page numbers of those two books.
"""
from dataclasses import dataclass
from datetime import date

TAX_YEAR_START = date(2026, 4, 1)      # section 536 / commencement of the 2025 Act


@dataclass(frozen=True)
class Nature:
    key: str            # internal key
    label: str          # what the user sees
    ref: str            # table reference in section 393
    old: str            # section of the 1961 Act
    basis: str          # how the threshold works (see engine.py)
    threshold: float    # threshold in rupees
    page: int           # printed page of the Act
    note: str = ""


NATURES = {n.key: n for n in [
    Nature("CONTRACT", "Contract / work", "393(1) Sl. 6(i)", "194C", "contract", 100000, 513,
           "₹30,000 for a single sum or ₹1,00,000 in aggregate. 1% if the contractor is an individual or HUF, 2% otherwise. "
           "Includes advertising, transport, catering and supply of manpower [s.402(47)]."),
    Nature("PROFESSIONAL", "Professional fees", "393(1) Sl. 6(iii).D(b)", "194J", "annual", 50000, 514,
           "Legal, medical, engineering, architecture, accountancy, technical consultancy, interior decoration, advertising profession [s.402(28)]."),
    Nature("TECHNICAL", "Technical services / call centre", "393(1) Sl. 6(iii).D(a)", "194J", "annual", 50000, 514,
           "Fees for technical services that are not professional services."),
    Nature("DIRECTOR", "Director's fees (not salary)", "393(1) Sl. 6(iii).D(b)", "194J(1)(ba)", "nil", 0, 514,
           "Sitting fees and commission to a director. No threshold."),
    Nature("COMMISSION", "Commission or brokerage", "393(1) Sl. 1(ii)", "194H", "annual", 20000, 509,
           "Other than insurance commission."),
    Nature("RENT_LB", "Rent - land, building, furniture", "393(1) Sl. 2(ii).D(b)", "194-I(b)", "monthly", 50000, 510,
           "Threshold is ₹50,000 for a month or part of a month."),
    Nature("RENT_PM", "Rent - plant, machinery, equipment", "393(1) Sl. 2(ii).D(a)", "194-I(a)", "monthly", 50000, 510,
           "Threshold is ₹50,000 for a month or part of a month."),
    Nature("INTEREST", "Interest (other than on securities)", "393(1) Sl. 5(iii)", "194A", "annual", 10000, 513,
           "Not deductible on interest paid to banks, insurers, LIC etc. [s.393(4) Sl. 7]. Rates in force: 10%."),
    Nature("GOODS", "Purchase of goods", "393(1) Sl. 8(ii)", "194Q", "excess", 5000000, 515,
           "0.1% only on the excess over ₹50 lakh, where the buyer's turnover in the preceding tax year exceeded ₹10 crore."),
    Nature("PARTNER", "Partner's remuneration / interest", "393(3) Sl. 7", "194T", "annual", 20000, 524,
           "Salary, remuneration, commission, bonus or interest paid or credited by a firm to its partner."),
    Nature("PERQUISITE", "Business benefit or perquisite", "393(1) Sl. 8(iv)", "194R", "annual", 20000, 515,
           "Benefit or perquisite arising from the recipient's business or profession."),
    Nature("SALARY", "Salary", "392", "192", "outside", 0, 507,
           "Computed on estimated total income under section 392. Outside the scope of this tool."),
    Nature("NON_RESIDENT", "Payment to a non-resident", "393(2)", "195", "outside", 0, 517,
           "Needs treaty and chargeability analysis. Sent to the Chartered Accountant for review."),
    Nature("NOT_LIABLE", "No TDS category", "-", "-", "none", 0, 0,
           "Taxes, bank charges, utilities, reimbursements at actuals and similar items."),
]}

# rate and payment code for each nature: (nature, payee is individual/HUF) -> (rate %, code)
_RATE = {
    "PROFESSIONAL": (10.0, "1027"), "TECHNICAL": (2.0, "1026"), "DIRECTOR": (10.0, "1028"),
    "COMMISSION": (2.0, "1006"), "RENT_LB": (10.0, "1009"), "RENT_PM": (2.0, "1008"),
    "INTEREST": (10.0, "1022"), "GOODS": (0.1, "1031"), "PARTNER": (10.0, "1067"),
    "PERQUISITE": (10.0, "1033"),
}


def rate_and_code(nature: str, payee_type: str):
    if nature == "CONTRACT":
        return (1.0, "1023") if payee_type in ("Individual", "HUF") else (2.0, "1024")
    return _RATE.get(nature, (0.0, "-"))


def rate_without_pan(nature: str, normal: float) -> float:
    """Section 397(2)(b)(i): higher of the normal rate and 20% (5% for goods)."""
    return max(normal, 5.0 if nature == "GOODS" else 20.0)


CONTRACT_SINGLE = 30000.0

# The 4th character of a PAN tells the status of its holder.
PAN_STATUS = {"P": "Individual", "H": "HUF", "C": "Company", "F": "Firm / LLP", "T": "Trust",
              "A": "AOP", "B": "BOI", "G": "Government", "L": "Local authority", "J": "Artificial juridical person"}

# Declaration keyword in the ledger -> natures it can cover
DECLARATIONS = {
    "TRANSPORTER": ("CONTRACT",),                       # s.393(4) Sl. 8
    "FORM121": ("RENT_LB", "RENT_PM", "INTEREST"),      # s.393(6), rule 211
}

# Rule 219(4): due dates of quarterly statements
QUARTERS = [
    ("Q1", "Apr - Jun", date(2026, 4, 1), date(2026, 6, 30), date(2026, 7, 31)),
    ("Q2", "Jul - Sep", date(2026, 7, 1), date(2026, 9, 30), date(2026, 10, 31)),
    ("Q3", "Oct - Dec", date(2026, 10, 1), date(2026, 12, 31), date(2027, 1, 31)),
    ("Q4", "Jan - Mar", date(2027, 1, 1), date(2027, 3, 31), date(2027, 5, 31)),
]


def deposit_due(deducted_on: date) -> date:
    """Rule 218(2): 7 days from the end of the month; 30 April for March."""
    if deducted_on.month == 3:
        return date(deducted_on.year, 4, 30)
    y, m = (deducted_on.year + 1, 1) if deducted_on.month == 12 else (deducted_on.year, deducted_on.month + 1)
    return date(y, m, 7)


# ---------------------------------------------------------------- navigator
# old section, nature, new reference, rate, threshold, code, form, Act page, checked by the engine?
NAVIGATOR = [
    ("192", "Salary", "392", "Average rate on estimated income", "Basic exemption", "See Form 138", "138", 507, "No"),
    ("192A", "Accumulated PF balance", "392(7)", "10%", "₹50,000 or more", "1004", "140", 508, "No"),
    ("193", "Interest on securities", "393(1) Sl. 5(i)", "10% (rates in force)", "₹10,000", "1019", "140", 512, "No"),
    ("194", "Dividend", "393(1) Sl. 7", "10%", "Nil; ₹10,000 for individuals if not in cash [393(4) Sl. 10]", "1029", "140", 515, "No"),
    ("194A", "Interest - bank, co-op bank, post office", "393(1) Sl. 5(ii)", "10% (rates in force)", "₹50,000; ₹1,00,000 for senior citizens", "1020 / 1021", "140", 512, "No"),
    ("194A", "Interest - other payers", "393(1) Sl. 5(iii)", "10% (rates in force)", "₹10,000", "1022", "140", 513, "Yes"),
    ("194B", "Lottery, puzzles, card games", "393(3) Sl. 1", "30% (rates in force)", "₹10,000 per transaction", "1058 / 1059", "140", 522, "No"),
    ("194BA", "Online games", "393(3) Sl. 2", "30% (rates in force)", "Net winnings", "1060 / 1061", "140", 522, "No"),
    ("194BB", "Horse race winnings", "393(3) Sl. 3", "30% (rates in force)", "₹10,000 per transaction", "1062", "140", 523, "No"),
    ("194C", "Contractor - individual or HUF", "393(1) Sl. 6(i).D(a)", "1%", "₹30,000 single; ₹1,00,000 aggregate", "1023", "140", 513, "Yes"),
    ("194C", "Contractor - others", "393(1) Sl. 6(i).D(b)", "2%", "₹30,000 single; ₹1,00,000 aggregate", "1024", "140", 513, "Yes"),
    ("194D", "Insurance commission", "393(1) Sl. 1(i)", "2% for non-companies (rates in force)", "₹20,000", "1005", "140", 509, "No"),
    ("194DA", "Life insurance policy", "393(1) Sl. 8(i)", "2% on income part", "₹1,00,000", "1030", "140", 515, "No"),
    ("194G", "Commission on lottery tickets", "393(3) Sl. 4", "2%", "₹20,000", "1063", "140", 523, "No"),
    ("194H", "Commission or brokerage", "393(1) Sl. 1(ii)", "2%", "₹20,000", "1006", "140", 509, "Yes"),
    ("194-I(a)", "Rent - plant, machinery, equipment", "393(1) Sl. 2(ii).D(a)", "2%", "₹50,000 per month", "1008", "140", 510, "Yes"),
    ("194-I(b)", "Rent - land, building, furniture", "393(1) Sl. 2(ii).D(b)", "10%", "₹50,000 per month", "1009", "140", 510, "Yes"),
    ("194-IA", "Purchase of immovable property", "393(1) Sl. 3(i)", "1%", "₹50 lakh or more", "See Form 141", "141", 510, "No"),
    ("194-IB", "Rent by individual / HUF not specified", "393(1) Sl. 2(i)", "2%", "₹50,000 per month", "See Form 141", "141", 510, "No"),
    ("194-IC", "Joint development agreement", "393(1) Sl. 3(ii)", "10%", "Nil", "1011", "140", 511, "No"),
    ("194J", "Technical services, call centre, film royalty", "393(1) Sl. 6(iii).D(a)", "2%", "₹50,000", "1026", "140", 514, "Yes"),
    ("194J", "Professional fees", "393(1) Sl. 6(iii).D(b)", "10%", "₹50,000", "1027", "140", 514, "Yes"),
    ("194J(1)(ba)", "Director's fees (not salary)", "393(1) Sl. 6(iii).D(b)", "10%", "Nil", "1028", "140", 514, "Yes"),
    ("194K", "Mutual fund units", "393(1) Sl. 4(i)", "10%", "₹10,000", "1013", "140", 511, "No"),
    ("194LA", "Compulsory acquisition", "393(1) Sl. 3(iii)", "10%", "₹5,00,000", "1012", "140", 511, "No"),
    ("194M", "Contract / fees / commission by individual or HUF", "393(1) Sl. 6(ii)", "2%", "₹50 lakh", "See Form 141", "141", 514, "No"),
    ("194N", "Cash withdrawal", "393(3) Sl. 5", "2%", "₹1 crore; ₹3 crore for co-op society", "1064 / 1065", "140", 523, "No"),
    ("194-O", "E-commerce participant", "393(1) Sl. 8(v)", "0.1%", "Nil; ₹5 lakh for individual or HUF [393(4) Sl. 11]", "1035", "140", 515, "No"),
    ("194Q", "Purchase of goods", "393(1) Sl. 8(ii)", "0.1% on the excess", "₹50 lakh; buyer turnover above ₹10 crore", "1031", "140", 515, "Yes"),
    ("194R", "Business benefit or perquisite", "393(1) Sl. 8(iv)", "10%", "₹20,000", "1033 / 1034", "140", 515, "Yes"),
    ("194S", "Virtual digital asset", "393(1) Sl. 8(vi)", "1%", "₹50,000 / ₹10,000 [393(4) Sl. 12]", "1037 / 1038", "140 / 141", 516, "No"),
    ("194T", "Partner's remuneration or interest", "393(3) Sl. 7", "10%", "₹20,000", "1067", "140", 524, "Yes"),
    ("195", "Non-residents - other sums", "393(2) Sl. 17", "Rates in force", "Nil", "1057", "144", 521, "No"),
]
NAV_COLUMNS = ["Old section (1961)", "Nature of payment", "New reference (2025)", "Rate", "Threshold",
               "Payment code", "Form", "Act page", "Checked by app"]

FORMS = [("24Q", "138", "Quarterly statement - salary"), ("26Q", "140", "Quarterly statement - residents"),
         ("27Q", "144", "Quarterly statement - non-residents"), ("26QB / QC / QD / QE", "141", "Challan-cum-statement"),
         ("16A", "131", "TDS certificate - other than salary"), ("15G / 15H", "121", "Declaration for no deduction"),
         ("26A", "149", "Accountant's certificate u/s 398(2)")]

COMPLIANCE = [
    ("Interest - late deduction", "201(1A)(i)", "398(3)(a)(i)", "1% per month or part of a month"),
    ("Interest - late payment", "201(1A)(ii)", "398(3)(a)(ii)", "1.5% per month or part of a month"),
    ("Late fee - quarterly statement", "234E", "427(1), (2)", "₹200 per day, limited to the tax"),
    ("Disallowance - resident payee", "40(a)(ia)", "35(b)(i)", "30% of the sum"),
    ("Rate when PAN is missing", "206AA", "397(2)(b)(i)", "Higher of normal rate and 20% (5% for goods)"),
    ("Penalty - failure to deduct", "271C", "448", "Up to the tax not deducted"),
    ("Payee has paid the tax", "201(1) proviso", "398(2)", "Not in default; Form 149"),
]
