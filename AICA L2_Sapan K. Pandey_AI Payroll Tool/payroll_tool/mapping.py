"""Column mapping: deterministic synonym + fuzzy matching. Suggestions only;
a person must confirm the mapping before a run (no LLM, no AI in calculations)."""
import re
from difflib import SequenceMatcher

EARN_HEADS = ["basic", "da", "hra", "special_allowance", "conveyance", "incentive", "bonus"] + \
             [f"other_earning_{i}" for i in range(1, 6)]
DED_HEADS = [f"other_deduction_{i}" for i in range(1, 4)]
REQUIRED = ["employee_code", "employee_name", "basic", "days_worked"]

SYNONYMS = {
    "incentive": ["incentive", "incentives", "incentiveamount", "performanceincentive", "incentivebonus", "incentivesbonus"],
    "bonus": ["bonus", "bonusamount", "festivalbonus", "diwalibonus", "exgratia", "performancebonus"],
    "employee_code": ["employeecode", "empcode", "empid", "employeeid", "code", "employeeno", "empno", "ecode", "staffid"],
    "employee_name": ["employeename", "name", "empname", "nameofemployee", "staffname"],
    "days_worked": ["daysworked", "dayspresent", "paiddays", "workingdays", "attendance", "presentdays",
                    "daysattended", "noofdays", "dayspaid", "attendancedays", "totaldaysworked"],
    "basic": ["basic", "basicsalary", "basicpay", "basicwages"],
    "da": ["da", "dearnessallowance", "dearness"],
    "hra": ["hra", "houserentallowance", "houserent"],
    "special_allowance": ["specialallowance", "specialpay", "special", "spallowance", "splallowance", "specialallow"],
    "tds": ["tds", "tdsdeducted", "tdsamount", "incometax", "tdsdeduction", "itax", "taxdeducted"],
    "conveyance": ["conveyance", "conveyanceallowance", "transportallowance", "travelallowance"],
}
EARN_WORDS = ("allowance", "incentive", "bonus", "reimbursement", "arrear", "commission", "overtime", "ot")
DED_WORDS = ("advance", "recovery", "loan", "deduction", "fine", "penalty")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def suggest_mapping(headers):
    """Return list of dicts: header, canonical, confidence, status(auto|suggest|unmapped)."""
    cands = []
    for h in headers:
        n = norm(h)
        for canon, syns in SYNONYMS.items():
            best = 0.0
            for s in syns:
                sc = 1.0 if n == s else SequenceMatcher(None, n, s).ratio()
                best = max(best, sc)
            generic = any(w in n for w in EARN_WORDS + DED_WORDS)
            if best < 0.9 and generic and canon in EARN_HEADS:
                continue  # 'Night Allowance' must not be fuzzy-matched to a specific head
            if best >= 0.6:
                cands.append((best, h, canon))
    cands.sort(key=lambda x: -x[0])
    used_h, used_c, result = set(), set(), []
    for sc, h, canon in cands:
        if h in used_h or canon in used_c:
            continue
        used_h.add(h)
        used_c.add(canon)
        result.append({"header": h, "canonical": canon, "confidence": round(sc, 2),
                       "status": "auto" if sc >= 0.9 else "suggest"})
    e_i = d_i = 1
    for h in headers:
        if h in used_h:
            continue
        n = norm(h)
        canon = None
        if any(w in n for w in DED_WORDS) and d_i <= len(DED_HEADS):
            canon = f"other_deduction_{d_i}"
            d_i += 1
        elif any(w in n for w in EARN_WORDS) and e_i <= 5:
            canon = f"other_earning_{e_i}"
            e_i += 1
        if canon:
            result.append({"header": h, "canonical": canon, "confidence": 0.65, "status": "suggest"})
        else:
            result.append({"header": h, "canonical": None, "confidence": 0.0, "status": "unmapped"})
    order = {h: i for i, h in enumerate(headers)}
    result.sort(key=lambda r: order[r["header"]])
    return result


def mapping_file_content(suggestions):
    return {
        "confirmed": False,
        "note": "Review every row. Set canonical to null to ignore a column. Then set confirmed to true.",
        "mapping": {s["canonical"]: s["header"] for s in suggestions if s["canonical"]},
        "suggestions": suggestions,
    }


