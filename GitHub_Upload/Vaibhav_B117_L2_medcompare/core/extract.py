"""Field extraction: RawRow -> Parameter (names, units, ranges, flags) and narrative impressions."""
from __future__ import annotations

import re
from typing import Optional

from . import ranges as rg
from .layout import Line, RawRow
from .models import Narrative, Parameter, Patient
from .parameters import ParameterDB, get_db
from .settings import Settings
from .units import conversion_for, is_known_unit, normalise_unit, repair_unit
from .validate import score_confidence


def recompute_derived(p: Parameter, patient: Patient, db: Optional[ParameterDB] = None) -> None:
    """(Re)compute range, flag and standardised values from the editable fields.

    Used on first build and again whenever the user edits a value on the review screen."""
    db = db or get_db()
    pdef = db.get(p.canonical)
    pr = rg.parse_range(p.ref_text, patient.sex, patient.age_years)
    if not (p.ref_low is not None or p.ref_high is not None) or p.ref_text:
        p.ref_low, p.ref_high, p.ref_low_inclusive, p.ref_high_inclusive = pr.low, pr.high, pr.low_inc, pr.high_inc
    p.ref_tiers = pr.tiers
    p.ref_note = pr.note
    if p.value is not None:
        p.flag_computed = rg.flag_for(p.value, p.operator, p.ref_low, p.ref_high, p.ref_low_inclusive, p.ref_high_inclusive)
    elif p.qualitative is not None and re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*", p.qualitative) and (p.ref_low is not None or p.ref_high is not None):
        a, b = (float(x) for x in re.findall(r"\d+(?:\.\d+)?", p.qualitative)[:2])
        inside = (p.ref_low is None or a >= p.ref_low) and (p.ref_high is None or b <= p.ref_high)
        p.flag_computed = "N" if inside else "A"
    elif p.qualitative is not None and pr.qual_ref:
        a = re.sub(r"[\s\-]", "", p.qualitative.lower())
        b = re.sub(r"[\s\-]", "", pr.qual_ref.lower())
        p.flag_computed = "N" if (a == b or (b in ("negative", "nil", "absent", "nonreactive", "notdetected", "normal") and a == b)) else "A"
    else:
        p.flag_computed = ""
    # standardised view
    p.value_std, p.unit_std, p.ref_low_std, p.ref_high_std = p.value, p.unit, p.ref_low, p.ref_high
    p.conversion_note = ""
    if pdef is not None and pdef.type == "numeric" and pdef.unit:
        conv = conversion_for(pdef.name, pdef.unit, p.unit)
        if conv.status in ("same", "unknown"):
            p.unit_std = pdef.unit
            if conv.status == "unknown" and pdef.unit != "ratio":
                p.conversion_note = conv.note
        elif conv.status == "converted":
            p.value_std, p.unit_std = conv.apply(p.value), pdef.unit
            p.ref_low_std, p.ref_high_std = conv.apply(p.ref_low), conv.apply(p.ref_high)
            p.conversion_note = conv.note
        else:
            p.value_std, p.unit_std, p.ref_low_std, p.ref_high_std = None, p.unit, None, None
            p.conversion_note = conv.note


