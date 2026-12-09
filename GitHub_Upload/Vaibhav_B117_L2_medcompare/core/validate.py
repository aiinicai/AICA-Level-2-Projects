"""Validation and confidence scoring.

Rules of the road: never silently guess. A plausibility failure only *suggests* a
corrected value; it never replaces the extracted one.
"""
from __future__ import annotations

from typing import Optional

from .models import Parameter, Report
from .parameters import ParamDef
from .settings import Settings


def plausibility_check(p: Parameter, pdef: Optional[ParamDef]) -> bool:
    """True when value (in canonical units) is within the plausible range. Sets notes/suggestion otherwise."""
    if pdef is None or p.value_std is None or pdef.plausible_min is None or pdef.plausible_max is None:
        return True
    lo, hi = pdef.plausible_min, pdef.plausible_max
    v = p.value_std
    if lo <= v <= hi:
        return True
    p.notes.append(f"Value {v:g} is outside the plausible range {lo:g}-{hi:g} for {pdef.name}: possible OCR slip or wrong unit.")
    for factor in (0.1, 10.0, 0.01, 100.0):
        cand = v * factor
        if lo <= cand <= hi:
            # candidate in the *printed* unit
            p.suggested_value = (p.value * factor) if p.value is not None else None
            p.notes.append(f"Possible lost or extra decimal point: check whether the value should be {p.suggested_value:g}.")
            break
    return False


def flag_mismatch(p: Parameter) -> bool:
    printed, computed = p.flag_printed, p.flag_computed
    if not printed or not computed:
        return False
    if printed == "C":
        return computed == "N"
    if printed in ("H", "L"):
        return computed in ("H", "L", "N") and printed != computed
    if printed == "A":
        return computed == "N"
    return False


def score_confidence(p: Parameter, pdef: Optional[ParamDef], base: float, repaired: bool, unit_missing: bool,
                     ref_ambiguous: bool, no_reference: bool, unit_incompatible: bool, unit_guessed: bool = False) -> float:
    c = base
    if unit_guessed:
        c *= 0.80
    if p.canonical is None:
        c *= 0.80
    elif p.match_method == "fuzzy":
        c *= max(0.5, p.match_score / 100.0)
    if repaired:
        c *= 0.80
    if unit_missing and pdef is not None and pdef.unit:
        c *= 0.90
    if unit_incompatible:
        c *= 0.70
    if ref_ambiguous:
        c *= 0.80
    if no_reference:
        c *= 0.95
    if not plausibility_check(p, pdef):
        c *= 0.55
    if flag_mismatch(p):
        c *= 0.80
        p.notes.append(f"The flag printed on the report ({p.flag_printed}) disagrees with the flag computed from the printed range ({p.flag_computed}).")
    return max(0.0, min(1.0, c))


def needs_review(p: Parameter, s: Settings) -> bool:
    return p.confidence < s.confidence_threshold


def validate_report(r: Report, s: Settings) -> None:
    """Report-level checks; sets status to Done / Needs review."""
    r.needs_review_count = sum(1 for p in r.parameters if needs_review(p, s))
    if not r.parameters and not r.narratives:
        r.warnings.append("No test values or impression text could be read from this report.")
        r.kind = "empty"
    if not r.patient.name:
        r.warnings.append("The patient name could not be found. Please enter it on the review screen.")
    elif r.patient.name_confidence < s.confidence_threshold:
        r.warnings.append("The patient name was found with low confidence. Please check it.")
    r.warnings.extend(r.dates.warnings)
    review = (
        r.needs_review_count > 0
        or not r.patient.name
        or r.patient.name_confidence < s.confidence_threshold
        or r.dates.used_source in ("missing", "metadata")
        or r.kind == "empty"
    )
    r.status = "Needs review" if review else "Done"
