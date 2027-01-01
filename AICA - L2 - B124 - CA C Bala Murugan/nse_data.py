"""Reads NSE's public daily files and keeps a small local history.

Requests are spaced out, and all downloading stops for an hour if NSE refuses one.
"""
import io
import json
import os
import re
import sys
import threading
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from indices import ALIASES, CONFIRMED, MEMBER_FILES

BASE = "https://archives.nseindia.com/"
REPORT = BASE + "products/content/sec_bhavdata_full_{:%d%m%Y}.csv"
INDEX_REPORT = BASE + "content/indices/ind_close_all_{:%d%m%Y}.csv"
BUNDLE = BASE + "archives/equities/bhavcopy/pr/PR{:%d%m%y}.zip"
PE_FILE = BASE + "content/equities/peDetail/PE_{:%d%m%y}.csv"
MEMBERS = BASE + "content/indices/"

HERE = Path(__file__).parent
PACKAGED = getattr(sys, "frozen", False)  # running as the Windows app
STARTER = HERE / "starter_data" if PACKAGED else None  # a copy of the data that comes with the Windows app
SETTINGS = (Path.home() / ".nse_market_analysis" if PACKAGED else HERE) / "settings.json"
MIN_GAP = 1.5  # seconds between requests
TRIES = 1  # the updater raises this; the dashboard should not keep people waiting
HISTORY_DAYS = 31  # most days in one download, and how far back days are fetched without being asked for
OLDEST = date(2020, 1, 1)  # earliest date offered for download
IST = timezone(timedelta(hours=5, minutes=30))

EOD_COLS = {"PREV_CLOSE": "prev", "OPEN_PRICE": "open", "HIGH_PRICE": "high", "LOW_PRICE": "low",
            "LAST_PRICE": "last", "CLOSE_PRICE": "close", "TTL_TRD_QNTY": "volume",
            "DELIV_QTY": "deliv", "DELIV_PER": "deliv_pct"}
IDX_COLS = {"Open Index Value": "open", "High Index Value": "high", "Low Index Value": "low",
            "Closing Index Value": "close", "Points Change": "change", "Change(%)": "pct",
            "Volume": "volume", "Turnover (Rs. Cr.)": "turnover", "P/E": "pe", "P/B": "pb",
            "Div Yield": "dy"}


class NoReport(Exception):
    """NSE has no file for the requested date."""


class Paused(Exception):
    """NSE refused a request, so downloading is paused."""


# ---------- data folder ----------
def use_folder(folder: Path, save: bool = False) -> None:
    """Keep all NSE files in this folder from now on."""
    global DATA, EOD, IDX, ACT, MEM, PE, CAP, MEET, CLOSED_DAYS, PAUSE, CHOSEN
    until = paused_until() if save else None
    DATA = Path(folder)
    EOD, IDX, ACT, MEM = DATA / "eod", DATA / "index", DATA / "actions", DATA / "members"
    PE, CAP, MEET = DATA / "pe", DATA / "market_cap", DATA / "meetings"
    CLOSED_DAYS, PAUSE = DATA / "no_report_days.json", DATA / "paused_until.txt"
    if save:
        write(SETTINGS, json.dumps({"data_folder": str(DATA)}).encode())
        CHOSEN = True
        if until:  # a pause asked for by NSE applies to this computer, whichever folder is used
            write(PAUSE, until.isoformat().encode())


