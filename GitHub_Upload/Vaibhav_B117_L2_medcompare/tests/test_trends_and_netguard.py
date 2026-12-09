from __future__ import annotations

import socket

import pytest

from core import netguard
from core.analyse import (TREND_BETTER, TREND_CHANGED, TREND_NA, TREND_NEW, TREND_NORMALISED, TREND_QUAL_CHANGED,
                          TREND_QUAL_SAME, TREND_STABLE, TREND_WORSE, trend_label)
from core.models import Cell


def cell(v, flag, lo=13.0, hi=17.0, qual=None):
    return Cell(report_idx=0, value=v, value_text=str(v) if v is not None else (qual or ""), flag=flag, ref_low=lo, ref_high=hi, qualitative=qual)


def pct(a, b):
    return (b - a) / abs(a) * 100 if a else None


# every row of the B7 table
@pytest.mark.parametrize("first,latest,expected", [
    (cell(18.0, "H"), cell(17.5, "H"), TREND_BETTER),              # out/out, toward the range
    (cell(18.0, "H"), cell(19.5, "H"), TREND_WORSE),               # out/out, away from the range
    (cell(11.0, "L"), cell(12.0, "L"), TREND_BETTER),
    (cell(11.0, "L"), cell(9.0, "L"), TREND_WORSE),
    (cell(11.0, "L"), cell(21.0, "H"), TREND_WORSE),               # crosses the range, ends further out
    (cell(11.0, "L"), cell(18.0, "H"), TREND_BETTER),              # crosses the range, ends nearer
    (cell(15.0, "N"), cell(18.0, "H"), TREND_NEW),                 # in -> out
    (cell(15.0, "N"), cell(10.0, "L"), TREND_NEW),
    (cell(18.0, "H"), cell(15.0, "N"), TREND_NORMALISED),          # out -> in
    (cell(10.0, "L"), cell(14.0, "N"), TREND_NORMALISED),
    (cell(14.0, "N"), cell(16.5, "N"), TREND_CHANGED),             # in/in, change above 10 percent
    (cell(16.5, "N"), cell(14.0, "N"), TREND_CHANGED),
    (cell(15.0, "N"), cell(15.5, "N"), TREND_STABLE),              # in/in, change below threshold
    (cell(18.0, "H"), cell(18.0, "H"), TREND_STABLE),
    (cell("Negative", "N", None, None, qual="Negative"), cell("Trace", "A", None, None, qual="Trace"), TREND_QUAL_CHANGED),
    (cell("Negative", "N", None, None, qual="Negative"), cell("Negative", "N", None, None, qual="Negative"), TREND_QUAL_SAME),
    (cell(5.0, ""), cell(6.0, "N"), TREND_NA),                     # no range on one side: not assessable
])
def test_trend_labels(first, latest, expected):
    a = first.value if isinstance(first.value, float) else None
    b = latest.value if isinstance(latest.value, float) else None
    p = pct(a, b) if a is not None and b is not None else None
    assert trend_label(first, latest, p, 10.0) == expected


def test_trend_threshold_is_configurable():
    a, b = cell(15.0, "N"), cell(15.5, "N")
    assert trend_label(a, b, pct(15.0, 15.5), 10.0) == TREND_STABLE
    assert trend_label(a, b, pct(15.0, 15.5), 2.0) == TREND_CHANGED


def test_trend_uses_each_reports_own_range():
    # same value 12.5: normal on the report with range 12-15, low on the one with 13-17
    first, latest = cell(12.5, "N", 12.0, 15.0), cell(12.5, "L", 13.0, 17.0)
    assert trend_label(first, latest, 0.0, 10.0) == TREND_NEW


# ------------------------------------------------------------------ socket guard
def test_socket_guard_active_and_blocks_connections():
    assert netguard.is_active()
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(netguard.NetworkBlockedError):
            s.connect(("93.184.216.34", 80))
        with pytest.raises(netguard.NetworkBlockedError):
            s.connect_ex(("127.0.0.1", 9))
    finally:
        s.close()
    with pytest.raises(netguard.NetworkBlockedError):
        socket.create_connection(("example.com", 80), timeout=1)
    with pytest.raises(netguard.NetworkBlockedError):
        socket.getaddrinfo("example.com", 80)


def test_http_libraries_cannot_reach_out():
    import urllib.request

    with pytest.raises(Exception) as ei:
        urllib.request.urlopen("http://example.com", timeout=1)
    assert "network" in str(ei.value).lower() or isinstance(ei.value.__cause__, netguard.NetworkBlockedError) or isinstance(ei.value, OSError)

