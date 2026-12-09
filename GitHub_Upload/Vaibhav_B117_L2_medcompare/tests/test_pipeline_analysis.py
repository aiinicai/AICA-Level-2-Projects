from __future__ import annotations

import datetime as dt
import os

import pytest

from core.analyse import compare, summarise_single, select_trend_params, TREND_NEW, TREND_NORMALISED
from core.models import DISCLAIMER
from core.patient import plan_grouping
from core.pipeline import Cancelled, collect_pdfs, process_file
from tests.evaluate import load_truth, score
from tests.make_fixtures import TEST_PASSWORD


def _agg(processed, pred):
    n = ok = fl = names = dates = files = 0
    fails = []
    for name, (rep, t) in processed.items():
        if not pred(t):
            continue
        fs = score(rep, t)
        files += 1
        n += fs.n_truth
        ok += fs.n_param_ok
        fl += fs.n_flag_ok
        names += bool(fs.name_ok)
        dates += bool(fs.date_ok)
        fails += [f"{name}: {f}" for f in fs.failures]
    return dict(n=n, ok=ok, fl=fl, names=names, dates=dates, files=files, fails=fails)


def test_text_pdf_accuracy(processed):
    r = _agg(processed, lambda t: t["kind"] in ("text", "series", "other_patient"))
    assert r["files"] >= 25
    assert r["ok"] / r["n"] >= 0.98, r["fails"][:10]
    assert r["fl"] / r["n"] >= 0.99, r["fails"][:10]
    assert r["names"] / r["files"] >= 0.98 and r["dates"] / r["files"] >= 0.98, r["fails"][:10]


def test_scan_accuracy(processed):
    r = _agg(processed, lambda t: t["kind"] == "scan")
    assert r["files"] >= 4
    assert r["ok"] / r["n"] >= 0.92, r["fails"][:10]
    assert r["names"] / r["files"] >= 0.9 and r["dates"] / r["files"] >= 0.9, r["fails"][:10]


def test_pages_classified_per_page(processed):
    assert all(p.kind == "text" for p in processed["text_A_cbc_rahul_a.pdf"][0].pages)
    scan = next(r for n, (r, t) in processed.items() if t["kind"] == "scan")
    assert all(p.kind == "scan" and p.image_path and os.path.exists(p.image_path) for p in scan.pages)


def test_every_value_has_provenance(processed):
    rep = processed["text_A_cbc_rahul_a.pdf"][0]
    for p in rep.parameters:
        assert p.source_file.endswith("text_A_cbc_rahul_a.pdf") and p.page == 0
        assert p.bbox and 0 <= p.bbox[0] < p.bbox[2] <= 1 and 0 <= p.bbox[1] < p.bbox[3] <= 1
        assert 0.0 <= p.confidence <= 1.0


def test_narrative_report(processed):
    rep = processed["narrative_usg.pdf"][0]
    assert rep.kind == "narrative" and not rep.parameters
    assert "hepatomegaly" in rep.narratives[0].text.lower()
    assert rep.patient.name == "Priya Nair"


def test_unit_conversion_notes(processed):
    notes = [p.conversion_note for rep, t in processed.values() for p in rep.parameters if p.conversion_note]
    assert any("Converted from /cumm" in n for n in notes) or any("lakhs" in n for n in notes)


# ------------------------------------------------------------------ robustness
def test_corrupt_empty_and_non_pdf_files(tmp_path, settings):
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    junk = tmp_path / "junk.pdf"
    junk.write_bytes(b"this is not a pdf at all" * 20)
    trunc = tmp_path / "trunc.pdf"
    trunc.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n")
    missing = tmp_path / "nope.pdf"
    for f, code in ((empty, "EMPTY"), (junk, "NOT_PDF"), (trunc, "CORRUPT"), (missing, "UNREADABLE")):
        rep = process_file(str(f), None, settings)
        assert rep.status == "Failed" and rep.error_code == code and rep.error, (f.name, rep.status, rep.error_code)


