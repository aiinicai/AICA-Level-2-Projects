import pytest

from core.config import load_profile, template_from_json
from core.mapping import (
    MappingError,
    add_field,
    auto_map,
    blocking_issues,
    delete_field,
    headers_needing_attention,
    ignore_column,
    score_column,
    set_mapping,
    status_counts,
    to_template,
    unassigned_columns,
    update_field,
)
from core.models import MasterField, Profile
from tests.conftest import as_source


@pytest.fixture()
def sources(sample_tables):
    return [as_source(i, t) for i, t in enumerate(sample_tables)]


def test_all_sample_columns_map_with_payroll_profile(profile, sources):
    st = auto_map(profile, sources)
    assert {f.id for f in st.fields} == {f.id for f in profile.fields}  # no stray new fields
    assert blocking_issues(st, sources, profile.primary_key) == []
    counts = status_counts(st)
    assert counts.get("new", 0) == 0 and counts.get("suggested (to confirm)", 0) == 0


def test_synonym_month_maps_renamed_headers(profile, sources):
    st = auto_map(profile, sources)
    sep = sources[5].source_id
    assert st.cell(sep, "CODE").source_cols == ["Emp Code"]
    assert st.cell(sep, "CODE").method == "synonym"
    assert st.cell(sep, "GROSSSALARY").source_cols == ["Gross Salary"]
    assert st.cell(sep, "COST_CENTER").source_cols == ["Cost Centre"]
    assert st.cell(sep, "PROFTAX").source_cols == ["Professional Tax"]


def test_rate_and_earned_never_merged(profile, sources):
    st = auto_map(profile, sources)
    for s in st.sources:
        for rate, earned in [("BASIC_R", "BASIC"), ("HRA_R", "HRA"), ("STAT_BONUS_R", "STAT_BONUS")]:
            assert st.cell(s, rate).source_cols != st.cell(s, earned).source_cols
            assert all("(R)" in c for c in st.cell(s, rate).source_cols)
            assert all("(R)" not in c for c in st.cell(s, earned).source_cols)


def test_manual_merge_of_rate_into_earned_is_blocked(profile, sources):
    st = auto_map(profile, sources)
    with pytest.raises(MappingError, match="never merged|different fields"):
        set_mapping(st, sources[0], "BASIC", ["BASIC(R)"])
    with pytest.raises(MappingError):
        set_mapping(st, sources[0], "BASIC_R", ["BASIC"])


def test_rate_never_merged_even_without_profile(sources):
    generic = load_profile("generic", synonyms={})
    st = auto_map(generic, sources)
    labels = {f.label for f in st.fields}
    assert {"BASIC", "BASIC(R)", "STAT BONUS", "STAT BONUS(R)", "HRA", "HRA(R)"} <= labels
    rate = next(f for f in st.fields if f.label == "BASIC(R)")
    assert rate.qualifiers == ["R"] and rate.group.value == "Rate"


def test_month_specific_columns_kept_and_missing_elsewhere(profile, sources):
    st = auto_map(profile, sources)
    grat = [bool(st.cell(s.source_id, "GRATUITY").source_cols) for s in sources]
    assert grat == [m in (0, 4, 8) for m in range(12)]
    assert st.cell(sources[1].source_id, "GRATUITY").status == "missing"
    sec = [bool(st.cell(s.source_id, "SECURITY_DEPOSIT").source_cols) for s in sources]
    assert sec == [m >= 6 for m in range(12)]


def test_fuzzy_suggestion_needs_confirmation(profile, sample_tables):
    t = sample_tables[0]
    col = t.column("DESIGNATION")
    from dataclasses import replace
    from core.normalize import normalize_header
    odd = replace(col, name="DESIGNATON", norm=normalize_header("DESIGNATON"))
    sc, method = score_column(odd, profile.field("DESIGNATION"))
    assert method == "fuzzy" and 70 <= sc < 100
    short = replace(col, name="PFF", norm=normalize_header("PFF"), inferred_type="number")
    sc2, _ = score_column(short, profile.field("PF"))
    assert sc2 <= 60  # short codes never fuzzy-auto-map


def test_one_column_one_field_and_move(profile, sources):
    st = auto_map(profile, sources)
    src = sources[0]
    msgs = set_mapping(st, src, "VPF", ["PF"])
    assert st.cell(src.source_id, "PF").source_cols == []
    assert st.cell(src.source_id, "VPF").source_cols == ["PF"]
    assert any("moved" in m for m in msgs)
    assert "VPF" in unassigned_columns(st, [src])[src.source_id]
    assert blocking_issues(st, [src], profile.primary_key)


def test_sum_several_columns(profile, sources):
    st = auto_map(profile, sources)
    src = sources[0]
    f = add_field(st, "TOTAL TAX")
    set_mapping(st, src, f.id, ["ITAX", "ADDTAX"])
    c = st.cell(src.source_id, f.id)
    assert c.is_sum and c.method == "manual sum"
    assert st.cell(src.source_id, "ITAX").source_cols == []


def test_ignore_rename_delete(profile, sources):
    st = auto_map(profile, sources)
    src = sources[0]
    ignore_column(st, src.source_id, "SNO")
    assert "SNO" in st.ignored[src.source_id]
    update_field(st, "EMP_NAME", label="Employee Full Name")
    assert "EMP NAME" in st.field("EMP_NAME").synonyms
    with pytest.raises(MappingError):
        update_field(st, "BASIC", label="BASIC(R)")
    msgs = delete_field(st, "VPF")
    assert msgs and "VPF" in unassigned_columns(st, [src])[src.source_id]


def test_template_roundtrip_only_new_headers_need_attention(profile, sources):
    first = sources[:2]
    st = auto_map(profile, first)
    t = to_template(st, first, "t1", "payroll")
    t2 = template_from_json(t.model_dump_json())
    need = headers_needing_attention(t2, sources[2:7])
    # Jun/Jul/Aug-25 add no new headers; Sep-25 renames headers; Oct-25 brings SECURITY DEPOSIT
    assert {sources[2].label, sources[3].label, sources[4].label}.isdisjoint(need)
    assert set(need[sources[5].label]) == {
        # "Gross Salary"/"Net Pay" normalise to GROSSSALARY/NETPAY, so they are not new
        "Emp Code", "Employee Name", "Paid Days", "Cost Centre", "Professional Tax", "Date of Leaving",
    }
    assert need[sources[6].label] == ["SECURITY DEPOSIT"]
    st2 = auto_map(profile, sources, t2)
    assert st2.cell(sources[0].source_id, "CODE").status == "template"
    assert st2.cell(sources[6].source_id, "SECURITY_DEPOSIT").status == "auto"
    assert st2.cell(sources[5].source_id, "CODE").method == "synonym"


def test_template_carries_manual_decision(profile, sources):
    st = auto_map(profile, sources[:1])
    f = add_field(st, "TAX TOTAL")
    set_mapping(st, sources[0], f.id, ["ITAX", "ADDTAX"])
    t = to_template(st, sources[:1], "t", "payroll")
    st2 = auto_map(profile, sources[:3], t)
    for s in sources[:3]:
        assert st2.cell(s.source_id, f.id).source_cols == ["ITAX", "ADDTAX"]


def test_profile_rejects_conflicting_synonym():
    with pytest.raises(ValueError):
        MasterField(id="BASIC", label="BASIC", synonyms=["BASIC(R)"])
    with pytest.raises(ValueError):
        Profile(name="x", primary_key=["NOPE"], fields=[])


def test_reference_like_layout_union(profile, sources):
    st = auto_map(profile, sources)
    assert len(st.fields) == 47
