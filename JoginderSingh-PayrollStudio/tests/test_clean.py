from datetime import datetime

import pandas as pd

from core.clean import raw_key, to_date, to_number, to_text
from core.fmt import group_indian, inr, pct
from core.models import CleaningRules, MasterField


def test_raw_key():
    assert raw_key(1) == raw_key(1.0) == raw_key("1") == raw_key(" 1.0 ") == "1"
    assert raw_key(52111142.0) == "52111142"
    assert raw_key(None) == "" and raw_key(float("nan")) == ""
    assert raw_key(datetime(2026, 4, 5)) == "2026-04-05"
    assert raw_key("  Cath   Lab ") == "Cath Lab"


def test_to_number_variants_and_bad_text():
    s = pd.Series([1, "1,23,456", "(500)", "₹ 10", None, "", "abc", True], dtype=object)
    c = to_number(s)
    assert list(c.values[:6]) == [1.0, 123456.0, -500.0, 10.0, 0.0, 0.0]
    assert c.bad.tolist() == [False] * 6 + [True, True]


def test_to_date_mixed_storage():
    s = pd.Series([datetime(2026, 4, 7), 46143.0, "28-05-2026", None, "not a date"], dtype=object)
    c = to_date(s)
    assert list(c.values[:3]) == [pd.Timestamp("2026-04-07"), pd.Timestamp("2026-05-01"), pd.Timestamp("2026-05-28")]
    assert pd.isna(c.values[3]) and not c.bad[3]
    assert c.bad[4]


def test_to_text_value_map_aliases_case_and_mask():
    rules = CleaningRules(profile_name="t", value_maps={"STATUS": {"1": "Active", "3": "Separated", "hold": "Hold"}},
                          aliases={"DEPT": {"supply chain (pharmacy & stores)": "Supply Chain"}},
                          text_case={"DEPT": "upper"})
    st = to_text(pd.Series([1, 3.0, "Hold", "HOLD", 7], dtype=object), MasterField(id="STATUS", label="STATUS"), rules)
    assert st.values.tolist() == ["Active", "Separated", "Hold", "Hold", "7"]
    assert st.bad.tolist() == [False, False, False, False, True]
    d = to_text(pd.Series(["Supply Chain (Pharmacy & Stores)", " nursing "], dtype=object),
                MasterField(id="DEPT", label="DEPT"), rules)
    assert d.values.tolist() == ["SUPPLY CHAIN", "NURSING"]
    m = to_text(pd.Series(["123456789012"], dtype=object),
                MasterField(id="AC", label="AC", sensitive=True), rules)
    assert m.values.tolist() == ["XXXXXXXX9012"]


def test_indian_format():
    assert group_indian("1234567") == "12,34,567"
    assert inr(45678900) == "4,56,78,900"
    assert inr(-11683) == "-11,683"
    assert inr(4567890, unit="Lakhs") == "45.68"
    assert inr(None) == "" and inr(float("nan")) == ""
    assert pct(0.1234) == "12.3%"
