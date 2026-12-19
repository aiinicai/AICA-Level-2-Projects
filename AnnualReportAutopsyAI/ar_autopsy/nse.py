"""Small, polite client for the public JSON endpoints behind NSE's filing pages.

NSE publishes no official API for these, so endpoints can change without notice.
"""
import csv
import io
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import requests

from . import config

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/140.0 Safari/537.36"),
    "Accept": "application/json,text/html,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}
MAX_BYTES = 300 * 1024 * 1024
WORKERS = 4         # requests in flight at once
GAP = 0.35          # minimum seconds between request starts
RECENT_DAYS = 7     # cached prices this close to the end are downloaded again


class NSEError(RuntimeError):
    pass


def check_url(url: str) -> str:
    """Only HTTPS links on NSE's own domains are ever downloaded."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host.endswith(config.ALLOWED_HOST_SUFFIXES):
        raise NSEError(f"Refusing to download from an unexpected address: {url}")
    return url


class NSEClient:
    def __init__(self, session=None, cache_dir: Path | None = None, delay: float = GAP):
        self.s = session or requests.Session()
        self.s.headers.update(HEADERS)
        self.cache = Path(cache_dir or config.CACHE_DIR)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.delay = delay
        self._last = 0.0
        self._warm: set[str] = set()
        self._pace_lock, self._warm_lock = threading.Lock(), threading.Lock()

    def _get(self, url, **kw):
        with self._pace_lock:  # reserve a start slot, shared by all threads
            slot = max(time.monotonic(), self._last + self.delay)
            self._last = slot
        wait = slot - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        kw.setdefault("timeout", 45)
        return self.s.get(url, **kw)

    def _warm_up(self, host):
        """NSE sets session cookies on its HTML pages; the JSON calls need them."""
        with self._warm_lock:
            if host in self._warm:
                return
            self._get(host + "/")
            self._get(host + "/companies-listing/corporate-filings-annual-reports")
            self._warm.add(host)

    def api(self, path: str, params: dict):
        errors = []
        for host in config.NSE_HOSTS:
            for _attempt in range(2):
                try:
                    self._warm_up(host)
                    r = self._get(host + path, params=params, headers={
                        "Referer": host + "/companies-listing/corporate-filings-annual-reports"})
                    if r.status_code == 200:
                        return r.json()
                    errors.append(f"{host}: HTTP {r.status_code}")
                    if r.status_code in (403, 429) and self.delay:
                        time.sleep(2)  # back off before trying again
                except (requests.RequestException, ValueError) as e:
                    errors.append(f"{host}: {type(e).__name__}")
                self._warm.discard(host)
        raise NSEError("NSE did not return data (it may be blocking automated requests or be "
                       "unreachable). Use 'Import files' or a sample dataset instead. "
                       "Details: " + "; ".join(errors[-4:]))

    def download(self, url: str, name: str | None = None) -> Path:
        check_url(url)
        name = name or Path(urlsplit(url).path).name
        target = self.cache / "".join(c if c.isalnum() or c in "._- " else "_" for c in name)
        if target.exists() and target.stat().st_size:
            return target
        try:
            with self._get(url, stream=True, timeout=180) as r:
                if r.status_code != 200:
                    raise NSEError(f"Download failed (HTTP {r.status_code}): {url}")
                check_url(r.url or url)
                part = target.with_name(target.name + ".part")
                size = 0
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise NSEError("File is larger than the 300 MB safety limit")
                        f.write(chunk)
                part.replace(target)
        except requests.RequestException as e:
            raise NSEError(f"Download failed: {type(e).__name__}: {url}") from e
        return target

    # ----- specific endpoints -----
    def equity_list(self, max_age_days: int = 7) -> list[dict]:
        """All NSE-listed equities (main board and SME)."""
        rows = []
        for path, fname in (("/content/equities/EQUITY_L.csv", "EQUITY_L.csv"),
                            ("/emerge/corporates/content/SME_EQUITY_L.csv", "SME_EQUITY_L.csv")):
            f = self.cache / fname
            if not f.exists() or time.time() - f.stat().st_mtime > max_age_days * 86400:
                for host in config.NSE_ARCHIVES:
                    try:
                        r = self._get(host + path)
                        if r.status_code == 200 and b"SYMBOL" in r.content[:200].upper():
                            f.write_bytes(r.content)
                            break
                    except requests.RequestException:
                        pass
            if f.exists():
                rows += parse_equity_csv(f.read_text("utf-8-sig", "replace"))
        if not rows:
            raise NSEError("Could not download the NSE company list.")
        return rows

    def annual_reports(self, symbol: str) -> list[dict]:
        data = self.api("/api/annual-reports", {"index": "equities", "symbol": symbol})
        out = [{"from": d.get("fromYr"), "to": d.get("toYr"), "url": d.get("fileName"),
                "filed": d.get("broadcast_dttm")}
               for d in data.get("data", []) if str(d.get("fileName", "")).startswith("https://")]
        return sorted(out, key=lambda d: (str(d["to"]), _when(d["filed"])), reverse=True)

    def result_filings(self, symbol: str) -> list[dict]:
        """Year-end results filings (both the old and the integrated-filing feeds)."""
        found, errors = [], []
        year_end = "MAR"
        try:
            for d in self.api("/api/corporates-financial-results",
                              {"index": "equities", "symbol": symbol, "period": "Annual"}):
                if str(d.get("xbrl", "")).endswith(".xml"):
                    end = str(d.get("toDate", ""))
                    found.append({"end": end.upper(), "url": d["xbrl"],
                                  "consolidated": d.get("consolidated") == "Consolidated",
                                  "filed": d.get("broadCastDate")})
                    if len(end) == 11:
                        year_end = end[3:6].upper()
        except NSEError as e:
            errors.append(str(e))
        try:
            page = self.api("/api/integrated-filing-results",
                            {"symbol": symbol, "index": "equities", "size": 200, "page": 1})
            for d in page.get("data", []):
                end = str(d.get("qe_Date", "")).upper()
                if ("Financials" in str(d.get("type")) and end[3:6] == year_end
                        and str(d.get("xbrl", "")).endswith(".xml")):
                    found.append({"end": end, "url": d["xbrl"],
                                  "consolidated": d.get("consolidated") == "Consolidated",
                                  "filed": d.get("broadcast_Date")})
        except NSEError as e:
            errors.append(str(e))
        if not found and errors:
            raise NSEError(errors[-1])
        return sorted(found, key=lambda d: (_when(d["end"]), _when(d["filed"])), reverse=True)


    def price_history(self, symbol: str, years: int = 5, today: date | None = None,
                      progress=lambda m: None) -> list[list]:
        """Daily closes [[iso_date, close], ...]."""
        return [[c[0], c[4]] for c in self.ohlc_history(symbol, years, today, progress)]

    def ohlc_history(self, symbol: str, years: float = 2, today: date | None = None,
                     progress=lambda m: None) -> list[list]:
        """Daily candles [[iso_date, open, high, low, close, volume]].

        Past days do not change, so they are kept on disk and only the newest week is
        downloaded again. NSE's prices are unadjusted; splits are applied by the caller.
        """
        end = today or date.today()
        start = end - timedelta(days=int(years * 365.25) + 5)
        safe = "".join(c if c.isalnum() else f"_{ord(c)}_" for c in symbol)
        store = self.cache / f"prices_{safe}.json"
        try:
            old = json.loads(store.read_text("utf-8"))
            lo, hi = date.fromisoformat(old["from"]), date.fromisoformat(old["to"])
            rows, series = {r[0]: r for r in old["rows"] if len(r) == 6}, old.get("series")
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            lo = hi = series = None
            rows = {}
        wanted = [(start, end)]
        if lo and hi and rows and lo <= end and hi >= start:
            wanted = [(max(start, min(hi, end) - timedelta(days=RECENT_DAYS)), end)]
            if start < lo:
                wanted.append((start, lo - timedelta(days=1)))
        elif lo:
            rows = {}
        windows = []
        for first, last in wanted:
            while last >= first:  # NSE returns at most 70 rows a call
                begin = max(first, last - timedelta(days=89))
                windows.append((begin, last))
                last = begin - timedelta(days=1)
        found, series = self._windows(symbol, windows, series, progress)
        rows.update(found)
        if rows:
            covered_from = min(start, lo) if lo and len(rows) > len(found) else start
            try:
                store.write_text(json.dumps({"from": covered_from.isoformat(), "to": end.isoformat(),
                                             "series": series, "rows": [rows[d] for d in sorted(rows)]}), "utf-8")
            except OSError:
                pass  # the cache only saves time
        return [rows[d] for d in sorted(rows) if start.isoformat() <= d <= end.isoformat()]

    def _windows(self, symbol, windows, series, progress):
        """Fetch date windows, newest first, several at a time once the series code is known."""
        def fetch(window, code):
            lo, hi = window
            data = self.api("/api/NextApi/apiClient/GetQuoteApi", {
                "functionName": "getHistoricalTradeData", "symbol": symbol, "series": code,
                "fromDate": f"{lo:%d-%m-%Y}", "toDate": f"{hi:%d-%m-%Y}"})
            return data if isinstance(data, list) else []

        batches, pending = [], list(windows)
        while pending:  # one at a time until a window answers, which tells us the series
            window = pending.pop(0)
            for code in dict.fromkeys([series or "EQ", "EQ", "BE", "SM"]):
                data = fetch(window, code)
                if data:
                    series = code
                    batches.append(data)
                    break
            if batches:
                break
        if pending and batches:
            done = 0
            with ThreadPoolExecutor(WORKERS) as pool:
                for data in pool.map(lambda w: fetch(w, series), pending):
                    batches.append(data)
                    done += 1
                    progress(f"Share price: {done} of {len(pending)} periods...")
        found = {}
        for r in (r for batch in batches for r in batch):
            day = _when(r.get("mtimestamp"))
            if day != datetime.min and r.get("chClosingPrice"):
                close = float(r["chClosingPrice"])
                iso = day.date().isoformat()
                found[iso] = [iso, float(r.get("chOpeningPrice") or close), float(r.get("chTradeHighPrice") or close),
                              float(r.get("chTradeLowPrice") or close), close, float(r.get("chTotTradedQty") or 0)]
        return found, series

    def prefetch(self, urls: list[str]) -> None:
        """Download several filings at once into the cache; errors surface at the later download()."""
        def one(url):
            try:
                self.download(url)
            except (NSEError, OSError):
                pass
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(one, urls))

    # ----- live data -----
    def market_open(self) -> bool:
        data = self.api("/api/marketStatus", {})
        return any(m.get("market") == "Capital Market" and str(m.get("marketStatus", "")).lower().startswith("open")
                   for m in data.get("marketState", []))

    def intraday(self, symbol: str, series: str = "EQ") -> list:
        """Today's (or the last session's) prices: [[ms, price, session], ...]."""
        data = self.api("/api/NextApi/apiClient/GetQuoteApi", {
            "functionName": "getSymbolChartData", "symbol": symbol + series + "N", "days": "1D"})
        return [p[:3] for p in data.get("grapthData", []) if len(p) >= 2]  # NSE's spelling

    def quote(self, symbol: str, series: str = "EQ") -> dict | None:
        """Latest price with today's open, high and low."""
        data = self.api("/api/NextApi/apiClient/GetQuoteApi", {
            "functionName": "getSymbolData", "marketType": "N", "series": series, "symbol": symbol})
        rows = data.get("equityResponse") or []
        if not rows:
            return None
        meta, book = rows[0].get("metaData", {}), rows[0].get("orderBook", {})
        number = lambda v: float(str(v).replace(",", "")) if v not in (None, "", "-") else None
        trade = rows[0].get("tradeInfo", {})
        return {"last": number(book.get("lastPrice")) or number(meta.get("closePrice")),
                "open": number(meta.get("open")), "high": number(meta.get("dayHigh")), "low": number(meta.get("dayLow")),
                "previous": number(meta.get("previousClose")),
                "volume": number(trade.get("totalTradedVolume") or meta.get("totalTradedVolume"))}

    def corporate_actions(self, symbol: str, today: date | None = None) -> list[dict]:
        data = self.api("/api/corporates-corporateActions", {
            "index": "equities", "symbol": symbol, "from_date": "01-01-2012",
            "to_date": f"{today or date.today():%d-%m-%Y}"})
        rows = data if isinstance(data, list) else data.get("data", [])
        return [{"ex_date": r.get("exDate", ""), "subject": r.get("subject", "")} for r in rows]


def _when(text) -> datetime:
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y"):
        try:
            return datetime.strptime(str(text), fmt)
        except ValueError:
            pass
    return datetime.min


def parse_equity_csv(text: str) -> list[dict]:
    rows = []
    for raw in csv.DictReader(io.StringIO(text)):
        r = {(k or "").strip().upper().replace("_", " "): (v or "").strip()
             for k, v in raw.items() if isinstance(v, str)}
        symbol = r.get("SYMBOL")
        name = r.get("NAME OF COMPANY")
        if symbol and name:
            rows.append({"symbol": symbol, "name": name,
                         "isin": r.get("ISIN NUMBER") or r.get("ISIN NO") or ""})
    return rows
