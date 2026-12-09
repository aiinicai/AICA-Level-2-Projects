"""Synthetic report generator (reportlab) with a ground-truth JSON beside every PDF.

No real patient data anywhere: every name, ID and value below is invented.
Usage:  python -m tests.make_fixtures OUT_DIR [--scans N]
"""
from __future__ import annotations

import datetime as dt
import io
import json
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.lib import pdfencrypt

PW, PH = A4
TEST_PASSWORD = "test1234"

# ----------------------------------------------------------------------------------------------
# Parameter specs
# ----------------------------------------------------------------------------------------------


@dataclass
class Spec:
    canon: str
    names: tuple[str, str, str]          # printed name in layouts A, B, C
    unit: str
    lo: Optional[float] = None
    hi: Optional[float] = None
    dec: int = 1
    lo_inc: bool = True
    hi_inc: bool = True
    sex_ranges: dict[str, tuple[float, float]] = field(default_factory=dict)
    tier_text: Optional[list[str]] = None          # printed tier lines (primary tier first)
    ref_override: Optional[str] = None             # printed text when not a plain low-high
    qual: Optional[str] = None                     # qualitative expected value
    qual_options: tuple[str, ...] = ()
    alt_unit: Optional[tuple[str, float, str]] = None   # (printed unit, factor value_printed = std / factor, ref style)
    micro: bool = False


def S(canon, names, unit, lo=None, hi=None, dec=1, **kw):
    if isinstance(names, str):
        names = (names, names, names)
    return Spec(canon, names, unit, lo, hi, dec, **kw)