def saved_folder() -> Path | None:
    try:
        return Path(json.loads(SETTINGS.read_text(encoding="utf-8"))["data_folder"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


CHOSEN = saved_folder() is not None
use_folder(saved_folder() or (Path.home() / "NSE Market Data" if PACKAGED else HERE / "data"))


# ---------- downloading ----------
_lock = threading.Lock()
_last = 0.0


def today_ist() -> date:
    return datetime.now(IST).date()


def first_day() -> date:
    return today_ist() - timedelta(days=HISTORY_DAYS)


def paused_until() -> datetime | None:
    if PAUSE.exists():
        until = datetime.fromisoformat(PAUSE.read_text().strip())
        if until > datetime.now(IST):
            return until
    return None


def fetch(url: str) -> bytes:
    """Download one file. Slow or dropped connections are retried after a pause; refusals are not."""
    for left in range(TRIES - 1, -1, -1):
        try:
            return _fetch_once(url)
        except (requests.Timeout, requests.ConnectionError):
            if not left:
                raise
            time.sleep(20)


def _fetch_once(url: str) -> bytes:
    global _last
    with _lock:
        until = paused_until()
        if until:
            raise Paused(f"{until:%d %b %Y, %I:%M %p}")
        time.sleep(max(0, MIN_GAP - (time.monotonic() - _last)))
        try:
            resp = requests.get(url, timeout=(5, 25))
        finally:
            _last = time.monotonic()
        if resp.status_code in (403, 429):
            until = datetime.now(IST) + timedelta(hours=1)
            write(PAUSE, until.isoformat().encode())
            raise Paused(f"{until:%d %b %Y, %I:%M %p}")
    if resp.status_code == 404:
        raise NoReport(url)
    resp.raise_for_status()
    return resp.content


def write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def _write_frame(path: Path, df: pd.DataFrame) -> None:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    write(path, buf.getvalue())


# ---------- one day ----------
def _numbers(df, cols):
    for c in cols:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
    return df


def parse_eod(content: bytes) -> tuple[date, pd.DataFrame]:
    df = pd.read_csv(io.BytesIO(content), skipinitialspace=True, dtype=str)
    df.columns = df.columns.str.strip()
    df = df.apply(lambda c: c.str.strip())
    day = datetime.strptime(df["DATE1"].iloc[0], "%d-%b-%Y").date()
    df = df[df["SERIES"].isin(["EQ", "BE", "SM", "ST"])]
    df = _numbers(df.copy(), EOD_COLS).rename(columns={"SYMBOL": "symbol", "SERIES": "series", **EOD_COLS})
    order = df["series"].map({"EQ": 0, "BE": 1, "SM": 2, "ST": 3})
    df = df.assign(_o=order).sort_values("_o", kind="stable").drop_duplicates("symbol")
    return day, df[["symbol", "series", *EOD_COLS.values()]].reset_index(drop=True)


def parse_index(content: bytes) -> tuple[date, pd.DataFrame]:
    df = pd.read_csv(io.BytesIO(content), skipinitialspace=True, dtype=str)
    df.columns = df.columns.str.strip()
    day = datetime.strptime(df["Index Date"].iloc[0].strip(), "%d-%m-%Y").date()
    df = _numbers(df, IDX_COLS).rename(columns={"Index Name": "name", **IDX_COLS})
    df["name"] = df["name"].str.strip()
    return day, df[["name", *IDX_COLS.values()]]


def _load(day: date, folder: Path, url: str, parse, download: bool, older: bool) -> pd.DataFrame:
    path = folder / f"{day:%Y%m%d}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    raw = DATA / f"report_{day:%Y%m%d}.csv"  # saved by the first version of this app
    if folder == EOD and raw.exists():
        content = raw.read_bytes()
    elif download and day >= (OLDEST if older else first_day()):
        content = fetch(url.format(day))
    else:
        raise NoReport(day)
    actual, df = parse(content)
    if actual != day:  # NSE can serve the previous session's file for a non-trading day
        raise NoReport(day)
    _write_frame(path, df)
    return df


def load_eod(day: date, download: bool = True, older: bool = False) -> pd.DataFrame:
    """`older` allows a date before the last month; only a download the user asked for sets it."""
    return _load(day, EOD, REPORT, parse_eod, download, older)


def load_index_day(day: date, download: bool = True, older: bool = False) -> pd.DataFrame:
    return _load(day, IDX, INDEX_REPORT, parse_index, download, older)


# ---------- splits and bonuses ----------
def factor_from(purpose: str) -> float:
    """Price multiplier for days before the ex-date. 1.0 means no change."""
    p, f = purpose.upper(), 1.0
    m = re.search(r"BONUS\D*(\d+)\s*:\s*(\d+)", p)
    if m and int(m[1]) > 0:
        f *= int(m[2]) / (int(m[1]) + int(m[2]))
    m = re.search(r"(?:FV\s*SPL\w*|SPLI?T)\D*(\d+(?:\.\d+)?)\D+(\d+(?:\.\d+)?)", p)
    if m and 0 < float(m[2]) < float(m[1]):
        f *= float(m[2]) / float(m[1])
    return f


def dividend_from(purpose: str) -> float:
    """Total rupees per share announced in one notice."""
    found = re.findall(r"DIV\D*?(\d+(?:\.\d+)?)(?!\d*\.?\d*\s*%)", purpose.upper())
    return sum(map(float, found))


def _member(z, prefix):
    return z.read(next(n for n in z.namelist() if n.lower().startswith(prefix)))


def parse_actions(z) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(_member(z, "bc")), dtype=str, encoding="latin1")
    df.columns = df.columns.str.strip()
    df = df[["SYMBOL", "EX_DT", "PURPOSE"]].dropna().apply(lambda c: c.str.strip())
    iso = pd.to_datetime(df["EX_DT"], format="%Y-%m-%d", errors="coerce")
    df["ex"] = iso.fillna(pd.to_datetime(df["EX_DT"], format="%d/%m/%Y", errors="coerce"))
    df["factor"] = df["PURPOSE"].map(factor_from)
    df["dividend"] = df["PURPOSE"].map(dividend_from)
    return (df.rename(columns={"SYMBOL": "symbol", "PURPOSE": "purpose"})
            [["symbol", "ex", "factor", "dividend", "purpose"]].dropna().drop_duplicates())


def parse_market_cap(z) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(_member(z, "mcap")), dtype=str, encoding="latin1")
    df.columns = df.columns.str.strip()
    cap = next(c for c in df.columns if c.startswith("Market Cap"))
    out = pd.DataFrame({"symbol": df["Symbol"].str.strip(),
                        "market_cap": pd.to_numeric(df[cap].str.strip(), errors="coerce")})
    return out.dropna().sort_values("market_cap", ascending=False).drop_duplicates("symbol")


