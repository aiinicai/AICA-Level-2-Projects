from __future__ import annotations

import json

import pytest

from core import paths
from core.parameters import get_db, glossary, critical_thresholds, reload_db


def test_dictionary_size_and_files():
    db = get_db()
    assert len(db.defs) >= 300
    assert set(db.defs) <= set(glossary())          # every parameter has a glossary line
    crit = critical_thresholds()
    assert crit["placeholder"] is True and "PLACEHOLDER" in crit["PLACEHOLDER_NOTICE"]


@pytest.mark.parametrize("raw,canon", [
    ("Hb", "Haemoglobin"), ("Haemoglobin", "Haemoglobin"), ("HEMOGLOBIN (Hb)", "Haemoglobin"),
    ("SGPT", "SGPT (ALT)"), ("ALT", "SGPT (ALT)"), ("SGOT", "SGOT (AST)"), ("AST", "SGOT (AST)"),
    ("HbA1c", "HbA1c"), ("Glycosylated Hb", "HbA1c"), ("Glycated Haemoglobin", "HbA1c"),
    ("TSH", "TSH"), ("Thyroid Stimulating Hormone", "TSH"),
    ("25-OH Vitamin D", "Vitamin D (25-OH)"), ("Vitamin D, 25 Hydroxy", "Vitamin D (25-OH)"),
    ("Vitamin B12", "Vitamin B12"), ("Cyanocobalamin", "Vitamin B12"),
    ("Total Leucocyte Count (TLC)", "Total Leucocyte Count"), ("WBC", "Total Leucocyte Count"),
    ("Serum Creatinine", "Creatinine"), ("Gamma GT (GGT)", "GGT"), ("Platelets", "Platelet Count"),
])
def test_synonyms(raw, canon):
    assert get_db().match(raw).canonical == canon


def test_unit_disambiguates_differential_counts():
    db = get_db()
    assert db.match("Neutrophils", "%").canonical == "Neutrophils"
    assert db.match("Neutrophils", "/cumm").canonical == "Absolute Neutrophil Count"
    assert db.match("Absolute Neutrophils", "10^3/µL").canonical == "Absolute Neutrophil Count"


def test_panel_context():
    db = get_db()
    assert db.match("Glucose", panel="URINE ROUTINE").canonical == "Urine Glucose"
    assert db.match("Protein", panel="URINE ROUTINE").canonical == "Urine Protein"
    assert db.match("Glucose", panel="DIABETES").canonical == "Glucose"


def test_fuzzy_requires_90_and_guards_modifiers():
    db = get_db()
    m = db.match("Haemoglobinn")
    assert m.canonical == "Haemoglobin" and m.method == "fuzzy" and m.score >= 90
    assert db.match("Totall Bilirubin").canonical == "Total Bilirubin"
    # direct vs indirect must never be confused by fuzzy matching
    assert db.match("Bilirubin Direct").canonical == "Direct Bilirubin"
    assert db.match("Bilirubin Indirect").canonical == "Indirect Bilirubin"
    unm = db.match("Zorblax Quotient")
    assert unm.canonical is None and unm.method == "none"


def test_user_alias_roundtrip_contains_no_patient_data():
    db = get_db()
    db.add_user_alias("Zorblax Quotient", "Albumin")
    assert db.match("zorblax quotient").canonical == "Albumin" and db.match("zorblax quotient").method == "user"
    f = paths.app_data_dir() / "user_aliases.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    assert data == {"zorblax quotient": "Albumin"}
    db2 = reload_db()
    assert db2.match("Zorblax Quotient").canonical == "Albumin"
    db2.clear_user_aliases()
    assert reload_db().match("Zorblax Quotient").canonical is None