PANELS: dict[str, tuple[str, list[Spec]]] = {
    "CBC": ("COMPLETE BLOOD COUNT (CBC)", [
        S("Haemoglobin", ("Haemoglobin (Hb)", "Hb", "Hemoglobin"), "g/dL", 13.0, 17.0, 1, sex_ranges={"F": (12.0, 15.0)}),
        S("Total RBC Count", ("Total RBC Count", "RBC Count", "RBC Count"), "10^6/µL", 4.5, 5.5, 2, sex_ranges={"F": (3.8, 4.8)}),
        S("Packed Cell Volume", ("Packed Cell Volume (PCV)", "PCV", "Haematocrit (PCV)"), "%", 40.0, 50.0, 1, sex_ranges={"F": (36.0, 46.0)}),
        S("MCV", ("MCV", "MCV", "Mean Corpuscular Volume (MCV)"), "fL", 83.0, 101.0, 1),
        S("MCH", ("MCH", "MCH", "Mean Corpuscular Haemoglobin (MCH)"), "pg", 27.0, 32.0, 1),
        S("MCHC", ("MCHC", "MCHC", "Mean Corpuscular Haemoglobin Concentration (MCHC)"), "g/dL", 31.5, 34.5, 1),
        S("RDW-CV", ("RDW-CV", "RDW", "Red Cell Distribution Width (RDW-CV)"), "%", 11.6, 14.0, 1),
        S("Total Leucocyte Count", ("Total Leucocyte Count (TLC)", "Total WBC Count", "Total Leukocyte Count"), "10^3/µL", 4.0, 11.0, 2, alt_unit=("/cumm", 1000.0, "int")),
        S("Neutrophils", ("Neutrophils", "Neutrophils", "Neutrophils"), "%", 40.0, 80.0, 0),
        S("Lymphocytes", ("Lymphocytes", "Lymphocytes", "Lymphocytes"), "%", 20.0, 40.0, 0),
        S("Monocytes", ("Monocytes", "Monocytes", "Monocytes"), "%", 2.0, 10.0, 0),
        S("Eosinophils", ("Eosinophils", "Eosinophils", "Eosinophils"), "%", 1.0, 6.0, 0),
        S("Platelet Count", ("Platelet Count", "Platelet Count", "Platelet Count"), "10^3/µL", 150.0, 410.0, 0, alt_unit=("lakhs/cumm", 100.0, "lakh")),
    ]),
    "LIVER": ("LIVER FUNCTION TEST (LFT)", [
        S("Total Bilirubin", ("Bilirubin Total", "Total Bilirubin", "Bilirubin, Total"), "mg/dL", 0.3, 1.2, 2),
        S("Direct Bilirubin", ("Bilirubin Direct", "Direct Bilirubin", "Bilirubin, Direct"), "mg/dL", 0.0, 0.3, 2),
        S("Indirect Bilirubin", ("Bilirubin Indirect", "Indirect Bilirubin", "Bilirubin, Indirect"), "mg/dL", 0.2, 0.9, 2),
        S("SGOT (AST)", ("SGOT (AST)", "SGOT", "Aspartate Aminotransferase (AST/SGOT)"), "U/L", 5.0, 40.0, 0),
        S("SGPT (ALT)", ("SGPT (ALT)", "SGPT", "Alanine Aminotransferase (ALT/SGPT)"), "U/L", 5.0, 45.0, 0),
        S("Alkaline Phosphatase", ("Alkaline Phosphatase (ALP)", "ALP", "Alkaline Phosphatase"), "U/L", 44.0, 147.0, 0),
        S("Total Protein", ("Total Protein", "Total Protein", "Total Protein"), "g/dL", 6.0, 8.3, 1),
        S("Albumin", ("Albumin", "Albumin", "Albumin"), "g/dL", 3.5, 5.2, 1),
        S("Globulin", ("Globulin", "Globulin", "Globulin"), "g/dL", 2.0, 3.5, 1),
        S("GGT", ("Gamma GT (GGT)", "GGT", "Gamma Glutamyl Transferase (GGT)"), "U/L", 8.0, 61.0, 0),
    ]),
    "KIDNEY": ("KIDNEY FUNCTION TEST (KFT)", [
        S("Urea", ("Blood Urea", "Urea", "Urea"), "mg/dL", 15.0, 45.0, 0),
        S("Creatinine", ("Serum Creatinine", "Creatinine", "Creatinine"), "mg/dL", 0.7, 1.3, 2, alt_unit=("µmol/L", 0.011312, "int")),
        S("BUN", ("Blood Urea Nitrogen (BUN)", "BUN", "BUN"), "mg/dL", 7.0, 20.0, 0),
        S("Uric Acid", ("Uric Acid", "Uric Acid", "Uric Acid"), "mg/dL", 3.5, 7.2, 1),
        S("Sodium", ("Sodium", "Sodium (Na)", "Sodium"), "mEq/L", 135.0, 145.0, 0),
        S("Potassium", ("Potassium", "Potassium (K)", "Potassium"), "mEq/L", 3.5, 5.1, 1),
        S("Chloride", ("Chloride", "Chloride (Cl)", "Chloride"), "mEq/L", 98.0, 107.0, 0),
        S("Calcium", ("Calcium", "Calcium", "Calcium, Total"), "mg/dL", 8.6, 10.2, 1),
    ]),
    "LIPID": ("LIPID PROFILE", [
        S("Total Cholesterol", ("Total Cholesterol", "Cholesterol Total", "Cholesterol, Total"), "mg/dL", None, 200.0, 0, hi_inc=False,
          tier_text=["Desirable: < 200", "Borderline High: 200 - 239", "High: >= 240"]),
        S("Triglycerides", ("Triglycerides", "Triglycerides", "Triglycerides"), "mg/dL", None, 150.0, 0, hi_inc=False,
          tier_text=["Normal: < 150", "Borderline High: 150 - 199", "High: 200 - 499"]),
        S("HDL Cholesterol", ("HDL Cholesterol", "HDL Cholesterol", "HDL Cholesterol"), "mg/dL", 40.0, None, 0, lo_inc=False, ref_override="> 40"),
        S("LDL Cholesterol", ("LDL Cholesterol", "LDL Cholesterol", "LDL Cholesterol"), "mg/dL", None, 100.0, 0, hi_inc=False,
          tier_text=["Optimal: < 100", "Near Optimal: 100 - 129", "Borderline High: 130 - 159"]),
        S("VLDL Cholesterol", ("VLDL Cholesterol", "VLDL Cholesterol", "VLDL Cholesterol"), "mg/dL", 5.0, 40.0, 0),
        S("Total Cholesterol/HDL Ratio", ("Total Cholesterol/HDL Ratio", "TC/HDL Ratio", "Chol/HDL Ratio"), "ratio", None, 5.0, 1, ref_override="Up to 5.0"),
    ]),
    "THYROID": ("THYROID PROFILE", [
        S("Total T3", ("Total T3", "T3, Total", "Triiodothyronine (T3), Total"), "ng/dL", 80.0, 200.0, 0),
        S("Total T4", ("Total T4", "T4, Total", "Thyroxine (T4), Total"), "µg/dL", 5.1, 14.1, 1),
        S("TSH", ("TSH (Ultrasensitive)", "TSH", "Thyroid Stimulating Hormone (TSH)"), "µIU/mL", 0.4, 4.0, 2),
    ]),
    "HBA1C": ("GLYCOSYLATED HAEMOGLOBIN & GLUCOSE", [
        S("HbA1c", ("HbA1c (Glycosylated Hb)", "Glycosylated Haemoglobin (HbA1c)", "HbA1c"), "%", 4.0, 5.6, 1),
        S("Fasting Glucose", ("Fasting Blood Sugar", "Glucose Fasting", "Glucose, Fasting"), "mg/dL", 70.0, 100.0, 0, alt_unit=("mmol/L", 18.016, "dec")),
        S("Estimated Average Glucose", ("Estimated Average Glucose (eAG)", "eAG", "Estimated Average Glucose"), "mg/dL", 68.0, 114.0, 0),
    ]),
    "VITAMINS": ("VITAMINS", [
        S("Vitamin D (25-OH)", ("25-OH Vitamin D (Total)", "Vitamin D, 25 Hydroxy", "Vitamin D 25-Hydroxy"), "ng/mL", 30.0, 100.0, 1,
          tier_text=["Deficient: < 20", "Insufficient: 20 - 29", "Sufficient: 30 - 100"]),
        S("Vitamin B12", ("Vitamin B12", "Vitamin B12 (Cyanocobalamin)", "Vitamin B12"), "pg/mL", 211.0, 911.0, 0),
        S("Folate", ("Folate (Vitamin B9)", "Folic Acid", "Folate"), "ng/mL", 3.0, 17.0, 1),
    ]),
    "URINE": ("URINE ROUTINE EXAMINATION", [
        S("Urine Colour", ("Colour", "Colour", "Colour"), "", qual="Pale Yellow", qual_options=("Pale Yellow", "Yellow", "Dark Yellow"), ref_override="Pale Yellow"),
        S("Urine Appearance", ("Appearance", "Appearance", "Appearance"), "", qual="Clear", qual_options=("Clear", "Hazy", "Turbid"), ref_override="Clear"),
        S("Urine Specific Gravity", ("Specific Gravity", "Specific Gravity", "Specific Gravity"), "", 1.005, 1.030, 3),
        S("Urine pH", ("Reaction (pH)", "pH", "pH"), "", 4.6, 8.0, 1),
        S("Urine Protein", ("Protein", "Protein", "Protein"), "", qual="Negative", qual_options=("Negative", "Trace", "1+", "2+"), ref_override="Negative"),
        S("Urine Glucose", ("Glucose", "Glucose", "Glucose"), "", qual="Negative", qual_options=("Negative", "Trace", "1+"), ref_override="Negative"),
        S("Urine Ketones", ("Ketones", "Ketones", "Ketones"), "", qual="Negative", qual_options=("Negative", "Trace"), ref_override="Negative"),
        S("Urine Pus Cells", ("Pus Cells", "Pus Cells", "Pus Cells"), "/hpf", 0.0, 5.0, 0, micro=True, ref_override="0 - 5"),
    ]),
}


