"""Suggest assessee, proceeding, case, folder and related notices. Suggestions only: a person approves."""
import re
from difflib import SequenceMatcher

from apps.cases.models import Case, Notice
from apps.masters.models import Assessee, AssesseeAlias, ProceedingType
from apps.vault.services import suggested_folder_path

_STOP = re.compile(r"\b(m/s|mr|mrs|ms|shri|smt|sri|the|and|&|pvt|private|ltd|limited|llp)\b\.?", re.I)


def norm_name(s):
    s = _STOP.sub(" ", (s or "").lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


def _ratio(a, b):
    return SequenceMatcher(None, norm_name(a), norm_name(b)).ratio()


def base_section(section):
    return re.sub(r"\(.*$", "", section or "").upper()


def find_assessee(fields):
    """Return (assessee or None, alternatives list, warnings list)."""
    warnings, alts = [], []
    pan = (fields.get("pan") or {}).get("value")
    name = (fields.get("name") or {}).get("value")
    if pan:
        a = Assessee.objects.filter(pan=pan, is_active=True).first()
        if a:
            if name and _ratio(name, a.name) < 0.6 and not any(_ratio(name, x.name) >= 0.6 for x in a.aliases.all()):
                warnings.append(f"PAN {pan} belongs to {a.name}, but the notice is addressed to '{name}'. Check the PAN.")
            return a, alts, warnings
        warnings.append(f"PAN {pan} on the notice is not in the assessee master.")
    if name:
        n = norm_name(name)
        scored = []
        for a in Assessee.objects.filter(is_active=True).only("id", "name", "pan"):
            r = _ratio(n, a.name)
            if r >= 0.8:
                scored.append((r, a.pk, a.name, a.pan))
        for al in AssesseeAlias.objects.select_related("assessee").filter(assessee__is_active=True):
            r = _ratio(n, al.name)
            if r >= 0.8:
                scored.append((r, al.assessee_id, al.assessee.name, al.assessee.pan))
        best = {}
        for r, pk, nm, p in sorted(scored, reverse=True):
            best.setdefault(pk, {"id": pk, "name": nm, "pan": p, "score": round(r, 2)})
        alts = list(best.values())[:5]
        if alts and pan is None and alts[0]["score"] >= 0.92 and (len(alts) == 1 or alts[1]["score"] < 0.92):
            return Assessee.objects.get(pk=alts[0]["id"]), alts[1:], warnings + ["Matched by name only; no PAN found."]
    return None, alts, warnings


def find_proceeding(section):
    if not section:
        return None
    s, b = section.upper(), base_section(section)
    for pt in ProceedingType.objects.filter(is_active=True).exclude(section_hints=""):
        hints = pt.hint_list()
        if s in hints:
            return pt
    for pt in ProceedingType.objects.filter(is_active=True).exclude(section_hints=""):
        if b in [base_section(h) for h in pt.hint_list()]:
            return pt
    return None


def period_label(fields):
    for key, label in (("assessment_year", "AY "), ("tax_year", "TY "), ("block_period", "Block ")):
        v = (fields.get(key) or {}).get("value")
        if v:
            return label + v
    return "No period"


def find_case(assessee, proceeding, fields):
    if not assessee:
        return None
    qs = Case.objects.filter(assessee=assessee, status=Case.OPEN)
    ay = (fields.get("assessment_year") or {}).get("value")
    ty = (fields.get("tax_year") or {}).get("value")
    if proceeding:
        qs_p = qs.filter(proceeding_type=proceeding)
        for cond in ({"assessment_year": ay} if ay else None, {"tax_year": ty} if ty else None):
            if cond and qs_p.filter(**cond).count() == 1:
                return qs_p.get(**cond)
        if not ay and not ty and qs_p.count() == 1:
            return qs_p.first()
    if ay and qs.filter(assessment_year=ay).count() == 1:
        return qs.get(assessment_year=ay)
    return None


def related_notices(assessee, fields):
    """Earlier notices this one may revise, correct, adjourn or duplicate."""
    out = []
    din = (fields.get("din") or {}).get("value")
    if din:
        for n in Notice.objects.filter(din=din).select_related("case"):
            out.append({"id": n.pk, "case_id": n.case_id, "restricted": n.case.is_restricted,
                        "why": "Same DIN as an existing notice (duplicate or revision?)"})
    section = (fields.get("section") or {}).get("value")
    ay = (fields.get("assessment_year") or {}).get("value")
    if assessee and section:
        qs = Notice.objects.filter(case__assessee=assessee, section__number__iexact=base_section(section)) | \
            Notice.objects.filter(case__assessee=assessee, section__number__iexact=section)
        if ay:
            qs = qs.filter(case__assessment_year=ay)
        for n in qs.distinct().select_related("case")[:5]:
            if all(r["id"] != n.pk for r in out):
                out.append({"id": n.pk, "case_id": n.case_id, "restricted": n.case.is_restricted,
                            "why": "Same assessee, section and year (possible revision, corrigendum or adjournment)"})
    return out


def suggest(fields):
    assessee, alts, warnings = find_assessee(fields)
    section = (fields.get("section") or {}).get("value")
    proceeding = find_proceeding(section)
    case = find_case(assessee, proceeding or (None), fields)
    if case and not proceeding:
        proceeding = case.proceeding_type
    related = related_notices(assessee, fields)
    folder = suggested_folder_path(assessee, period_label(fields), proceeding.code if proceeding else "Proceeding") \
        if assessee else ""
    if case and case.is_restricted:
        warnings.append("The suggested case is restricted.")
    return dict(assessee=assessee, alternatives=alts, proceeding=proceeding, case=case, related=related,
                folder=folder, warnings=warnings)