def test_password_protected(fixtures_dir, settings):
    f = str(fixtures_dir / "locked_cbc.pdf")
    r = process_file(f, None, settings)
    assert r.status == "Password needed" and r.error_code == "PASSWORD_REQUIRED"
    r = process_file(f, "wrong", settings)
    assert r.status == "Password needed" and r.error_code == "WRONG_PASSWORD"
    r = process_file(f, TEST_PASSWORD, settings)
    assert r.status in ("Done", "Needs review") and len(r.parameters) == 13 and r.patient.name == "Fatima Khan"
    assert TEST_PASSWORD not in repr(r.__dict__) and not any("password" in k for k in r.__dict__)


def test_cancel(fixtures_dir, settings):
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 1

    r = process_file(str(fixtures_dir / "text_A_cbc_liver_kidney_suresh.pdf"), None, settings, cancel=cancel)
    assert r.status == "Cancelled"


def test_collect_pdfs_files_and_folders(fixtures_dir, tmp_path):
    (tmp_path / "x.txt").write_text("hi")
    (tmp_path / "a.PDF").write_bytes(b"%PDF-1.4")
    pdfs, rejected = collect_pdfs([str(tmp_path / "x.txt"), str(tmp_path / "a.PDF")])
    assert [os.path.basename(p) for p in pdfs] == ["a.PDF"] and rejected == ["x.txt"]
    pdfs, _ = collect_pdfs([str(fixtures_dir)])
    assert len(pdfs) >= 30


# ------------------------------------------------------------------ analysis
def test_single_summary(processed, settings):
    rep = processed["text_A_cbc_rahul_a.pdf"][0]
    sm = summarise_single(rep, settings)
    assert sm.total == len(rep.parameters) == sm.within + sm.outside + sm.no_range
    assert sm.patient_name == "Rahul Sharma" and "45" in sm.age_sex and "Male" in sm.age_sex
    assert sm.outside >= 1 and sm.flagged
    hb = next(i for i in sm.flagged if i.name == "Haemoglobin")
    assert hb.direction == "above range" and hb.deviation_pct == pytest.approx(8.2, abs=0.2) and hb.severity == "mild"
    assert hb.description.startswith("Measures") and "disease" not in hb.description.lower()
    assert sm.critical_placeholder is True
    # outside-range grouped by panel first, then within-range compact lists
    assert sm.within_by_panel


def test_severity_cutoffs_come_from_settings(settings):
    from core.settings import Settings

    s = Settings(severity_mild_pct=5.0, severity_moderate_pct=8.0)
    assert (s.severity(4), s.severity(6), s.severity(9)) == ("mild", "moderate", "marked")
    assert settings.severity(9.9) == "mild" and settings.severity(10) == "moderate" and settings.severity(25) == "marked"


def test_critical_alert_from_report_flag_and_placeholder(settings):
    from core.models import Parameter, Report

    r = Report(source_file="x.pdf")
    r.parameters = [
        Parameter(panel="CBC", raw_name="Haemoglobin", canonical="Haemoglobin", value=6.0, value_text="6.0", unit="g/dL", ref_low=13, ref_high=17,
                  flag_computed="L", value_std=6.0, unit_std="g/dL", ref_text="13-17"),
        Parameter(panel="X", raw_name="Potassium", canonical="Potassium", value=5.5, value_text="5.5", unit="mEq/L", ref_low=3.5, ref_high=5.1,
                  flag_computed="H", flag_printed="C", value_std=5.5, unit_std="mEq/L", ref_text="3.5-5.1"),
    ]
    sm = summarise_single(r, settings)
    reasons = {i.name: i.critical_reason for i in sm.critical}
    assert "placeholder" in reasons["Haemoglobin"].lower() and "report itself" in reasons["Potassium"].lower()


@pytest.fixture(scope="module")
def series(processed):
    names = ["series_rahul_3.pdf", "series_rahul_1.pdf", "series_rahul_2.pdf"]       # scrambled upload order
    reps = []
    for i, n in enumerate(names):
        r = processed[n][0]
        r.sequence = i
        reps.append(r)
    return reps