# ----------------------------------------------------------------------------------------------
# Patients, names and dates
# ----------------------------------------------------------------------------------------------

@dataclass
class Person:
    printed: str       # as printed on the report
    expected: str      # normalised expected result
    age: float
    age_text: str      # printed age
    sex: str
    pid: str


PEOPLE = {
    "rahul_a": Person("Mr. RAHUL SHARMA", "Rahul Sharma", 45, "45 Years", "M", "AP2401123"),
    "rahul_b": Person("Rahul Sharma", "Rahul Sharma", 45, "45 Y", "M", "AP2401123"),
    "rahul_c": Person("SHARMA RAHUL K", "Sharma Rahul K", 45, "45 Yrs", "M", "AP2401123"),
    "priya": Person("Mrs. Priya Nair", "Priya Nair", 38, "38 Years", "F", "AP2455871"),
    "fatima": Person("Ms. Fatima Khan", "Fatima Khan", 29, "29 Y", "F", "AP2461207"),
    "aarav": Person("Master Aarav Gupta", "Aarav Gupta", 8, "8 Years", "M", "AP2470019"),
    "suresh": Person("Mr. SURESH BABU REDDY", "Suresh Babu Reddy", 62, "62 Years", "M", "AP2480331"),
    "amit": Person("Mr. Amit Verma", "Amit Verma", 51, "51 Years", "M", "AP2490415"),
}

LABS = {
    "A": "AROGYA PATH LABS",
    "B": "SANJEEVANI DIAGNOSTICS & HEALTHCARE",
    "C": "METRO REFERENCE LABORATORY",
}
DATE_FMTS = {"A": "%d/%m/%Y %H:%M", "B": "%d-%b-%Y %H:%M", "C": "%d.%m.%Y"}


def fmt_date(d: dt.datetime, f: str) -> str:
    return d.strftime(f)


@dataclass
class Case:
    case_id: str
    layout: str                      # "A" | "B" | "C"
    panels: list[str]
    person: Person
    collected: dt.datetime
    seed: int = 1
    date_fmt: Optional[str] = None
    report_fmt: Optional[str] = None
    abnormal_rate: float = 0.30
    narrative: Optional[dict] = None
    force: dict[str, float] = field(default_factory=dict)   # canon -> value to force (std units)


# ----------------------------------------------------------------------------------------------
# Value generation and ground truth
# ----------------------------------------------------------------------------------------------

def _round(v: float, dec: int) -> float:
    return round(v, dec) if dec > 0 else float(round(v))


def _fmt_num(v: float, dec: int) -> str:
    return f"{v:.{dec}f}" if dec > 0 else f"{int(round(v))}"


def _range_for(spec: Spec, sex: str) -> tuple[Optional[float], Optional[float]]:
    if sex in spec.sex_ranges:
        return spec.sex_ranges[sex]
    return spec.lo, spec.hi


def gen_value(spec: Spec, sex: str, rng: random.Random, abnormal_rate: float) -> float:
    lo, hi = _range_for(spec, sex)
    r = rng.random()
    if lo is not None and hi is not None:
        span = hi - lo
        if r < abnormal_rate / 2:
            v = hi + span * rng.uniform(0.08, 0.7)
        elif r < abnormal_rate:
            v = lo - span * rng.uniform(0.08, 0.35)
        else:
            v = rng.uniform(lo + 0.1 * span, hi - 0.1 * span)
    elif hi is not None:
        v = hi * rng.uniform(1.05, 1.6) if r < abnormal_rate else hi * rng.uniform(0.45, 0.93)
    else:
        v = lo * rng.uniform(0.5, 0.92) if r < abnormal_rate else lo * rng.uniform(1.1, 1.6)       # type: ignore[operator]
    return max(v, 0.0)


def truth_flag(v: float, lo, hi, lo_inc, hi_inc) -> str:
    if hi is not None and (v > hi or (v == hi and not hi_inc)):
        return "H"
    if lo is not None and (v < lo or (v == lo and not lo_inc)):
        return "L"
    return "N"


