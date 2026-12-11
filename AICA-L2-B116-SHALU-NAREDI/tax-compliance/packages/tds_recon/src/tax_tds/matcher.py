from __future__ import annotations

from typing import Any

from rapidfuzz import fuzz

from tax_tds.models import ReconSeverity

DEFAULT_RATES: dict[str, float] = {
    "194A": 10.0,
    "194C": 1.0,
    "194J": 10.0,
    "194H": 5.0,
    "194I": 10.0,
}


def _key(pan: str | None, section: str | None, quarter: str | None, amount: float) -> str:
    return f"{pan}|{section}|{quarter}|{round(amount, 0)}"


def reconcile(
    ledger: list[dict[str, Any]],
    form_26as: list[dict[str, Any]],
    ais: list[dict[str, Any]],
    tis: list[dict[str, Any]],
    amount_tolerance: float = 5.0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    exceptions: list[dict[str, Any]] = []
    as_index: dict[str, list[dict[str, Any]]] = {}
    for row in form_26as:
        k = _key(row.get("deductor_pan"), row.get("section"), row.get("quarter"), row["amount"])
        as_index.setdefault(k, []).append(row)

    matched = 0
    for leg in ledger:
        if leg.get("amount", 0) == 0:
            continue
        k = _key(leg.get("deductor_pan"), leg.get("section"), leg.get("quarter"), leg["amount"])
        candidates = as_index.get(k, [])
        if candidates:
            matched += 1
            cand = candidates.pop(0)
            expected = DEFAULT_RATES.get(leg.get("section") or "", leg.get("rate") or 0)
            if leg.get("rate") and expected and abs(leg["rate"] - expected) > 0.5:
                exceptions.append(
                    {
                        "category": "rate_mismatch",
                        "severity": ReconSeverity.medium,
                        "description": f"Rate mismatch for {leg.get('deductor_name')} §{leg.get('section')}",
                        "ledger_ref": leg,
                        "external_ref": cand,
                        "suggested_action": "Verify PAN status and section applicability",
                    }
                )
        else:
            exceptions.append(
                {
                    "category": "missing_26as_credit",
                    "severity": ReconSeverity.high,
                    "description": f"TDS in books not found in 26AS: {leg.get('deductor_name')}",
                    "ledger_ref": leg,
                    "external_ref": {},
                    "suggested_action": "Request Form 16A / deductor correction",
                }
            )

    for k, remaining in as_index.items():
        for row in remaining:
            exceptions.append(
                {
                    "category": "missing_in_books",
                    "severity": ReconSeverity.high,
                    "description": f"26AS credit not in ledger: {row.get('deductor_name')}",
                    "ledger_ref": {},
                    "external_ref": row,
                    "suggested_action": "Book TDS credit or investigate duplicate PAN",
                }
            )

    interest_codes = {"SFT-016", "INT", "INTEREST"}
    for ais_row in ais:
        code = (ais_row.get("info_code") or "").upper()
        desc = (ais_row.get("description") or "").upper()
        is_interest = any(x in code or x in desc for x in interest_codes)
        if not is_interest:
            continue
        found = False
        for leg in ledger:
            if abs(leg.get("gross_amount", 0) - ais_row.get("amount", 0)) <= amount_tolerance:
                found = True
                break
        if not found and ais_row.get("amount", 0) > 0:
            exceptions.append(
                {
                    "category": "unreported_income_ais",
                    "severity": ReconSeverity.high,
                    "description": f"AIS interest/dividend not in books: {ais_row.get('reporter')}",
                    "ledger_ref": {},
                    "external_ref": ais_row,
                    "suggested_action": "Review provisional tax and book income",
                }
            )

    total_ledger = len([x for x in ledger if x.get("amount", 0) > 0])
    match_rate = (matched / total_ledger * 100) if total_ledger else 100.0
    summary = {
        "ledger_rows": total_ledger,
        "form_26as_rows": len(form_26as),
        "ais_rows": len(ais),
        "tis_rows": len(tis),
        "matched": matched,
        "match_rate_pct": round(match_rate, 2),
        "exception_count": len(exceptions),
        "missing_credit_total": sum(
            e["ledger_ref"].get("amount", 0)
            for e in exceptions
            if e["category"] == "missing_26as_credit"
        ),
    }
    return summary, exceptions


def export_workbook(summary: dict[str, Any], exceptions: list[dict[str, Any]]) -> bytes:
    import io

    import pandas as pd

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame([summary]).to_excel(w, sheet_name="Summary", index=False)
        pd.DataFrame(
            [
                {
                    "Category": e["category"],
                    "Severity": e["severity"].value if hasattr(e["severity"], "value") else e["severity"],
                    "Description": e["description"],
                    "Suggested Action": e.get("suggested_action"),
                }
                for e in exceptions
            ]
        ).to_excel(w, sheet_name="Exceptions", index=False)
    return buf.getvalue()