def test_comparison_orders_earliest_to_latest(series, settings):
    comp = compare(series, settings)
    assert [c.iso_date for c in comp.columns] == sorted(c.iso_date for c in comp.columns)
    assert comp.columns[0].iso_date == "2023-03-05" and comp.columns[-1].iso_date == "2024-03-02"
    assert comp.date_from == "2023-03-05" and comp.date_to == "2024-03-02"
    assert comp.patient_name == "Rahul Sharma"
    for r in comp.rows:
        assert r.panel
        if r.first_idx is not None and r.latest_idx is not None and r.first_idx != r.latest_idx:
            assert r.days_between and r.days_between > 0
            assert r.abs_change == pytest.approx(r.latest_value - r.first_value)


def test_comparison_flags_each_value_on_its_own_report(series, settings):
    comp = compare(series, settings)
    hb = next(r for r in comp.rows if r.name == "Haemoglobin")
    own = {ci: c.flag for ci, c in hb.cells.items()}
    assert set(own.values()) <= {"H", "L", "N"} and len(own) == 3


def test_missing_parameters_are_blank_not_zero(series, settings):
    from core.models import Parameter

    r = series[0]
    extra = Parameter(panel="X", raw_name="Zorb Level", canonical=None, value=5.0, value_text="5.0", unit="u", value_std=5.0, unit_std="u")
    import copy

    r2 = copy.deepcopy(r)
    r2.parameters.append(extra)
    comp = compare([r2, series[1], series[2]], settings)
    row = next(x for x in comp.rows if x.name == "Zorb Level")
    assert len(row.cells) == 1                                  # the other two columns have no cell at all
    assert row.trend == "Single value" and row.abs_change is None


def test_same_date_reports_become_separate_columns(processed, settings):
    import copy

    a = copy.deepcopy(processed["series_rahul_1.pdf"][0])
    b = copy.deepcopy(processed["series_rahul_1.pdf"][0])
    a.dates.used, b.dates.used = "2023-03-05T08:30", "2023-03-05T14:10"
    a.sequence, b.sequence = 0, 1
    comp = compare([b, a], settings)
    assert len(comp.columns) == 2 and comp.columns[0].label != comp.columns[1].label
    assert comp.columns[0].time == "08:30" and comp.columns[1].time == "14:10"
    c = copy.deepcopy(a)
    c.dates.used = "2023-03-05"
    d = copy.deepcopy(a)
    d.dates.used = "2023-03-05"
    d.sequence = 1
    comp = compare([d, c], settings)
    assert comp.columns[0].label.endswith("(1)") and comp.columns[1].label.endswith("(2)")


def test_movement_lists_and_trend_selection(series, settings):
    comp = compare(series, settings)
    assert set(comp.lists) == {"New abnormal", "Worsening", "Improving", "Normalised"}
    picks = select_trend_params(comp, max_n=12)
    assert 0 < len(picks) <= 12
    assert all(len([c for c in r.cells.values() if c.value is not None]) >= 2 for r in picks)
    chosen = select_trend_params(comp, chosen=[comp.rows[0].name])
    assert len(chosen) <= 1


def test_different_patients_trigger_question(processed):
    reps = [processed["series_rahul_1.pdf"][0], processed["other_patient_amit.pdf"][0]]
    plan = plan_grouping(reps)
    assert plan.needs_user and len(plan.groups) == 2


def test_wrong_patient_merges_zero(processed):
    """Across every pair of fixture reports: different people are never auto-merged."""
    from core.patient import compare_patients

    items = [(rep, t) for rep, t in processed.values() if rep.patient.name]
    bad = 0
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            (a, ta), (b, tb) = items[i], items[j]
            if ta["patient"]["name"].split()[0:1] != tb["patient"]["name"].split()[0:1] and ta["patient"]["id"] != tb["patient"]["id"]:
                if compare_patients(a, b).decision == "same":
                    bad += 1
    assert bad == 0
