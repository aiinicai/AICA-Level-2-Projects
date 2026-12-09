#!/usr/bin/env python3
"""
CAR Super Breakout Scanner - by CA Ajay Aggarwal  (single-file edition)
=======================================================================

Educational NSE stock screener: CAR breakouts, breakout levels, penny watch, target tracker, backtest,
AI news sentiment, a full admin console and the scheduled daily engine - all in this one file.

AICA LEVEL 2 CAPSTONE EDITION: the subscription / UPI payment module of the private app is removed.
Every account that signs up gets full access, so evaluators can see every page.

HOW TO RUN
----------
    python car_scanner.py                 # first run installs missing packages, then opens the app
    python car_scanner.py --port 8502     # use another port
    streamlit run car_scanner.py          # also works

The FIRST account that signs up becomes ADMIN; later accounts get full (paid-level) access. Then open Admin -> Jobs & logs -> "Full daily engine"
(the first run takes about 5-10 minutes).

WHAT'S NEW (upgrade stages 1-5; every threshold is an Admin -> Signal settings value)
--------------------------------------------------------------------------------------
 1. Login page: win rate shows only after MIN_CLOSED_FOR_WIN_RATE signals closed; backtest headline shown separately.
 2. One card per stock per day (short + long together); no duplicate while a signal is active; cool-off after target/SL
    (COOLOFF_DAYS); SL_METHOD = sma_pct | atr (ATR stop, min/max risk); long-term filter uses 3-year revenue CAGR +
    profit growth (falls back with a note); penny category can be switched off (PENNY_ENABLED).
 3. Backtest page + `--job backtest`: replays the live rules on 3-5 years of history (no look-ahead, costs, position
    limit, Nifty comparison). Long/penny are technical-only because history of fundamentals/news is not available.
 4. SENTIMENT_ENGINE = vader | finbert | llm (cached, with fallbacks); plain-English signal notes (Claude or template);
    SCORE_WEIGHTS_MODE = fixed | learned (fit on the backtest from the Backtest page).
 5. Failed price downloads are retried with back-off; Admin dashboard has a Data health panel; stale-data warning;
    stocks with a data glitch (unadjusted split/demerger) are flagged and withheld from signals (GLITCH_*).
 Safety: the first start with this version adds the new columns/tables to the existing database (nothing is deleted).

WINDOWS EXE
-----------
CAR_Scanner.exe (built from this file with PyInstaller) needs no Python: double-click it to open the app
(keep its console window open), or run `CAR_Scanner.exe --job daily`, `CAR_Scanner.exe --install-task`.

YOUR DATA (linked with OneDrive)
--------------------------------
The database, payment screenshots and daily backups live in "<your OneDrive>\\CAR Scanner Data" (found
automatically), so they sync to OneDrive and come back on any computer where you sign in to OneDrive.
Use the app on one computer at a time. Admin -> Data & backup shows the folder, backups and restore;
`--backup` makes a backup from the command line. Without OneDrive the data stays in ./car_data.

SCHEDULED ENGINE (4:30 PM IST on trading days)
----------------------------------------------
    python car_scanner.py --job daily     # full run (skips weekends / NSE holidays; add --force to override)
    python car_scanner.py --job news      # news & sentiment only (every 2 hours)
    python car_scanner.py --job events    # corporate events only
    python car_scanner.py --job tracker   # Target Tracker only
    python car_scanner.py --install-task  # Windows: create the 4:30 PM + 2-hourly news scheduled tasks
    python car_scanner.py --uninstall-task

OPTIONAL SETTINGS (environment variables or a .env file next to this script)
----------------------------------------------------------------------------
    DATABASE_URL       Postgres / Supabase connection string (default: SQLite app.db in the data folder)
    SECRET_KEY         signs the "remember me" cookie (auto-generated if empty)
    ANTHROPIC_API_KEY  Claude news sentiment; without it VADER + finance keywords are used
    ANTHROPIC_MODEL    default claude-haiku-4-5
    APP_DATA_DIR       folder for the database, uploads and backups (default: OneDrive\\CAR Scanner Data)

DEPLOYMENT (Streamlit Community Cloud)
--------------------------------------
The Community Cloud file system is temporary: put DATABASE_URL (Supabase Postgres) in the app's Secrets,
create requirements.txt with `python car_scanner.py --write-requirements`, and run the engine from a
GitHub Actions cron: `python car_scanner.py --job daily` at 11:00 UTC (4:30 PM IST), Monday-Friday.

Educational screener signals only. Not investment advice. CA Ajay Aggarwal is not a SEBI-registered
Research Analyst. Stock market investments are subject to market risks; past performance does not
guarantee future returns.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import html
import importlib
import importlib.util
import io
import ipaddress
import json
import logging
import math
import os
import re
import secrets
import shutil
import socket
import string
import subprocess
import sys
import threading
import time
import types
import urllib.parse
import uuid
import warnings
from calendar import timegm
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path

# AICA Level 2 capstone edition: no subscriptions/UPI payments; every signed-up user gets full access.
CAPSTONE_EDITION = True

FROZEN = bool(getattr(sys, "frozen", False))  # True inside the PyInstaller-built CAR_Scanner.exe
APP_FILE = Path(__file__).resolve()
BASE_DIR = Path(sys.executable).resolve().parent if FROZEN else APP_FILE.parent  # data lives next to the exe
_UNDER_STREAMLIT = "streamlit" in sys.modules  # True when executed by the Streamlit server

# =====================================================================================================
# 0. FIRST-RUN DEPENDENCY CHECK (only when started with plain `python car_scanner.py ...`)
# =====================================================================================================
REQUIRED_PACKAGES = {  # import name -> pip requirement
    "streamlit": "streamlit>=1.45.0",
    "sqlalchemy": "SQLAlchemy>=2.0.30",
    "pandas": "pandas>=2.1",
    "numpy": "numpy>=1.26",
    "yfinance": "yfinance>=0.2.54",
    "feedparser": "feedparser>=6.0.11",
    "requests": "requests>=2.31",
    "bs4": "beautifulsoup4>=4.12",
    "plotly": "plotly>=5.22",
    "openpyxl": "openpyxl>=3.1.2",
    "qrcode": "qrcode[pil]>=7.4",
    "PIL": "Pillow>=10.3",
    "bcrypt": "bcrypt>=4.1",
    "dotenv": "python-dotenv>=1.0",
    "vaderSentiment": "vaderSentiment>=3.3.2",
}
MIN_VERSIONS = {"streamlit": ("streamlit", (1, 45, 0)), "sqlalchemy": ("SQLAlchemy", (2, 0, 30)),
                "pandas": ("pandas", (2, 1, 0))}


def _peek_env(key: str) -> str:
    """Read a setting from the environment or the .env file (before python-dotenv is available)."""
    val = os.environ.get(key)
    if val:
        return val
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line.startswith(f"{key}=") or line.startswith(f"{key} ="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            pass
    return ""


def _optional_packages() -> dict:
    extra = {}
    if _peek_env("ANTHROPIC_API_KEY"):
        extra["anthropic"] = "anthropic>=0.40"
    if _peek_env("DATABASE_URL").lower().startswith(("postgres://", "postgresql")):
        extra["psycopg2"] = "psycopg2-binary>=2.9.9"
    return extra


def _version_ok(dist: str, minimum: tuple) -> bool:
    try:
        from importlib.metadata import version

        parts = []
        for chunk in re.split(r"[.+\-]", version(dist))[:3]:
            m = re.match(r"\d+", chunk)
            parts.append(int(m.group()) if m else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts) >= minimum
    except Exception:
        return False


def _ensure_packages() -> None:
    wanted = {**REQUIRED_PACKAGES, **_optional_packages()}
    missing = []
    for mod, spec in wanted.items():
        if importlib.util.find_spec(mod) is None:
            missing.append(spec)
        elif mod in MIN_VERSIONS and not _version_ok(*MIN_VERSIONS[mod]):
            missing.append(spec)
    if not missing:
        return
    print("CAR Scanner - installing missing / outdated packages (first run only):\n  " + "\n  ".join(missing),
          flush=True)
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *missing])
    except Exception as exc:
        quoted = " ".join(f'"{m}"' for m in missing)
        print(f"\nAutomatic install failed ({exc}).\nInstall manually and run again:\n  "
              f'"{sys.executable}" -m pip install {quoted}', flush=True)
        sys.exit(1)
    importlib.invalidate_caches()


if __name__ == "__main__" and not _UNDER_STREAMLIT and not FROZEN and "--no-install" not in sys.argv:
    _ensure_packages()

# --------------------------------------------------------------------------------- third-party imports
import bcrypt  # noqa: E402
import feedparser  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import qrcode  # noqa: E402
import requests  # noqa: E402
import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402
from PIL import Image  # noqa: E402
from plotly.subplots import make_subplots  # noqa: E402
from sqlalchemy import (Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text,  # noqa: E402
                        UniqueConstraint, and_, create_engine, delete, event, func, insert, or_, select, update)
from sqlalchemy.engine import URL, make_url  # noqa: E402
from sqlalchemy.orm import declarative_base, sessionmaker  # noqa: E402

if not _UNDER_STREAMLIT:  # CLI / exe start-up: the page-cache decorators below are created before Streamlit runs
    logging.getLogger("streamlit.runtime.caching.cache_data_api").setLevel(logging.ERROR)

try:
    from dotenv import load_dotenv
except ImportError:  # optional
    load_dotenv = None
try:
    from bs4 import MarkupResemblesLocatorWarning

    warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)
except Exception:
    pass

# =====================================================================================================
# 1. CONFIGURATION & PROCESS-WIDE RUNTIME STORE
# =====================================================================================================
if load_dotenv is not None:
    load_dotenv(BASE_DIR / ".env")

def _onedrive_roots() -> list[Path]:
    """The user's OneDrive folders (business first), from environment variables and the registry."""
    found: list[Path] = []
    for var in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer"):
        val = os.environ.get(var)
        if val and Path(val).is_dir():
            found.append(Path(val))
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\OneDrive\Accounts") as accounts:
                for i in range(64):
                    try:
                        name = winreg.EnumKey(accounts, i)
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(accounts, name) as acc:
                            folder = winreg.QueryValueEx(acc, "UserFolder")[0]
                        if folder and Path(folder).is_dir():
                            found.append(Path(folder))
                    except OSError:
                        continue
        except OSError:
            pass
    unique: list[Path] = []
    for p in found:
        if all(str(p).lower() != str(q).lower() for q in unique):
            unique.append(p)
    return unique


def _choose_data_dir() -> tuple[Path, str]:
    """APP_DATA_DIR if set, else '<your OneDrive>/CAR Scanner Data', else 'car_data' next to the app."""
    override = (os.environ.get("APP_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve(), "custom folder (APP_DATA_DIR)"
    roots = _onedrive_roots()
    if roots:
        return roots[0] / "CAR Scanner Data", "OneDrive"
    return BASE_DIR / "car_data", "local folder next to the app"


DATA_DIR, DATA_LOCATION = _choose_data_dir()
LEGACY_DATA_DIR = BASE_DIR / "car_data"  # where earlier versions kept data (copied over automatically)
ON_ONEDRIVE = "onedrive" in str(DATA_DIR).lower()
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
LOCAL_DIR = (Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "CARScanner" if os.name == "nt"
             else Path.home() / ".car_scanner")
CACHE_DIR = LOCAL_DIR / "cache"  # machine-specific files (cache, logs) stay off OneDrive
LOG_DIR = LOCAL_DIR / "logs"
for _d in (DATA_DIR, UPLOAD_DIR, UPLOAD_DIR / "payments", BACKUP_DIR, CACHE_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))  # India has no DST, a fixed offset is exact
APP_NAME = "CAR Super Breakout Scanner"
OWNER_NAME = "CA Ajay Aggarwal"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
DEFAULT_MODEL = "claude-haiku-4-5"

log = logging.getLogger("car")
logging.getLogger("yfinance").setLevel(logging.CRITICAL)
logging.getLogger("peewee").setLevel(logging.WARNING)


def _runtime_store() -> dict:
    """A dict that survives Streamlit reruns (the script is re-executed on every interaction)."""
    mod = sys.modules.get("_car_runtime")
    if mod is None:
        mod = types.ModuleType("_car_runtime")
        sys.modules["_car_runtime"] = mod
    return mod.__dict__


def singleton(key: str, factory):
    store = _runtime_store()
    lock = store.setdefault("__car_lock__", threading.RLock())
    with lock:
        if key not in store:
            store[key] = factory()
        return store[key]


def get_env(key: str, default=None):
    """Environment variable / .env first, then Streamlit secrets, then the default."""
    val = os.environ.get(key)
    if val not in (None, ""):
        return val
    if _UNDER_STREAMLIT:
        try:
            # only touch st.secrets when a secrets.toml exists (otherwise Streamlit shows an error box)
            if st.secrets.load_if_toml_exists() and key in st.secrets:
                v = st.secrets[key]
                if v not in (None, ""):
                    return str(v)
        except Exception:
            pass
    return default


def now_ist() -> datetime:
    """Current IST time as a naive datetime (what the database stores)."""
    return datetime.now(IST).replace(tzinfo=None)


def today_ist() -> date:
    return now_ist().date()


def get_secret_key() -> str:
    key = get_env("SECRET_KEY")
    if key:
        return str(key)
    path = DATA_DIR / ".secret_key"
    if path.exists():
        existing = path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    key = secrets.token_hex(32)
    path.write_text(key, encoding="utf-8")
    return key


def _num(v):
    """float or None (NaN / inf / junk -> None)."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _ok(v) -> bool:
    return _num(v) is not None


# =====================================================================================================
# 2. EMBEDDED SEED DATA (stock universe, penny watchlist, NSE holidays)
# =====================================================================================================
UNIVERSE_CSV = """symbol,name,sector
HDFCBANK,HDFC Bank Limited,Banking
ICICIBANK,ICICI Bank Limited,Banking
SBIN,State Bank of India,Banking
KOTAKBANK,Kotak Mahindra Bank Limited,Banking
AXISBANK,Axis Bank Limited,Banking
INDUSINDBK,IndusInd Bank Limited,Banking
BANKBARODA,Bank of Baroda,Banking
PNB,Punjab National Bank,Banking
CANBK,Canara Bank,Banking
UNIONBANK,Union Bank of India,Banking
IDFCFIRSTB,IDFC First Bank Limited,Banking
FEDERALBNK,The Federal Bank Limited,Banking
AUBANK,AU Small Finance Bank Limited,Banking
BANDHANBNK,Bandhan Bank Limited,Banking
RBLBANK,RBL Bank Limited,Banking
YESBANK,Yes Bank Limited,Banking
INDIANB,Indian Bank,Banking
BANKINDIA,Bank of India,Banking
MAHABANK,Bank of Maharashtra,Banking
IDBI,IDBI Bank Limited,Banking
CUB,City Union Bank Limited,Banking
BAJFINANCE,Bajaj Finance Limited,Financial Services
BAJAJFINSV,Bajaj Finserv Limited,Financial Services
BAJAJHLDNG,Bajaj Holdings & Investment Limited,Financial Services
BAJAJHFL,Bajaj Housing Finance Limited,Financial Services
CHOLAFIN,Cholamandalam Investment and Finance Company Limited,Financial Services
SHRIRAMFIN,Shriram Finance Limited,Financial Services
MUTHOOTFIN,Muthoot Finance Limited,Financial Services
MANAPPURAM,Manappuram Finance Limited,Financial Services
SUNDARMFIN,Sundaram Finance Limited,Financial Services
LICHSGFIN,LIC Housing Finance Limited,Financial Services
PNBHOUSING,PNB Housing Finance Limited,Financial Services
SBICARD,SBI Cards and Payment Services Limited,Financial Services
M&MFIN,Mahindra & Mahindra Financial Services Limited,Financial Services
POONAWALLA,Poonawalla Fincorp Limited,Financial Services
ABCAPITAL,Aditya Birla Capital Limited,Financial Services
LTF,L&T Finance Limited,Financial Services
IIFL,IIFL Finance Limited,Financial Services
SAMMAANCAP,Sammaan Capital Limited,Financial Services
JIOFIN,Jio Financial Services Limited,Financial Services
PFC,Power Finance Corporation Limited,Financial Services
RECLTD,REC Limited,Financial Services
IRFC,Indian Railway Finance Corporation Limited,Financial Services
HUDCO,Housing & Urban Development Corporation Limited,Financial Services
IREDA,Indian Renewable Energy Development Agency Limited,Financial Services
MOTILALOFS,Motilal Oswal Financial Services Limited,Capital Markets
HDFCLIFE,HDFC Life Insurance Company Limited,Insurance
SBILIFE,SBI Life Insurance Company Limited,Insurance
ICICIPRULI,ICICI Prudential Life Insurance Company Limited,Insurance
ICICIGI,ICICI Lombard General Insurance Company Limited,Insurance
LICI,Life Insurance Corporation of India,Insurance
MFSL,Max Financial Services Limited,Insurance
STARHEALTH,Star Health and Allied Insurance Company Limited,Insurance
NIACL,The New India Assurance Company Limited,Insurance
GICRE,General Insurance Corporation of India,Insurance
HDFCAMC,HDFC Asset Management Company Limited,Capital Markets
NAM-INDIA,Nippon Life India Asset Management Limited,Capital Markets
360ONE,360 ONE WAM Limited,Capital Markets
NUVAMA,Nuvama Wealth Management Limited,Capital Markets
BSE,BSE Limited,Capital Markets
MCX,Multi Commodity Exchange of India Limited,Capital Markets
CDSL,Central Depository Services (India) Limited,Capital Markets
CAMS,Computer Age Management Services Limited,Capital Markets
KFINTECH,KFin Technologies Limited,Capital Markets
ANGELONE,Angel One Limited,Capital Markets
POLICYBZR,PB Fintech Limited,Fintech
PAYTM,One 97 Communications Limited,Fintech
TCS,Tata Consultancy Services Limited,IT
INFY,Infosys Limited,IT
HCLTECH,HCL Technologies Limited,IT
WIPRO,Wipro Limited,IT
TECHM,Tech Mahindra Limited,IT
LTM,LTM Limited (formerly LTIMindtree),IT
MPHASIS,Mphasis Limited,IT
PERSISTENT,Persistent Systems Limited,IT
COFORGE,Coforge Limited,IT
LTTS,L&T Technology Services Limited,IT
OFSS,Oracle Financial Services Software Limited,IT
KPITTECH,KPIT Technologies Limited,IT
TATAELXSI,Tata Elxsi Limited,IT
TATATECH,Tata Technologies Limited,IT
CYIENT,Cyient Limited,IT
BSOFT,Birlasoft Limited,IT
NAUKRI,Info Edge (India) Limited,Internet
MARUTI,Maruti Suzuki India Limited,Automobile
M&M,Mahindra & Mahindra Limited,Automobile
TMPV,Tata Motors Passenger Vehicles Limited,Automobile
TMCV,Tata Motors CV Limited,Automobile
BAJAJ-AUTO,Bajaj Auto Limited,Automobile
HEROMOTOCO,Hero MotoCorp Limited,Automobile
EICHERMOT,Eicher Motors Limited,Automobile
TVSMOTOR,TVS Motor Company Limited,Automobile
ASHOKLEY,Ashok Leyland Limited,Automobile
HYUNDAI,Hyundai Motor India Limited,Automobile
ESCORTS,Escorts Kubota Limited,Automobile
BOSCHLTD,Bosch Limited,Auto Components
MOTHERSON,Samvardhana Motherson International Limited,Auto Components
BHARATFORG,Bharat Forge Limited,Auto Components
EXIDEIND,Exide Industries Limited,Auto Components
MRF,MRF Limited,Auto Components
BALKRISIND,Balkrishna Industries Limited,Auto Components
APOLLOTYRE,Apollo Tyres Limited,Auto Components
CEATLTD,CEAT Limited,Auto Components
TIINDIA,Tube Investments of India Limited,Auto Components
SONACOMS,Sona BLW Precision Forgings Limited,Auto Components
UNOMINDA,UNO Minda Limited,Auto Components
ENDURANCE,Endurance Technologies Limited,Auto Components
SCHAEFFLER,Schaeffler India Limited,Auto Components
HINDUNILVR,Hindustan Unilever Limited,FMCG
ITC,ITC Limited,FMCG
NESTLEIND,Nestle India Limited,FMCG
BRITANNIA,Britannia Industries Limited,FMCG
TATACONSUM,Tata Consumer Products Limited,FMCG
DABUR,Dabur India Limited,FMCG
MARICO,Marico Limited,FMCG
GODREJCP,Godrej Consumer Products Limited,FMCG
COLPAL,Colgate-Palmolive (India) Limited,FMCG
EMAMILTD,Emami Limited,FMCG
VBL,Varun Beverages Limited,FMCG
UNITDSPR,United Spirits Limited,FMCG
UBL,United Breweries Limited,FMCG
RADICO,Radico Khaitan Limited,FMCG
PATANJALI,Patanjali Foods Limited,FMCG
AWL,AWL Agri Business Limited,FMCG
SUNPHARMA,Sun Pharmaceutical Industries Limited,Pharma
DRREDDY,Dr. Reddy's Laboratories Limited,Pharma
CIPLA,Cipla Limited,Pharma
DIVISLAB,Divi's Laboratories Limited,Pharma
LUPIN,Lupin Limited,Pharma
AUROPHARMA,Aurobindo Pharma Limited,Pharma
ZYDUSLIFE,Zydus Lifesciences Limited,Pharma
TORNTPHARM,Torrent Pharmaceuticals Limited,Pharma
ALKEM,Alkem Laboratories Limited,Pharma
BIOCON,Biocon Limited,Pharma
GLENMARK,Glenmark Pharmaceuticals Limited,Pharma
MANKIND,Mankind Pharma Limited,Pharma
LAURUSLABS,Laurus Labs Limited,Pharma
IPCALAB,IPCA Laboratories Limited,Pharma
GRANULES,Granules India Limited,Pharma
AJANTPHARM,Ajanta Pharma Limited,Pharma
GLAND,Gland Pharma Limited,Pharma
NATCOPHARM,Natco Pharma Limited,Pharma
PPLPHARMA,Piramal Pharma Limited,Pharma
ABBOTINDIA,Abbott India Limited,Pharma
SYNGENE,Syngene International Limited,Pharma
APOLLOHOSP,Apollo Hospitals Enterprise Limited,Healthcare
MAXHEALTH,Max Healthcare Institute Limited,Healthcare
FORTIS,Fortis Healthcare Limited,Healthcare
LALPATHLAB,Dr. Lal PathLabs Limited,Healthcare
ASTERDM,Aster DM Healthcare Limited,Healthcare
TATASTEEL,Tata Steel Limited,Metals & Mining
JSWSTEEL,JSW Steel Limited,Metals & Mining
HINDALCO,Hindalco Industries Limited,Metals & Mining
VEDL,Vedanta Limited,Metals & Mining
SAIL,Steel Authority of India Limited,Metals & Mining
JINDALSTEL,Jindal Steel & Power Limited,Metals & Mining
NMDC,NMDC Limited,Metals & Mining
NATIONALUM,National Aluminium Company Limited,Metals & Mining
HINDZINC,Hindustan Zinc Limited,Metals & Mining
COALINDIA,Coal India Limited,Metals & Mining
APLAPOLLO,APL Apollo Tubes Limited,Metals & Mining
JSL,Jindal Stainless Limited,Metals & Mining
HINDCOPPER,Hindustan Copper Limited,Metals & Mining
WELCORP,Welspun Corp Limited,Metals & Mining
RELIANCE,Reliance Industries Limited,Oil & Gas
ONGC,Oil & Natural Gas Corporation Limited,Oil & Gas
IOC,Indian Oil Corporation Limited,Oil & Gas
BPCL,Bharat Petroleum Corporation Limited,Oil & Gas
HINDPETRO,Hindustan Petroleum Corporation Limited,Oil & Gas
GAIL,GAIL (India) Limited,Oil & Gas
OIL,Oil India Limited,Oil & Gas
PETRONET,Petronet LNG Limited,Oil & Gas
IGL,Indraprastha Gas Limited,Oil & Gas
MGL,Mahanagar Gas Limited,Oil & Gas
GUJGASLTD,Gujarat Gas Limited,Oil & Gas
GSPL,Gujarat State Petronet Limited,Oil & Gas
ATGL,Adani Total Gas Limited,Oil & Gas
CASTROLIND,Castrol India Limited,Oil & Gas
NTPC,NTPC Limited,Power
POWERGRID,Power Grid Corporation of India Limited,Power
TATAPOWER,Tata Power Company Limited,Power
ADANIGREEN,Adani Green Energy Limited,Power
ADANIPOWER,Adani Power Limited,Power
ADANIENSOL,Adani Energy Solutions Limited,Power
NHPC,NHPC Limited,Power
SJVN,SJVN Limited,Power
NLCINDIA,NLC India Limited,Power
TORNTPOWER,Torrent Power Limited,Power
JSWENERGY,JSW Energy Limited,Power
CESC,CESC Limited,Power
NTPCGREEN,NTPC Green Energy Limited,Power
IEX,Indian Energy Exchange Limited,Power
SUZLON,Suzlon Energy Limited,Renewable Energy
INOXWIND,Inox Wind Limited,Renewable Energy
WAAREEENER,Waaree Energies Limited,Renewable Energy
PREMIERENE,Premier Energies Limited,Renewable Energy
LT,Larsen & Toubro Limited,Capital Goods
SIEMENS,Siemens Limited,Capital Goods
ENRIN,Siemens Energy India Limited,Capital Goods
ABB,ABB India Limited,Capital Goods
CGPOWER,CG Power and Industrial Solutions Limited,Capital Goods
POLYCAB,Polycab India Limited,Capital Goods
KEI,KEI Industries Limited,Capital Goods
APARINDS,Apar Industries Limited,Capital Goods
CUMMINSIND,Cummins India Limited,Capital Goods
BHEL,Bharat Heavy Electricals Limited,Capital Goods
THERMAX,Thermax Limited,Capital Goods
AIAENG,AIA Engineering Limited,Capital Goods
TIMKEN,Timken India Limited,Capital Goods
HONAUT,Honeywell Automation India Limited,Capital Goods
SUPREMEIND,Supreme Industries Limited,Capital Goods
ASTRAL,Astral Limited,Capital Goods
TITAGARH,Titagarh Rail Systems Limited,Capital Goods
KEC,KEC International Limited,Construction
KPIL,Kalpataru Projects International Limited,Construction
NCC,NCC Limited,Construction
NBCC,NBCC (India) Limited,Construction
IRB,IRB Infrastructure Developers Limited,Construction
IRCON,IRCON International Limited,Construction
RVNL,Rail Vikas Nigam Limited,Construction
GMRAIRPORT,GMR Airports Limited,Infrastructure
ADANIPORTS,Adani Ports and Special Economic Zone Limited,Infrastructure
JSWINFRA,JSW Infrastructure Limited,Infrastructure
ADANIENT,Adani Enterprises Limited,Diversified
GRASIM,Grasim Industries Limited,Diversified
GODREJIND,Godrej Industries Limited,Diversified
CONCOR,Container Corporation of India Limited,Logistics
DELHIVERY,Delhivery Limited,Logistics
INDIGO,InterGlobe Aviation Limited,Aviation
IRCTC,Indian Railway Catering And Tourism Corporation Limited,Services
BEL,Bharat Electronics Limited,Defence
HAL,Hindustan Aeronautics Limited,Defence
BDL,Bharat Dynamics Limited,Defence
MAZDOCK,Mazagon Dock Shipbuilders Limited,Defence
COCHINSHIP,Cochin Shipyard Limited,Defence
SOLARINDS,Solar Industries India Limited,Defence
BEML,BEML Limited,Defence
DIXON,Dixon Technologies (India) Limited,Consumer Durables
KAYNES,Kaynes Technology India Limited,Electronics
AMBER,Amber Enterprises India Limited,Consumer Durables
PGEL,PG Electroplast Limited,Consumer Durables
HAVELLS,Havells India Limited,Consumer Durables
BLUESTARCO,Blue Star Limited,Consumer Durables
VOLTAS,Voltas Limited,Consumer Durables
CROMPTON,Crompton Greaves Consumer Electricals Limited,Consumer Durables
WHIRLPOOL,Whirlpool of India Limited,Consumer Durables
KAJARIACER,Kajaria Ceramics Limited,Consumer Durables
TITAN,Titan Company Limited,Consumer Durables
KALYANKJIL,Kalyan Jewellers India Limited,Consumer Durables
BATAINDIA,Bata India Limited,Consumer Durables
ULTRACEMCO,UltraTech Cement Limited,Cement
SHREECEM,Shree Cement Limited,Cement
AMBUJACEM,Ambuja Cements Limited,Cement
ACC,ACC Limited,Cement
DALBHARAT,Dalmia Bharat Limited,Cement
JKCEMENT,JK Cement Limited,Cement
RAMCOCEM,The Ramco Cements Limited,Cement
PIDILITIND,Pidilite Industries Limited,Chemicals
SRF,SRF Limited,Chemicals
PIIND,PI Industries Limited,Chemicals
UPL,UPL Limited,Chemicals
DEEPAKNTR,Deepak Nitrite Limited,Chemicals
TATACHEM,Tata Chemicals Limited,Chemicals
AARTIIND,Aarti Industries Limited,Chemicals
NAVINFLUOR,Navin Fluorine International Limited,Chemicals
ATUL,Atul Limited,Chemicals
LINDEINDIA,Linde India Limited,Chemicals
COROMANDEL,Coromandel International Limited,Fertilisers
CHAMBLFERT,Chambal Fertilisers and Chemicals Limited,Fertilisers
ASIANPAINT,Asian Paints Limited,Paints
BERGEPAINT,Berger Paints India Limited,Paints
TRENT,Trent Limited,Retail
DMART,Avenue Supermarts Limited,Retail
PAGEIND,Page Industries Limited,Textiles
ABFRL,Aditya Birla Fashion and Retail Limited,Retail
VMM,Vishal Mega Mart Limited,Retail
NYKAA,FSN E-Commerce Ventures Limited,Retail
ETERNAL,Eternal Limited,Internet
SWIGGY,Swiggy Limited,Internet
JUBLFOOD,Jubilant FoodWorks Limited,QSR
DEVYANI,Devyani International Limited,QSR
INDHOTEL,The Indian Hotels Company Limited,Hotels
ITCHOTELS,ITC Hotels Limited,Hotels
PVRINOX,PVR INOX Limited,Media
SUNTV,Sun TV Network Limited,Media
BHARTIARTL,Bharti Airtel Limited,Telecom
BHARTIHEXA,Bharti Hexacom Limited,Telecom
IDEA,Vodafone Idea Limited,Telecom
INDUSTOWER,Indus Towers Limited,Telecom
TATACOMM,Tata Communications Limited,Telecom
HFCL,HFCL Limited,Telecom
DLF,DLF Limited,Realty
GODREJPROP,Godrej Properties Limited,Realty
OBEROIRLTY,Oberoi Realty Limited,Realty
PRESTIGE,Prestige Estates Projects Limited,Realty
LODHA,Lodha Developers Limited,Realty
PHOENIXLTD,The Phoenix Mills Limited,Realty
BRIGADE,Brigade Enterprises Limited,Realty
"""

PENNY_CSV = """symbol,name,sector
IOB,Indian Overseas Bank,Banking
UCOBANK,UCO Bank,Banking
CENTRALBK,Central Bank of India,Banking
PSB,Punjab & Sind Bank,Banking
SOUTHBANK,The South Indian Bank Limited,Banking
JPPOWER,Jaiprakash Power Ventures Limited,Power
RPOWER,Reliance Power Limited,Power
RTNPOWER,RattanIndia Power Limited,Power
RTNINDIA,RattanIndia Enterprises Limited,Diversified
GTLINFRA,GTL Infrastructure Limited,Telecom
HCC,Hindustan Construction Company Limited,Construction
IFCI,IFCI Limited,Financial Services
TRIDENT,Trident Limited,Textiles
ALOKINDS,Alok Industries Limited,Textiles
NETWORK18,Network18 Media & Investments Limited,Media
DISHTV,Dish TV India Limited,Media
BAJAJHIND,Bajaj Hindusthan Sugar Limited,Sugar
RENUKA,Shree Renuka Sugars Limited,Sugar
MMTC,MMTC Limited,Trading
PCJEWELLER,PC Jeweller Limited,Consumer Durables
EASEMYTRIP,Easy Trip Planners Limited,Travel
SUBEXLTD,Subex Limited,IT
VIKASLIFE,Vikas Lifecare Limited,Chemicals
FCSSOFT,FCS Software Solutions Limited,IT
URJA,Urja Global Limited,Power
TTML,Tata Teleservices (Maharashtra) Limited,Telecom
MOREPENLAB,Morepen Laboratories Limited,Pharma
JISLJALEQS,Jain Irrigation Systems Limited,Capital Goods
"""

HOLIDAYS_CSV = """date,description
2026-01-26,Republic Day
2026-03-03,Holi
2026-03-26,Shri Ram Navami
2026-03-31,Shri Mahavir Jayanti
2026-04-03,Good Friday
2026-04-14,Dr. Baba Saheb Ambedkar Jayanti
2026-05-01,Maharashtra Day
2026-05-28,Bakri Id
2026-06-26,Muharram
2026-09-14,Ganesh Chaturthi
2026-10-02,Mahatma Gandhi Jayanti
2026-10-20,Dussehra
2026-11-10,Diwali Balipratipada
2026-11-24,Prakash Gurpurb Sri Guru Nanak Dev
2026-12-25,Christmas
2027-01-26,Republic Day
2027-03-22,Holi (provisional - verify with NSE circular)
2027-03-26,Good Friday
2027-04-14,Dr. Baba Saheb Ambedkar Jayanti
2027-04-15,Shri Ram Navami (provisional - verify with NSE circular)
2027-04-19,Shri Mahavir Jayanti (provisional - verify with NSE circular)
2027-05-17,Bakri Id (provisional - verify with NSE circular)
2027-06-16,Muharram (provisional - verify with NSE circular)
2027-10-29,Diwali Laxmi Pujan (provisional - verify with NSE circular)
"""


# =====================================================================================================
# 3. DATABASE MODELS (classic Column style; built once per process and reused across reruns)
# =====================================================================================================
def _build_models():
    Base = declarative_base()

    class Role(Base):
        __tablename__ = "roles"
        name = Column(String(20), primary_key=True)
        description = Column(String(200), default="")

    class User(Base):
        __tablename__ = "users"
        id = Column(Integer, primary_key=True)
        email = Column(String(255), unique=True, index=True, nullable=False)
        name = Column(String(120), default="")
        phone = Column(String(20), default="")
        password_hash = Column(String(255), nullable=False)
        role = Column(String(20), ForeignKey("roles.name"), default="free", index=True)
        comp_paid = Column(Boolean, default=False)  # complimentary paid access (admin grant)
        is_blocked = Column(Boolean, default=False)
        block_reason = Column(String(255), default="")
        current_step = Column(Integer, default=1)  # next ladder step to buy
        current_installment = Column(Integer, default=0)  # installments paid in the current step
        token_version = Column(Integer, default=1)  # bump = log out everywhere
        failed_logins = Column(Integer, default=0)
        locked_until = Column(DateTime, nullable=True)
        must_change_password = Column(Boolean, default=False)
        created_at = Column(DateTime, default=now_ist)
        last_login_at = Column(DateTime, nullable=True)
        last_seen_at = Column(DateTime, nullable=True)

    class UserDevice(Base):
        __tablename__ = "user_devices"
        __table_args__ = (UniqueConstraint("user_id", "device_id", "ip", name="uq_user_device_ip"),)
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
        device_id = Column(String(64), default="", index=True)
        ip = Column(String(64), default="", index=True)
        user_agent = Column(String(300), default="")
        event = Column(String(20), default="login")
        first_seen = Column(DateTime, default=now_ist)
        last_seen = Column(DateTime, default=now_ist)
        hits = Column(Integer, default=1)

    class Plan(Base):
        __tablename__ = "plans"
        id = Column(Integer, primary_key=True)
        step = Column(Integer, unique=True, index=True, nullable=False)
        name = Column(String(80), default="")
        price = Column(Integer, nullable=False)  # rupees per installment
        duration_unit = Column(String(20), default="trading_days")  # trading_days | months
        duration_value = Column(Integer, default=1)  # validity per installment
        installments = Column(Integer, default=1)  # 1 = one-time, N = monthly x N, 0 = ongoing
        description = Column(String(255), default="")
        is_active = Column(Boolean, default=True)

    class Payment(Base):
        __tablename__ = "payments"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
        user_email = Column(String(255), default="")
        plan_id = Column(Integer, nullable=True)
        step = Column(Integer, nullable=False)
        installment_no = Column(Integer, default=1)
        amount = Column(Integer, nullable=False)
        utr = Column(String(40), index=True, nullable=False)
        screenshot_path = Column(String(400), nullable=True)
        status = Column(String(20), default="Pending", index=True)  # Pending / Approved / Rejected
        reject_reason = Column(String(300), default="")
        submitted_at = Column(DateTime, default=now_ist)
        reviewed_at = Column(DateTime, nullable=True)
        reviewed_by = Column(String(255), default="")

    class Subscription(Base):
        __tablename__ = "subscriptions"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
        plan_id = Column(Integer, nullable=True)
        step = Column(Integer, nullable=True)
        installment_no = Column(Integer, nullable=True)
        start_date = Column(Date, nullable=False)
        end_date = Column(Date, index=True, nullable=False)
        source = Column(String(30), default="payment")  # payment / admin_extend / admin_step
        payment_id = Column(Integer, nullable=True)
        is_cancelled = Column(Boolean, default=False)
        note = Column(String(300), default="")
        created_by = Column(String(255), default="")
        created_at = Column(DateTime, default=now_ist)

    class Holiday(Base):
        __tablename__ = "holidays"
        id = Column(Integer, primary_key=True)
        date = Column(Date, unique=True, index=True, nullable=False)
        description = Column(String(160), default="")

    class Setting(Base):
        __tablename__ = "settings"
        key = Column(String(80), primary_key=True)
        value = Column(Text, default="")
        updated_at = Column(DateTime, default=now_ist)

    class UniverseStock(Base):
        __tablename__ = "universe"
        symbol = Column(String(30), primary_key=True)
        name = Column(String(200), default="")
        sector = Column(String(100), default="")
        is_active = Column(Boolean, default=True)
        added_at = Column(DateTime, default=now_ist)

    class PennyStock(Base):
        __tablename__ = "penny_watchlist"
        symbol = Column(String(30), primary_key=True)
        name = Column(String(200), default="")
        sector = Column(String(100), default="")
        source = Column(String(20), default="manual")  # manual | news
        notes = Column(String(300), default="")
        is_active = Column(Boolean, default=True)
        added_at = Column(DateTime, default=now_ist)

    class Announcement(Base):
        __tablename__ = "announcements"
        id = Column(Integer, primary_key=True)
        message = Column(Text, nullable=False)
        level = Column(String(20), default="info")
        is_active = Column(Boolean, default=True)
        created_by = Column(String(255), default="")
        created_at = Column(DateTime, default=now_ist)

    class AuditLog(Base):
        __tablename__ = "audit_log"
        id = Column(Integer, primary_key=True)
        user_id = Column(Integer, nullable=True)
        user_email = Column(String(255), default="")
        action = Column(String(80), nullable=False)
        details = Column(Text, default="")
        created_at = Column(DateTime, default=now_ist, index=True)

    class Price(Base):
        __tablename__ = "prices"
        symbol = Column(String(30), primary_key=True)
        date = Column(Date, primary_key=True)
        open = Column(Float, nullable=True)
        high = Column(Float, nullable=True)
        low = Column(Float, nullable=True)
        close = Column(Float, nullable=False)
        volume = Column(Float, nullable=True)

    class Snapshot(Base):
        """Latest computed indicators per stock (what the Scan page shows)."""
        __tablename__ = "stock_snapshot"
        symbol = Column(String(30), primary_key=True)
        name = Column(String(200), default="")
        sector = Column(String(100), default="")
        bucket = Column(String(20), default="universe")  # universe | penny
        as_of = Column(Date, nullable=True)
        is_provisional = Column(Boolean, default=False)
        close = Column(Float, nullable=True)
        prev_close = Column(Float, nullable=True)
        change_pct = Column(Float, nullable=True)
        sma30 = Column(Float, nullable=True)
        sma50 = Column(Float, nullable=True)
        sma200 = Column(Float, nullable=True)
        pct_from_sma200 = Column(Float, nullable=True)
        high_52w = Column(Float, nullable=True)
        low_52w = Column(Float, nullable=True)
        pct_from_high = Column(Float, nullable=True)
        volume = Column(Float, nullable=True)
        vol_avg20 = Column(Float, nullable=True)
        vol_ratio = Column(Float, nullable=True)
        rsi14 = Column(Float, nullable=True)
        atr14 = Column(Float, nullable=True)
        max_move_pct = Column(Float, nullable=True)  # largest one-day close move in the last 252 bars (data-glitch check)
        glitch_date = Column(Date, nullable=True)
        car = Column(Float, nullable=True)
        car_rising_days = Column(Integer, default=0)
        car_positive = Column(Boolean, default=False)
        car_high_date = Column(Date, nullable=True)
        above30 = Column(Boolean, default=False)
        above50 = Column(Boolean, default=False)
        above200 = Column(Boolean, default=False)
        breakout = Column(Boolean, default=False, index=True)
        tech_score = Column(Float, nullable=True)
        fund_score = Column(Float, nullable=True)
        news_score = Column(Float, nullable=True)
        total_score = Column(Float, nullable=True)
        data_days = Column(Integer, default=0)
        updated_at = Column(DateTime, default=now_ist)

    class Fundamental(Base):
        __tablename__ = "fundamentals"
        symbol = Column(String(30), primary_key=True)
        fetched_on = Column(Date, index=True)
        name = Column(String(200), default="")
        sector = Column(String(100), default="")
        industry = Column(String(150), default="")
        market_cap = Column(Float, nullable=True)  # INR
        pe = Column(Float, nullable=True)
        pb = Column(Float, nullable=True)
        eps = Column(Float, nullable=True)
        roe = Column(Float, nullable=True)  # %
        de = Column(Float, nullable=True)  # ratio
        revenue_growth = Column(Float, nullable=True)  # %
        earnings_growth = Column(Float, nullable=True)  # %
        dividend_yield = Column(Float, nullable=True)  # %
        book_value = Column(Float, nullable=True)
        revenue_cagr_3y = Column(Float, nullable=True)  # % per year over 3 fiscal years (annual statements)
        profit_growth = Column(Float, nullable=True)  # % latest fiscal year net income vs the year before
        fin_years = Column(Integer, nullable=True)  # annual statements available (4 = a full 3-year CAGR)
        fin_fetched_on = Column(Date, nullable=True)
        updated_at = Column(DateTime, default=now_ist)

    class NewsArticle(Base):
        __tablename__ = "news_articles"
        id = Column(Integer, primary_key=True)
        link_hash = Column(String(40), unique=True, index=True, nullable=False)
        link = Column(String(1000), default="")
        headline = Column(String(500), nullable=False)
        source = Column(String(80), default="")
        published_at = Column(DateTime, index=True)
        score = Column(Float, default=0.0)  # -5 .. +5
        summary = Column(String(500), default="")
        method = Column(String(20), default="vader")  # claude | vader
        fetched_at = Column(DateTime, default=now_ist)

    class NewsMention(Base):
        __tablename__ = "news_mentions"
        __table_args__ = (UniqueConstraint("article_id", "symbol", name="uq_news_mention"),)
        id = Column(Integer, primary_key=True)
        article_id = Column(Integer, ForeignKey("news_articles.id", ondelete="CASCADE"), index=True)
        symbol = Column(String(30), index=True)

    class CorporateEvent(Base):
        __tablename__ = "corporate_events"
        id = Column(Integer, primary_key=True)
        uid = Column(String(40), unique=True, index=True, nullable=False)
        symbol = Column(String(30), nullable=True, index=True)
        company = Column(String(200), default="")
        event_type = Column(String(30), index=True)
        title = Column(String(500), default="")
        details = Column(String(1000), default="")
        event_date = Column(Date, nullable=True, index=True)
        source = Column(String(20), default="")
        link = Column(String(1000), default="")
        fetched_at = Column(DateTime, default=now_ist)

    class Signal(Base):
        __tablename__ = "signals"
        __table_args__ = (UniqueConstraint("signal_date", "symbol", "signal_type", name="uq_signal"),)
        id = Column(Integer, primary_key=True)
        signal_date = Column(Date, index=True, nullable=False)
        symbol = Column(String(30), index=True, nullable=False)
        name = Column(String(200), default="")
        sector = Column(String(100), default="")
        signal_type = Column(String(10), index=True, nullable=False)  # SHORT | LONG | PENNY
        entry = Column(Float, nullable=False)
        sl = Column(Float, nullable=False)
        risk_pct = Column(Float, nullable=True)
        target1 = Column(Float, nullable=False)
        target2 = Column(Float, nullable=True)
        score = Column(Float, nullable=True)
        tech_score = Column(Float, nullable=True)
        fund_score = Column(Float, nullable=True)
        news_score = Column(Float, nullable=True)
        reason = Column(String(600), default="")
        ai_summary = Column(Text, default="")  # 2-3 line educational explanation (LLM or template)
        sl_method = Column(String(12), default="")  # sma_pct | atr | fixed
        is_hidden = Column(Boolean, default=False, index=True)
        created_at = Column(DateTime, default=now_ist)
        status = Column(String(20), default="Open", index=True)
        current_price = Column(Float, nullable=True)
        current_change_pct = Column(Float, nullable=True)
        ret_5 = Column(Float, nullable=True)
        ret_10 = Column(Float, nullable=True)
        ret_20 = Column(Float, nullable=True)
        ret_30 = Column(Float, nullable=True)
        ret_60 = Column(Float, nullable=True)
        ret_90 = Column(Float, nullable=True)
        ret_180 = Column(Float, nullable=True)
        max_gain_pct = Column(Float, nullable=True)
        max_gain_date = Column(Date, nullable=True)
        max_dd_pct = Column(Float, nullable=True)
        target_hit = Column(Boolean, default=False)
        target_hit_date = Column(Date, nullable=True)
        target_hit_days = Column(Integer, nullable=True)
        t2_hit = Column(Boolean, default=False)
        t2_hit_date = Column(Date, nullable=True)
        sl_hit = Column(Boolean, default=False)
        sl_hit_date = Column(Date, nullable=True)
        sl_hit_days = Column(Integer, nullable=True)
        exit_return_pct = Column(Float, nullable=True)
        closed_date = Column(Date, nullable=True)
        days_tracked = Column(Integer, default=0)
        last_tracked = Column(DateTime, nullable=True)

    class RunLog(Base):
        __tablename__ = "run_logs"
        id = Column(Integer, primary_key=True)
        job = Column(String(30), default="daily")
        triggered_by = Column(String(120), default="")
        status = Column(String(20), default="running", index=True)
        started_at = Column(DateTime, default=now_ist)
        finished_at = Column(DateTime, nullable=True)
        heartbeat_at = Column(DateTime, nullable=True)
        total = Column(Integer, default=0)
        processed = Column(Integer, default=0)
        current_item = Column(String(200), default="")
        stop_requested = Column(Boolean, default=False)
        skipped = Column(Integer, default=0)
        failed = Column(Integer, default=0)
        signals_short = Column(Integer, default=0)
        signals_long = Column(Integer, default=0)
        signals_penny = Column(Integer, default=0)
        news_count = Column(Integer, default=0)
        events_count = Column(Integer, default=0)
        message = Column(Text, default="")
        details = Column(Text, default="")

    class SuppressedSignal(Base):
        """A signal that qualified today but was not created (already active, or cooling off after a close)."""
        __tablename__ = "signals_suppressed"
        __table_args__ = (UniqueConstraint("signal_date", "symbol", "signal_type", name="uq_suppressed"),)
        id = Column(Integer, primary_key=True)
        signal_date = Column(Date, index=True, nullable=False)
        symbol = Column(String(30), index=True, nullable=False)
        signal_type = Column(String(10), nullable=False)
        reason = Column(String(20), default="active")  # active | cooloff
        active_since = Column(Date, nullable=True)  # date of the open signal
        until = Column(Date, nullable=True)  # end of the cool-off
        created_at = Column(DateTime, default=now_ist)

    class SentimentCache(Base):
        """A news article is scored at most once per sentiment engine."""
        __tablename__ = "sentiment_cache"
        __table_args__ = (UniqueConstraint("link_hash", "engine", name="uq_sentiment_cache"),)
        id = Column(Integer, primary_key=True)
        link_hash = Column(String(40), index=True, nullable=False)
        engine = Column(String(12), nullable=False)  # vader | finbert | llm
        score = Column(Float, default=0.0)  # -5 .. +5
        reason = Column(String(300), default="")
        created_at = Column(DateTime, default=now_ist)

    class BacktestRun(Base):
        __tablename__ = "backtest_runs"
        id = Column(Integer, primary_key=True)
        created_at = Column(DateTime, default=now_ist, index=True)
        triggered_by = Column(String(120), default="")
        years = Column(Integer, default=3)
        start_date = Column(Date, nullable=True)
        end_date = Column(Date, nullable=True)
        n_symbols = Column(Integer, default=0)
        params = Column(Text, default="")  # JSON: all settings used
        summary = Column(Text, default="")  # JSON: per-strategy statistics, equity curves, benchmark, notes

    class BacktestTrade(Base):
        __tablename__ = "backtest_trades"
        id = Column(Integer, primary_key=True)
        run_id = Column(Integer, ForeignKey("backtest_runs.id", ondelete="CASCADE"), index=True, nullable=False)
        strategy = Column(String(24), index=True)  # SHORT_sma_pct | SHORT_atr | LONG_tech | PENNY_tech
        signal_type = Column(String(10))
        symbol = Column(String(30), index=True)
        entry_date = Column(Date, index=True)
        exit_date = Column(Date)
        entry = Column(Float)
        sl = Column(Float)
        target = Column(Float)
        exit_price = Column(Float)
        outcome = Column(String(16))  # target | sl | expired
        gross_pct = Column(Float)
        net_pct = Column(Float)  # after the cost / slippage setting
        holding_days = Column(Integer)
        score = Column(Float)  # technical score at signal time (used to rank when capacity is limited)
        taken = Column(Boolean, default=True)  # False = skipped because the position limit was full
        features = Column(Text, default="")  # JSON of the technical sub-scores (for the weight model)

    return types.SimpleNamespace(**{k: v for k, v in locals().items() if not k.startswith("_")})


_M = singleton("models", _build_models)
Base, Role, User, UserDevice, Plan, Payment = _M.Base, _M.Role, _M.User, _M.UserDevice, _M.Plan, _M.Payment
Subscription, Holiday, Setting, UniverseStock, PennyStock = (_M.Subscription, _M.Holiday, _M.Setting,
                                                             _M.UniverseStock, _M.PennyStock)
Announcement, AuditLog, Price, Snapshot, Fundamental = (_M.Announcement, _M.AuditLog, _M.Price, _M.Snapshot,
                                                        _M.Fundamental)
NewsArticle, NewsMention, CorporateEvent, Signal, RunLog = (_M.NewsArticle, _M.NewsMention, _M.CorporateEvent,
                                                            _M.Signal, _M.RunLog)
SuppressedSignal, SentimentCache, BacktestRun, BacktestTrade = (_M.SuppressedSignal, _M.SentimentCache,
                                                                _M.BacktestRun, _M.BacktestTrade)


# =====================================================================================================
# 4. DATABASE ENGINE, SESSIONS, INIT
# =====================================================================================================
def _sqlite_copy(src: Path, dst: Path) -> None:
    """Consistent copy of a SQLite database (safe even while it is in use)."""
    import sqlite3

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    source = sqlite3.connect(str(src), timeout=60)
    try:
        target = sqlite3.connect(str(tmp))
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    os.replace(tmp, dst)


def _migrate_legacy_data() -> None:
    """First start with the new data folder: copy the old 'car_data' (database, uploads, key) across."""
    try:
        if DATA_DIR.resolve() == LEGACY_DATA_DIR.resolve():
            return
        new_db, old_db = DATA_DIR / "app.db", LEGACY_DATA_DIR / "app.db"
        if new_db.exists() or not old_db.exists():
            return
        _sqlite_copy(old_db, new_db)
        if (LEGACY_DATA_DIR / "uploads").is_dir():
            shutil.copytree(LEGACY_DATA_DIR / "uploads", UPLOAD_DIR, dirs_exist_ok=True)
        if (LEGACY_DATA_DIR / ".secret_key").exists() and not (DATA_DIR / ".secret_key").exists():
            shutil.copy2(LEGACY_DATA_DIR / ".secret_key", DATA_DIR / ".secret_key")
        log.info("Copied existing data from %s to %s", LEGACY_DATA_DIR, DATA_DIR)
    except Exception:
        log.exception("Could not copy existing data from %s", LEGACY_DATA_DIR)


def _pin_offline(folder: Path) -> None:
    """Ask OneDrive to 'Always keep on this device' so the database is never a cloud-only placeholder."""
    if os.name != "nt":
        return
    try:
        subprocess.run(["attrib", "+P", "-U", str(folder)], capture_output=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


def _make_db():
    raw = (get_env("DATABASE_URL") or "").strip()
    if raw:
        if raw.startswith("postgres://"):
            raw = "postgresql://" + raw[len("postgres://"):]
        url = make_url(raw)
    else:
        _migrate_legacy_data()
        url = URL.create("sqlite", database=str(DATA_DIR / "app.db"))
    if url.get_backend_name() == "sqlite":
        # In a OneDrive folder use a rollback journal (TRUNCATE) instead of WAL: the database stays one consistent
        # file that OneDrive can sync, with no -wal / -shm side files.
        journal, sync_mode = ("TRUNCATE", "FULL") if ON_ONEDRIVE else ("WAL", "NORMAL")
        eng = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(eng, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - driver hook
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA busy_timeout=30000")
            cur.execute(f"PRAGMA journal_mode={journal}")
            cur.execute(f"PRAGMA synchronous={sync_mode}")
            cur.close()

        if ON_ONEDRIVE:
            _pin_offline(DATA_DIR)
        log.info("Database: %s (%s)", DATA_DIR / "app.db", DATA_LOCATION)
    else:
        eng = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10, pool_recycle=1800)
        log.info("Database: %s", url.render_as_string(hide_password=True))
    return eng, sessionmaker(bind=eng, expire_on_commit=False)


def get_engine():
    return singleton("db", _make_db)[0]


@contextmanager
def session_scope():
    """Transactional scope: commit on success, rollback on error."""
    session = singleton("db", _make_db)[1]()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def read_df(stmt) -> pd.DataFrame:
    with get_engine().connect() as conn:
        result = conn.execute(stmt)
        cols = list(result.keys())
        rows = [tuple(r) for r in result.fetchall()]
    return pd.DataFrame(rows, columns=cols)


def ensure_columns() -> list[str]:
    """Add columns that newer versions of the app need to tables that already exist (never drops or edits data)."""
    from sqlalchemy import inspect, text

    eng = get_engine()
    added: list[str] = []
    insp = inspect(eng)
    existing_tables = set(insp.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(eng.dialect)}'
            with eng.begin() as conn:
                conn.execute(text(ddl))
            added.append(f"{table.name}.{col.name}")
    if added:
        log.info("Database upgraded - added columns: %s", ", ".join(added))
    return added


def init_db() -> None:
    """Create tables and seed defaults once per process (idempotent)."""
    def _init():
        Base.metadata.create_all(get_engine())
        ensure_columns()
        for seeder in (seed_roles, seed_plans, seed_holidays, seed_universe, seed_penny):
            with session_scope() as s:
                seeder(s)
        return True

    singleton("db_initialized", _init)


def db_path() -> Path | None:
    """The SQLite database file (None when an external DATABASE_URL is used)."""
    return None if (get_env("DATABASE_URL") or "").strip() else DATA_DIR / "app.db"


def list_backups() -> list[Path]:
    return sorted(BACKUP_DIR.glob("app_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)


def backup_database(label: str = "manual", keep_auto: int = 20) -> Path | None:
    """Consistent snapshot into the backups folder (OneDrive syncs these closed files safely)."""
    src = db_path()
    if src is None or not src.exists():
        return None
    dest = BACKUP_DIR / f"app_{now_ist():%Y%m%d_%H%M%S}_{label}.db"
    _sqlite_copy(src, dest)
    for old in [p for p in list_backups() if p.name.endswith("_auto.db")][keep_auto:]:
        old.unlink(missing_ok=True)
    return dest


def auto_backup_if_due(hours: float = 20) -> Path | None:
    try:
        backups = list_backups()
        if backups and time.time() - backups[0].stat().st_mtime < hours * 3600:
            return None
        return backup_database("auto")
    except Exception:
        log.exception("Automatic backup failed")
        return None


def restore_database(backup: Path, actor: dict) -> str:
    live = db_path()
    if live is None:
        raise ValueError("Restore is only available for the built-in database.")
    if get_running():
        raise ValueError("An engine job is running — wait until it finishes.")
    safety = backup_database("before_restore")
    import sqlite3

    source = sqlite3.connect(str(backup), timeout=60)
    try:
        target = sqlite3.connect(str(live), timeout=60)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    get_engine().dispose()
    cfg_invalidate()
    holiday_invalidate()
    audit("database_restored", f"from {backup.name}; previous data saved as {safety.name if safety else '-'}", actor)
    return f"Restored {backup.name}. The data before the restore was saved as {safety.name if safety else '-'}."


HOST_FILE = DATA_DIR / "in_use_by.json"


def touch_host_marker() -> None:
    """Record which computer is using the OneDrive database (at most once a minute)."""
    if not ON_ONEDRIVE:
        return
    state = singleton("host_marker", lambda: {"ts": 0.0})
    if time.time() - state["ts"] < 60:
        return
    state["ts"] = time.time()
    try:
        HOST_FILE.write_text(json.dumps({"host": socket.gethostname(), "ts": time.time()}), encoding="utf-8")
    except OSError:
        pass


def other_computer_active(minutes: int = 10) -> str | None:
    """Name of another computer that used the OneDrive database in the last few minutes, if any."""
    if not ON_ONEDRIVE:
        return None
    try:
        data = json.loads(HOST_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
    host = str(data.get("host") or "")
    if host and host != socket.gethostname() and time.time() - float(data.get("ts") or 0) < minutes * 60:
        return host
    return None


# =====================================================================================================
# 5. ADMIN-EDITABLE SETTINGS
# =====================================================================================================
DISCLAIMER = (
    "Educational screener signals only. Not investment advice. CA Ajay Aggarwal is not a SEBI-registered "
    "Research Analyst. Stock market investments are subject to market risks; past performance does not "
    "guarantee future returns."
)
DEFAULT_FEEDS = [
    {"source": "Economic Times", "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"},
    {"source": "Economic Times", "url": "https://economictimes.indiatimes.com/markets/stocks/news/rssfeeds/2146842.cms"},
    {"source": "Moneycontrol", "url": "https://www.moneycontrol.com/rss/marketreports.xml"},
    {"source": "Moneycontrol", "url": "https://www.moneycontrol.com/rss/buzzingstocks.xml"},
    {"source": "Moneycontrol", "url": "https://www.moneycontrol.com/rss/business.xml"},
    {"source": "Business Standard", "url": "https://www.business-standard.com/rss/markets-106.rss"},
    {"source": "Livemint", "url": "https://www.livemint.com/rss/markets"},
    {"source": "Financial Express", "url": "https://www.financialexpress.com/market/feed/"},
    {"source": "Hindu BusinessLine", "url": "https://www.thehindubusinessline.com/markets/feeder/default.rss"},
    {"source": "NDTV Profit", "url": "https://feeds.feedburner.com/ndtvprofit-latest"},
]

# key: (default, type, group, label, help)
SETTING_DEFAULTS: dict[str, tuple] = {
    "brand_name": ("CAR Super Breakout Scanner", "str", "Branding", "App name", ""),
    "owner_name": ("CA Ajay Aggarwal", "str", "Branding", "Owner name", "Shown in sidebar, login page and footer"),
    "logo_file": ("", "str", "Branding", "Logo file", "Set through the logo upload"),
    "support_contact": ("", "str", "Branding", "Support contact", "WhatsApp number / email shown to users"),
    "disclaimer": (DISCLAIMER, "text", "Branding", "Footer disclaimer", ""),
    "upi_id": ("", "str", "Payments", "UPI ID", ""),
    "payee_name": ("CA Ajay Aggarwal", "str", "Payments", "UPI payee name", ""),
    "device_lock_device": (not CAPSTONE_EDITION, "bool", "Security", "Block sign-up when the device is already registered", ""),
    "device_lock_ip": (not CAPSTONE_EDITION, "bool", "Security", "Block sign-up when the IP is already registered",
                       "Only public IPs are checked; local/private IPs (127.0.0.1, 192.168.x.x) are ignored"),
    "max_devices_per_user": (3, "int", "Security", "Max devices per FREE/PAID account (0 = unlimited)", ""),
    "login_max_attempts": (5, "int", "Security", "Failed logins before a temporary lock", ""),
    "login_lockout_minutes": (15, "int", "Security", "Lock duration (minutes)", ""),
    "remember_days": (30, "int", "Security", "'Remember me' validity (days)", ""),
    "scan_cooldown_minutes": (60, "int", "Security", "Minutes between manual scans by paid users", ""),
    "history_period": ("2y", "str", "Engine", "Price history to download", "yfinance period, e.g. 2y"),
    "batch_size": (25, "int", "Engine", "Symbols per Yahoo download batch", ""),
    "min_history_days": (200, "int", "Engine", "Minimum trading days of data (else skip)", ""),
    "signals_only_after_close": (True, "bool", "Engine", "Save signals only from end-of-day data (after 3:40 PM IST)", ""),
    "dedupe_open_signals": (True, "bool", "Engine", "Skip a new signal while the same stock has an Open one", ""),
    "sma_short": (30, "int", "Indicators", "Short SMA", ""),
    "sma_mid": (50, "int", "Indicators", "Medium SMA", ""),
    "sma_long": (200, "int", "Indicators", "Long SMA", ""),
    "rsi_period": (14, "int", "Indicators", "RSI period", ""),
    "car_rising_days": (10, "int", "Indicators", "CAR must rise on each of the last N days", ""),
    "car_high_basis": ("high", "choice:high|close", "Indicators", "1-year high based on", "Intraday high or closing price"),
    "st_sl_pct": (8.0, "float", "Short-term", "SL floor: % below close", "SL = higher of SMA 50 and this"),
    "st_rr": (2.0, "float", "Short-term", "Target multiple of risk", "Target = Buy + R x (Buy - SL)"),
    "st_min_score": (0.0, "float", "Short-term", "Minimum score to save", ""),
    "st_expiry_days": (30, "int", "Short-term", "Short-term: expire after N trading days", ""),
    "lt_roe_min": (15.0, "float", "Long-term", "ROE above (%)", ""),
    "lt_de_max": (1.0, "float", "Long-term", "Debt / Equity below", ""),
    "lt_rev_growth_min": (0.0, "float", "Long-term", "Revenue growth above (%)", ""),
    "lt_t1_pct": (15.0, "float", "Long-term", "Target 1 (%)", ""),
    "lt_t2_pct": (30.0, "float", "Long-term", "Target 2 (%)", ""),
    "lt_sl_pct": (15.0, "float", "Long-term", "SL: % below entry", ""),
    "lt_sl_below_sma200_pct": (0.5, "float", "Long-term", "SL: % just under SMA 200", "SL = higher of the two"),
    "lt_min_score": (0.0, "float", "Long-term", "Minimum score to save (long-term)", ""),
    "lt_expiry_days": (180, "int", "Long-term", "Long-term: expire after N trading days", ""),
    "penny_enabled": (True, "bool", "Penny", "Generate penny signals at all", "Switch off to disable the whole category"),
    "penny_price_max": (50.0, "float", "Penny", "Penny if price below (Rs)", ""),
    "penny_mcap_max_cr": (500.0, "float", "Penny", "...or market cap below (Rs crore)", ""),
    "penny_news_min": (3.0, "float", "Penny", "Minimum news score", ""),
    "penny_news_days": (3, "int", "Penny", "News look-back (days)", ""),
    "penny_vol_mult": (2.0, "float", "Penny", "Volume above N x 20-day average", ""),
    "penny_sl_pct": (10.0, "float", "Penny", "Penny SL: % below entry", ""),
    "penny_target_pct": (20.0, "float", "Penny", "Penny target (%)", ""),
    "penny_expiry_days": (30, "int", "Penny", "Penny: expire after N trading days", ""),
    "penny_auto_add_from_news": (True, "bool", "Penny", "Auto-add stocks found in positive news to the watchlist", ""),
    "penny_news_keep_days": (30, "int", "Penny", "Remove auto-added stocks after N days", ""),
    "weight_tech": (50.0, "float", "Score weights", "Technical weight", ""),
    "weight_fund": (30.0, "float", "Score weights", "Fundamental weight", ""),
    "weight_news": (20.0, "float", "Score weights", "News weight", ""),
    "news_lookback_days": (7, "int", "Score weights", "News look-back for the score (days)", ""),
    "news_keep_days": (60, "int", "News", "Delete news older than N days", ""),
    "news_feeds": (DEFAULT_FEEDS, "json", "News", "RSS feeds", "JSON list of {\"source\": ..., \"url\": ...}"),
    "free_mask_open": (True, "bool", "Access", "Mask Open signals for FREE users in Target Tracker", ""),
    # ---- Stage 1: honest headline stats
    "min_closed_for_win_rate": (30, "int", "Access", "Closed signals needed before a win-rate % is shown publicly",
                                "Below this the login page says 'building track record (X of N closed)'"),
    # ---- Stage 2: signal logic
    "cooloff_days": (5, "int", "Engine", "Cool-off after a signal hits target / SL (trading days)",
                     "A new signal for the same stock and type is allowed only after this many trading days"),
    "sl_method": ("sma_pct", "choice:sma_pct|atr", "Short-term", "Short-term stop-loss method",
                  "sma_pct = higher of SMA 50 and the % floor (original). atr = close - multiplier x ATR"),
    "atr_period": (14, "int", "Short-term", "ATR period", ""),
    "atr_multiplier": (2.0, "float", "Short-term", "ATR stop: multiplier x ATR below close", "Used when method = atr"),
    "sl_min_risk_pct": (4.0, "float", "Short-term", "ATR stop: minimum risk (% of close)", "Stops tighter than this are widened"),
    "sl_max_risk_pct": (10.0, "float", "Short-term", "ATR stop: maximum risk (% of close)", "Stops wider than this are tightened"),
    "lt_use_cagr": (True, "bool", "Long-term", "Use 3-year revenue CAGR + profit growth (instead of latest revenue growth)",
                    "Falls back to latest revenue growth, with a note, when 3-year data is unavailable"),
    "lt_rev_cagr_min": (10.0, "float", "Long-term", "3-year revenue CAGR at least (%)", ""),
    "lt_profit_growth_min": (0.0, "float", "Long-term", "Latest-year profit (net income) growth above (%)", ""),
    # ---- Stage 3: backtest
    "bt_years": (3, "int", "Backtest", "Backtest period (years; 3 or 5)", ""),
    "bt_cost_pct": (0.2, "float", "Backtest", "Cost / slippage per trade (% of entry, round trip)", ""),
    "bt_max_positions": (20, "int", "Backtest", "Portfolio: maximum open positions per strategy",
                         "Each position gets 1/N of starting capital; when full, the highest-score signals are taken"),
    "bt_include_penny": (True, "bool", "Backtest", "Include the penny watchlist (technical rules only)", ""),
    # ---- Stage 4: AI
    "sentiment_engine": ("vader", "choice:vader|finbert|llm", "News", "News sentiment engine",
                         "vader = fast/basic. finbert = local finance model (needs 'transformers'). "
                         "llm = Claude API (ANTHROPIC_API_KEY in .env). Falls back automatically"),
    "finbert_model": ("ProsusAI/finbert", "str", "News", "FinBERT model name", ""),
    "ai_summary_mode": ("auto", "choice:auto|llm|template", "News", "Signal summary writer",
                        "auto = Claude when a key exists, else a template. Always educational wording"),
    "score_weights_mode": ("fixed", "choice:fixed|learned", "Score weights", "Score weights mode",
                           "fixed = original weights. learned = technical sub-weights fitted on the backtest"),
    "learned_tech_weights": ({}, "json", "Score weights", "Learned technical sub-weights (JSON)",
                             "Written by the weight-fitting tool; used only when mode = learned"),
    # ---- Stage 5: data reliability
    "engine_retry_attempts": (3, "int", "Engine", "Retries for symbols that failed to download", ""),
    "engine_retry_backoff_sec": (4.0, "float", "Engine", "Back-off before each retry (seconds, doubles each time)", ""),
    "stale_trading_days": (1, "int", "Engine", "Warn when price data is older than N trading days", ""),
    "glitch_move_pct": (35.0, "float", "Engine", "Data glitch: one-day close move above (%)",
                        "Usually an unadjusted split / demerger in the free price data. Such stocks are flagged"),
    "glitch_exclude_signals": (True, "bool", "Engine", "Do not create signals for stocks with a data glitch in the last year",
                               "Their moving averages are distorted for ~252 trading days. Also applied in the backtest"),
}
SETTING_GROUP_ORDER = ["Indicators", "Short-term", "Long-term", "Penny", "Score weights", "Engine", "News",
                       "Backtest", "Security", "Access", "Payments", "Branding"]


def _coerce_setting(value, typ: str):
    if typ == "bool":
        return value if isinstance(value, bool) else str(value).strip().lower() in ("1", "true", "yes", "on")
    if typ == "int":
        return int(float(value))
    if typ == "float":
        return float(value)
    if typ == "json":
        return value if isinstance(value, (list, dict)) else json.loads(value)
    return "" if value is None else str(value)


def _serialize_setting(value, typ: str) -> str:
    if typ == "json":
        return value if isinstance(value, str) else json.dumps(value, indent=1, ensure_ascii=False)
    if typ == "bool":
        return "true" if value else "false"
    return "" if value is None else str(value)


def _settings_cache() -> dict:
    return singleton("settings_cache", lambda: {"ts": 0.0, "values": None, "lock": threading.Lock()})


def cfg_all(force: bool = False) -> dict:
    """All settings (DB values over defaults), cached for 15 seconds."""
    cache = _settings_cache()
    now = time.time()
    with cache["lock"]:
        if not force and cache["values"] is not None and now - cache["ts"] < 15:
            return dict(cache["values"])
    stored: dict[str, str] = {}
    try:
        with session_scope() as s:
            for row in s.scalars(select(Setting)).all():
                stored[row.key] = row.value
    except Exception:
        stored = {}
    values = {}
    for key, (default, typ, *_rest) in SETTING_DEFAULTS.items():
        raw = stored.get(key)
        if raw is None:
            values[key] = default
            continue
        try:
            values[key] = _coerce_setting(raw, typ)
        except Exception:
            values[key] = default
    with cache["lock"]:
        cache.update(ts=now, values=values)
    return dict(values)


def cfg_get(key: str, default=None):
    return cfg_all().get(key, default)


def cfg_invalidate() -> None:
    cache = _settings_cache()
    with cache["lock"]:
        cache.update(ts=0.0, values=None)


def cfg_set(updates: dict) -> None:
    with session_scope() as s:
        for key, value in updates.items():
            typ = SETTING_DEFAULTS[key][1] if key in SETTING_DEFAULTS else "str"
            raw = _serialize_setting(value, typ)
            row = s.get(Setting, key)
            if row:
                row.value = raw
                row.updated_at = now_ist()
            else:
                s.add(Setting(key=key, value=raw, updated_at=now_ist()))
    cfg_invalidate()


def cfg_reset(keys: list[str]) -> None:
    with session_scope() as s:
        s.execute(delete(Setting).where(Setting.key.in_(list(keys))))
    cfg_invalidate()


def cfg_groups() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {g: [] for g in SETTING_GROUP_ORDER}
    for key, meta in SETTING_DEFAULTS.items():
        out.setdefault(meta[2], []).append(key)
    return out


def audit(action: str, details: str = "", actor: dict | None = None) -> None:
    actor = actor or {}
    try:
        with session_scope() as s:
            s.add(AuditLog(user_id=actor.get("id"), user_email=str(actor.get("email") or "system")[:255],
                           action=action[:80], details=str(details)[:2000], created_at=now_ist()))
    except Exception:  # auditing must never break the app
        log.exception("Could not write audit log")


# =====================================================================================================
# 6. NSE TRADING CALENDAR (weekdays minus the admin-editable holiday table)
# =====================================================================================================
MARKET_OPEN, MARKET_CLOSE, EOD_READY = dtime(9, 15), dtime(15, 30), dtime(15, 40)


def _holiday_cache() -> dict:
    return singleton("holiday_cache", lambda: {"ts": 0.0, "days": None, "lock": threading.Lock()})


def holiday_set() -> set:
    cache = _holiday_cache()
    now = time.time()
    with cache["lock"]:
        if cache["days"] is not None and now - cache["ts"] < 60:
            return cache["days"]
    try:
        with session_scope() as s:
            days = set(s.scalars(select(Holiday.date)).all())
    except Exception:
        days = set()
    with cache["lock"]:
        cache.update(ts=now, days=days)
    return days


def holiday_invalidate() -> None:
    cache = _holiday_cache()
    with cache["lock"]:
        cache.update(ts=0.0, days=None)


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in holiday_set()


def next_trading_day(d: date) -> date:
    x = d + timedelta(days=1)
    while not is_trading_day(x):
        x += timedelta(days=1)
    return x


def trading_on_or_after(d: date) -> date:
    x = d
    while not is_trading_day(x):
        x += timedelta(days=1)
    return x


def trading_on_or_before(d: date) -> date:
    x = d
    while not is_trading_day(x):
        x -= timedelta(days=1)
    return x


def add_trading_days(start: date, n: int) -> date:
    """Last day of a window of n trading days beginning on `start` (start counts as day 1)."""
    d = trading_on_or_after(start)
    for _ in range(max(int(n), 1) - 1):
        d = next_trading_day(d)
    return d


def add_months_end(start: date, months: int) -> date:
    end = (pd.Timestamp(start) + pd.DateOffset(months=int(months)) - pd.Timedelta(days=1)).date()
    e = trading_on_or_before(end)
    return e if e >= start else start


def trading_days_between(a: date, b: date) -> int:
    if b < a:
        return 0
    hs = holiday_set()
    n, d = 0, a
    while d <= b:
        if d.weekday() < 5 and d not in hs:
            n += 1
        d += timedelta(days=1)
    return n


def market_phase(now: datetime | None = None) -> str:
    now = now or now_ist()
    if not is_trading_day(now.date()):
        return "holiday"
    t = now.time()
    if t < MARKET_OPEN:
        return "pre-open"
    if t < MARKET_CLOSE:
        return "open"
    if t < EOD_READY:
        return "closing"
    return "closed"


def eod_final(bar_date: date, now: datetime | None = None) -> bool:
    """True when a daily candle dated bar_date is final (not a still-moving intraday bar)."""
    now = now or now_ist()
    return bar_date < now.date() or now.time() >= EOD_READY


def _holiday_rows(df: pd.DataFrame) -> list[tuple[date, str]]:
    if df is None or df.empty:
        return []
    cols = {str(c).lower().strip(): c for c in df.columns}
    dcol = cols.get("date") or list(df.columns)[0]
    desc_col = cols.get("description") or cols.get("holiday") or (list(df.columns)[1] if len(df.columns) > 1 else None)
    out: dict[date, str] = {}
    for _, r in df.iterrows():
        try:
            ts = pd.to_datetime(r[dcol])
            if pd.isna(ts):
                continue
            d = ts.date()
        except Exception:
            continue
        desc = "" if desc_col is None or pd.isna(r[desc_col]) else str(r[desc_col])
        out[d] = desc[:160]
    return sorted(out.items())


def seed_holidays(s) -> None:
    if s.execute(select(Holiday.id).limit(1)).first():
        return
    for d, desc in _holiday_rows(pd.read_csv(io.StringIO(HOLIDAYS_CSV))):
        s.add(Holiday(date=d, description=desc))


def holidays_df() -> pd.DataFrame:
    df = read_df(select(Holiday.date, Holiday.description).order_by(Holiday.date))
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def save_holidays(df: pd.DataFrame) -> int:
    rows = _holiday_rows(df.dropna(how="all")) if df is not None and not df.empty else []
    with session_scope() as s:
        s.execute(delete(Holiday))
        for d, desc in rows:
            s.add(Holiday(date=d, description=desc))
    holiday_invalidate()
    return len(rows)


def reset_holidays() -> int:
    return save_holidays(pd.read_csv(io.StringIO(HOLIDAYS_CSV)))


# =====================================================================================================
# 7. STOCK UNIVERSE & PENNY WATCHLIST
# =====================================================================================================
SYMBOL_RE = re.compile(r"^[A-Z0-9&\-_.]{1,30}$")
NSE_LIST_URLS = ["https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
                 "https://archives.nseindia.com/content/equities/EQUITY_L.csv"]
_HEADER_WORDS = {"symbol", "ticker", "nse symbol", "nse_symbol", "code", "scrip", "name", "company"}


def clean_symbol(raw) -> str:
    s = str(raw or "").strip().upper()
    s = re.sub(r"^(NSE|BSE)\s*:\s*", "", s)
    s = re.sub(r"\.(NS|BO)$", "", s).strip()
    return s if SYMBOL_RE.match(s) else ""


def _norm_symbols(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["symbol", "name", "sector"])
    cols = {str(c).strip().lower(): c for c in df.columns}
    sym_col = next((cols[k] for k in ("symbol", "ticker", "nse symbol", "nse_symbol", "code", "scrip") if k in cols),
                   df.columns[0])
    name_col = next((cols[k] for k in ("name", "company", "company name", "name of company") if k in cols), None)
    sec_col = next((cols[k] for k in ("sector", "industry") if k in cols), None)
    out = pd.DataFrame({"symbol": df[sym_col].map(clean_symbol)})
    out["name"] = df[name_col].fillna("").astype(str).str.strip() if name_col is not None else ""
    out["sector"] = df[sec_col].fillna("").astype(str).str.strip() if sec_col is not None else ""
    return out[out["symbol"] != ""].drop_duplicates("symbol").reset_index(drop=True)


def parse_upload(data: bytes, filename: str) -> pd.DataFrame:
    """CSV (symbol[,name,sector]) or TXT (one symbol per line / comma separated)."""
    text = data.decode("utf-8-sig", errors="ignore")
    if filename.lower().endswith(".csv"):
        df = pd.read_csv(io.StringIO(text))
        first = str(df.columns[0]).strip().lower()
        if first not in _HEADER_WORDS and clean_symbol(df.columns[0]):
            df = pd.read_csv(io.StringIO(text), header=None)
            df.columns = ["symbol"] + [f"c{i}" for i in range(1, len(df.columns))]
        return _norm_symbols(df)
    syms = [s for s in dict.fromkeys(clean_symbol(t) for t in re.split(r"[\s,;]+", text)) if s]
    return pd.DataFrame({"symbol": syms, "name": [""] * len(syms), "sector": [""] * len(syms)})


def _default_universe() -> pd.DataFrame:
    return _norm_symbols(pd.read_csv(io.StringIO(UNIVERSE_CSV)))


def _default_penny() -> pd.DataFrame:
    return _norm_symbols(pd.read_csv(io.StringIO(PENNY_CSV)))


def seed_universe(s) -> None:
    if s.execute(select(UniverseStock.symbol).limit(1)).first():
        return
    for r in _default_universe().itertuples(index=False):
        s.add(UniverseStock(symbol=r.symbol, name=r.name, sector=r.sector, is_active=True))


def seed_penny(s) -> None:
    if s.execute(select(PennyStock.symbol).limit(1)).first():
        return
    for r in _default_penny().itertuples(index=False):
        s.add(PennyStock(symbol=r.symbol, name=r.name, sector=r.sector, source="manual", is_active=True))


def universe_df(active_only: bool = False) -> pd.DataFrame:
    q = select(UniverseStock.symbol, UniverseStock.name, UniverseStock.sector, UniverseStock.is_active)
    if active_only:
        q = q.where(UniverseStock.is_active.is_(True))
    return read_df(q.order_by(UniverseStock.symbol))


def universe_symbols() -> list[str]:
    return universe_df(active_only=True)["symbol"].tolist()


def penny_df(active_only: bool = False) -> pd.DataFrame:
    q = select(PennyStock.symbol, PennyStock.name, PennyStock.sector, PennyStock.source, PennyStock.notes,
               PennyStock.is_active, PennyStock.added_at)
    if active_only:
        q = q.where(PennyStock.is_active.is_(True))
    return read_df(q.order_by(PennyStock.symbol))


def penny_symbols() -> list[str]:
    return penny_df(active_only=True)["symbol"].tolist()


def meta_map() -> dict[str, tuple[str, str]]:
    """symbol -> (name, sector) from the universe, then the penny watchlist."""
    out: dict[str, tuple[str, str]] = {}
    for r in penny_df().itertuples(index=False):
        out[r.symbol] = (r.name or r.symbol, r.sector or "")
    for r in universe_df().itertuples(index=False):
        out[r.symbol] = (r.name or r.symbol, r.sector or "")
    return out


def _clean_editor_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if "symbol" not in out.columns:
        raise ValueError("A 'symbol' column is required")
    out["symbol"] = out["symbol"].map(clean_symbol)
    out = out[out["symbol"] != ""].drop_duplicates("symbol")
    for col in ("name", "sector"):
        out[col] = out[col].fillna("").astype(str).str.strip() if col in out.columns else ""
    out["is_active"] = out["is_active"].fillna(True).astype(bool) if "is_active" in out.columns else True
    return out


def save_universe(df: pd.DataFrame, actor: dict) -> int:
    clean = _clean_editor_df(df)
    with session_scope() as s:
        s.execute(delete(UniverseStock))
        for r in clean.itertuples(index=False):
            s.add(UniverseStock(symbol=r.symbol, name=r.name, sector=r.sector, is_active=bool(r.is_active)))
    audit("universe_saved", f"{len(clean)} symbols", actor)
    return len(clean)


def import_universe(df: pd.DataFrame, mode: str, actor: dict) -> int:
    new = _norm_symbols(df)
    if mode == "Append":
        cur = universe_df()
        new = pd.concat([cur, new[~new["symbol"].isin(cur["symbol"])]], ignore_index=True)
    return save_universe(new, actor)


def reset_universe(actor: dict) -> int:
    return save_universe(_default_universe(), actor)


def save_penny(df: pd.DataFrame, actor: dict) -> int:
    clean = _clean_editor_df(df)
    clean["source"] = clean["source"].fillna("manual").astype(str) if "source" in clean.columns else "manual"
    clean["notes"] = clean["notes"].fillna("").astype(str) if "notes" in clean.columns else ""
    with session_scope() as s:
        s.execute(delete(PennyStock))
        for r in clean.itertuples(index=False):
            s.add(PennyStock(symbol=r.symbol, name=r.name, sector=r.sector, source=(r.source or "manual")[:20],
                             notes=r.notes[:300], is_active=bool(r.is_active)))
    audit("penny_saved", f"{len(clean)} symbols", actor)
    return len(clean)


def import_penny(df: pd.DataFrame, mode: str, actor: dict) -> int:
    new = _norm_symbols(df)
    new["source"], new["notes"], new["is_active"] = "manual", "", True
    if mode == "Append":
        cur = penny_df().drop(columns=["added_at"], errors="ignore")
        new = pd.concat([cur, new[~new["symbol"].isin(cur["symbol"])]], ignore_index=True)
    return save_penny(new, actor)


def reset_penny(actor: dict) -> int:
    df = _default_penny()
    df["source"], df["notes"], df["is_active"] = "manual", "", True
    return save_penny(df, actor)


KNOWN_SYMBOL_FIXES = {"BHARATFORGE": ("BHARATFORG", "Bharat Forge Limited"),
                      "LTIM": ("LTM", "LTM Limited (formerly LTIMindtree)")}  # wrong / renamed NSE codes seen on Yahoo


def pending_symbol_fixes() -> list[tuple[str, str, str]]:
    """Known corrections that apply to the current universe: (old code, new code, company name)."""
    have = set(universe_df()["symbol"])
    return [(old, new, name) for old, (new, name) in KNOWN_SYMBOL_FIXES.items() if old in have and new not in have]


def apply_symbol_fixes(actor: dict) -> int:
    """Rename the known wrong codes in the stock universe (keeps sector and active flag). Only when the admin asks."""
    n = 0
    with session_scope() as s:
        for old, new, name in pending_symbol_fixes():
            row = s.get(UniverseStock, old)
            if row is None:
                continue
            s.add(UniverseStock(symbol=new, name=name, sector=row.sector, is_active=row.is_active))
            s.delete(row)
            n += 1
    audit("symbol_fixes_applied", ", ".join(f"{o}->{n_}" for o, n_, _ in pending_symbol_fixes()) or "applied", actor)
    return n


def add_penny_from_news(candidates: dict[str, str]) -> int:
    """Add stocks found in strong positive news (not already tracked) to the penny watchlist."""
    if not candidates:
        return 0
    added = 0
    with session_scope() as s:
        existing = set(s.scalars(select(PennyStock.symbol)).all()) | set(s.scalars(select(UniverseStock.symbol)).all())
        for sym, name in candidates.items():
            if sym in existing:
                continue
            s.add(PennyStock(symbol=sym, name=(name or sym)[:200], source="news", is_active=True,
                             notes=f"Auto-added from news on {now_ist():%d %b %Y}"))
            added += 1
    return added


def prune_news_penny(keep_days: int) -> int:
    cutoff = now_ist() - timedelta(days=int(keep_days))
    with session_scope() as s:
        return s.execute(delete(PennyStock).where(PennyStock.source == "news", PennyStock.added_at < cutoff)).rowcount or 0


def _read_equity_list(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [str(c).strip().upper() for c in df.columns]
    if "SERIES" in df.columns:
        df = df[df["SERIES"].astype(str).str.strip().isin(["EQ", "BE", "BZ"])]
    out = pd.DataFrame({"symbol": df["SYMBOL"].map(clean_symbol), "name": df["NAME OF COMPANY"].astype(str).str.strip()})
    return out[out["symbol"] != ""].reset_index(drop=True)


def nse_equity_list(max_age_days: int = 7) -> pd.DataFrame:
    """All NSE main-board equities (symbol, name) for news matching; cached on disk for a week."""
    path = CACHE_DIR / "nse_equity_list.csv"
    if path.exists() and time.time() - path.stat().st_mtime < max_age_days * 86400:
        try:
            return _read_equity_list(path)
        except Exception:
            pass
    for url in NSE_LIST_URLS:
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Accept": "text/csv,*/*;q=0.8",
                                           "Referer": "https://www.nseindia.com/"}, timeout=20)
            if r.status_code == 200 and b"SYMBOL" in r.content[:300].upper():
                path.write_bytes(r.content)
                return _read_equity_list(path)
        except Exception as exc:
            log.warning("NSE equity list download failed (%s): %s", url, exc)
    if path.exists():
        try:
            return _read_equity_list(path)
        except Exception:
            pass
    return pd.DataFrame(columns=["symbol", "name"])


# =====================================================================================================
# 8. AUTHENTICATION, ROLES, DEVICE LOCK, ADMIN USER MANAGEMENT
# =====================================================================================================
ROLES = ("admin", "sub_admin", "paid", "free")
ROLE_LABELS = {"admin": "Admin", "sub_admin": "Sub-admin", "paid": "Paid", "free": "Free"}
PAID_ACCESS = frozenset({"admin", "sub_admin", "paid"})
PAGE_ACCESS = {  # server-side permissions, checked inside every page
    "dashboard": PAID_ACCESS, "scan": PAID_ACCESS, "buy_levels": PAID_ACCESS, "stock_detail": PAID_ACCESS,
    "penny": PAID_ACCESS, "tracker": PAID_ACCESS | {"free"}, "subscribe": PAID_ACCESS | {"free"},
    "backtest": PAID_ACCESS | {"free"},
    "admin": frozenset({"admin", "sub_admin"}),
}
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DEVICE_MSG = "This device is already registered with another account. Contact admin."


class AuthError(Exception):
    """User-facing authentication error."""


def can_access(role: str, page_key: str) -> bool:
    return role in PAGE_ACCESS.get(page_key, frozenset())


def seed_roles(s) -> None:
    existing = set(s.scalars(select(Role.name)).all())
    descriptions = {"admin": "Full control of the app", "sub_admin": "Approve payments and view users",
                    "paid": "Subscriber: all signal pages", "free": "Target Tracker and Subscribe only"}
    for name in ROLES:
        if name not in existing:
            s.add(Role(name=name, description=descriptions[name]))


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw((password or "").encode("utf-8")[:72], (hashed or "").encode("utf-8"))
    except (ValueError, TypeError):
        return False


def validate_password(password: str) -> str | None:
    if len(password or "") < 8:
        return "Password must be at least 8 characters."
    if len(password) > 64:
        return "Password must be at most 64 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain both letters and numbers."
    return None


def user_to_dict(u) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name or u.email.split("@")[0], "phone": u.phone or "",
            "role": u.role, "comp_paid": bool(u.comp_paid), "is_blocked": bool(u.is_blocked),
            "block_reason": u.block_reason or "", "current_step": u.current_step or 1,
            "current_installment": u.current_installment or 0, "token_version": u.token_version or 1,
            "must_change_password": bool(u.must_change_password), "created_at": u.created_at,
            "last_login_at": u.last_login_at}


def is_public_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_unspecified
                or a.is_multicast)


def check_device_lock(s, device_id: str, ip: str, exclude_user_id: int | None = None) -> str | None:
    cfg = cfg_all()
    if cfg["device_lock_device"] and device_id:
        q = select(UserDevice.id).where(UserDevice.device_id == device_id)
        if exclude_user_id:
            q = q.where(UserDevice.user_id != exclude_user_id)
        if s.execute(q.limit(1)).first():
            return DEVICE_MSG
    if cfg["device_lock_ip"] and ip and is_public_ip(ip):
        q = select(UserDevice.id).where(UserDevice.ip == ip)
        if exclude_user_id:
            q = q.where(UserDevice.user_id != exclude_user_id)
        if s.execute(q.limit(1)).first():
            return DEVICE_MSG
    return None


def record_device(s, user_id: int, device_id: str, ip: str, user_agent: str, event_name: str = "login") -> None:
    device_id, ip = device_id or "", ip or ""
    row = s.scalars(select(UserDevice).where(UserDevice.user_id == user_id, UserDevice.device_id == device_id,
                                             UserDevice.ip == ip)).first()
    if row:
        row.last_seen = now_ist()
        row.hits = (row.hits or 0) + 1
        row.user_agent = (user_agent or row.user_agent or "")[:300]
    else:
        s.add(UserDevice(user_id=user_id, device_id=device_id, ip=ip, user_agent=(user_agent or "")[:300],
                         event=event_name, first_seen=now_ist(), last_seen=now_ist(), hits=1))


def auth_signup(email: str, password: str, name: str, phone: str, device_id: str, ip: str, ua: str) -> dict:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise AuthError("Please enter a valid email address.")
    err = validate_password(password)
    if err:
        raise AuthError(err)
    name = (name or "").strip()[:120]
    phone = re.sub(r"[^\d+]", "", phone or "")[:20]
    with session_scope() as s:
        if s.scalar(select(func.count(User.id)).where(User.email == email)):
            raise AuthError("An account with this email already exists. Please log in.")
        n_users = s.scalar(select(func.count(User.id))) or 0
        if n_users > 0:
            msg = check_device_lock(s, device_id, ip)
            if msg:
                raise AuthError(msg)
        role = "admin" if n_users == 0 else ("paid" if CAPSTONE_EDITION else "free")  # the very first user becomes ADMIN
        now = now_ist()
        u = User(email=email, name=name, phone=phone, password_hash=hash_password(password), role=role,
                 token_version=1, current_step=1, current_installment=0, created_at=now, last_login_at=now,
                 last_seen_at=now)
        s.add(u)
        s.flush()
        record_device(s, u.id, device_id, ip, ua, "signup")
        data = user_to_dict(u)
    audit("signup", f"role={role} ip={ip}", data)
    return data


def auth_login(email: str, password: str, device_id: str, ip: str, ua: str) -> dict:
    email = (email or "").strip().lower()
    cfg = cfg_all()
    with session_scope() as s:
        u = s.scalars(select(User).where(User.email == email)).first()
        if not u:
            raise AuthError("Invalid email or password.")
        now = now_ist()
        if u.locked_until and u.locked_until > now:
            mins = int((u.locked_until - now).total_seconds() // 60) + 1
            raise AuthError(f"Too many failed attempts. Try again in {mins} minute(s).")
        if not verify_password(password, u.password_hash):
            u.failed_logins = (u.failed_logins or 0) + 1
            if u.failed_logins >= max(int(cfg["login_max_attempts"]), 1):
                u.locked_until = now + timedelta(minutes=int(cfg["login_lockout_minutes"]))
                u.failed_logins = 0
            s.commit()  # keep the counter even though we raise
            raise AuthError("Invalid email or password.")
        if u.is_blocked:
            reason = f" Reason: {u.block_reason}." if u.block_reason else ""
            raise AuthError(f"Your account has been blocked.{reason} Contact admin.")
        max_dev = int(cfg["max_devices_per_user"] or 0)
        if max_dev > 0 and u.role in ("free", "paid") and device_id:
            known = {d for d in s.scalars(select(UserDevice.device_id).where(UserDevice.user_id == u.id)).all() if d}
            if device_id not in known and len(known) >= max_dev:
                raise AuthError(f"Device limit reached for this account ({max_dev} devices). "
                                "Contact admin to reset your devices.")
        u.failed_logins, u.locked_until, u.last_login_at, u.last_seen_at = 0, None, now, now
        record_device(s, u.id, device_id, ip, ua, "login")
        data = user_to_dict(u)
    audit("login", f"ip={ip}", data)
    return data


def record_cookie_login(user_id: int, device_id: str, ip: str, ua: str) -> None:
    with session_scope() as s:
        u = s.get(User, user_id)
        if u:
            u.last_seen_at = now_ist()
            record_device(s, user_id, device_id, ip, ua, "cookie")


def load_user(user_id: int) -> dict | None:
    with session_scope() as s:
        u = s.get(User, user_id)
        return user_to_dict(u) if u else None


def touch_user(user_id: int) -> None:
    with session_scope() as s:
        s.execute(update(User).where(User.id == user_id).values(last_seen_at=now_ist()))


def make_remember_token(user: dict, days: int) -> str:
    payload = {"u": user["id"], "v": user["token_version"], "e": int(time.time()) + int(days) * 86400}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(get_secret_key().encode(), body.encode(), hashlib.sha256).hexdigest()[:40]
    return f"{body}.{sig}"


def parse_remember_token(token: str) -> tuple[int, int] | None:
    try:
        body, sig = token.rsplit(".", 1)
        expected = hmac.new(get_secret_key().encode(), body.encode(), hashlib.sha256).hexdigest()[:40]
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if int(payload["e"]) < time.time():
            return None
        return int(payload["u"]), int(payload["v"])
    except Exception:
        return None


def change_password(user_id: int, old: str, new: str) -> dict:
    err = validate_password(new)
    if err:
        raise AuthError(err)
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u or not verify_password(old, u.password_hash):
            raise AuthError("Current password is incorrect.")
        if verify_password(new, u.password_hash):
            raise AuthError("New password must be different from the current one.")
        u.password_hash = hash_password(new)
        u.must_change_password = False
        u.token_version = (u.token_version or 1) + 1  # log out other devices
        data = user_to_dict(u)
    audit("password_change", "", data)
    return data


def logout_everywhere(user_id: int) -> dict | None:
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u:
            return None
        u.token_version = (u.token_version or 1) + 1
        data = user_to_dict(u)
    audit("logout_all", "", data)
    return data


def users_df() -> pd.DataFrame:
    df = read_df(select(User.id, User.email, User.name, User.phone, User.role, User.comp_paid, User.is_blocked,
                        User.current_step, User.current_installment, User.created_at, User.last_login_at,
                        User.last_seen_at).order_by(User.id))
    if df.empty:
        return df
    subs = read_df(select(Subscription.user_id, func.max(Subscription.end_date).label("valid_till"))
                   .where(Subscription.is_cancelled.is_(False)).group_by(Subscription.user_id))
    devs = read_df(select(UserDevice.user_id, func.count(UserDevice.id).label("devices")).group_by(UserDevice.user_id))
    valid = dict(zip(subs["user_id"], subs["valid_till"])) if not subs.empty else {}
    dev_counts = dict(zip(devs["user_id"], devs["devices"])) if not devs.empty else {}
    df["valid_till"] = df["id"].map(valid)
    df["devices"] = df["id"].map(dev_counts).fillna(0).astype(int)
    today = today_ist()
    df["plan_active"] = df["valid_till"].apply(
        lambda d: d is not None and pd.notna(d) and pd.Timestamp(d).date() >= today)
    return df


def devices_df(user_id: int) -> pd.DataFrame:
    return read_df(select(UserDevice.device_id, UserDevice.ip, UserDevice.user_agent, UserDevice.event,
                          UserDevice.first_seen, UserDevice.last_seen, UserDevice.hits)
                   .where(UserDevice.user_id == user_id).order_by(UserDevice.last_seen.desc()))


def shared_device_users(user_id: int) -> pd.DataFrame:
    """Other accounts that used the same device IDs or public IPs."""
    with session_scope() as s:
        rows = s.execute(select(UserDevice.device_id, UserDevice.ip).where(UserDevice.user_id == user_id)).all()
    dev_ids = {r[0] for r in rows if r[0]}
    ips = {r[1] for r in rows if r[1] and is_public_ip(r[1])}
    cond = []
    if dev_ids:
        cond.append(UserDevice.device_id.in_(dev_ids))
    if ips:
        cond.append(UserDevice.ip.in_(ips))
    if not cond:
        return pd.DataFrame()
    return read_df(select(User.id, User.email, UserDevice.device_id, UserDevice.ip, UserDevice.last_seen)
                   .join(User, User.id == UserDevice.user_id).where(or_(*cond), UserDevice.user_id != user_id))


def reset_devices(user_id: int, actor: dict) -> int:
    with session_scope() as s:
        n = s.execute(delete(UserDevice).where(UserDevice.user_id == user_id)).rowcount or 0
    audit("devices_reset", f"user_id={user_id} removed={n}", actor)
    return n


def admin_set_role(user_id: int, role: str, actor: dict, cancel_subscriptions: bool = True) -> str:
    if role not in ROLES:
        raise ValueError("Unknown role")
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u:
            raise ValueError("User not found")
        if u.role == "admin" and role != "admin":
            if (s.scalar(select(func.count(User.id)).where(User.role == "admin")) or 0) <= 1:
                raise ValueError("You cannot remove the last admin.")
        old = u.role
        if role == "paid":
            u.comp_paid = True
        elif role == "free":
            u.comp_paid = False
            if cancel_subscriptions:
                s.execute(update(Subscription).where(Subscription.user_id == user_id,
                                                     Subscription.end_date >= today_ist()).values(is_cancelled=True))
        u.role = role
        msg = f"Role changed {old} -> {role} for {u.email}"
    audit("role_set", msg, actor)
    return msg


def set_blocked(user_id: int, blocked: bool, reason: str, actor: dict) -> None:
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u:
            raise ValueError("User not found")
        if blocked and u.id == actor.get("id"):
            raise ValueError("You cannot block yourself.")
        if blocked and u.role == "admin":
            active_admins = s.scalar(select(func.count(User.id)).where(User.role == "admin",
                                                                       User.is_blocked.is_(False))) or 0
            if active_admins <= 1:
                raise ValueError("You cannot block the last active admin.")
        u.is_blocked = blocked
        u.block_reason = (reason or "")[:255] if blocked else ""
        if blocked:
            u.token_version = (u.token_version or 1) + 1
        email = u.email
    audit("user_block" if blocked else "user_unblock", f"{email} {reason or ''}", actor)


def delete_user(user_id: int, actor: dict) -> None:
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u:
            raise ValueError("User not found")
        if u.id == actor.get("id"):
            raise ValueError("You cannot delete your own account.")
        if u.role == "admin" and (s.scalar(select(func.count(User.id)).where(User.role == "admin")) or 0) <= 1:
            raise ValueError("You cannot delete the last admin.")
        email = u.email
        s.execute(delete(UserDevice).where(UserDevice.user_id == user_id))
        s.execute(delete(Subscription).where(Subscription.user_id == user_id))
        s.execute(update(Payment).where(Payment.user_id == user_id).values(user_id=None))  # keep payment records
        s.delete(u)
    audit("user_delete", email, actor)


def admin_reset_password(user_id: int, actor: dict) -> str:
    alphabet = string.ascii_letters + string.digits
    temp = "".join(secrets.choice(alphabet) for _ in range(10)) + str(secrets.randbelow(10))
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u:
            raise ValueError("User not found")
        u.password_hash = hash_password(temp)
        u.must_change_password = True
        u.failed_logins, u.locked_until = 0, None
        u.token_version = (u.token_version or 1) + 1
        email = u.email
    audit("password_reset_by_admin", email, actor)
    return temp


# =====================================================================================================
# 9. SUBSCRIPTION LADDER, UPI PAYMENTS, EXPIRY
# =====================================================================================================
DEFAULT_PLANS: list[dict] = []  # capstone edition: subscription plans removed
UTR_RE = re.compile(r"^[A-Za-z0-9]{6,35}$")
ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "webp"}


def seed_plans(s) -> None:
    if s.scalar(select(func.count(Plan.id))):
        return
    for p in DEFAULT_PLANS:
        s.add(Plan(**p, description="", is_active=True))


def plan_label(p: dict) -> str:
    price, n = f"₹{int(p['price']):,}", int(p["duration_value"])
    if p["duration_unit"] == "trading_days":
        return f"{price} for {n} trading day{'s' if n != 1 else ''}"
    per = f"{price} per month" if n == 1 else f"{price} per {n} months"
    inst = int(p["installments"] or 0)
    return per + (f" × {inst} months" if inst else ", ongoing")


def _plan_dict(p) -> dict:
    d = {"id": p.id, "step": p.step, "name": p.name, "price": p.price, "duration_unit": p.duration_unit,
         "duration_value": p.duration_value, "installments": p.installments, "description": p.description,
         "is_active": p.is_active}
    d["label"] = p.description or plan_label(d)
    return d


def get_plans(active_only: bool = True) -> list[dict]:
    with session_scope() as s:
        q = select(Plan).order_by(Plan.step)
        if active_only:
            q = q.where(Plan.is_active.is_(True))
        return [_plan_dict(p) for p in s.scalars(q).all()]


def plans_df() -> pd.DataFrame:
    return read_df(select(Plan.id, Plan.step, Plan.name, Plan.price, Plan.duration_unit, Plan.duration_value,
                          Plan.installments, Plan.description, Plan.is_active).order_by(Plan.step))


def save_plans(df: pd.DataFrame, actor: dict) -> int:
    n = 0
    with session_scope() as s:
        for _, r in df.iterrows():
            p = s.get(Plan, int(r["id"]))
            if not p:
                continue
            unit = str(r["duration_unit"])
            if unit not in ("trading_days", "months"):
                raise ValueError(f"Step {p.step}: duration unit must be trading_days or months")
            p.name = str(r["name"] or "")[:80]
            p.price = max(int(r["price"]), 1)
            p.duration_unit = unit
            p.duration_value = max(int(r["duration_value"]), 1)
            p.installments = max(int(r["installments"]), 0)
            p.description = "" if pd.isna(r["description"]) else str(r["description"])[:255]
            p.is_active = bool(r["is_active"])
            n += 1
    audit("plans_saved", f"{n} plans", actor)
    return n


def add_plan(step: int, name: str, price: int, unit: str, value: int, installments: int, actor: dict) -> None:
    with session_scope() as s:
        if s.scalar(select(func.count(Plan.id)).where(Plan.step == step)):
            raise ValueError(f"Step {step} already exists")
        s.add(Plan(step=step, name=name, price=price, duration_unit=unit, duration_value=value,
                   installments=installments, description="", is_active=True))
    audit("plan_added", f"step {step} {name} {price}", actor)


def current_plan(user: dict) -> dict | None:
    plans = get_plans(True)
    for p in plans:
        if p["step"] >= user["current_step"]:
            return p
    return plans[-1] if plans else None


def next_installment(user: dict, plan: dict) -> int:
    return user["current_installment"] + 1 if plan["step"] == user["current_step"] else 1


def ladder(user: dict) -> list[dict]:
    cur = current_plan(user)
    out = []
    for p in get_plans(True):
        status = ("done" if cur and p["step"] < cur["step"] else "current" if cur and p["step"] == cur["step"]
                  else "locked")
        paid = user["current_installment"] if status == "current" and p["step"] == user["current_step"] else 0
        out.append({**p, "status": status, "paid_installments": paid})
    return out


def subscription_status(user_id: int) -> dict:
    today = today_ist()
    with session_scope() as s:
        subs = s.scalars(select(Subscription).where(Subscription.user_id == user_id,
                                                    Subscription.is_cancelled.is_(False),
                                                    Subscription.end_date >= today)
                         .order_by(Subscription.start_date)).all()
        if not subs:
            last_end = s.scalar(select(func.max(Subscription.end_date)).where(
                Subscription.user_id == user_id, Subscription.is_cancelled.is_(False)))
            return {"active": False, "last_end": last_end}
        start = min(x.start_date for x in subs)
        end = max(x.end_date for x in subs)
        current = next((x for x in subs if x.start_date <= today <= x.end_date), subs[0])
        return {"active": True, "start": start, "end": end, "step": current.step, "source": current.source,
                "days_left": trading_days_between(max(today, start), end)}


def sync_role(user: dict) -> dict:
    """Drop to FREE when the plan expires (and upgrade when it becomes active). Runs on every page load."""
    status = subscription_status(user["id"])
    if user["role"] in ("admin", "sub_admin"):
        return {**user, "subscription": status}
    want = "paid" if (status["active"] or user["comp_paid"]) else "free"
    if want != user["role"]:
        with session_scope() as s:
            u = s.get(User, user["id"])
            if u:
                u.role = want
        audit("role_auto", f"{user['role']} -> {want} (plan {'active' if status['active'] else 'expired'})", user)
        user = {**user, "role": want, "role_changed_from": user["role"]}
    return {**user, "subscription": status}


def _period(s, user_id: int, unit: str, value: int) -> tuple[date, date]:
    """Next validity window: starts the next trading day after today or after the current plan ends."""
    today = today_ist()
    last_end = s.scalar(select(func.max(Subscription.end_date)).where(
        Subscription.user_id == user_id, Subscription.is_cancelled.is_(False)))
    base = last_end if (last_end and last_end >= today) else today
    start = next_trading_day(base)
    end = add_months_end(start, value) if unit == "months" else add_trading_days(start, value)
    return start, end


def upi_uri(amount: float, note: str = "") -> str:
    cfg = cfg_all()
    amt = str(int(amount)) if float(amount).is_integer() else f"{float(amount):.2f}"
    params = {"pa": cfg["upi_id"], "pn": cfg["payee_name"], "am": amt, "cu": "INR"}
    if note:
        params["tn"] = note
    return "upi://pay?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote, safe="@")


def qr_png(data: str) -> bytes:
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(data)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return buf.getvalue()


def _save_screenshot(user_id: int, uploaded) -> str:
    name = getattr(uploaded, "name", "upload.png")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else "png"
    if ext not in ALLOWED_IMAGE_EXT:
        raise ValueError("Screenshot must be a PNG, JPG or WEBP image.")
    data = uploaded.getvalue()
    if len(data) > 5 * 1024 * 1024:
        raise ValueError("Screenshot must be smaller than 5 MB.")
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception as exc:
        raise ValueError("The uploaded file is not a valid image.") from exc
    path = UPLOAD_DIR / "payments" / f"u{user_id}_{now_ist():%Y%m%d_%H%M%S}.{ext}"
    path.write_bytes(data)
    return f"payments/{path.name}"  # stored relative to the data folder, so it survives moving the folder


def resolve_upload(stored: str | None) -> Path | None:
    """Find an uploaded file from its stored path (relative, or absolute from an older data folder)."""
    if not stored:
        return None
    p = Path(stored)
    candidates = [p] if p.is_absolute() else []
    candidates += [UPLOAD_DIR / stored, UPLOAD_DIR / "payments" / p.name]
    return next((c for c in candidates if c.exists()), None)


def submit_payment(user: dict, utr: str, screenshot=None) -> int:
    utr = re.sub(r"\s+", "", utr or "").upper()
    if not UTR_RE.match(utr):
        raise ValueError("Enter a valid UTR / UPI reference number (6-35 letters or digits).")
    plan = current_plan(user)
    if not plan:
        raise ValueError("No plan is available right now. Contact admin.")
    with session_scope() as s:
        if s.scalar(select(func.count(Payment.id)).where(Payment.user_id == user["id"], Payment.status == "Pending")):
            raise ValueError("You already have a payment waiting for approval.")
        if s.scalar(select(func.count(Payment.id)).where(Payment.utr == utr, Payment.status != "Rejected")):
            raise ValueError("This UTR has already been submitted.")
        path = _save_screenshot(user["id"], screenshot) if screenshot is not None else None
        p = Payment(user_id=user["id"], user_email=user["email"], plan_id=plan["id"], step=plan["step"],
                    installment_no=next_installment(user, plan), amount=int(plan["price"]), utr=utr,
                    screenshot_path=path, status="Pending", submitted_at=now_ist())
        s.add(p)
        s.flush()
        pid = p.id
    audit("payment_submitted", f"#{pid} step {plan['step']} Rs {plan['price']} UTR {utr}", user)
    return pid


def _advance_ladder(s, u, plan, installment_no: int) -> None:
    if plan.step >= (u.current_step or 1):
        if plan.step > (u.current_step or 1):
            u.current_step, u.current_installment = plan.step, 0
        u.current_installment = max(u.current_installment or 0, installment_no)
        if plan.installments and u.current_installment >= plan.installments:
            nxt = s.scalar(select(func.min(Plan.step)).where(Plan.step > plan.step, Plan.is_active.is_(True)))
            if nxt:
                u.current_step, u.current_installment = nxt, 0


def approve_payment(payment_id: int, actor: dict) -> str:
    with session_scope() as s:
        p = s.get(Payment, payment_id)
        if not p or p.status != "Pending":
            raise ValueError("This payment is not pending any more.")
        u = s.get(User, p.user_id) if p.user_id else None
        if not u:
            raise ValueError("The user for this payment no longer exists.")
        plan = s.get(Plan, p.plan_id) if p.plan_id else None
        if not plan:
            raise ValueError("The plan for this payment no longer exists.")
        start, end = _period(s, u.id, plan.duration_unit, plan.duration_value)
        s.add(Subscription(user_id=u.id, plan_id=plan.id, step=plan.step, installment_no=p.installment_no,
                           start_date=start, end_date=end, source="payment", payment_id=p.id,
                           created_by=actor.get("email", "")))
        p.status, p.reviewed_at, p.reviewed_by = "Approved", now_ist(), actor.get("email", "")
        _advance_ladder(s, u, plan, p.installment_no)
        if u.role == "free":
            u.role = "paid"
        email = u.email
    msg = f"Approved for {email}: valid {start:%d %b %Y} → {end:%d %b %Y}."
    audit("payment_approved", f"#{payment_id} {msg}", actor)
    return msg


def reject_payment(payment_id: int, reason: str, actor: dict) -> None:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("Please enter a reason for rejection.")
    with session_scope() as s:
        p = s.get(Payment, payment_id)
        if not p or p.status != "Pending":
            raise ValueError("This payment is not pending any more.")
        p.status, p.reject_reason = "Rejected", reason[:300]
        p.reviewed_at, p.reviewed_by = now_ist(), actor.get("email", "")
    audit("payment_rejected", f"#{payment_id} {reason}", actor)


def payments_df(user_id: int | None = None, status: str | None = None) -> pd.DataFrame:
    q = select(Payment.id, Payment.user_id, Payment.user_email, Payment.step, Payment.installment_no, Payment.amount,
               Payment.utr, Payment.status, Payment.reject_reason, Payment.submitted_at, Payment.reviewed_at,
               Payment.reviewed_by, Payment.screenshot_path).order_by(Payment.id.desc())
    if user_id is not None:
        q = q.where(Payment.user_id == user_id)
    if status:
        q = q.where(Payment.status == status)
    return read_df(q)


def subscriptions_df(user_id: int) -> pd.DataFrame:
    return read_df(select(Subscription.id, Subscription.step, Subscription.installment_no, Subscription.start_date,
                          Subscription.end_date, Subscription.source, Subscription.is_cancelled, Subscription.note,
                          Subscription.created_by).where(Subscription.user_id == user_id)
                   .order_by(Subscription.start_date.desc()))


def extend_subscription(user_id: int, n_days: int, actor: dict, note: str = "") -> str:
    if n_days < 1:
        raise ValueError("Enter at least 1 trading day.")
    with session_scope() as s:
        u = s.get(User, user_id)
        if not u:
            raise ValueError("User not found")
        start, end = _period(s, user_id, "trading_days", n_days)
        s.add(Subscription(user_id=user_id, start_date=start, end_date=end, source="admin_extend",
                           note=(note or f"Free extension: {n_days} trading days")[:300],
                           created_by=actor.get("email", "")))
        if u.role == "free":
            u.role = "paid"
        email = u.email
    msg = f"Extended {email} by {n_days} trading days ({start:%d %b %Y} → {end:%d %b %Y})."
    audit("subscription_extended", msg, actor)
    return msg


def set_ladder_step(user_id: int, step: int, actor: dict, grant: bool = False) -> str:
    with session_scope() as s:
        u = s.get(User, user_id)
        plan = s.scalars(select(Plan).where(Plan.step == step)).first()
        if not u or not plan:
            raise ValueError("User or step not found")
        u.current_step, u.current_installment = step, 0
        msg = f"{u.email} moved to step {step} ({plan.name})."
        if grant:
            start, end = _period(s, user_id, plan.duration_unit, plan.duration_value)
            s.add(Subscription(user_id=user_id, plan_id=plan.id, step=step, installment_no=1, start_date=start,
                               end_date=end, source="admin_step", note="Complimentary (admin)",
                               created_by=actor.get("email", "")))
            _advance_ladder(s, u, plan, 1)
            if u.role == "free":
                u.role = "paid"
            msg += f" Validity granted {start:%d %b %Y} → {end:%d %b %Y}."
    audit("ladder_step_set", msg, actor)
    return msg


def cancel_active(user_id: int, actor: dict) -> int:
    with session_scope() as s:
        n = s.execute(update(Subscription).where(Subscription.user_id == user_id, Subscription.end_date >= today_ist(),
                                                 Subscription.is_cancelled.is_(False))
                      .values(is_cancelled=True)).rowcount or 0
    audit("subscriptions_cancelled", f"user_id={user_id} n={n}", actor)
    return n


def admin_stats() -> dict:
    today = today_ist()
    month_start = datetime.combine(today.replace(day=1), dtime.min)
    week_start = datetime.combine(today - timedelta(days=7), dtime.min)
    with session_scope() as s:
        users = s.scalar(select(func.count(User.id))) or 0
        paid = s.scalar(select(func.count(User.id)).where(User.role == "paid")) or 0
        revenue = s.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "Approved")) or 0
        month_rev = s.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == "Approved", Payment.reviewed_at >= month_start)) or 0
        pending = s.scalar(select(func.count(Payment.id)).where(Payment.status == "Pending")) or 0
        week = s.scalar(select(func.count(User.id)).where(User.created_at >= week_start)) or 0
    return {"users": users, "paid": paid, "revenue": int(revenue), "month_revenue": int(month_rev),
            "pending": pending, "signups_7d": week}


# =====================================================================================================
# 10. PRICES (yfinance), INDICATORS, CAR, FUNDAMENTALS
# =====================================================================================================
INDEX_SYMBOLS = {"^NSEI": "Nifty 50", "^NSEBANK": "Nifty Bank", "^CNXIT": "Nifty IT", "^INDIAVIX": "India VIX"}


def yahoo_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    return s if (s.startswith("^") or s.endswith(".NS") or s.endswith(".BO")) else f"{s}.NS"


def _norm_ohlcv(df: pd.DataFrame) -> pd.DataFrame | None:
    if df is None or df.empty:
        return None
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    if "close" not in df.columns:
        if "adj_close" not in df.columns:
            return None
        df["close"] = df["adj_close"]
    for col in ("open", "high", "low", "volume"):
        if col not in df.columns:
            df[col] = float("nan")
    df = df[["open", "high", "low", "close", "volume"]].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["close"])
    df = df[df["close"] > 0]
    if df.empty:
        return None
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_convert("Asia/Kolkata").tz_localize(None)
    df.index = idx.normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    for col in ("open", "high", "low"):
        df[col] = df[col].fillna(df["close"])
    df["volume"] = df["volume"].fillna(0.0)
    return df


def _extract_frame(raw: pd.DataFrame, ysym: str) -> pd.DataFrame | None:
    if raw is None or raw.empty:
        return None
    if isinstance(raw.columns, pd.MultiIndex):
        if ysym in set(raw.columns.get_level_values(0)):
            return _norm_ohlcv(raw[ysym])
        if ysym in set(raw.columns.get_level_values(1)):
            return _norm_ohlcv(raw.xs(ysym, axis=1, level=1))
        return None
    return _norm_ohlcv(raw)


def download_batch(symbols: list[str], period: str = "2y", retries: int = 3,
                   pause: float = 2.0) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """One batch via yf.download(threads=True); retry with back-off when Yahoo throttles. Never invents prices."""
    import yfinance as yf

    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, str] = {}
    pending = list(dict.fromkeys(symbols))
    for attempt in range(1, retries + 1):
        if not pending:
            break
        ymap = {yahoo_symbol(s): s for s in pending}
        raw = None
        try:
            raw = yf.download(tickers=list(ymap), period=period, interval="1d", group_by="ticker",
                              auto_adjust=True, threads=True, progress=False, timeout=30)
        except Exception as exc:
            log.warning("Batch download failed (attempt %s/%s): %s", attempt, retries, exc)
            for s in pending:
                errors[s] = f"Download error: {exc}"[:200]
        still = []
        for ysym, sym in ymap.items():
            df = _extract_frame(raw, ysym) if raw is not None else None
            if df is not None and not df.empty:
                frames[sym] = df
                errors.pop(sym, None)
            else:
                still.append(sym)
                errors.setdefault(sym, "No data returned by Yahoo Finance (delisted / renamed / throttled)")
        pending = still
        looks_throttled = len(still) == len(ymap) or len(still) > max(3, 0.3 * len(ymap))
        if not pending or not looks_throttled:
            break
        if attempt < retries:
            time.sleep(pause * (2 ** (attempt - 1)))
    return frames, errors


def save_prices(symbol: str, df: pd.DataFrame) -> int:
    rows = []
    for ts, o, h, lo, c, v in zip(df.index, df["open"], df["high"], df["low"], df["close"], df["volume"]):
        close = _num(c)
        if close is None:
            continue
        rows.append({"symbol": symbol, "date": pd.Timestamp(ts).date(), "open": _num(o), "high": _num(h),
                     "low": _num(lo), "close": close, "volume": _num(v) or 0.0})
    with session_scope() as s:
        s.execute(delete(Price).where(Price.symbol == symbol))
        if rows:
            s.execute(insert(Price), rows)
    return len(rows)


def load_prices(symbol: str, start: date | None = None) -> pd.DataFrame:
    q = select(Price.date, Price.open, Price.high, Price.low, Price.close, Price.volume).where(Price.symbol == symbol)
    if start is not None:
        q = q.where(Price.date >= start)
    df = read_df(q.order_by(Price.date))
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")


NAN = float("nan")


def _last(series: pd.Series) -> float:
    if series is None or series.empty:
        return NAN
    v = _num(series.iloc[-1])
    return NAN if v is None else v


def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(int(n), min_periods=int(n)).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI."""
    delta = close.diff()
    avg_gain = delta.clip(lower=0.0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = (-delta).clip(lower=0.0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    out = 100 - 100 / (1 + avg_gain / avg_loss.replace(0, np.nan))
    return out.where(avg_loss != 0, 100.0)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder's Average True Range from daily high / low / close."""
    high, low, close = df["high"].astype(float), df["low"].astype(float), df["close"].astype(float)
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / int(period), adjust=False, min_periods=int(period)).mean()


def short_term_stop(close: float, sma50: float | None, atr_val: float | None, cfg: dict) -> tuple[float, str]:
    """Stop-loss for a short-term signal. Shared by the live engine and the backtest so they can never differ.

    sma_pct: higher of SMA 50 and the % floor below close (original rule).
    atr:     close - multiplier x ATR, with the risk clamped between the min and max % of close.
    Falls back to sma_pct when ATR is unavailable.
    """
    if str(cfg.get("sl_method", "sma_pct")) == "atr" and atr_val is not None and math.isfinite(atr_val) and atr_val > 0:
        risk_pct = float(cfg["atr_multiplier"]) * float(atr_val) / close * 100
        risk_pct = min(max(risk_pct, float(cfg["sl_min_risk_pct"])), float(cfg["sl_max_risk_pct"]))
        return close * (1 - risk_pct / 100), "atr"
    floor = close * (1 - float(cfg["st_sl_pct"]) / 100)
    return (max(float(sma50), floor) if sma50 is not None and math.isfinite(sma50) else floor), "sma_pct"


def _high_position(window: pd.DataFrame, basis: str) -> int:
    values = (window["high"] if basis == "high" else window["close"]).to_numpy(dtype=float)
    if len(values) == 0 or np.all(np.isnan(values)):
        return 0
    rev = np.nan_to_num(values[::-1], nan=-np.inf)
    return len(values) - 1 - int(np.argmax(rev))  # most recent occurrence of the 1-year high


def car_series(df: pd.DataFrame, lookback: int = 252, basis: str = "high") -> pd.Series:
    """CAR line = running average of closes from the 1-year high to today."""
    window = df.tail(lookback)
    if window.empty:
        return pd.Series(dtype=float)
    return window["close"].iloc[_high_position(window, basis):].expanding().mean()


def car_analysis(df: pd.DataFrame, lookback: int = 252, rising_days: int = 10, basis: str = "high") -> dict:
    window = df.tail(lookback)
    if window.empty:
        return {"car": NAN, "car_rising_days": 0, "car_positive": False, "car_high_date": None}
    pos = _high_position(window, basis)
    car = window["close"].iloc[pos:].expanding().mean()
    rising = 0
    for d in car.diff().dropna().to_numpy()[::-1]:
        if d > 0:
            rising += 1
        else:
            break
    return {"car": _last(car), "car_rising_days": int(rising), "car_positive": bool(rising >= int(rising_days)),
            "car_high_date": window.index[pos].date()}


def compute_indicators(df: pd.DataFrame, cfg: dict) -> dict:
    close = df["close"].astype(float)
    n = len(close)
    last_close = float(close.iloc[-1])
    prev_close = float(close.iloc[-2]) if n > 1 else NAN
    s30, s50, s200 = (_last(sma(close, cfg[k])) for k in ("sma_short", "sma_mid", "sma_long"))
    tail = df.tail(252)
    high_52w, low_52w = float(tail["high"].max()), float(tail["low"].min())
    vol = float(df["volume"].iloc[-1])
    prev_vol = df["volume"].iloc[-21:-1]  # the 20 sessions before today
    vol_avg20 = float(prev_vol.mean()) if len(prev_vol) else NAN
    vol_ratio = vol / vol_avg20 if vol_avg20 and math.isfinite(vol_avg20) and vol_avg20 > 0 else NAN
    car = car_analysis(df, 252, int(cfg["car_rising_days"]), str(cfg.get("car_high_basis", "high")))
    moves = close.pct_change().abs().tail(252)  # one-day moves: a huge one usually means an unadjusted split / demerger
    max_move = float(moves.max() * 100) if moves.notna().any() else NAN
    glitch_date = moves.idxmax().date() if math.isfinite(max_move) else None

    def above(v: float) -> bool:
        return math.isfinite(v) and last_close > v

    a30, a50, a200 = above(s30), above(s50), above(s200)
    return {
        "as_of": df.index[-1].date(), "close": last_close, "prev_close": prev_close,
        "change_pct": (last_close / prev_close - 1) * 100 if prev_close and math.isfinite(prev_close) else NAN,
        "sma30": s30, "sma50": s50, "sma200": s200,
        "pct_from_sma200": (last_close / s200 - 1) * 100 if math.isfinite(s200) and s200 else NAN,
        "high_52w": high_52w, "low_52w": low_52w,
        "pct_from_high": (last_close / high_52w - 1) * 100 if high_52w else NAN,
        "volume": vol, "vol_avg20": vol_avg20, "vol_ratio": vol_ratio,
        "rsi14": _last(rsi(close, int(cfg.get("rsi_period", 14)))),
        "atr14": _last(atr(df, int(cfg.get("atr_period", 14)))), "max_move_pct": max_move, "glitch_date": glitch_date, **car,
        "above30": a30, "above50": a50, "above200": a200,
        "breakout": bool(a30 and a50 and a200 and car["car_positive"]), "data_days": n,
    }


class NoData(Exception):
    pass


def _annual_financials(tk) -> dict:
    """3-year revenue CAGR and latest-year profit growth from the annual income statement (None when unavailable)."""
    out = {"revenue_cagr_3y": None, "profit_growth": None, "fin_years": 0}
    try:
        stmt = tk.income_stmt
    except Exception:
        return out
    if stmt is None or getattr(stmt, "empty", True):
        return out

    def series(names):
        for name in names:
            if name in stmt.index:
                s = pd.to_numeric(stmt.loc[name], errors="coerce").dropna()
                if len(s):
                    s.index = pd.to_datetime(s.index)
                    return s.sort_index()
        return None

    rev = series(["Total Revenue", "Operating Revenue", "Revenue"])
    ni = series(["Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"])
    if rev is not None:
        out["fin_years"] = int(len(rev))
        if len(rev) >= 4 and rev.iloc[-4] > 0 and rev.iloc[-1] > 0:  # 3 yearly steps = 4 annual points
            out["revenue_cagr_3y"] = _num(((rev.iloc[-1] / rev.iloc[-4]) ** (1 / 3) - 1) * 100)
    if ni is not None and len(ni) >= 2 and ni.iloc[-2] != 0:
        out["profit_growth"] = _num((ni.iloc[-1] - ni.iloc[-2]) / abs(ni.iloc[-2]) * 100)
    return out


def _parse_info(symbol: str, info: dict, fin: dict | None = None) -> dict:
    fin = fin or {}
    price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice")) or _num(info.get("previousClose"))
    pe, roe, de = _num(info.get("trailingPE")), _num(info.get("returnOnEquity")), _num(info.get("debtToEquity"))
    rg, eg = _num(info.get("revenueGrowth")), _num(info.get("earningsGrowth"))
    rate = _num(info.get("dividendRate")) or _num(info.get("trailingAnnualDividendRate"))
    if rate and price:
        dy = rate / price * 100
    else:
        t = _num(info.get("trailingAnnualDividendYield"))
        dy = t * 100 if t is not None else None
    return {
        "symbol": symbol, "fetched_on": today_ist(),
        "name": str(info.get("longName") or info.get("shortName") or "")[:200],
        "sector": str(info.get("sector") or "")[:100], "industry": str(info.get("industry") or "")[:150],
        "market_cap": _num(info.get("marketCap")), "pe": pe if pe is not None and pe > 0 else None,
        "pb": _num(info.get("priceToBook")), "eps": _num(info.get("trailingEps")),
        "roe": roe * 100 if roe is not None else None,
        "de": de / 100 if de is not None else None,  # Yahoo reports D/E in percent
        "revenue_growth": rg * 100 if rg is not None else None,
        "earnings_growth": eg * 100 if eg is not None else None,
        "dividend_yield": dy, "book_value": _num(info.get("bookValue")),
        "revenue_cagr_3y": fin.get("revenue_cagr_3y"), "profit_growth": fin.get("profit_growth"),
        "fin_years": int(fin.get("fin_years") or 0), "fin_fetched_on": today_ist(), "updated_at": now_ist(),
    }


def fetch_fundamental(symbol: str, retries: int = 3) -> dict:
    import yfinance as yf

    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            tk = yf.Ticker(yahoo_symbol(symbol))
            info = tk.info or {}
            if info.get("marketCap") is None and not info.get("longName") and not info.get("shortName"):
                raise NoData("No fundamentals returned by Yahoo Finance")
            return _parse_info(symbol, info, _annual_financials(tk))
        except NoData:
            raise
        except Exception as exc:  # throttling / network: back off and retry
            last_exc = exc
            time.sleep(1.5 * (2 ** attempt))
    raise RuntimeError(str(last_exc)[:200] if last_exc else "Unknown error")


def refresh_fundamentals(symbols: list[str], force: bool = False, progress=None, should_stop=None,
                         workers: int = 4) -> tuple[int, dict[str, str]]:
    """Fetch fundamentals for symbols not yet fetched today (all of them when force=True)."""
    today = today_ist()
    with session_scope() as s:
        fresh = set(s.scalars(select(Fundamental.symbol).where(Fundamental.fetched_on == today,
                                                               Fundamental.fin_fetched_on == today)).all())
    todo = [x for x in dict.fromkeys(symbols) if force or x not in fresh]
    failures: dict[str, str] = {}
    if not todo:
        return 0, failures
    ok = done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_fundamental, sym): sym for sym in todo}
        for fut in as_completed(futures):
            sym = futures[fut]
            done += 1
            try:
                row = fut.result()
                with session_scope() as s:
                    s.merge(Fundamental(**row))
                ok += 1
            except Exception as exc:
                failures[sym] = str(exc)[:200]
            if progress:
                progress(done, len(todo), f"Fundamentals {done}/{len(todo)}: {sym}")
            if should_stop and done % 5 == 0 and should_stop():
                for f in futures:
                    f.cancel()
                break
    return ok, failures


def fundamentals_df() -> pd.DataFrame:
    return read_df(select(Fundamental))


def fundamentals_map() -> dict[str, dict]:
    df = fundamentals_df()
    if df.empty:
        return {}
    df = df.astype(object).where(pd.notna(df), None)
    return {r["symbol"]: r for r in df.to_dict("records")}


def sector_median_pe(df: pd.DataFrame) -> dict:
    """Median positive P/E per (Yahoo) sector, plus '__all__' for the whole universe."""
    if df is None or df.empty:
        return {"__all__": None}
    d = df.assign(pe=pd.to_numeric(df["pe"], errors="coerce"))
    d = d[d["pe"].between(0.01, 300)]
    out: dict = {"__all__": float(d["pe"].median()) if len(d) else None}
    for sector, g in d.groupby("sector"):
        if sector and len(g) >= 3:
            out[sector] = float(g["pe"].median())
    return out


# =====================================================================================================
# 11. NEWS: RSS -> STOCK MATCHING -> SENTIMENT (Claude API or VADER + finance keywords)
# =====================================================================================================
EXTRA_ALIASES: dict[str, list[str]] = {
    "RELIANCE": ["Reliance Industries", "RIL"], "TCS": ["Tata Consultancy"], "HDFCBANK": ["HDFC Bank"],
    "ICICIBANK": ["ICICI Bank"], "SBIN": ["SBI", "State Bank of India"], "BHARTIARTL": ["Bharti Airtel", "Airtel"],
    "HINDUNILVR": ["HUL", "Hindustan Unilever"], "LT": ["L&T", "Larsen & Toubro", "Larsen and Toubro", "Larsen"],
    "M&M": ["M&M", "Mahindra & Mahindra", "Mahindra and Mahindra"], "MARUTI": ["Maruti", "Maruti Suzuki"],
    "KOTAKBANK": ["Kotak Mahindra Bank", "Kotak Bank"], "BAJFINANCE": ["Bajaj Finance"],
    "BAJAJFINSV": ["Bajaj Finserv"], "BAJAJ-AUTO": ["Bajaj Auto"], "BAJAJHFL": ["Bajaj Housing Finance"],
    "ASIANPAINT": ["Asian Paints"], "SUNPHARMA": ["Sun Pharma", "Sun Pharmaceutical"],
    "ULTRACEMCO": ["UltraTech", "UltraTech Cement"], "HCLTECH": ["HCLTech", "HCL Tech", "HCL Technologies"],
    "POWERGRID": ["Power Grid", "PowerGrid"], "COALINDIA": ["Coal India"], "ADANIENT": ["Adani Enterprises"],
    "ADANIPORTS": ["Adani Ports"], "ADANIGREEN": ["Adani Green"], "ADANIPOWER": ["Adani Power"],
    "ADANIENSOL": ["Adani Energy Solutions", "Adani Energy"], "TATASTEEL": ["Tata Steel"], "TATAPOWER": ["Tata Power"],
    "TATACHEM": ["Tata Chemicals"], "TATATECH": ["Tata Technologies"], "TATACONSUM": ["Tata Consumer"],
    "TMPV": ["Tata Motors PV", "Tata Motors Passenger"], "TMCV": ["Tata Motors CV", "Tata Motors Commercial"],
    "EICHERMOT": ["Eicher Motors", "Eicher", "Royal Enfield"], "HEROMOTOCO": ["Hero MotoCorp"], "TVSMOTOR": ["TVS Motor"],
    "DRREDDY": ["Dr Reddy's", "Dr. Reddy's", "Dr Reddys"], "DIVISLAB": ["Divi's Labs", "Divis Labs", "Divi's Laboratories"],
    "APOLLOHOSP": ["Apollo Hospitals"], "NESTLEIND": ["Nestle India"], "INDUSINDBK": ["IndusInd Bank", "IndusInd"],
    "PNB": ["Punjab National Bank"], "INDIANB": ["Indian Bank"], "BANKINDIA": ["Bank of India"],
    "ETERNAL": ["Eternal Ltd", "Zomato", "Blinkit"], "PAYTM": ["Paytm", "One 97"], "NYKAA": ["Nykaa"],
    "POLICYBZR": ["PB Fintech", "Policybazaar", "PolicyBazaar"], "JIOFIN": ["Jio Financial"],
    "NAUKRI": ["Info Edge", "Naukri"], "DMART": ["DMart", "Avenue Supermarts"],
    "INDIGO": ["IndiGo", "InterGlobe Aviation", "InterGlobe"], "BEL": ["Bharat Electronics"],
    "HAL": ["Hindustan Aeronautics"], "IOC": ["Indian Oil", "IOCL"], "OIL": ["Oil India"], "BPCL": ["Bharat Petroleum"],
    "HINDPETRO": ["HPCL", "Hindustan Petroleum"], "VEDL": ["Vedanta"], "SAIL": ["Steel Authority of India"],
    "IDEA": ["Vodafone Idea"], "YESBANK": ["Yes Bank"], "LICI": ["LIC", "Life Insurance Corporation"],
    "LICHSGFIN": ["LIC Housing Finance", "LIC Housing"], "GICRE": ["GIC Re"], "NIACL": ["New India Assurance"],
    "SBILIFE": ["SBI Life"], "SBICARD": ["SBI Card", "SBI Cards"], "HDFCLIFE": ["HDFC Life"], "HDFCAMC": ["HDFC AMC"],
    "ICICIPRULI": ["ICICI Prudential Life", "ICICI Pru Life"], "ICICIGI": ["ICICI Lombard"],
    "BSE": ["BSE Ltd", "BSE shares", "BSE stock"], "RVNL": ["Rail Vikas Nigam"], "TITAN": ["Titan Company"],
    "TRENT": ["Zudio"], "ITCHOTELS": ["ITC Hotels"], "INDHOTEL": ["Indian Hotels", "Taj Hotels"],
    "LTM": ["LTIMindtree", "LTM Limited"], "LTTS": ["L&T Technology Services", "L&T Tech"], "LTF": ["L&T Finance"],
    "M&MFIN": ["Mahindra Finance", "M&M Financial"], "MOTHERSON": ["Samvardhana Motherson", "Motherson"],
    "HYUNDAI": ["Hyundai Motor India", "Hyundai India"], "PFC": ["Power Finance Corporation", "Power Finance Corp"],
    "RECLTD": ["REC Ltd", "REC Limited"], "UNITDSPR": ["United Spirits", "Diageo India"], "UBL": ["United Breweries"],
    "SHREECEM": ["Shree Cement"], "SUPREMEIND": ["Supreme Industries"], "GODREJPROP": ["Godrej Properties"],
    "GODREJIND": ["Godrej Industries"], "JINDALSTEL": ["Jindal Steel"], "CEATLTD": ["CEAT"],
    "DIXON": ["Dixon Technologies", "Dixon Tech"], "MCX": ["Multi Commodity Exchange"], "CDSL": ["Central Depository"],
    "IEX": ["Indian Energy Exchange"], "MAZDOCK": ["Mazagon Dock"], "COCHINSHIP": ["Cochin Shipyard"],
    "BDL": ["Bharat Dynamics"], "BHEL": ["Bharat Heavy Electricals"], "ONGC": ["Oil and Natural Gas", "Oil & Natural Gas"],
    "NTPCGREEN": ["NTPC Green"], "ACC": ["ACC Ltd", "ACC Cement", "ACC shares"], "RPOWER": ["Reliance Power"],
    "CENTRALBK": ["Central Bank of India"], "IOB": ["Indian Overseas Bank"], "UCOBANK": ["UCO Bank"],
    "PSB": ["Punjab & Sind Bank", "Punjab and Sind Bank"], "SOUTHBANK": ["South Indian Bank"],
    "HCC": ["Hindustan Construction"], "EASEMYTRIP": ["EaseMyTrip", "Easy Trip Planners"],
}
SYMBOL_STOPLIST = {"BSE", "OIL", "IDEA", "ACC", "PSB", "URJA", "AMBER", "GLAND"}
COMMON_WORDS = {
    "India", "Indian", "Bharat", "National", "Global", "United", "Standard", "General", "Capital", "Finance", "Power",
    "Energy", "Steel", "Cement", "Auto", "Motors", "Bank", "Industries", "Enterprises", "Technologies", "Systems",
    "Solutions", "Services", "Holdings", "Investments", "Products", "International", "Infrastructure", "Housing",
    "Insurance", "Pharma", "Laboratories", "Chemicals", "Textiles", "Foods", "Sugar", "Paper", "Gold", "Silver", "Star",
    "Royal", "Prime", "Supreme", "Premier", "Diamond", "Crystal", "Alpha", "Delta", "Omega", "Future", "Vision",
    "Ideal", "Excel", "Apex", "Shree", "Hindustan", "Asian", "Oriental", "Eastern", "Western", "Southern", "Northern",
    "Central", "Mahindra", "Tata", "Bajaj", "Birla", "Adani", "Reliance", "Godrej", "Jindal", "Market", "Markets",
    "Stock", "Stocks", "Shares", "Today", "Budget", "Nifty", "Sensex", "Rupee", "Dollar", "Metal", "Metals", "Media",
    "Network", "Digital", "Smart", "Green", "Solar", "Water", "Fresh", "Natural", "Healthcare", "Hospital",
    "Hospitals", "Lifestyle", "Fashion", "Retail", "Trade", "Exports", "Logistics", "Shipping", "Ports", "Airport",
    "Airports", "Aviation", "Hotels", "Resorts", "Realty", "Estate", "Estates", "Properties", "Developers",
    "Constructions", "Projects", "Engineering", "Electricals", "Electronics", "Cables", "Tubes", "Pipes", "Castings",
    "Forgings", "Bearings", "Tyres", "Batteries", "Lighting", "Paints", "Ceramics", "Glass", "Plastics", "Polymers",
    "Fibres", "Fertilisers", "Fertilizers", "Seeds", "Agro", "Coffee", "Spices", "Dairy", "Breweries", "Spirits",
    "Tobacco", "Leather", "Footwear", "Jewellers", "Jewellery", "Diamonds", "Gems", "Securities", "Broking",
    "Ventures", "Corporation", "Company", "Limited", "Group", "Brothers", "Agencies", "Traders", "Mills", "Works",
    "Unique", "Quality", "Classic", "Modern", "Universal", "Dynamic", "Creative", "Precision", "Advance", "Advanced",
    "First", "Great", "Grand", "Super", "Mega", "Ultra", "Micro", "Value", "Growth", "Income", "Equity", "Trust",
    "Asset", "Assets", "Wealth", "Money", "Credit", "Leasing", "Finvest", "Fincorp", "Finserv", "Urban", "Rural",
    "Metro", "Union", "Sterling", "Popular", "Bright", "Shakti", "Laxmi", "Lakshmi", "Ganesh", "Krishna", "Balaji",
    "Vishnu",
}
GENERIC_WORDS = {"india", "indian", "limited", "ltd", "company", "corporation", "industries", "enterprises", "bank",
                 "finance", "capital", "power", "energy", "services", "solutions", "holdings", "investments",
                 "technologies", "systems", "products", "international", "global", "national", "general", "group",
                 "the", "of", "and", "&", "life", "insurance", "housing", "steel", "cement"}
_STOP_END = {"of", "and", "&", "the", "for", "de", "in"}
_LEGAL = re.compile(r"\s*\b(limited|ltd\.?|pvt\.?|private|plc|inc\.?)\s*$", re.I)
_TRAIL = re.compile(r"\s+(india|industries|enterprises|corporation|company|co\.?|international|holdings)$", re.I)
POSITIVE_TERMS = {
    "surge": 1.5, "surges": 1.5, "soar": 1.5, "soars": 1.5, "zoom": 1.2, "zooms": 1.2, "jump": 1.0, "jumps": 1.0,
    "rally": 1.0, "rallies": 1.0, "gains": 0.6, "climbs": 0.8, "rises": 0.6, "record high": 1.5, "all-time high": 1.5,
    "52-week high": 1.0, "upper circuit": 2.0, "upgrade": 1.5, "upgrades": 1.5, "upgraded": 1.5, "outperform": 1.0,
    "beats estimates": 2.0, "beat estimates": 2.0, "profit rises": 1.5, "profit jumps": 2.0, "profit surges": 2.0,
    "net profit up": 1.5, "revenue rises": 1.0, "order win": 2.0, "bags order": 2.0, "wins order": 2.0,
    "secures order": 2.0, "bags contract": 2.0, "wins contract": 2.0, "buyback": 1.5, "bonus issue": 1.5,
    "special dividend": 1.5, "acquisition": 0.8, "expansion": 0.8, "approval": 1.0, "usfda approval": 2.0,
    "partnership": 0.8, "strong growth": 1.5, "raises guidance": 2.0, "multibagger": 1.0, "turnaround": 1.5,
    "debt-free": 1.5, "target price raised": 1.5, "hikes target": 1.5, "stake buy": 1.0, "record order": 2.0,
    "robust": 0.8, "strong demand": 1.0, "margin expansion": 1.2,
}
NEGATIVE_TERMS = {
    "plunge": -1.5, "plunges": -1.5, "crash": -2.0, "crashes": -2.0, "tank": -1.5, "tanks": -1.5, "slump": -1.5,
    "slumps": -1.5, "falls": -0.8, "drops": -0.8, "declines": -0.8, "slides": -0.8, "tumbles": -1.2, "sinks": -1.2,
    "downgrade": -1.5, "downgrades": -1.5, "downgraded": -1.5, "underperform": -1.0, "misses estimates": -2.0,
    "loss widens": -2.0, "net loss": -1.5, "profit falls": -1.5, "profit drops": -1.5, "profit declines": -1.5,
    "revenue falls": -1.0, "fraud": -3.0, "scam": -3.0, "raid": -2.0, "raids": -2.0, "probe": -1.5,
    "investigation": -1.5, "sebi order": -2.0, "sebi bans": -3.0, "penalty": -1.5, "default": -2.5,
    "defaults": -2.5, "insolvency": -3.0, "bankruptcy": -3.0, "resigns": -1.0, "resignation": -1.0, "pledge": -1.0,
    "lawsuit": -1.5, "ban": -1.5, "recall": -1.0, "warning letter": -2.0, "52-week low": -1.0, "lower circuit": -2.0,
    "cuts guidance": -2.0, "target price cut": -1.5, "weak": -0.8, "selloff": -1.5, "sell-off": -1.5,
    "margin pressure": -1.0, "block deal": -0.3, "stake sale": -0.8, "fire": -1.0, "shutdown": -1.5, "strike": -1.0,
}


def clean_text(raw: str, limit: int = 300) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(str(raw), "html.parser").get_text(" ", strip=True)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()[:limit]


def _entry_time(e) -> datetime:
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:
            try:
                dt_ = datetime.fromtimestamp(timegm(t), tz=timezone.utc).astimezone(IST).replace(tzinfo=None)
                return min(dt_, now_ist())
            except Exception:
                continue
    return now_ist()


def fetch_feed(url: str, source: str) -> list[dict]:
    resp = requests.get(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"},
                        timeout=15)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    if getattr(feed, "bozo", False) and not feed.entries:
        raise RuntimeError(f"Invalid feed ({getattr(feed, 'bozo_exception', 'parse error')})")
    items = []
    for e in feed.entries[:80]:
        title = clean_text(e.get("title", ""), 500)
        link = str(e.get("link") or "").strip()
        if title and link:
            items.append({"headline": title, "link": link[:1000], "source": source,
                          "snippet": clean_text(e.get("summary") or e.get("description") or "", 400),
                          "published_at": _entry_time(e)})
    return items


def company_aliases(name: str) -> set[str]:
    if not name:
        return set()
    n = re.sub(r"\(.*?\)", " ", str(name))
    n = re.sub(r"\s+", " ", n).strip(" .,-")
    n = re.sub(r"^the\s+", "", n, flags=re.I)
    for _ in range(2):
        n = _LEGAL.sub("", n).strip(" .,-")
    cands = {n}
    short = _TRAIL.sub("", n).strip(" .,-&")
    if short and short != n:
        cands.add(short)
    out = set()
    for a in cands:
        words = a.split()
        if not words or words[-1].lower() in _STOP_END:
            continue
        if len(words) >= 2:
            if len(a) >= 6 and not all(w.lower() in GENERIC_WORDS for w in words):
                out.add(a)
        elif len(words[0]) >= 5 and words[0].capitalize() not in COMMON_WORDS and words[0].upper() != words[0]:
            out.add(words[0])
    return out


def _compile_aliases(aliases, flags: int):
    alist = sorted({a for a in aliases if a}, key=len, reverse=True)
    if not alist:
        return None
    return re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(a) for a in alist) + r")(?![A-Za-z0-9])", flags)


class StockMatcher:
    """Finds NSE stocks mentioned in a text (longest alias first, no double counting)."""

    def __init__(self, known_entries: list[tuple[str, str]], discovery_entries: list[tuple[str, str]]):
        self.names: dict[str, str] = {}
        self.known = {s for s, _ in known_entries}
        self.discovery = {s for s, _ in discovery_entries} - self.known

        def build(entries, include_symbols: bool):
            ci: dict[str, set] = {}
            cs: dict[str, set] = {}

            def add(alias: str, sym: str):
                alias = alias.strip()
                if not alias:
                    return
                if len(alias.split()) >= 2 and not alias.isupper():
                    ci.setdefault(alias.lower(), set()).add(sym)
                else:
                    cs.setdefault(alias, set()).add(sym)

            for sym, name in entries:
                self.names.setdefault(sym, name or sym)
                for a in company_aliases(name):
                    add(a, sym)
                if include_symbols and len(sym) >= 3 and sym not in SYMBOL_STOPLIST and re.fullmatch(r"[A-Z][A-Z0-9&\-]+", sym):
                    add(sym, sym)
            return ({a: next(iter(s)) for a, s in ci.items() if len(s) == 1},
                    {a: next(iter(s)) for a, s in cs.items() if len(s) == 1})

        d_ci, d_cs = build(discovery_entries, include_symbols=False)
        k_ci, k_cs = build(known_entries, include_symbols=True)
        self.ci, self.cs = {**d_ci, **k_ci}, {**d_cs, **k_cs}
        for sym, aliases in EXTRA_ALIASES.items():
            if sym in self.known:
                for a in aliases:
                    if len(a.split()) >= 2 and not a.isupper():
                        self.ci[a.lower()] = sym
                    else:
                        self.cs[a] = sym
        self.re_ci = _compile_aliases(self.ci.keys(), re.IGNORECASE)
        self.re_cs = _compile_aliases(self.cs.keys(), 0)

    def match(self, text: str) -> set[str]:
        if not text:
            return set()
        t = str(text).replace("’", "'").replace("‘", "'")
        found: set[str] = set()
        if self.re_ci is not None:
            spans = []
            for m in self.re_ci.finditer(t):
                sym = self.ci.get(m.group(1).lower())
                if sym:
                    found.add(sym)
                    spans.append(m.span(1))
            if spans:
                chars = list(t)
                for a, b in spans:
                    chars[a:b] = " " * (b - a)
                t = "".join(chars)
        if self.re_cs is not None:
            for m in self.re_cs.finditer(t):
                sym = self.cs.get(m.group(1))
                if sym:
                    found.add(sym)
        return found


def get_matcher(force: bool = False) -> StockMatcher:
    cache = singleton("matcher_cache", lambda: {"ts": 0.0, "m": None, "lock": threading.Lock()})
    with cache["lock"]:
        if not force and cache["m"] is not None and time.time() - cache["ts"] < 3600:
            return cache["m"]
    known = [(r.symbol, r.name) for r in universe_df().itertuples(index=False)] + \
            [(r.symbol, r.name) for r in penny_df().itertuples(index=False)]
    known_syms = {s for s, _ in known}
    try:
        discovery = [(r.symbol, r.name) for r in nse_equity_list().itertuples(index=False) if r.symbol not in known_syms]
    except Exception as exc:
        log.warning("NSE equity list unavailable: %s", exc)
        discovery = []
    m = StockMatcher(known, discovery)
    with cache["lock"]:
        cache.update(ts=time.time(), m=m)
    return m


def _vader_compound(text: str) -> float:
    def _make():
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

            return SentimentIntensityAnalyzer()
        except Exception:
            return False

    analyzer = singleton("vader", _make)
    if not analyzer:
        return 0.0
    try:
        return float(analyzer.polarity_scores(text)["compound"])
    except Exception:
        return 0.0


def _keyword_score(text: str) -> float:
    t = f" {text.lower()} "
    total = 0.0
    for terms in (POSITIVE_TERMS, NEGATIVE_TERMS):
        for term, w in terms.items():
            if re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", t):
                total += w
    return max(-3.0, min(3.0, total))


def fallback_score(headline: str, snippet: str) -> tuple[float, str]:
    score = round(max(-5.0, min(5.0, _vader_compound(headline) * 2.5 + _keyword_score(f"{headline}. {snippet}"))), 1)
    base = snippet if snippet and len(snippet) > 40 else headline
    first = re.split(r"(?<=[.!?])\s+", base.strip())
    return score, (first[0] if first else base)[:220]


_CLAUDE_SYSTEM = (
    "You rate Indian stock-market news for the specific listed companies it mentions. For each item give an "
    "integer score from -5 (very negative for the stock) to +5 (very positive); 0 means neutral or not material. "
    "Judge only from the headline and snippet provided. Also write a neutral one-line summary of at most 20 words. "
    "Never use the words buy, sell, recommendation, tip or call. Reply with a JSON array only, no other text."
)


def _parse_json_array(text: str) -> list:
    m = re.search(r"\[.*\]", text or "", re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def claude_scores(items: list[dict], api_key: str, model: str) -> dict[int, tuple[float, str]]:
    """Score items with the Claude API in batches of 15. Failures fall back to VADER for those items."""
    try:
        import anthropic
    except ImportError:
        log.warning("anthropic package not installed - using VADER (pip install anthropic)")
        return {}
    client = anthropic.Anthropic(api_key=api_key, max_retries=2, timeout=60.0)
    out: dict[int, tuple[float, str]] = {}
    for i in range(0, len(items), 15):
        chunk = items[i:i + 15]
        payload = [{"id": it["id"], "headline": it["headline"][:300], "snippet": it["snippet"][:300],
                    "stocks": it["symbols"][:5]} for it in chunk]
        prompt = ("Rate each item. Return a JSON array of objects with keys id (int), score (integer -5..5) and "
                  "summary (string).\n\nItems:\n" + json.dumps(payload, ensure_ascii=False))
        try:
            resp = client.messages.create(model=model, max_tokens=4000, system=_CLAUDE_SYSTEM,
                                          messages=[{"role": "user", "content": prompt}])
        except anthropic.AuthenticationError:
            log.warning("Claude API key was rejected - falling back to VADER")
            break
        except anthropic.PermissionDeniedError:
            log.warning("Claude API key lacks permission - falling back to VADER")
            break
        except anthropic.NotFoundError:
            log.warning("Claude model '%s' not found - falling back to VADER", model)
            break
        except anthropic.RateLimitError:
            log.warning("Claude API rate limited - remaining items use VADER")
            break
        except anthropic.APIStatusError as exc:
            log.warning("Claude API error %s - this batch uses VADER", exc.status_code)
            continue
        except anthropic.APIConnectionError:
            log.warning("Cannot reach the Claude API - falling back to VADER")
            break
        if resp.stop_reason == "refusal":
            continue
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        valid_ids = {it["id"] for it in chunk}
        for row in _parse_json_array(text):
            try:
                rid = int(row["id"])
                if rid in valid_ids:
                    out[rid] = (max(-5.0, min(5.0, float(row["score"]))), str(row.get("summary") or "")[:250])
            except (KeyError, TypeError, ValueError):
                continue
    return out


SENTIMENT_CHAINS = {"vader": ["vader"], "finbert": ["finbert", "vader"], "llm": ["llm", "finbert", "vader"]}


def _finbert_pipe(model_name: str):
    def _make():
        try:
            from transformers import pipeline  # optional: pip install transformers (torch is already installed)

            return pipeline("text-classification", model=model_name, top_k=None, truncation=True, max_length=128)
        except Exception as exc:
            log.warning("FinBERT unavailable (%s) - falling back", str(exc)[:160])
            return False

    return singleton(f"finbert:{model_name}", _make)


def finbert_scores(items: list[dict], model_name: str) -> dict[int, tuple[float, str]]:
    """Local FinBERT (free): score = (P(positive) - P(negative)) x 5, i.e. on the same -5..+5 scale as the others."""
    pipe = _finbert_pipe(model_name)
    if not pipe or not items:
        return {}
    texts = [f"{it['headline']}. {str(it.get('snippet') or '')[:200]}" for it in items]
    out: dict[int, tuple[float, str]] = {}
    try:
        results = pipe(texts, batch_size=16)
    except Exception as exc:
        log.warning("FinBERT scoring failed (%s) - falling back", str(exc)[:160])
        return {}
    for it, res in zip(items, results):
        probs = {str(d["label"]).lower(): float(d["score"]) for d in res}
        pos, neg = probs.get("positive", 0.0), probs.get("negative", 0.0)
        out[it["id"]] = (round(max(-5.0, min(5.0, (pos - neg) * 5)), 1), f"FinBERT: {pos:.0%} positive, {neg:.0%} negative")
    return out


def _cache_get(hashes: list[str], engine: str) -> dict[str, tuple[float, str]]:
    out: dict[str, tuple[float, str]] = {}
    if not hashes:
        return out
    with session_scope() as s:
        for j in range(0, len(hashes), 400):
            for r in s.scalars(select(SentimentCache).where(SentimentCache.engine == engine,
                                                            SentimentCache.link_hash.in_(hashes[j:j + 400]))).all():
                out[r.link_hash] = (float(r.score), r.reason or "")
    return out


def _cache_put(rows: list[tuple[str, str, float, str]]) -> None:
    if not rows:
        return
    with session_scope() as s:
        have = {(r.link_hash, r.engine) for r in s.scalars(select(SentimentCache).where(
            SentimentCache.link_hash.in_([r[0] for r in rows]))).all()}
        for h, eng, score, reason in rows:
            if (h, eng) not in have:
                s.add(SentimentCache(link_hash=h, engine=eng, score=float(score), reason=str(reason)[:300]))


def score_items(items: list[dict], engine: str, cfg: dict) -> tuple[dict[int, tuple[float, str, str]], list[str]]:
    """Score news items with the chosen engine, falling back llm -> finbert -> vader. Each (article, engine) pair is
    scored once: results are cached. Returns ({id: (score, reason, engine_used)}, notes)."""
    notes: list[str] = []
    results: dict[int, tuple[float, str, str]] = {}
    remaining = list(items)
    for eng in SENTIMENT_CHAINS.get(engine, ["vader"]):
        if not remaining:
            break
        cached = _cache_get([it["link_hash"] for it in remaining], eng)
        for it in remaining:
            if it["link_hash"] in cached:
                score, reason = cached[it["link_hash"]]
                results[it["id"]] = (score, reason, eng)
        todo = [it for it in remaining if it["id"] not in results]
        got: dict[int, tuple[float, str]] = {}
        if todo and eng == "llm":
            key = get_env("ANTHROPIC_API_KEY")
            if not key:
                notes.append("LLM sentiment skipped: no ANTHROPIC_API_KEY in .env")
            else:
                got = claude_scores(todo, key, get_env("ANTHROPIC_MODEL", DEFAULT_MODEL))
        elif todo and eng == "finbert":
            got = finbert_scores(todo, str(cfg.get("finbert_model") or "ProsusAI/finbert"))
            if not got:
                notes.append("FinBERT unavailable (pip install transformers) - used the next engine")
        elif todo:
            got = {it["id"]: fallback_score(it["headline"], it.get("snippet", "")) for it in todo}
        by_id = {it["id"]: it for it in todo}
        _cache_put([(by_id[i]["link_hash"], eng, sc, rs) for i, (sc, rs) in got.items() if i in by_id])
        for i, (sc, rs) in got.items():
            results[i] = (sc, rs, eng)
        remaining = [it for it in remaining if it["id"] not in results]
    return results, notes


def rescore_stored_news(engine: str, cfg: dict | None = None, limit: int = 400) -> tuple[int, list[str]]:
    """Re-score already stored articles that have a stock mention with another engine (cache first)."""
    cfg = cfg or cfg_all()
    with session_scope() as s:
        rows = s.execute(select(NewsArticle.id, NewsArticle.link_hash, NewsArticle.headline, NewsArticle.summary)
                         .where(NewsArticle.id.in_(select(NewsMention.article_id)), NewsArticle.method != engine)
                         .order_by(NewsArticle.published_at.desc()).limit(int(limit))).all()
    items = [{"id": r[0], "link_hash": r[1], "headline": r[2], "snippet": r[3] or "", "symbols": []} for r in rows]
    if not items:
        return 0, []
    res, notes = score_items(items, engine, cfg)
    with session_scope() as s:
        for aid, (score, reason, used) in res.items():
            a = s.get(NewsArticle, aid)
            if a:
                a.score, a.summary, a.method = float(score), (reason or a.summary or "")[:500], used
    return len(res), notes


def run_news_job(cfg: dict | None = None, progress=None) -> dict:
    cfg = cfg or cfg_all()
    feeds = cfg.get("news_feeds") or DEFAULT_FEEDS
    if isinstance(feeds, str):
        feeds = json.loads(feeds)
    failures: list[dict] = []
    items: list[dict] = []
    n = len(feeds)
    for i, f in enumerate(feeds):
        src, url = str(f.get("source") or "News"), str(f.get("url") or "")
        if progress:
            progress(i, n + 2, f"News: {src}")
        if not url:
            continue
        try:
            items.extend(fetch_feed(url, src))
        except Exception as exc:
            failures.append({"source": src, "reason": f"{url}: {exc}"[:300]})
    keep_cutoff = now_ist() - timedelta(days=int(cfg.get("news_keep_days", 60)))
    seen: set[str] = set()
    uniq: list[dict] = []
    for it in items:
        if it["published_at"] < keep_cutoff:
            continue
        h = hashlib.sha1(it["link"].encode("utf-8")).hexdigest()
        hk = "h:" + re.sub(r"\W+", "", it["headline"].lower())[:120]
        if h in seen or hk in seen:
            continue
        seen.update((h, hk))
        it["link_hash"] = h
        uniq.append(it)
    existing: set[str] = set()
    hashes = [u["link_hash"] for u in uniq]
    if hashes:
        with session_scope() as s:
            for j in range(0, len(hashes), 400):
                existing |= set(s.scalars(select(NewsArticle.link_hash)
                                          .where(NewsArticle.link_hash.in_(hashes[j:j + 400]))).all())
    new_items = [u for u in uniq if u["link_hash"] not in existing]
    if progress:
        progress(n, n + 2, f"News: matching {len(new_items)} new article(s) to stocks…")
    matcher = get_matcher() if new_items else None
    for idx, it in enumerate(new_items):
        it["id"] = idx
        it["symbols"] = sorted(matcher.match(f"{it['headline']} {it['snippet']}")) if matcher else []
    engine = str(cfg.get("sentiment_engine", "vader"))
    on_stocks = [it for it in new_items if it["symbols"]]  # articles that mention a tracked stock get the chosen engine
    if progress and on_stocks and engine != "vader":
        progress(n + 1, n + 2, f"News: {engine} sentiment for {len(on_stocks)} article(s)…")
    scored, sent_notes = score_items(on_stocks, engine, cfg) if on_stocks else ({}, [])
    rest = [it for it in new_items if it["id"] not in scored]  # no stock mentioned: cheap VADER is enough
    for i, (sc, rs, eng_) in (score_items(rest, "vader", cfg)[0].items() if rest else []):
        scored[i] = (sc, rs, eng_)
    for it in new_items:
        it["score"], it["summary"], it["method"] = scored[it["id"]]
    used = sorted({v[2] for v in scored.values()}) or ["vader"]
    method = " + ".join(u.upper() for u in used)
    saved = 0
    if new_items:
        with session_scope() as s:
            for it in new_items:
                art = NewsArticle(link_hash=it["link_hash"], link=it["link"], headline=it["headline"][:500],
                                  source=it["source"][:80], published_at=it["published_at"], score=float(it["score"]),
                                  summary=str(it["summary"])[:500], method=it["method"], fetched_at=now_ist())
                s.add(art)
                s.flush()
                for sym in it["symbols"]:
                    s.add(NewsMention(article_id=art.id, symbol=sym))
                saved += 1
    candidates: dict[str, str] = {}
    if matcher is not None:
        thr = float(cfg.get("penny_news_min", 3))
        for it in new_items:
            if it["score"] >= thr:
                for sym in it["symbols"]:
                    if sym in matcher.discovery:
                        candidates[sym] = matcher.names.get(sym, sym)
    with session_scope() as s:
        old_ids = select(NewsArticle.id).where(NewsArticle.published_at < keep_cutoff)
        s.execute(delete(NewsMention).where(NewsMention.article_id.in_(old_ids)))
        s.execute(delete(NewsArticle).where(NewsArticle.published_at < keep_cutoff))
    return {"fetched": len(items), "saved": saved, "failures": failures, "penny_candidates": candidates,
            "method": method, "notes": sent_notes}


def symbol_news_stats(lookback_days: int) -> dict[str, dict]:
    since = now_ist() - timedelta(days=int(lookback_days))
    df = read_df(select(NewsMention.symbol, NewsArticle.score, NewsArticle.headline, NewsArticle.published_at)
                 .join(NewsArticle, NewsArticle.id == NewsMention.article_id).where(NewsArticle.published_at >= since))
    out: dict[str, dict] = {}
    if df.empty:
        return out
    df["score"] = pd.to_numeric(df["score"], errors="coerce").fillna(0.0)
    for sym, g in df.groupby("symbol"):
        g = g.sort_values("published_at", ascending=False)
        top = g.loc[g["score"].idxmax()]
        out[sym] = {"avg": float(g["score"].mean()), "max": float(g["score"].max()), "min": float(g["score"].min()),
                    "count": int(len(g)), "top_headline": str(top["headline"]), "top_score": float(top["score"]),
                    "latest_headline": str(g.iloc[0]["headline"]), "latest_score": float(g.iloc[0]["score"])}
    return out


def news_for_symbol(symbol: str, limit: int = 30) -> pd.DataFrame:
    return read_df(select(NewsArticle.published_at, NewsArticle.source, NewsArticle.headline, NewsArticle.score,
                          NewsArticle.summary, NewsArticle.link, NewsArticle.method)
                   .join(NewsMention, NewsMention.article_id == NewsArticle.id).where(NewsMention.symbol == symbol)
                   .order_by(NewsArticle.published_at.desc()).limit(limit))


def latest_news_df(limit: int = 40, only_matched: bool = False) -> pd.DataFrame:
    arts = read_df(select(NewsArticle.id, NewsArticle.published_at, NewsArticle.source, NewsArticle.headline,
                          NewsArticle.score, NewsArticle.summary, NewsArticle.link)
                   .order_by(NewsArticle.published_at.desc()).limit(limit * 4 if only_matched else limit))
    if arts.empty:
        arts["symbols"] = []
        return arts
    ments = read_df(select(NewsMention.article_id, NewsMention.symbol)
                    .where(NewsMention.article_id.in_(arts["id"].tolist())))
    sym_map = (ments.groupby("article_id")["symbol"].apply(lambda s: ", ".join(sorted(s))).to_dict()
               if not ments.empty else {})
    arts["symbols"] = arts["id"].map(sym_map).fillna("")
    if only_matched:
        arts = arts[arts["symbols"] != ""]
    return arts.head(limit).reset_index(drop=True)


# =====================================================================================================
# 12. CORPORATE EVENTS: NSE (announcements, actions, board meetings), BSE, SEBI
# =====================================================================================================
NSE = "https://www.nseindia.com"
BSE_API = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
SEBI_RSS = "https://www.sebi.gov.in/sebirss.xml"
EVENT_RULES = [
    ("sebi_order", re.compile(r"\b(sebi|securities and exchange board)\b.{0,80}\b(order|penalt|adjudicat|settlement|"
                              r"show[- ]cause|debar|prohibit|interim)", re.I)),
    ("buyback", re.compile(r"\bbuy[\s-]?back\b", re.I)),
    ("bonus", re.compile(r"\bbonus\b", re.I)),
    ("split", re.compile(r"\b(stock split|share split|split of|sub[\s-]?division|face value split)\b", re.I)),
    ("rights", re.compile(r"\brights\s+(issue|entitlement|offer)\b|\brights\s+\d+\s*:\s*\d+", re.I)),
    ("dividend", re.compile(r"\bdividend\b", re.I)),
    ("results", re.compile(r"\b(financial results?|quarterly results?|audited results?|un-?audited|"
                           r"results? for the (quarter|period|year))\b", re.I)),
    ("agm", re.compile(r"\b(annual general meeting|agm|e-?agm)\b", re.I)),
    ("guidance", re.compile(r"\b(guidance|outlook|investor presentation|earnings call|analysts?\s*/?\s*institutional "
                            r"investor meet|analyst meet|investor meet)\b", re.I)),
]
EVENT_LABELS = {"dividend": "💰 Dividend", "buyback": "🔁 Buyback", "bonus": "🎁 Bonus", "split": "✂️ Split",
                "rights": "📜 Rights", "results": "📊 Results", "agm": "🏛️ AGM", "guidance": "🧭 Guidance",
                "sebi_order": "⚖️ SEBI order", "sebi_update": "📢 SEBI update"}
EVENT_KIND = {"dividend": "green", "buyback": "green", "bonus": "green", "split": "blue", "rights": "amber",
              "results": "blue", "agm": "gray", "guidance": "purple", "sebi_order": "red", "sebi_update": "gray"}
DATED_TYPES = {"results", "dividend", "agm", "bonus", "split", "buyback", "rights"}


def classify_event(text: str) -> str | None:
    for etype, rx in EVENT_RULES:
        if rx.search(text or ""):
            return etype
    return None


def _parse_any_date(v) -> date | None:
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("-", "NA", "N.A.", "None", "nan"):
        return None
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}", s):
            ts = pd.to_datetime(s[:19], errors="coerce")
        elif re.match(r"^\d{8}$", s):
            ts = pd.to_datetime(s, format="%Y%m%d", errors="coerce")
        else:
            ts = pd.to_datetime(s, dayfirst=True, errors="coerce")
    except Exception:
        return None
    return None if pd.isna(ts) else ts.date()


def _json_rows(data) -> list[dict]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        for key in ("data", "Table", "rows"):
            if isinstance(data.get(key), list):
                return [r for r in data[key] if isinstance(r, dict)]
    return []


def _nse_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9", "Connection": "keep-alive",
                      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})
    s.get(NSE, timeout=15)  # sets the cookies the JSON APIs need
    try:
        s.get(NSE + "/companies-listing/corporate-filings-announcements", timeout=15)
    except Exception:
        pass
    s.headers.update({"Accept": "application/json, text/plain, */*", "X-Requested-With": "XMLHttpRequest",
                      "Referer": NSE + "/companies-listing/corporate-filings-announcements"})
    return s


def _nse_json(s: requests.Session, path: str, params: dict):
    last = ""
    for attempt in range(3):
        try:
            r = s.get(NSE + path, params=params, timeout=25)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}"
            if r.status_code in (401, 403):
                s.get(NSE, timeout=15)
        except Exception as exc:
            last = str(exc)
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"NSE {path}: {last}")


def _ddmmyyyy(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def fetch_nse_announcements(s, frm: date, to: date) -> list[dict]:
    out = []
    for r in _json_rows(_nse_json(s, "/api/corporate-announcements",
                                  {"index": "equities", "from_date": _ddmmyyyy(frm), "to_date": _ddmmyyyy(to)})):
        title, text = str(r.get("desc") or "").strip(), str(r.get("attchmntText") or "").strip()
        etype = classify_event(f"{title} {text}")
        if etype:
            out.append({"symbol": str(r.get("symbol") or "").strip().upper() or None, "company": str(r.get("sm_name") or ""),
                        "event_type": etype, "title": title or text[:200], "details": re.sub(r"\s+", " ", text)[:1000],
                        "event_date": _parse_any_date(r.get("an_dt") or r.get("sort_date")), "source": "NSE",
                        "link": str(r.get("attchmntFile") or "")})
    return out


def fetch_nse_actions(s, frm: date, to: date) -> list[dict]:
    out = []
    for r in _json_rows(_nse_json(s, "/api/corporates-corporateActions",
                                  {"index": "equities", "from_date": _ddmmyyyy(frm), "to_date": _ddmmyyyy(to)})):
        subject = str(r.get("subject") or "").strip()
        etype = classify_event(subject)
        if etype:
            ex_date = r.get("exDate")
            out.append({"symbol": str(r.get("symbol") or "").strip().upper() or None, "company": str(r.get("comp") or ""),
                        "event_type": etype, "title": subject,
                        "details": f"Ex-date {ex_date or 'N/A'} · Record date {r.get('recDate') or 'N/A'}",
                        "event_date": _parse_any_date(ex_date), "source": "NSE",
                        "link": NSE + "/companies-listing/corporate-filings-actions"})
    return out


def fetch_nse_board_meetings(s, frm: date, to: date) -> list[dict]:
    out = []
    for r in _json_rows(_nse_json(s, "/api/corporate-board-meetings",
                                  {"index": "equities", "from_date": _ddmmyyyy(frm), "to_date": _ddmmyyyy(to)})):
        purpose, desc = str(r.get("bm_purpose") or "").strip(), str(r.get("bm_desc") or "").strip()
        etype = classify_event(f"{purpose} {desc}") or ("results" if "result" in purpose.lower() else None)
        if etype:
            out.append({"symbol": str(r.get("bm_symbol") or "").strip().upper() or None,
                        "company": str(r.get("sm_name") or ""), "event_type": etype,
                        "title": f"Board meeting: {purpose}"[:500], "details": desc[:1000],
                        "event_date": _parse_any_date(r.get("bm_date")), "source": "NSE",
                        "link": NSE + "/companies-listing/corporate-filings-board-meetings"})
    return out


def fetch_bse(frm: date, to: date, matcher, max_pages: int = 8) -> list[dict]:
    headers = {"User-Agent": UA, "Accept": "application/json, text/plain, */*", "Referer": "https://www.bseindia.com/",
               "Origin": "https://www.bseindia.com"}
    out: list[dict] = []
    page_size = 0
    for page in range(1, max_pages + 1):
        params = {"pageno": page, "strCat": "-1", "strPrevDate": frm.strftime("%Y%m%d"), "strScrip": "",
                  "strSearch": "P", "strToDate": to.strftime("%Y%m%d"), "strType": "C", "subcategory": "-1"}
        r = requests.get(BSE_API, params=params, headers=headers, timeout=25)
        r.raise_for_status()
        data = r.json()
        rows = _json_rows(data)
        if not rows:
            break
        page_size = page_size or len(rows)
        for x in rows:
            company = str(x.get("SLONGNAME") or "").strip()
            title = str(x.get("HEADLINE") or x.get("NEWSSUB") or "").strip()
            etype = classify_event(f"{x.get('CATEGORYNAME') or ''} {x.get('SUBCATNAME') or ''} {title}")
            if not etype:
                continue
            sym = None
            if matcher is not None and company:
                found = matcher.match(company)
                if len(found) == 1:
                    sym = next(iter(found))
            att = x.get("ATTACHMENTNAME")
            out.append({"symbol": sym, "company": company[:200], "event_type": etype, "title": title[:500],
                        "details": str(x.get("NEWSSUB") or "")[:1000],
                        "event_date": _parse_any_date(x.get("NEWS_DT") or x.get("DT_TM")), "source": "BSE",
                        "link": (f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}" if att
                                 else "https://www.bseindia.com/corporates/ann.html")})
        try:
            total = int(((data.get("Table1") or [{}])[0]).get("ROWCNT") or 0) if isinstance(data, dict) else 0
        except (TypeError, ValueError, IndexError):
            total = 0
        if total and page * page_size >= total:
            break
        time.sleep(0.4)
    return out


def _feed_date(e) -> date | None:
    for key in ("published_parsed", "updated_parsed"):
        t = e.get(key)
        if t:
            try:
                return datetime.fromtimestamp(timegm(t), tz=timezone.utc).astimezone(IST).date()
            except Exception:
                continue
    return None


def fetch_sebi(matcher) -> list[dict]:
    r = requests.get(SEBI_RSS, headers={"User-Agent": UA}, timeout=25)
    r.raise_for_status()
    feed = feedparser.parse(r.content)
    cutoff = today_ist() - timedelta(days=60)
    out: list[dict] = []
    for e in feed.entries[:150]:
        title = re.sub(r"\s+", " ", str(e.get("title") or "")).strip()
        if not title:
            continue
        d = _feed_date(e)
        if d and d < cutoff:
            continue
        is_order = bool(re.search(r"\border\b|adjudicat|settlement|penalt|debar|interim|show cause|confirmatory",
                                  title, re.I))
        syms = matcher.match(title) if (matcher is not None and is_order) else set()
        base = {"company": "", "title": title[:500], "details": "", "event_date": d, "source": "SEBI",
                "link": str(e.get("link") or SEBI_RSS)}
        if syms:
            for sym in syms:
                out.append({**base, "symbol": sym, "event_type": "sebi_order"})
        else:
            out.append({**base, "symbol": None, "event_type": "sebi_order" if is_order else "sebi_update"})
    return out


def _event_uid(e: dict) -> str:
    key = f"{e['source']}|{e.get('symbol') or ''}|{e['event_type']}|{str(e.get('title'))[:200]}|{e.get('event_date') or ''}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()


def _save_events(events: list[dict]) -> int:
    if not events:
        return 0
    by_uid = {_event_uid(e): e for e in events}
    keys = list(by_uid)
    saved = 0
    with session_scope() as s:
        existing: set[str] = set()
        for i in range(0, len(keys), 400):
            existing |= set(s.scalars(select(CorporateEvent.uid).where(CorporateEvent.uid.in_(keys[i:i + 400]))).all())
        for uid, e in by_uid.items():
            if uid in existing:
                continue
            s.add(CorporateEvent(uid=uid, symbol=e.get("symbol"), company=str(e.get("company") or "")[:200],
                                 event_type=e["event_type"], title=str(e.get("title") or "")[:500],
                                 details=str(e.get("details") or "")[:1000], event_date=e.get("event_date"),
                                 source=e["source"], link=str(e.get("link") or "")[:1000], fetched_at=now_ist()))
            saved += 1
    return saved


def run_events_job(progress=None) -> dict:
    known = set(universe_symbols()) | set(penny_symbols())
    today = today_ist()
    collected: list[dict] = []
    failures: list[dict] = []
    try:
        if progress:
            progress(0, 5, "Events: connecting to nseindia.com…")
        sess = _nse_session()
        jobs_ = [("NSE announcements", fetch_nse_announcements, today - timedelta(days=3), today),
                 ("NSE corporate actions", fetch_nse_actions, today - timedelta(days=7), today + timedelta(days=60)),
                 ("NSE board meetings", fetch_nse_board_meetings, today - timedelta(days=3), today + timedelta(days=45))]
        for i, (label, fn, frm, to) in enumerate(jobs_, start=1):
            if progress:
                progress(i, 5, f"Events: {label}…")
            try:
                collected.extend(fn(sess, frm, to))
            except Exception as exc:
                failures.append({"source": label, "reason": str(exc)[:300]})
    except Exception as exc:
        failures.append({"source": "NSE", "reason": f"Could not open nseindia.com: {exc}"[:300]})
    try:
        matcher = get_matcher()
    except Exception as exc:
        log.warning("Stock matcher unavailable for BSE/SEBI mapping: %s", exc)
        matcher = None
    if progress:
        progress(4, 5, "Events: BSE announcements…")
    try:
        collected.extend(fetch_bse(today - timedelta(days=2), today, matcher))
    except Exception as exc:
        failures.append({"source": "BSE", "reason": str(exc)[:300]})
    if progress:
        progress(5, 5, "Events: SEBI orders & press releases…")
    try:
        collected.extend(fetch_sebi(matcher))
    except Exception as exc:
        failures.append({"source": "SEBI", "reason": str(exc)[:300]})
    keep = [e for e in collected if e.get("symbol") in known or (e["source"] == "SEBI" and not e.get("symbol"))]
    saved = _save_events(keep)
    with session_scope() as s:
        s.execute(delete(CorporateEvent).where(CorporateEvent.fetched_at < now_ist() - timedelta(days=180)))
    return {"saved": saved, "failures": failures, "collected": len(collected)}


def event_badges(days_back: int = 21, days_forward: int = 45) -> dict[str, list[tuple[str, str]]]:
    today = today_ist()
    df = read_df(select(CorporateEvent.symbol, CorporateEvent.event_type, CorporateEvent.event_date)
                 .where(CorporateEvent.symbol.is_not(None),
                        or_(and_(CorporateEvent.event_date >= today - timedelta(days=days_back),
                                 CorporateEvent.event_date <= today + timedelta(days=days_forward)),
                            and_(CorporateEvent.event_date.is_(None),
                                 CorporateEvent.fetched_at >= now_ist() - timedelta(days=days_back)))))
    out: dict[str, list[tuple[str, str]]] = {}
    if df.empty:
        return out
    df["event_date"] = pd.to_datetime(df["event_date"], errors="coerce")
    for sym, g in df.groupby("symbol"):
        seen: set[str] = set()
        badges: list[tuple[str, str]] = []
        for r in g.sort_values("event_date", ascending=False, na_position="last").itertuples(index=False):
            if r.event_type in seen:
                continue
            seen.add(r.event_type)
            label = EVENT_LABELS.get(r.event_type, r.event_type)
            if r.event_type in DATED_TYPES and pd.notna(r.event_date):
                label += f" {r.event_date:%d %b}"
            badges.append((label, EVENT_KIND.get(r.event_type, "gray")))
        out[sym] = badges
    return out


def events_for_symbol(symbol: str, limit: int = 50) -> pd.DataFrame:
    df = read_df(select(CorporateEvent.event_date, CorporateEvent.event_type, CorporateEvent.title,
                        CorporateEvent.details, CorporateEvent.source, CorporateEvent.link, CorporateEvent.fetched_at)
                 .where(CorporateEvent.symbol == symbol)
                 .order_by(CorporateEvent.event_date.desc(), CorporateEvent.fetched_at.desc()).limit(limit))
    if not df.empty:
        df["event_type"] = df["event_type"].map(lambda t: EVENT_LABELS.get(t, t))
    return df


def upcoming_events(days: int = 14) -> pd.DataFrame:
    today = today_ist()
    df = read_df(select(CorporateEvent.event_date, CorporateEvent.symbol, CorporateEvent.event_type, CorporateEvent.title)
                 .where(CorporateEvent.symbol.is_not(None), CorporateEvent.event_date >= today,
                        CorporateEvent.event_date <= today + timedelta(days=days)).order_by(CorporateEvent.event_date))
    if not df.empty:
        df = df.drop_duplicates(["symbol", "event_type", "event_date"])
        df["event_type"] = df["event_type"].map(lambda t: EVENT_LABELS.get(t, t))
    return df


def regulatory_updates(limit: int = 10) -> pd.DataFrame:
    return read_df(select(CorporateEvent.event_date, CorporateEvent.title, CorporateEvent.link)
                   .where(CorporateEvent.source == "SEBI").order_by(CorporateEvent.fetched_at.desc()).limit(limit))


# =====================================================================================================
# 13. SCORES (technical 50 / fundamental 30 / news 20) & EDUCATIONAL SIGNAL RULES
# =====================================================================================================
TYPES = ("SHORT", "LONG", "PENNY")
TYPE_LABELS = {"SHORT": "Short-term", "LONG": "Long-term", "PENNY": "Penny"}


TECH_BASE_WEIGHTS = {"above30": 10.0, "above50": 10.0, "above200": 15.0, "car": 20.0, "rsi": 15.0, "volume": 15.0,
                     "near_high": 15.0}  # sums to 100 = the original technical score


def tech_components(ind: dict, cfg: dict) -> dict[str, float]:
    """The seven parts of the technical score, each scaled 0..1 (explainable; also the features of the weight model)."""
    need = max(int(cfg["car_rising_days"]), 1)
    comp = {"above30": 1.0 if ind.get("above30") else 0.0, "above50": 1.0 if ind.get("above50") else 0.0,
            "above200": 1.0 if ind.get("above200") else 0.0,
            "car": 1.0 if ind.get("car_positive") else 0.5 * min(int(ind.get("car_rising_days") or 0) / need, 1.0)}
    r = _num(ind.get("rsi14"))
    comp["rsi"] = (0.0 if r is None else 1.0 if 50 <= r <= 70 else 8 / 15 if (40 <= r < 50 or 70 < r <= 80)
                   else 3 / 15 if r > 80 else 0.0)
    vr = _num(ind.get("vol_ratio"))
    comp["volume"] = 0.0 if vr is None else min(max(vr, 0.0) / 2.0, 1.0)
    pfh = _num(ind.get("pct_from_high"))
    comp["near_high"] = 0.0 if pfh is None else max(0.0, 1 - abs(pfh) / 30.0)
    return comp


def tech_weights(cfg: dict) -> dict[str, float]:
    """Original weights, or the backtest-fitted ones when score_weights_mode = learned (validated, rescaled to 100)."""
    if str(cfg.get("score_weights_mode", "fixed")) == "learned":
        lw = cfg.get("learned_tech_weights") or {}
        try:
            w = {k: max(float(lw[k]), 0.0) for k in TECH_BASE_WEIGHTS}
            total = sum(w.values())
            if total > 0:
                return {k: v * 100.0 / total for k, v in w.items()}
        except (KeyError, TypeError, ValueError):
            pass
    return dict(TECH_BASE_WEIGHTS)


def tech_score(ind: dict, cfg: dict) -> float:
    w = tech_weights(cfg)
    comp = tech_components(ind, cfg)
    return round(min(sum(w[k] * comp[k] for k in w), 100.0), 1)


def fund_score(f: dict | None, sector_median: float | None) -> float:
    """Missing data gets neutral half credit for that component (the value itself is never guessed)."""
    f = f or {}
    pts = 0.0
    roe, de, rg, eg, pe = (_num(f.get(k)) for k in ("roe", "de", "revenue_growth", "earnings_growth", "pe"))
    pts += 12.5 if roe is None else (25 if roe >= 20 else 18 if roe >= 15 else 10 if roe >= 10 else 4 if roe > 0 else 0)
    pts += 10 if de is None else (20 if de < 0.3 else 15 if de < 0.6 else 10 if de < 1 else 4 if de < 2 else 0)
    pts += 10 if rg is None else (20 if rg >= 20 else 15 if rg >= 10 else 8 if rg > 0 else 0)
    pts += 7.5 if eg is None else (15 if eg >= 20 else 11 if eg >= 10 else 6 if eg > 0 else 0)
    if pe is None or not sector_median:
        pts += 10
    elif pe > 0:
        ratio = pe / float(sector_median)
        pts += 20 if ratio <= 0.7 else 14 if ratio < 1 else 6 if ratio < 1.3 else 0
    return round(min(pts, 100.0), 1)


def news_to_score(stats: dict | None) -> float:
    avg = _num((stats or {}).get("avg"))
    return 50.0 if avg is None else round(min(max((avg + 5) * 10, 0.0), 100.0), 1)


def total_score(tech: float, fund: float, news: float, cfg: dict) -> float:
    wt, wf, wn = (max(float(cfg[k]), 0.0) for k in ("weight_tech", "weight_fund", "weight_news"))
    return round((wt * tech + wf * fund + wn * news) / ((wt + wf + wn) or 1.0), 1)


def build_signals(as_of: date, snaps: dict[str, dict], funds: dict[str, dict], sector_med: dict,
                  news_recent: dict[str, dict], cfg: dict) -> list[dict]:
    out: list[dict] = []
    for sym, ind in snaps.items():
        if ind.get("as_of") != as_of or not _ok(ind.get("close")):
            continue  # stale data (suspended / not traded today): no signal
        if (cfg.get("glitch_exclude_signals", True) and _num(ind.get("max_move_pct")) is not None
                and ind["max_move_pct"] > float(cfg["glitch_move_pct"])):
            continue  # a >35% one-day jump in the last year = likely unadjusted split / demerger: indicators unreliable
        f = funds.get(sym) or {}
        close = float(ind["close"])
        total = float(ind.get("total_score") or 0)
        is_universe = ind.get("bucket", "universe") == "universe"
        base = dict(signal_date=as_of, symbol=sym, name=(ind.get("name") or sym)[:200],
                    sector=(ind.get("sector") or f.get("sector") or "")[:100], entry=round(close, 2),
                    score=ind.get("total_score"), tech_score=ind.get("tech_score"), fund_score=ind.get("fund_score"),
                    news_score=ind.get("news_score"))
        # SHORT-TERM: Positive Breakout
        if is_universe and ind.get("breakout") and total >= float(cfg["st_min_score"]) and _ok(ind.get("sma50")):
            sl, sl_method = short_term_stop(close, _num(ind.get("sma50")), _num(ind.get("atr14")), cfg)
            if sl < close:
                risk = close - sl
                stop_txt = (f"ATR stop ({float(cfg['atr_multiplier']):g}x ATR, risk {float(cfg['sl_min_risk_pct']):g}-"
                            f"{float(cfg['sl_max_risk_pct']):g}%)" if sl_method == "atr"
                            else f"SMA {cfg['sma_mid']} / {float(cfg['st_sl_pct']):g}% stop")
                out.append({**base, "signal_type": "SHORT", "sl": round(sl, 2), "risk_pct": round(risk / close * 100, 2),
                            "target1": round(close + float(cfg["st_rr"]) * risk, 2), "target2": None,
                            "sl_method": sl_method,
                            "reason": (f"Positive Breakout: close above SMA {cfg['sma_short']}/{cfg['sma_mid']}/"
                                       f"{cfg['sma_long']} and CAR rising {ind.get('car_rising_days', 0)} days · "
                                       f"{stop_txt}")})
        # LONG-TERM: quality + value above SMA 200
        roe, de, rg, pe = (_num(f.get(k)) for k in ("roe", "de", "revenue_growth", "pe"))
        eg = _num(f.get("earnings_growth"))
        cagr, pgrowth = _num(f.get("revenue_cagr_3y")), _num(f.get("profit_growth"))
        med = sector_med.get(f.get("sector")) or sector_med.get("__all__")
        growth_ok, growth_txt = False, ""
        if cfg.get("lt_use_cagr", True):
            if cagr is not None and pgrowth is not None:  # preferred: 3-year revenue CAGR + latest-year profit growth
                growth_ok = cagr >= float(cfg["lt_rev_cagr_min"]) and pgrowth > float(cfg["lt_profit_growth_min"])
                growth_txt = f"3-yr revenue CAGR {cagr:.1f}%, profit growth {pgrowth:.1f}%"
            elif rg is not None:  # graceful fallback, said clearly in the signal text
                growth_ok = (rg > float(cfg["lt_rev_growth_min"])
                             and (eg is None or eg > float(cfg["lt_profit_growth_min"])))
                growth_txt = (f"3-yr data unavailable - used latest revenue growth {rg:.1f}%"
                              + (f", earnings growth {eg:.1f}%" if eg is not None else ""))
        elif rg is not None:  # original rule
            growth_ok, growth_txt = rg > float(cfg["lt_rev_growth_min"]), f"revenue growth {rg:.1f}%"
        if (is_universe and ind.get("above200") and _ok(ind.get("sma200")) and None not in (roe, de, pe) and med
                and growth_ok and roe > float(cfg["lt_roe_min"]) and de < float(cfg["lt_de_max"])
                and 0 < pe < float(med) and total >= float(cfg["lt_min_score"])):
            sl = max(close * (1 - float(cfg["lt_sl_pct"]) / 100),
                     float(ind["sma200"]) * (1 - float(cfg["lt_sl_below_sma200_pct"]) / 100))
            if sl < close:
                out.append({**base, "signal_type": "LONG", "sl": round(sl, 2),
                            "risk_pct": round((close - sl) / close * 100, 2),
                            "target1": round(close * (1 + float(cfg["lt_t1_pct"]) / 100), 2),
                            "target2": round(close * (1 + float(cfg["lt_t2_pct"]) / 100), 2), "sl_method": "fixed",
                            "reason": (f"Above SMA {cfg['sma_long']}; ROE {roe:.1f}%, D/E {de:.2f}, {growth_txt}, "
                                       f"P/E {pe:.1f} < sector median {float(med):.1f}")})
        # PENNY: price < Rs 50 or m-cap < Rs 500 cr, strong news AND volume spike
        mcap = _num(f.get("market_cap"))
        mcap_cr = mcap / 1e7 if mcap is not None else None
        is_penny = close < float(cfg["penny_price_max"]) or (mcap_cr is not None and mcap_cr < float(cfg["penny_mcap_max_cr"]))
        nr = news_recent.get(sym)
        vr = _num(ind.get("vol_ratio"))
        if (cfg.get("penny_enabled", True) and is_penny and nr and _ok(nr.get("max"))
                and float(nr["max"]) >= float(cfg["penny_news_min"])
                and vr is not None and vr > float(cfg["penny_vol_mult"])):
            out.append({**base, "signal_type": "PENNY", "sl": round(close * (1 - float(cfg["penny_sl_pct"]) / 100), 2),
                        "risk_pct": round(float(cfg["penny_sl_pct"]), 2), "sl_method": "fixed",
                        "target1": round(close * (1 + float(cfg["penny_target_pct"]) / 100), 2), "target2": None,
                        "reason": (f"News {float(nr['top_score']):+.0f}: {str(nr.get('top_headline', ''))[:140]} · "
                                   f"Volume {vr:.1f}x 20-day average")})
    return out


def cooloff_until(closed: date, n: int) -> date:
    """First trading day on which a new signal is allowed after one closed on `closed` (n trading days later)."""
    d = closed
    for _ in range(max(int(n), 0)):
        d = next_trading_day(d)
    return d


def save_signals(sigs: list[dict], cfg: dict) -> dict[str, int]:
    """Save new signals. A stock that already has an Open signal of the same type, or that closed one (target / SL)
    less than `cooloff_days` trading days ago, is not duplicated: it is recorded in signals_suppressed instead."""
    counts = {t: 0 for t in TYPES}
    counts["suppressed"] = 0
    if not sigs:
        return counts
    as_of = sigs[0]["signal_date"]
    cool = int(cfg.get("cooloff_days", 5) or 0)
    with session_scope() as s:
        active: dict[tuple[str, str], date] = {}
        cooling: dict[tuple[str, str], date] = {}
        if cfg.get("dedupe_open_signals", True):
            for sym, typ, since in s.execute(
                    select(Signal.symbol, Signal.signal_type, func.min(Signal.signal_date))
                    .where(Signal.status == "Open", Signal.is_hidden.is_(False), Signal.signal_date < as_of)
                    .group_by(Signal.symbol, Signal.signal_type)).all():
                active[(sym, typ)] = since
        if cool > 0:
            for sym, typ, closed in s.execute(
                    select(Signal.symbol, Signal.signal_type, func.max(Signal.closed_date))
                    .where(Signal.status.in_(("Target Achieved", "SL Hit")), Signal.closed_date.is_not(None),
                           Signal.is_hidden.is_(False)).group_by(Signal.symbol, Signal.signal_type)).all():
                until = cooloff_until(closed, cool)
                if as_of < until:
                    cooling[(sym, typ)] = until
        s.execute(delete(SuppressedSignal).where(SuppressedSignal.signal_date == as_of))  # idempotent re-runs
        for sig in sigs:
            key = (sig["symbol"], sig["signal_type"])
            existing = s.scalars(select(Signal).where(Signal.signal_date == sig["signal_date"],
                                                      Signal.symbol == sig["symbol"],
                                                      Signal.signal_type == sig["signal_type"])).first()
            if existing:
                if existing.status == "Open" and not existing.days_tracked:
                    for k in ("entry", "sl", "risk_pct", "target1", "target2", "score", "tech_score", "fund_score",
                              "news_score", "reason", "sl_method"):
                        setattr(existing, k, sig.get(k))
                continue
            if key in active or key in cooling:
                s.add(SuppressedSignal(signal_date=as_of, symbol=sig["symbol"], signal_type=sig["signal_type"],
                                       reason="active" if key in active else "cooloff",
                                       active_since=active.get(key), until=cooling.get(key)))
                counts["suppressed"] += 1
                continue
            s.add(Signal(**sig, status="Open", created_at=now_ist()))
            counts[sig["signal_type"]] += 1
    return counts


def penny_diagnostics(days: int = 30, cfg: dict | None = None) -> dict:
    """Why does the penny category give no signals? Replays the three penny conditions on the last `days` trading
    days of stored data: (1) price/market-cap rule, (2) news score, (3) volume spike. Changes nothing."""
    cfg = cfg or cfg_all()
    today = today_ist()
    syms = list(dict.fromkeys(universe_symbols() + penny_symbols()))
    start = today - timedelta(days=int(days * 1.6) + 40)  # enough history for the 20-day volume average
    px = read_df(select(Price.symbol, Price.date, Price.close, Price.volume).where(Price.date >= start,
                                                                                    Price.symbol.in_(syms)))
    if px.empty:
        return {"summary": pd.DataFrame(), "scenarios": pd.DataFrame(), "notes": ["No price data yet."]}
    px["date"] = pd.to_datetime(px["date"])
    fmap = fundamentals_map()
    nws = read_df(select(NewsMention.symbol, NewsArticle.score, NewsArticle.published_at)
                  .join(NewsArticle, NewsArticle.id == NewsMention.article_id))
    news_first = pd.to_datetime(nws["published_at"]).min().normalize() if not nws.empty else None
    if not nws.empty:
        nws["day"] = pd.to_datetime(nws["published_at"]).dt.normalize()
    news_days = int(cfg["penny_news_days"])
    rows = []
    for sym, g in px.groupby("symbol"):
        g = g.sort_values("date").reset_index(drop=True)
        vol_avg = g["volume"].shift(1).rolling(20, min_periods=20).mean()
        g["vol_ratio"] = g["volume"] / vol_avg.replace(0, np.nan)
        mc = _num((fmap.get(sym) or {}).get("market_cap"))
        mcap_ok = mc is not None and mc / 1e7 < float(cfg["penny_mcap_max_cr"])
        sn = nws[nws["symbol"] == sym] if not nws.empty else nws
        recent = g.tail(int(days))
        for r in recent.itertuples(index=False):
            lo = r.date - pd.Timedelta(days=news_days)
            news_max = (pd.to_numeric(sn.loc[(sn["day"] > lo) & (sn["day"] <= r.date), "score"]).max()
                        if len(sn) else np.nan)
            rows.append({"symbol": sym, "date": r.date, "penny": bool(r.close < float(cfg["penny_price_max"]) or mcap_ok),
                         "news_max": news_max, "vol_ratio": r.vol_ratio,
                         "news_data": news_first is not None and r.date >= news_first})
    d = pd.DataFrame(rows)
    d["news_ok"] = d["news_max"] >= float(cfg["penny_news_min"])
    d["vol_ok"] = d["vol_ratio"] > float(cfg["penny_vol_mult"])
    total = len(d)
    penny = d[d["penny"]]
    with_news_data = penny[penny["news_data"]]

    def count(frame: pd.DataFrame) -> tuple[int, int]:
        return int(len(frame)), int(frame["symbol"].nunique())

    steps = [("All stock-days checked (universe + penny list)", d),
             ("1) Pass the penny rule (price / market cap)", penny),
             ("   ...and have any news data for that day", with_news_data),
             ("2) ...and news score >= minimum", with_news_data[with_news_data["news_ok"]]),
             ("3) ...and volume spike (all three = a signal)", with_news_data[with_news_data["news_ok"] & with_news_data["vol_ok"]])]
    summary = pd.DataFrame([{"Step": name, "Stock-days": count(fr)[0], "Different stocks": count(fr)[1]} for name, fr in steps])
    fails = pd.DataFrame([
        {"Failed condition": "Penny rule only (price >= limit and market cap >= limit)",
         "Stock-days": int((~d["penny"]).sum())},
        {"Failed condition": "News score below minimum (among penny stock-days with news data)",
         "Stock-days": int((~with_news_data["news_ok"]).sum())},
        {"Failed condition": "No news at all in the look-back (among penny stock-days with news data)",
         "Stock-days": int(with_news_data["news_max"].isna().sum())},
        {"Failed condition": "Volume not above the multiple (among penny stock-days)",
         "Stock-days": int((~penny["vol_ok"]).sum())},
        {"Failed condition": "Penny stock-days where volume passed but news did not",
         "Stock-days": int((with_news_data["vol_ok"] & ~with_news_data["news_ok"]).sum())},
        {"Failed condition": "Penny stock-days where news passed but volume did not",
         "Stock-days": int((with_news_data["news_ok"] & ~with_news_data["vol_ok"]).sum())}])
    scen = []
    for nmin, vmult in [(float(cfg["penny_news_min"]), float(cfg["penny_vol_mult"])), (2, float(cfg["penny_vol_mult"])),
                        (2, 1.5), (1, 1.5), (1, 1.2), (0.5, 1.5)]:
        hit = with_news_data[(with_news_data["news_max"] >= nmin) & (with_news_data["vol_ratio"] > vmult)]
        scen.append({"News score >=": nmin, "Volume > x avg": vmult, "Signals (stock-days)": int(len(hit)),
                     "Different stocks": int(hit["symbol"].nunique()),
                     "Examples": ", ".join(sorted(hit["symbol"].unique())[:6])})
    notes = [f"Window: last {days} trading days; {d['symbol'].nunique()} stocks. News history in the database only starts "
             f"{news_first:%d %b %Y}, so only stock-days from then on can pass the news test."
             if news_first is not None else "No news is stored yet.",
             "Market cap uses today's value for every day (history is not available)."]
    return {"summary": summary, "fails": fails, "scenarios": pd.DataFrame(scen), "notes": notes,
            "penny_stocks_now": int(penny["symbol"].nunique())}


def suppressed_df(signal_date: date | None = None) -> pd.DataFrame:
    q = select(SuppressedSignal.signal_date, SuppressedSignal.symbol, SuppressedSignal.signal_type,
               SuppressedSignal.reason, SuppressedSignal.active_since, SuppressedSignal.until)
    if signal_date is not None:
        q = q.where(SuppressedSignal.signal_date == signal_date)
    return read_df(q.order_by(SuppressedSignal.signal_date.desc(), SuppressedSignal.symbol))


def signals_df(include_hidden: bool = False) -> pd.DataFrame:
    q = select(Signal)
    if not include_hidden:
        q = q.where(Signal.is_hidden.is_(False))
    return read_df(q.order_by(Signal.signal_date.desc(), Signal.score.desc()))


# =====================================================================================================
# 13b. PLAIN-ENGLISH SIGNAL SUMMARIES (Claude when a key exists, otherwise a template) - educational wording only
# =====================================================================================================
_ADVICE_WORDS = re.compile(r"\b(you should|buy this|sell this|must buy|must sell|recommend\w*|tips?|calls?)\b", re.I)
_SUMMARY_SYSTEM = (
    "You write short educational notes about NSE stock screener signals for retail learners. Use ONLY the facts given - "
    "never invent numbers, news or events. For each item write 2-3 plain-English sentences: (1) why the stock qualified "
    "technically, (2) one point about fundamentals if given, and the tone of recent news, (3) the main risk. The text is "
    "educational. Never tell the reader to buy, sell or hold, and never use the words recommendation, tip or call. "
    "Reply with a JSON array only: [{\"id\": <int>, \"text\": <string>}]."
)


def main_risks(f: dict) -> list[str]:
    """The most relevant risks for one stock, most important first (rule-based, from the fact sheet)."""
    risks: list[str] = []
    if f.get("results_date"):
        risks.append(f"results are due on {fdate(f['results_date'])}, and prices can move sharply around results")
    if _num(f.get("rsi14")) is not None and f["rsi14"] > 70:
        risks.append(f"RSI is {f['rsi14']:.0f} (above 70), so the move may be stretched")
    if _num(f.get("pct_from_sma200")) is not None and f["pct_from_sma200"] > 30:
        risks.append(f"price is {f['pct_from_sma200']:.0f}% above its 200-day average, so a pullback toward it is possible")
    if _num(f.get("short_risk_pct")) is not None and f["short_risk_pct"] < 3:
        risks.append(f"the stop-loss is only {f['short_risk_pct']:.1f}% away, so ordinary daily moves could trigger it")
    if _num(f.get("vol_ratio")) is not None and f["vol_ratio"] < 0.8:
        risks.append("volume is below its 20-day average, so fewer buyers are behind the move")
    if _num(f.get("news_avg")) is not None and f["news_avg"] <= -1:
        risks.append("recent news tone is negative")
    if _num(f.get("de")) is not None and f["de"] > 1.5:
        risks.append(f"debt/equity of {f['de']:.1f} is high")
    if _num(f.get("pe")) is not None and _num(f.get("pe_median")) and f["pe"] > 1.2 * f["pe_median"]:
        risks.append(f"P/E {f['pe']:.0f} is well above the sector median {f['pe_median']:.0f}")
    if _num(f.get("pct_from_high")) is not None and f["pct_from_high"] < -25:
        risks.append(f"the stock is still {abs(f['pct_from_high']):.0f}% below its 52-week high")
    return risks or ["any signal can fail, and the stop-loss only limits the loss if the trend reverses"]


def template_summary(f: dict) -> str:
    """Deterministic 2-3 sentence note built only from the fact sheet."""
    views = []
    if "SHORT" in f["types"]:
        views.append("short-term Positive Breakout")
    if "LONG" in f["types"]:
        views.append("long-term quality filter")
    if "PENNY" in f["types"]:
        views.append("penny news + volume filter")
    tech = [f"{f['symbol']} passed the {' and '.join(views)}"]
    if _num(f.get("pct_from_sma200")) is not None:
        tech.append(f"closing {f['pct_from_sma200']:+.1f}% versus its 200-day average")
    if f.get("car_rising_days"):
        tech.append(f"with the CAR trend line rising for {f['car_rising_days']} days")
    if _num(f.get("vol_ratio")) is not None:
        tech.append(f"on volume {f['vol_ratio']:.1f}x its 20-day average")
    line1 = ", ".join(tech) + "."
    fund = []
    if _num(f.get("roe")) is not None:
        fund.append(f"ROE {f['roe']:.0f}%")
    if _num(f.get("de")) is not None:
        fund.append(f"debt/equity {f['de']:.2f}")
    if _num(f.get("revenue_cagr_3y")) is not None:
        fund.append(f"3-year revenue growth {f['revenue_cagr_3y']:.0f}% a year")
    elif _num(f.get("revenue_growth")) is not None:
        fund.append(f"latest revenue growth {f['revenue_growth']:.0f}%")
    if _num(f.get("pe")) is not None:
        fund.append(f"P/E {f['pe']:.0f}" + (f" versus sector {f['pe_median']:.0f}" if _num(f.get("pe_median")) else ""))
    nav = _num(f.get("news_avg"))
    tone = ("no recent news matched" if nav is None else
            f"recent news tone is {'positive' if nav >= 1 else 'negative' if nav <= -1 else 'neutral'} "
            f"({f.get('news_count', 0)} item{'s' if f.get('news_count', 0) != 1 else ''})")
    line2 = ("Fundamentals: " + ", ".join(fund) + "; " if fund else "") + tone + "."
    line3 = "Main risk: " + main_risks(f)[0] + "."
    return f"{line1} {line2} {line3}"[:700]


def _summary_facts(sym: str, rows: list[dict], snap: dict, fund: dict, nstats: dict | None, med: dict, results_date) -> dict:
    sect_med = med.get(fund.get("sector")) or med.get("__all__")
    short = next((r for r in rows if r["signal_type"] == "SHORT"), None)
    return {"symbol": sym, "name": snap.get("name") or sym, "types": [r["signal_type"] for r in rows],
            "pct_from_sma200": _num(snap.get("pct_from_sma200")), "car_rising_days": int(_num(snap.get("car_rising_days")) or 0),
            "rsi14": _num(snap.get("rsi14")), "vol_ratio": _num(snap.get("vol_ratio")), "pct_from_high": _num(snap.get("pct_from_high")),
            "roe": _num(fund.get("roe")), "de": _num(fund.get("de")), "pe": _num(fund.get("pe")), "pe_median": _num(sect_med),
            "revenue_cagr_3y": _num(fund.get("revenue_cagr_3y")), "revenue_growth": _num(fund.get("revenue_growth")),
            "profit_growth": _num(fund.get("profit_growth")), "news_avg": _num((nstats or {}).get("avg")),
            "news_count": int((nstats or {}).get("count") or 0), "latest_headline": (nstats or {}).get("latest_headline"),
            "short_risk_pct": _num(short.get("risk_pct")) if short else None, "results_date": results_date}


def llm_summaries(facts: dict[int, dict], key: str, model: str) -> dict[int, str]:
    """Ask Claude to phrase the fact sheets (batches of 10). Anything missing or advice-like is left to the template."""
    try:
        import anthropic
    except ImportError:
        return {}
    client = anthropic.Anthropic(api_key=key, max_retries=2, timeout=90.0)
    out: dict[int, str] = {}
    ids = list(facts)
    for i in range(0, len(ids), 10):
        chunk = {k: {kk: (str(vv) if isinstance(vv, date) else vv) for kk, vv in facts[k].items() if vv not in (None, [], "")}
                 for k in ids[i:i + 10]}
        try:
            resp = client.messages.create(model=model, max_tokens=3000, system=_SUMMARY_SYSTEM, messages=[{
                "role": "user", "content": "Facts per item (JSON):\n" + json.dumps(
                    [{"id": k, **v} for k, v in chunk.items()], ensure_ascii=False, default=str)}])
        except anthropic.APIError as exc:
            log.warning("Claude summary batch failed (%s) - template used for these", type(exc).__name__)
            continue
        if resp.stop_reason == "refusal":
            continue
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        for row in _parse_json_array(text):
            try:
                rid, body = int(row["id"]), re.sub(r"\s+", " ", str(row["text"])).strip()
            except (KeyError, TypeError, ValueError):
                continue
            if rid in chunk and 30 <= len(body) <= 700 and not _ADVICE_WORDS.search(body):
                out[rid] = body
    return out


def generate_signal_summaries(cfg: dict | None = None, days: int = 14, limit: int = 120) -> tuple[int, str]:
    """Write the plain-English note for every recent signal that has none. One note per stock per day."""
    cfg = cfg or cfg_all()
    key = get_env("ANTHROPIC_API_KEY")
    mode = str(cfg.get("ai_summary_mode", "auto"))
    use_llm = mode == "llm" or (mode == "auto" and bool(key))
    note = ""
    if use_llm and not key:
        use_llm, note = False, "no ANTHROPIC_API_KEY - used templates"
    since = today_ist() - timedelta(days=int(days))
    with session_scope() as s:
        rows = [{"id": r.id, "symbol": r.symbol, "signal_date": r.signal_date, "signal_type": r.signal_type,
                 "risk_pct": r.risk_pct} for r in s.scalars(select(Signal).where(
                     or_(Signal.ai_summary.is_(None), Signal.ai_summary == ""), Signal.is_hidden.is_(False),
                     Signal.signal_date >= since).order_by(Signal.signal_date.desc()).limit(int(limit))).all()]
    if not rows:
        return 0, note
    groups: dict[tuple[str, date], list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["symbol"], r["signal_date"])].append(r)
    snaps = {r["symbol"]: r for r in read_df(select(Snapshot)).astype(object).where(lambda d: d.notna(), None).to_dict("records")}
    fmap = fundamentals_map()
    med = sector_median_pe(fundamentals_df())
    nstats = symbol_news_stats(int(cfg["news_lookback_days"]))
    ev = read_df(select(CorporateEvent.symbol, func.min(CorporateEvent.event_date).label("d")).where(
        CorporateEvent.event_type == "results", CorporateEvent.event_date >= today_ist(),
        CorporateEvent.event_date <= today_ist() + timedelta(days=14), CorporateEvent.symbol.is_not(None))
        .group_by(CorporateEvent.symbol))
    results = dict(zip(ev["symbol"], ev["d"])) if not ev.empty else {}
    facts = {}
    keys = list(groups)
    for n, (sym, d) in enumerate(keys):
        facts[n] = _summary_facts(sym, groups[(sym, d)], snaps.get(sym, {}), fmap.get(sym, {}), nstats.get(sym), med,
                                  results.get(sym))
    texts = llm_summaries(facts, key, get_env("ANTHROPIC_MODEL", DEFAULT_MODEL)) if use_llm else {}
    by_ai = len(texts)
    with session_scope() as s:
        for n, k in enumerate(keys):
            text = texts.get(n) or template_summary(facts[n])
            ids = [r["id"] for r in groups[k]]
            s.execute(update(Signal).where(Signal.id.in_(ids)).values(ai_summary=text))
    return len(rows), (f"{by_ai} written by Claude, {len(keys) - by_ai} from the template" + (f" ({note})" if note else ""))


# =====================================================================================================
# 14. TARGET TRACKER (every past signal - winners AND losers)
# =====================================================================================================
INTERVALS = (5, 10, 20, 30, 60, 90, 180)
CLOSED_STATUSES = ("Target Achieved", "SL Hit", "Expired")
STATUSES = ("Open", "Target Achieved", "SL Hit", "Expired")


def expiry_days(sig_type: str, cfg: dict) -> int:
    key = {"SHORT": "st_expiry_days", "LONG": "lt_expiry_days", "PENNY": "penny_expiry_days"}.get(sig_type, "st_expiry_days")
    return max(int(cfg[key]), 1)


def evaluate_signal(sig, px: pd.DataFrame, cfg: dict) -> dict:
    """Recompute all tracker fields of one signal from stored daily prices."""
    upd: dict = {"last_tracked": now_ist()}
    entry = float(sig.entry)
    if px is None or px.empty or entry <= 0:
        return upd
    after = px[px.index.date > sig.signal_date]
    if after.empty:
        last = _num(px["close"].iloc[-1])
        upd.update(days_tracked=0, current_price=last, current_change_pct=_num((last / entry - 1) * 100) if last else None)
        return upd
    n = len(after)
    closes, highs = after["close"].to_numpy(dtype=float), after["high"].to_numpy(dtype=float)
    lows, opens = after["low"].to_numpy(dtype=float), after["open"].to_numpy(dtype=float)
    dates = [ts.date() for ts in after.index]
    upd["days_tracked"] = int(n)
    for k in INTERVALS:
        upd[f"ret_{k}"] = _num((closes[k - 1] / entry - 1) * 100) if n >= k else None
    upd["current_price"] = _num(closes[-1])
    upd["current_change_pct"] = _num((closes[-1] / entry - 1) * 100)
    i_max = int(np.nanargmax(highs))
    upd["max_gain_pct"], upd["max_gain_date"] = _num((highs[i_max] / entry - 1) * 100), dates[i_max]
    upd["max_dd_pct"] = _num((np.nanmin(lows) / entry - 1) * 100)
    exp = expiry_days(sig.signal_type, cfg)
    window = min(n, exp)
    tgt, sl, t2 = float(sig.target1), float(sig.sl), _num(sig.target2)
    t_idx = next((i for i in range(window) if highs[i] >= tgt), None)
    s_idx = next((i for i in range(window) if lows[i] <= sl), None)
    t2_idx = next((i for i in range(window) if t2 and highs[i] >= t2), None)
    # Same-day touch of both levels: assume the SL came first unless the day opened above target (conservative).
    target_first = t_idx is not None and (s_idx is None or t_idx < s_idx or (t_idx == s_idx and opens[t_idx] >= tgt))
    status, exit_ret, closed = "Open", None, None
    if target_first:
        px_exit = opens[t_idx] if opens[t_idx] > tgt else tgt
        status, exit_ret, closed = "Target Achieved", (px_exit / entry - 1) * 100, dates[t_idx]
    elif s_idx is not None:
        px_exit = opens[s_idx] if opens[s_idx] < sl else sl
        status, exit_ret, closed = "SL Hit", (px_exit / entry - 1) * 100, dates[s_idx]
    elif n >= exp:
        status, exit_ret, closed = "Expired", (closes[exp - 1] / entry - 1) * 100, dates[exp - 1]
    t2_ok = t2_idx is not None and (s_idx is None or t2_idx < s_idx)
    upd.update(status=status, exit_return_pct=_num(exit_ret), closed_date=closed,
               target_hit=bool(target_first), target_hit_date=dates[t_idx] if target_first else None,
               target_hit_days=int(t_idx + 1) if target_first else None,
               sl_hit=status == "SL Hit", sl_hit_date=dates[s_idx] if status == "SL Hit" else None,
               sl_hit_days=int(s_idx + 1) if status == "SL Hit" else None,
               t2_hit=bool(t2_ok), t2_hit_date=dates[t2_idx] if t2_ok else None)
    return upd


def update_tracker(progress=None) -> int:
    cfg = cfg_all()
    with session_scope() as s:
        sigs = s.scalars(select(Signal).where(or_(Signal.status == "Open", Signal.days_tracked < 185,
                                                  Signal.last_tracked.is_(None)))).all()
        groups: dict[str, list] = defaultdict(list)
        for x in sigs:
            groups[x.symbol].append(x)
        for i, (sym, lst) in enumerate(groups.items(), start=1):
            px = load_prices(sym, start=min(x.signal_date for x in lst) - timedelta(days=7))
            for x in lst:
                for k, v in evaluate_signal(x, px, cfg).items():
                    setattr(x, k, v)
            if progress:
                progress(i, len(groups), f"Tracker {i}/{len(groups)}: {sym}")
        return len(sigs)


def tracker_df(include_hidden: bool = False) -> pd.DataFrame:
    q = select(Signal)
    if not include_hidden:
        q = q.where(Signal.is_hidden.is_(False))
    df = read_df(q.order_by(Signal.signal_date.desc(), Signal.id.desc()))
    if not df.empty:
        df["realized_pct"] = df["exit_return_pct"].where(df["status"].isin(CLOSED_STATUSES), df["current_change_pct"])
    return df


def summary_stats(df: pd.DataFrame) -> dict:
    out = {"total": 0, "open": 0, "wins": 0, "losses": 0, "expired": 0, "closed": 0, "win_rate": None,
           "avg_return": None, "best": None, "worst": None}
    if df is None or df.empty:
        return out
    realized = pd.to_numeric(df["realized_pct"], errors="coerce")
    wins, losses = int((df["status"] == "Target Achieved").sum()), int((df["status"] == "SL Hit").sum())
    out.update(total=int(len(df)), open=int((df["status"] == "Open").sum()), wins=wins, losses=losses,
               expired=int((df["status"] == "Expired").sum()), closed=wins + losses)  # closed = win-rate denominator
    if wins + losses:
        out["win_rate"] = wins / (wins + losses) * 100
    if realized.notna().any():
        out["avg_return"] = float(realized.mean())
        out["best"], out["worst"] = realized.idxmax(), realized.idxmin()
    return out


def badges_for(row) -> list[str]:
    b: list[str] = []
    mg = _num(row.get("max_gain_pct"))
    if mg is not None:
        top = max([t for t in (5, 10, 20, 30, 50, 100) if mg >= t], default=None)
        if top:
            b.append(f"+{top}%")
    if row.get("target_hit") and _ok(row.get("target_hit_days")):
        d = int(row["target_hit_days"])
        b.append(f"🎯 Target hit in {d} day{'s' if d != 1 else ''}")
    if row.get("t2_hit"):
        b.append("🎯 T2 hit")
    if row.get("sl_hit") and _ok(row.get("sl_hit_days")):
        d = int(row["sl_hit_days"])
        b.append(f"🛑 SL hit in {d} day{'s' if d != 1 else ''}")
    return b


def public_stats() -> dict:
    try:
        return summary_stats(tracker_df())
    except Exception:
        return summary_stats(pd.DataFrame())


def win_rate_text(stats: dict, cfg: dict | None = None) -> tuple[str, str]:
    """(value, caption) for a win-rate card. A % is shown only after enough signals have closed."""
    cfg = cfg or cfg_all()
    need = max(int(cfg["min_closed_for_win_rate"]), 1)
    closed = int(stats.get("closed") or 0)
    if closed < need or stats.get("win_rate") is None:
        return f"{closed} of {need}", "signals closed — building track record"
    return f"{stats['win_rate']:.0f}%", f"{stats['wins']} target · {stats['losses']} SL (closed)"


# =====================================================================================================
# 15. THE DAILY ENGINE (+ background jobs). Progress & stop flag live in run_logs.
# =====================================================================================================
JOB_STEPS = {
    # tracker runs BEFORE signals so the cool-off sees signals that closed today, and again after so new signals get prices
    "daily": ["news", "prices", "fundamentals", "events", "tracker", "signals", "tracker"],
    "prices": ["prices", "tracker", "signals", "tracker"],
    "news": ["news"],
    "events": ["events"],
    "fundamentals": ["fundamentals_all"],
    "tracker": ["tracker"],
    "backtest": ["backtest"],
    "summaries": ["summaries"],
}
JOB_LABELS = {"daily": "Full daily engine", "prices": "Prices + signals (no news/events)", "news": "News & sentiment",
              "events": "Corporate events", "fundamentals": "Fundamentals (force refresh)",
              "tracker": "Target tracker update", "backtest": "Backtest (historical simulation)",
              "summaries": "Signal notes (plain-English summaries)"}
STALE_MINUTES = 30
FINISHED = ("success", "partial", "stopped", "failed", "abandoned")


class StopRequested(Exception):
    pass


def _db_clean(v):
    """DB-safe python value: NaN -> None, numpy -> python."""
    if v is None:
        return None
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return f if math.isfinite(f) else None
    return v


def create_run(job: str, triggered_by: str) -> int:
    with session_scope() as s:
        r = RunLog(job=job, triggered_by=(triggered_by or "")[:120], status="running", started_at=now_ist(),
                   heartbeat_at=now_ist(), current_item="Starting…", total=0, processed=0, stop_requested=False)
        s.add(r)
        s.flush()
        return r.id


def get_running():
    cutoff = now_ist() - timedelta(minutes=STALE_MINUTES)
    with session_scope() as s:
        for r in s.scalars(select(RunLog).where(RunLog.status == "running",
                                                func.coalesce(RunLog.heartbeat_at, RunLog.started_at) < cutoff)).all():
            r.status, r.finished_at = "abandoned", now_ist()
            r.message = (r.message or "") + f" Marked abandoned (no progress for {STALE_MINUTES} min)."
        return s.scalars(select(RunLog).where(RunLog.status == "running").order_by(RunLog.id.desc())).first()


def get_run(run_id: int):
    with session_scope() as s:
        return s.get(RunLog, run_id)


def request_stop(run_id: int) -> None:
    with session_scope() as s:
        r = s.get(RunLog, run_id)
        if r and r.status == "running":
            r.stop_requested = True


def force_clear_running(actor_email: str) -> int:
    with session_scope() as s:
        return s.execute(update(RunLog).where(RunLog.status == "running").values(
            status="abandoned", finished_at=now_ist(), message=f"Cleared manually by {actor_email}")).rowcount or 0


def last_finished(jobs: tuple[str, ...] | None = None):
    with session_scope() as s:
        q = select(RunLog).where(RunLog.status.in_(FINISHED))
        if jobs:
            q = q.where(RunLog.job.in_(jobs))
        return s.scalars(q.order_by(RunLog.id.desc())).first()


def data_version() -> str:
    """Changes whenever a run starts or finishes; used as a cache key by the pages."""
    with session_scope() as s:
        rid = s.scalar(select(func.max(RunLog.id)).where(RunLog.status.in_(FINISHED)))
        n_run = s.scalar(select(func.count(RunLog.id)).where(RunLog.status == "running"))
    return f"{rid or 0}:{n_run or 0}"


def recent_runs(limit: int = 50) -> pd.DataFrame:
    return read_df(select(RunLog.id, RunLog.job, RunLog.status, RunLog.triggered_by, RunLog.started_at,
                          RunLog.finished_at, RunLog.processed, RunLog.total, RunLog.skipped, RunLog.failed,
                          RunLog.signals_short, RunLog.signals_long, RunLog.signals_penny, RunLog.news_count,
                          RunLog.events_count, RunLog.message).order_by(RunLog.id.desc()).limit(limit))


def run_details(run_id: int) -> dict:
    r = get_run(run_id)
    if not r or not r.details:
        return {}
    try:
        return json.loads(r.details)
    except ValueError:
        return {}


class EngineRun:
    def __init__(self, run_id: int, job: str):
        self.run_id, self.job = run_id, job
        self.cfg = cfg_all(force=True)
        self.failures: list[dict] = []
        self.skipped: list[dict] = []
        self.notes: list[str] = []
        self.counts = {"prices_ok": 0, "news": 0, "events": 0, "fund_ok": 0, "tracked": 0, "SHORT": 0, "LONG": 0,
                       "PENNY": 0}
        self.snapshots: dict[str, dict] = {}
        self._last_write = 0.0

    def progress(self, processed=None, total=None, item=None, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_write < 0.8:
            return
        self._last_write = now
        touch_host_marker()
        vals: dict = {"heartbeat_at": now_ist()}
        if processed is not None:
            vals["processed"] = int(processed)
        if total is not None:
            vals["total"] = int(total)
        if item is not None:
            vals["current_item"] = str(item)[:200]
        try:
            with session_scope() as s:
                s.execute(update(RunLog).where(RunLog.id == self.run_id).values(**vals))
        except Exception:
            log.exception("progress update failed")

    def should_stop(self) -> bool:
        try:
            with session_scope() as s:
                return bool(s.scalar(select(RunLog.stop_requested).where(RunLog.id == self.run_id)))
        except Exception:
            return False

    def check_stop(self) -> None:
        if self.should_stop():
            raise StopRequested()

    def fail(self, stage: str, symbol: str, reason) -> None:
        self.failures.append({"stage": stage, "symbol": symbol, "reason": str(reason)[:300]})

    def run(self) -> str:
        status = "success"
        try:
            for step in JOB_STEPS[self.job]:
                self.check_stop()
                getattr(self, f"step_{step}")()
            status = "partial" if self.failures else "success"
        except StopRequested:
            status = "stopped"
            self.notes.append("Stopped by user between batches.")
        except Exception as exc:
            log.exception("Engine run %s failed", self.run_id)
            status = "failed"
            self.fail("engine", "", f"{type(exc).__name__}: {exc}")
            self.notes.append(traceback_text())
        finally:
            self._finish(status)
        return status

    def step_news(self) -> None:
        self.progress(0, 1, "News: fetching RSS feeds…", force=True)
        res = run_news_job(cfg=self.cfg, progress=lambda i, n, label: self.progress(i, n, label))
        self.counts["news"] = res["saved"]
        for f in res["failures"]:
            self.fail("news", f["source"], f["reason"])
        if self.cfg["penny_auto_add_from_news"] and res.get("penny_candidates"):
            added = add_penny_from_news(res["penny_candidates"])
            if added:
                self.notes.append(f"Added {added} stock(s) from positive news to the penny watchlist.")
        prune_news_penny(int(self.cfg["penny_news_keep_days"]))
        self.notes.append(f"News: {res['saved']} new article(s) scored with {res['method']}.")
        for note in res.get("notes") or []:
            self.notes.append(f"News sentiment: {note}")

    def step_prices(self) -> None:
        uni, penny = universe_symbols(), penny_symbols()
        symbols = list(dict.fromkeys(uni + penny))
        bucket = {s: "universe" for s in uni}
        for s in penny:
            bucket.setdefault(s, "penny")
        meta = meta_map()
        total, bs = len(symbols), max(1, int(self.cfg["batch_size"]))
        min_days = int(self.cfg["min_history_days"])
        processed = 0
        self.progress(0, total, f"Scanning 0/{total}", force=True)
        period = str(self.cfg["history_period"])
        pending: dict[str, str] = {}  # symbols with no data in the first pass -> last error; retried below

        def handle(sym: str, df) -> None:
            if len(df) < min_days:
                self.skipped.append({"stage": "prices", "symbol": sym,
                                     "reason": f"Only {len(df)} trading days of data (< {min_days}) - too new or renamed"})
                return
            try:
                save_prices(sym, df)
                ind = compute_indicators(df, self.cfg)
            except Exception as exc:
                self.fail("indicators", sym, exc)
                return
            name, sector = meta.get(sym, (sym, ""))
            ind.update(symbol=sym, name=name, sector=sector, bucket=bucket[sym])
            self.snapshots[sym] = ind
            self.counts["prices_ok"] += 1

        for i in range(0, total, bs):
            self.check_stop()  # the Stop button is honoured between batches
            batch = symbols[i:i + bs]
            frames, errors = download_batch(batch, period)
            for sym in batch:
                processed += 1
                self.progress(processed, total, f"Scanning {processed}/{total}: {sym}")
                df = frames.get(sym)
                if df is None or df.empty:
                    pending[sym] = errors.get(sym, "No data returned by Yahoo Finance")
                    continue
                handle(sym, df)
        attempts = max(int(self.cfg.get("engine_retry_attempts", 3)), 0)
        backoff = float(self.cfg.get("engine_retry_backoff_sec", 4.0))
        recovered = 0
        for attempt in range(1, attempts + 1):  # retry failures with a growing pause (throttling is usually temporary)
            if not pending:
                break
            self.check_stop()
            wait = backoff * (2 ** (attempt - 1))
            self.progress(total, total, f"Retrying {len(pending)} failed symbol(s): attempt {attempt}/{attempts} "
                                        f"after {wait:.0f}s…", force=True)
            time.sleep(wait)
            names = list(pending)
            for j in range(0, len(names), 10):
                got, errs = download_batch(names[j:j + 10], period, retries=1)
                for sym in names[j:j + 10]:
                    df = got.get(sym)
                    if df is not None and not df.empty:
                        pending.pop(sym)
                        recovered += 1
                        handle(sym, df)
                    else:
                        pending[sym] = errs.get(sym, pending[sym])
        for sym, err in pending.items():
            self.fail("prices", sym, f"{err} (after {attempts + 1} attempts) - check the symbol in Admin → Universe")
        if recovered:
            self.notes.append(f"Retry recovered {recovered} symbol(s) that failed the first time.")
        self.progress(total, total, "Downloading index data…", force=True)
        try:
            idx_frames, _ = download_batch(list(INDEX_SYMBOLS), str(self.cfg["history_period"]), retries=2)
            for sym, df in idx_frames.items():
                save_prices(sym, df)
        except Exception as exc:
            self.fail("indices", "", exc)
        self.notes.append(f"Prices: {self.counts['prices_ok']} ok, {len(self.skipped)} skipped, "
                          f"{sum(1 for f in self.failures if f['stage'] == 'prices')} failed.")

    def _fund_symbols(self) -> list[str]:
        return list(self.snapshots) or list(dict.fromkeys(universe_symbols() + penny_symbols()))

    def step_fundamentals(self) -> None:
        syms = self._fund_symbols()
        self.progress(0, len(syms), "Fundamentals: checking daily cache…", force=True)
        ok, fails = refresh_fundamentals(syms, progress=lambda d, t, label: self.progress(d, t, label),
                                         should_stop=self.should_stop)
        self.counts["fund_ok"] = ok
        for sym, reason in fails.items():
            self.fail("fundamentals", sym, reason)
        self.notes.append(f"Fundamentals: {ok} refreshed today, {len(fails)} unavailable.")
        self.check_stop()

    def step_fundamentals_all(self) -> None:
        ok, fails = refresh_fundamentals(self._fund_symbols(), force=True,
                                         progress=lambda d, t, label: self.progress(d, t, label),
                                         should_stop=self.should_stop)
        self.counts["fund_ok"] = ok
        for sym, reason in fails.items():
            self.fail("fundamentals", sym, reason)

    def step_events(self) -> None:
        self.progress(0, 5, "Corporate events: NSE / BSE / SEBI…", force=True)
        res = run_events_job(progress=lambda i, n, label: self.progress(i, n, label))
        self.counts["events"] = res["saved"]
        for f in res["failures"]:
            self.fail("events", f["source"], f["reason"])
        self.notes.append(f"Events: {res['saved']} new event(s).")

    def step_signals(self) -> None:
        if not self.snapshots:
            df = read_df(select(Snapshot))
            if not df.empty:
                df = df.astype(object).where(pd.notna(df), None)
                self.snapshots = {r["symbol"]: r for r in df.to_dict("records")}
        if not self.snapshots:
            self.notes.append("No price data available - signals skipped.")
            return
        cfg = self.cfg
        fmap = fundamentals_map()
        sector_med = sector_median_pe(fundamentals_df())
        stats_score = symbol_news_stats(int(cfg["news_lookback_days"]))
        stats_recent = symbol_news_stats(int(cfg["penny_news_days"]))
        self.progress(0, len(self.snapshots), "Scoring stocks…", force=True)
        for sym, ind in self.snapshots.items():
            f = fmap.get(sym) or {}
            med = sector_med.get(f.get("sector")) or sector_med.get("__all__")
            t, fs, ns = tech_score(ind, cfg), fund_score(f, med), news_to_score(stats_score.get(sym))
            ind.update(tech_score=t, fund_score=fs, news_score=ns, total_score=total_score(t, fs, ns, cfg))
            if ind.get("as_of"):
                ind["is_provisional"] = not eod_final(ind["as_of"])
        self._save_snapshots()
        dates = [ind["as_of"] for ind in self.snapshots.values() if ind.get("as_of")]
        if not dates:
            return
        as_of = max(dates)
        if cfg["signals_only_after_close"] and not eod_final(as_of):
            self.notes.append("Market is still open: scan table updated, signals are saved only from end-of-day data.")
            return
        counts = save_signals(build_signals(as_of, self.snapshots, fmap, sector_med, stats_recent, cfg), cfg)
        self.counts.update(counts)
        self.notes.append(f"Signals for {as_of:%d %b %Y}: {counts['SHORT']} short-term, {counts['LONG']} long-term, "
                          f"{counts['PENNY']} penny (new); {counts.get('suppressed', 0)} not repeated "
                          f"(already active or in cool-off).")
        self.step_summaries()

    def step_summaries(self) -> None:
        try:
            n, note = generate_signal_summaries(self.cfg)
            if n:
                self.notes.append(f"Signal notes: {n} written ({note}).")
        except Exception as exc:  # a failed note must never stop the engine
            log.exception("signal summaries failed")
            self.fail("summaries", "", exc)

    def _save_snapshots(self) -> None:
        cols = {c.name for c in Snapshot.__table__.columns}
        tracked = set(universe_symbols()) | set(penny_symbols())
        with session_scope() as s:
            if tracked:
                s.execute(delete(Snapshot).where(Snapshot.symbol.not_in(list(tracked))))
            for sym, ind in self.snapshots.items():
                row = {k: _db_clean(v) for k, v in ind.items() if k in cols}
                row.update(symbol=sym, updated_at=now_ist())
                for flag in ("car_positive", "above30", "above50", "above200", "breakout", "is_provisional"):
                    row[flag] = bool(row.get(flag) or False)
                row["car_rising_days"] = int(row.get("car_rising_days") or 0)
                row["data_days"] = int(row.get("data_days") or 0)
                s.merge(Snapshot(**row))

    def step_backtest(self) -> None:
        self.progress(0, 1, "Backtest: preparing…", force=True)
        rid = run_backtest(self.cfg, progress=lambda i, n, label: self.progress(i, n, label),
                           should_stop=self.should_stop, triggered_by=f"engine job #{self.run_id}")
        self.counts["tracked"] = 0
        self.notes.append(f"Backtest run #{rid} saved ({int(self.cfg['bt_years'])} years).")

    def step_tracker(self) -> None:
        self.progress(0, 1, "Updating Target Tracker…", force=True)
        self.counts["tracked"] = update_tracker(progress=lambda i, t, label: self.progress(i, t, label))
        self.notes.append(f"Tracker: {self.counts['tracked']} signal(s) updated.")

    def _finish(self, status: str) -> None:
        c = self.counts
        parts = ([f"Prices {c['prices_ok']} ok / {len(self.skipped)} skipped / "
                  f"{sum(1 for f in self.failures if f['stage'] == 'prices')} failed"] if "prices" in JOB_STEPS[self.job] else [])
        parts += [f"Signals S{c['SHORT']} L{c['LONG']} P{c['PENNY']}", f"News {c['news']} · Events {c['events']}"]
        message = " · ".join(parts) + ("" if not self.notes else " || " + " ".join(self.notes[-6:])[:1500])
        details = {"failures": self.failures[:3000], "skipped": self.skipped[:3000], "counts": c, "notes": self.notes[-30:]}
        label = {"success": "Completed", "partial": "Completed with some failures", "stopped": "Stopped",
                 "failed": "Failed"}.get(status, status)
        try:
            with session_scope() as s:
                r = s.get(RunLog, self.run_id)
                if r:
                    r.status, r.finished_at, r.heartbeat_at = status, now_ist(), now_ist()
                    r.failed, r.skipped = len(self.failures), len(self.skipped)
                    r.signals_short, r.signals_long, r.signals_penny = c["SHORT"], c["LONG"], c["PENNY"]
                    r.news_count, r.events_count = c["news"], c["events"]
                    r.message, r.details, r.current_item = message[:4000], json.dumps(details, default=str), label
                    if status in ("success", "partial") and r.total:
                        r.processed = r.total
        except Exception:
            log.exception("Could not finalise run log %s", self.run_id)
        if status in ("success", "partial") and self.job in ("daily", "prices"):
            auto_backup_if_due(hours=12)  # daily snapshot after the end-of-day run


def traceback_text() -> str:
    import traceback

    return traceback.format_exc()[-1500:]


def execute_run(run_id: int, job: str) -> str:
    if job not in JOB_STEPS:
        raise ValueError(f"Unknown job {job}")
    return EngineRun(run_id, job).run()


def run_blocking(job: str, triggered_by: str = "scheduler") -> tuple[int, str]:
    running = get_running()
    if running:
        raise RuntimeError(f"Run #{running.id} ({running.job}) is already in progress since "
                           f"{running.started_at:%d %b %H:%M}.")
    run_id = create_run(job, triggered_by)
    return run_id, execute_run(run_id, job)


def _job_worker(run_id: int, job: str) -> None:
    try:
        execute_run(run_id, job)
    except Exception:
        log.exception("Background job %s (%s) crashed", run_id, job)


def start_job(job: str, triggered_by: str) -> tuple[bool, str, int | None]:
    """Start an engine job in a background thread (one job at a time). Returns (started, message, run_id)."""
    if job not in JOB_STEPS:
        return False, f"Unknown job '{job}'", None
    with singleton("jobs_lock", threading.Lock):
        running = get_running()
        if running:
            return (False, f"Run #{running.id} ({JOB_LABELS.get(running.job, running.job)}) is already in progress, "
                           f"started {running.started_at:%H:%M} by {running.triggered_by}.", running.id)
        run_id = create_run(job, triggered_by)
        threading.Thread(target=_job_worker, args=(run_id, job), name=f"car-job-{run_id}", daemon=True).start()
    return True, f"Started {JOB_LABELS.get(job, job)} (run #{run_id}).", run_id


# =====================================================================================================
# 15b. DATA HEALTH (freshness, last-run result, failures, suspected data glitches)
# =====================================================================================================
def expected_data_date(now: datetime | None = None) -> date:
    """The date of the latest COMPLETED trading session (today only after the 3:40 PM final-candle time)."""
    now = now or now_ist()
    today = now.date()
    if is_trading_day(today) and now.time() >= EOD_READY:
        return today
    return trading_on_or_before(today - timedelta(days=1))


def data_lag_days(as_of: date | None, now: datetime | None = None) -> int | None:
    """How many trading sessions behind the stored prices are (0 = up to date)."""
    if as_of is None:
        return None
    exp = expected_data_date(now)
    return max(trading_days_between(as_of, exp) - 1, 0) if as_of < exp else 0


def data_freshness(cfg: dict | None = None) -> dict:
    """as_of date, lag in trading days and whether to warn (older than `stale_trading_days`)."""
    cfg = cfg or cfg_all()
    df = read_df(select(func.max(Snapshot.as_of)))
    as_of = df.iloc[0, 0] if not df.empty and pd.notna(df.iloc[0, 0]) else None
    as_of = pd.Timestamp(as_of).date() if as_of is not None else None
    lag = data_lag_days(as_of)
    return {"as_of": as_of, "lag": lag, "stale": lag is not None and lag > int(cfg["stale_trading_days"]),
            "expected": expected_data_date()}


def data_health(cfg: dict | None = None) -> dict:
    cfg = cfg or cfg_all()
    run = last_finished(("daily", "prices"))
    details = run_details(run.id) if run else {}
    snap = read_df(select(Snapshot.symbol, Snapshot.as_of, Snapshot.max_move_pct, Snapshot.glitch_date, Snapshot.is_provisional))
    fresh = data_freshness(cfg)
    glitch = snap[pd.to_numeric(snap["max_move_pct"], errors="coerce") > float(cfg["glitch_move_pct"])] if not snap.empty else snap
    as_of = fresh["as_of"]
    stale_syms = (snap[pd.to_datetime(snap["as_of"]).dt.date < as_of] if (not snap.empty and as_of) else snap.head(0))
    failures = details.get("failures") or []
    return {"run": run, "counts": details.get("counts") or {}, "failures": failures, "skipped": details.get("skipped") or [],
            "notes": details.get("notes") or [], "fresh": fresh, "glitch": glitch, "stale_symbols": stale_syms,
            "n_symbols": int(len(snap)), "failed_prices": [f for f in failures if f.get("stage") == "prices"],
            "failed_other": [f for f in failures if f.get("stage") != "prices"]}


def stale_warning() -> None:
    """Shown to everyone on the dashboard / scan page when prices are older than the allowed number of sessions."""
    f = data_freshness()
    if f["stale"]:
        st.warning(f"⚠️ The price data is {f['lag']} trading days old (latest data: {fdate(f['as_of'])}; expected "
                   f"{fdate(f['expected'])}). Signals and levels may be out of date until the daily engine runs again.")


def data_health_panel(cfg: dict) -> None:
    """Admin view: last run, counts, failed symbols with reasons, data-as-of and suspected data glitches."""
    h = data_health(cfg)
    run, fresh, c = h["run"], h["fresh"], h["counts"]
    with st.expander("🩺 Data health (admin)", expanded=bool(fresh["stale"] or h["failures"])):
        cols = st.columns(4)
        with cols[0]:
            stat_card("Last run", f"{run.finished_at:%d %b %H:%M}" if run and run.finished_at else "—",
                      f"{run.status} · {JOB_LABELS.get(run.job, run.job)}" if run else "never")
        with cols[1]:
            stat_card("Prices ok / skipped / failed", f"{c.get('prices_ok', 0)} / {len(h['skipped'])} / {len(h['failed_prices'])}",
                      f"of {h['n_symbols']} stocks in the scan table")
        with cols[2]:
            lag = fresh["lag"]
            stat_card("Data as of", fdate(fresh["as_of"]),
                      "up to date" if lag == 0 else f"{lag} trading day(s) behind" if lag else "no data yet",
                      kind="down" if fresh["stale"] else None)
        with cols[3]:
            stat_card("Suspected data glitches", len(h["glitch"]), f"one-day move > {float(cfg['glitch_move_pct']):g}% in a year")
        if h["failed_prices"]:
            st.markdown("**Price download failures** (retried automatically, then listed with the reason)")
            st.dataframe(pd.DataFrame(h["failed_prices"]), hide_index=True)
        if h["skipped"]:
            st.markdown("**Skipped (too little history)**")
            st.dataframe(pd.DataFrame(h["skipped"]), hide_index=True)
        if h["failed_other"]:
            st.markdown("**Other failures (news feeds, events, fundamentals…)**")
            st.dataframe(pd.DataFrame(h["failed_other"]), hide_index=True)
        if len(h["glitch"]):
            st.markdown("**Stocks with a suspected data glitch** — usually an unadjusted split / demerger in the free price "
                        "data. Their moving averages are unreliable, so new signals are "
                        + ("withheld for them." if cfg["glitch_exclude_signals"] else "NOT withheld (switched off)."))
            g = h["glitch"].rename(columns={"symbol": "Symbol", "max_move_pct": "Largest one-day move %",
                                            "glitch_date": "Date"})[["Symbol", "Largest one-day move %", "Date"]]
            st.dataframe(g, hide_index=True, column_config={"Largest one-day move %": st.column_config.NumberColumn(format="%.1f")})
        if len(h["stale_symbols"]):
            st.markdown(f"**{len(h['stale_symbols'])} stocks have older data than the rest** (not traded or no new candle): "
                        + ", ".join(h["stale_symbols"]["symbol"].head(30)))
        for n in h["notes"]:
            st.caption(n)
        if not (h["failures"] or h["skipped"] or len(h["glitch"])):
            st.success("Everything looks healthy.")


# =====================================================================================================
# 16. EXCEL / CSV EXPORTS
# =====================================================================================================
_HEADER_FILL = PatternFill("solid", fgColor="14532D")
_HEADER_FONT = Font(bold=True, color="FFFFFF")


def _safe_cell(v):
    """Neutralise spreadsheet formula injection in text cells."""
    return "'" + v if isinstance(v, str) and len(v) > 1 and v[:1] in ("=", "@", "+") else v


def _excel_ready(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in out.columns:
        if isinstance(out[c].dtype, pd.DatetimeTZDtype):
            out[c] = out[c].dt.tz_localize(None)
        elif pd.api.types.is_object_dtype(out[c]) or pd.api.types.is_string_dtype(out[c]):
            out[c] = out[c].map(_safe_cell)
    return out


def _sheet_name(name: str, used: set[str]) -> str:
    base = re.sub(r"[\\/*?:\[\]]", "", str(name))[:31] or "Sheet"
    candidate, i = base, 2
    while candidate in used:
        candidate, i = f"{base[:28]}_{i}", i + 1
    used.add(candidate)
    return candidate


def _style_sheet(ws, df: pd.DataFrame) -> None:
    for cell in ws[1]:
        cell.fill, cell.font = _HEADER_FILL, _HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    for i, col in enumerate(df.columns, start=1):
        sample = [len(str(col))] + [len(str(v)) for v in df[col].head(300).tolist()]
        ws.column_dimensions[get_column_letter(i)].width = min(max(sample) + 2, 60)


def to_excel(sheets: dict[str, pd.DataFrame], include_disclaimer: bool = True) -> bytes:
    buf = io.BytesIO()
    used: set[str] = set()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            frame = _excel_ready(df if df is not None else pd.DataFrame())
            sheet = _sheet_name(name, used)
            frame.to_excel(writer, sheet_name=sheet, index=False)
            _style_sheet(writer.sheets[sheet], frame)
        if include_disclaimer:
            cfg = cfg_all()
            info = pd.DataFrame({"Item": ["Report", "Generated (IST)", "By", "Disclaimer"],
                                 "Value": [cfg["brand_name"], now_ist().strftime("%d %b %Y %H:%M"), cfg["owner_name"],
                                           cfg["disclaimer"]]})
            sheet = _sheet_name("Disclaimer", used)
            info.to_excel(writer, sheet_name=sheet, index=False)
            ws = writer.sheets[sheet]
            _style_sheet(ws, info)
            ws.column_dimensions["B"].width = 110
            for row in ws.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
    return buf.getvalue()


def to_csv(df: pd.DataFrame) -> bytes:
    return _excel_ready(df).to_csv(index=False).encode("utf-8-sig")


# =====================================================================================================
# 16b. BACKTEST - replays the live signal rules on historical daily data (no look-ahead)
# =====================================================================================================
BT_STRATEGIES = {
    "SHORT_sma_pct": ("SHORT", "Short-term · SMA 50 / % stop (original)"),
    "SHORT_atr": ("SHORT", "Short-term · ATR stop"),
    "LONG_tech": ("LONG", "Long-term · technical rules only"),
    "PENNY_tech": ("PENNY", "Penny · price + volume only"),
}
BT_CACHE = CACHE_DIR / "backtest_prices"
BT_KEEP_RUNS = 5


def _py(v):
    """JSON-safe python value (numpy / NaN / dates)."""
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return round(f, 4) if math.isfinite(f) else None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, (pd.Timestamp, datetime, date)):
        return str(v)[:10]
    return v


def _bt_file(sym: str, years: int) -> Path:
    return BT_CACHE / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', sym)}_{years}y.pkl"


def bt_load_history(symbols: list[str], years: int, cfg: dict, progress=None, should_stop=None):
    """Daily history (years + 2 warm-up years) per symbol, cached on this PC for the day. Returns (frames, errors)."""
    BT_CACHE.mkdir(parents=True, exist_ok=True)
    today = today_ist()
    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, str] = {}
    todo: list[str] = []
    for sym in symbols:
        f = _bt_file(sym, years)
        if f.exists() and datetime.fromtimestamp(f.stat().st_mtime).date() == today:
            try:
                frames[sym] = pd.read_pickle(f)
                continue
            except Exception:
                pass
        todo.append(sym)
    bs = max(1, int(cfg["batch_size"]))
    period = f"{int(years) + 2}y"
    for i in range(0, len(todo), bs):
        if should_stop and should_stop():
            raise StopRequested()
        got, errs = download_batch(todo[i:i + bs], period, retries=int(cfg.get("engine_retry_attempts", 3)),
                                   pause=float(cfg.get("engine_retry_backoff_sec", 4.0)))
        for sym, df in got.items():
            frames[sym] = df
            try:
                df.to_pickle(_bt_file(sym, years))
            except Exception:
                pass
        errors.update(errs)
        if progress:
            progress(min(i + bs, len(todo)), max(len(todo), 1), f"Backtest data: downloaded {min(i + bs, len(todo))}/{len(todo)}")
    return frames, errors


def bt_features(df: pd.DataFrame, cfg: dict) -> dict:
    """Every indicator the live rules use, for all dates at once. Each value at index t uses only bars 0..t."""
    close = df["close"].astype(float)
    vol = df["volume"].astype(float)
    avg20 = vol.shift(1).rolling(20, min_periods=20).mean()  # the 20 sessions BEFORE today, as in the live engine
    high = df["high"].astype(float)
    high52 = high.rolling(252, min_periods=1).max()
    return {
        "dates": df.index.values, "open": df["open"].to_numpy(float), "high": high.to_numpy(), "low": df["low"].to_numpy(float),
        "close": close.to_numpy(), "sma30": sma(close, cfg["sma_short"]).to_numpy(),
        "sma50": sma(close, cfg["sma_mid"]).to_numpy(), "sma200": sma(close, cfg["sma_long"]).to_numpy(),
        "rsi": rsi(close, int(cfg.get("rsi_period", 14))).to_numpy(), "atr": atr(df, int(cfg.get("atr_period", 14))).to_numpy(),
        "vol_ratio": (vol / avg20.where(avg20 > 0)).to_numpy(),
        "pct_from_high": ((close / high52 - 1) * 100).to_numpy(),
    }


def bt_car_at(close: np.ndarray, hv: np.ndarray, i: int, lookback: int = 252) -> tuple[int, float]:
    """(consecutive rising days, CAR value) at bar i: running average of closes from the 1-year high to bar i."""
    lo = max(0, i - lookback + 1)
    vals = hv[lo:i + 1]
    if len(vals) == 0 or np.all(np.isnan(vals)):
        return 0, float("nan")
    pos = len(vals) - 1 - int(np.argmax(np.nan_to_num(vals[::-1], nan=-np.inf)))  # most recent occurrence of the high
    seg = close[lo + pos:i + 1]
    car = np.cumsum(seg) / np.arange(1, len(seg) + 1)
    d = np.diff(car)
    bad = np.flatnonzero(d <= 0)
    return int(len(d) - (bad[-1] + 1) if len(bad) else len(d)), float(car[-1])


def bt_exit(i: int, target: float, sl: float, exp: int, F: dict) -> tuple[str, int, float]:
    """Walk forward from the signal bar with the tracker's exact rules. Returns (outcome, exit bar, exit price):
    SL first when both are touched the same day (unless the day opened above target); gaps exit at the open."""
    o, h, l, c = F["open"], F["high"], F["low"], F["close"]
    n = len(c)
    last = min(n - 1, i + exp)
    t_rel = np.flatnonzero(h[i + 1:last + 1] >= target)
    s_rel = np.flatnonzero(l[i + 1:last + 1] <= sl)
    t_idx = i + 1 + int(t_rel[0]) if len(t_rel) else None
    s_idx = i + 1 + int(s_rel[0]) if len(s_rel) else None
    target_first = t_idx is not None and (s_idx is None or t_idx < s_idx or (t_idx == s_idx and o[t_idx] >= target))
    if target_first:
        return "target", t_idx, float(o[t_idx] if o[t_idx] > target else target)
    if s_idx is not None:
        return "sl", s_idx, float(o[s_idx] if o[s_idx] < sl else sl)
    if n - 1 - i >= exp:
        return "expired", i + exp, float(c[i + exp])
    return "open", n - 1, float(c[n - 1])  # still running when the data ends


def bt_generate(sym: str, F: dict, cfg: dict, strategy: str, start_ts: pd.Timestamp,
                excluded: list | None = None) -> list[dict]:
    """All signals one strategy would have produced for one stock, with the live dedupe and cool-off rules.
    Data-glitch rule (same threshold as live): no signal within 252 bars after a huge one-day move, and a trade whose
    holding period contains one is dropped (its profit / loss would be an artefact). Dropped trades go to `excluded`."""
    typ = BT_STRATEGIES[strategy][0]
    cfg2 = {**cfg, "sl_method": "atr" if strategy.endswith("_atr") else "sma_pct"} if typ == "SHORT" else cfg
    c, n = F["close"], len(F["close"])
    min_idx = max(int(cfg["min_history_days"]), int(cfg["sma_long"])) - 1
    live = (np.arange(n) >= min_idx) & (F["dates"] >= np.datetime64(start_ts))
    with np.errstate(invalid="ignore"):
        a30, a50, a200 = c > F["sma30"], c > F["sma50"], c > F["sma200"]
        if typ == "SHORT":
            base = a30 & a50 & a200 & np.isfinite(F["sma50"]) & live
        elif typ == "LONG":
            base = a200 & live
        else:
            base = (c < float(cfg["penny_price_max"])) & (F["vol_ratio"] > float(cfg["penny_vol_mult"])) & live
    exp = expiry_days(typ, cfg)
    cool = int(cfg.get("cooloff_days", 5) or 0)
    need = max(int(cfg["car_rising_days"]), 1)
    hv = F["high"] if str(cfg.get("car_high_basis", "high")) == "high" else c
    with np.errstate(invalid="ignore", divide="ignore"):
        glitch = np.flatnonzero(np.abs(np.diff(c, prepend=np.nan) / np.concatenate(([np.nan], c[:-1]))) * 100
                                > float(cfg["glitch_move_pct"])) if cfg.get("glitch_exclude_signals", True) else np.array([], dtype=int)
    out: list[dict] = []
    blocked_until = -1
    for i in np.flatnonzero(base):
        i = int(i)
        if i <= blocked_until:
            continue
        if len(glitch) and np.any((glitch <= i) & (glitch > i - 252)):
            continue  # indicators are distorted for 252 bars after the jump (same rule as the live engine)
        rising, _car = bt_car_at(c, hv, i)
        if typ == "SHORT" and rising < need:
            continue
        close = float(c[i])
        if typ == "SHORT":
            sl, _m = short_term_stop(close, float(F["sma50"][i]), float(F["atr"][i]) if np.isfinite(F["atr"][i]) else None, cfg2)
            if sl >= close:
                continue
            sl, entry = round(sl, 2), round(close, 2)
            target = round(entry + float(cfg["st_rr"]) * (entry - sl), 2)
        elif typ == "LONG":
            sl = max(close * (1 - float(cfg["lt_sl_pct"]) / 100), float(F["sma200"][i]) * (1 - float(cfg["lt_sl_below_sma200_pct"]) / 100))
            if sl >= close:
                continue
            sl, entry, target = round(sl, 2), round(close, 2), round(close * (1 + float(cfg["lt_t1_pct"]) / 100), 2)
        else:
            sl, entry = round(close * (1 - float(cfg["penny_sl_pct"]) / 100), 2), round(close, 2)
            target = round(close * (1 + float(cfg["penny_target_pct"]) / 100), 2)
        outcome, e, px = bt_exit(i, target, sl, exp, F)
        if len(glitch) and np.any((glitch > i) & (glitch <= e)):  # the holding period contains a data glitch
            if excluded is not None:
                excluded.append({"symbol": sym, "strategy": strategy, "date": _py(pd.Timestamp(F["dates"][i]))})
            continue
        gross = (px / entry - 1) * 100
        ind = {"above30": bool(a30[i]), "above50": bool(a50[i]), "above200": bool(a200[i]), "car_rising_days": rising,
               "car_positive": rising >= need, "rsi14": F["rsi"][i], "vol_ratio": F["vol_ratio"][i],
               "pct_from_high": F["pct_from_high"][i]}
        out.append({"strategy": strategy, "signal_type": typ, "symbol": sym, "i": i, "e": e,
                    "entry_ts": pd.Timestamp(F["dates"][i]), "exit_ts": pd.Timestamp(F["dates"][e]), "entry": entry,
                    "sl": sl, "target": target, "exit_price": round(px, 2), "outcome": outcome,
                    "gross_pct": gross, "net_pct": gross - float(cfg["bt_cost_pct"]), "holding_days": int(e - i),
                    "score": tech_score(ind, cfg), "features": tech_components(ind, cfg)})
        if outcome == "open":
            break  # still running at the end of the data: no later signal for this stock
        blocked_until = e + cool - 1 if outcome in ("target", "sl") else e - 1  # cool-off only after target / SL
    return out


def bt_select(trades: list[dict], max_pos: int, end_ts: pd.Timestamp) -> int:
    """Position limit: when more signals than free slots appear on a day, the highest technical scores are taken."""
    open_exits: list[pd.Timestamp] = []
    peak = 0
    for t in sorted(trades, key=lambda x: (x["entry_ts"], -x["score"])):
        open_exits = [x for x in open_exits if x > t["entry_ts"]]  # a position that exited today frees its slot
        if len(open_exits) < max_pos:
            t["taken"] = True
            open_exits.append(t["exit_ts"] if t["outcome"] != "open" else end_ts + pd.Timedelta(days=1))
            peak = max(peak, len(open_exits))
        else:
            t["taken"] = False
    return peak


def bt_equity(taken: list[dict], frames: dict, cal_vals: np.ndarray, max_pos: int) -> np.ndarray:
    """Equity curve: each position is 1/max_pos of the starting capital (no compounding); marked to market daily."""
    delta = np.zeros(len(cal_vals))
    w = 1.0 / max(int(max_pos), 1)
    for t in taken:
        df = frames[t["symbol"]]
        i, e = t["i"], t["e"]
        dts = df.index.values[i + 1:e + 1]
        if len(dts) == 0:
            continue
        k = np.clip(np.searchsorted(cal_vals, dts), 0, len(cal_vals) - 1)
        path = df["close"].to_numpy(float)[i + 1:e + 1] / t["entry"] - 1.0
        path[-1] = t["net_pct"] / 100.0  # exit day: the realised result after costs
        np.add.at(delta, k, w * np.diff(np.concatenate(([0.0], path))))
    return 1.0 + np.cumsum(delta)


def _max_drawdown(curve: np.ndarray) -> float:
    if len(curve) == 0:
        return 0.0
    peak = np.maximum.accumulate(curve)
    return float(((curve / peak) - 1).min() * 100)


def bt_stats(trades: list[dict], curve: np.ndarray | None, days: int, peak: int) -> dict:
    closed = [t for t in trades if t["outcome"] != "open"]
    net = np.array([t["net_pct"] for t in closed], dtype=float)
    tg = sum(1 for t in closed if t["outcome"] == "target")
    sl_ = sum(1 for t in closed if t["outcome"] == "sl")
    taken = [t for t in trades if t.get("taken")]

    def trade_ref(t):
        return {"symbol": t["symbol"], "date": _py(t["entry_ts"]), "net_pct": _py(t["net_pct"]), "outcome": t["outcome"]}

    st_ = {"signals": len(trades), "closed": len(closed), "open_at_end": len(trades) - len(closed), "target": tg,
           "sl": sl_, "expired": sum(1 for t in closed if t["outcome"] == "expired"),
           "win_rate_target_pct": _py(tg / (tg + sl_) * 100) if tg + sl_ else None,
           "profitable_pct": _py(float((net > 0).mean() * 100)) if len(net) else None,
           "avg_net_pct": _py(net.mean()) if len(net) else None, "median_net_pct": _py(np.median(net)) if len(net) else None,
           "avg_holding_days": _py(np.mean([t["holding_days"] for t in closed])) if closed else None,
           "best": trade_ref(max(closed, key=lambda t: t["net_pct"])) if closed else None,
           "worst": trade_ref(min(closed, key=lambda t: t["net_pct"])) if closed else None,
           "taken": len(taken), "max_concurrent": peak}
    if curve is not None and len(curve):
        total = float(curve[-1] - 1) * 100
        st_.update(total_return_pct=_py(total), max_drawdown_pct=_py(_max_drawdown(curve)),
                   cagr_pct=_py(((curve[-1]) ** (365.0 / max(days, 1)) - 1) * 100) if curve[-1] > 0 else None)
    return st_


def run_backtest(cfg: dict | None = None, progress=None, should_stop=None, triggered_by: str = "") -> int:
    """Replay the signal rules over the last `bt_years` years for the whole universe; save and return the run id."""
    cfg = cfg or cfg_all(force=True)
    years = int(cfg["bt_years"])
    syms = list(universe_symbols())
    if cfg.get("bt_include_penny", True):
        syms = list(dict.fromkeys(syms + penny_symbols()))
    frames, errors = bt_load_history(syms + ["^NSEI"], years, cfg, progress, should_stop)
    bench = frames.pop("^NSEI", None)
    min_days = int(cfg["min_history_days"])
    skipped = {s: (errors.get(s) or "No data returned by Yahoo Finance") for s in syms if s not in frames}
    for s in [s for s, df in frames.items() if len(df) < min_days]:
        skipped[s] = f"Only {len(frames[s])} trading days of history (< {min_days})"
        frames.pop(s)
    if not frames:
        raise RuntimeError("No price history could be downloaded - check the internet connection and retry.")
    end_ts = max(df.index[-1] for df in frames.values())
    start_ts = end_ts - pd.DateOffset(years=years)
    if bench is not None and len(bench):
        cal = bench.index[(bench.index >= start_ts) & (bench.index <= end_ts)]
    else:
        cal = pd.DatetimeIndex(sorted({d for df in frames.values() for d in df.index if start_ts <= d <= end_ts}))
    cal_vals = cal.values
    feats: dict[str, dict] = {}
    excluded: list[dict] = []
    all_trades: dict[str, list[dict]] = {k: [] for k in BT_STRATEGIES}
    for n_done, (sym, df) in enumerate(frames.items(), start=1):
        if should_stop and should_stop():
            raise StopRequested()
        feats[sym] = F = bt_features(df, cfg)
        for strat in BT_STRATEGIES:
            if strat == "PENNY_tech" and not cfg.get("bt_include_penny", True):
                continue
            all_trades[strat].extend(bt_generate(sym, F, cfg, strat, start_ts, excluded))
        if progress and n_done % 10 == 0:
            progress(n_done, len(frames), f"Backtest: replaying signals {n_done}/{len(frames)}: {sym}")
    max_pos = max(int(cfg["bt_max_positions"]), 1)
    days = max((cal[-1] - cal[0]).days, 1) if len(cal) > 1 else 1
    stats: dict[str, dict] = {}
    curves: dict[str, list] = {}
    for strat, tr in all_trades.items():
        if not tr and (strat == "PENNY_tech" and not cfg.get("bt_include_penny", True)):
            continue
        peak = bt_select(tr, max_pos, end_ts)
        curve = bt_equity([t for t in tr if t["taken"]], frames, cal_vals, max_pos) if len(cal_vals) else None
        stats[strat] = {**bt_stats(tr, curve, days, peak), "label": BT_STRATEGIES[strat][1], "type": BT_STRATEGIES[strat][0]}
        if curve is not None:
            step = max(1, len(curve) // 400)
            curves[strat] = [[_py(d), round(float(v), 5)] for d, v in list(zip(cal, curve))[::step]] + \
                            [[_py(cal[-1]), round(float(curve[-1]), 5)]]
    nifty = None
    if bench is not None and len(cal) > 1:
        nb = bench["close"].reindex(cal).ffill()
        nifty = {"return_pct": _py((float(nb.iloc[-1]) / float(nb.iloc[0]) - 1) * 100),
                 "max_drawdown_pct": _py(_max_drawdown((nb / nb.iloc[0]).to_numpy())),
                 "curve": [[_py(d), round(float(v), 5)] for d, v in list((nb / nb.iloc[0]).items())[::max(1, len(nb) // 400)]]}
    notes = [
        "SHORT replays the exact live rules: close above SMA 30/50/200 and CAR Positive, the stop-loss method shown, "
        "target = Buy + risk x multiple, 30-trading-day expiry, one open signal per stock and the cool-off.",
        "LONG and PENNY are technical-only. ROE, debt/equity, growth, P/E and news are not available as-of past dates "
        "from the free data source, so those filters cannot be replayed without look-ahead bias. LONG here means 'close "
        "above SMA 200' with the real stop/targets; PENNY means price under the limit plus a volume spike.",
        "The minimum-score setting is not applied (it defaults to 0). Entry is the signal-day close, exactly like the live "
        "tracker; real fills usually differ. Same-day target and stop-loss: the stop-loss counts first.",
        f"Cost / slippage of {float(cfg['bt_cost_pct']):g}% is deducted from every trade. Portfolio view: each position is "
        f"1/{max_pos} of starting capital, at most {max_pos} open per strategy, no compounding.",
        "Survivorship bias: the universe is today's list, so stocks that were delisted or dropped out are missing, which "
        "flatters results. Data gaps: stocks with too little history are skipped (listed below).",
    ]
    glitchy = sorted({s for s, F in feats.items() if np.nanmax(np.abs(np.diff(F["close"]) / F["close"][:-1])) * 100
                      > float(cfg["glitch_move_pct"])}) if cfg.get("glitch_exclude_signals", True) else []
    if glitchy:
        by_sym: dict[str, int] = defaultdict(int)
        for x in excluded:
            by_sym[x["symbol"]] += 1
        notes.append(f"Data glitches: {len(glitchy)} stocks have a one-day move above {float(cfg['glitch_move_pct']):g}% in the "
                     "free price history (typically an unadjusted split or demerger: " + ", ".join(glitchy[:12])
                     + "). The live rule is applied: no signal within 252 trading days after the jump, and "
                     f"{len(excluded)} trades whose holding period contained one were dropped.")
    summary = {"strategies": stats, "nifty": nifty, "curves": curves, "notes": notes, "skipped": skipped,
               "data_through": _py(end_ts), "symbols_tested": len(frames), "glitch_symbols": glitchy,
               "excluded_trades": len(excluded)}
    params = {k: cfg[k] for k in ("bt_years", "bt_cost_pct", "bt_max_positions", "st_sl_pct", "st_rr", "atr_multiplier",
                                  "sl_min_risk_pct", "sl_max_risk_pct", "atr_period", "cooloff_days", "lt_sl_pct", "lt_t1_pct",
                                  "penny_price_max", "penny_vol_mult", "penny_sl_pct", "penny_target_pct", "st_expiry_days",
                                  "lt_expiry_days", "penny_expiry_days", "car_rising_days")}
    with session_scope() as s:
        run = BacktestRun(created_at=now_ist(), triggered_by=triggered_by[:120], years=years, start_date=cal[0].date() if len(cal) else None,
                          end_date=end_ts.date(), n_symbols=len(frames), params=json.dumps(params), summary=json.dumps(summary))
        s.add(run)
        s.flush()
        rid = run.id
        rows = [{"run_id": rid, "strategy": t["strategy"], "signal_type": t["signal_type"], "symbol": t["symbol"],
                 "entry_date": t["entry_ts"].date(), "exit_date": t["exit_ts"].date(), "entry": t["entry"], "sl": t["sl"],
                 "target": t["target"], "exit_price": t["exit_price"], "outcome": t["outcome"], "gross_pct": _py(t["gross_pct"]),
                 "net_pct": _py(t["net_pct"]), "holding_days": t["holding_days"], "score": t["score"],
                 "taken": bool(t["taken"]), "features": json.dumps({k: round(v, 4) for k, v in t["features"].items()})}
                for tr in all_trades.values() for t in tr]
        for j in range(0, len(rows), 2000):
            s.execute(insert(BacktestTrade), rows[j:j + 2000])
        old = [r for r in s.scalars(select(BacktestRun.id).order_by(BacktestRun.id.desc())).all()][BT_KEEP_RUNS:]
        if old:
            s.execute(delete(BacktestTrade).where(BacktestTrade.run_id.in_(old)))
            s.execute(delete(BacktestRun).where(BacktestRun.id.in_(old)))
    audit("backtest_run", f"run #{rid}: {years}y, {len(frames)} stocks, {sum(len(v) for v in all_trades.values())} signals",
          {"email": triggered_by})
    return rid


def backtest_runs_df() -> pd.DataFrame:
    return read_df(select(BacktestRun.id, BacktestRun.created_at, BacktestRun.years, BacktestRun.start_date,
                          BacktestRun.end_date, BacktestRun.n_symbols, BacktestRun.triggered_by)
                   .order_by(BacktestRun.id.desc()))


def get_backtest(run_id: int | None = None) -> dict | None:
    with session_scope() as s:
        run = s.get(BacktestRun, run_id) if run_id else s.scalars(select(BacktestRun).order_by(BacktestRun.id.desc())).first()
        if not run:
            return None
        try:
            return {"id": run.id, "created_at": run.created_at, "years": run.years, "start_date": run.start_date,
                    "end_date": run.end_date, "n_symbols": run.n_symbols, "params": json.loads(run.params or "{}"),
                    "summary": json.loads(run.summary or "{}")}
        except ValueError:
            return None


def backtest_trades_df(run_id: int, strategy: str | None = None) -> pd.DataFrame:
    q = select(BacktestTrade).where(BacktestTrade.run_id == run_id)
    if strategy:
        q = q.where(BacktestTrade.strategy == strategy)
    return read_df(q.order_by(BacktestTrade.entry_date))


def backtest_headline(cfg: dict | None = None) -> dict | None:
    """Short backtest summary for the login page (clearly a simulation, not live results)."""
    cfg = cfg or cfg_all()
    bt = get_backtest()
    if not bt:
        return None
    strat = "SHORT_atr" if cfg.get("sl_method") == "atr" else "SHORT_sma_pct"
    s = bt["summary"].get("strategies", {}).get(strat)
    if not s:
        return None
    nifty = bt["summary"].get("nifty") or {}
    return {"run_id": bt["id"], "years": bt["years"], "start": bt["start_date"], "end": bt["end_date"],
            "label": s.get("label"), "signals": s.get("signals"), "win_rate": s.get("win_rate_target_pct"),
            "avg_net": s.get("avg_net_pct"), "max_dd": s.get("max_drawdown_pct"), "total_return": s.get("total_return_pct"),
            "nifty_return": nifty.get("return_pct"), "cost": bt["params"].get("bt_cost_pct")}


# =====================================================================================================
# 16c. LEARNED SCORE WEIGHTS (explainable logistic regression on the backtest: "target hit before stop-loss")
# =====================================================================================================
def _logit_fit(X: np.ndarray, y: np.ndarray, l2: float = 5.0, iters: int = 40) -> tuple[np.ndarray, float]:
    """L2-regularised logistic regression by Newton / IRLS (tiny: 7 features). Returns (weights, intercept)."""
    n, d = X.shape
    A = np.hstack([X, np.ones((n, 1))])
    w = np.zeros(d + 1)
    pen = np.diag([l2] * d + [0.0])  # the intercept is not penalised
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(A @ w, -30, 30)))
        grad = A.T @ (y - p) - pen @ w
        hess = (A * (p * (1 - p))[:, None]).T @ A + pen + 1e-9 * np.eye(d + 1)
        step = np.linalg.solve(hess, grad)
        w += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return w[:d], float(w[d])


def _auc(score: np.ndarray, y: np.ndarray) -> float | None:
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    ranks = pd.Series(np.concatenate([pos, neg])).rank().to_numpy()
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def learn_tech_weights(run_id: int | None = None, strategy: str = "SHORT_sma_pct", test_frac: float = 0.3,
                       blend: float = 0.5) -> dict:
    """Fit technical sub-score weights on the earlier part of a backtest and test them on the later part.

    Only the technical score can be learned: fundamentals and news are not available as-of past dates, so the top-level
    50 / 30 / 20 split cannot be tested and is left alone. Suggested weights = `blend` x learned + (1-blend) x original,
    which keeps the result explainable and guards against over-fitting."""
    bt = get_backtest(run_id)
    if not bt:
        return {"error": "No backtest has been run yet."}
    tr = backtest_trades_df(bt["id"], strategy)
    tr = tr[tr["outcome"].isin(["target", "sl"]) & tr["features"].astype(bool)].sort_values("entry_date").reset_index(drop=True)
    if len(tr) < 200:
        return {"error": f"Only {len(tr)} closed trades - at least 200 are needed for a reliable fit."}
    names = list(TECH_BASE_WEIGHTS)
    X = np.array([[json.loads(f)[k] for k in names] for f in tr["features"]], dtype=float)
    y = (tr["outcome"] == "target").to_numpy(float)
    cut = int(len(tr) * (1 - test_frac))
    coef, _b = _logit_fit(X[:cut], y[:cut])
    raw = np.clip(coef, 0, None)
    if raw.sum() <= 0:
        return {"error": "The fit found no technical component that helps (all coefficients <= 0); weights unchanged."}
    fixed = np.array([TECH_BASE_WEIGHTS[k] for k in names])
    learned = raw / raw.sum() * 100
    suggested = (1 - blend) * fixed + blend * learned
    tests = {}
    for label, w in (("Original weights", fixed), ("Suggested weights", suggested), ("Fully learned", learned)):
        row = {}
        for part, sl_ in (("test", slice(cut, None)), ("train", slice(0, cut))):
            s_, yy = X[sl_] @ w, y[sl_]
            row[f"{part}_auc"] = _auc(s_, yy)
            for q in (30, 50):
                thr = np.percentile(s_, 100 - q)
                top = s_ >= thr
                row[f"{part}_top{q}_win"] = float(yy[top].mean() * 100) if top.any() else None
            row[f"{part}_n"] = int(len(yy))
        tests[label] = row
    base = {"train_win": float(y[:cut].mean() * 100), "test_win": float(y[cut:].mean() * 100)}
    return {"run_id": bt["id"], "strategy": strategy, "n_trades": int(len(tr)), "train_n": cut, "test_n": int(len(tr) - cut),
            "train_period": f"{fdate(tr['entry_date'].iloc[0])} → {fdate(tr['entry_date'].iloc[cut - 1])}",
            "test_period": f"{fdate(tr['entry_date'].iloc[cut])} → {fdate(tr['entry_date'].iloc[-1])}",
            "names": names, "fixed": {k: float(v) for k, v in zip(names, fixed.round(2))},
            "learned": {k: float(v) for k, v in zip(names, learned.round(2))},
            "suggested": {k: float(v) for k, v in zip(names, suggested.round(2))},
            "coef": {k: float(v) + 0.0 for k, v in zip(names, coef.round(3))},
            "clipped": [k for k, c in zip(names, coef) if c <= 0], "tests": tests, "baseline": base, "blend": blend}


# =====================================================================================================
# 17. STREAMLIT: COOKIES / DEVICE ID / SESSION
# =====================================================================================================
COOKIE_DEVICE, COOKIE_AUTH, _COOKIE_QUEUE = "car_device_id", "car_auth", "_cookie_queue"
PAGES: dict[str, object] = {}  # page key -> st.Page (filled on every run by streamlit_main)


def get_cookie(name: str) -> str | None:
    try:
        val = st.context.cookies.get(name)
    except Exception:
        return None
    return urllib.parse.unquote(val) if val else None


def queue_cookie(name: str, value: str, days: float) -> None:
    q = st.session_state.setdefault(_COOKIE_QUEUE, [])
    q[:] = [c for c in q if c[0] != name]
    q.append((name, value or "", int(days * 86400)))


def delete_cookie(name: str) -> None:
    queue_cookie(name, "", 0)


def flush_cookies() -> None:
    """Write queued cookies to the browser with a tiny same-origin script (no rerun race)."""
    q = st.session_state.get(_COOKIE_QUEUE)
    if not q:
        return
    st.session_state[_COOKIE_QUEUE] = []
    script = ("<script>(function(){var items=" + json.dumps(q) + ";var doc;"
              "try{doc=window.parent.document;void doc.cookie;}catch(e){doc=document;}"
              "var sec='';try{if(window.parent.location.protocol==='https:'){sec='; Secure';}}catch(e){}"
              "items.forEach(function(c){doc.cookie=c[0]+'='+encodeURIComponent(c[1])+'; path=/; max-age='+c[2]"
              "+'; SameSite=Lax'+sec;});})();</script>")
    components.html(script, height=0)


def get_device_id() -> str:
    did = st.session_state.get("device_id")
    if did:
        return did
    did = get_cookie(COOKIE_DEVICE)
    if not (did and re.fullmatch(r"[0-9a-f]{32}", did)):
        did = uuid.uuid4().hex
        queue_cookie(COOKIE_DEVICE, did, 3650)
    st.session_state["device_id"] = did
    return did


def _headers():
    try:
        return st.context.headers
    except Exception:
        return {}


def get_client_ip() -> str:
    headers = _headers()
    for key in ("X-Forwarded-For", "X-Real-Ip", "CF-Connecting-IP", "True-Client-Ip"):
        try:
            val = headers.get(key)
        except Exception:
            val = None
        if val:
            ip = str(val).split(",")[0].strip()
            if ip:
                return ip[:64]
    try:
        ip = getattr(st.context, "ip_address", None)
    except Exception:
        ip = None
    return str(ip or "unknown")[:64]


def get_user_agent() -> str:
    try:
        return str(_headers().get("User-Agent") or "")[:300]
    except Exception:
        return ""


def login_user(user: dict, remember: bool) -> None:
    st.session_state["user_id"] = user["id"]
    st.session_state["token_version"] = user["token_version"]
    st.session_state.pop("_logged_out", None)
    if remember:
        days = int(cfg_get("remember_days", 30) or 30)
        queue_cookie(COOKIE_AUTH, make_remember_token(user, days), days)
    else:
        delete_cookie(COOKIE_AUTH)


def refresh_token_cookie(user: dict) -> None:
    st.session_state["token_version"] = user["token_version"]
    days = int(cfg_get("remember_days", 30) or 30)
    queue_cookie(COOKIE_AUTH, make_remember_token(user, days), days)


def logout_user() -> None:
    keep = {"device_id", _COOKIE_QUEUE}
    for key in list(st.session_state.keys()):
        if key not in keep:
            del st.session_state[key]
    st.session_state["_logged_out"] = True
    delete_cookie(COOKIE_AUTH)


def current_user() -> dict | None:
    """The logged-in user, fresh from the DB on every run, or None."""
    uid = st.session_state.get("user_id")
    if uid:
        user = load_user(uid)
        if user and not user["is_blocked"] and user["token_version"] == st.session_state.get("token_version"):
            if time.time() - st.session_state.get("_last_touch", 0) > 300:
                touch_user(uid)
                st.session_state["_last_touch"] = time.time()
            return user
        for key in ("user_id", "token_version", "_user", "_last_touch"):
            st.session_state.pop(key, None)
        delete_cookie(COOKIE_AUTH)
        if user and user["is_blocked"]:
            st.session_state["_flash"] = ("error", "Your account has been blocked. Contact admin.")
        elif user:
            st.session_state["_flash"] = ("info", "You were logged out. Please log in again.")
        return None
    if st.session_state.get("_logged_out"):
        return None
    token = get_cookie(COOKIE_AUTH)
    if not token:
        return None
    parsed = parse_remember_token(token)
    if parsed:
        uid, version = parsed
        user = load_user(uid)
        if user and not user["is_blocked"] and user["token_version"] == version:
            st.session_state.update(user_id=uid, token_version=version, _last_touch=time.time())
            record_cookie_login(uid, get_device_id(), get_client_ip(), get_user_agent())
            return user
    delete_cookie(COOKIE_AUTH)
    st.session_state["_logged_out"] = True
    return None


# =====================================================================================================
# 18. CACHED DATA FOR THE PAGES (cache keys include the engine data version)
# =====================================================================================================
FUND_COLS = ["market_cap", "pe", "pb", "eps", "roe", "de", "revenue_growth", "earnings_growth", "dividend_yield",
             "book_value", "revenue_cagr_3y", "profit_growth", "industry", "fetched_on"]


@st.cache_data(ttl=600, show_spinner=False)
def _c_snapshot(ver: str) -> pd.DataFrame:
    df = read_df(select(Snapshot))
    if df.empty:
        return df
    f = fundamentals_df()
    if not f.empty:
        df = df.merge(f[["symbol"] + FUND_COLS], on="symbol", how="left")
    else:
        for c in FUND_COLS:
            df[c] = None
    for c in FUND_COLS[:-2]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["mcap_cr"] = df["market_cap"] / 1e7
    return df


@st.cache_data(ttl=600, show_spinner=False)
def _c_signals(ver: str) -> pd.DataFrame:
    return signals_df()


@st.cache_data(ttl=600, show_spinner=False)
def _c_tracker(ver: str) -> pd.DataFrame:
    return tracker_df()


@st.cache_data(ttl=600, show_spinner=False)
def _c_badges(ver: str) -> dict:
    return event_badges()


@st.cache_data(ttl=600, show_spinner=False)
def _c_news_stats(ver: str, days: int) -> dict:
    return symbol_news_stats(days)


@st.cache_data(ttl=300, show_spinner=False)
def _c_prices(ver: str, symbol: str) -> pd.DataFrame:
    return load_prices(symbol)


@st.cache_data(ttl=300, show_spinner=False)
def _c_latest_news(ver: str, limit: int, only_matched: bool) -> pd.DataFrame:
    return latest_news_df(limit, only_matched)


@st.cache_data(ttl=600, show_spinner=False)
def _c_index_cards(ver: str) -> list[dict]:
    out = []
    for sym, name in INDEX_SYMBOLS.items():
        df = load_prices(sym)
        if len(df) >= 2:
            last, prev = float(df["close"].iloc[-1]), float(df["close"].iloc[-2])
            out.append({"symbol": sym, "name": name, "close": last, "chg": (last / prev - 1) * 100,
                        "as_of": df.index[-1].date(), "spark": df["close"].tail(60).tolist()})
    return out


@st.cache_data(ttl=600, show_spinner=False)
def _c_symbol_options(ver: str) -> list[tuple[str, str]]:
    meta = meta_map()
    for r in read_df(select(Snapshot.symbol, Snapshot.name)).itertuples(index=False):
        meta.setdefault(r.symbol, (r.name or r.symbol, ""))
    return sorted(((s, v[0]) for s, v in meta.items()), key=lambda x: x[0])


@st.cache_data(ttl=600, show_spinner=False)
def _c_suppressed(ver: str, d) -> pd.DataFrame:
    return suppressed_df(d)


def v_suppressed(d) -> pd.DataFrame:
    return _c_suppressed(data_version(), d)


def v_snapshot() -> pd.DataFrame:
    return _c_snapshot(data_version())


def v_signals() -> pd.DataFrame:
    return _c_signals(data_version())


def v_tracker() -> pd.DataFrame:
    return _c_tracker(data_version())


def v_badges() -> dict:
    return _c_badges(data_version())


def v_news_stats(days: int = 7) -> dict:
    return _c_news_stats(data_version(), int(days))


def v_prices(symbol: str) -> pd.DataFrame:
    return _c_prices(data_version(), symbol)


def v_latest_news(limit: int = 15, only_matched: bool = True) -> pd.DataFrame:
    return _c_latest_news(data_version(), limit, only_matched)


def v_index_cards() -> list[dict]:
    return _c_index_cards(data_version())


def v_symbol_options() -> list[tuple[str, str]]:
    return _c_symbol_options(data_version())


def v_clear() -> None:
    st.cache_data.clear()


# =====================================================================================================
# 19. UI HELPERS (theme CSS, brand sidebar, footer, cards, badges, access guard, engine panel)
# =====================================================================================================
CSS = """
<style>
:root { --muted:#8B949E; --card:#141A22; --border:#263041; }
.block-container { padding-top: 1.4rem; padding-bottom: 1.5rem; max-width: 1450px; }
.car-title { font-size: 1.65rem; font-weight: 800; margin: 0 0 .1rem 0; line-height: 1.25; }
.car-sub { color: var(--muted); font-size: .92rem; margin-bottom: .9rem; }
.car-brand { padding: 2px 2px 8px 2px; }
.car-brand .t { font-size: 1.06rem; font-weight: 800; line-height: 1.25; }
.car-brand .s { font-size: .82rem; color: var(--muted); margin-top: 2px; }
.car-brand .s b { color: #C9D1D9; }
.nav-h { color: var(--muted); font-size: .7rem; text-transform: uppercase; letter-spacing: .6px; margin: 10px 0 2px 4px; }
.car-card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; margin-bottom: 12px; }
.car-stat .l { color: var(--muted); font-size: .74rem; text-transform: uppercase; letter-spacing: .5px; }
.car-stat .v { font-size: 1.42rem; font-weight: 800; margin-top: 2px; line-height: 1.2; color: #E6EDF3; }
.car-stat .d { font-size: .82rem; margin-top: 3px; color: var(--muted); }
.up { color: #4ADE80 !important; } .down { color: #F87171 !important; } .muted { color: var(--muted); }
.badge { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: .72rem; font-weight: 650;
         margin: 2px 4px 2px 0; border: 1px solid transparent; white-space: nowrap; }
.b-green { background: rgba(34,197,94,.14); color: #4ADE80; border-color: rgba(34,197,94,.35); }
.b-red { background: rgba(239,68,68,.14); color: #F87171; border-color: rgba(239,68,68,.35); }
.b-amber { background: rgba(245,158,11,.14); color: #FBBF24; border-color: rgba(245,158,11,.35); }
.b-blue { background: rgba(59,130,246,.14); color: #60A5FA; border-color: rgba(59,130,246,.35); }
.b-purple { background: rgba(168,85,247,.14); color: #C084FC; border-color: rgba(168,85,247,.35); }
.b-gray { background: rgba(139,148,158,.12); color: #C9D1D9; border-color: rgba(139,148,158,.3); }
.sig-card .head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.sig-card .sym { font-size: 1.12rem; font-weight: 800; color: #E6EDF3; }
.sig-card .name { color: var(--muted); font-size: .82rem; margin-left: 6px; }
.sig-card .grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px 12px; margin-top: 10px; }
.sig-card .k { color: var(--muted); font-size: .7rem; text-transform: uppercase; letter-spacing: .4px; }
.sig-card .v { font-weight: 750; font-size: .98rem; color: #E6EDF3; }
.sig-card .meta { color: var(--muted); font-size: .8rem; margin-top: 8px; }
.sig-card .why { color: #C9D1D9; font-size: .8rem; margin-top: 6px; }
.step { border-radius: 14px; padding: 12px 14px; border: 1px solid var(--border); background: var(--card);
        min-height: 128px; margin-bottom: 10px; color: #E6EDF3; }
.step.done { border-color: rgba(34,197,94,.45); }
.step.current { border-color: rgba(245,158,11,.75); box-shadow: 0 0 0 1px rgba(245,158,11,.35) inset; }
.step.locked { opacity: .55; }
.step .n { font-size: .72rem; color: var(--muted); text-transform: uppercase; letter-spacing: .5px; }
.step .p { font-size: 1.25rem; font-weight: 800; margin: 2px 0; }
.step .t { font-size: .8rem; color: #C9D1D9; }
.news-item { padding: 8px 0; border-bottom: 1px solid var(--border); }
.news-item:last-child { border-bottom: none; }
.news-item a { color: #E6EDF3; text-decoration: none; font-weight: 600; }
.news-item a:hover { text-decoration: underline; }
.news-item .m { color: var(--muted); font-size: .76rem; margin-top: 2px; }
.car-footer { margin-top: 2.2rem; padding: 14px 6px 4px; border-top: 1px solid var(--border); color: var(--muted);
              font-size: .76rem; line-height: 1.55; text-align: center; }
.car-footer b { color: #C9D1D9; }
div[data-testid="stElementContainer"]:has(iframe[height="0"]),
.element-container:has(iframe[height="0"]) { position: absolute; width: 0; height: 0; overflow: hidden; }
@media (max-width: 640px) {
  .block-container { padding-left: .7rem; padding-right: .7rem; padding-top: 1rem; }
  .car-title { font-size: 1.3rem; }
  .sig-card .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .car-stat .v { font-size: 1.15rem; }
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def num(v, d: int = 2) -> str:
    x = _num(v)
    return f"{x:,.{d}f}" if x is not None else "N/A"


def inr(v, d: int = 2) -> str:
    x = _num(v)
    return f"₹{x:,.{d}f}" if x is not None else "N/A"


def pct(v, d: int = 1, sign: bool = True) -> str:
    x = _num(v)
    if x is None:
        return "N/A"
    return f"{x:+.{d}f}%" if sign else f"{x:.{d}f}%"


def crore(v) -> str:
    x = _num(v)
    return f"₹{x:,.0f} Cr" if x is not None else "N/A"


def fdate(v) -> str:
    if v is None or (not isinstance(v, (date, datetime)) and pd.isna(v)):
        return "N/A"
    try:
        return pd.Timestamp(v).strftime("%d %b %Y")
    except Exception:
        return str(v)


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def badge(text: str, kind: str = "gray") -> str:
    return f'<span class="badge b-{kind}">{esc(text)}</span>'


def score_kind(score) -> str:
    s = _num(score)
    return "gray" if s is None else "green" if s >= 70 else "amber" if s >= 50 else "red"


def sentiment_badge(score) -> str:
    s = _num(score)
    if s is None:
        return badge("News N/A", "gray")
    return badge(f"📰 {s:+.1f}", "green" if s >= 2 else "red" if s <= -2 else "gray")


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f'<div class="car-title">{esc(title)}</div>'
                + (f'<div class="car-sub">{esc(subtitle)}</div>' if subtitle else ""), unsafe_allow_html=True)


def stat_card(label: str, value, sub: str | None = None, kind: str | None = None) -> None:
    cls = f" {kind}" if kind else ""
    st.markdown(f'<div class="car-card car-stat"><div class="l">{esc(label)}</div><div class="v{cls}">{esc(value)}</div>'
                + (f'<div class="d">{sub}</div>' if sub else "") + "</div>", unsafe_allow_html=True)


def educational_note() -> None:
    st.caption("📘 Educational Signals from a rules-based screener — not investment advice. "
               "Always do your own research and manage risk.")


def page_link_to(key: str, label: str, icon: str | None = None) -> None:
    page = PAGES.get(key)
    if page is not None:
        st.page_link(page, label=label, icon=icon)


def flash() -> None:
    msg = st.session_state.pop("_flash", None)
    if msg:
        kind, text = msg
        getattr(st, kind if kind in ("success", "info", "warning", "error") else "info")(text)


def announcements() -> None:
    try:
        with session_scope() as s:
            items = [(a.level, a.message) for a in s.scalars(select(Announcement).where(
                Announcement.is_active.is_(True)).order_by(Announcement.id.desc()).limit(3)).all()]
    except Exception:
        items = []
    for level, message in items:
        {"success": st.success, "warning": st.warning, "error": st.error}.get(level, st.info)(f"📣 {message}")


def footer() -> None:
    cfg = cfg_all()
    st.markdown(f'<div class="car-footer"><b>{esc(cfg["brand_name"])}</b> · by <b>{esc(cfg["owner_name"])}</b><br>'
                f'{esc(cfg["disclaimer"])}<br><span>© {now_ist().year} {esc(cfg["owner_name"])} · Data: Yahoo Finance, '
                f'NSE, BSE, SEBI and public news feeds (may be delayed or incomplete).</span></div>',
                unsafe_allow_html=True)


def logo_path() -> Path | None:
    name = cfg_get("logo_file", "")
    if name:
        p = UPLOAD_DIR / name
        if p.exists():
            return p
    return None


def brand_block(center: bool = False) -> None:
    cfg = cfg_all()
    logo = logo_path()
    if logo:
        st.image(str(logo), width=140)
    align = "text-align:center;" if center else ""
    st.markdown(f'<div class="car-brand" style="{align}"><div class="t">📈 {esc(cfg["brand_name"])}</div>'
                f'<div class="s">by <b>{esc(cfg["owner_name"])}</b></div></div>', unsafe_allow_html=True)


def guard(page_key: str) -> dict | None:
    """Server-side permission check at the top of every page."""
    uid = st.session_state.get("user_id")
    fresh = load_user(uid) if uid else None
    if not fresh or fresh["is_blocked"]:
        st.warning("Please log in to continue.")
        return None
    synced = st.session_state.get("_user")
    user = synced if synced and synced.get("id") == fresh["id"] else fresh
    if not can_access(fresh["role"], page_key):
        st.error("🔒 This page is available to subscribers only.")
        page_link_to("subscribe", "View subscription plans", "💳")
        return None
    return user


def sidebar(user: dict, sections: dict[str, list]) -> None:
    cfg = cfg_all()
    with st.sidebar:
        brand_block()
        role = user["role"]
        kind = {"admin": "purple", "sub_admin": "blue", "paid": "green", "free": "gray"}.get(role, "gray")
        sub = user.get("subscription") or {}
        plan_txt = ""
        if role == "paid" and sub.get("active"):
            plan_txt = f"Valid till {fdate(sub.get('end'))} · {sub.get('days_left', 0)} trading day(s) left"
        elif role == "paid" and user.get("comp_paid"):
            plan_txt = "Complimentary access"
        elif role == "free":
            plan_txt = "Upgrade to unlock all signal pages"
        st.markdown(f'<div class="car-card" style="padding:10px 12px;margin-top:4px;">'
                    f'<div style="font-weight:700;font-size:.92rem;">{esc(user["name"])}</div>'
                    f'<div class="muted" style="font-size:.76rem;overflow-wrap:anywhere;">{esc(user["email"])}</div>'
                    f'<div style="margin-top:6px;">{badge(ROLE_LABELS.get(role, role), kind)}</div>'
                    + (f'<div class="muted" style="font-size:.74rem;margin-top:4px;">{esc(plan_txt)}</div>' if plan_txt else "")
                    + "</div>", unsafe_allow_html=True)
        for section, pages in sections.items():
            if pages:
                st.markdown(f'<div class="nav-h">{esc(section)}</div>', unsafe_allow_html=True)
                for p in pages:
                    st.page_link(p, label=p.title, icon=p.icon)
        st.divider()
        account_popover(user)
        st.button("🚪 Log out", on_click=logout_user, key="logout_btn")
        if cfg.get("support_contact"):
            st.caption(f"Support: {cfg['support_contact']}")


def account_popover(user: dict) -> None:
    with st.popover("👤 My account"):
        st.caption(user["email"])
        with st.form("change_pw_form", clear_on_submit=True):
            old = st.text_input("Current password", type="password")
            new = st.text_input("New password", type="password", help="8-64 characters, letters and numbers")
            new2 = st.text_input("Confirm new password", type="password")
            if st.form_submit_button("Change password"):
                if new != new2:
                    st.error("New passwords do not match.")
                else:
                    try:
                        refresh_token_cookie(change_password(user["id"], old, new))
                        st.success("Password changed. Other devices were logged out.")
                    except AuthError as exc:
                        st.error(str(exc))
        if st.button("Log out of all other devices", key="logout_all_btn"):
            updated = logout_everywhere(user["id"])
            if updated:
                refresh_token_cookie(updated)
                st.success("All other sessions were logged out.")


def force_password_change(user: dict) -> None:
    page_header("🔑 Set a new password", "Your password was reset by the admin. Please choose a new one to continue.")
    with st.form("force_pw_form"):
        old = st.text_input("Temporary password", type="password")
        new = st.text_input("New password", type="password", help="8-64 characters, letters and numbers")
        new2 = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Save new password", type="primary"):
            if new != new2:
                st.error("New passwords do not match.")
            else:
                try:
                    refresh_token_cookie(change_password(user["id"], old, new))
                    st.session_state["_flash"] = ("success", "Password updated.")
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))


def download_buttons(df: pd.DataFrame, base_name: str, key: str, sheets: dict | None = None) -> None:
    stamp = now_ist().strftime("%Y%m%d_%H%M")
    c1, c2, _ = st.columns([1, 1, 3])
    with c1:
        st.download_button("📥 Excel", data=to_excel(sheets or {base_name: df}), file_name=f"{base_name}_{stamp}.xlsx",
                           key=f"xl_{key}", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with c2:
        st.download_button("📄 CSV", data=to_csv(df), file_name=f"{base_name}_{stamp}.csv", mime="text/csv",
                           key=f"csv_{key}")


def run_status_line(run) -> None:
    if run is None:
        st.info("The engine has not run yet.")
        return
    kind = {"success": "success", "partial": "warning", "stopped": "warning", "failed": "error",
            "abandoned": "warning"}.get(run.status, "info")
    when = run.finished_at or run.started_at
    getattr(st, kind)(f"Last run #{run.id} · {JOB_LABELS.get(run.job, run.job)} · **{run.status}** · "
                      f"{when:%d %b %Y %H:%M} IST · by {run.triggered_by}")


def run_details_expander(run, title: str = "Run log: skipped / failed stocks") -> None:
    if run is None:
        return
    details = run_details(run.id)
    rows = (details.get("skipped") or []) + (details.get("failures") or [])
    with st.expander(f"{title} ({len(rows)})"):
        notes = details.get("notes") or []
        if notes:
            st.markdown("\n".join(f"- {esc(n)}" for n in notes[:12]))
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True)
        else:
            st.caption("Nothing was skipped or failed.")


def engine_panel(user: dict, key: str, job: str = "daily", start_label: str = "▶ Start Scan",
                 allow_start: bool = True, disabled_reason: str = "") -> None:
    running = get_running()
    if running:
        _running_fragment(user, key, running.id)
        return
    c1, c2 = st.columns([1, 3])
    with c1:
        clicked = st.button(start_label, type="primary", key=f"start_{key}", disabled=not allow_start,
                            help=disabled_reason or None)
    with c2:
        if disabled_reason and not allow_start:
            st.caption(disabled_reason)
    if clicked:
        ok, msg, _rid = start_job(job, user["email"])
        if ok:
            st.toast(msg)
            st.rerun()
        else:
            st.warning(msg)
    run_status_line(last_finished())


def _running_fragment(user: dict, key: str, run_id: int) -> None:
    @st.fragment(run_every=1.5)
    def _poll():
        r = get_run(run_id)
        if r is None or r.status != "running":
            st.cache_data.clear()
            st.rerun()
            return
        frac = (r.processed or 0) / r.total if r.total else 0.0
        st.progress(min(max(frac, 0.0), 1.0), text=r.current_item or "Working…")
        c1, c2 = st.columns([1, 4])
        with c1:
            if user["role"] == "admin" or r.triggered_by == user["email"]:
                if r.stop_requested:
                    st.button("Stopping…", disabled=True, key=f"stopping_{key}")
                elif st.button("⏹ Stop", key=f"stop_{key}"):
                    request_stop(r.id)
                    st.toast("Stop requested — the engine stops after the current batch.")
        with c2:
            st.caption(f"Run #{r.id} · {JOB_LABELS.get(r.job, r.job)} · started {r.started_at:%d %b %H:%M:%S} by "
                       f"{r.triggered_by}. You can leave this page; the run continues in the background.")

    _poll()


def signal_card(row: dict, badges_html: str = "", qty_text: str = "") -> str:
    t2 = row.get("target2")
    target_cells = (f'<div><div class="k">Target</div><div class="v up">{inr(row.get("target1"))}</div></div>'
                    if not _ok(t2) else
                    f'<div><div class="k">T1 / T2</div><div class="v up">{inr(row.get("target1"), 1)} / {inr(t2, 1)}</div></div>')
    meta = (f'P/E {num(row.get("pe"), 1)} · ROE {pct(row.get("roe"), 1, False)} · D/E {num(row.get("de"))} · '
            f'Mcap {crore(row.get("mcap_cr"))} · {esc(row.get("sector") or "")}')
    return (f'<div class="car-card sig-card"><div class="head"><div><span class="sym">{esc(row.get("symbol"))}</span>'
            f'<span class="name">{esc(row.get("name") or "")}</span></div>'
            f'<div>{badge("Score " + num(row.get("score"), 0), score_kind(row.get("score")))}'
            f'{badge(TYPE_LABELS.get(row.get("signal_type"), str(row.get("signal_type"))), "blue")}</div></div>'
            f'<div class="grid"><div><div class="k">Buy</div><div class="v">{inr(row.get("entry"))}</div></div>'
            f'<div><div class="k">Stop-loss</div><div class="v down">{inr(row.get("sl"))}</div></div>{target_cells}'
            f'<div><div class="k">Risk</div><div class="v">{pct(row.get("risk_pct"), 1, False)}</div></div>'
            f'<div><div class="k">Signal date</div><div class="v">{fdate(row.get("signal_date"))}</div></div></div>'
            f'<div class="meta">{meta}</div>' + (f'<div class="meta">{esc(qty_text)}</div>' if qty_text else "")
            + f'<div style="margin-top:6px;">{badges_html}</div><div class="why">{esc(row.get("reason") or "")}</div></div>')


def _chart_layout(fig: go.Figure, height: int = 300) -> go.Figure:
    fig.update_layout(template="plotly_dark", height=height, margin=dict(l=10, r=10, t=30, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


# =====================================================================================================
# 20. PAGES: LOGIN, DASHBOARD, SCAN, BUY LEVELS, STOCK DETAIL, PENNY, TRACKER, SUBSCRIBE
# =====================================================================================================
def page_login() -> None:
    cfg = cfg_all()
    _, mid, _ = st.columns([1, 1.7, 1])
    with mid:
        brand_block(center=True)
        st.markdown('<div class="car-sub" style="text-align:center;">NSE breakout screener · CAR trend line · '
                    'buy levels · transparent target tracker</div>', unsafe_allow_html=True)
        flash()
        stats = public_stats()
        if stats["total"]:
            c1, c2, c3 = st.columns(3)
            with c1:
                stat_card("Signals tracked", f"{stats['total']:,}")
            with c2:
                wr_value, wr_note = win_rate_text(stats, cfg)
                stat_card("Win rate · live tracker", wr_value, wr_note)
            with c3:
                stat_card("Avg return · live", pct(stats["avg_return"]), "open signals at current price")
        bt = backtest_headline(cfg)
        if bt:
            b1, b2, b3 = st.columns(3)
            with b1:
                stat_card("Backtest · simulation", f"{bt['signals']:,} signals",
                          f"{fdate(bt['start'])} – {fdate(bt['end'])} ({bt['years']} yrs)")
            with b2:
                stat_card("Backtest win rate", pct(bt["win_rate"], 0, False) if bt["win_rate"] is not None else "N/A",
                          "target hit before stop-loss")
            with b3:
                stat_card("Backtest avg return", pct(bt["avg_net"]), f"after {bt['cost']:g}% costs · Nifty {pct(bt['nifty_return'], 0)}")
            st.caption("Backtest = historical simulation of the same rules on past data (not real trading, not live "
                       "results; current stock list, so survivorship bias applies). Live tracker = signals generated "
                       "since launch.")
        tab_in, tab_up = st.tabs(["🔐 Log in", "📝 Create account"])
        with tab_in:
            with st.form("login_form"):
                email = st.text_input("Email", key="li_email", autocomplete="email")
                password = st.text_input("Password", type="password", key="li_pw", autocomplete="current-password")
                remember = st.checkbox("Remember me on this device", value=True, key="li_remember")
                submitted = st.form_submit_button("Log in", type="primary")
            if submitted:
                try:
                    login_user(auth_login(email, password, get_device_id(), get_client_ip(), get_user_agent()), remember)
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))
            contact = cfg.get("support_contact")
            st.caption("Forgot your password? Ask the admin to reset it" + (f" ({contact})." if contact else "."))
        with tab_up:
            with st.form("signup_form"):
                name = st.text_input("Full name", key="su_name")
                email2 = st.text_input("Email", key="su_email", autocomplete="email")
                phone = st.text_input("Mobile number (optional)", key="su_phone")
                pw1 = st.text_input("Password", type="password", key="su_pw1",
                                    help="8-64 characters with letters and numbers")
                pw2 = st.text_input("Confirm password", type="password", key="su_pw2")
                agree = st.checkbox("I understand these are educational screener signals, not investment advice.",
                                    key="su_agree")
                created = st.form_submit_button("Create account", type="primary")
            if created:
                if not agree:
                    st.error("Please tick the educational-use acknowledgement to continue.")
                elif pw1 != pw2:
                    st.error("Passwords do not match.")
                else:
                    try:
                        user = auth_signup(email2, pw1, name, phone, get_device_id(), get_client_ip(), get_user_agent())
                        login_user(user, True)
                        st.session_state["_flash"] = (
                            ("success", "Welcome! You are the first user, so your account is the ADMIN. "
                                        "Start by running the engine from Admin → Jobs & logs.")
                            if user["role"] == "admin" else ("success", "Account created. Welcome!"))
                        st.rerun()
                    except AuthError as exc:
                        st.error(str(exc))


def _spark(values: list[float], up: bool) -> go.Figure:
    fig = go.Figure(go.Scatter(y=values, mode="lines", line=dict(width=2, color="#22C55E" if up else "#EF4444"),
                               hoverinfo="skip"))
    fig.update_layout(height=60, margin=dict(l=0, r=0, t=0, b=0), xaxis=dict(visible=False), yaxis=dict(visible=False),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", showlegend=False)
    return fig


def page_dashboard() -> None:
    user = guard("dashboard")
    if not user:
        return
    phases = {"open": ("Market open", "green"), "pre-open": ("Pre-open", "amber"), "closing": ("Closing", "amber"),
              "closed": ("Market closed", "gray"), "holiday": ("Holiday / weekend", "gray")}
    phase, kind = phases.get(market_phase(), ("", "gray"))
    page_header("📊 Market Dashboard", "End-of-day overview of the scanner universe")
    st.markdown(badge(phase, kind), unsafe_allow_html=True)
    stale_warning()
    if user["role"] == "admin":
        data_health_panel(cfg_all())
    snap = v_snapshot()
    if snap.empty:
        st.info("No scan data yet. Run the engine from **Admin → Jobs & logs** (or **Start Scan** on the Scan page). "
                "The first run takes a few minutes.")
        if user["role"] == "admin":
            page_link_to("admin", "Open Admin", "🛠")
        return
    idx = v_index_cards()
    if idx:
        for col, it in zip(st.columns(len(idx)), idx):
            with col:
                up = it["chg"] >= 0
                stat_card(it["name"], num(it["close"]),
                          f'<span class="{"up" if up else "down"}">{pct(it["chg"], 2)}</span> · {it["as_of"]:%d %b}')
                st.plotly_chart(_spark(it["spark"], up), config={"displayModeBar": False}, key=f"spark_{it['symbol']}")
    uni = snap[snap["bucket"] == "universe"]
    n = max(len(uni), 1)
    sigs = v_signals()
    latest = sigs["signal_date"].max() if not sigs.empty else None
    today_sigs = sigs[sigs["signal_date"] == latest] if latest is not None else sigs.head(0)
    counts = today_sigs["signal_type"].value_counts().to_dict()
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        stat_card("Positive Breakouts", int(uni["breakout"].sum()), f"of {len(uni)} stocks scanned")
    with c2:
        stat_card("Above SMA 200", f"{uni['above200'].sum() / n * 100:.0f}%", "long-term breadth")
    with c3:
        stat_card("Above SMA 50", f"{uni['above50'].sum() / n * 100:.0f}%", "medium-term breadth")
    with c4:
        stat_card("Latest signals", int(len(today_sigs)),
                  f"{fdate(latest)} · S {counts.get('SHORT', 0)} · L {counts.get('LONG', 0)} · P {counts.get('PENNY', 0)}")
    as_of = snap["as_of"].dropna().max() if snap["as_of"].notna().any() else None
    st.caption(f"Data as of {fdate(as_of)}" + (" · ⚠️ intraday (provisional) prices" if snap["is_provisional"].any() else ""))
    left, right = st.columns([3, 2])
    with left:
        st.subheader("⚡ Top Educational Signals")
        if today_sigs.empty:
            st.caption("No signals on the latest date.")
        else:
            merged = today_sigs.merge(snap[["symbol", "pe", "roe", "de", "mcap_cr"]], on="symbol", how="left")
            badges = v_badges()
            for rec in combine_signals(merged)[:5]:  # one card per stock, short + long levels together
                st.markdown(signal_card_combined(rec, "".join(badge(lbl, k) for lbl, k in
                                                              badges.get(rec["symbol"], [])[:4])),
                            unsafe_allow_html=True)
            page_link_to("buy_levels", "See all Breakout Levels", "🎯")
        brk = uni[uni["breakout"]]
        if not brk.empty:
            st.subheader("🏭 Breakouts by sector")
            sc = brk["sector"].replace("", "Other").value_counts().sort_values()
            st.plotly_chart(_chart_layout(go.Figure(go.Bar(x=sc.values, y=sc.index, orientation="h",
                                                           marker_color="#22C55E")), max(240, 26 * len(sc))),
                            config={"displayModeBar": False}, key="sector_chart")
        dist = pd.to_numeric(uni["pct_from_sma200"], errors="coerce").dropna().clip(-60, 60)
        if not dist.empty:
            st.subheader("📏 Distance from SMA 200")
            fig = go.Figure(go.Histogram(x=dist, nbinsx=40, marker_color="#60A5FA"))
            fig.add_vline(x=0, line_dash="dash", line_color="#8B949E")
            fig.update_layout(xaxis_title="% from SMA 200")
            st.plotly_chart(_chart_layout(fig, 240), config={"displayModeBar": False}, key="dist_chart")
    with right:
        st.subheader("📰 Latest stock news")
        nw = v_latest_news(12, only_matched=True)
        if nw.empty:
            st.caption("No news yet.")
        else:
            items = [f'<div class="news-item"><a href="{esc(r.link)}" target="_blank">{esc(r.headline)}</a>'
                     f'<div class="m">{sentiment_badge(r.score)} {esc(r.symbols)} · {esc(r.source)} · '
                     f'{pd.Timestamp(r.published_at):%d %b %H:%M}</div></div>' for r in nw.itertuples(index=False)]
            st.markdown('<div class="car-card">' + "".join(items) + "</div>", unsafe_allow_html=True)
        st.subheader("📅 Upcoming corporate events")
        up_ev = upcoming_events(14)
        if up_ev.empty:
            st.caption("No upcoming events found for tracked stocks.")
        else:
            show = up_ev.rename(columns={"event_date": "Date", "symbol": "Symbol", "event_type": "Event", "title": "Details"})
            st.dataframe(show, hide_index=True, height=min(420, 38 + 35 * len(show)))
        reg = regulatory_updates(6)
        if not reg.empty:
            st.subheader("⚖️ SEBI updates")
            items = [f'<div class="news-item"><a href="{esc(r.link)}" target="_blank">{esc(r.title)}</a>'
                     f'<div class="m">{fdate(r.event_date)}</div></div>' for r in reg.itertuples(index=False)]
            st.markdown('<div class="car-card">' + "".join(items) + "</div>", unsafe_allow_html=True)
    educational_note()


SCAN_FORMATS = {"Close": "{:,.2f}", "Chg %": "{:+.2f}%", "SMA 30": "{:,.2f}", "SMA 50": "{:,.2f}", "SMA 200": "{:,.2f}",
                "% vs SMA200": "{:+.2f}%", "52W High": "{:,.2f}", "52W Low": "{:,.2f}", "% from 52W High": "{:+.1f}%",
                "Vol/Avg20": "{:.2f}x", "RSI 14": "{:.1f}", "CAR": "{:,.2f}", "Score": "{:.0f}", "Mcap (Cr)": "{:,.0f}"}


def _scan_highlight(row: pd.Series) -> list[str]:
    style = "background-color: rgba(34,197,94,0.20); font-weight: 600;" if row["Breakout"] else ""
    return [style] * len(row)


def page_scan() -> None:
    user = guard("scan")
    if not user:
        return
    cfg = cfg_all()
    page_header("🔎 Breakout Scan", "All stocks sorted closest to SMA 200 first · green rows = Positive Breakout "
                                   "(close above SMA 30, 50 and 200 and CAR Positive)")
    allow, reason = True, ""
    if user["role"] != "admin":
        last = last_finished(("daily", "prices"))
        mins = int(cfg["scan_cooldown_minutes"])
        if last and last.finished_at and mins > 0:
            elapsed = (now_ist() - last.finished_at).total_seconds() / 60
            if elapsed < mins:
                allow, reason = False, (f"Data was refreshed at {last.finished_at:%H:%M}. Next manual scan available in "
                                        f"{int(mins - elapsed) + 1} min.")
    engine_panel(user, key="scan", job="daily", start_label="▶ Start Scan", allow_start=allow, disabled_reason=reason)
    stale_warning()
    snap = v_snapshot()
    if snap.empty:
        st.info("No scan data yet — press **Start Scan** (or ask the admin to run the engine).")
        return
    c1, c2, c3, c4 = st.columns([2.2, 2.2, 1.4, 1.2])
    q = c1.text_input("Search symbol or company", key="scan_q", placeholder="e.g. TCS or Tata")
    sel_sec = c2.multiselect("Sector", sorted(s for s in snap["sector"].dropna().unique() if s), key="scan_sec")
    near = c3.checkbox("Within 10% of SMA 200", value=False, key="scan_near")
    only_brk = c4.checkbox("Breakouts only", value=False, key="scan_brk")
    incl_penny = st.checkbox("Include penny / micro watchlist", value=False, key="scan_penny")
    df = snap.copy()
    if not incl_penny:
        df = df[df["bucket"] == "universe"]
    if q:
        df = df[df["symbol"].str.contains(q, case=False, regex=False)
                | df["name"].fillna("").str.contains(q, case=False, regex=False)]
    if sel_sec:
        df = df[df["sector"].isin(sel_sec)]
    if near:
        df = df[pd.to_numeric(df["pct_from_sma200"], errors="coerce").abs() <= 10]
    if only_brk:
        df = df[df["breakout"]]
    df = df.assign(_dist=pd.to_numeric(df["pct_from_sma200"], errors="coerce").abs())
    df = df.sort_values("_dist", na_position="last").reset_index(drop=True)
    as_of = df["as_of"].dropna().max() if df["as_of"].notna().any() else None
    prov = bool(df["is_provisional"].any()) if not df.empty else False
    st.caption(f"**{len(df)}** stocks · **{int(df['breakout'].sum())}** Positive Breakouts · data as of {fdate(as_of)}"
               + (" · ⚠️ intraday prices (provisional, signals wait for the close)" if prov else "")
               + " · tap a row to open Stock Detail")
    view = pd.DataFrame({
        "Symbol": df["symbol"], "Name": df["name"], "Sector": df["sector"], "Close": df["close"], "Chg %": df["change_pct"],
        "SMA 30": df["sma30"], "SMA 50": df["sma50"], "SMA 200": df["sma200"], "% vs SMA200": df["pct_from_sma200"],
        "52W High": df["high_52w"], "52W Low": df["low_52w"], "% from 52W High": df["pct_from_high"],
        "Vol/Avg20": df["vol_ratio"], "RSI 14": df["rsi14"], "CAR": df["car"], "CAR ↑ days": df["car_rising_days"],
        "Breakout": df["breakout"].astype(bool), "Score": df["total_score"], "Mcap (Cr)": df["mcap_cr"],
        "As of": df["as_of"],
        "Data ⚠": (pd.to_numeric(df["max_move_pct"], errors="coerce") > float(cfg["glitch_move_pct"])).map({True: "⚠ glitch", False: ""}),
    })
    styled = view.style.apply(_scan_highlight, axis=1).format(SCAN_FORMATS, na_rep="N/A").format(
        {"Breakout": lambda v: "✅ Yes" if v else ""})
    event_ = st.dataframe(styled, hide_index=True, on_select="rerun", selection_mode="single-row", key="scan_table",
                          height=min(700, 40 + 35 * max(len(view), 1)))
    rows = list(getattr(getattr(event_, "selection", None), "rows", []) or [])
    if rows:
        sym = view.iloc[rows[0]]["Symbol"]
        if st.session_state.get("_scan_last_sel") != sym and PAGES.get("stock_detail") is not None:
            st.session_state["_scan_last_sel"] = sym
            st.session_state["detail_symbol"] = sym
            st.switch_page(PAGES["stock_detail"])
    else:
        st.session_state["_scan_last_sel"] = None
    export = view.copy()
    export["Breakout"] = export["Breakout"].map({True: "Yes", False: "No"})
    download_buttons(export, "car_scan", key="scan")
    run_details_expander(last_finished(("daily", "prices")))
    educational_note()


def _qty_text(entry, sl, capital: float, risk_pct_: float) -> str:
    e, s = _num(entry), _num(sl)
    if e is None or s is None or e <= 0 or e - s <= 0:
        return ""
    qty = int(min(capital * risk_pct_ / 100 / (e - s), capital / e))
    return f"Position helper: ~{qty:,} shares (₹{qty * e:,.0f}) risking ≈₹{qty * (e - s):,.0f}" if qty > 0 else ""


def _buy_table(df: pd.DataFrame, typ: str) -> pd.DataFrame:
    out = pd.DataFrame({"Date": df["signal_date"], "Symbol": df["symbol"], "Name": df["name"], "Buy": df["entry"],
                        "SL": df["sl"], "Risk %": df["risk_pct"],
                        ("Target" if typ == "SHORT" else "T1 (+15%)"): df["target1"]})
    if typ == "LONG":
        out["T2 (+30%)"] = df["target2"]
    extra = {"Score": df["score"], "Sector": df["sector"], "P/E": df["pe"], "ROE %": df["roe"], "D/E": df["de"],
             "Mcap (Cr)": df["mcap_cr"], "Status": df["status"], "Badges": df["badges_text"], "Why": df["reason"]}
    return out.assign(**extra).reset_index(drop=True)


def _all_pages_workbook(page_sheets: dict) -> bytes:
    snap = v_snapshot()
    scan = pd.DataFrame()
    if not snap.empty:
        s = snap[snap["bucket"] == "universe"].copy()
        s = s.assign(_d=pd.to_numeric(s["pct_from_sma200"], errors="coerce").abs()).sort_values("_d")
        scan = pd.DataFrame({"Symbol": s["symbol"], "Name": s["name"], "Sector": s["sector"], "Close": s["close"],
                             "% vs SMA200": s["pct_from_sma200"], "SMA 30": s["sma30"], "SMA 50": s["sma50"],
                             "SMA 200": s["sma200"], "RSI 14": s["rsi14"], "Vol/Avg20": s["vol_ratio"],
                             "CAR rising days": s["car_rising_days"],
                             "Breakout": s["breakout"].map({True: "Yes", False: "No"}), "Score": s["total_score"]})
    sigs = v_signals()
    penny = (sigs[sigs["signal_type"] == "PENNY"][["signal_date", "symbol", "name", "entry", "sl", "target1", "status",
                                                   "current_change_pct", "score", "reason"]]
             if not sigs.empty else pd.DataFrame())
    trk = v_tracker()
    tracker_sheet = (trk[["signal_date", "signal_type", "symbol", "name", "entry", "sl", "target1", "current_price",
                          "current_change_pct", "ret_5", "ret_10", "ret_20", "ret_30", "ret_60", "ret_90", "ret_180",
                          "max_gain_pct", "target_hit", "status"]] if not trk.empty else pd.DataFrame())
    return to_excel({"Scan": scan, **page_sheets, "Penny": penny, "Target Tracker": tracker_sheet})


def combine_signals(df: pd.DataFrame) -> list[dict]:
    """One record per stock per signal date, with its short-term / long-term / penny levels side by side."""
    out: list[dict] = []
    if df is None or df.empty:
        return out
    for (sym, d), g in df.groupby(["symbol", "signal_date"], sort=False):
        rows = {r["signal_type"]: r for r in g.to_dict("records")}
        base = next(iter(rows.values()))
        scores = [x for x in (_num(r.get("score")) for r in rows.values()) if x is not None]
        summary = next((str(r.get("ai_summary")) for r in rows.values() if str(r.get("ai_summary") or "").strip()), "")
        out.append({"symbol": sym, "signal_date": d, "name": base.get("name"), "sector": base.get("sector"),
                    "pe": base.get("pe"), "roe": base.get("roe"), "de": base.get("de"), "mcap_cr": base.get("mcap_cr"),
                    "entry": base.get("entry"), "score": max(scores) if scores else None,
                    "types": [t for t in TYPES if t in rows], "short": rows.get("SHORT"), "long": rows.get("LONG"),
                    "penny": rows.get("PENNY"), "ai_summary": summary, "notes": [],
                    "status": ", ".join(sorted({str(r.get("status")) for r in rows.values()}))})
    out.sort(key=lambda r: (_num(r["score"]) or 0), reverse=True)
    return out


def _view_row(label: str, row: dict | None) -> str:
    if not row:
        return ""
    t2 = _num(row.get("target2"))
    target = (f'<div><div class="k">Target</div><div class="v up">{inr(row.get("target1"))}</div></div>' if t2 is None else
              f'<div><div class="k">T1 / T2</div><div class="v up">{inr(row.get("target1"), 1)} / {inr(t2, 1)}</div></div>')
    method = {"atr": "ATR stop", "sma_pct": "SMA/% stop"}.get(str(row.get("sl_method") or ""), "")
    return (f'<div class="grid" style="margin-top:8px;"><div><div class="k">{esc(label)}</div>'
            f'<div class="v">{esc(method) or "&nbsp;"}</div></div>'
            f'<div><div class="k">Stop-loss</div><div class="v down">{inr(row.get("sl"))}</div></div>{target}'
            f'<div><div class="k">Risk</div><div class="v">{pct(row.get("risk_pct"), 1, False)}</div></div>'
            f'<div><div class="k">Status</div><div class="v">{esc(row.get("status"))}</div></div></div>')


def signal_card_combined(rec: dict, badges_html: str = "", qty_text: str = "") -> str:
    """One card per stock per day: shared Buy price, then the short-term / long-term / penny levels."""
    type_badges = "".join(badge(TYPE_LABELS[t], "blue") for t in rec["types"])
    meta = (f'P/E {num(rec.get("pe"), 1)} · ROE {pct(rec.get("roe"), 1, False)} · D/E {num(rec.get("de"))} · '
            f'Mcap {crore(rec.get("mcap_cr"))} · {esc(rec.get("sector") or "")}')
    rows_html = (_view_row("⚡ Short-term", rec.get("short")) + _view_row("🌱 Long-term", rec.get("long"))
                 + _view_row("🪙 Penny", rec.get("penny")))
    notes_html = "".join(f'<div class="meta">ℹ️ {esc(n)}</div>' for n in rec.get("notes", []))
    reasons = " · ".join(esc(r["reason"]) for r in (rec.get("short"), rec.get("long"), rec.get("penny"))
                         if r and r.get("reason"))
    summary = (f'<div class="why" style="border-left:3px solid #3B82F6;padding-left:8px;margin-top:8px;">'
               f'🧠 {esc(rec["ai_summary"])}</div>' if str(rec.get("ai_summary") or "").strip() else "")
    return (f'<div class="car-card sig-card"><div class="head"><div><span class="sym">{esc(rec["symbol"])}</span>'
            f'<span class="name">{esc(rec.get("name") or "")}</span></div>'
            f'<div>{badge("Score " + num(rec.get("score"), 0), score_kind(rec.get("score")))}{type_badges}</div></div>'
            f'<div class="grid"><div><div class="k">Buy (close)</div><div class="v">{inr(rec.get("entry"))}</div></div>'
            f'<div><div class="k">Signal date</div><div class="v">{fdate(rec.get("signal_date"))}</div></div></div>'
            f'{rows_html}<div class="meta">{meta}</div>' + (f'<div class="meta">{esc(qty_text)}</div>' if qty_text else "")
            + notes_html + f'<div style="margin-top:6px;">{badges_html}</div>{summary}'
            f'<div class="why">{reasons}</div></div>')


def _combined_table(recs: list[dict], badges_text) -> pd.DataFrame:
    rows = []
    for r in recs:
        s, l_, p = r.get("short") or {}, r.get("long") or {}, r.get("penny") or {}
        rows.append({
            "Date": r["signal_date"], "Symbol": r["symbol"], "Name": r["name"],
            "Views": " + ".join(TYPE_LABELS[t] for t in r["types"]), "Buy": r["entry"], "Score": r["score"],
            "ST SL": s.get("sl"), "ST Target": s.get("target1"), "ST Risk %": s.get("risk_pct"),
            "ST SL method": s.get("sl_method"), "LT SL": l_.get("sl"), "LT T1": l_.get("target1"),
            "LT T2": l_.get("target2"), "LT Risk %": l_.get("risk_pct"), "Penny SL": p.get("sl"),
            "Penny Target": p.get("target1"), "Sector": r["sector"], "P/E": r["pe"], "ROE %": r["roe"], "D/E": r["de"],
            "Mcap (Cr)": r["mcap_cr"], "Status": r["status"], "Badges": badges_text(r["symbol"]),
            "Summary": r["ai_summary"], "Notes": " | ".join(r["notes"])})
    return pd.DataFrame(rows)


def page_buy_levels() -> None:
    user = guard("buy_levels")
    if not user:
        return
    cfg = cfg_all()
    page_header("🎯 Breakout Levels", "Educational Signals from end-of-day data: one card per stock with its entry (Buy), "
                                 "stop-loss and targets")
    educational_note()
    sigs = v_signals()
    if sigs.empty:
        st.info("No signals yet. Signals are created by the daily engine after the market closes (4:30 PM IST).")
        return
    snap = v_snapshot()
    dates = sorted(sigs["signal_date"].dropna().unique(), reverse=True)
    c1, c2, c3 = st.columns([1.3, 1.6, 1])
    d = c1.selectbox("Signal date", dates, format_func=fdate, key="bl_date")
    include_open = c2.toggle("Also show earlier signals that are still Open", value=False, key="bl_open")
    mode = c3.radio("View", ["Cards", "Table"], horizontal=True, key="bl_view")
    with st.expander("🧮 Position size helper (optional)"):
        p1, p2 = st.columns(2)
        capital = p1.number_input("Capital (₹)", min_value=1000.0, value=100000.0, step=10000.0, key="bl_cap")
        risk = p2.number_input("Risk per trade (% of capital)", min_value=0.1, max_value=10.0, value=1.0, step=0.1,
                               key="bl_risk")
        st.caption("Quantity = (capital × risk %) ÷ (Buy − SL), capped by capital. For learning risk management only.")
    with st.expander("ℹ️ How the levels are calculated"):
        st.markdown(
            f"- **Short-term**: Positive Breakout · Buy = close · stop-loss = "
            + (f"close − {cfg['atr_multiplier']:g}×ATR({cfg['atr_period']}), risk limited to {cfg['sl_min_risk_pct']:g}–"
               f"{cfg['sl_max_risk_pct']:g}%" if cfg["sl_method"] == "atr"
               else f"higher of SMA {cfg['sma_mid']} and {cfg['st_sl_pct']:g}% below close")
            + f" · Target = Buy + {cfg['st_rr']:g} × risk\n"
            f"- **Long-term**: above SMA {cfg['sma_long']} · ROE > {cfg['lt_roe_min']:g}% · D/E < {cfg['lt_de_max']:g} · "
            f"3-year revenue CAGR ≥ {cfg['lt_rev_cagr_min']:g}% and profit growth > {cfg['lt_profit_growth_min']:g}% · P/E "
            f"below sector median · T1 +{cfg['lt_t1_pct']:g}%, T2 +{cfg['lt_t2_pct']:g}% · stop-loss = higher of "
            f"{cfg['lt_sl_pct']:g}% below entry and just under SMA {cfg['sma_long']}\n"
            f"- A stock with a signal already **active**, or one that closed less than {cfg['cooloff_days']} trading "
            "days ago, is not repeated; it is listed under *Already active / cooling off*.")
    if include_open:
        df = sigs[(sigs["signal_date"] == d) | ((sigs["status"] == "Open") & (sigs["signal_date"] <= d))]
    else:
        df = sigs[sigs["signal_date"] == d]
    if not snap.empty:
        df = df.merge(snap[["symbol", "pe", "roe", "de", "mcap_cr"]], on="symbol", how="left")
    else:
        df = df.assign(pe=None, roe=None, de=None, mcap_cr=None)
    ev, ns = v_badges(), v_news_stats(7)

    def badges_html(sym: str) -> str:
        parts = [badge(lbl, k) for lbl, k in ev.get(sym, [])[:5]]
        if sym in ns:
            parts.append(sentiment_badge(ns[sym]["avg"]))
        return "".join(parts)

    def badges_text(sym: str) -> str:
        parts = [lbl for lbl, _ in ev.get(sym, [])[:5]]
        if sym in ns:
            parts.append(f"News {ns[sym]['avg']:+.1f}")
        return " · ".join(parts)

    recs = combine_signals(df)
    sup = v_suppressed(d)
    sup_by_sym: dict[str, list[dict]] = {}
    for r in sup.to_dict("records"):
        sup_by_sym.setdefault(r["symbol"], []).append(r)
    for rec in recs:  # notes on cards that also have a repeated (suppressed) signal of another type
        for r in sup_by_sym.get(rec["symbol"], []):
            rec["notes"].append(f"{TYPE_LABELS[r['signal_type']]} signal already active since {fdate(r['active_since'])}"
                                if r["reason"] == "active" else
                                f"{TYPE_LABELS[r['signal_type']]} signal cooling off until {fdate(r['until'])}")
    both = sum(1 for r in recs if "SHORT" in r["types"] and "LONG" in r["types"])
    st.caption(f"**{len(recs)}** stocks · {sum(1 for r in recs if 'SHORT' in r['types'])} with a short-term signal · "
               f"{sum(1 for r in recs if 'LONG' in r['types'])} with a long-term signal · {both} with both")
    if not recs:
        st.info("No signals for this date.")
    elif mode == "Cards":
        for rec in recs:
            lead = rec.get("short") or rec.get("long") or rec.get("penny") or {}
            st.markdown(signal_card_combined(rec, badges_html(rec["symbol"]),
                                             _qty_text(rec["entry"], lead.get("sl"), capital, risk)),
                        unsafe_allow_html=True)
    else:
        table = _combined_table(recs, badges_text)
        money = st.column_config.NumberColumn(format="₹%.2f")
        cc = {c: money for c in ("Buy", "ST SL", "ST Target", "LT SL", "LT T1", "LT T2", "Penny SL", "Penny Target")}
        cc.update({"ST Risk %": st.column_config.NumberColumn(format="%.2f%%"),
                   "LT Risk %": st.column_config.NumberColumn(format="%.2f%%"),
                   "Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f"),
                   "P/E": st.column_config.NumberColumn(format="%.1f"), "ROE %": st.column_config.NumberColumn(format="%.1f"),
                   "D/E": st.column_config.NumberColumn(format="%.2f"),
                   "Mcap (Cr)": st.column_config.NumberColumn(format="%.0f")})
        st.dataframe(table, hide_index=True, height=min(640, 40 + 35 * len(table)),
                     column_config={k: v for k, v in cc.items() if k in table.columns})
    shown = {r["symbol"] for r in recs}
    only_sup = [r for r in sup.to_dict("records") if r["symbol"] not in shown]
    if only_sup:
        with st.expander(f"⏸ Already active / cooling off ({len(only_sup)} stocks qualified again but were not repeated)"):
            st.dataframe(pd.DataFrame([{
                "Symbol": r["symbol"], "Type": TYPE_LABELS[r["signal_type"]],
                "Why not repeated": (f"Already active since {fdate(r['active_since'])}" if r["reason"] == "active"
                                     else f"Cooling off until {fdate(r['until'])}")} for r in only_sup]), hide_index=True)
    st.divider()
    stamp = now_ist().strftime("%Y%m%d_%H%M")
    short = df[df["signal_type"] == "SHORT"].sort_values("score", ascending=False).assign(badges_text="")
    long_ = df[df["signal_type"] == "LONG"].sort_values("score", ascending=False).assign(badges_text="")
    page_sheets = {"By stock": _combined_table(recs, badges_text), "Short-term": _buy_table(short, "SHORT"),
                   "Long-term": _buy_table(long_, "LONG")}
    d1, d2, _ = st.columns([1.3, 1.6, 2])
    with d1:
        st.download_button("📥 Breakout Levels (Excel)", data=to_excel(page_sheets), file_name=f"car_buy_levels_{stamp}.xlsx",
                           key="bl_xl", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with d2:
        if st.button("📚 Prepare all-pages workbook", key="bl_all"):
            st.session_state["_bl_all"] = _all_pages_workbook(page_sheets)
        if st.session_state.get("_bl_all"):
            st.download_button("⬇️ Download all pages (Excel)", data=st.session_state["_bl_all"],
                               file_name=f"car_all_pages_{stamp}.xlsx", key="bl_all_dl",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _detail_chart(sym: str, px: pd.DataFrame, sigs: pd.DataFrame, cfg: dict) -> go.Figure:
    close = px["close"]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.76, 0.24], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=px.index, open=px["open"], high=px["high"], low=px["low"], close=close, name=sym,
                                 increasing_line_color="#22C55E", decreasing_line_color="#EF4444"), row=1, col=1)
    for n, color in ((cfg["sma_short"], "#60A5FA"), (cfg["sma_mid"], "#F59E0B"), (cfg["sma_long"], "#A855F7")):
        fig.add_trace(go.Scatter(x=px.index, y=sma(close, n), name=f"SMA {n}", line=dict(width=1.5, color=color)),
                      row=1, col=1)
    car = car_series(px, 252, str(cfg.get("car_high_basis", "high")))
    if not car.empty:
        fig.add_trace(go.Scatter(x=car.index, y=car.values, name="CAR (avg close since 1-yr high)",
                                 line=dict(width=1.8, color="#F472B6", dash="dot")), row=1, col=1)
    vol_colors = ["rgba(34,197,94,0.45)" if c >= o else "rgba(239,68,68,0.45)" for o, c in zip(px["open"], close)]
    fig.add_trace(go.Bar(x=px.index, y=px["volume"], name="Volume", marker_color=vol_colors, showlegend=False), row=2, col=1)
    if not sigs.empty:
        for typ, color in (("SHORT", "#22C55E"), ("LONG", "#60A5FA"), ("PENNY", "#F59E0B")):
            s = sigs[sigs["signal_type"] == typ]
            if not s.empty:
                fig.add_trace(go.Scatter(x=pd.to_datetime(s["signal_date"]), y=s["entry"], mode="markers",
                                         name=f"{TYPE_LABELS[typ]} signal",
                                         marker=dict(symbol="triangle-up", size=12, color=color,
                                                     line=dict(width=1, color="#0B0F14"))), row=1, col=1)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"]), dict(values=[d.isoformat() for d in sorted(holiday_set())])])
    last = px.index[-1]
    fig.update_xaxes(range=[last - pd.Timedelta(days=365), last + pd.Timedelta(days=5)], row=1, col=1)
    fig.update_xaxes(rangeselector=dict(buttons=[
        dict(count=1, label="1M", step="month", stepmode="backward"),
        dict(count=3, label="3M", step="month", stepmode="backward"),
        dict(count=6, label="6M", step="month", stepmode="backward"),
        dict(count=1, label="1Y", step="year", stepmode="backward"),
        dict(step="all", label="All")], bgcolor="#141A22", activecolor="#263041"), row=1, col=1)
    fig.update_layout(template="plotly_dark", height=640, margin=dict(l=8, r=8, t=40, b=8), xaxis_rangeslider_visible=False,
                      legend=dict(orientation="h", y=1.07, x=0), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", hovermode="x unified")
    return fig


def _kv(rows: list[tuple[str, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["Metric", "Value"])


def page_stock_detail() -> None:
    user = guard("stock_detail")
    if not user:
        return
    cfg = cfg_all()
    opts = v_symbol_options()
    if not opts:
        st.info("No stocks available yet. Run the engine first.")
        return
    names = dict(opts)
    syms = [s for s, _ in opts]
    wanted = st.session_state.get("detail_symbol") or st.query_params.get("symbol")
    default = wanted if wanted in syms else ("RELIANCE" if "RELIANCE" in syms else syms[0])
    sym = st.selectbox("Select stock", syms, index=syms.index(default), format_func=lambda s: f"{s} — {names.get(s, '')}")
    st.session_state["detail_symbol"] = sym
    snap = v_snapshot()
    row = snap[snap["symbol"] == sym] if not snap.empty else snap
    r = row.iloc[0].to_dict() if not row.empty else {}
    page_header(f"📈 {sym}", f"{names.get(sym, '')} · {r.get('sector') or ''}")
    px = v_prices(sym)
    if px.empty:
        st.warning("No stored prices for this stock yet (run the engine, or the symbol may be unavailable on Yahoo).")
        return
    tags = [badge("✅ Positive Breakout", "green")] if r.get("breakout") else []
    rising = int(_num(r.get("car_rising_days")) or 0)
    tags.append(badge(f"CAR {'Positive' if r.get('car_positive') else 'not positive'} · rising {rising} d",
                      "green" if r.get("car_positive") else "gray"))
    if r.get("is_provisional"):
        tags.append(badge("Intraday (provisional)", "amber"))
    tags += [badge(lbl, k) for lbl, k in v_badges().get(sym, [])]
    st.markdown("".join(tags), unsafe_allow_html=True)
    c = st.columns(6)
    chg = _num(r.get("change_pct")) or 0
    with c[0]:
        stat_card("Close", inr(r.get("close")), f'<span class="{"up" if chg >= 0 else "down"}">{pct(r.get("change_pct"), 2)}</span>')
    with c[1]:
        stat_card("% vs SMA 200", pct(r.get("pct_from_sma200")))
    with c[2]:
        stat_card("RSI 14", num(r.get("rsi14"), 1))
    with c[3]:
        stat_card("Volume / 20D avg", f"{num(r.get('vol_ratio'))}x")
    with c[4]:
        stat_card("From 52W high", pct(r.get("pct_from_high")))
    with c[5]:
        stat_card("Score", num(r.get("total_score"), 0),
                  f"T {num(r.get('tech_score'), 0)} · F {num(r.get('fund_score'), 0)} · N {num(r.get('news_score'), 0)}")
    sigs = v_signals()
    my_sigs = sigs[sigs["symbol"] == sym] if not sigs.empty else sigs
    st.plotly_chart(_detail_chart(sym, px, my_sigs, cfg), config={"displaylogo": False}, key="detail_chart")
    left, right = st.columns(2)
    with left:
        st.subheader("Technical indicators")
        st.dataframe(_kv([
            ("Close", inr(r.get("close"))), (f"SMA {cfg['sma_short']}", inr(r.get("sma30"))),
            (f"SMA {cfg['sma_mid']}", inr(r.get("sma50"))), (f"SMA {cfg['sma_long']}", inr(r.get("sma200"))),
            ("% from SMA 200", pct(r.get("pct_from_sma200"))), ("52-week high", inr(r.get("high_52w"))),
            ("52-week low", inr(r.get("low_52w"))), ("Volume", num(r.get("volume"), 0)),
            ("20-day average volume", num(r.get("vol_avg20"), 0)), ("Volume vs average", f"{num(r.get('vol_ratio'))}x"),
            ("RSI 14", num(r.get("rsi14"), 1)), ("CAR value", inr(r.get("car"))), ("CAR rising days", str(rising)),
            ("1-year high date (CAR start)", fdate(r.get("car_high_date"))), ("Data as of", fdate(r.get("as_of"))),
            ("Trading days of data", str(int(_num(r.get("data_days")) or 0))),
        ]), hide_index=True, height=600)
    with right:
        st.subheader("Fundamentals")
        st.dataframe(_kv([
            ("Market cap", crore(r.get("mcap_cr"))), ("P/E", num(r.get("pe"), 1)), ("P/B", num(r.get("pb"), 2)),
            ("EPS (TTM)", inr(r.get("eps"))), ("ROE", pct(r.get("roe"), 1, False)), ("Debt / Equity", num(r.get("de"))),
            ("Revenue growth", pct(r.get("revenue_growth"))), ("Earnings growth", pct(r.get("earnings_growth"))),
            ("Dividend yield", pct(r.get("dividend_yield"), 2, False)), ("Book value / share", inr(r.get("book_value"))),
            ("Sector", r.get("sector") or "N/A"), ("Industry", r.get("industry") or "N/A"),
            ("Fundamentals date", fdate(r.get("fetched_on"))),
        ]), hide_index=True, height=500)
        st.caption("Source: Yahoo Finance. N/A = not available (never estimated).")
    st.subheader("📰 News & sentiment")
    nw = news_for_symbol(sym, 25)
    if nw.empty:
        st.caption("No recent news matched to this stock.")
    else:
        items = [f'<div class="news-item"><a href="{esc(n.link)}" target="_blank">{esc(n.headline)}</a>'
                 f'<div class="m">{sentiment_badge(n.score)} {esc(n.source)} · {pd.Timestamp(n.published_at):%d %b %Y %H:%M}'
                 f' · {esc(n.summary or "")}</div></div>' for n in nw.itertuples(index=False)]
        st.markdown('<div class="car-card">' + "".join(items) + "</div>", unsafe_allow_html=True)
    st.subheader("🏛️ Corporate events")
    ev = events_for_symbol(sym)
    if ev.empty:
        st.caption("No corporate events stored for this stock.")
    else:
        st.dataframe(ev.rename(columns={"event_date": "Date", "event_type": "Event", "title": "Title", "details": "Details",
                                        "source": "Source", "link": "Link", "fetched_at": "Fetched"}), hide_index=True,
                     column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open")})
    st.subheader("🧾 Signal history")
    if my_sigs.empty:
        st.caption("No Educational Signals for this stock yet.")
    else:
        st.dataframe(pd.DataFrame({"Date": my_sigs["signal_date"], "Type": my_sigs["signal_type"].map(TYPE_LABELS),
                                   "Entry": my_sigs["entry"], "SL": my_sigs["sl"], "Target": my_sigs["target1"],
                                   "Score": my_sigs["score"], "Status": my_sigs["status"],
                                   "% now / exit": my_sigs["exit_return_pct"].fillna(my_sigs["current_change_pct"]),
                                   "Max gain %": my_sigs["max_gain_pct"]}), hide_index=True)
    educational_note()


def page_penny() -> None:
    user = guard("penny")
    if not user:
        return
    cfg = cfg_all()
    page_header("🪙 Penny / Micro",
                f"Price under ₹{cfg['penny_price_max']:.0f} or market cap under ₹{cfg['penny_mcap_max_cr']:.0f} crore · "
                f"signal only when news score ≥ +{cfg['penny_news_min']:.0f} AND volume above "
                f"{cfg['penny_vol_mult']:.0f}× the 20-day average")
    st.error("⚠️ **Very high risk.** Penny stocks are prone to manipulation and pump-and-dump schemes.")
    educational_note()
    sigs = v_signals()
    pen = sigs[sigs["signal_type"] == "PENNY"] if not sigs.empty else sigs
    st.subheader("Penny Educational Signals")
    if pen.empty:
        st.info("No penny signals yet. They appear only when strong positive news coincides with a volume spike.")
    else:
        view = pd.DataFrame({"Date": pen["signal_date"], "Symbol": pen["symbol"], "Name": pen["name"], "Buy": pen["entry"],
                             "SL": pen["sl"], "Target": pen["target1"], "Score": pen["score"], "Status": pen["status"],
                             "% now / exit": pen["exit_return_pct"].fillna(pen["current_change_pct"]), "Why": pen["reason"]})
        st.dataframe(view, hide_index=True, column_config={
            "Buy": st.column_config.NumberColumn(format="₹%.2f"), "SL": st.column_config.NumberColumn(format="₹%.2f"),
            "Target": st.column_config.NumberColumn(format="₹%.2f"),
            "% now / exit": st.column_config.NumberColumn(format="%+.2f%%"),
            "Score": st.column_config.NumberColumn(format="%.0f")})
        download_buttons(view, "car_penny_signals", key="penny_sig")
    st.subheader("Candidates being watched")
    snap = v_snapshot()
    if snap.empty:
        st.caption("No scan data yet.")
        return
    stats = v_news_stats(int(cfg["penny_news_days"]))
    cand = snap[(pd.to_numeric(snap["close"], errors="coerce") < float(cfg["penny_price_max"]))
                | (pd.to_numeric(snap["mcap_cr"], errors="coerce") < float(cfg["penny_mcap_max_cr"]))].copy()
    if cand.empty:
        st.caption("No stocks currently meet the penny price / market-cap rule.")
        return
    pdf = penny_df()
    src = dict(zip(pdf["symbol"], pdf["source"])) if not pdf.empty else {}
    cand["news_max"] = pd.to_numeric(cand["symbol"].map(lambda s: stats.get(s, {}).get("max")), errors="coerce")
    cand["headline"] = cand["symbol"].map(lambda s: stats.get(s, {}).get("top_headline", ""))
    cand["news_ok"] = cand["news_max"] >= float(cfg["penny_news_min"])
    cand["vol_ok"] = pd.to_numeric(cand["vol_ratio"], errors="coerce") > float(cfg["penny_vol_mult"])
    cand["list"] = [("Universe" if b == "universe" else "From news" if src.get(s) == "news" else "Watchlist")
                    for b, s in zip(cand["bucket"], cand["symbol"])]
    cand = cand.sort_values(["news_ok", "vol_ok", "news_max"], ascending=[False, False, False], na_position="last")
    view = pd.DataFrame({"Symbol": cand["symbol"], "Name": cand["name"], "List": cand["list"], "Close": cand["close"],
                         "Mcap (Cr)": cand["mcap_cr"], "Vol/Avg20": cand["vol_ratio"],
                         f"News max ({int(cfg['penny_news_days'])}d)": cand["news_max"],
                         "News ✓": cand["news_ok"].map({True: "✅", False: "—"}),
                         "Volume ✓": cand["vol_ok"].map({True: "✅", False: "—"}), "Top headline": cand["headline"]})
    st.dataframe(view, hide_index=True, height=min(620, 40 + 35 * len(view)), column_config={
        "Close": st.column_config.NumberColumn(format="₹%.2f"), "Mcap (Cr)": st.column_config.NumberColumn(format="%.0f"),
        "Vol/Avg20": st.column_config.NumberColumn(format="%.2fx")})
    st.caption("A penny signal needs both ✅ on the same day. Stocks found in strong positive news are added to the "
               "watchlist automatically (admin can edit the list).")
    if not cfg.get("penny_enabled", True):
        st.warning("Penny signals are switched off (Admin → Signal settings → Penny).")
    if user["role"] == "admin":
        with st.expander("🔬 Admin: why are there no penny signals? (last 30 trading days)"):
            if st.button("Run penny diagnostics", key="penny_diag"):
                st.session_state["_penny_diag"] = penny_diagnostics(30, cfg)
            diag = st.session_state.get("_penny_diag")
            if diag:
                for note in diag["notes"]:
                    st.caption(note)
                st.markdown("**Funnel**")
                st.dataframe(diag["summary"], hide_index=True)
                st.markdown("**What fails**")
                st.dataframe(diag["fails"], hide_index=True)
                st.markdown("**What-if: relaxed thresholds** (nothing is changed until you edit the settings)")
                st.dataframe(diag["scenarios"], hide_index=True)


LOCK_TEXT = "🔒 Subscribe to unlock"
STATUS_COLORS = {"Target Achieved": "color: #4ADE80; font-weight: 700;", "SL Hit": "color: #F87171; font-weight: 700;",
                 "Expired": "color: #8B949E;", "Open": "color: #FBBF24; font-weight: 600;"}
PCT_COLS = ["% Change", "5D", "10D", "20D", "30D", "60D", "90D", "180D", "Max gain %"]


def _pct_color(v) -> str:
    f = _num(v)
    return "" if f is None else "color: #4ADE80;" if f > 0 else "color: #F87171;" if f < 0 else ""


def page_tracker() -> None:
    user = guard("tracker")
    if not user:
        return
    cfg = cfg_all()
    masked = user["role"] == "free" and bool(cfg["free_mask_open"])
    page_header("🏆 Target Tracker", "Every Educational Signal ever generated — winners and losers, nothing hidden")
    df = v_tracker()
    if df.empty:
        st.info("No signals have been generated yet. The tracker fills up as the daily engine creates signals.")
        if user["role"] == "free":
            page_link_to("subscribe", "See subscription plans", "💳")
        return
    c1, c2, c3 = st.columns([1.4, 1.6, 1.6])
    types_ = c1.multiselect("Type", list(TYPE_LABELS), default=list(TYPE_LABELS), format_func=TYPE_LABELS.get, key="tr_type")
    dmin, dmax = df["signal_date"].min(), df["signal_date"].max()
    rng = c2.date_input("Signal date range", value=(dmin, dmax), min_value=dmin, max_value=dmax, key="tr_dates")
    statuses = c3.multiselect("Status", list(STATUSES), default=list(STATUSES), key="tr_status")
    f = df[df["signal_type"].isin(types_) & df["status"].isin(statuses)]
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        f = f[(f["signal_date"] >= rng[0]) & (f["signal_date"] <= rng[1])]
    stats = summary_stats(f)

    def who(idx) -> str:
        if idx is None:
            return "N/A"
        row = f.loc[idx]
        return f"{LOCK_TEXT if (masked and row['status'] == 'Open') else row['symbol']} {pct(row['realized_pct'])}"

    m = st.columns(5)
    with m[0]:
        stat_card("Total signals", f"{stats['total']:,}", f"{stats['open']} open · {stats['expired']} expired")
    with m[1]:
        wr_value, wr_note = win_rate_text(stats, cfg)
        stat_card("Win rate", wr_value, wr_note)
    with m[2]:
        avg = stats["avg_return"]
        stat_card("Average return", pct(avg), "exit return, or current if open", kind="up" if (avg or 0) >= 0 else "down")
    with m[3]:
        stat_card("Best signal", who(stats["best"]))
    with m[4]:
        stat_card("Worst signal", who(stats["worst"]))
    if masked:
        st.info("🔒 On the FREE plan, stock names of signals that are still **Open** are hidden. "
                "Completed signals (target, SL or expired) are shown in full.")
        page_link_to("subscribe", "Subscribe to unlock live signals", "💳")
    view = pd.DataFrame({
        "Date": f["signal_date"], "Type": f["signal_type"].map(TYPE_LABELS), "Symbol": f["symbol"], "Name": f["name"],
        "Entry": f["entry"], "SL": f["sl"], "Target": f["target1"], "Current": f["current_price"],
        "% Change": f["current_change_pct"], "5D": f["ret_5"], "10D": f["ret_10"], "20D": f["ret_20"], "30D": f["ret_30"],
        "60D": f["ret_60"], "90D": f["ret_90"], "180D": f["ret_180"], "Max gain %": f["max_gain_pct"],
        "Target hit": f["target_hit"].map({True: "Yes", False: "No"}), "Status": f["status"], "Days": f["days_tracked"],
        "Badges": [" · ".join(badges_for(r)) for r in f.to_dict("records")],
    }).reset_index(drop=True)
    if masked and not view.empty:
        mask = (view["Status"] == "Open").to_numpy()
        view["Symbol"] = view["Symbol"].astype(object)
        view["Name"] = view["Name"].astype(object)
        view.loc[mask, "Symbol"] = LOCK_TEXT
        view.loc[mask, "Name"] = ""
        for col in ("Entry", "SL", "Target", "Current"):
            view.loc[mask, col] = np.nan
    fmt = {c: "{:+.2f}%" for c in PCT_COLS}
    fmt.update({"Entry": "₹{:,.2f}", "SL": "₹{:,.2f}", "Target": "₹{:,.2f}", "Current": "₹{:,.2f}", "Days": "{:.0f}"})
    styled = (view.style.format(fmt, na_rep="—").map(lambda v: STATUS_COLORS.get(v, ""), subset=["Status"])
              .map(_pct_color, subset=PCT_COLS))
    st.dataframe(styled, hide_index=True, height=min(720, 40 + 35 * max(len(view), 1)))
    download_buttons(view, "car_target_tracker", key="tracker")
    closed = f[f["status"].isin(CLOSED_STATUSES)].copy()
    if not closed.empty:
        st.subheader("📅 Monthly results (closed signals)")
        closed["month"] = pd.to_datetime(closed["signal_date"]).dt.to_period("M").astype(str)
        g = closed.groupby("month").agg(avg=("exit_return_pct", "mean"), n=("id", "count"),
                                        wins=("status", lambda s: int((s == "Target Achieved").sum())))
        fig = go.Figure(go.Bar(x=g.index, y=g["avg"], marker_color=["#22C55E" if v >= 0 else "#EF4444" for v in g["avg"]],
                               text=[f"{n} closed · {w} hit" for n, w in zip(g["n"], g["wins"])], textposition="outside"))
        fig.update_layout(yaxis_title="Average exit return %")
        st.plotly_chart(_chart_layout(fig, 320), config={"displayModeBar": False}, key="tracker_monthly")
    educational_note()


def _step_card(p: dict) -> str:
    status_icon = {"done": "✅ Done", "current": "🟡 Current step", "locked": "🔒 Locked"}[p["status"]]
    progress = ""
    inst = int(p["installments"] or 0)
    if p["status"] == "current" and p["duration_unit"] == "months":
        nxt = p["paid_installments"] + 1
        progress = f"<div class='t'>Next: month {nxt} of {inst}</div>" if inst else f"<div class='t'>Next: month {nxt} (ongoing)</div>"
    return (f'<div class="step {p["status"]}"><div class="n">Step {p["step"]} · {esc(p["name"])}</div>'
            f'<div class="p">₹{int(p["price"]):,}</div><div class="t">{esc(p["label"])}</div>{progress}'
            f'<div class="t" style="margin-top:6px;">{status_icon}</div></div>')


def page_subscribe() -> None:
    user = guard("subscribe")
    if not user:
        return
    cfg = cfg_all()
    page_header("💳 Subscribe", "Step-by-step plans · pay by UPI · access starts as soon as the admin approves")
    status = user.get("subscription") or subscription_status(user["id"])
    c1, c2, c3 = st.columns(3)
    with c1:
        stat_card("Current plan", ROLE_LABELS.get(user["role"], user["role"]) + (" (complimentary)" if user.get("comp_paid") else ""))
    with c2:
        stat_card("Valid till", fdate(status.get("end")) if status.get("active") else "—",
                  (f"from {fdate(status.get('start'))}" if status.get("active") else
                   (f"last plan ended {fdate(status.get('last_end'))}" if status.get("last_end") else None)))
    with c3:
        stat_card("Trading days left", status.get("days_left", 0) if status.get("active") else 0,
                  "NSE trading days (weekdays minus holidays)")
    steps = ladder(user)
    if not steps:
        st.warning("No plans are configured. Please contact the admin.")
        return
    st.subheader("Your plan ladder")
    st.caption("Steps are bought in order; each step can be bought once and the next unlocks after the previous one is "
               "approved. Days are NSE trading days. A new step starts the next trading day after your current validity "
               "ends, so you never lose days.")
    for i in range(0, len(steps), 3):
        for col, p in zip(st.columns(3), steps[i:i + 3]):
            with col:
                st.markdown(_step_card(p), unsafe_allow_html=True)
    plan = current_plan(user)
    pay = payments_df(user_id=user["id"])
    pending = pay[pay["status"] == "Pending"] if not pay.empty else pay
    st.subheader("Pay for your current step")
    if plan is None:
        st.info("You have completed every step. Contact the admin for renewal options.")
    elif not pending.empty:
        p = pending.iloc[0]
        st.warning(f"⏳ Your payment of ₹{int(p['amount']):,} for step {int(p['step'])} (UTR {p['utr']}) is waiting for "
                   "approval. Access starts as soon as it is approved.")
    else:
        inst = next_installment(user, plan)
        note = f"CAR Step {plan['step']}" + (f" M{inst}" if plan["duration_unit"] == "months" else "")
        uri = upi_uri(plan["price"], note)
        left, right = st.columns([1, 1.4])
        with left:
            st.image(qr_png(uri), width=250, caption="Scan with any UPI app")
        with right:
            st.markdown(f"### Step {plan['step']} · {esc(plan['name'])}")
            inst_txt = ""
            if plan["duration_unit"] == "months":
                inst_txt = f"  \n**Installment:** month {inst}" + (f" of {plan['installments']}" if plan["installments"] else "")
            st.markdown(f"**Amount:** ₹{int(plan['price']):,}  \n**Plan:** {esc(plan['label'])}{inst_txt}")
            st.markdown(f"**UPI ID:** `{cfg['upi_id']}`  \n**Payee:** {esc(cfg['payee_name'])}")
            st.link_button("📱 Open UPI app (on mobile)", uri)
            st.caption("After paying, enter the 12-digit UTR / UPI reference number shown in your UPI app.")
            with st.form("utr_form", clear_on_submit=True):
                utr = st.text_input("UTR / UPI reference number", max_chars=35, key="utr_input")
                shot = st.file_uploader("Payment screenshot (optional)", type=["png", "jpg", "jpeg", "webp"], key="utr_shot")
                if st.form_submit_button("Submit payment for approval", type="primary"):
                    try:
                        pid = submit_payment(user, utr, shot)
                        st.session_state["_flash"] = ("success", f"Payment #{pid} submitted. Status: Pending approval.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
    st.subheader("Payment history")
    if pay.empty:
        st.caption("No payments yet.")
    else:
        st.dataframe(pay[["id", "submitted_at", "step", "installment_no", "amount", "utr", "status", "reject_reason",
                          "reviewed_at"]].rename(columns={
            "id": "#", "submitted_at": "Submitted", "step": "Step", "installment_no": "Installment", "amount": "Amount (₹)",
            "utr": "UTR", "status": "Status", "reject_reason": "Rejection reason", "reviewed_at": "Reviewed"}),
            hide_index=True)
    subs = subscriptions_df(user["id"])
    if not subs.empty:
        with st.expander("Validity periods"):
            st.dataframe(subs.rename(columns={"start_date": "From", "end_date": "To", "step": "Step",
                                              "installment_no": "Installment", "source": "Source",
                                              "is_cancelled": "Cancelled", "note": "Note"}).drop(columns=["id", "created_by"]),
                         hide_index=True)


def _bt_cell(v, fmt: str = "{:.1f}") -> str:
    x = _num(v)
    return "—" if x is None else fmt.format(x)


def _bt_trade_text(t: dict | None) -> str:
    return "—" if not t else f"{t['symbol']} {t['net_pct']:+.1f}% ({fdate(t['date'])})"


def page_backtest() -> None:
    user = guard("backtest")
    if not user:
        return
    cfg = cfg_all()
    page_header("🧪 Backtest", "Historical simulation: the same signal rules replayed on past daily data — "
                               "not live results and not a promise of future returns")
    educational_note()
    if user["role"] == "admin":
        engine_panel(user, key="bt", job="backtest", start_label="▶ Run backtest now")
        st.caption(f"Uses Admin → Signal settings → Backtest: {int(cfg['bt_years'])} years, {float(cfg['bt_cost_pct']):g}% "
                   f"cost per trade, max {int(cfg['bt_max_positions'])} open positions. A run downloads "
                   f"{int(cfg['bt_years']) + 2} years of prices for the whole stock list (a few minutes).")
    runs = backtest_runs_df()
    if runs.empty:
        st.info("No backtest has been run yet." + (" Press **Run backtest now**." if user["role"] == "admin"
                                                     else " The admin can run one from this page."))
        return
    labels = {int(r.id): f"#{r.id} · {pd.Timestamp(r.created_at):%d %b %Y %H:%M} · {r.years} years" for r in runs.itertuples(index=False)}
    run_id = st.selectbox("Backtest run", list(labels), format_func=labels.get, key="bt_run")
    bt = get_backtest(int(run_id))
    if not bt:
        st.error("This backtest could not be read.")
        return
    summary, strategies, params = bt["summary"], bt["summary"].get("strategies", {}), bt["params"]
    nifty = summary.get("nifty") or {}
    st.markdown(f"**Period:** {fdate(bt['start_date'])} → {fdate(bt['end_date'])} ({bt['years']} years) · "
                f"**Stocks tested:** {bt['n_symbols']} · **Cost / slippage:** {_bt_cell(params.get('bt_cost_pct'), '{:g}')}% per "
                f"trade · **Max open positions:** {params.get('bt_max_positions')}")

    c = st.columns(4)
    with c[0]:
        stat_card("Nifty 50 (same period)", pct(nifty.get("return_pct")), f"max drawdown {pct(nifty.get('max_drawdown_pct'), 1, False)}")
    for col, key in zip(c[1:], ("SHORT_sma_pct", "SHORT_atr", "LONG_tech")):
        s = strategies.get(key)
        if s:
            with col:
                stat_card(s["label"], pct(s.get("total_return_pct")),
                          f"win {_bt_cell(s.get('win_rate_target_pct'), '{:.0f}')}% · {s['signals']:,} signals · max DD "
                          f"{pct(s.get('max_drawdown_pct'), 1, False)}")
    rows = []
    for key, s in strategies.items():
        rows.append({
            "Strategy": s["label"], "Signals": s["signals"], "Closed": s["closed"], "Still open": s["open_at_end"],
            "Target hit": s["target"], "SL hit": s["sl"], "Expired": s["expired"],
            "Win rate (target before SL) %": s.get("win_rate_target_pct"), "Profitable trades %": s.get("profitable_pct"),
            "Avg return %": s.get("avg_net_pct"), "Median return %": s.get("median_net_pct"),
            "Avg holding days": s.get("avg_holding_days"), "Portfolio return %": s.get("total_return_pct"),
            "CAGR %": s.get("cagr_pct"), "Max drawdown %": s.get("max_drawdown_pct"), "Positions taken": s.get("taken"),
            "Best trade": _bt_trade_text(s.get("best")), "Worst trade": _bt_trade_text(s.get("worst"))})
    st.subheader("Results by strategy")
    st.dataframe(pd.DataFrame(rows), hide_index=True, column_config={
        c_: st.column_config.NumberColumn(format="%.1f") for c_ in
        ("Win rate (target before SL) %", "Profitable trades %", "Avg return %", "Median return %", "Avg holding days",
         "Portfolio return %", "CAGR %", "Max drawdown %")})
    st.caption("Signal statistics count every signal the rules would have produced. Portfolio return, CAGR and drawdown "
               f"assume each position is 1/{params.get('bt_max_positions')} of the starting capital, with at most that "
               "many open at once (highest technical score first). All returns are after costs.")

    fig = go.Figure()
    palette = {"SHORT_sma_pct": "#22C55E", "SHORT_atr": "#3B82F6", "LONG_tech": "#A855F7", "PENNY_tech": "#F59E0B"}
    for key, pts in (summary.get("curves") or {}).items():
        fig.add_trace(go.Scatter(x=[p[0] for p in pts], y=[(p[1] - 1) * 100 for p in pts], mode="lines",
                                 name=strategies.get(key, {}).get("label", key), line=dict(width=2, color=palette.get(key))))
    if nifty.get("curve"):
        fig.add_trace(go.Scatter(x=[p[0] for p in nifty["curve"]], y=[(p[1] - 1) * 100 for p in nifty["curve"]], mode="lines",
                                 name="Nifty 50 (buy & hold)", line=dict(width=2, color="#9CA3AF", dash="dash")))
    fig.update_layout(yaxis_title="Return since start (%)", legend=dict(orientation="h", y=1.12, x=0), hovermode="x unified")
    st.subheader("Equity curves")
    st.plotly_chart(_chart_layout(fig, 420), config={"displayModeBar": False}, key="bt_equity")

    a, b = strategies.get("SHORT_sma_pct"), strategies.get("SHORT_atr")
    if a and b:
        st.subheader("Short-term stop-loss method: head to head")
        metrics = [("Signals", "signals", "{:,.0f}"), ("Win rate (target before SL) %", "win_rate_target_pct", "{:.1f}"),
                   ("Profitable trades %", "profitable_pct", "{:.1f}"), ("Avg return %", "avg_net_pct", "{:+.2f}"),
                   ("Median return %", "median_net_pct", "{:+.2f}"), ("Avg holding days", "avg_holding_days", "{:.1f}"),
                   ("SL hits", "sl", "{:,.0f}"), ("Targets hit", "target", "{:,.0f}"),
                   ("Portfolio return %", "total_return_pct", "{:+.1f}"), ("Max drawdown %", "max_drawdown_pct", "{:.1f}")]
        st.dataframe(pd.DataFrame([{"Metric": m, "SMA 50 / % stop (original)": _bt_cell(a.get(k), f),
                                    "ATR stop": _bt_cell(b.get(k), f)} for m, k, f in metrics]), hide_index=True)
        st.caption(f"Current live setting: **{cfg['sl_method']}**. Switch it in Admin → Signal settings → Short-term "
                   "only when you are happy with this comparison.")

    st.subheader("Trades")
    pick = st.selectbox("Strategy", list(strategies), format_func=lambda k: strategies[k]["label"], key="bt_pick")
    tr = backtest_trades_df(int(run_id), pick)
    if tr.empty:
        st.caption("No trades.")
    else:
        f1, f2 = st.columns(2)
        outs = f1.multiselect("Outcome", ["target", "sl", "expired", "open"], default=["target", "sl", "expired", "open"], key="bt_out")
        only_taken = f2.checkbox("Only positions taken in the portfolio", value=False, key="bt_taken")
        view = tr[tr["outcome"].isin(outs)]
        if only_taken:
            view = view[view["taken"].astype(bool)]
        show = view[["entry_date", "symbol", "entry", "sl", "target", "exit_date", "exit_price", "outcome", "gross_pct",
                     "net_pct", "holding_days", "score", "taken"]].rename(columns={
            "entry_date": "Entry date", "symbol": "Symbol", "entry": "Entry", "sl": "SL", "target": "Target",
            "exit_date": "Exit date", "exit_price": "Exit", "outcome": "Outcome", "gross_pct": "Gross %", "net_pct": "Net %",
            "holding_days": "Days", "score": "Tech score", "taken": "Taken"})
        st.dataframe(show, hide_index=True, height=min(520, 40 + 35 * min(len(show), 14)))
        download_buttons(show, f"car_backtest_{pick}_run{run_id}", key="bt_trades")

    if user["role"] == "admin":
        with st.expander("⚖️ Admin: fit the technical score weights on this backtest"):
            st.caption("Logistic regression on 'target hit before stop-loss', trained on the earlier 70% of the trades and "
                       "tested on the later 30%. Only the technical score can be learned (fundamentals and news have no "
                       "history), so the 50 / 30 / 20 split is untouched. Nothing changes unless you save AND switch the "
                       "mode to 'learned' in Admin → Signal settings → Score weights.")
            wstrat = st.selectbox("Strategy to learn from", ["SHORT_sma_pct", "SHORT_atr"], key="bt_wstrat")
            if st.button("Fit weights", key="bt_fit"):
                st.session_state["_wfit"] = learn_tech_weights(int(run_id), wstrat)
            fit = st.session_state.get("_wfit")
            if fit and fit.get("error"):
                st.warning(fit["error"])
            elif fit:
                st.markdown(f"**{fit['n_trades']:,} closed trades** · trained on {fit['train_period']} ({fit['train_n']:,}) · "
                            f"tested on {fit['test_period']} ({fit['test_n']:,}) · baseline win rate on the test part "
                            f"{fit['baseline']['test_win']:.1f}%")
                st.dataframe(pd.DataFrame([{"Component": k, "Original": fit["fixed"][k], "Learned": fit["learned"][k],
                                            "Suggested (50/50 blend)": fit["suggested"][k], "Raw coefficient": fit["coef"][k]}
                                           for k in fit["names"]]), hide_index=True)
                if fit["clipped"]:
                    st.caption("Components with a zero or negative coefficient get weight 0 in the learned column: "
                               + ", ".join(fit["clipped"]) + ". For short-term signals several components are identical for "
                               "every signal (the rules require them), so they cannot be learned.")
                st.markdown("**Old vs new weights, on trades the model never saw (test period) and in-sample (train)**")
                st.dataframe(pd.DataFrame([{
                    "Weights": lab, "Test AUC": t["test_auc"], "Test: win rate of top 30% by score %": t["test_top30_win"],
                    "Test: top 50% %": t["test_top50_win"], "Train AUC": t["train_auc"],
                    "Train: top 30% %": t["train_top30_win"]} for lab, t in fit["tests"].items()]), hide_index=True,
                    column_config={c_: st.column_config.NumberColumn(format="%.3f" if "AUC" in c_ else "%.1f")
                                   for c_ in ("Test AUC", "Train AUC", "Test: win rate of top 30% by score %",
                                              "Test: top 50% %", "Train: top 30% %")})
                st.caption("AUC 0.50 = no better than chance. A weight set is only worth adopting if its TEST numbers beat "
                           "the original clearly.")
                if st.button("Save suggested weights (mode stays unchanged)", key="bt_save_w"):
                    cfg_set({"learned_tech_weights": fit["suggested"]})
                    audit("learned_weights_saved", json.dumps(fit["suggested"]), user)
                    st.success(f"Saved. Current mode: {cfg['score_weights_mode']}.")
    with st.expander("📖 Methodology and limitations", expanded=True):
        for n in summary.get("notes", []):
            st.markdown(f"- {n}")
        sk = summary.get("skipped") or {}
        if sk:
            st.markdown(f"**Skipped stocks ({len(sk)}):** " + ", ".join(f"{k} ({v[:60]})" for k, v in list(sk.items())[:25]))
    ui_note = "Backtest results are a simulation and do not represent actual trading. " + cfg["disclaimer"]
    st.caption(ui_note)


# =====================================================================================================
# 21. ADMIN CONSOLE (admin: everything; sub_admin: approve payments and view users)
# =====================================================================================================
ADMIN_TABS = ["📊 Dashboard", "💳 Payments", "👥 Users", "📦 Plans & UPI", "🌐 Universe", "📅 Holidays",
              "⚙️ Signal settings", "🛠 Jobs & logs", "📈 Signals", "📣 Content", "💾 Data & backup", "📤 Export",
              "🧾 Audit"]
SETTINGS_TAB_GROUPS = ["Indicators", "Short-term", "Long-term", "Penny", "Score weights", "Engine", "News", "Backtest",
                       "Security", "Access"]


def _flash_rerun(kind: str, msg: str) -> None:
    st.session_state["_flash"] = (kind, msg)
    st.rerun()


def tab_dashboard() -> None:
    s = admin_stats()
    cards = [("Users", f"{s['users']:,}"), ("Active paid", f"{s['paid']:,}"), ("Revenue (all time)", f"₹{s['revenue']:,}"),
             ("Revenue this month", f"₹{s['month_revenue']:,}"), ("Pending payments", f"{s['pending']:,}"),
             ("Sign-ups (7 days)", f"{s['signups_7d']:,}")]
    if CAPSTONE_EDITION:
        cards = [c for c in cards if c[0] in ("Users", "Sign-ups (7 days)")]
    for col, (label, value) in zip(st.columns(len(cards)), cards):
        with col:
            stat_card(label, value)
    run_status_line(last_finished())
    left, right = st.columns(2)
    pay = payments_df(status="Approved")
    with left:
        if CAPSTONE_EDITION:
            st.subheader("Signals by type")
            sig = v_tracker()
            if sig.empty:
                st.caption("No signals yet - run the daily engine from Jobs & logs.")
            else:
                tc = sig["signal_type"].value_counts()
                st.plotly_chart(_chart_layout(go.Figure(go.Bar(x=tc.index, y=tc.values, marker_color="#22C55E"))),
                                config={"displayModeBar": False}, key="adm_sig")
        else:
            st.subheader("Revenue by month")
            if pay.empty:
                st.caption("No approved payments yet.")
            else:
                pay["month"] = pd.to_datetime(pay["reviewed_at"]).dt.to_period("M").astype(str)
                g = pay.groupby("month")["amount"].sum()
                st.plotly_chart(_chart_layout(go.Figure(go.Bar(x=g.index, y=g.values, marker_color="#22C55E"))),
                                config={"displayModeBar": False}, key="adm_rev")
    with right:
        st.subheader("Users by role")
        users = users_df()
        if not users.empty:
            rc = users["role"].map(ROLE_LABELS).value_counts()
            st.plotly_chart(_chart_layout(go.Figure(go.Bar(x=rc.index, y=rc.values, marker_color="#60A5FA"))),
                            config={"displayModeBar": False}, key="adm_roles")


def tab_payments(user: dict) -> None:
    pend = payments_df(status="Pending")
    st.subheader(f"Pending approvals ({len(pend)})")
    if pend.empty:
        st.success("No payments are waiting for approval.")
    for r in pend.to_dict("records"):
        pid = int(r["id"])
        with st.container(border=True):
            a, b = st.columns([2, 1])
            with a:
                st.markdown(f"**#{pid} · {esc(r['user_email'])}**  \nStep {int(r['step'])} · installment "
                            f"{int(r['installment_no'])} · **₹{int(r['amount']):,}**  \nUTR: `{r['utr']}` · submitted "
                            f"{pd.Timestamp(r['submitted_at']):%d %b %Y %H:%M}")
                b1, b2 = st.columns([1, 2])
                with b1:
                    if st.button("✅ Approve", key=f"ap_{pid}", type="primary"):
                        try:
                            _flash_rerun("success", approve_payment(pid, user))
                        except ValueError as exc:
                            st.error(str(exc))
                with b2:
                    with st.form(f"rej_form_{pid}", clear_on_submit=True):
                        reason = st.text_input("Rejection reason (visible to the user)", key=f"rr_{pid}")
                        if st.form_submit_button("❌ Reject"):
                            try:
                                reject_payment(pid, reason, user)
                                _flash_rerun("info", f"Payment #{pid} rejected.")
                            except ValueError as exc:
                                st.error(str(exc))
            with b:
                stored = r.get("screenshot_path")
                shot = resolve_upload(stored)
                if shot:
                    st.image(str(shot), width=260, caption="Payment screenshot")
                else:
                    st.caption("Screenshot file is not available on this server." if stored else "No screenshot uploaded.")
    st.subheader("All payments")
    status = st.selectbox("Status", ["All", "Pending", "Approved", "Rejected"], key="pay_filter")
    df = payments_df(status=None if status == "All" else status)
    show = df.drop(columns=["screenshot_path"]) if not df.empty else df
    st.dataframe(show, hide_index=True)
    if not show.empty:
        download_buttons(show, "car_payments", key="payments")


def tab_users(user: dict, readonly: bool) -> None:
    df = users_df()
    if df.empty:
        st.info("No users yet.")
        return
    q = st.text_input("Search email / name / phone", key="users_q")
    view = df
    if q:
        view = df[df["email"].str.contains(q, case=False, regex=False)
                  | df["name"].fillna("").str.contains(q, case=False, regex=False)
                  | df["phone"].fillna("").str.contains(q, case=False, regex=False)]
    show = view[["id", "email", "name", "phone", "role", "plan_active", "valid_till", "current_step", "is_blocked",
                 "devices", "created_at", "last_login_at"]]
    st.dataframe(show, hide_index=True, height=min(460, 40 + 35 * max(len(show), 1)))
    download_buttons(show, "car_users", key="users")
    if readonly:
        st.caption("Sub-admins can view users only.")
        return
    st.divider()
    st.subheader("Manage a user")
    labels = {int(r.id): f"#{r.id} · {r.email} ({ROLE_LABELS.get(r.role, r.role)})" for r in df.itertuples(index=False)}
    opts = [int(i) for i in (view["id"].tolist() or df["id"].tolist())]
    uid = st.selectbox("User", opts, format_func=lambda i: labels.get(i, str(i)), key="manage_uid")
    u = load_user(uid)
    if not u:
        return
    stt = subscription_status(uid)
    plan_txt = (f"valid {fdate(stt['start'])} → {fdate(stt['end'])} ({stt['days_left']} trading days left)"
                if stt.get("active") else "no active plan")
    st.markdown(f"{badge(ROLE_LABELS.get(u['role'], u['role']), 'purple' if u['role'] == 'admin' else 'blue')}"
                f"{badge('Blocked', 'red') if u['is_blocked'] else ''}{badge('Complimentary', 'green') if u['comp_paid'] else ''} "
                f"<span class='muted'>Step {u['current_step']} (installments paid: {u['current_installment']}) · "
                f"{esc(plan_txt)}</span>", unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        with st.form(f"ext_{uid}"):
            st.markdown("**Extend subscription for free**")
            n = st.number_input("Trading days", min_value=1, max_value=750, value=5, step=1)
            note = st.text_input("Note (optional)")
            if st.form_submit_button("Extend"):
                try:
                    _flash_rerun("success", extend_subscription(uid, int(n), user, note))
                except ValueError as exc:
                    st.error(str(exc))
        plans = get_plans(active_only=False)
        if plans:
            steps = [p["step"] for p in plans]
            names = {p["step"]: p["name"] for p in plans}
            with st.form(f"step_{uid}"):
                st.markdown("**Move to a ladder step**")
                step = st.selectbox("Step", steps, index=steps.index(u["current_step"]) if u["current_step"] in steps else 0,
                                    format_func=lambda s_: f"Step {s_} · {names.get(s_, '')}")
                grant = st.checkbox("Also activate this step's validity now (complimentary)")
                if st.form_submit_button("Move"):
                    try:
                        _flash_rerun("success", set_ladder_step(uid, int(step), user, grant))
                    except ValueError as exc:
                        st.error(str(exc))
        with st.form(f"role_{uid}"):
            st.markdown("**Role**")
            role = st.selectbox("Role", list(ROLES), index=list(ROLES).index(u["role"]), format_func=lambda r_: ROLE_LABELS.get(r_, r_))
            cancel = st.checkbox("When setting FREE, also cancel active subscriptions", value=True)
            st.caption("Paid = complimentary paid access without expiry (until removed). Admin / Sub-admin also see "
                       "every signal page.")
            if st.form_submit_button("Save role"):
                try:
                    _flash_rerun("success", admin_set_role(uid, role, user, cancel))
                except ValueError as exc:
                    st.error(str(exc))
    with c2:
        with st.form(f"block_{uid}"):
            st.markdown("**Block / unblock**")
            reason = st.text_input("Reason (shown to the user)", value=u["block_reason"])
            if st.form_submit_button("Unblock user" if u["is_blocked"] else "Block user"):
                try:
                    set_blocked(uid, not u["is_blocked"], reason, user)
                    _flash_rerun("success", f"{u['email']} {'unblocked' if u['is_blocked'] else 'blocked'}.")
                except ValueError as exc:
                    st.error(str(exc))
        st.markdown("**Security**")
        b1, b2, b3 = st.columns(3)
        if b1.button("🔑 Reset password", key=f"rp_{uid}"):
            st.session_state[f"_temp_{uid}"] = admin_reset_password(uid, user)
        if b2.button("Log out everywhere", key=f"lo_{uid}"):
            logout_everywhere(uid)
            st.success("All sessions of this user were logged out.")
        if b3.button("Cancel plans", key=f"cs_{uid}"):
            _flash_rerun("info", f"Cancelled {cancel_active(uid, user)} active validity period(s). "
                                 "The user drops to FREE on next load.")
        temp = st.session_state.get(f"_temp_{uid}")
        if temp:
            st.code(temp)
            st.caption("Temporary password — share it privately. The user must set a new password at next login.")
        with st.form(f"del_{uid}"):
            st.markdown("**Delete user** (payments are kept for your records)")
            confirm = st.text_input("Type the user's email to confirm")
            if st.form_submit_button("🗑 Delete permanently"):
                if confirm.strip().lower() != u["email"]:
                    st.error("Email does not match.")
                else:
                    try:
                        delete_user(uid, user)
                        _flash_rerun("success", f"Deleted {u['email']}.")
                    except ValueError as exc:
                        st.error(str(exc))
    st.markdown("**Devices & IP addresses**")
    st.dataframe(devices_df(uid), hide_index=True)
    shared = shared_device_users(uid)
    if not shared.empty:
        st.warning("These other accounts used the same device ID or public IP:")
        st.dataframe(shared, hide_index=True)
    if st.button("♻️ Reset device lock (remove all stored devices and IPs)", key=f"rd_{uid}"):
        _flash_rerun("success", f"Removed {reset_devices(uid, user)} device record(s).")
    with st.expander("Validity periods"):
        st.dataframe(subscriptions_df(uid), hide_index=True)
    with st.expander("Payments of this user"):
        st.dataframe(payments_df(user_id=uid).drop(columns=["screenshot_path"]), hide_index=True)


def tab_plans(user: dict) -> None:
    st.subheader("Subscription ladder")
    df = plans_df()
    st.caption("Users buy steps in order. Installments: 1 = one-time, N = monthly × N, 0 = ongoing. "
               "Leave the description empty to auto-generate it.")
    edited = st.data_editor(df, hide_index=True, num_rows="fixed", key="plans_editor", disabled=["id", "step"],
                            column_config={
                                "duration_unit": st.column_config.SelectboxColumn("Unit", options=["trading_days", "months"],
                                                                                  required=True),
                                "price": st.column_config.NumberColumn("Price (₹)", min_value=1, step=1),
                                "duration_value": st.column_config.NumberColumn("Validity per installment", min_value=1, step=1),
                                "installments": st.column_config.NumberColumn("Installments", min_value=0, step=1),
                                "is_active": st.column_config.CheckboxColumn("Active")})
    if st.button("💾 Save plans", key="save_plans"):
        try:
            _flash_rerun("success", f"Saved {save_plans(edited, user)} plan(s).")
        except (ValueError, TypeError) as exc:
            st.error(str(exc))
    with st.expander("➕ Add a new step"):
        with st.form("add_plan"):
            a1, a2, a3 = st.columns(3)
            step = a1.number_input("Step number", min_value=1, value=int(df["step"].max() + 1) if not df.empty else 1)
            name = a2.text_input("Step name", value="New step")
            price = a3.number_input("Step price (₹)", min_value=1, value=1000)
            a4, a5, a6 = st.columns(3)
            unit = a4.selectbox("Unit", ["trading_days", "months"])
            value = a5.number_input("Validity per installment", min_value=1, value=1)
            inst = a6.number_input("Installments (0 = ongoing)", min_value=0, value=1)
            if st.form_submit_button("Add step"):
                try:
                    add_plan(int(step), name, int(price), unit, int(value), int(inst), user)
                    _flash_rerun("success", f"Step {int(step)} added.")
                except ValueError as exc:
                    st.error(str(exc))
    st.subheader("UPI details")
    cfg = cfg_all()
    with st.form("upi_form"):
        u1, u2 = st.columns(2)
        upi = u1.text_input("UPI ID", value=cfg["upi_id"])
        payee = u2.text_input("Payee name", value=cfg["payee_name"])
        if st.form_submit_button("Save UPI details"):
            if "@" not in upi:
                st.error("A UPI ID looks like name@bank.")
            else:
                cfg_set({"upi_id": upi.strip(), "payee_name": payee.strip()})
                audit("upi_updated", f"{upi} / {payee}", user)
                _flash_rerun("success", "UPI details saved.")
    uri = upi_uri(10, "CAR test")
    q1, q2 = st.columns([1, 3])
    with q1:
        st.image(qr_png(uri), width=180, caption="Preview (₹10)")
    with q2:
        st.code(uri)


def _list_editor(title: str, df: pd.DataFrame, key: str, save_fn, import_fn, reset_fn, user: dict) -> None:
    st.subheader(title)
    active = int(df["is_active"].sum()) if not df.empty else 0
    st.caption(f"{len(df)} symbols · {active} active. Add rows at the bottom, untick 'is_active' to pause a symbol. "
               "Symbols are NSE codes (\".NS\" is added automatically).")
    edited = st.data_editor(df, num_rows="dynamic", hide_index=True, key=f"{key}_editor", height=360,
                            column_config={"symbol": st.column_config.TextColumn("Symbol", required=True),
                                           "is_active": st.column_config.CheckboxColumn("is_active", default=True)})
    c1, c2 = st.columns(2)
    if c1.button("💾 Save list", key=f"{key}_save"):
        try:
            n = save_fn(edited, user)
            v_clear()
            _flash_rerun("success", f"Saved {n} symbols.")
        except ValueError as exc:
            st.error(str(exc))
    with c2.popover("↺ Reset to default"):
        st.write("Replace the whole list with the default list built into the app?")
        if st.button("Yes, reset", key=f"{key}_reset"):
            n = reset_fn(user)
            v_clear()
            _flash_rerun("success", f"Reset to default ({n} symbols).")
    up = st.file_uploader("Upload CSV (symbol[,name,sector]) or TXT (one symbol per line)", type=["csv", "txt"],
                          key=f"{key}_upload")
    mode = st.radio("Import mode", ["Replace", "Append"], horizontal=True, key=f"{key}_mode")
    if up is not None and st.button("📤 Import file", key=f"{key}_import"):
        try:
            parsed = parse_upload(up.getvalue(), up.name)
            if parsed.empty:
                st.error("No valid symbols found in the file.")
            else:
                n = import_fn(parsed, mode, user)
                v_clear()
                _flash_rerun("success", f"Imported — list now has {n} symbols.")
        except Exception as exc:
            st.error(f"Could not read the file: {exc}")


def tab_universe(user: dict) -> None:
    fixes = pending_symbol_fixes()
    if fixes:
        st.warning("Some codes in your stock list do not exist on Yahoo Finance and fail on every run: "
                   + "; ".join(f"**{o}** → **{n}** ({nm})" for o, n, nm in fixes))
        if st.button("Apply these corrections to my stock list", key="apply_fixes"):
            done = apply_symbol_fixes(user)
            v_clear()
            _flash_rerun("success", f"Renamed {done} symbol(s). Run the engine to download their prices.")
    _list_editor("Stock universe (F&O + Nifty 200)", universe_df(), "uni", save_universe, import_universe,
                 reset_universe, user)
    st.divider()
    _list_editor("Penny / Micro watchlist", penny_df().drop(columns=["added_at"], errors="ignore"), "pen", save_penny,
                 import_penny, reset_penny, user)
    st.caption("Rows with source 'news' were added automatically from strong positive news and are removed after the "
               "configured number of days.")


def tab_holidays(user: dict) -> None:
    st.subheader("NSE holiday calendar")
    st.info("Trading days = weekdays minus these holidays. Subscription validity and the scheduler use this calendar. "
            "2027 dates are provisional: NSE publishes the official list around mid-December — please verify and edit.")
    edited = st.data_editor(holidays_df(), num_rows="dynamic", hide_index=True, key="hol_editor", height=420,
                            column_config={"date": st.column_config.DateColumn("Date", format="DD MMM YYYY", required=True),
                                           "description": st.column_config.TextColumn("Holiday")})
    c1, c2 = st.columns(2)
    if c1.button("💾 Save holidays", key="hol_save"):
        n = save_holidays(edited)
        audit("holidays_saved", f"{n} holidays", user)
        _flash_rerun("success", f"Saved {n} holidays.")
    with c2.popover("↺ Reset to default"):
        if st.button("Yes, reset holidays", key="hol_reset"):
            n = reset_holidays()
            audit("holidays_reset", f"{n} holidays", user)
            _flash_rerun("success", f"Reset to the default calendar ({n} holidays).")
    up = st.file_uploader("Upload CSV with columns date, description", type=["csv"], key="hol_up")
    if up is not None and st.button("📤 Import holidays", key="hol_import"):
        try:
            n = save_holidays(pd.read_csv(up))
            audit("holidays_imported", f"{n}", user)
            _flash_rerun("success", f"Imported {n} holidays.")
        except Exception as exc:
            st.error(f"Could not read the file: {exc}")
    d, nxt = today_ist(), []
    while len(nxt) < 8:
        d = next_trading_day(d)
        nxt.append(d.strftime("%a %d %b"))
    st.caption("Next trading days: " + " · ".join(nxt))


def tab_settings(user: dict) -> None:
    st.caption("Every parameter, threshold and weight used by the engine. Changes apply from the next engine run.")
    cfg = cfg_all(force=True)
    groups = cfg_groups()
    ver = st.session_state.get("_settings_ver", 0)
    for group in SETTINGS_TAB_GROUPS:
        keys = groups.get(group, [])
        if not keys:
            continue
        with st.expander(group, expanded=group == "Short-term"):
            with st.form(f"settings_{group}"):
                values = {}
                for k in keys:
                    _default, typ, _grp, label, help_text = SETTING_DEFAULTS[k]
                    cur, wkey, help_text = cfg[k], f"set_{k}_{ver}", help_text or None
                    if typ == "bool":
                        values[k] = st.checkbox(label, value=bool(cur), help=help_text, key=wkey)
                    elif typ == "int":
                        values[k] = st.number_input(label, value=int(cur), step=1, help=help_text, key=wkey)
                    elif typ == "float":
                        values[k] = st.number_input(label, value=float(cur), step=0.5, format="%.2f", help=help_text, key=wkey)
                    elif typ.startswith("choice:"):
                        options = typ.split(":", 1)[1].split("|")
                        values[k] = st.selectbox(label, options, index=options.index(cur) if cur in options else 0,
                                                 help=help_text, key=wkey)
                    elif typ == "json":
                        values[k] = st.text_area(label, value=json.dumps(cur, indent=1, ensure_ascii=False), height=260,
                                                 help=help_text, key=wkey)
                    elif typ == "text":
                        values[k] = st.text_area(label, value=str(cur), help=help_text, key=wkey)
                    else:
                        values[k] = st.text_input(label, value=str(cur), help=help_text, key=wkey)
                s1, s2 = st.columns(2)
                save = s1.form_submit_button("💾 Save")
                reset = s2.form_submit_button("↺ Reset this group to defaults")
            if save:
                try:
                    for k in keys:
                        if SETTING_DEFAULTS[k][1] == "json":
                            parsed = json.loads(values[k])
                            if k == "news_feeds" and (not isinstance(parsed, list)
                                                      or not all(isinstance(x, dict) and x.get("url") for x in parsed)):
                                raise ValueError("Feeds must be a JSON list of {\"source\": ..., \"url\": ...}")
                            if k == "learned_tech_weights" and not isinstance(parsed, dict):
                                raise ValueError("Learned weights must be a JSON object of name: weight")
                            values[k] = parsed
                    cfg_set(values)
                    audit("settings_saved", f"{group}: {json.dumps(values, default=str)[:1500]}", user)
                    _flash_rerun("success", f"{group} settings saved.")
                except (ValueError, json.JSONDecodeError) as exc:
                    st.error(f"Not saved: {exc}")
            if reset:
                cfg_reset(keys)
                st.session_state["_settings_ver"] = ver + 1
                audit("settings_reset", group, user)
                _flash_rerun("success", f"{group} settings reset to defaults.")


def tab_jobs(user: dict) -> None:
    st.subheader("Run jobs manually")
    if get_running():
        engine_panel(user, key="admin_jobs")
    else:
        cols = st.columns(3)
        for i, job in enumerate(["daily", "prices", "news", "events", "fundamentals", "tracker", "backtest", "summaries"]):
            with cols[i % 3]:
                if st.button(f"▶ {JOB_LABELS[job]}", key=f"job_{job}"):
                    ok, msg, _rid = start_job(job, user["email"])
                    if ok:
                        st.toast(msg)
                        st.rerun()
                    else:
                        st.warning(msg)
        run_status_line(last_finished())
    st.caption("Schedule `python car_scanner.py --job daily` at 4:30 PM IST on weekdays and `--job news` every 2 hours "
               "(on Windows: `python car_scanner.py --install-task`). Scheduler runs also show progress here.")
    cfg_now = cfg_all()
    with st.expander(f"📰 Re-score stored news with the current sentiment engine ({cfg_now['sentiment_engine']})"):
        st.caption("Scores the most recent 400 stored articles that mention a stock with the selected engine "
                   "(results are cached, so nothing is scored twice). With the 'llm' engine this uses your Anthropic API credit.")
        if st.button("Re-score now", key="rescore_news"):
            with st.spinner("Scoring…"):
                n_done, notes_ = rescore_stored_news(str(cfg_now["sentiment_engine"]), cfg_now)
            v_clear()
            _flash_rerun("success", f"Re-scored {n_done} article(s)." + ((" " + "; ".join(notes_)) if notes_ else ""))
    st.subheader("Run logs")
    logs = recent_runs(100)
    if logs.empty:
        st.caption("No runs yet.")
        return
    st.dataframe(logs, hide_index=True, height=320)
    rid = st.selectbox("Show details of run", logs["id"].tolist(), key="log_pick")
    det = run_details(int(rid))
    if det:
        if det.get("notes"):
            st.markdown("\n".join(f"- {esc(n)}" for n in det["notes"]))
        f1, f2 = st.columns(2)
        with f1:
            st.markdown(f"**Failed ({len(det.get('failures') or [])})**")
            if det.get("failures"):
                st.dataframe(pd.DataFrame(det["failures"]), hide_index=True, height=300)
        with f2:
            st.markdown(f"**Skipped ({len(det.get('skipped') or [])})**")
            if det.get("skipped"):
                st.dataframe(pd.DataFrame(det["skipped"]), hide_index=True, height=300)
    with st.expander("Troubleshooting"):
        st.write("If a run was killed (PC shut down, app restarted) it stays 'running' for up to 30 minutes. "
                 "You can clear it now:")
        if st.button("Force-clear running flag", key="force_clear"):
            _flash_rerun("info", f"Cleared {force_clear_running(user['email'])} run(s).")


def _set_signals(ids: list[int], hidden: bool | None, user: dict) -> None:
    with session_scope() as s:
        if hidden is None:
            s.execute(delete(Signal).where(Signal.id.in_(ids)))
        else:
            s.execute(update(Signal).where(Signal.id.in_(ids)).values(is_hidden=hidden))
    audit("signals_deleted" if hidden is None else ("signals_hidden" if hidden else "signals_unhidden"),
          ",".join(map(str, ids))[:1500], user)
    v_clear()
    st.session_state["_sig_ver"] = st.session_state.get("_sig_ver", 0) + 1


def tab_signals(user: dict) -> None:
    df = read_df(select(Signal.id, Signal.signal_date, Signal.signal_type, Signal.symbol, Signal.name, Signal.entry,
                        Signal.sl, Signal.target1, Signal.score, Signal.status, Signal.current_change_pct,
                        Signal.is_hidden).order_by(Signal.signal_date.desc(), Signal.id.desc()))
    if df.empty:
        st.info("No signals yet.")
        return
    c1, c2, c3, c4 = st.columns([1.4, 1.6, 1.2, 1.6])
    types_ = c1.multiselect("Type", list(TYPE_LABELS), default=list(TYPE_LABELS), key="as_type")
    statuses = c2.multiselect("Status", list(STATUSES), default=list(STATUSES), key="as_status")
    hidden_only = c3.checkbox("Hidden only", key="as_hidden")
    q = c4.text_input("Search symbol", key="as_q")
    f = df[df["signal_type"].isin(types_) & df["status"].isin(statuses)]
    if hidden_only:
        f = f[f["is_hidden"].astype(bool)]
    if q:
        f = f[f["symbol"].str.contains(q, case=False, regex=False)]
    view = f.copy()
    view.insert(0, "Select", False)
    edited = st.data_editor(view, hide_index=True, key=f"sig_editor_{st.session_state.get('_sig_ver', 0)}",
                            disabled=[c for c in view.columns if c != "Select"], height=420,
                            column_config={"Select": st.column_config.CheckboxColumn("Select", default=False)})
    ids = [int(i) for i in edited.loc[edited["Select"].astype(bool), "id"].tolist()]
    b1, b2, b3, b4 = st.columns(4)
    if b1.button(f"🙈 Hide ({len(ids)})", disabled=not ids, key="sig_hide"):
        _set_signals(ids, True, user)
        _flash_rerun("success", f"Hidden {len(ids)} signal(s).")
    if b2.button(f"👁 Unhide ({len(ids)})", disabled=not ids, key="sig_unhide"):
        _set_signals(ids, False, user)
        _flash_rerun("success", f"Unhidden {len(ids)} signal(s).")
    confirm = b3.checkbox("Confirm delete", key="sig_confirm")
    if b4.button(f"🗑 Delete ({len(ids)})", disabled=not (ids and confirm), key="sig_delete"):
        _set_signals(ids, None, user)
        _flash_rerun("success", f"Deleted {len(ids)} signal(s).")
    st.caption("Hidden signals disappear from all user pages (including the tracker). Deleting is permanent.")


def tab_content(user: dict) -> None:
    cfg = cfg_all(force=True)
    st.subheader("📣 Announcement banner (shown to all users)")
    with st.form("ann_form", clear_on_submit=True):
        msg = st.text_area("Message", placeholder="e.g. Markets closed tomorrow for a holiday.")
        level = st.selectbox("Style", ["info", "success", "warning"])
        if st.form_submit_button("Post announcement") and msg.strip():
            with session_scope() as s:
                s.add(Announcement(message=msg.strip()[:2000], level=level, is_active=True, created_by=user["email"],
                                   created_at=now_ist()))
            audit("announcement_posted", msg[:300], user)
            _flash_rerun("success", "Announcement posted.")
    with session_scope() as s:
        active = [(a.id, a.message, a.level, a.created_at) for a in s.scalars(
            select(Announcement).where(Announcement.is_active.is_(True)).order_by(Announcement.id.desc())).all()]
    for aid, message, level, created in active:
        a1, a2 = st.columns([5, 1])
        a1.markdown(f"{badge(level, 'blue')} {esc(message)} <span class='muted'>· {created:%d %b %H:%M}</span>",
                    unsafe_allow_html=True)
        if a2.button("Remove", key=f"ann_rm_{aid}"):
            with session_scope() as s:
                s.execute(update(Announcement).where(Announcement.id == aid).values(is_active=False))
            _flash_rerun("info", "Announcement removed.")
    st.subheader("⚖️ Disclaimer (footer on every page)")
    with st.form("disc_form"):
        text = st.text_area("Disclaimer text", value=cfg["disclaimer"], height=120)
        d1, d2 = st.columns(2)
        if d1.form_submit_button("💾 Save disclaimer"):
            cfg_set({"disclaimer": text.strip() or DISCLAIMER})
            audit("disclaimer_saved", text[:500], user)
            _flash_rerun("success", "Disclaimer saved.")
        if d2.form_submit_button("↺ Restore default text"):
            cfg_reset(["disclaimer"])
            _flash_rerun("success", "Default disclaimer restored.")
    st.subheader("🎨 Branding")
    with st.form("brand_form"):
        b1, b2, b3 = st.columns(3)
        brand = b1.text_input("App name", value=cfg["brand_name"])
        owner = b2.text_input("Owner name", value=cfg["owner_name"])
        contact = b3.text_input("Support contact (WhatsApp / email)", value=cfg["support_contact"])
        if st.form_submit_button("💾 Save branding"):
            cfg_set({"brand_name": brand.strip() or SETTING_DEFAULTS["brand_name"][0],
                     "owner_name": owner.strip() or SETTING_DEFAULTS["owner_name"][0], "support_contact": contact.strip()})
            audit("branding_saved", f"{brand} / {owner}", user)
            _flash_rerun("success", "Branding saved.")
    logo = logo_path()
    if logo:
        st.image(str(logo), width=160, caption="Current logo")
    up = st.file_uploader("Upload logo (PNG / JPG / WEBP, max 2 MB)", type=["png", "jpg", "jpeg", "webp"], key="logo_up")
    l1, l2 = st.columns(2)
    if up is not None and l1.button("Save logo", key="logo_save"):
        data = up.getvalue()
        if len(data) > 2 * 1024 * 1024:
            st.error("Logo must be under 2 MB.")
        else:
            name = f"logo.{up.name.rsplit('.', 1)[-1].lower()}"
            for old in UPLOAD_DIR.glob("logo.*"):
                old.unlink(missing_ok=True)
            (UPLOAD_DIR / name).write_bytes(data)
            cfg_set({"logo_file": name})
            audit("logo_uploaded", name, user)
            _flash_rerun("success", "Logo saved.")
    if logo and l2.button("Remove logo", key="logo_rm"):
        logo.unlink(missing_ok=True)
        cfg_set({"logo_file": ""})
        _flash_rerun("info", "Logo removed.")


def tab_data(user: dict) -> None:
    st.subheader("Where your data is stored")
    live = db_path()
    if live is None:
        st.info("This app uses an external database (DATABASE_URL), so backups are handled by that service.")
        return
    size_mb = live.stat().st_size / 1e6 if live.exists() else 0.0
    st.markdown(f"**Location:** {DATA_LOCATION}  \n**Data folder:** `{DATA_DIR}`  \n**Database:** `{live.name}` "
                f"({size_mb:.1f} MB) · payment screenshots in `uploads`, backups in `backups`")
    if ON_ONEDRIVE:
        st.success("✅ Linked with OneDrive — the database, payment screenshots and backups sync to your OneDrive "
                   "automatically, and the folder is kept available offline on this computer.")
        st.caption("Use the app on one computer at a time: OneDrive copies whole files and cannot merge changes made on "
                   "two computers at once. On a new computer, just run the app there — it finds this folder in OneDrive.")
    else:
        st.warning("This data folder is not inside OneDrive, so it is not backed up to the cloud. Sign in to OneDrive "
                   "on this computer (or set APP_DATA_DIR) and restart the app.")
    other = other_computer_active()
    if other:
        st.warning(f"⚠️ Computer '{other}' used this database in the last few minutes.")
    conflicts = sorted(p.name for p in DATA_DIR.glob("*.db") if p.name != "app.db")
    if conflicts:
        st.error("OneDrive conflict copies found (the database was changed on two computers): " + ", ".join(conflicts)
                 + ". The app keeps using app.db; restore a backup below if something is missing.")
    if os.name == "nt" and st.button("📂 Open data folder", key="open_data_dir"):
        try:
            os.startfile(str(DATA_DIR))  # opens File Explorer on the computer running the app
        except Exception as exc:
            st.error(f"Could not open the folder: {exc}")
    st.subheader("Backups")
    st.caption("A backup is taken automatically once a day (after the daily engine run, or when the app starts). "
               "The newest 20 automatic backups are kept; manual backups are never deleted automatically.")
    backups = list_backups()
    c1, c2 = st.columns(2)
    with c1:
        if st.button("💾 Back up now", key="backup_now"):
            dest = backup_database("manual")
            audit("database_backup", dest.name if dest else "-", user)
            _flash_rerun("success", f"Backup saved: {dest.name}" if dest else "Nothing to back up yet.")
    with c2:
        if backups:
            st.download_button("⬇️ Download latest backup", data=backups[0].read_bytes(),
                               file_name=f"car_scanner_{backups[0].name}", key="dl_backup",
                               mime="application/octet-stream")
    if not backups:
        st.caption("No backups yet.")
        return
    st.dataframe(pd.DataFrame([{"Backup": p.name, "Size (MB)": round(p.stat().st_size / 1e6, 2),
                                "Created": datetime.fromtimestamp(p.stat().st_mtime).strftime("%d %b %Y %H:%M")}
                               for p in backups]), hide_index=True, height=min(360, 40 + 35 * len(backups)))
    with st.expander("♻️ Restore from a backup"):
        pick = st.selectbox("Backup to restore", [p.name for p in backups], key="restore_pick")
        sure = st.checkbox("I understand this replaces ALL current data with the selected backup "
                           "(the current data is backed up first).", key="restore_sure")
        if st.button("Restore now", key="restore_go", disabled=not sure):
            try:
                msg = restore_database(BACKUP_DIR / pick, user)
                v_clear()
                _flash_rerun("success", msg)
            except ValueError as exc:
                st.error(str(exc))


def tab_export(user: dict) -> None:
    st.subheader("Export any table to Excel")
    tables = sorted(Base.metadata.tables.keys())
    t = st.selectbox("Table", tables, index=tables.index("signals") if "signals" in tables else 0, key="exp_table")
    if st.button("Prepare Excel", key="exp_prepare"):
        tbl = Base.metadata.tables[t]
        stmt = select(tbl)
        if t == "prices":
            stmt = stmt.order_by(tbl.c.date.desc()).limit(300000)
        df = read_df(stmt)
        if "password_hash" in df.columns:
            df = df.drop(columns=["password_hash"])
        st.session_state["_export"] = (t, to_excel({t: df}), len(df))
        audit("table_exported", t, user)
    prepared = st.session_state.get("_export")
    if prepared and prepared[0] == t:
        st.download_button(f"⬇️ Download {t}.xlsx ({prepared[2]:,} rows)", data=prepared[1],
                           file_name=f"car_{t}_{now_ist():%Y%m%d_%H%M}.xlsx", key="exp_dl",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def tab_audit() -> None:
    df = read_df(select(AuditLog.created_at, AuditLog.user_email, AuditLog.action, AuditLog.details)
                 .order_by(AuditLog.id.desc()).limit(1000))
    q = st.text_input("Filter (email / action / text)", key="audit_q")
    if q and not df.empty:
        df = df[df.apply(lambda r: q.lower() in " ".join(str(v) for v in r.values).lower(), axis=1)]
    st.dataframe(df, hide_index=True, height=520)


def page_admin() -> None:
    user = guard("admin")
    if not user:
        return
    is_admin = user["role"] == "admin"
    page_header("🛠 Admin", "Full control panel" if is_admin else "Sub-admin: approve payments and view users")
    if not is_admin:
        t_pay, t_users = st.tabs(["💳 Payments", "👥 Users"])
        with t_pay:
            tab_payments(user)
        with t_users:
            tab_users(user, readonly=True)
        return
    renderers = [tab_dashboard, lambda: tab_payments(user), lambda: tab_users(user, readonly=False),
                 lambda: tab_plans(user), lambda: tab_universe(user), lambda: tab_holidays(user),
                 lambda: tab_settings(user), lambda: tab_jobs(user), lambda: tab_signals(user),
                 lambda: tab_content(user), lambda: tab_data(user), lambda: tab_export(user), tab_audit]
    pairs = list(zip(ADMIN_TABS, renderers))
    if CAPSTONE_EDITION:
        pairs = [(n, r) for n, r in pairs if n not in ("💳 Payments", "📦 Plans & UPI")]
    tabs = st.tabs([n for n, _ in pairs])
    for tab, (_, render) in zip(tabs, pairs):
        with tab:
            render()


# =====================================================================================================
# 22. STREAMLIT ENTRY POINT
# =====================================================================================================
def _pages_for(role: str) -> dict[str, list]:
    paid = role in PAID_ACCESS
    P = st.Page
    sections: dict[str, list] = {}
    PAGES.clear()
    if paid:
        PAGES.update(
            dashboard=P(page_dashboard, title="Dashboard", icon="📊", url_path="dashboard", default=True),
            scan=P(page_scan, title="Scan", icon="🔎", url_path="scan"),
            buy_levels=P(page_buy_levels, title="Breakout Levels", icon="🎯", url_path="buy-levels"),
            stock_detail=P(page_stock_detail, title="Stock Detail", icon="📈", url_path="stock-detail"),
            penny=P(page_penny, title="Penny / Micro", icon="🪙", url_path="penny"),
        )
        sections["Signals"] = [PAGES[k] for k in ("dashboard", "scan", "buy_levels", "stock_detail", "penny")]
    PAGES["tracker"] = P(page_tracker, title="Target Tracker", icon="🏆", url_path="tracker", default=not paid)
    PAGES["backtest"] = P(page_backtest, title="Backtest", icon="🧪", url_path="backtest")
    sections["Performance"] = [PAGES["tracker"], PAGES["backtest"]]
    if not CAPSTONE_EDITION:
        PAGES["subscribe"] = P(page_subscribe, title="Subscribe", icon="💳", url_path="subscribe")
        sections["Account"] = [PAGES["subscribe"]]
    if role in ("admin", "sub_admin"):
        PAGES["admin"] = P(page_admin, title="Admin", icon="🛠", url_path="admin")
        sections["Admin"] = [PAGES["admin"]]
    return sections


def streamlit_main() -> None:
    st.set_page_config(page_title=APP_NAME, page_icon="📈", layout="wide", initial_sidebar_state="auto")
    try:
        init_db()
    except Exception as exc:
        st.error(f"Could not open the database: {exc}")
        st.stop()
    singleton("startup_backup", lambda: auto_backup_if_due(20) or True)  # once per app start
    other_host = other_computer_active()
    touch_host_marker()
    inject_css()
    get_device_id()
    flush_cookies()
    user = current_user()
    if user is None:
        pg = st.navigation([st.Page(page_login, title="Log in", icon="🔐", url_path="login", default=True)],
                           position="hidden")
        pg.run()
        footer()
        flush_cookies()
        return
    user = sync_role(user)  # plan expiry check on every page load
    changed = user.get("role_changed_from")
    if changed == "paid" and user["role"] == "free":
        st.session_state["_flash"] = ("warning", "Your subscription has ended — you are now on the FREE plan. "
                                                 "Renew any time from the Subscribe page.")
    elif changed == "free" and user["role"] == "paid":
        st.session_state["_flash"] = ("success", "Your plan is active — all signal pages are unlocked.")
    st.session_state["_user"] = user
    sections = _pages_for(user["role"])
    pg = st.navigation(sections, position="hidden")
    sidebar(user, sections)
    announcements()
    flash()
    if other_host and user["role"] in ("admin", "sub_admin"):
        st.warning(f"⚠️ The database in your OneDrive was also used on computer '{other_host}' in the last few minutes. "
                   "Use the app on one computer at a time — OneDrive cannot merge database changes.")
    if user.get("must_change_password"):
        force_password_change(user)
    else:
        pg.run()
    footer()
    flush_cookies()


# =====================================================================================================
# 23. COMMAND LINE: launcher, scheduled jobs, Windows tasks, requirements
# =====================================================================================================
THEME_FLAGS = ["--theme.base=dark", "--theme.primaryColor=#22C55E", "--theme.backgroundColor=#0B0F14",
               "--theme.secondaryBackgroundColor=#141A22", "--theme.textColor=#E6EDF3",
               "--client.toolbarMode=minimal", "--client.showSidebarNavigation=false", "--server.maxUploadSize=10",
               "--browser.gatherUsageStats=false", "--server.headless=true", "--server.runOnSave=false",
               "--server.fileWatcherType=none", "--global.developmentMode=false"]
TASK_DAILY, TASK_NEWS = "CAR Scanner - Daily Engine", "CAR Scanner - News (2h)"


def _free_port(start: int) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start


def _setup_cli_logging() -> logging.Logger:
    if sys.stdout is not None:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if sys.stdout is not None:
        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(fmt)
        root.addHandler(console)
    logfile = logging.FileHandler(LOG_DIR / f"run_{now_ist():%Y%m%d}.log", encoding="utf-8")
    logfile.setFormatter(fmt)
    root.addHandler(logfile)
    return logging.getLogger("car.cli")


def cli_run_job(job: str, force: bool) -> int:
    lg = _setup_cli_logging()
    init_db()
    today = today_ist()
    if job in ("daily", "prices") and not force and not is_trading_day(today):
        lg.info("%s is not an NSE trading day - nothing to do (use --force to run anyway).", today)
        return 0
    lg.info("Starting job '%s' (%s). Data folder: %s", job, JOB_LABELS.get(job, job), DATA_DIR)
    try:
        run_id, status = run_blocking(job, triggered_by=f"scheduler ({job})")
    except RuntimeError as exc:
        lg.warning("Not started: %s", exc)
        return 2
    run = get_run(run_id)
    lg.info("Run #%s finished with status '%s'. %s", run_id, status, (run.message if run else "")[:2000])
    return 0 if status in ("success", "partial") else 1


def cli_install_tasks() -> int:
    if os.name != "nt":
        print("Automatic task setup is for Windows. On Linux/macOS add these cron lines (CRON_TZ=Asia/Kolkata):\n"
              f"  30 16 * * 1-5  \"{sys.executable}\" \"{APP_FILE}\" --job daily\n"
              f"  15 9-21/2 * * 1-5  \"{sys.executable}\" \"{APP_FILE}\" --job news")
        return 0
    if FROZEN:  # CAR_Scanner.exe runs its own jobs
        target = f'"{Path(sys.executable).resolve()}"'
    else:
        exe = Path(sys.executable)
        pythonw = exe.with_name("pythonw.exe")
        target = f'"{pythonw if pythonw.exists() else exe}" "{APP_FILE}"'
    days = "MON,TUE,WED,THU,FRI"
    commands = [
        ["schtasks", "/Create", "/F", "/TN", TASK_DAILY, "/SC", "WEEKLY", "/D", days, "/ST", "16:30",
         "/TR", f"{target} --job daily --no-install"],
        ["schtasks", "/Create", "/F", "/TN", TASK_NEWS, "/SC", "WEEKLY", "/D", days, "/ST", "09:00", "/RI", "120",
         "/DU", "12:00", "/TR", f"{target} --job news --no-install"],
    ]
    ok = True
    for cmd in commands:
        res = subprocess.run(cmd, capture_output=True, text=True)
        print((res.stdout or res.stderr).strip())
        ok = ok and res.returncode == 0
    if ok:
        print(f"\nScheduled: '{TASK_DAILY}' Mon-Fri 4:30 PM and '{TASK_NEWS}' every 2 hours from 9 AM "
              f"(your PC clock must be on IST). Logs: {LOG_DIR}")
    return 0 if ok else 1


def cli_backup() -> int:
    lg = _setup_cli_logging()
    init_db()
    dest = backup_database("manual")
    lg.info("Data folder: %s (%s)", DATA_DIR, DATA_LOCATION)
    lg.info("Backup saved: %s", dest if dest else "nothing to back up (external database)")
    return 0


def cli_uninstall_tasks() -> int:
    if os.name != "nt":
        print("Nothing to remove on this system (remove the cron lines manually).")
        return 0
    for name in (TASK_DAILY, TASK_NEWS):
        res = subprocess.run(["schtasks", "/Delete", "/F", "/TN", name], capture_output=True, text=True)
        print((res.stdout or res.stderr).strip())
    return 0


def cli_write_requirements() -> int:
    path = BASE_DIR / "requirements.txt"
    reqs = list(REQUIRED_PACKAGES.values()) + ["anthropic>=0.40", "psycopg2-binary>=2.9.9"]
    if path.exists():
        backup = path.with_name("requirements.backup.txt")
        backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"Existing requirements.txt backed up to {backup.name}")
    path.write_text("\n".join(reqs) + "\n", encoding="utf-8")
    print(f"Wrote {path}")
    return 0


def _open_browser_when_ready(url: str, port: int) -> None:
    import webbrowser

    def wait_and_open() -> None:
        for _ in range(240):  # up to ~2 minutes for the server to start
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    break
            except OSError:
                time.sleep(0.5)
        webbrowser.open(url)

    threading.Thread(target=wait_and_open, daemon=True).start()


def cli_launch(port: int | None, open_browser: bool = True) -> int:
    port = _free_port(port or 8501)
    url = f"http://localhost:{port}"
    print(f"\n  {APP_NAME} - by {OWNER_NAME}\n  Starting at {url}   (keep this window open; press Ctrl+C to stop)\n"
          f"  Data folder: {DATA_DIR}  ({DATA_LOCATION})\n", flush=True)
    if open_browser:
        _open_browser_when_ready(url, port)
    flags = [f"--server.port={port}", *THEME_FLAGS]
    sys.argv = ["streamlit", "run", str(APP_FILE), *flags]
    try:
        from streamlit.web import cli as stcli
    except ImportError:
        return subprocess.call([sys.executable, "-m", "streamlit", "run", str(APP_FILE), *flags])
    return int(stcli.main() or 0)


def cli_main() -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} (single-file edition) - by {OWNER_NAME}")
    parser.add_argument("--job", choices=sorted(JOB_STEPS), help="run an engine job and exit (for schedulers)")
    parser.add_argument("--force", action="store_true", help="with --job: run even on a weekend / NSE holiday")
    parser.add_argument("--port", type=int, default=None, help="port for the web app (default 8501)")
    parser.add_argument("--install-task", action="store_true", help="Windows: schedule the daily + news jobs")
    parser.add_argument("--uninstall-task", action="store_true", help="Windows: remove the scheduled tasks")
    parser.add_argument("--write-requirements", action="store_true", help="write requirements.txt next to this file")
    parser.add_argument("--no-install", action="store_true", help="skip the automatic package check")
    parser.add_argument("--no-browser", action="store_true", help="start the server without opening a browser")
    parser.add_argument("--backup", action="store_true", help="back up the database now and exit")
    args = parser.parse_args()
    if args.write_requirements:
        return cli_write_requirements()
    if args.backup:
        return cli_backup()
    if args.install_task:
        return cli_install_tasks()
    if args.uninstall_task:
        return cli_uninstall_tasks()
    if args.job:
        return cli_run_job(args.job, args.force)
    return cli_launch(args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    if _UNDER_STREAMLIT:
        streamlit_main()
    else:
        sys.exit(cli_main())
