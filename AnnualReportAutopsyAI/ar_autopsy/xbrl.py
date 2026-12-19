"""Read a SEBI/NSE financial-results XBRL file into annual figures (Rs crore)."""
import xml.etree.ElementTree as ET
from datetime import date

from . import config

XBRLI = "{http://www.xbrl.org/2003/instance}"
BANK_MARKERS = ("InterestEarned", "Advances", "Deposits")


class XBRLError(ValueError):
    pass


def parse(data: bytes) -> dict:
    if b"<!DOCTYPE" in data[:4000] or b"<!ENTITY" in data:
        raise XBRLError("XML with DTD/entity declarations is not accepted")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise XBRLError(f"Not a readable XBRL file: {e}") from e

    contexts = {}
    for ctx in root.findall(XBRLI + "context"):
        period = ctx.find(XBRLI + "period")
        if ctx.find(f".//{XBRLI}segment") is not None or ctx.find(f".//{XBRLI}scenario") is not None:
            continue  # dimensional breakdowns (segments etc.)
        get = lambda tag: (period.findtext(XBRLI + tag) or "").strip()
        contexts[ctx.get("id")] = (get("startDate"), get("endDate"), get("instant"))

    facts = [(el.tag.rsplit("}", 1)[-1], el.get("contextRef"), (el.text or "").strip())
             for el in root if el.get("contextRef")]
    meta = {}
    for name, _ctx, value in facts:
        if name in ("NameOfTheCompany", "Symbol", "ISIN", "DateOfEndOfFinancialYear",
                    "DateOfEndOfReportingPeriod", "NatureOfReportStandaloneConsolidated",
                    "WhetherResultsAreAuditedOrUnaudited",
                    "DeclarationOfUnmodifiedOpinionOrStatementOnImpactOfAuditQualification"):
            meta.setdefault(name, value)

    # NSE's filings before FY2025 put only the last quarter's dates on the year-to-date
    # context (and some never define it). The period each column declares is authoritative.
    periods = {c: (start, end) for c, (start, end, _i) in contexts.items() if start and end}
    declared: dict[str, dict] = {}
    for name, cid, value in facts:
        if name in ("DateOfStartOfReportingPeriod", "DateOfEndOfReportingPeriod"):
            declared.setdefault(cid, {})[name] = value
    for cid, d in declared.items():
        if len(d) == 2:
            periods[cid] = (d["DateOfStartOfReportingPeriod"], d["DateOfEndOfReportingPeriod"])

    # The full-year column is the one covering roughly twelve months.
    years = {}
    for cid, (start, end) in periods.items():
        try:
            days = (date.fromisoformat(end) - date.fromisoformat(start)).days
        except ValueError:
            continue
        if 350 <= days <= 380:
            years[cid] = end
    if not years:
        raise XBRLError("This filing has no twelve-month column (it is not a year-end result).")
    year_end = max(years.values())
    flow_ids = {c for c, e in years.items() if e == year_end}
    instant_ids = {c for c, (_s, _e, i) in contexts.items() if i == year_end}
    if "OneI" not in contexts:
        instant_ids.add("OneI")  # referenced but left undefined in FY2022-and-earlier files

    values = {}
    for name, cid, text in facts:
        wanted = ((cid in flow_ids and name in config.FLOW_FIELDS) or
                  (cid in instant_ids and name in config.BALANCE_FIELDS))
        if not wanted:
            continue
        try:
            num = float(text)
        except ValueError:
            continue
        values[name] = num if name == config.EPS_FIELD else round(num / 1e7, 2)

    names = {n for n, _c, _t in facts}
    return {
        "year": int(year_end[:4]),
        "year_end": year_end,
        "company": meta.get("NameOfTheCompany", ""),
        "symbol": meta.get("Symbol", ""),
        "isin": meta.get("ISIN", ""),
        "consolidated": meta.get("NatureOfReportStandaloneConsolidated", "").lower() == "consolidated",
        "audit_declaration": meta.get(
            "DeclarationOfUnmodifiedOpinionOrStatementOnImpactOfAuditQualification", ""),
        "bank_format": "RevenueFromOperations" not in names and any(m in names for m in BANK_MARKERS),
        "values": values,
    }