# ---------------------------------------------------------------- employee master mapping
MASTER_LABELS = {
    "employee_code": "Employee ID", "name": "Employee name", "pan": "PAN", "doj": "Date of joining", "designation": "Designation", "dob": "Date of birth", "sex": "Sex",
    "nationality": "Nationality", "dol": "Date of leaving", "uan": "UAN", "esic_ip": "ESIC IP number", "bank_account": "Bank account no.",
    "ifsc": "IFSC", "account_holder": "Account holder name", "regime": "Tax regime", "pf_applicable": "PF applicable",
    "pf_option": "PF option", "eps_member": "EPS member", "disability": "Disability", "prev_income": "Previous employer income",
    "prev_tds": "Previous employer TDS", "ytd_gross": "Opening YTD gross", "ytd_tds": "Opening YTD TDS",
    "ded_80c": "80C deduction", "ded_other": "Other deductions (old regime)", "basic": "Basic pay", "da": "Dearness allowance",
    "hra": "HRA", "special_allowance": "Special pay", "conveyance": "Conveyance",
}
MASTER_SYNONYMS = {
    "employee_code": ["employeeid", "employeecode", "empid", "empcode", "code", "employeeno", "empno", "ecode", "staffid"],
    "name": ["employeename", "name", "nameofemployee", "empname", "staffname"],
    "pan": ["pan", "panno", "pannumber", "panof employee", "employeepan"],
    "doj": ["dateofjoining", "doj", "joiningdate", "joindate", "dateofjoin"],
    "designation": ["designation", "employeedesignation", "post", "position", "jobtitle", "title", "rank"],
    "dob": ["dateofbirth", "dob", "birthdate", "dateofbirthofemployee", "bdate"],
    "sex": ["sex", "gender", "sexmalefemale", "malefemale"],
    "nationality": ["nationality", "nation", "citizenship", "countryofcitizenship"],
    "dol": ["dateofleaving", "dol", "leavingdate", "dateofexit", "exitdate", "resignationdate", "lastworkingday"],
    "uan": ["uan", "uannumber", "uanno"],
    "esic_ip": ["esicip", "esicno", "esicnumber", "ipnumber", "esic", "esicipnumber", "esicipno"],
    "bank_account": ["bankaccount", "bankaccountno", "accountnumber", "accountno", "bankacno", "bankaccnumber", "bank",
                     "bankaccountnumber", "acno"],
    "ifsc": ["ifsc", "ifsccode", "bankifsc"],
    "account_holder": ["accountholder", "accountholdername", "nameasperbank", "beneficiaryname"],
    "regime": ["taxregime", "regime", "incometaxregime"],
    "pf_applicable": ["pfapplicable", "pf", "pfapplicability"],
    "pf_option": ["pfoption"],
    "eps_member": ["epsmember", "eps"],
    "disability": ["disability", "disabled", "physicallyhandicapped"],
    "prev_income": ["previousemployerincome", "previousincome", "previnc", "prevemployerincome"],
    "prev_tds": ["previousemployertds", "previoustds", "prevtds"],
    "ytd_gross": ["openingytdgross", "ytdgross", "ytdgrossopening"],
    "ytd_tds": ["openingytdtds", "ytdtds", "ytdtdsopening"],
    "ded_80c": ["80c", "80cdeduction", "section80c", "ded80c"],
    "ded_other": ["otherdeductions", "otherdeductionsoldregime", "dedother", "chapterviadeductions"],
    "basic": ["basic", "basicsalary", "basicpay", "basicwages"],
    "da": ["da", "dearnessallowance", "dearness"],
    "hra": ["hra", "houserentallowance", "houserent"],
    "special_allowance": ["specialallowance", "specialpay", "special", "spallowance", "splallowance"],
    "conveyance": ["conveyance", "conveyanceallowance", "transportallowance", "travelallowance"],
}
MASTER_REQUIRED = ["employee_code", "name", "basic"]
SALARY_HEADS = ["basic", "da", "hra", "special_allowance", "conveyance"] + [f"other_earning_{i}" for i in range(1, 6)]


def suggest_master_mapping(headers):
    """Same idea as suggest_mapping, for the employee master file."""
    cands = []
    for h in headers:
        n = norm(h)
        generic = any(w in n for w in EARN_WORDS + DED_WORDS)
        for canon, syns in MASTER_SYNONYMS.items():
            best = max((1.0 if n == s else SequenceMatcher(None, n, s).ratio()) for s in syns)
            if best < 0.9 and generic and canon in SALARY_HEADS:
                continue
            if best >= 0.6:
                cands.append((best, h, canon))
    cands.sort(key=lambda x: -x[0])
    used_h, used_c, res = set(), set(), []
    for sc, h, canon in cands:
        if h in used_h or canon in used_c:
            continue
        used_h.add(h)
        used_c.add(canon)
        res.append({"header": h, "canonical": canon, "confidence": round(sc, 2)})
    e_i = 1
    for h in headers:
        if h in used_h:
            continue
        n = norm(h)
        if any(w in n for w in EARN_WORDS) and e_i <= 5:
            res.append({"header": h, "canonical": f"other_earning_{e_i}", "confidence": 0.65})
            e_i += 1
        else:
            res.append({"header": h, "canonical": None, "confidence": 0.0})
    order = {h: i for i, h in enumerate(headers)}
    res.sort(key=lambda r: order[r["header"]])
    return res
