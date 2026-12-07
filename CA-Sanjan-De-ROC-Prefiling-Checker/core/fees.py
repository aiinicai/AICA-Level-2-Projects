"""Estimated due date and MCA filing fee, driven by rules/fees.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "fees.yaml"


def load_rules(path: Path = RULES_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class FeeEstimate:
    form: str
    event_date: date | None
    due_date: date | None
    filing_date: date | None
    delay_days: int = 0
    normal_fee: float = 0
    additional_fee: float = 0
    ad_valorem_fee: float = 0
    notes: list[str] = field(default_factory=list)
    status: str = "on time"          # on time | delayed | not allowed | not applicable
    source: str = ""

    @property
    def total(self) -> float:
        return self.normal_fee + self.additional_fee + self.ad_valorem_fee


def normal_fee(rules: dict, nominal_capital: float | None, company_kind: str = "share") -> float:
    nf = rules["normal_fee"]
    if company_kind == "no_share":
        return nf["no_share_capital"]
    if company_kind == "foreign":
        return nf["foreign_company"]
    if nominal_capital is None:
        return nf["slabs"][-1]["fee"]          # conservative: highest slab
    cap = nominal_capital
    for s in nf["slabs"]:
        if s["upto"] is None or cap <= s["upto"]:
            return s["fee"]
    return nf["slabs"][-1]["fee"]


def due_date_for(form: str, event: date, rules: dict | None = None) -> date:
    rules = rules or load_rules()
    r = rules["forms"][form]
    if "fixed_due" in r:
        return date(event.year, r["fixed_due"]["month"], r["fixed_due"]["day"])
    if "half_year_due" in r:
        key = event.strftime("%m-%d")
        d = r["half_year_due"].get(key)
        if d:
            year = event.year if d["month"] > event.month else event.year + 1
            return date(year, d["month"], d["day"])
    return event + timedelta(days=r["time_limit_days"])


def estimate(form: str, event: date | None, filing: date | None, nominal_capital: float | None = None,
             small_or_opc: bool = False, amount_secured: float | None = None,
             company_kind: str = "share", rules: dict | None = None) -> FeeEstimate:
    rules = rules or load_rules()
    r = rules["forms"][form]
    est = FeeEstimate(form, event, None, filing, source=r.get("source", ""))
    if not event:
        est.status = "not applicable"
        est.notes.append(f"{r['event']} not found; due date cannot be computed.")
        return est
    est.due_date = due_date_for(form, event, rules)
    if r.get("no_fee"):
        est.notes.append("No filing fee is payable for this form.")
    else:
        est.normal_fee = normal_fee(rules, nominal_capital, company_kind)
        if nominal_capital is None and company_kind == "share":
            est.notes.append("Nominal share capital not entered: normal fee assumed at the highest slab (₹600).")
    filing = filing or date.today()
    est.filing_date = filing
    est.delay_days = max(0, (filing - est.due_date).days)
    if est.delay_days == 0:
        return est
    est.status = "delayed"
    if r.get("no_fee"):
        est.notes.append(f"Filed {est.delay_days} day(s) after the due date. No additional fee, "
                         "but delay is a non-compliance of the MCA order.")
        return est

    if form == "CHG-1":
        hard = r["hard_limit_days"]
        days_from_event = (filing - event).days
        if days_from_event > hard:
            est.status = "not allowed"
            est.notes.append(f"Filing is {days_from_event} days from creation/modification; "
                             f"the portal does not allow CHG-1 beyond {hard} days. "
                             "Condonation under section 87 would be required.")
            return est
        band = next(b for b in r["additional"] if est.delay_days <= b["upto_delay_days"])
        mult = band["small_or_opc_multiple"] if small_or_opc else band["others_multiple"]
        est.additional_fee = est.normal_fee * mult
        est.notes.append(f"Additional fee: {mult}x normal fee "
                         f"({'small company / OPC' if small_or_opc else 'other than small company / OPC'}).")
        if band["ad_valorem"]:
            av = r["ad_valorem"]["small_or_opc" if small_or_opc else "others"]
            if amount_secured:
                est.ad_valorem_fee = min(amount_secured * av["rate_pct"] / 100, av["cap"])
                est.notes.append(f"Ad valorem fee: {av['rate_pct']}% of amount secured, "
                                 f"capped at ₹{av['cap']:,}.")
            else:
                est.notes.append("Ad valorem fee applies but amount secured is not available.")
        return est

    ladder = rules[r["ladder"]] if isinstance(r.get("ladder"), str) else r.get("ladder")
    step = next(s for s in ladder if s["upto_days"] is None or est.delay_days <= s["upto_days"])
    est.additional_fee = est.normal_fee * step["multiple"]
    est.notes.append(f"Additional fee: {step['multiple']}x normal fee for a delay of {est.delay_days} day(s).")
    if form == "CHG-4" and (filing - event).days > 300:
        est.notes.append(r["note_beyond_300_days"])
    return est
