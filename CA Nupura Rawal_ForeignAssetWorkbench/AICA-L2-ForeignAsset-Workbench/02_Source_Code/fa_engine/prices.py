"""Daily closing prices: from an uploaded CSV (date,ticker,close) or fetched online."""
import bisect
import csv
import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal


class MissingPriceError(Exception):
    pass


class PriceBook:
    def __init__(self, max_lookback_days=10):
        self.max_lookback = max_lookback_days
        self.data = {}              # ticker -> {date: Decimal}
        self.source = {}            # ticker -> description
        self._sorted = {}

    def add(self, ticker, rows, source):
        self.data.setdefault(ticker, {}).update(rows)
        self.source[ticker] = source
        self._sorted.pop(ticker, None)

    def load_csv(self, text_or_path, source="uploaded CSV"):
        if hasattr(text_or_path, "read"):
            text = text_or_path.read()
            text = text.decode("utf-8-sig") if isinstance(text, bytes) else text
        else:
            with open(text_or_path, encoding="utf-8-sig") as fh:
                text = fh.read()
        rows = {}
        for r in csv.DictReader(io.StringIO("\n".join(l for l in text.splitlines() if not l.startswith("#")))):
            rows.setdefault(r["ticker"].strip(), {})[date.fromisoformat(r["date"])] = Decimal(r["close"])
        for ticker, values in rows.items():
            self.add(ticker, values, source)
        return self

    def fetch_online(self, ticker, start, end, timeout=30):
        """Unofficial Yahoo Finance chart endpoint. Verify values against the broker statement."""
        import requests

        def stamp(d):
            return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())

        resp = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
            params={"period1": stamp(start - timedelta(days=10)), "period2": stamp(end + timedelta(days=1)),
                    "interval": "1d"},
            headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
        resp.raise_for_status()
        rows = parse_yahoo(resp.json())
        if not rows:
            raise MissingPriceError(f"No online prices returned for {ticker}.")
        self.add(ticker, rows, "Yahoo Finance (online, unofficial)")
        return len(rows)

    def close(self, ticker, on):
        if ticker not in self.data:
            raise MissingPriceError(f"No price data for {ticker}. Upload a price CSV or fetch online.")
        days = self._sorted.get(ticker) or self._sorted.setdefault(ticker, sorted(self.data[ticker]))
        i = bisect.bisect_right(days, on) - 1
        if i < 0 or on - days[i] > timedelta(days=self.max_lookback):
            raise MissingPriceError(f"No price for {ticker} on or near {on}.")
        return self.data[ticker][days[i]]


def parse_yahoo(payload):
    """Yahoo returns split-adjusted closes; a stock split in/after the year needs manual prices."""
    result = payload["chart"]["result"][0]
    offset = result["meta"].get("gmtoffset", 0)
    closes = result["indicators"]["quote"][0]["close"]
    rows = {}
    for ts, value in zip(result.get("timestamp", []), closes):
        if value is not None:
            day = datetime.fromtimestamp(ts + offset, tz=timezone.utc).date()
            rows[day] = Decimal(str(round(value, 4)))
    return rows