def build_parameters(rows: list[RawRow], patient: Patient, source_file: str, settings: Settings,
                     db: Optional[ParameterDB] = None) -> list[Parameter]:
    db = db or get_db()
    out: list[Parameter] = []
    seen: dict[tuple[str, str, str], int] = {}
    for row in rows:
        unit = normalise_unit(row.unit_raw)
        m = db.match(row.raw_name, unit, row.panel)
        pdef = db.get(m.canonical)
        unit_guessed = False
        unit_notes: list[str] = []
        if pdef is not None and pdef.type == "numeric" and pdef.unit and row.value is not None and unit and not is_known_unit(unit):
            fixed = repair_unit(unit)
            if fixed:
                unit_notes.append(f"Unit '{unit}' was read as '{fixed}' (OCR noise); please check.")
                unit, unit_guessed = fixed, True
            else:
                unit_notes.append(f"The unit text '{unit}' could not be read; {pdef.unit} was assumed from the parameter dictionary. Please check.")
                unit, unit_guessed = pdef.unit, True
        p = Parameter(
            panel=row.panel, raw_name=row.raw_name, canonical=m.canonical,
            canonical_panel=pdef.panel if pdef else "", value=row.value, value_text=row.value_text,
            operator=row.operator, qualitative=row.qualitative, unit=unit, ref_text=row.ref_text,
            flag_printed=row.flag_printed, page=row.page, bbox=row.bbox, match_method=m.method, match_score=m.score,
            notes=list(row.notes) + unit_notes, source_file=source_file, report_critical=row.critical_printed,
        )
        if pdef is not None and pdef.type == "qualitative" and p.value is not None and p.qualitative is None:
            p.qualitative, p.value = p.value_text, None
        recompute_derived(p, patient, db)
        pr = rg.parse_range(p.ref_text, patient.sex, patient.age_years)
        unit_missing = (not unit) and p.value is not None and not (pdef is not None and pdef.unit in ("", "ratio"))
        conv_incomp = bool(p.conversion_note and "cannot be converted" in p.conversion_note)
        no_ref = not (p.ref_low is not None or p.ref_high is not None or pr.qual_ref or p.ref_tiers)
        p.confidence = score_confidence(p, pdef, row.conf, row.repaired, unit_missing, pr.ambiguous, no_ref, conv_incomp, unit_guessed)
        if pr.ambiguous:
            p.notes.append(pr.note)
        if p.ref_note:
            p.notes.append(p.ref_note) if p.ref_note not in p.notes else None
        key = (p.canonical or p.raw_name.lower(), p.value_text, p.unit)
        if key in seen:           # repeated row (e.g. a table repeated on the next page)
            continue
        seen[key] = len(out)
        p.row_id = len(out)
        out.append(p)
    # same parameter twice with different values: keep both, note it
    names: dict[str, list[Parameter]] = {}
    for p in out:
        if p.canonical:
            names.setdefault(p.canonical, []).append(p)
    for lst in names.values():
        if len(lst) > 1:
            for p in lst:
                p.notes.append("This parameter appears more than once on the report; the first value is used for comparison.")
    return out


# ---------------------------------------------------------------------------------------------
# Narrative reports (imaging, ECG)
# ---------------------------------------------------------------------------------------------

_MODALITY_RX = re.compile(
    r"\b(usg|ultrasound|ultrasonography|sonography|x[\s-]*ray|radiograph|mri|ct\s*scan|ct\b|ecg|ekg|2d\s*echo|echocardiograph\w*|"
    r"doppler|mammograph\w*|pet\s*ct|dexa|tmt|eeg|endoscopy|colonoscopy)\b", re.I)
_IMPRESSION_RX = re.compile(r"^\s*(impression|conclusion|opinion|final\s+impression|summary|interpretation)\s*[:\-–]?\s*(.*)$", re.I)
_FINDINGS_RX = re.compile(r"^\s*(findings?|observations?)\s*[:\-–]?\s*(.*)$", re.I)
_STOP_RX = re.compile(
    r"^\s*(findings?|advice|recommendation|recommended|note|notes|disclaimer|dr\.?\s|radiologist|sonologist|reported\s+by|end\s+of|"
    r"technique|clinical\s+history|comparison|signature|\*{3}|-{3}|page\s+\d|this\s+report|consultant|verified|electronically)", re.I)


def has_modality(lines: list[Line]) -> Optional[str]:
    for l in lines[:40]:
        m = _MODALITY_RX.search(l.text)
        if m:
            return l.text.strip()[:70]
    return None


def extract_narratives(lines: list[Line], page_sizes: dict[int, tuple[float, float]]) -> list[Narrative]:
    """Impression / Conclusion text, kept as text. Never compared numerically."""
    title = has_modality(lines) or "Report"
    out: list[Narrative] = []
    i = 0
    while i < len(lines):
        t = lines[i].text.strip()
        m = _IMPRESSION_RX.match(t)
        if m and (len(t) < 25 or ":" in t[:20] or not m.group(2) or m.group(1).lower() in ("impression", "conclusion", "opinion")):
            body = [m.group(2).strip()] if m.group(2).strip() else []
            first = lines[i]
            j = i + 1
            while j < len(lines) and len(body) < 14:
                tj = lines[j].text.strip()
                if lines[j].page != first.page and not body:
                    break
                if _STOP_RX.match(tj) or _IMPRESSION_RX.match(tj):
                    break
                if tj:
                    body.append(tj)
                j += 1
            text = re.sub(r"\s+", " ", " ".join(body)).strip()
            if text:
                pw, ph = page_sizes.get(first.page, (595.0, 842.0))
                last = lines[j - 1] if j - 1 > i else first
                bbox = (max(0.0, first.x0 / pw - 0.01), max(0.0, first.top / ph - 0.005),
                        min(1.0, max(l.x1 for l in lines[i:j]) / pw + 0.01), min(1.0, last.bottom / ph + 0.005))
                out.append(Narrative(title=title, text=text, page=first.page, bbox=bbox))
            i = j
            continue
        i += 1
    return out