def build_rows(case: Case) -> list[dict]:
    """Rows to print + ground truth. Each row: dict(kind=..., ...)."""
    rng = random.Random(case.seed)
    L = case.layout
    rows: list[dict] = []
    sex = case.person.sex
    for pk in case.panels:
        title, specs = PANELS[pk]
        rows.append({"kind": "section", "text": title})
        for sp in specs:
            name = sp.names["ABC".index(L)]
            row = {"kind": "param", "spec": sp, "name": name, "panel_printed": title}
            if sp.qual is not None:
                val = rng.choice(sp.qual_options) if rng.random() < case.abnormal_rate else sp.qual
                row.update(value_text=val, value=None, unit="", ref_text=sp.ref_override or "", flag_truth="N" if val == sp.qual else "A",
                           value_std=None, unit_std="", printed_flag="" if val == sp.qual else "")
                row["qualitative"] = val
                rows.append(row)
                continue
            lo, hi = _range_for(sp, sex)
            v = case.force.get(sp.canon)
            if v is None:
                v = gen_value(sp, sex, rng, case.abnormal_rate)
            if sp.micro:
                a = rng.choice([0, 1, 2, 3])
                b = a + rng.choice([1, 2])
                row.update(value_text=f"{a}-{b}", value=None, unit="/hpf", ref_text=sp.ref_override, qualitative=f"{a}-{b}",
                           flag_truth="N" if b <= 5 else "A", value_std=None, unit_std="/hpf", printed_flag="")
                rows.append(row)
                continue
            v = _round(v, sp.dec)
            flag = truth_flag(v, lo, hi, sp.lo_inc, sp.hi_inc)
            unit_printed, value_printed, ref_text, std_val = sp.unit, v, None, v
            dec = sp.dec
            if sp.alt_unit and L == "B" and sp.canon in ("Total Leucocyte Count", "Platelet Count") or (
                    sp.alt_unit and L == "C" and sp.canon in ("Fasting Glucose",)) or (
                    sp.alt_unit and L == "A" and sp.canon == "Creatinine" and case.seed % 2 == 0):
                u, factor, style = sp.alt_unit
                if style == "int":
                    if sp.canon == "Creatinine":
                        value_printed = round(v / sp.alt_unit[1])      # µmol/L
                        dec = 0
                        std_val = round(value_printed * factor, 4)
                        lo_p = round((lo or 0) / factor)
                        hi_p = round((hi or 0) / factor)
                        ref_text = f"{lo_p} - {hi_p}"
                        flag = truth_flag(value_printed, lo_p, hi_p, True, True)
                    else:
                        value_printed = round(v * 1000)
                        dec = 0
                        std_val = value_printed / 1000.0
                        ref_text = f"{int(lo * 1000)} - {int(hi * 1000)}"
                        flag = truth_flag(value_printed, lo * 1000, hi * 1000, True, True)
                elif style == "lakh":
                    value_printed = round(v / 100.0, 2)
                    dec = 2
                    std_val = value_printed * 100.0
                    ref_text = f"{lo / 100:.1f} - {hi / 100:.1f}"
                    flag = truth_flag(value_printed, float(f"{lo / 100:.1f}"), float(f"{hi / 100:.1f}"), True, True)
                else:  # "dec": mmol/L
                    value_printed = round(v / factor, 1)
                    dec = 1
                    std_val = value_printed * factor
                    ref_text = f"{lo / factor:.1f} - {hi / factor:.1f}"
                    flag = truth_flag(value_printed, float(f"{lo / factor:.1f}"), float(f"{hi / factor:.1f}"), True, True)
                unit_printed = u
            if ref_text is None:
                if sp.tier_text:
                    ref_text = None      # printed as tier lines
                elif sp.ref_override:
                    ref_text = sp.ref_override
                elif lo is not None and hi is not None:
                    ref_text = f"{_fmt_num(lo, sp.dec)} - {_fmt_num(hi, sp.dec)}"
            row.update(value=value_printed, value_text=_fmt_num(value_printed, dec), unit=unit_printed, ref_text=ref_text,
                       tier_text=sp.tier_text, flag_truth=flag, value_std=std_val, unit_std=sp.unit, dec=dec,
                       printed_flag=flag if flag in ("H", "L") else "",
                       sex_specific=(L == "C" and bool(sp.sex_ranges)))
            if row["sex_specific"]:
                (mlo, mhi), (flo, fhi) = (sp.lo, sp.hi), sp.sex_ranges.get("F", (sp.lo, sp.hi))
                row["sex_lines"] = [f"Male: {_fmt_num(mlo, sp.dec)} - {_fmt_num(mhi, sp.dec)}", f"Female: {_fmt_num(flo, sp.dec)} - {_fmt_num(fhi, sp.dec)}"]
            rows.append(row)
    return rows


# ----------------------------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------------------------

class Page:
    def __init__(self) -> None:
        self.ops: list[tuple] = []     # ("text", x, ytop, str, font, size) | ("line", x0, y0, x1, y1) | ("rect", ...)

    def text(self, x, ytop, s, font="Helvetica", size=9, center=False):
        self.ops.append(("text", x, ytop, s, font, size, center))

    def line(self, x0, y0, x1, y1, w=0.5):
        self.ops.append(("line", x0, y0, x1, y1, w))


def _banner(pg: Page, L: str, first: bool) -> float:
    if L == "A":
        pg.text(40, 40, LABS["A"], "Helvetica-Bold", 16)
        pg.text(40, 54, "NABL Accredited Laboratory  |  Tel: 022-5550123  |  www.arogyapath.example", "Helvetica", 8)
        pg.line(40, 62, PW - 40, 62, 1.0)
        return 72
    if L == "B":
        pg.text(PW / 2, 40, LABS["B"], "Helvetica-Bold", 15, center=True)
        pg.text(PW / 2, 54, "12 Station Road, Sample City - 400001  |  Phone: 0120-5550199", "Helvetica", 8, center=True)
        pg.line(40, 62, PW - 40, 62, 0.5)
        return 72
    pg.text(40, 40, LABS["C"], "Helvetica-Bold", 14)
    pg.text(PW - 40, 40, "ISO 15189 : 2012", "Helvetica", 8)
    pg.line(40, 50, PW - 40, 50, 2.0)
    return 62


