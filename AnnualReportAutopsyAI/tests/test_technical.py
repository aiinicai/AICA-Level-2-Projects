import pytest

from ar_autopsy import charts, techchart, technical as t, technical_tab
from ar_autopsy.nse import NSEClient
from helpers import FakeNSE


def path(*turns, step=8):
    """Candles walking straight between turning prices."""
    closes = []
    for a, b in zip(turns, turns[1:]):
        closes += [a + (b - a) * k / step for k in range(step)]
    closes.append(turns[-1])
    return [[f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", c - 0.2, c + 0.6, c - 0.8, c, 1000] for i, c in enumerate(closes)]


def names(candles):
    return [p["name"] for p in t.chart_patterns(candles, t.pivots(candles))]


def test_indicators():
    assert t.sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    assert t.ema([2, 4, 6, 8], 2)[-1] == pytest.approx(7.0)
    assert t.rsi(list(range(30)))[-1] == 100.0
    assert t.rsi(list(range(30, 0, -1)))[-1] == 0.0
    assert t.rsi([5.0] * 30)[-1] == 50.0
    upper, mid, lower = t.bollinger([10.0] * 25)
    assert upper[-1] == mid[-1] == lower[-1] == 10
    line, signal, hist = t.macd([100.0] * 60)
    assert line[-1] == signal[-1] == hist[-1] == 0


@pytest.mark.parametrize("turns, expected", [
    ((100, 130, 112, 130, 105), "Double top"),
    ((130, 100, 118, 100, 125), "Double bottom"),
    ((90, 120, 105, 140, 105, 120, 95), "Head and shoulders"),
    ((140, 110, 125, 90, 125, 110, 135), "Inverse head and shoulders"),
    ((100, 130, 105, 130, 113, 130, 121, 128), "Ascending triangle"),
    ((150, 100, 125, 100, 117, 100, 109, 102), "Descending triangle"),
])
def test_chart_patterns(turns, expected):
    assert expected in names(path(*turns))


def test_steady_rise_has_no_reversal_pattern():
    assert not names(path(100, 200, step=60))


def test_candlestick_patterns():
    fall = [["d", p + 1, p + 1.5, p - 0.5, p, 1] for p in range(120, 100, -2)]
    hammer = fall + [["d", 100.5, 101.9, 96, 101.8, 1]]
    assert "Hammer" in [m["name"] for m in t.candle_patterns(hammer)]
    engulf = fall + [["d", 101, 106.5, 100.5, 106, 1]]
    assert "Bullish engulfing" in [m["name"] for m in t.candle_patterns(engulf)]
    rise = [["d", p - 1, p + 0.5, p - 1.5, p, 1] for p in range(100, 120, 2)]
    star = rise + [["d", 119, 125, 118.9, 120.1, 1]]
    assert "Shooting star" in [m["name"] for m in t.candle_patterns(star)]


def test_resampling_and_adjustment():
    daily = [["2026-12-07", 10, 12, 9, 11, 5], ["2026-12-08", 11, 15, 10, 14, 5], ["2026-12-14", 14, 14, 13, 13, 5]]
    assert t.weekly(daily) == [["2026-12-07", 10, 15, 9, 14, 10], ["2026-12-14", 14, 14, 13, 13, 5]]
    adjusted = t.adjust(daily, [("2026-12-08", 0.5, "split")])
    assert adjusted[0] == ["2026-12-07", 5, 6, 4.5, 5.5, 10] and adjusted[1] == daily[1]


def test_live_fetch_against_nse_shapes(tmp_path):
    client = NSEClient(FakeNSE(), tmp_path, delay=0)
    data = technical_tab.fetch(client, "DEMO", True)
    assert data["open"] is True and not data["warnings"]
    assert data["quote"] == {"last": 105.5, "open": 100, "high": 107, "low": 99, "previous": 101, "volume": 12345}
    five = t.intraday_candles(data["points"], 5)
    assert five[0][0] == "2026-12-11 09:15" and len(five) == 13  # pre-open tick left out
    history = [["2026-12-10", 1, 2, 1, 2, 9]]
    days = technical_tab.daily_with_today(history, data["points"], data["quote"])
    assert days == history + [["2026-12-11", 100, 107, 99, 105.5, 12345]]
    assert technical_tab.daily_with_today(days, data["points"], data["quote"]) == days  # no duplicate


def test_blocked_live_data_is_reported(tmp_path):
    client = NSEClient(FakeNSE(block=True), tmp_path, delay=0)
    with pytest.raises(Exception, match="NSE did not return data"):
        technical_tab.fetch(client, "DEMO", True)


def test_chart_draws_every_layer_and_view_stays_in_range():
    candles = path(100, 130, 112, 130, 105, 140, 120, step=40)
    a = t.analyse(candles)
    s = charts.SVGSurface()
    everything = {k for _, k, _ in technical_tab.TOGGLES}
    start, end = techchart.view(len(candles), 120, 0)
    geo = techchart.draw(s, candles, a, 0, 0, 900, 500, start, end, everything)
    drawn = "".join(s.out)
    assert geo["end"] == len(candles) and "RSI 14" in drawn and "MACD" in drawn and "nan" not in drawn.split()
    assert techchart.view(50, 500, 99) == (0, 50) and techchart.view(500, 100, 10_000) == (0, 100)
    assert t.analyse(candles[:3])["readings"] == []


def test_tradingview_symbol():
    assert technical_tab.tradingview_url("M&M").endswith("NSE%3AM_M")
    assert technical_tab.tradingview_url("BAJAJ-AUTO").endswith("NSE%3ABAJAJ_AUTO")
