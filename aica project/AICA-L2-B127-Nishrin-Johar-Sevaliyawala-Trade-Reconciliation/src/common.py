"""Shared helpers: configuration, market calendars, fees and FX."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

ROOT = Path(__file__).resolve().parent.parent


def load_config(path=None):
    path = Path(path) if path else ROOT / "config" / "config.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def to_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def is_business_day(d, market_cfg):
    d = to_date(d)
    if WEEKDAYS[d.weekday()] in market_cfg["weekend"]:
        return False
    return d.isoformat() not in market_cfg.get("holidays", [])


def add_business_days(d, n, market_cfg):
    """Move forward n business days using the market's own weekend and holidays."""
    d = to_date(d)
    step = 1 if n >= 0 else -1
    remaining = abs(n)
    while remaining:
        d += timedelta(days=step)
        if is_business_day(d, market_cfg):
            remaining -= 1
    return d


def expected_settle_date(trade_date, market_cfg):
    return add_business_days(trade_date, market_cfg["settlement_days"], market_cfg)


def calc_fee(gross, market_cfg):
    fee = max(market_cfg["min_fee"], gross * market_cfg["commission_bps"] / 10000.0)
    return round(fee, market_cfg["decimals"])


def to_usd(amount, currency, fx_per_usd):
    """fx_per_usd = units of local currency per 1 USD."""
    return amount / fx_per_usd[currency]


def fx_tolerance_bps(currency, cfg):
    return cfg["tolerances"]["fx_bps_by_currency"].get(currency, cfg["tolerances"]["fx_bps_default"])