def _patient_block(pg: Page, case: Case, y: float) -> float:
    L, p = case.layout, case.person
    c = case.collected
    reg = c - dt.timedelta(minutes=25)
    rep = c + dt.timedelta(hours=8, minutes=15)
    f1 = case.date_fmt or DATE_FMTS[L]
    f2 = case.report_fmt or case.date_fmt or ("%d/%m/%y" if L == "C" else DATE_FMTS[L])
    if L == "A":
        pg.text(40, y, f"Patient Name : {p.printed}", "Helvetica-Bold", 9)
        pg.text(40, y + 13, f"Age / Sex : {p.age_text} / {'Male' if p.sex == 'M' else 'Female'}")
        pg.text(40, y + 26, f"Patient ID : {p.pid}")
        pg.text(40, y + 39, "Ref. By : Dr. Anil Mehta")
        pg.text(320, y, f"Sample Collected On : {fmt_date(c, f1)}")
        pg.text(320, y + 13, f"Reported On : {fmt_date(rep, f2)}")
        pg.text(320, y + 26, f"Registered On : {fmt_date(reg, f1)}")
        pg.text(320, y + 39, "Collected At : Andheri Collection Centre")
        y += 52
    elif L == "B":
        sx = "M" if p.sex == "M" else "F"
        pg.text(40, y, f"Name : {p.printed}        Age/Sex : {p.age_text.replace(' Years', ' Y').replace(' Yrs', ' Y')} / {sx}", "Helvetica", 9)
        pg.text(40, y + 13, f"Referred By : Dr. Kavita Rao        UHID : {p.pid}")
        pg.text(40, y + 26, f"Collected: {fmt_date(c, f1)}        Reported: {fmt_date(rep, f2)}")
        pg.text(40, y + 39, f"Registration Date: {fmt_date(reg, f1)}")
        y += 52
    else:
        pg.text(40, y, "Name", "Helvetica", 9)
        pg.text(110, y, p.printed, "Helvetica-Bold", 9)
        pg.text(330, y, "Lab No.", "Helvetica", 9)
        pg.text(390, y, "MR-" + p.pid[-5:], "Helvetica", 9)
        pg.text(40, y + 13, "Age", "Helvetica", 9)
        pg.text(110, y + 13, p.age_text, "Helvetica", 9)
        pg.text(330, y + 13, "Gender", "Helvetica", 9)
        pg.text(390, y + 13, "Male" if p.sex == "M" else "Female", "Helvetica", 9)
        pg.text(40, y + 26, "Ref. Doctor", "Helvetica", 9)
        pg.text(110, y + 26, "Dr. P. Iyer", "Helvetica", 9)
        pg.text(330, y + 26, "Collected", "Helvetica", 9)
        pg.text(390, y + 26, fmt_date(c, f1), "Helvetica", 9)
        pg.text(330, y + 39, "Reported", "Helvetica", 9)
        pg.text(390, y + 39, fmt_date(rep, f2), "Helvetica", 9)
        pg.text(40, y + 39, "Patient ID", "Helvetica", 9)
        pg.text(110, y + 39, p.pid, "Helvetica", 9)
        y += 52
    pg.line(40, y - 4, PW - 40, y - 4, 0.5)
    return y + 6


COLS = {
    "A": dict(name=40, value=232, flag=292, unit=330, ref=420),
    "B": dict(name=40, value=250, ref=335, unit=455),
    "C": dict(name=40, value=235, ref=300, unit=440, method=500),
}
METHODS = ["Photometry", "Calculated", "Colorimetric", "Electrical Impedance", "CLIA", "Enzymatic"]


def _table_header(pg: Page, L: str, y: float) -> float:
    c = COLS[L]
    if L == "A":
        pg.line(40, y - 10, PW - 40, y - 10, 0.8)
        pg.text(c["name"], y, "Test Name", "Helvetica-Bold", 9)
        pg.text(c["value"], y, "Result", "Helvetica-Bold", 9)
        pg.text(c["flag"], y, "Flag", "Helvetica-Bold", 9)
        pg.text(c["unit"], y, "Unit", "Helvetica-Bold", 9)
        pg.text(c["ref"], y, "Reference Range", "Helvetica-Bold", 9)
        pg.line(40, y + 4, PW - 40, y + 4, 0.8)
    elif L == "B":
        pg.text(c["name"], y, "INVESTIGATION", "Helvetica-Bold", 9)
        pg.text(c["value"], y, "OBSERVED VALUE", "Helvetica-Bold", 9)
        pg.text(c["ref"], y, "REFERENCE RANGE", "Helvetica-Bold", 9)
        pg.text(c["unit"], y, "UNITS", "Helvetica-Bold", 9)
        pg.line(40, y + 4, PW - 40, y + 4, 0.5)
    else:
        pg.text(c["name"], y, "Test Description", "Helvetica-Bold", 9)
        pg.text(c["value"], y, "Result", "Helvetica-Bold", 9)
        pg.text(c["ref"], y, "Reference Value", "Helvetica-Bold", 9)
        pg.text(c["unit"], y, "Unit", "Helvetica-Bold", 9)
        pg.text(c["method"], y, "Method", "Helvetica-Bold", 9)
        pg.line(40, y + 4, PW - 40, y + 4, 1.2)
    return y + 16


def _wrap_name(name: str, limit: int) -> list[str]:
    if len(name) <= limit:
        return [name]
    words, out, cur = name.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > limit and cur:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    return out