def parse_meetings(z) -> pd.DataFrame:
    text = " ".join(_member(z, "bm").decode("latin1").split())
    head = r"([A-Z0-9&\-]+) : (\d{1,2}-[A-Za-z]{3}-\d{4}) :"
    rows = []
    for m in re.finditer(head + r"(.*?)(?=" + head.replace("(", "(?:") + r"|$)", text):
        about = m[3].lower()
        topics = [label for key, label in (("result", "Financial results"), ("dividend", "Dividend"),
                  ("bonus", "Bonus"), ("split", "Share split"), ("sub-division", "Share split"),
                  ("buyback", "Buyback"), ("buy back", "Buyback"), ("fund rais", "Fund raising")) if key in about]
        rows.append((m[1], pd.to_datetime(m[2], format="%d-%b-%Y"),
                     ", ".join(dict.fromkeys(topics)) or "Other business"))
    return pd.DataFrame(rows, columns=["symbol", "date", "topic"]).drop_duplicates()


def load_bundle(day: date) -> None:
    """Corporate actions, market value and board meetings all come from one NSE file."""
    name = f"{day:%Y%m%d}.parquet"
    if (ACT / name).exists():
        return
    z = zipfile.ZipFile(io.BytesIO(fetch(BUNDLE.format(day))))
    for folder, parse in ((CAP, parse_market_cap), (MEET, parse_meetings)):
        try:
            _write_frame(folder / name, parse(z))
        except (StopIteration, KeyError):  # older bundles do not include every file
            pass
    _write_frame(ACT / name, parse_actions(z))


def load_pe(day: date) -> pd.DataFrame:
    path = PE / f"{day:%Y%m%d}.parquet"
    if not path.exists():
        df = pd.read_csv(io.BytesIO(fetch(PE_FILE.format(day))), dtype=str)
        df.columns = df.columns.str.strip()
        df = pd.DataFrame({"symbol": df["SYMBOL"].str.strip(),
                           "pe": pd.to_numeric(df["SYMBOL P/E"], errors="coerce")})
        _write_frame(path, df.dropna().drop_duplicates("symbol"))
    return pd.read_parquet(path)


def read_all(folder: Path, end: date) -> pd.DataFrame:
    """Every stored file up to `end`, with a `day` column."""
    parts = [pd.read_parquet(p).assign(day=pd.Timestamp(p.stem)) for p in sorted(folder.glob("*.parquet"))
             if p.stem <= f"{end:%Y%m%d}"]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def all_actions() -> pd.DataFrame:
    files = sorted(ACT.glob("*.parquet"))
    if not files:
        return pd.DataFrame({"symbol": [], "ex": pd.to_datetime([]), "factor": [], "dividend": [], "purpose": []})
    return pd.concat(map(pd.read_parquet, files)).drop_duplicates(["symbol", "ex", "purpose"])


# ---------- history ----------
def stored_days(folder: Path | None = None) -> list[date]:
    folder = folder or EOD
    days = {datetime.strptime(p.stem, "%Y%m%d").date() for p in folder.glob("*.parquet")}
    if folder == EOD:
        days |= {datetime.strptime(p.stem[7:], "%Y%m%d").date() for p in DATA.glob("report_*.csv")}
    return sorted(days)


def no_report_days() -> set[date]:
    if not CLOSED_DAYS.exists():
        return set()
    return {date.fromisoformat(d) for d in json.loads(CLOSED_DAYS.read_text())}


def holidays() -> list[date]:
    """Weekdays NSE was asked for and had no report. Known only for dates that have been downloaded."""
    return sorted(d for d in no_report_days() - set(stored_days()) if d.weekday() < 5)


def mark_no_report(day: date) -> None:
    days = no_report_days() | {day}
    write(CLOSED_DAYS, json.dumps(sorted(d.isoformat() for d in days)).encode())


