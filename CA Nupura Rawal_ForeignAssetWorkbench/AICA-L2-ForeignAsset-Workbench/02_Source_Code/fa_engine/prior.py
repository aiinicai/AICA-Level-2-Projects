"""Previous years' return JSON (e-filing schema, also produced by return software such as Winman).

Only Schedule FA, the assessment year and two totals are read. Nothing is sent to any AI provider.
Key names follow the ITR-2 schema; a different year or form may differ, so missing keys are reported.
"""
import json
import re
from datetime import date

SECTIONS = {
    # key: (table, name field, id field)
    "DetailsForiegnBank": ("A1", "Bankname", "ForeignAccountNumber"),
    "DtlsForeignCustodialAcc": ("A2", "FinancialInstName", "AccountNumber"),
    "DtlsForeignEquityDebtInterest": ("A3", "NameOfEntity", None),
    "DtlsForeignCashValueInsurance": ("A4", "FinancialInstName", None),
    "DetailsFinancialInterest": ("B", "NameOfEntity", None),
    "DetailsImmovableProperty": ("C", "AddressOfProperty", "ZipCode"),
    "DetailsOthAssets": ("D", "NatureOfAsset", None),
    "DetailsOfAccntsHvngSigningAuth": ("E", "NameOfInstitution", "InstitutionAccountNumber"),
    "DetailsOfTrustOutIndiaTrustee": ("F", "NameOfTrust", None),
    "DetailsOfOthSourcesIncOutsideIndia": ("G", "NameOfPerson", None),
}