def layout_pages(case: Case, rows: list[dict]) -> list[Page]:
    L = case.layout
    c = COLS[L]
    pages: list[Page] = []

    def new_page(first: bool) -> tuple[Page, float]:
        pg = Page()
        y = _banner(pg, L, first)
        if first:
            y = _patient_block(pg, case, y + 6)
        else:
            y += 10
        y = _table_header(pg, L, y + 8)
        pages.append(pg)
        return pg, y

    pg, y = new_page(True)
    mi = 0
    for r in rows:
        need = 40 if r["kind"] == "section" else 18
        if r["kind"] == "param" and r.get("tier_text"):
            need = 14 * (len(r["tier_text"]) + 1)
        if y + need > PH - 80:
            pg, y = new_page(False)
        if r["kind"] == "section":
            y += 4
            if L == "A":
                pg.text(40, y, r["text"], "Helvetica-Bold", 10)
            elif L == "B":
                pg.text(PW / 2, y, r["text"].title().replace("(Cbc)", "(CBC)").replace("(Lft)", "(LFT)").replace("(Kft)", "(KFT)"), "Helvetica-Bold", 10, center=True)
            else:
                pg.text(40, y, r["text"], "Helvetica-Bold", 10)
                pg.line(40, y + 3, 40 + 6.2 * len(r["text"]), y + 3, 0.6)
            y += 16
            continue
        name_lines = _wrap_name(r["name"], 30 if L == "C" else 40)
        for extra in name_lines[:-1]:
            pg.text(c["name"], y, extra, "Helvetica", 9)
            y += 11
        pg.text(c["name"], y, name_lines[-1], "Helvetica", 9)
        vt = r["value_text"]
        if L == "A":
            pg.text(c["value"], y, vt, "Helvetica-Bold" if r["printed_flag"] else "Helvetica", 9)
            if r["printed_flag"]:
                pg.text(c["flag"], y, r["printed_flag"], "Helvetica-Bold", 9)
            pg.text(c["unit"], y, r["unit"], "Helvetica", 9)
            y = _ref(pg, r, c["ref"], y, 11)
        elif L == "B":
            pg.text(c["value"], y, vt, "Helvetica", 9)
            if r["printed_flag"]:
                pg.text(c["value"] + 6.0 * len(vt) + 4, y, r["printed_flag"], "Helvetica-Bold", 9)
            pg.text(c["unit"], y, r["unit"], "Helvetica", 9)
            y = _ref(pg, r, c["ref"], y, 11, inline=True)
        else:
            pg.text(c["value"], y, vt, "Helvetica-Bold" if r["printed_flag"] else "Helvetica", 9)
            pg.text(c["unit"], y, r["unit"], "Helvetica", 9)
            pg.text(c["method"], y, METHODS[mi % len(METHODS)], "Helvetica", 8)
            mi += 1
            y2 = y
            if r.get("sex_specific"):
                pg.text(c["ref"], y2, r["sex_lines"][0], "Helvetica", 9)
                y2 += 11
                pg.text(c["ref"], y2, r["sex_lines"][1], "Helvetica", 9)
                y = y2
            else:
                y = _ref(pg, r, c["ref"], y, 11, inline=False)
        y += 14
    # footer
    n = len(pages)
    pg = pages[-1]
    yb = min(y + 18, PH - 78)
    pg.text(PW / 2, yb, "*** End of Report ***", "Helvetica-Bold", 9, center=True)
    pg.text(40, yb + 22, "Dr. S. Rao, MD (Pathology)  Consultant Pathologist", "Helvetica", 8)
    for i, p_ in enumerate(pages):
        p_.text(PW / 2, PH - 30, f"Page {i + 1} of {n}", "Helvetica", 8, center=True)
        p_.text(40, PH - 44, "This report is for clinical correlation only. Results relate to the sample tested.", "Helvetica", 7)
    return pages


def _ref(pg: Page, r: dict, x: float, y: float, lh: float, inline: bool = True) -> float:
    if r.get("tier_text"):
        for i, t in enumerate(r["tier_text"]):
            pg.text(x, y + i * lh, t, "Helvetica", 8.5)
        return y + (len(r["tier_text"]) - 1) * lh
    if r.get("ref_text"):
        pg.text(x, y, r["ref_text"], "Helvetica", 9)
    return y


def layout_narrative(case: Case) -> list[Page]:
    pg = Page()
    y = _banner(pg, case.layout, True)
    y = _patient_block(pg, case, y + 6)
    nar = case.narrative or {}
    pg.text(PW / 2, y + 10, nar.get("title", "ULTRASOUND (USG) WHOLE ABDOMEN"), "Helvetica-Bold", 12, center=True)
    y += 36
    pg.text(40, y, "FINDINGS:", "Helvetica-Bold", 10)
    y += 14
    for ln in nar.get("findings", []):
        pg.text(40, y, ln, "Helvetica", 9)
        y += 12
    y += 10
    pg.text(40, y, "IMPRESSION:", "Helvetica-Bold", 10)
    y += 14
    for ln in nar.get("impression", []):
        pg.text(40, y, ln, "Helvetica", 9)
        y += 12
    y += 22
    pg.text(40, y, "Dr. R. Menon, MD (Radiodiagnosis)", "Helvetica", 8)
    pg.text(PW / 2, PH - 30, "Page 1 of 1", "Helvetica", 8, center=True)
    return [pg]


def draw_pages(pages: list[Page], path: Path, password: Optional[str] = None) -> None:
    enc = pdfencrypt.StandardEncryption(password, ownerPassword=password + "_owner", canPrint=1, strength=128) if password else None
    cv = canvas.Canvas(str(path), pagesize=A4, encrypt=enc)
    cv.setTitle("Synthetic report")
    for pg in pages:
        for op in pg.ops:
            if op[0] == "text":
                _, x, yt, s, font, size, center = op
                cv.setFont(font, size)
                if center:
                    cv.drawCentredString(x, PH - yt, s)
                else:
                    cv.drawString(x, PH - yt, s)
            else:
                _, x0, y0, x1, y1, w = op
                cv.setLineWidth(w)
                cv.line(x0, PH - y0, x1, PH - y1)
        cv.showPage()
    cv.save()