def unbroken_days(end: date, folder: Path | None = None) -> list[date]:
    """Stored sessions up to `end`, stopping at the first weekday we know nothing about.

    Indicators computed across a hole would look right and be wrong.
    """
    stored, closed = set(stored_days(folder)), no_report_days()
    out, day = [], end
    while stored and day >= min(stored):
        if day in stored:
            out.append(day)
        elif day.weekday() < 5 and day not in closed:
            break
        day -= timedelta(days=1)
    return out[::-1]


FIELDS = ["open", "high", "low", "close", "volume", "deliv", "deliv_pct", "last", "prev"]


def price_history(end: date, days: list[date] | None = None) -> dict[str, pd.DataFrame]:
    """Field -> table of dates by symbols, adjusted for splits and bonuses up to `end`."""
    days = unbroken_days(end) if days is None else days
    if not days:
        return {}
    long = pd.concat([load_eod(d, download=False).assign(date=pd.Timestamp(d)) for d in days])
    wide = {f: long.pivot(index="date", columns="symbol", values=f) for f in FIELDS}
    acts = all_actions()
    acts = acts[(acts["factor"] < 1) & (acts["ex"] <= pd.Timestamp(end))]
    # One event can be listed more than once with slightly different wording.
    acts = acts.drop_duplicates(["symbol", "ex", "factor"])
    for a in acts.itertuples():
        if a.symbol not in wide["close"].columns:
            continue
        before = wide["close"].index < a.ex
        for f in ("open", "high", "low", "close", "last"):
            wide[f].loc[before, a.symbol] *= a.factor
        for f in ("volume", "deliv"):
            wide[f].loc[before, a.symbol] /= a.factor
        # "prev" on the ex-date is quoted on the old basis too.
        upto = wide["close"].index <= a.ex
        wide["prev"].loc[upto, a.symbol] *= a.factor
    return wide


def unexplained_gaps(wide: dict[str, pd.DataFrame]) -> pd.Series:
    """Latest date on which each symbol opened 25%+ away from its previous close."""
    gap = (wide["open"] / wide["prev"] - 1).abs() >= 0.25
    hit = gap.any()
    return gap.loc[:, hit].apply(lambda c: c[c].index[-1]) if hit.any() else pd.Series(dtype="datetime64[ns]")


def index_history(end: date, days: list[date] | None = None) -> pd.DataFrame:
    days = unbroken_days(end, IDX) if days is None else days
    if not days:
        return pd.DataFrame(columns=["name", "date", *IDX_COLS.values()])
    return pd.concat([load_index_day(d, download=False).assign(date=pd.Timestamp(d)) for d in days])


# ---------- company lists ----------
def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _member_path(name: str) -> Path | None:
    name = ALIASES.get(name, name)
    for p in (MEM / f"{_slug(name)}.csv", MEM / f"{name}.csv"):
        if p.exists():
            return p
    return None


def has_members(name: str) -> bool:
    return _member_path(name) is not None


def members(name: str) -> pd.DataFrame:
    path = _member_path(name)
    if path is None:
        raise NoReport(name)
    df = pd.read_csv(path).rename(columns=lambda c: c.strip())
    df = df.rename(columns={"Company Name": "company", "Industry": "industry", "Symbol": "symbol"})
    return df[["symbol", "company", "industry"]].drop_duplicates("symbol")


def _size_fits(name: str, content: bytes) -> bool:
    """A "Momentum 30" list must hold about 30 companies; NSE's file names can be misleading."""
    sizes = [int(n) for n in re.findall(r"\d+", name)]
    rows = len(content.decode("utf-8", "replace").strip().splitlines()) - 1
    return name in CONFIRMED or not sizes or any(abs(rows - n) <= max(1, n * 0.03) for n in sizes)


def download_members(name: str) -> bool:
    for filename in MEMBER_FILES.get(name, []):
        try:
            content = fetch(MEMBERS + filename)
        except NoReport:
            continue
        if b"Symbol" in content[:300] and _size_fits(name, content):
            write(MEM / f"{_slug(name)}.csv", content)
            return True
    return False


# ---------- number formats ----------
def indian(n: float) -> str:
    """14151721 -> 1,41,51,721"""
    if n is None or pd.isna(n):
        return "n/a"
    sign, s = ("-" if n < 0 else ""), str(abs(int(round(n))))
    head, tail, parts = s[:-3], s[-3:], []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return sign + ",".join(parts + [tail])


def rupees(x: float) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    whole, dec = f"{abs(x):.2f}".split(".")
    return f"{'-' if x < 0 else ''}{indian(int(whole))}.{dec}"


def finite(x) -> bool:
    return x is not None and np.isfinite(x)