def _find(node, key):
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for child in node.values():
            found = _find(child, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for child in node:
            found = _find(child, key)
            if found is not None:
                return found
    return None


def parse_return(data):
    try:
        doc = json.loads(data.decode("utf-8-sig") if isinstance(data, bytes) else data)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError("This is not a readable JSON file. Winman's own data files are not supported; "
                         "use the ITR JSON generated for upload, or the one downloaded from the portal.") from exc
    ay = _find(doc, "AssessmentYear")
    if not re.fullmatch(r"20\d\d", str(ay or "")):
        raise ValueError("No AssessmentYear found. Is this an ITR JSON?")
    ay = int(ay)
    forms = [k for k in (doc.get("ITR") or {})] if isinstance(doc, dict) else []
    fa = _find(doc, "ScheduleFA")
    entries = []
    for key, (table, name, ident) in SECTIONS.items():
        for item in (fa or {}).get(key, []) or []:
            entries.append({"table": table, "name": str(item.get(name, "")), "id": str(item.get(ident, "") if ident else ""),
                            "date": str(item.get("InterestAcquiringDate") or item.get("DateOfAcq")
                                        or item.get("AccOpenDate") or ""),
                            "closing": item.get("ClosingBalance"), "raw": dict(item)})
    part = _find(doc, "PartB-TI") or {}
    tti = _find(doc, "PartB_TTI") or {}
    income = part.get("TotalIncome") if isinstance(part, dict) else None
    tax = _find(tti, "GrossTaxLiability")
    return {"ay": f"{ay}-{(ay + 1) % 100:02d}", "calendar_year": ay - 1, "form": forms[0] if forms else "ITR",
            "has_schedule_fa": fa is not None, "entries": entries, "total_income": income, "gross_tax": tax,
            "average_rate": round(tax / income, 4) if income and tax is not None else None}


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _current(profile):
    """(table, name, id, held since) for everything in this year's data."""
    out = []
    for a in profile.get("accounts", []):
        if a.get("table") in ("A1", "A2"):
            out.append((a["table"], a["institution"], a["account_no"], a.get("open_date", "")))
    if profile.get("foreign_immovable_property"):
        for p in profile.get("properties") or []:
            out.append(("C", p.get("address", ""), p.get("zip", ""), p.get("acquisition_date", "")))
    return out


def reconcile(profile, lots, returns):
    """Compare each earlier return with this year's holdings.

    lots: [(security name, acquisition date ISO)] from the A3 working.
    """
    findings = []

    def add(ay, level, table, item, text):
        findings.append({"Assessment year": ay, "Level": level, "Table": table, "Item": item, "Finding": text})

    current = _current(profile) + [("A3", name, "", d) for name, d in lots]
    for r in sorted(returns, key=lambda x: x["ay"]):
        cy_end = date(r["calendar_year"], 12, 31).isoformat()
        if not r["has_schedule_fa"]:
            if any(d and d <= cy_end for *_, d in current):
                add(r["ay"], "HIGH", "All", "Schedule FA", "No Schedule FA in this return although assets held now "
                    f"were already held by 31-12-{r['calendar_year']}.")
            continue
        seen = set()
        for table, name, ident, since in current:
            if not since or since > cy_end:
                continue
            match = [i for i, e in enumerate(r["entries"]) if e["table"] == table and
                     ((ident and _norm(e["id"]) == _norm(ident)) if table != "A3" else _norm(e["name"]) == _norm(name))]
            seen.update(match)
            key = (table, _norm(name if table == "A3" else ident))
            if not match and key not in seen:
                seen.add(key)
                add(r["ay"], "HIGH", table, name, f"Held since {since} but not found in the Schedule FA of this "
                    "return. Possible omission: check, and consider a revised return or FAST-DS.")
        for i, e in enumerate(r["entries"]):
            if i not in seen:
                add(r["ay"], "CHECK", e["table"], e["name"], "Reported in this return but not in this year's data. "
                    "Closed or sold, or is a statement missing? (An asset held on any day of 2025 must be reported.)")
    return findings


def reference_rows(returns):
    """Every Schedule FA entry of the returns read, flattened for display and copying."""
    rows = []
    for r in sorted(returns, key=lambda x: x["ay"]):
        for e in r["entries"]:
            row = {"Assessment year": r["ay"], "Table": e["table"]}
            row.update({k: ("" if v is None else str(v)) for k, v in e["raw"].items() if not isinstance(v, (dict, list))})
            rows.append(row)
    return rows


def copy_into_profile(profile, ret):
    """Add accounts, securities and property of one earlier return to the profile, skipping ones already there.

    Only identity details are copied. Currency, rent and cost are not in Schedule FA in the needed form,
    so those cells stay blank for the preparer. Returns (profile, number added, notes).
    """
    out = {**profile, "accounts": list(profile.get("accounts", [])), "securities": list(profile.get("securities", [])),
           "properties": list(profile.get("properties") or [])}
    added, notes = 0, []
    have = {_norm(a.get("account_no")) for a in out["accounts"]} | {_norm(a.get("institution")) for a in out["accounts"]}
    names = {_norm(x.get("name")) for x in out["securities"]}
    props = {_norm(x.get("address")) for x in out["properties"]}
    for e in ret["entries"]:
        raw, table = e["raw"], e["table"]
        code, country = str(raw.get("CountryCodeExcludingIndia", "")), str(raw.get("CountryName", "")).title()
        if table in ("A1", "A2"):
            if _norm(e["id"]) in have or _norm(e["name"]) in have:
                continue
            out["accounts"].append({"id": f"{table}-{len(out['accounts']) + 1}", "table": table, "institution": e["name"],
                                    "address": str(raw.get("Address", "")), "zip": str(raw.get("ZipCode", "")),
                                    "country": country, "country_code": code, "currency": "", "account_no": e["id"],
                                    "open_date": e["date"], "status": "Active"})
            added += 1
        elif table == "A3":
            if _norm(e["name"]) in names:
                continue
            out["securities"].append({"id": f"SEC-{len(out['securities']) + 1}", "name": e["name"],
                                      "address": str(raw.get("Address", "")), "zip": str(raw.get("ZipCode", "")),
                                      "nature": str(raw.get("Nature", "")), "country": country, "country_code": code})
            added += 1
        elif table == "C":
            if _norm(e["name"]) in props:
                continue
            out["properties"].append({"id": f"PROP-{len(out['properties']) + 1}", "address": e["name"],
                                      "zip": str(raw.get("ZipCode", "")), "country": country, "country_code": code,
                                      "currency": "", "ownership": "Direct", "acquisition_date": e["date"],
                                      "cost": "", "cost_inr": "", "use": "Let out", "loan_interest_fy": ""})
            out["foreign_immovable_property"] = True
            added += 1
        else:
            notes.append(f"Table {table} entry '{e['name']}' is not covered by this app: add it to the return by hand.")
    return out, added, notes