def truth_for(case: Case, rows: list[dict], kind: str, pdf_name: str, extra: Optional[dict] = None) -> dict:
    c = case.collected
    rep = c + dt.timedelta(hours=8, minutes=15)
    t = {
        "file": pdf_name, "kind": kind, "layout": case.layout, "case_id": case.case_id,
        "patient": {"name": case.person.expected, "age": case.person.age, "sex": case.person.sex, "id": case.person.pid},
        "lab": LABS[case.layout],
        "dates": {"collection": c.strftime("%Y-%m-%dT%H:%M"), "reported": rep.strftime("%Y-%m-%dT%H:%M"), "used": c.strftime("%Y-%m-%d"), "used_source": "collection"},
        "parameters": [],
    }
    for r in rows:
        if r["kind"] != "param":
            continue
        t["parameters"].append({
            "canonical": r["spec"].canon, "printed_name": r["name"], "panel": r["panel_printed"],
            "value": r.get("value"), "value_text": r["value_text"], "qualitative": r.get("qualitative"),
            "unit": r["unit"], "value_std": r.get("value_std"), "unit_std": r.get("unit_std"),
            "flag": r["flag_truth"], "ref_text": r.get("ref_text") or " | ".join(r.get("tier_text") or []),
        })
    if case.narrative:
        t["impression"] = " ".join(case.narrative["impression"])
    if extra:
        t.update(extra)
    return t


# ----------------------------------------------------------------------------------------------
# Scan simulation
# ----------------------------------------------------------------------------------------------

def make_scan(pdf_path: Path, out_path: Path, skew: float, noise: float, rotate_page: int = 0, seed: int = 0, dpi: int = 300) -> None:
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter

    rng = np.random.default_rng(seed)
    doc = pdfium.PdfDocument(str(pdf_path))
    imgs = []
    for i in range(len(doc)):
        im = doc[i].render(scale=dpi / 72.0).to_pil().convert("L")
        if skew:
            im = im.rotate(skew, resample=Image.BICUBIC, expand=False, fillcolor=255)
        if rotate_page:
            im = im.rotate(rotate_page, expand=True, fillcolor=255)
        im = im.filter(ImageFilter.GaussianBlur(0.8))
        arr = np.asarray(im).astype("float32")
        arr += rng.normal(0, noise, arr.shape)
        arr = arr * 0.93 + 8                                # slightly dull paper
        arr = np.clip(arr, 0, 255).astype("uint8")
        imgs.append(Image.fromarray(arr).convert("RGB"))
    doc.close()
    cv = canvas.Canvas(str(out_path), pagesize=A4)
    for im in imgs:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=72)
        buf.seek(0)
        w, h = im.size
        if w > h:                                            # rotated page keeps its orientation in the PDF
            cv.setPageSize((PH, PW))
            cv.drawImage(ImageReader(buf), 0, 0, width=PH, height=PW)
        else:
            cv.setPageSize((PW, PH))
            cv.drawImage(ImageReader(buf), 0, 0, width=PW, height=PH)
        cv.showPage()
    cv.save()


# ----------------------------------------------------------------------------------------------
# Dataset
# ----------------------------------------------------------------------------------------------

NARRATIVE = {
    "title": "ULTRASOUND (USG) WHOLE ABDOMEN",
    "findings": [
        "Liver is mildly enlarged in size with increased echotexture.",
        "Gall bladder, pancreas and spleen appear normal.",
        "Both kidneys are normal in size and echotexture. No calculus seen.",
    ],
    "impression": [
        "Mild hepatomegaly with grade I fatty infiltration of liver.",
        "No other significant abnormality detected.",
    ],
}


def write_case(case: Case, out: Path, password: Optional[str] = None, name: Optional[str] = None, kind: str = "text") -> dict:
    name = name or f"{case.case_id}.pdf"
    path = out / name
    if case.narrative:
        pages = layout_narrative(case)
        rows: list[dict] = []
    else:
        rows = build_rows(case)
        pages = layout_pages(case, rows)
    draw_pages(pages, path, password)
    truth = truth_for(case, rows, kind, name, {"password": password} if password else None)
    path.with_suffix(".json").write_text(json.dumps(truth, indent=1, ensure_ascii=False), encoding="utf-8")
    return truth


