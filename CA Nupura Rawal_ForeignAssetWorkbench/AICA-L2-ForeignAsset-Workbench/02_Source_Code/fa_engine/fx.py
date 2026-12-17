"""SBI TT buying rates: bundled snapshot, online refresh, manual override.

Priority: data/fx_override/<CUR>.csv (your own verified rates) > data/fx_cache/<CUR>.csv.
CSV format: date,tt_buy
"""
import bisect
import csv
import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from .config import APP_DIR

DATA = APP_DIR / "data"


class MissingRateError(Exception):
    pass


def _read(path):
    out = {}
    with open(path, encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            value = (row.get("tt_buy") or "").strip()
            if value and Decimal(value) > 0:          # 0.00 means "not published"
                out[date.fromisoformat(row["date"][:10])] = Decimal(value)
    return out


class FxRates:
    def __init__(self, max_lookback_days=10, cache_dir=None, override_dir=None):
        self.max_lookback = max_lookback_days
        self.cache_dir = Path(cache_dir or DATA / "fx_cache")
        self.override_dir = Path(override_dir or DATA / "fx_override")
        self._tables = {}

    def table(self, currency):
        if currency not in self._tables:
            rates = {}
            for folder in (self.cache_dir, self.override_dir):     # override wins
                path = folder / f"{currency}.csv"
                if path.exists():
                    rates.update(_read(path))
            if not rates:
                raise MissingRateError(f"No rate file for {currency}. Use 'Update rates online' or upload a CSV.")
            self._tables[currency] = (sorted(rates), rates)
        return self._tables[currency]

    def rate(self, currency, on):
        """Return (rate, date the rate was published) for the last date on or before `on`."""
        if currency == "INR":
            return Decimal(1), on
        days, rates = self.table(currency)
        i = bisect.bisect_right(days, on) - 1
        if i < 0 or on - days[i] > timedelta(days=self.max_lookback):
            raise MissingRateError(
                f"No SBI TT buying rate for {currency} on or within {self.max_lookback} days before {on}.")
        return rates[days[i]], days[i]

    def latest_date(self, currency):
        return self.table(currency)[0][-1]

    def refresh(self, currency, url_template, timeout=30):
        """Download the latest archive for one currency. Returns (rows, latest date)."""
        import requests

        resp = requests.get(url_template.format(cur=currency), timeout=timeout)
        resp.raise_for_status()
        rows = {}
        for row in csv.DictReader(io.StringIO(resp.text)):
            value = (row.get("TT BUY") or "").strip()
            if value and Decimal(value) > 0:
                rows[row["DATE"][:10]] = value                     # last publication of a day wins
        if not rows:
            raise MissingRateError(f"Downloaded file for {currency} had no usable rows.")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with open(self.cache_dir / f"{currency}.csv", "w", encoding="utf-8") as fh:
            fh.write("date,tt_buy\n")
            fh.writelines(f"{d},{rows[d]}\n" for d in sorted(rows))
        self._tables.pop(currency, None)
        return len(rows), max(rows)