def generate_dataset(out: Path, n_scans: int = 12, quick: bool = False) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    base = dt.datetime(2024, 1, 12, 8, 15)
    people = list(PEOPLE)
    panel_sets = [["CBC"], ["LIVER"], ["KIDNEY"], ["LIPID"], ["THYROID", "HBA1C"], ["VITAMINS"], ["URINE"], ["CBC", "LIVER", "KIDNEY"]]
    date_fmts = [None, "%d %b %Y %H:%M", "%d-%m-%y", "%d/%m/%Y", "%d-%b-%Y", "%d %B %Y"]
    i = 0
    for layout in "ABC":
        for ps in panel_sets:
            if quick and i % 3:
                i += 1
                continue
            pk = {"A": ["rahul_a", "priya", "fatima", "suresh"], "B": ["rahul_b", "aarav", "priya", "suresh"], "C": ["rahul_c", "fatima", "suresh", "priya"]}[layout][i % 4]
            person = PEOPLE[pk]
            case = Case(f"text_{layout}_{'_'.join(p.lower() for p in ps)}_{pk}", layout, ps, person,
                        base + dt.timedelta(days=17 * i, hours=i % 3), seed=100 + i,
                        date_fmt=date_fmts[i % len(date_fmts)] if layout != "C" or i % 2 else None,
                        report_fmt=None)
            t = write_case(case, out)
            manifest.append(t)
            i += 1
    # comparison series: same patient, three dates, upload order scrambled by file name
    series_dates = [dt.datetime(2023, 3, 5, 8, 30), dt.datetime(2023, 9, 18, 9, 10), dt.datetime(2024, 3, 2, 8, 45)]
    for k, d in enumerate(series_dates):
        case = Case(f"series_rahul_{k + 1}", "A" if k != 1 else "B", ["CBC", "LIPID", "HBA1C"], PEOPLE["rahul_a" if k != 1 else "rahul_b"], d, seed=500 + k, abnormal_rate=0.35)
        t = write_case(case, out, kind="series")
        manifest.append(t)
    # a different patient
    case = Case("other_patient_amit", "A", ["CBC", "LIVER"], PEOPLE["amit"], dt.datetime(2024, 1, 20, 9, 0), seed=777)
    t = write_case(case, out, kind="other_patient")
    manifest.append(t)
    # narrative imaging report
    case = Case("narrative_usg", "B", [], PEOPLE["priya"], dt.datetime(2024, 2, 10, 10, 30), seed=9, narrative=NARRATIVE)
    t = write_case(case, out, kind="narrative")
    manifest.append(t)
    # password protected
    case = Case("locked_cbc", "A", ["CBC"], PEOPLE["fatima"], dt.datetime(2024, 4, 4, 8, 0), seed=31)
    t = write_case(case, out, password=TEST_PASSWORD, kind="locked")
    manifest.append(t)
    # scans
    scan_specs = [
        ("A", ["CBC"], "rahul_a", 1.5, 8.0, 0), ("B", ["CBC"], "priya", -2.0, 10.0, 0), ("C", ["LIPID"], "suresh", 2.5, 8.0, 0),
        ("A", ["LIVER"], "fatima", -1.0, 6.0, 0), ("B", ["KIDNEY"], "rahul_b", 3.0, 10.0, 0), ("C", ["THYROID", "HBA1C"], "priya", 1.0, 9.0, 0),
        ("A", ["URINE"], "aarav", -3.0, 8.0, 0), ("B", ["VITAMINS"], "suresh", 2.0, 8.0, 0), ("C", ["CBC"], "rahul_c", -1.5, 7.0, 0),
        ("A", ["LIPID"], "priya", 0.0, 6.0, 90), ("B", ["LIVER"], "fatima", 1.0, 6.0, 180), ("C", ["KIDNEY"], "suresh", -2.5, 9.0, 0),
    ][:n_scans]
    for j, (layout, ps, pk, skew, noise, rot) in enumerate(scan_specs):
        case = Case(f"scan_{layout}_{'_'.join(p.lower() for p in ps)}_{pk}", layout, ps, PEOPLE[pk],
                    dt.datetime(2024, 5, 1 + j, 8, 40), seed=900 + j, date_fmt=None)
        tmp = out / f"_tmp_{case.case_id}.pdf"
        t = write_case(case, out, name=tmp.name)
        scan_path = out / f"{case.case_id}.pdf"
        make_scan(tmp, scan_path, skew, noise, rot, seed=j)
        tmp.unlink()
        (out / tmp.with_suffix(".json").name).unlink()
        t["file"], t["kind"], t["skew"], t["rotation"] = scan_path.name, "scan", skew, rot
        scan_path.with_suffix(".json").write_text(json.dumps(t, indent=1, ensure_ascii=False), encoding="utf-8")
        manifest.append(t)
    (out / "manifest.json").write_text(json.dumps([m["file"] for m in manifest], indent=1), encoding="utf-8")
    return manifest


def generate_selftest_set(out: Path) -> None:
    """Small bundled set for the packaged exe: one text, one scan, a three-report series."""
    out.mkdir(parents=True, exist_ok=True)
    for k, d in enumerate([dt.datetime(2023, 3, 5, 8, 30), dt.datetime(2023, 9, 18, 9, 10), dt.datetime(2024, 3, 2, 8, 45)]):
        case = Case(f"series_{k + 1}", "A", ["CBC", "LIPID"], PEOPLE["rahul_a"], d, seed=500 + k, abnormal_rate=0.35)
        write_case(case, out)
    case = Case("single_text", "B", ["LIVER", "KIDNEY"], PEOPLE["priya"], dt.datetime(2024, 2, 10, 9, 30), seed=42)
    write_case(case, out)
    case = Case("single_scan", "A", ["CBC"], PEOPLE["fatima"], dt.datetime(2024, 5, 3, 8, 40), seed=43)
    tmp = out / "_tmp_scan.pdf"
    write_case(case, out, name=tmp.name)
    make_scan(tmp, out / "single_scan.pdf", 1.5, 6.0, 0, seed=3)
    (out / "single_scan.json").write_text((out / "_tmp_scan.json").read_text(encoding="utf-8").replace("_tmp_scan.pdf", "single_scan.pdf"), encoding="utf-8")
    tmp.unlink()
    (out / "_tmp_scan.json").unlink()


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fixtures/generated")
    if "--selftest" in sys.argv:
        generate_selftest_set(target)
        print("selftest set written to", target)
    else:
        m = generate_dataset(target)
        print(f"{len(m)} synthetic PDFs written to {target}")

