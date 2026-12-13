#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AlKuwait_Consolidation_Suite.py — Al-Kuwait IFRS Consolidation Suite, complete application in ONE file.

Run:
    python AlKuwait_Consolidation_Suite.py                     desktop app (Balanced Demo on first launch)
    python AlKuwait_Consolidation_Suite.py --demo              desktop app with the Balanced Demo
    python AlKuwait_Consolidation_Suite.py --demo-mismatch     desktop app with the IC Cut-Off Mismatch demo
    python AlKuwait_Consolidation_Suite.py --export DIR [--demo|--demo-mismatch] [--standard IAS1|IFRS18]
                                           [--confirm-as NAME] headless reporting-pack export

Missing packages (PySide6, pandas, numpy, openpyxl, python-docx, reportlab, python-pptx, requests,
beautifulsoup4, lxml, pydantic, QtAwesome) are installed silently on first launch. State is kept in
~/.alkuwait_consolidation/app_state.db.

How this file is organised
--------------------------
The application consists of 15 modules. Their complete, unmodified source code is stored below in
_MODULES (one entry per module, in plain text). A small import hook at the bottom of this file lets
Python import them by name ("import models", "from ui_main import run_app", ...) exactly as if they
were separate .py files, so behaviour is identical to the multi-file version.

Modules
-------
  main                  entry point (bootstrap -> SQLite -> GUI, or headless export)
  bootstrap             silent dependency installer
  models                dataclass schemas, group chart of accounts, pydantic validators
  state_store           SQLite persistence (config, sign-offs, CBK cache, MPMs, IC adjustments)
  cbk_fx_service        Central Bank of Kuwait rate scraper, rollback, averages, cache
  consolidation_engine  IAS 21 translation, IC reconciliation, eliminations, Kuwait levies,
                        IAS 1 / IFRS 18 statements, notes and control checks
  demo_data             Balanced and IC-mismatch demo presets
  importers             trial balance / IC statement upload parsing and templates
  export_excel          formula-driven 8-tab consolidation workbook
  export_word_pdf       statutory financial statements and notes (.docx / .pdf)
  export_board_ppt      10-slide Board Report (.pptx)
  reporting_pack        one-click reporting pack (blocked until the structure is locked)
  ui_theme              "Nordic Forest & Brass" design system (QSS, palette, icons)
  ui_main               PySide6 desktop interface (five workflow views)
  build_standalone      PyInstaller builder (for the multi-file project folder)
"""
from __future__ import annotations

_MODULES: dict[str, str] = {}

##############################################################################################################
# MODULE: main.py
##############################################################################################################
_MODULES['main'] = r'''"""
main.py — Al-Kuwait IFRS Consolidation Suite entry point.

    python main.py                      open the desktop app (first launch loads the Balanced Demo)
    python main.py --demo               open with the Balanced Demo preset
    python main.py --demo-mismatch      open with the IC Cut-Off Mismatch demo preset
    python main.py --export DIR         headless: build the complete reporting pack into DIR
                   [--demo|--demo-mismatch] [--standard IAS1|IFRS18] [--confirm-as NAME]

Start-up sequence: bootstrap.ensure_dependencies() (silent pip install of anything missing)
→ SQLite state (~/.alkuwait_consolidation/app_state.db) → Nordic Forest & Brass QSS → GUI.
"""
from __future__ import annotations

import argparse
import sys
import traceback


def _fatal(msg: str) -> None:
    """Report a start-up failure even when Qt is unavailable."""
    print(msg, file=sys.stderr)
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("Al-Kuwait IFRS Consolidation Suite", msg)
        root.destroy()
    except Exception:
        pass


def parse_args(argv):
    p = argparse.ArgumentParser(description="Al-Kuwait IFRS Consolidation Suite")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--demo", action="store_true", help="load the Balanced Demo preset")
    g.add_argument("--demo-mismatch", action="store_true", help="load the Demo with IC Cut-Off Mismatch preset")
    p.add_argument("--export", metavar="DIR", help="headless: generate the reporting pack into DIR and exit")
    p.add_argument("--standard", choices=["IAS1", "IFRS18"], help="presentation standard override")
    p.add_argument("--confirm-as", metavar="NAME",
                   help="headless only: confirm & lock the holding structure as NAME before export")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    headless = bool(args.export)

    import bootstrap
    try:
        bootstrap.ensure_dependencies(headless=headless)
    except Exception as exc:
        _fatal(f"Dependency installation failed:\n\n{exc}")
        return 2

    from state_store import get_store
    from demo_data import build_demo

    store = get_store()
    if args.demo or args.demo_mismatch:
        cfg = build_demo(mismatch=args.demo_mismatch)
    else:
        cfg = store.load_group() or build_demo(mismatch=False)
    if args.standard:
        cfg.standard = args.standard

    if headless:
        from datetime import datetime
        from models import HoldingSignoff
        from reporting_pack import ExportBlocked, generate_pack
        if args.confirm_as and not cfg.structure_locked:
            cfg.signoff = HoldingSignoff(True, args.confirm_as, "Headless export",
                                         datetime.now().isoformat(timespec="seconds"), cfg.structure_hash(),
                                         "Confirmed via command line")
            cfg.needs_rerun = False
            store.log_signoff("CONFIRMED & LOCKED (CLI)", cfg.signoff, "")
        try:
            files = generate_pack(cfg, args.export, progress=lambda m: print("  " + m))
        except ExportBlocked as exc:
            print(f"{exc}\nRe-run with --confirm-as \"Your Name\" to sign off the structure.", file=sys.stderr)
            return 3
        for kind, path in files.items():
            print(f"{kind:>5}: {path}")
        return 0

    try:
        from ui_main import run_app
    except Exception:
        _fatal("Could not start the desktop interface:\n\n" + traceback.format_exc(limit=3))
        return 4
    store.save_group(cfg)
    return run_app(store, cfg, [sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
'''

##############################################################################################################
# MODULE: bootstrap.py
##############################################################################################################
_MODULES['bootstrap'] = r'''"""
bootstrap.py — Silent, zero-prompt first-run dependency installer.

Called by main.py BEFORE any third-party import. Every required distribution is
checked with importlib.util.find_spec(); anything missing is installed silently
with pip (no prompts, no version-check chatter), the import caches are refreshed
and control returns to main.py, which then opens the desktop window.

When running as a PyInstaller-frozen executable all dependencies are already
bundled, so the installer is skipped.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import subprocess
import sys

# import-name  ->  pip distribution name
REQUIRED_PACKAGES: dict[str, str] = {
    "PySide6": "PySide6",
    "pandas": "pandas",
    "numpy": "numpy",
    "openpyxl": "openpyxl",
    "docx": "python-docx",
    "reportlab": "reportlab",
    "pptx": "python-pptx",
    "requests": "requests",
    "bs4": "beautifulsoup4",
    "lxml": "lxml",
    "pydantic": "pydantic",
    "qtawesome": "QtAwesome",
    "qtpy": "QtPy",
}

# Packages the headless engine/exporters need (everything except the GUI toolkit).
HEADLESS_PACKAGES = {k: v for k, v in REQUIRED_PACKAGES.items() if k not in ("PySide6", "qtawesome", "qtpy")}


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def missing_packages(packages: dict[str, str] | None = None) -> list[str]:
    packages = packages or REQUIRED_PACKAGES
    missing = []
    for import_name, dist_name in packages.items():
        try:
            if importlib.util.find_spec(import_name) is None:
                missing.append(dist_name)
        except (ImportError, ValueError):
            missing.append(dist_name)
    return missing


def _pip_install(dists: list[str]) -> None:
    cmd = [
        sys.executable, "-m", "pip", "install",
        "--quiet", "--disable-pip-version-check", "--no-input",
        *dists,
    ]
    env = dict(os.environ)
    env["PIP_NO_INPUT"] = "1"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.check_call(cmd, env=env, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=creationflags)


def ensure_dependencies(headless: bool = False, verbose: bool = False) -> list[str]:
    """Install whatever is missing. Returns the list of distributions installed.

    Installs in one batch first (fast path); if that fails, installs packages one
    at a time so a single unavailable wheel does not block the others.
    """
    if _is_frozen():
        return []
    packages = HEADLESS_PACKAGES if headless else REQUIRED_PACKAGES
    missing = missing_packages(packages)
    if not missing:
        return []
    if verbose:
        print(f"[bootstrap] installing: {', '.join(missing)}", flush=True)
    installed: list[str] = []
    try:
        _pip_install(missing)
        installed = list(missing)
    except subprocess.CalledProcessError:
        for dist in missing:
            try:
                _pip_install([dist])
                installed.append(dist)
            except subprocess.CalledProcessError:
                if verbose:
                    print(f"[bootstrap] could not install {dist}", flush=True)
    importlib.invalidate_caches()
    still_missing = missing_packages(packages)
    if still_missing:
        raise RuntimeError(
            "The following packages could not be installed automatically: "
            + ", ".join(still_missing)
            + f"\nPython {sys.version.split()[0]} may not yet have wheels for them. "
              "Use Python 3.10–3.13 or install them manually."
        )
    return installed


if __name__ == "__main__":
    done = ensure_dependencies(verbose=True)
    print("[bootstrap] all dependencies present" if not done else f"[bootstrap] installed {done}")
'''

##############################################################################################################
# MODULE: models.py
##############################################################################################################
_MODULES['models'] = r'''"""
models.py — Domain schemas for the Al-Kuwait IFRS Consolidation Suite.

Dataclasses are used for the core schemas (fast, dependency-free, JSON round-trip
via to_dict/from_dict). Pydantic is used for boundary validation of user input
(uploaded trial balances, IC statements, and posted IC adjustment journals).

Sign convention everywhere: balance = Debit − Credit (debit-natured positive).
All group amounts are in the reporting currency (KWD) unless suffixed _local.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Optional

try:  # pydantic is installed by bootstrap; keep models importable regardless
    from pydantic import BaseModel, Field, field_validator, model_validator
    _HAS_PYDANTIC = True
except Exception:  # pragma: no cover
    _HAS_PYDANTIC = False

# ----------------------------------------------------------------------------
# Enumerations / reference data
# ----------------------------------------------------------------------------
REPORTING_CURRENCY = "KWD"

STANDARD_IAS1 = "IAS1"
STANDARD_IFRS18 = "IFRS18"
STANDARD_LABELS = {
    STANDARD_IAS1: "IAS 1 (Current Standard)",
    STANDARD_IFRS18: "IFRS 18 (New Presentation & Disclosure Standard)",
}

BUSINESS_GENERAL = "GENERAL"
BUSINESS_INVESTING = "INVESTING_ASSETS"
BUSINESS_FINANCING = "FINANCING_CUSTOMERS"
BUSINESS_ACTIVITY_LABELS = {
    BUSINESS_GENERAL: "General Corporate / Industrial",
    BUSINESS_INVESTING: "Investing in Assets",
    BUSINESS_FINANCING: "Providing Financing to Customers",
}

METHOD_PARENT = "PARENT"
METHOD_FULL_100 = "FULL_100"
METHOD_FULL_NCI = "FULL_NCI"
METHOD_JV = "JV_EQUITY"
METHOD_ASSOCIATE = "ASSOC_EQUITY"
METHOD_LABELS = {
    METHOD_PARENT: "Parent Entity — Reporting Entity (IFRS 10)",
    METHOD_FULL_100: "100% Wholly-Owned Subsidiary — Full Consolidation IFRS 10",
    METHOD_FULL_NCI: ">50% to <100% Subsidiary — Full Consolidation IFRS 10",
    METHOD_JV: "50% Joint Venture — Equity Method IFRS 11 / IAS 28",
    METHOD_ASSOCIATE: "20% to <50% Associate — Equity Method IAS 28",
}
FULL_METHODS = {METHOD_PARENT, METHOD_FULL_100, METHOD_FULL_NCI}
EQUITY_METHODS = {METHOD_JV, METHOD_ASSOCIATE}

SUPPORTED_CURRENCIES = ["KWD", "AED", "SAR", "QAR", "BHD", "OMR", "EGP", "JOD",
                        "ZAR", "GBP", "EUR", "USD", "CHF", "JPY", "INR", "CNY",
                        "TRY", "CAD", "AUD", "SGD"]

PERIODS = {
    "Q1": ("Q1 — 31 Mar", 3),
    "Q2": ("Q2 — 30 Jun", 6),
    "Q3": ("Q3 — 30 Sep", 9),
    "FY": ("Full Year — 31 Dec", 12),
}

IC_TYPES = {
    # ic_type: (label, receivable/income side account, payable/expense side account, is_pl)
    "TRADE": ("Trade receivable / payable", "1150", "2050", False),
    "LOAN": ("Intercompany loan", "1600", "2250", False),
    "SALES": ("Sales / purchases of goods", "4050", "5050", True),
    "MGMT_FEE": ("Management fees", "4100", "5450", True),
    "ROYALTY": ("Royalties", "4150", "5460", True),
    "DIVIDEND": ("Dividends", "4200", "3250", True),
}

ADJUSTMENT_REASONS = [
    "Cash in Transit",
    "Goods in Transit",
    "Unrecorded Invoice / Fee",
    "FX Timing Difference",
    "Write-off of Immaterial Difference",
]

# IFRS 18 categories
CAT_OPERATING = "OPERATING"
CAT_INVESTING = "INVESTING"
CAT_FINANCING = "FINANCING"
CAT_TAX = "INCOME_TAXES"
CAT_DISCONTINUED = "DISCONTINUED"


@dataclass(frozen=True)
class Account:
    code: str
    name: str
    kind: str            # A, L, E (equity), I (income), X (expense)
    rate_type: str       # CLOSING, AVERAGE, HIST
    ifrs18_cat: Optional[str] = None
    nature: Optional[str] = None      # expense-by-nature bucket
    function: Optional[str] = None    # IAS 1 function bucket


COA: dict[str, Account] = {a.code: a for a in [
    # ---- Assets
    Account("1000", "Cash and cash equivalents", "A", "CLOSING"),
    Account("1100", "Trade and other receivables", "A", "CLOSING"),
    Account("1150", "Amounts due from related parties", "A", "CLOSING"),
    Account("1200", "Inventories", "A", "CLOSING"),
    Account("1300", "Property, plant and equipment", "A", "CLOSING"),
    Account("1400", "Intangible assets", "A", "CLOSING"),
    Account("1450", "Goodwill", "A", "CLOSING"),
    Account("1500", "Investment in subsidiaries", "A", "CLOSING"),
    Account("1550", "Investment in joint ventures and associates", "A", "CLOSING"),
    Account("1600", "Loans to related parties", "A", "CLOSING"),
    # ---- Liabilities
    Account("2000", "Trade and other payables", "L", "CLOSING"),
    Account("2050", "Amounts due to related parties", "L", "CLOSING"),
    Account("2100", "Short-term borrowings", "L", "CLOSING"),
    Account("2200", "Long-term borrowings", "L", "CLOSING"),
    Account("2250", "Loans from related parties", "L", "CLOSING"),
    Account("2300", "Income tax payable", "L", "CLOSING"),
    Account("2350", "KFAS, NLST and Zakat payable", "L", "CLOSING"),
    Account("2999", "Intercompany suspense (unreconciled)", "L", "CLOSING"),
    # ---- Equity
    Account("3000", "Share capital", "E", "HIST"),
    Account("3100", "Statutory reserve", "E", "HIST"),
    Account("3200", "Retained earnings (opening)", "E", "HIST"),
    Account("3250", "Dividends declared", "E", "AVERAGE"),
    Account("3300", "Foreign currency translation reserve", "E", "CLOSING"),
    Account("3400", "Non-controlling interests", "E", "CLOSING"),
    Account("3500", "NCI share of profit (appropriation)", "E", "AVERAGE"),
    # ---- Income
    Account("4000", "Revenue from contracts with customers", "I", "AVERAGE", CAT_OPERATING, None, "REVENUE"),
    Account("4050", "Intercompany sales", "I", "AVERAGE", CAT_OPERATING, None, "REVENUE"),
    Account("4100", "Management fee income", "I", "AVERAGE", CAT_OPERATING, None, "OTHER_INCOME"),
    Account("4150", "Royalty income", "I", "AVERAGE", CAT_OPERATING, None, "OTHER_INCOME"),
    Account("4200", "Dividend income", "I", "AVERAGE", CAT_INVESTING, None, "INVESTMENT_INCOME"),
    Account("4300", "Interest income", "I", "AVERAGE", CAT_INVESTING, None, "INVESTMENT_INCOME"),
    Account("4400", "Other operating income", "I", "AVERAGE", CAT_OPERATING, None, "OTHER_INCOME"),
    Account("4500", "Share of results of joint ventures and associates", "I", "AVERAGE", CAT_INVESTING, None, "SHARE_EQ"),
    Account("4900", "Profit / (loss) from discontinued operations", "I", "AVERAGE", CAT_DISCONTINUED, None, "DISCONTINUED"),
    # ---- Expenses
    Account("5000", "Cost of materials and goods sold", "X", "AVERAGE", CAT_OPERATING, "Raw materials and consumables used", "COS"),
    Account("5050", "Intercompany purchases", "X", "AVERAGE", CAT_OPERATING, "Raw materials and consumables used", "COS"),
    Account("5100", "Staff costs", "X", "AVERAGE", CAT_OPERATING, "Employee benefits expense", "ADMIN"),
    Account("5200", "Depreciation and amortisation", "X", "AVERAGE", CAT_OPERATING, "Depreciation and amortisation", "ADMIN"),
    Account("5300", "Selling and distribution expenses", "X", "AVERAGE", CAT_OPERATING, "Selling, marketing and logistics", "SELLING"),
    Account("5400", "General and administrative expenses", "X", "AVERAGE", CAT_OPERATING, "Other operating expenses", "ADMIN"),
    Account("5450", "Management fee expense", "X", "AVERAGE", CAT_OPERATING, "Professional and management fees", "ADMIN"),
    Account("5460", "Royalty expense", "X", "AVERAGE", CAT_OPERATING, "Professional and management fees", "ADMIN"),
    Account("5500", "Finance costs", "X", "AVERAGE", CAT_FINANCING, None, "FINANCE"),
    Account("5600", "Income tax expense", "X", "AVERAGE", CAT_TAX, None, "TAX"),
    Account("5700", "KFAS, NLST and Zakat", "X", "AVERAGE", CAT_TAX, None, "KTAX"),
    Account("5800", "Foreign exchange (gain) / loss", "X", "AVERAGE", CAT_OPERATING, "Other operating expenses", "ADMIN"),
]}

PL_CODES = [c for c, a in COA.items() if a.kind in ("I", "X")]
BS_CODES = [c for c, a in COA.items() if a.kind in ("A", "L", "E")]


def account_name(code: str) -> str:
    a = COA.get(code)
    return a.name if a else f"Account {code}"


# ----------------------------------------------------------------------------
# Date helpers
# ----------------------------------------------------------------------------
def period_end_date(year: int, period: str) -> date:
    month = PERIODS.get(period, PERIODS["FY"])[1]
    return date(year, month, calendar.monthrange(year, month)[1])


def comparative_date(year: int, period: str) -> date:
    """Comparative statement of financial position date (prior annual year-end,
    IAS 1.38 / IAS 34.20(a)); also the opening date for the YTD cash flow."""
    return date(year - 1, 12, 31)


def period_start_date(year: int, period: str) -> date:
    return date(year, 1, 1)


# ----------------------------------------------------------------------------
# Core dataclasses
# ----------------------------------------------------------------------------
def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()


@dataclass
class TBLine:
    code: str
    name: str = ""
    debit: float = 0.0
    credit: float = 0.0
    prior_debit: float = 0.0
    prior_credit: float = 0.0

    @property
    def balance(self) -> float:
        return round(self.debit - self.credit, 6)

    @property
    def prior_balance(self) -> float:
        return round(self.prior_debit - self.prior_credit, 6)


@dataclass
class ICLine:
    counterparty_id: str
    ic_type: str               # key of IC_TYPES
    role: str                  # 'R' receivable/income, 'P' payable/expense
    txn_currency: str
    txn_amount: float
    local_amount: float
    prior_txn_amount: float = 0.0
    prior_local_amount: float = 0.0
    reference: str = ""


@dataclass
class Entity:
    entity_id: str
    name: str
    jurisdiction: str
    currency: str
    direct_pct: float = 100.0
    effective_pct: float = 100.0
    method: str = METHOD_FULL_100
    parent_id: Optional[str] = None
    is_parent: bool = False
    historical_rate: float = 1.0          # KWD per unit at acquisition date
    investment_cost_kwd: float = 0.0      # carrying cost in parent books (1500/1550)
    acq_share_capital_local: float = 0.0  # share capital at acquisition
    acq_reserves_local: float = 0.0       # pre-acquisition reserves (stat. reserve + RE)
    tb: list[TBLine] = field(default_factory=list)
    ic_lines: list[ICLine] = field(default_factory=list)
    tb_source: str = ""
    ic_source: str = ""

    @property
    def nci_pct(self) -> float:
        if self.is_parent or self.method in EQUITY_METHODS:
            return 0.0
        return round(max(0.0, 100.0 - self.effective_pct), 4)

    @property
    def is_full(self) -> bool:
        return self.is_parent or self.method in FULL_METHODS

    def tb_totals(self, prior: bool = False) -> tuple[float, float]:
        if prior:
            return (round(sum(l.prior_debit for l in self.tb), 3),
                    round(sum(l.prior_credit for l in self.tb), 3))
        return (round(sum(l.debit for l in self.tb), 3),
                round(sum(l.credit for l in self.tb), 3))

    def tb_balanced(self, prior: bool = False, tol: float = 0.01) -> bool:
        dr, cr = self.tb_totals(prior)
        return bool(self.tb) and abs(dr - cr) <= tol

    def balances(self, prior: bool = False) -> dict[str, float]:
        out: dict[str, float] = {}
        for l in self.tb:
            out[l.code] = out.get(l.code, 0.0) + (l.prior_balance if prior else l.balance)
        return out


@dataclass
class FXRate:
    currency: str
    closing_cy: float = 1.0
    average_cy: float = 1.0
    closing_py: float = 1.0
    average_py: float = 1.0
    fils_cy: float = 1000.0
    fils_py: float = 1000.0
    cbk_date_cy: str = ""
    cbk_date_py: str = ""
    source: str = "MANUAL"
    overridden: bool = False

    def rate(self, rate_type: str, prior: bool = False) -> float:
        if rate_type == "AVERAGE":
            return self.average_py if prior else self.average_cy
        return self.closing_py if prior else self.closing_cy


@dataclass
class MPMAdjustment:
    label: str
    codes: list[str] = field(default_factory=list)   # add back consolidated balances of these accounts
    fixed_amount: float = 0.0                        # or a fixed management adjustment (KWD)
    tax_rate: float = 0.0                            # % tax effect of the adjustment


@dataclass
class MPMDefinition:
    name: str
    description: str
    base: str = "OPERATING_PROFIT"   # closest IFRS 18 subtotal
    adjustments: list[MPMAdjustment] = field(default_factory=list)
    enabled: bool = True


@dataclass
class ICAdjustment:
    adj_id: str
    entity_id: str
    counterparty_id: str
    ic_type: str
    reason: str
    dr_code: str
    cr_code: str
    amount_local: float
    txn_currency: str
    txn_amount: float
    narration: str
    posted_by: str = "Preparer"
    posted_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


@dataclass
class JVLine:
    code: str
    account: str
    dr: float = 0.0
    cr: float = 0.0
    entity: str = ""

    @property
    def net(self) -> float:
        return round(self.dr - self.cr, 6)


@dataclass
class EliminationJV:
    jv_no: str
    title: str
    category: str
    standard_ref: str
    narrative: str
    lines: list[JVLine] = field(default_factory=list)

    @property
    def total_dr(self) -> float:
        return round(sum(l.dr for l in self.lines), 3)

    @property
    def total_cr(self) -> float:
        return round(sum(l.cr for l in self.lines), 3)

    @property
    def balanced(self) -> bool:
        return abs(self.total_dr - self.total_cr) < 0.01


@dataclass
class HoldingSignoff:
    confirmed: bool = False
    confirmed_by: str = ""
    role: str = ""
    timestamp: str = ""
    version_hash: str = ""
    comment: str = ""


@dataclass
class ICMatch:
    pair_key: str
    ic_type: str
    receivable_entity: str
    payable_entity: str
    txn_currency: str
    receivable_txn: float
    payable_txn: float
    receivable_kwd: float
    payable_kwd: float
    variance_txn: float
    variance_kwd: float
    status: str             # RECONCILED / UNRECONCILED / ONE-SIDED
    eliminated: bool        # both sides fully consolidated


@dataclass
class GroupConfig:
    group_name: str = "Al-Kuwait Holding Group"
    parent_name: str = "Al-Kuwait Holding K.S.C.P."
    reporting_currency: str = REPORTING_CURRENCY
    financial_year: int = 2026
    period: str = "FY"
    standard: str = STANDARD_IAS1
    business_activity: str = BUSINESS_GENERAL
    preparer: str = "Group Financial Controller"
    auto_kuwait_levies: bool = True
    entities: list[Entity] = field(default_factory=list)
    fx_rates: dict[str, FXRate] = field(default_factory=dict)
    mpms: list[MPMDefinition] = field(default_factory=list)
    ic_adjustments: list[ICAdjustment] = field(default_factory=list)
    signoff: HoldingSignoff = field(default_factory=HoldingSignoff)
    needs_rerun: bool = True
    demo_label: str = ""

    # ---- derived -----------------------------------------------------------
    @property
    def reporting_date(self) -> date:
        return period_end_date(self.financial_year, self.period)

    @property
    def comparative_date(self) -> date:
        return comparative_date(self.financial_year, self.period)

    @property
    def period_label(self) -> str:
        return PERIODS.get(self.period, PERIODS["FY"])[0]

    @property
    def parent(self) -> Optional[Entity]:
        for e in self.entities:
            if e.is_parent:
                return e
        return self.entities[0] if self.entities else None

    def entity(self, entity_id: str) -> Optional[Entity]:
        for e in self.entities:
            if e.entity_id == entity_id:
                return e
        return None

    def entity_name(self, entity_id: str) -> str:
        e = self.entity(entity_id)
        return e.name if e else entity_id

    def fx(self, currency: str) -> FXRate:
        if currency == self.reporting_currency:
            return FXRate(currency, 1.0, 1.0, 1.0, 1.0, 1000.0, 1000.0, source="BASE")
        if currency not in self.fx_rates:
            self.fx_rates[currency] = FXRate(currency)
        return self.fx_rates[currency]

    def structure_hash(self) -> str:
        payload = [
            (e.entity_id, e.name, e.currency, round(e.direct_pct, 4), round(e.effective_pct, 4),
             e.method, e.parent_id, round(e.historical_rate, 8), round(e.investment_cost_kwd, 3),
             round(e.acq_share_capital_local, 3), round(e.acq_reserves_local, 3))
            for e in self.entities
        ]
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16].upper()

    @property
    def structure_locked(self) -> bool:
        return self.signoff.confirmed and self.signoff.version_hash == self.structure_hash()

    # ---- serialisation -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=1, default=str)

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "GroupConfig":
        d = dict(d)
        ents = []
        for e in d.pop("entities", []):
            e = dict(e)
            e["tb"] = [TBLine(**l) for l in e.get("tb", [])]
            e["ic_lines"] = [ICLine(**l) for l in e.get("ic_lines", [])]
            ents.append(Entity(**e))
        fx = {k: FXRate(**v) for k, v in d.pop("fx_rates", {}).items()}
        mpms = []
        for m in d.pop("mpms", []):
            m = dict(m)
            m["adjustments"] = [MPMAdjustment(**a) for a in m.get("adjustments", [])]
            mpms.append(MPMDefinition(**m))
        adjs = [ICAdjustment(**a) for a in d.pop("ic_adjustments", [])]
        so = HoldingSignoff(**d.pop("signoff", {}))
        known = {k: v for k, v in d.items() if k in GroupConfig.__dataclass_fields__}
        return GroupConfig(entities=ents, fx_rates=fx, mpms=mpms, ic_adjustments=adjs,
                           signoff=so, **known)

    @staticmethod
    def from_json(s: str) -> "GroupConfig":
        return GroupConfig.from_dict(json.loads(s))


def new_entity_id() -> str:
    return "E" + _uid()


def new_adjustment_id() -> str:
    return "ICADJ-" + _uid()


def default_mpms() -> list[MPMDefinition]:
    return [
        MPMDefinition(
            name="Adjusted Operating Profit",
            description="Operating profit excluding foreign exchange movements and "
                        "one-off restructuring costs, used by the Board to assess "
                        "underlying trading performance.",
            base="OPERATING_PROFIT",
            adjustments=[
                MPMAdjustment("Foreign exchange (gain) / loss", ["5800"], 0.0, 0.0),
                MPMAdjustment("Restructuring and integration costs", [], 25000.0, 0.0),
            ],
        ),
        MPMDefinition(
            name="Adjusted EBITDA",
            description="Operating profit before depreciation and amortisation, "
                        "foreign exchange movements and one-off restructuring costs.",
            base="OPERATING_PROFIT",
            adjustments=[
                MPMAdjustment("Depreciation and amortisation", ["5200"], 0.0, 0.0),
                MPMAdjustment("Foreign exchange (gain) / loss", ["5800"], 0.0, 0.0),
                MPMAdjustment("Restructuring and integration costs", [], 25000.0, 0.0),
            ],
        ),
    ]


# ----------------------------------------------------------------------------
# Pydantic boundary validators (uploads and posted journals)
# ----------------------------------------------------------------------------
if _HAS_PYDANTIC:
    class TBRowIn(BaseModel):
        code: str
        name: str = ""
        debit: float = 0.0
        credit: float = 0.0
        prior_debit: float = 0.0
        prior_credit: float = 0.0

        @field_validator("code", mode="before")
        @classmethod
        def _code(cls, v):
            s = str(v).strip()
            if s.endswith(".0"):
                s = s[:-2]
            if not s:
                raise ValueError("account code is blank")
            return s

        @field_validator("debit", "credit", "prior_debit", "prior_credit", mode="before")
        @classmethod
        def _num(cls, v):
            if v is None or (isinstance(v, str) and not v.strip()):
                return 0.0
            if isinstance(v, str):
                v = v.replace(",", "").replace("(", "-").replace(")", "")
            f = float(v)
            if f != f:  # NaN
                return 0.0
            return f

    class ICRowIn(BaseModel):
        counterparty_id: str
        ic_type: str
        role: str
        txn_currency: str
        txn_amount: float
        local_amount: float
        prior_txn_amount: float = 0.0
        prior_local_amount: float = 0.0
        reference: str = ""

        @field_validator("ic_type", mode="before")
        @classmethod
        def _type(cls, v):
            s = str(v).strip().upper().replace(" ", "_")
            if s not in IC_TYPES:
                raise ValueError(f"IC type must be one of {list(IC_TYPES)}")
            return s

        @field_validator("role", mode="before")
        @classmethod
        def _role(cls, v):
            s = str(v).strip().upper()[:1]
            if s not in ("R", "P"):
                raise ValueError("role must be R (receivable/income) or P (payable/expense)")
            return s

        @field_validator("txn_amount", "local_amount", "prior_txn_amount", "prior_local_amount", mode="before")
        @classmethod
        def _num(cls, v):
            if v is None or (isinstance(v, str) and not v.strip()):
                return 0.0
            f = float(str(v).replace(",", ""))
            return 0.0 if f != f else f

    class ICAdjustmentIn(BaseModel):
        entity_id: str
        counterparty_id: str
        ic_type: str
        reason: str
        dr_code: str
        cr_code: str
        amount_local: float = Field(gt=0)
        txn_currency: str
        txn_amount: float
        narration: str = ""

        @model_validator(mode="after")
        def _double_entry(self):
            if self.dr_code == self.cr_code:
                raise ValueError("Debit and credit accounts must differ (Dr = Cr on distinct accounts)")
            if self.dr_code not in COA or self.cr_code not in COA:
                raise ValueError("Unknown GL account code")
            return self
else:  # minimal fallbacks
    TBRowIn = ICRowIn = ICAdjustmentIn = None  # type: ignore
'''

##############################################################################################################
# MODULE: state_store.py
##############################################################################################################
_MODULES['state_store'] = r'''"""
state_store.py — Embedded SQLite persistence (~/.alkuwait_consolidation/app_state.db).

Tables
  group_config                  : the active group configuration (entities, TBs, IC schedules, FX, MPMs)
  holding_structure_signoffs    : immutable audit log of every Confirm & Lock / Unlock action
  cbk_fx_cache                  : cached CBK daily rates (currency, rate_date) -> fils & KWD/unit
  mpm_definitions               : custom Management-Defined Performance Measures
  IC_Reconciliation_Adjustments : every posted IC reconciliation journal
  app_log                       : lightweight event log
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Optional

from models import GroupConfig, HoldingSignoff, ICAdjustment, MPMDefinition, MPMAdjustment

APP_DIR = Path(os.environ.get("ALKUWAIT_HOME", Path.home() / ".alkuwait_consolidation"))
DB_PATH = APP_DIR / "app_state.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS group_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS holding_structure_signoffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    confirmed_by TEXT,
    role TEXT,
    version_hash TEXT,
    comment TEXT,
    snapshot TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cbk_fx_cache (
    currency TEXT NOT NULL,
    rate_date TEXT NOT NULL,
    fils REAL NOT NULL,
    kwd_per_unit REAL NOT NULL,
    source TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (currency, rate_date)
);
CREATE TABLE IF NOT EXISTS mpm_definitions (
    name TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS IC_Reconciliation_Adjustments (
    adj_id TEXT PRIMARY KEY,
    entity_id TEXT, counterparty_id TEXT, ic_type TEXT, reason TEXT,
    dr_code TEXT, cr_code TEXT, amount_local REAL, txn_currency TEXT, txn_amount REAL,
    narration TEXT, posted_by TEXT, posted_at TEXT, reversed INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS app_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    level TEXT, message TEXT, created_at TEXT
);
"""


class StateStore:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # ------------------------------------------------------------------ group
    def save_group(self, cfg: GroupConfig) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO group_config(id, payload, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                (cfg.to_json(), _now()))
            self._conn.execute("DELETE FROM IC_Reconciliation_Adjustments WHERE reversed = 0 AND adj_id NOT IN (%s)"
                               % ",".join("?" * len(cfg.ic_adjustments)) if cfg.ic_adjustments
                               else "DELETE FROM IC_Reconciliation_Adjustments WHERE reversed = 0",
                               [a.adj_id for a in cfg.ic_adjustments])
            for a in cfg.ic_adjustments:
                self._upsert_adjustment(a)
            for m in cfg.mpms:
                self._conn.execute(
                    "INSERT INTO mpm_definitions(name, payload, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(name) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                    (m.name, json.dumps(asdict(m)), _now()))
            self._conn.commit()

    def load_group(self) -> Optional[GroupConfig]:
        with self._lock:
            row = self._conn.execute("SELECT payload FROM group_config WHERE id = 1").fetchone()
        if not row:
            return None
        try:
            return GroupConfig.from_json(row[0])
        except Exception as exc:  # corrupt / old schema
            self.log("ERROR", f"could not load saved group: {exc}")
            return None

    # ---------------------------------------------------------- signoff log
    def log_signoff(self, action: str, signoff: HoldingSignoff, snapshot: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO holding_structure_signoffs(action, confirmed_by, role, version_hash, comment, snapshot, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (action, signoff.confirmed_by, signoff.role, signoff.version_hash, signoff.comment, snapshot, _now()))
            self._conn.commit()

    def signoff_history(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT action, confirmed_by, role, version_hash, comment, created_at "
                "FROM holding_structure_signoffs ORDER BY id DESC LIMIT 50").fetchall()
        keys = ["action", "confirmed_by", "role", "version_hash", "comment", "created_at"]
        return [dict(zip(keys, r)) for r in rows]

    # -------------------------------------------------------------- FX cache
    def cache_rate(self, currency: str, rate_date: str, fils: float, source: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO cbk_fx_cache(currency, rate_date, fils, kwd_per_unit, source, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(currency, rate_date) DO UPDATE SET "
                "fils=excluded.fils, kwd_per_unit=excluded.kwd_per_unit, source=excluded.source, fetched_at=excluded.fetched_at",
                (currency.upper(), rate_date, fils, fils / 1000.0, source, _now()))
            self._conn.commit()

    def cache_rates_bulk(self, currency: str, series: dict[str, float], source: str) -> None:
        with self._lock:
            self._conn.executemany(
                "INSERT INTO cbk_fx_cache(currency, rate_date, fils, kwd_per_unit, source, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(currency, rate_date) DO UPDATE SET "
                "fils=excluded.fils, kwd_per_unit=excluded.kwd_per_unit, source=excluded.source, fetched_at=excluded.fetched_at",
                [(currency.upper(), d, f, f / 1000.0, source, _now()) for d, f in series.items()])
            self._conn.commit()

    def cached_series(self, currency: str, date_from: str, date_to: str) -> dict[str, float]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT rate_date, fils FROM cbk_fx_cache WHERE currency = ? AND rate_date BETWEEN ? AND ? "
                "ORDER BY rate_date", (currency.upper(), date_from, date_to)).fetchall()
        return {r[0]: r[1] for r in rows}

    def cached_rate(self, currency: str, rate_date: str) -> Optional[float]:
        with self._lock:
            row = self._conn.execute("SELECT fils FROM cbk_fx_cache WHERE currency = ? AND rate_date = ?",
                                     (currency.upper(), rate_date)).fetchone()
        return row[0] if row else None

    # ---------------------------------------------------- IC adjustments
    def _upsert_adjustment(self, a: ICAdjustment) -> None:
        self._conn.execute(
            "INSERT INTO IC_Reconciliation_Adjustments(adj_id, entity_id, counterparty_id, ic_type, reason, dr_code, "
            "cr_code, amount_local, txn_currency, txn_amount, narration, posted_by, posted_at, reversed) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0) ON CONFLICT(adj_id) DO NOTHING",
            (a.adj_id, a.entity_id, a.counterparty_id, a.ic_type, a.reason, a.dr_code, a.cr_code,
             a.amount_local, a.txn_currency, a.txn_amount, a.narration, a.posted_by, a.posted_at))

    def record_adjustment(self, a: ICAdjustment) -> None:
        with self._lock:
            self._upsert_adjustment(a)
            self._conn.commit()

    def mark_adjustment_reversed(self, adj_id: str) -> None:
        with self._lock:
            self._conn.execute("UPDATE IC_Reconciliation_Adjustments SET reversed = 1 WHERE adj_id = ?", (adj_id,))
            self._conn.commit()

    def adjustment_log(self) -> list[dict]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM IC_Reconciliation_Adjustments ORDER BY posted_at DESC")
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    # ------------------------------------------------------------- MPMs
    def load_mpms(self) -> list[MPMDefinition]:
        with self._lock:
            rows = self._conn.execute("SELECT payload FROM mpm_definitions ORDER BY name").fetchall()
        out = []
        for (p,) in rows:
            d = json.loads(p)
            d["adjustments"] = [MPMAdjustment(**a) for a in d.get("adjustments", [])]
            out.append(MPMDefinition(**d))
        return out

    # ------------------------------------------------------------- misc
    def log(self, level: str, message: str) -> None:
        with self._lock:
            self._conn.execute("INSERT INTO app_log(level, message, created_at) VALUES (?, ?, ?)",
                               (level, message[:2000], _now()))
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


_store: Optional[StateStore] = None


def get_store() -> StateStore:
    global _store
    if _store is None:
        _store = StateStore()
    return _store
'''

##############################################################################################################
# MODULE: cbk_fx_service.py
##############################################################################################################
_MODULES['cbk_fx_service'] = r'''"""
cbk_fx_service.py — Central Bank of Kuwait closing-rate service.

Source pages
  Board (latest):  https://www.cbk.gov.kw/en/monetary-policy/market-operations/exchange-rates
  Per currency:    https://www.cbk.gov.kw/en/monetary-policy/market-operations/exchange-rates/{iso_code.lower()}
                   (historical look-up is a form POST with txtDateFrom / txtDateTo = DD/MM/YYYY;
                    the response holds a <table> of "DD.MM.YYYY | fils" rows plus EXCEL/XML feeds)

Rules implemented
  * CBK quotes Fils per one unit of foreign currency  ->  KWD per unit = fils / 1000.0
  * Closing rate "as on" the reporting date. When CBK did not publish on that date
    (Friday, Saturday, Kuwait public/bank holiday) the service steps backwards one
    day at a time (date − 1, − 2, …) to the immediately preceding published business day.
  * Average rate = arithmetic mean of every CBK daily rate published in the period
    (falls back to the mean of opening and closing rates).
  * Every fetched rate is cached in SQLite; when offline the cache is used, and the
    UI allows a manual override of any rate (closing, average or historical).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from models import FXRate, REPORTING_CURRENCY

BASE_URL = "https://www.cbk.gov.kw/en/monetary-policy/market-operations/exchange-rates"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 AlKuwaitConsolidation/1.0")
MAX_ROLLBACK_DAYS = 14

# CBK board names -> ISO codes
CBK_NAME_TO_ISO = {
    "us dollar": "USD", "euro": "EUR", "pound sterling": "GBP", "japanese yen": "JPY",
    "swiss franc": "CHF", "saudi riyal": "SAR", "emirati dirham": "AED", "uae dirham": "AED",
    "qatari riyal": "QAR", "bahraini dinar": "BHD", "omani rial": "OMR", "egyptian pound": "EGP",
    "jordanian dinar": "JOD", "indian rupee": "INR", "chinese yuan": "CNY", "turkish lira": "TRY",
    "canadian dollar": "CAD", "australian dollar": "AUD", "singapore dollar": "SGD",
    "south african rand": "ZAR", "swedish krona": "SEK", "norwegian krone": "NOK",
    "danish krone": "DKK", "pakistani rupee": "PKR", "sri lankan rupee": "LKR",
    "philippine peso": "PHP", "lebanese pound": "LBP", "syrian pound": "SYP",
    "moroccan dirham": "MAD", "tunisian dinar": "TND", "malaysian ringgit": "MYR",
    "south korean won": "KRW", "hong kong dollar": "HKD", "new zealand dollar": "NZD",
    "iranian riyal": "IRR", "thai baht": "THB", "indonesian rupiah": "IDR",
    "bangladesh taka": "BDT", "russian ruble": "RUB", "brazilian real": "BRL",
}

# Kuwait public / bank holidays on which CBK does not publish (Islamic dates are
# the official announced or astronomical estimates; unpublished dates are also
# detected automatically from the CBK series itself, so this list is a hint).
KUWAIT_HOLIDAYS: set[date] = set()
for _y in range(2020, 2031):
    KUWAIT_HOLIDAYS.update({date(_y, 1, 1), date(_y, 2, 25), date(_y, 2, 26)})
_ISLAMIC = {
    2024: ["02-08", "04-09", "04-10", "04-11", "04-12", "06-15", "06-16", "06-17", "06-18", "07-07", "09-15"],
    2025: ["01-27", "03-30", "03-31", "04-01", "06-05", "06-06", "06-07", "06-08", "06-26", "09-04"],
    2026: ["01-16", "03-20", "03-21", "03-22", "05-26", "05-27", "05-28", "05-29", "06-16", "08-25"],
    2027: ["01-05", "03-09", "03-10", "03-11", "05-15", "05-16", "05-17", "05-18", "06-06", "08-14"],
    2028: ["12-25", "02-26", "02-27", "02-28", "05-04", "05-05", "05-06", "05-26", "08-03"],
}
for _y, _days in _ISLAMIC.items():
    for _md in _days:
        _m, _d = (int(x) for x in _md.split("-"))
        KUWAIT_HOLIDAYS.add(date(_y, _m, _d))


def is_cbk_non_publishing_day(d: date) -> bool:
    """Friday/Saturday weekend (Kuwait since 2007) or a public/bank holiday."""
    return d.weekday() in (4, 5) or d in KUWAIT_HOLIDAYS


def fils_to_kwd(fils: float) -> float:
    return round(float(fils) / 1000.0, 9)


@dataclass
class RateResult:
    currency: str
    requested_date: date
    rate_date: date
    fils: float
    source: str                 # CBK / CACHE
    rolled_back_days: int

    @property
    def kwd_per_unit(self) -> float:
        return fils_to_kwd(self.fils)


class CBKFetchError(RuntimeError):
    pass


class CBKFxService:
    def __init__(self, store=None, timeout: int = 25, session=None):
        self.store = store
        self.timeout = timeout
        self._session = session

    # ----------------------------------------------------------- HTTP layer
    @property
    def session(self):
        if self._session is None:
            import requests
            s = requests.Session()
            s.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en"})
            self._session = s
        return self._session

    def _currency_url(self, iso: str) -> str:
        return f"{BASE_URL}/{iso.lower()}"

    @staticmethod
    def _parse_series(html: str) -> dict[str, float]:
        """Parse a CBK per-currency page into {YYYY-MM-DD: fils}."""
        from bs4 import BeautifulSoup
        out: dict[str, float] = {}
        soup = BeautifulSoup(html, "lxml")
        for table in soup.find_all("table"):
            for tr in table.find_all("tr"):
                tds = [td.get_text(strip=True) for td in tr.find_all("td")]
                if len(tds) < 2:
                    continue
                m = re.match(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$", tds[0])
                if not m:
                    continue
                try:
                    d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                    val = float(tds[1].replace(",", ""))
                except ValueError:
                    continue
                if val > 0:
                    out[d.isoformat()] = val
        if not out:  # chart dataset fallback: [[epoch_ms, fils], ...]
            m = re.search(r'"dataSet"\s*:\s*\[(.*?)\]\s*\]', html, re.S)
            if m:
                for ts, val in re.findall(r"\[(\d{12,14}),\s*([\d.]+)", m.group(0)):
                    d = datetime.utcfromtimestamp(int(ts) / 1000).date()
                    out[d.isoformat()] = float(val)
        return out

    @staticmethod
    def _parse_board(html: str) -> tuple[Optional[date], dict[str, float]]:
        """Parse the CBK board page -> (published date, {ISO: fils})."""
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        published = None
        m = re.search(r"Updated\s*\|\s*\w*\s*(?:&nbsp;|\s)*(\d{1,2})\.(\d{1,2})\.(\d{4})", html)
        if m:
            published = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        rates: dict[str, float] = {}
        for li in soup.select("li"):
            lbl = li.select_one("span.lbl")
            if not lbl:
                continue
            name = lbl.get_text(strip=True).lower()
            iso = CBK_NAME_TO_ISO.get(name)
            if not iso:
                continue
            nxt = li.find_next_sibling("li")
            if not nxt:
                continue
            val = nxt.select_one("span.val")
            if not val:
                continue
            try:
                rates.setdefault(iso, float(val.get_text(strip=True).replace(",", "")))
            except ValueError:
                pass
        return published, rates

    def fetch_series(self, iso: str, date_from: date, date_to: date) -> dict[str, float]:
        """POST the CBK look-up form for one currency and date window."""
        iso = iso.upper()
        payload = {"txtDateFrom": date_from.strftime("%d/%m/%Y"),
                   "txtDateTo": date_to.strftime("%d/%m/%Y")}
        try:
            r = self.session.post(self._currency_url(iso), data=payload, timeout=self.timeout)
            r.raise_for_status()
        except Exception as exc:
            raise CBKFetchError(f"CBK request failed for {iso}: {exc}") from exc
        series = {k: v for k, v in self._parse_series(r.text).items()
                  if date_from.isoformat() <= k <= date_to.isoformat()}
        if not series:
            # some currencies only expose the latest window via GET
            try:
                r = self.session.get(self._currency_url(iso), timeout=self.timeout)
                r.raise_for_status()
                series = {k: v for k, v in self._parse_series(r.text).items()
                          if date_from.isoformat() <= k <= date_to.isoformat()}
            except Exception:
                pass
        if series and self.store is not None:
            self.store.cache_rates_bulk(iso, series, "CBK")
        return series

    def fetch_board(self) -> tuple[Optional[date], dict[str, float]]:
        try:
            r = self.session.get(BASE_URL, timeout=self.timeout)
            r.raise_for_status()
        except Exception as exc:
            raise CBKFetchError(f"CBK board request failed: {exc}") from exc
        published, rates = self._parse_board(r.text)
        if published and self.store is not None:
            for iso, fils in rates.items():
                self.store.cache_rate(iso, published.isoformat(), fils, "CBK-BOARD")
        return published, rates

    # ------------------------------------------------------ business rules
    @staticmethod
    def rollback_pick(series: dict[str, float], target: date,
                      max_days: int = MAX_ROLLBACK_DAYS) -> Optional[tuple[date, float, int]]:
        """Walk back day-by-day from target to the latest published CBK rate."""
        for back in range(0, max_days + 1):
            d = target - timedelta(days=back)
            key = d.isoformat()
            if key in series:
                return d, series[key], back
            # non-publishing days are skipped implicitly; published-but-missing
            # days (unscheduled closures) are skipped too
        return None

    def closing_rate(self, iso: str, target: date, offline: bool = False) -> RateResult:
        iso = iso.upper()
        if iso == REPORTING_CURRENCY:
            return RateResult(iso, target, target, 1000.0, "BASE", 0)
        # A reporting date in the future has no published rate yet: use the latest published
        # CBK rate provisionally (flagged), and re-fetch after the period end.
        provisional = target > date.today()
        lookup = min(target, date.today())
        window_from = lookup - timedelta(days=MAX_ROLLBACK_DAYS)
        series: dict[str, float] = {}
        source = "CBK"
        if not offline:
            try:
                series = self.fetch_series(iso, window_from, lookup)
            except CBKFetchError:
                series = {}
        if not series and self.store is not None:
            series = self.store.cached_series(iso, window_from.isoformat(), lookup.isoformat())
            source = "CACHE"
        picked = self.rollback_pick(series, lookup)
        if not picked:
            raise CBKFetchError(
                f"No CBK rate for {iso} on or within {MAX_ROLLBACK_DAYS} days before {lookup:%d %b %Y}"
                + (" (offline and not cached)" if source == "CACHE" else ""))
        d, fils, _ = picked
        if provisional:
            source += "-PROVISIONAL"
        return RateResult(iso, target, d, fils, source, (target - d).days)

    def average_rate(self, iso: str, start: date, end: date, offline: bool = False,
                     fallback: Optional[tuple[float, float]] = None) -> tuple[float, int]:
        """Mean of CBK daily rates in [start, end] -> (KWD per unit, n observations)."""
        iso = iso.upper()
        if iso == REPORTING_CURRENCY:
            return 1.0, 0
        series: dict[str, float] = {}
        if not offline:
            try:
                series = self.fetch_series(iso, start, end)
            except CBKFetchError:
                series = {}
        if not series and self.store is not None:
            series = self.store.cached_series(iso, start.isoformat(), end.isoformat())
        if series:
            vals = list(series.values())
            return fils_to_kwd(sum(vals) / len(vals)), len(vals)
        if fallback:
            return round((fallback[0] + fallback[1]) / 2.0, 9), 0
        raise CBKFetchError(f"No CBK rates for {iso} between {start} and {end}")

    def fetch_group_rates(self, currencies: list[str], reporting_date: date, comparative_date: date,
                          existing: Optional[dict[str, FXRate]] = None, offline: bool = False,
                          progress: Optional[Callable[[str], None]] = None) -> tuple[dict[str, FXRate], list[str]]:
        """Closing (CY & PY) and average (CY & PY) for every group currency.

        Manually overridden rates in `existing` are preserved. Returns (rates, errors).
        """
        existing = existing or {}
        out: dict[str, FXRate] = {}
        errors: list[str] = []
        say = progress or (lambda _m: None)
        cy_start = date(reporting_date.year, 1, 1)
        py_start = date(comparative_date.year, 1, 1)
        for iso in sorted(set(c.upper() for c in currencies)):
            if iso == REPORTING_CURRENCY:
                continue
            prev = existing.get(iso)
            if prev and prev.overridden:
                out[iso] = prev
                say(f"{iso}: manual override retained")
                continue
            fx = FXRate(iso) if prev is None else FXRate(**prev.__dict__)
            try:
                say(f"{iso}: closing rate as on {reporting_date:%d %b %Y} …")
                cy = self.closing_rate(iso, reporting_date, offline)
                say(f"{iso}: closing rate as on {comparative_date:%d %b %Y} …")
                py = self.closing_rate(iso, comparative_date, offline)
                fx.closing_cy, fx.fils_cy, fx.cbk_date_cy = cy.kwd_per_unit, cy.fils, cy.rate_date.isoformat()
                fx.closing_py, fx.fils_py, fx.cbk_date_py = py.kwd_per_unit, py.fils, py.rate_date.isoformat()
                say(f"{iso}: period average rates …")
                fx.average_cy, _ = self.average_rate(iso, cy_start, min(reporting_date, date.today()), offline,
                                                     (py.kwd_per_unit, cy.kwd_per_unit))
                fx.average_py, _ = self.average_rate(iso, py_start, comparative_date, offline,
                                                     (py.kwd_per_unit, py.kwd_per_unit))
                fx.source = cy.source
                fx.overridden = False
                if cy.source.endswith("PROVISIONAL"):
                    say(f"{iso}: {reporting_date:%d %b %Y} is in the future — latest published CBK rate "
                        f"of {cy.rate_date:%a %d %b %Y} applied provisionally; re-fetch after period end")
                elif cy.rolled_back_days:
                    say(f"{iso}: {reporting_date:%d %b} not published — rolled back "
                        f"{cy.rolled_back_days} day(s) to {cy.rate_date:%a %d %b %Y}")
                out[iso] = fx
            except Exception as exc:  # keep any previous value, report the error
                errors.append(str(exc))
                if prev:
                    out[iso] = prev
                say(f"{iso}: FAILED — {exc}")
        return out, errors
'''

##############################################################################################################
# MODULE: consolidation_engine.py
##############################################################################################################
_MODULES['consolidation_engine'] = r'''"""
consolidation_engine.py — Double-entry IFRS consolidation engine.

Pipeline (run for the current period "CY" and the comparative period "PY"):
  1. Adjusted local TBs   — posted IC reconciliation journals applied to the target entity's book (CY)
  2. IAS 21 translation   — assets/liabilities @ closing, income/expenses @ average, share capital &
                            pre-acquisition reserves @ historical; translation difference -> FCTR (3300)
  3. IC reconciliation    — pairwise matching of receivables/payables, loans, sales/purchases,
                            management fees, royalties and dividends (in transaction currency)
  4. Elimination JVs      — IFRS 3 investment vs equity + goodwill; IAS 21 goodwill retranslation;
                            IFRS 10 NCI carve-out (share of post-acquisition reserves, FCTR, profit,
                            dividends); IFRS 10.B86 100% intra-group eliminations; IFRS 11 / IAS 28
                            equity-method pick-up; Kuwait statutory KFAS 1%, NLST 2.5%, Zakat 1% and
                            10% statutory reserve (capped at 50% of share capital)
  5. Consolidation worksheet = Σ fully-consolidated translated TBs + Σ elimination JVs
  6. Statements           — IAS 1 or IFRS 18 profit or loss, OCI, financial position, IAS 7 cash flow
  7. Notes & checks       — goodwill, NCI, JV, FX, IC, Kuwait levies, expenses by nature, MPMs

Sign convention: Debit positive. Every statement line is defined as Σ coefficient × balance so the
Excel exporter can emit the identical live formula.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from models import (BUSINESS_FINANCING, BUSINESS_INVESTING, COA, EQUITY_METHODS, IC_TYPES,
                    METHOD_FULL_NCI, METHOD_LABELS, PL_CODES, STANDARD_IFRS18, EliminationJV,
                    Entity, GroupConfig, ICAdjustment, ICLine, ICMatch, JVLine, account_name,
                    new_adjustment_id)

CY, PY = "CY", "PY"
TOL = 0.005  # 0.005 KWD = half a fils

# IC GL accounts -> (ic_type, role, side that increases the IC balance)
IC_ACCOUNT_MAP: dict[str, tuple[str, str, str]] = {}
for _t, (_lbl, _r, _p, _pl) in IC_TYPES.items():
    IC_ACCOUNT_MAP[_r] = (_t, "R", "Cr" if COA[_r].kind in ("I", "L", "E") else "Dr")
    IC_ACCOUNT_MAP[_p] = (_t, "P", "Dr" if COA[_p].kind in ("X", "A", "E") else "Cr")
# 3250 dividends declared is a debit-natured equity account (increase = Dr)
IC_ACCOUNT_MAP["3250"] = ("DIVIDEND", "P", "Dr")


def fmt(v: Optional[float], dp: int = 0, paren: bool = True) -> str:
    if v is None:
        return "—"
    if abs(v) < 0.5 * 10 ** (-dp):
        return "–"
    s = f"{abs(v):,.{dp}f}"
    if v < 0:
        return f"({s})" if paren else f"-{s}"
    return s


# ----------------------------------------------------------------------------
# Statement line model
# ----------------------------------------------------------------------------
@dataclass
class StatementLine:
    key: str
    label: str
    style: str = "line"                    # header | line | subtotal | total | spacer | note
    terms: list[tuple[float, str, int]] = field(default_factory=list)  # (coef, code, offset 0=same,-1=prior)
    sum_keys: list[str] = field(default_factory=list)
    const_cy: float = 0.0
    const_py: float = 0.0
    note: str = ""
    cy: Optional[float] = None
    py: Optional[float] = None
    py_available: bool = True

    @property
    def is_amount(self) -> bool:
        return self.style not in ("header", "spacer")


def _t(codes, sign=1.0, offset=0):
    return [(float(sign), c, offset) for c in codes]


def _delta(codes, sign=1.0):
    """cash effect style: sign × (CY − PY)."""
    return [(float(sign), c, 0) for c in codes] + [(-float(sign), c, -1) for c in codes]


# ----------------------------------------------------------------------------
# Result container
# ----------------------------------------------------------------------------
@dataclass
class ConsolidationResult:
    cfg: GroupConfig
    local_adjusted: dict = field(default_factory=dict)       # pid -> eid -> code -> local
    translation_rows: dict = field(default_factory=dict)     # pid -> eid -> [dict]
    translated: dict = field(default_factory=dict)           # pid -> eid -> code -> kwd
    ic_lines: dict = field(default_factory=dict)             # pid -> eid -> [ICLine] (adjusted)
    matches: list[ICMatch] = field(default_factory=list)     # CY reconciliation
    matches_py: list[ICMatch] = field(default_factory=list)
    jvs: dict = field(default_factory=dict)                  # pid -> [EliminationJV]
    aggregate: dict = field(default_factory=dict)            # pid -> code -> kwd
    elim_net: dict = field(default_factory=dict)             # pid -> code -> kwd
    consolidated: dict = field(default_factory=dict)         # pid -> code -> kwd
    statements: dict = field(default_factory=dict)           # name -> [StatementLine]
    notes: dict = field(default_factory=dict)
    checks: list[dict] = field(default_factory=list)
    kpis: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    # ---- helpers -----------------------------------------------------------
    @property
    def full_entities(self) -> list[Entity]:
        return [e for e in self.cfg.entities if e.is_full]

    @property
    def equity_entities(self) -> list[Entity]:
        return [e for e in self.cfg.entities if e.method in EQUITY_METHODS]

    @property
    def ic_reconciled(self) -> bool:
        return all(m.status == "RECONCILED" for m in self.matches)

    @property
    def ic_total_variance_kwd(self) -> float:
        return round(sum(abs(m.variance_kwd) for m in self.matches if m.status != "RECONCILED"), 3)

    @property
    def all_checks_pass(self) -> bool:
        return all(c["passed"] for c in self.checks)

    def bal(self, pid: str, code: str) -> float:
        return self.consolidated.get(pid, {}).get(code, 0.0)

    def line(self, statement: str, key: str) -> Optional[StatementLine]:
        for l in self.statements.get(statement, []):
            if l.key == key:
                return l
        return None

    def value(self, statement: str, key: str, period: str = CY) -> float:
        l = self.line(statement, key)
        if not l:
            return 0.0
        v = l.cy if period == CY else l.py
        return v or 0.0

    def all_jvs(self, pid: str = CY) -> list[EliminationJV]:
        return self.jvs.get(pid, [])


# ----------------------------------------------------------------------------
# Engine
# ----------------------------------------------------------------------------
class ConsolidationEngine:
    def __init__(self, cfg: GroupConfig):
        self.cfg = cfg

    # ----------------------------------------------------- public API
    def run(self) -> ConsolidationResult:
        cfg = self.cfg
        r = ConsolidationResult(cfg)
        for pid in (CY, PY):
            prior = pid == PY
            r.local_adjusted[pid] = {}
            r.translation_rows[pid] = {}
            r.translated[pid] = {}
            r.ic_lines[pid] = {}
            for e in cfg.entities:
                local = self._adjusted_local(e, prior)
                r.local_adjusted[pid][e.entity_id] = local
                rows, tr = self._translate(e, local, prior)
                r.translation_rows[pid][e.entity_id] = rows
                r.translated[pid][e.entity_id] = tr
                r.ic_lines[pid][e.entity_id] = self._adjusted_ic_lines(e, prior)
            matches = self.reconcile(r, pid)
            if pid == CY:
                r.matches = matches
            else:
                r.matches_py = matches
            r.jvs[pid] = self._eliminations(r, pid, matches)
            agg: dict[str, float] = {}
            for e in r.full_entities:
                for code, v in r.translated[pid][e.entity_id].items():
                    agg[code] = agg.get(code, 0.0) + v
            el: dict[str, float] = {}
            for jv in r.jvs[pid]:
                for ln in jv.lines:
                    el[ln.code] = el.get(ln.code, 0.0) + ln.net
            cons = {c: round(agg.get(c, 0.0) + el.get(c, 0.0), 6) for c in set(agg) | set(el)}
            r.aggregate[pid] = agg
            r.elim_net[pid] = el
            r.consolidated[pid] = cons
        self._build_statements(r)
        self._build_notes(r)
        self._build_checks(r)
        self._build_kpis(r)
        return r

    # ----------------------------------------------------- step 1: local
    def _adjusted_local(self, e: Entity, prior: bool) -> dict[str, float]:
        local = e.balances(prior)
        if not prior:
            for a in self.cfg.ic_adjustments:
                if a.entity_id != e.entity_id:
                    continue
                local[a.dr_code] = local.get(a.dr_code, 0.0) + a.amount_local
                local[a.cr_code] = local.get(a.cr_code, 0.0) - a.amount_local
        return {k: round(v, 6) for k, v in local.items() if abs(v) > 1e-9}

    def _adjusted_ic_lines(self, e: Entity, prior: bool) -> list[ICLine]:
        out = []
        for l in e.ic_lines:
            if prior:
                if abs(l.prior_txn_amount) > 1e-9 or abs(l.prior_local_amount) > 1e-9:
                    out.append(ICLine(l.counterparty_id, l.ic_type, l.role, l.txn_currency,
                                      l.prior_txn_amount, l.prior_local_amount, reference=l.reference))
            else:
                out.append(ICLine(l.counterparty_id, l.ic_type, l.role, l.txn_currency,
                                  l.txn_amount, l.local_amount, reference=l.reference))
        if not prior:
            for a in self.cfg.ic_adjustments:
                if a.entity_id != e.entity_id:
                    continue
                out.extend(adjustment_ic_lines(a))
        return out

    # ----------------------------------------------------- step 2: IAS 21
    def rate_for(self, e: Entity, rate_type: str, prior: bool) -> float:
        if e.currency == self.cfg.reporting_currency:
            return 1.0
        if rate_type == "HIST":
            return e.historical_rate or self.cfg.fx(e.currency).rate("CLOSING", prior)
        return self.cfg.fx(e.currency).rate(rate_type, prior)

    def ccy_rate(self, ccy: str, rate_type: str, prior: bool) -> float:
        if ccy == self.cfg.reporting_currency:
            return 1.0
        return self.cfg.fx(ccy).rate(rate_type, prior)

    def _translate(self, e: Entity, local: dict[str, float], prior: bool):
        rows, tr = [], {}
        for code in sorted(local):
            acct = COA.get(code)
            rt = acct.rate_type if acct else "CLOSING"
            rate = self.rate_for(e, rt, prior)
            kwd = round(local[code] * rate, 6)
            rows.append(dict(code=code, name=account_name(code), rate_type=rt,
                             local=local[code], rate=rate, kwd=kwd))
            tr[code] = tr.get(code, 0.0) + kwd
        cta = -round(sum(tr.values()), 6)
        if abs(cta) > 1e-9:
            rows.append(dict(code="3300", name="Translation difference (IAS 21.39(c)) to FCTR",
                             rate_type="PLUG", local=0.0, rate=0.0, kwd=cta))
            tr["3300"] = tr.get("3300", 0.0) + cta
        return rows, tr

    # ----------------------------------------------------- step 3: IC recon
    def reconcile(self, r: ConsolidationResult, pid: str) -> list[ICMatch]:
        prior = pid == PY
        cfg = self.cfg
        agg: dict[tuple, dict] = {}
        for e in cfg.entities:
            for l in r.ic_lines[pid][e.entity_id]:
                k = (e.entity_id, l.counterparty_id, l.ic_type, l.role)
                d = agg.setdefault(k, {"txn": {}, "local": 0.0})
                d["txn"][l.txn_currency] = d["txn"].get(l.txn_currency, 0.0) + l.txn_amount
                d["local"] += l.local_amount
        matches: list[ICMatch] = []
        seen = set()
        for (eid, cp, t, role), d in sorted(agg.items()):
            rec_id, pay_id = (eid, cp) if role == "R" else (cp, eid)
            key = (rec_id, pay_id, t)
            if key in seen:
                continue
            seen.add(key)
            rd = agg.get((rec_id, pay_id, t, "R"), {"txn": {}, "local": 0.0})
            pdd = agg.get((pay_id, rec_id, t, "P"), {"txn": {}, "local": 0.0})
            is_pl = IC_TYPES[t][3]
            rt = "AVERAGE" if is_pl else "CLOSING"
            rec_e, pay_e = cfg.entity(rec_id), cfg.entity(pay_id)
            if rec_e is None or pay_e is None:
                r.errors.append(f"IC line references unknown entity {rec_id if rec_e is None else pay_id}")
                continue
            rec_kwd = round(rd["local"] * self.rate_for(rec_e, rt, prior), 3)
            pay_kwd = round(pdd["local"] * self.rate_for(pay_e, rt, prior), 3)
            ccys = {c for c, v in {**rd["txn"], **pdd["txn"]}.items() if abs(v) > 1e-9} or {"KWD"}
            if len(ccys) == 1:
                ccy = next(iter(ccys))
                r_txn = rd["txn"].get(ccy, 0.0)
                p_txn = pdd["txn"].get(ccy, 0.0)
                var_txn = round(r_txn - p_txn, 3)
                var_kwd = round(var_txn * self.ccy_rate(ccy, rt, prior), 3)
            else:  # mixed transaction currencies: compare in KWD
                ccy = cfg.reporting_currency
                r_txn = sum(v * self.ccy_rate(c, rt, prior) for c, v in rd["txn"].items())
                p_txn = sum(v * self.ccy_rate(c, rt, prior) for c, v in pdd["txn"].items())
                var_txn = var_kwd = round(r_txn - p_txn, 3)
            one_sided = (abs(rd["local"]) < 1e-9 and not rd["txn"]) or (abs(pdd["local"]) < 1e-9 and not pdd["txn"])
            if abs(var_txn) < TOL and not one_sided:
                status = "RECONCILED"
            elif one_sided:
                status = "ONE-SIDED"
            else:
                status = "UNRECONCILED"
            matches.append(ICMatch(
                pair_key=f"{rec_id}>{pay_id}:{t}", ic_type=t, receivable_entity=rec_id,
                payable_entity=pay_id, txn_currency=ccy, receivable_txn=round(r_txn, 3),
                payable_txn=round(p_txn, 3), receivable_kwd=rec_kwd, payable_kwd=pay_kwd,
                variance_txn=var_txn, variance_kwd=var_kwd, status=status,
                eliminated=bool(rec_e.is_full and pay_e.is_full)))
        return matches

    # ----------------------------------------------------- step 4: JVs
    def _eliminations(self, r: ConsolidationResult, pid: str, matches: list[ICMatch]) -> list[EliminationJV]:
        prior = pid == PY
        cfg = self.cfg
        jvs: list[EliminationJV] = []
        n = [0]

        def new(title, category, ref, narrative) -> EliminationJV:
            n[0] += 1
            jv = EliminationJV(f"{pid}-JV-{n[0]:02d}", title, category, ref, narrative)
            jvs.append(jv)
            return jv

        def add(jv: EliminationJV, code: str, amount: float, entity: str = ""):
            """amount > 0 -> Dr, < 0 -> Cr."""
            amount = round(amount, 3)
            if abs(amount) < 0.0005:
                return
            jv.lines.append(JVLine(code, account_name(code), amount if amount > 0 else 0.0,
                                   -amount if amount < 0 else 0.0, entity))

        parent = cfg.parent
        r.notes.setdefault("goodwill", {})[pid] = []
        r.notes.setdefault("nci", {})[pid] = []
        r.notes.setdefault("equity_method", {})[pid] = []
        nci_dividends_paid = 0.0

        for e in cfg.entities:
            if e.is_parent:
                continue
            tr = r.translated[pid][e.entity_id]
            loc = r.local_adjusted[pid][e.entity_id]
            hist = e.historical_rate or 1.0
            closing = self.rate_for(e, "CLOSING", prior)
            avg = self.rate_for(e, "AVERAGE", prior)
            na_acq_local = e.acq_share_capital_local + e.acq_reserves_local
            na_acq_hist = na_acq_local * hist

            if e.is_full:
                nci = e.nci_pct / 100.0
                cost = e.investment_cost_kwd
                nci_acq = nci * na_acq_hist
                gw_hist = cost + nci_acq - na_acq_hist
                gw_local = gw_hist / hist if hist else 0.0
                gw_close = gw_local * closing

                jv = new(f"Investment elimination — {e.name}", "IFRS 3 Business Combination",
                         "IFRS 3.19, 3.32; IFRS 10.B86(b)",
                         f"Eliminate Parent's cost of investment (KWD {cost:,.0f}) against {e.name}'s "
                         f"share capital and pre-acquisition reserves at the historical rate {hist:.5f}; "
                         f"recognise goodwill and NCI at its proportionate share ({e.nci_pct:.2f}%) of "
                         f"identifiable net assets.")
                add(jv, "3000", e.acq_share_capital_local * hist, e.name)
                add(jv, "3200", e.acq_reserves_local * hist, e.name)
                if gw_hist >= 0:
                    add(jv, "1450", gw_hist, e.name)
                else:  # bargain purchase recognised in prior periods -> retained earnings
                    add(jv, "3200", gw_hist, e.name)
                add(jv, "1500", -cost, parent.name if parent else "")
                add(jv, "3400", -nci_acq, e.name)

                fx_gw = gw_close - gw_hist if gw_hist > 0 else 0.0
                if abs(fx_gw) > 0.0005:
                    jv = new(f"Goodwill retranslation — {e.name}", "IAS 21 Foreign Operation",
                             "IAS 21.47",
                             f"Goodwill of {e.currency} {gw_local:,.0f} is an asset of the foreign operation, "
                             f"retranslated from historical {hist:.5f} to closing {closing:.5f}.")
                    add(jv, "1450", fx_gw, e.name)
                    add(jv, "3300", -fx_gw, e.name)

                r.notes["goodwill"][pid].append(dict(
                    entity=e.name, currency=e.currency, cost=cost, na_acq_local=na_acq_local,
                    na_acq_kwd=na_acq_hist, nci_acq=nci_acq, gw_hist=gw_hist, gw_local=gw_local,
                    gw_closing=gw_close if gw_hist > 0 else 0.0, fx=fx_gw, hist_rate=hist, closing_rate=closing))

                if nci > 0:
                    profit = -sum(v for c, v in tr.items() if c in PL_CODES)
                    t3100, t3200 = tr.get("3100", 0.0), tr.get("3200", 0.0)
                    t3300, t3250 = tr.get("3300", 0.0), tr.get("3250", 0.0)
                    post_acq_sr = -t3100
                    post_acq_re = -t3200 - e.acq_reserves_local * hist
                    jv = new(f"Non-controlling interests — {e.name}", "IFRS 10 NCI",
                             "IFRS 10.22, B94; IAS 1.81B",
                             f"Attribute {e.nci_pct:.2f}% of {e.name}'s post-acquisition reserves, translation "
                             f"reserve, profit for the period and dividends to non-controlling interests.")
                    add(jv, "3100", nci * post_acq_sr, e.name)
                    add(jv, "3200", nci * post_acq_re, e.name)
                    add(jv, "3300", nci * -t3300, e.name)
                    add(jv, "3500", nci * profit, e.name)
                    add(jv, "3400", -nci * (post_acq_sr + post_acq_re - t3300 + profit), e.name)
                    if abs(t3250) > 0.0005:
                        add(jv, "3400", nci * t3250, e.name)
                        add(jv, "3250", -nci * t3250, e.name)
                        nci_dividends_paid += nci * t3250
                    total_eq = -sum(tr.get(c, 0.0) for c in ("3000", "3100", "3200", "3250", "3300")) + profit
                    r.notes["nci"][pid].append(dict(
                        entity=e.name, nci_pct=e.nci_pct, net_assets=total_eq, nci_acq=nci_acq,
                        post_acq=nci * (post_acq_sr + post_acq_re), fctr=nci * -t3300, profit=profit,
                        nci_profit=nci * profit, dividends=nci * t3250,
                        nci_closing=nci_acq + nci * (post_acq_sr + post_acq_re - t3300 + profit - t3250)))

            elif e.method in EQUITY_METHODS:
                pct = e.effective_pct / 100.0
                cost = e.investment_cost_kwd
                na_close_local = sum(v for c, v in loc.items() if COA.get(c) and COA[c].kind in ("A", "L"))
                na_open_local = -sum(loc.get(c, 0.0) for c in ("3000", "3100", "3200"))
                profit_local = -sum(v for c, v in loc.items() if c in PL_CODES)
                x1 = pct * (na_open_local - na_acq_local) * hist
                x2 = pct * profit_local * avg
                d = 0.0
                for m in matches:
                    if m.ic_type == "DIVIDEND" and m.payable_entity == e.entity_id:
                        d += m.receivable_kwd
                target = cost + pct * (na_close_local * closing - na_acq_hist)
                x4 = target - cost - x1 - x2 + d
                kind = "joint venture" if e.method == "JV_EQUITY" else "associate"
                jv = new(f"Equity method — {e.name}", "IFRS 11 / IAS 28 Equity Method",
                         "IAS 28.10, 28.32; IFRS 11.24",
                         f"Recognise the Group's {e.effective_pct:.2f}% share of the {kind}'s post-acquisition "
                         f"reserves, profit for the period (at average {avg:.5f}) and translation movements; "
                         f"distributions received reduce the carrying amount.")
                add(jv, "1550", x1, e.name)
                add(jv, "3200", -x1, e.name)
                add(jv, "1550", x2, e.name)
                add(jv, "4500", -x2, e.name)
                if d:
                    add(jv, "4200", d, parent.name if parent else "")
                    add(jv, "1550", -d, e.name)
                add(jv, "1550", x4, e.name)
                add(jv, "3300", -x4, e.name)
                r.notes["equity_method"][pid].append(dict(
                    entity=e.name, method=METHOD_LABELS[e.method], pct=e.effective_pct, currency=e.currency,
                    cost=cost, share_open_reserves=x1, share_profit=x2, dividends=d, fx=x4,
                    carrying=target, na_close_local=na_close_local, profit_local=profit_local,
                    closing_rate=closing, avg_rate=avg))

        # ---- intra-group balances and transactions (100%)
        for m in matches:
            if not m.eliminated:
                continue
            t_lbl, r_code, p_code, is_pl = IC_TYPES[m.ic_type]
            rec_name = cfg.entity_name(m.receivable_entity)
            pay_name = cfg.entity_name(m.payable_entity)
            jv = new(f"Intra-group {t_lbl.lower()} — {rec_name} / {pay_name}",
                     "IFRS 10 Intra-group Elimination", "IFRS 10.B86(c)",
                     f"Eliminate in full the intra-group {t_lbl.lower()} between {rec_name} and {pay_name}"
                     + ("." if m.status == "RECONCILED" else
                        f"; unreconciled variance of {m.txn_currency} {m.variance_txn:,.2f} held in IC suspense "
                        f"pending a reconciliation entry."))
            if COA[r_code].kind in ("I", "L", "E"):  # receivable side is credit natured (income)
                add(jv, r_code, m.receivable_kwd, rec_name)
            else:
                add(jv, r_code, -m.receivable_kwd, rec_name)
            if COA[p_code].kind in ("X", "A") or p_code == "3250":
                add(jv, p_code, -m.payable_kwd, pay_name)
            else:
                add(jv, p_code, m.payable_kwd, pay_name)
            net = round(sum(l.net for l in jv.lines), 3)
            # A transaction-currency variance (cut-off) goes to IC suspense; the remaining
            # difference is translation (both sides agree in transaction currency) and goes to
            # FCTR for balances / FX for P&L flows.
            suspense = 0.0
            if m.status != "RECONCILED":
                # receivable side is an asset: net ≈ −variance; income side: net ≈ +variance
                suspense = m.variance_kwd if COA[r_code].kind == "A" else -m.variance_kwd
                add(jv, "2999", suspense)
            residual = -(net + round(suspense, 3))
            if abs(residual) > 0.0005:
                add(jv, "5800" if is_pl else "3300", residual)

        # ---- Kuwait statutory deductions (Parent company, Kuwait Commercial Companies Law)
        r.notes.setdefault("kuwait", {})[pid] = None
        if parent and cfg.auto_kuwait_levies and parent.jurisdiction.lower().startswith("kuwait"):
            ploc = r.translated[pid][parent.entity_id]
            if abs(ploc.get("5700", 0.0)) < 0.0005:
                profit_before = -sum(v for c, v in ploc.items() if c in PL_CODES)
                base = max(0.0, profit_before)
                sc = -ploc.get("3000", 0.0)
                sr_open = -ploc.get("3100", 0.0)
                sr_cap_room = max(0.0, 0.5 * sc - sr_open)
                sr = min(0.10 * base, sr_cap_room)
                kfas = 0.01 * max(0.0, base - sr)
                nlst = 0.025 * base
                zakat = 0.01 * base
                total = kfas + nlst + zakat
                r.notes["kuwait"][pid] = dict(
                    profit_before=profit_before, base=base, share_capital=sc, sr_open=sr_open,
                    sr_cap=0.5 * sc, sr_transfer=sr, sr_closing=sr_open + sr, kfas=kfas, nlst=nlst,
                    zakat=zakat, total=total, capped=sr < 0.10 * base - 0.0005)
                if total > 0.0005:
                    jv = new("KFAS, NLST and Zakat — Parent", "Kuwait Statutory Deductions",
                             "Law 1/2016 (CCL); Law 19/2000 (NLST); Law 46/2006 (Zakat); KFAS AoA",
                             f"Provide KFAS 1% (after statutory reserve transfer), NLST 2.5% and Zakat 1% "
                             f"on the Parent Company's profit of KWD {base:,.0f}.")
                    add(jv, "5700", kfas, parent.name)
                    add(jv, "5700", nlst, parent.name)
                    add(jv, "5700", zakat, parent.name)
                    add(jv, "2350", -total, parent.name)
                if sr > 0.0005:
                    jv = new("Transfer to statutory reserve — Parent", "Kuwait Statutory Reserve",
                             "Law 1/2016 art. 222 (CCL)",
                             "Transfer 10% of profit before KFAS, NLST and Zakat to the statutory reserve "
                             "until it reaches 50% of paid-up share capital.")
                    add(jv, "3200", sr, parent.name)
                    add(jv, "3100", -sr, parent.name)

        r.notes.setdefault("nci_dividends_paid", {})[pid] = nci_dividends_paid
        for jv in jvs:
            if not jv.balanced:
                r.errors.append(f"{jv.jv_no} not balanced: Dr {jv.total_dr:,.3f} / Cr {jv.total_cr:,.3f}")
        return jvs

    # ----------------------------------------------------- step 6: statements
    def _evaluate(self, r: ConsolidationResult, lines: list[StatementLine], cf: bool = False):
        idx = {l.key: l for l in lines}
        for l in lines:
            if not l.is_amount:
                continue
            for pid, attr in ((CY, "cy"), (PY, "py")):
                if l.sum_keys:
                    vals = [getattr(idx[k], attr) for k in l.sum_keys if k in idx]
                    if any(v is None for v in vals):
                        setattr(l, attr, None)
                        continue
                    v = sum(vals) + (l.const_cy if pid == CY else l.const_py)
                else:
                    if pid == PY and (any(off == -1 for _, _, off in l.terms) or not l.py_available):
                        setattr(l, attr, None)
                        continue
                    v = 0.0
                    for coef, code, off in l.terms:
                        src = pid if off == 0 else PY
                        v += coef * r.bal(src, code)
                    v += l.const_cy if pid == CY else l.const_py
                setattr(l, attr, round(v, 3))

    def _build_statements(self, r: ConsolidationResult):
        cfg = self.cfg
        ifrs18 = cfg.standard == STANDARD_IFRS18
        biz = cfg.business_activity
        L = StatementLine
        S: dict[str, list[StatementLine]] = {}

        # ------------------------------------------------ profit or loss
        if not ifrs18:
            pl = [
                L("rev", "Revenue", terms=_t(["4000", "4050"], -1), note="N3"),
                L("cos", "Cost of sales", terms=_t(["5000", "5050"], -1)),
                L("gp", "Gross profit", "subtotal", sum_keys=["rev", "cos"]),
                L("oi", "Other operating income", terms=_t(["4100", "4150", "4400"], -1)),
                L("sd", "Selling and distribution expenses", terms=_t(["5300"], -1)),
                L("ga", "General and administrative expenses",
                  terms=_t(["5100", "5200", "5400", "5450", "5460", "5800"], -1), note="N10"),
                L("op", "Operating profit", "subtotal", sum_keys=["gp", "oi", "sd", "ga"]),
                L("inv", "Investment income", terms=_t(["4200", "4300"], -1)),
                L("fin", "Finance costs", terms=_t(["5500"], -1)),
                L("eq", "Share of results of joint ventures and associates", terms=_t(["4500"], -1), note="N7"),
                L("pbt", "Profit before KFAS, NLST, Zakat and income tax", "subtotal",
                  sum_keys=["op", "inv", "fin", "eq"]),
                L("ktax", "KFAS, NLST and Zakat", terms=_t(["5700"], -1), note="N9"),
                L("tax", "Income tax expense", terms=_t(["5600"], -1)),
                L("cont", "Profit from continuing operations", "subtotal", sum_keys=["pbt", "ktax", "tax"]),
                L("disc", "Profit / (loss) from discontinued operations", terms=_t(["4900"], -1)),
                L("np", "Profit for the period", "total", sum_keys=["cont", "disc"]),
            ]
        else:
            inv_in_op = biz in (BUSINESS_INVESTING, BUSINESS_FINANCING)
            fin_in_op = biz == BUSINESS_FINANCING
            pl = [
                L("h_op", "OPERATING CATEGORY", "header"),
                L("rev", "Revenue", terms=_t(["4000", "4050"], -1), note="N3"),
                L("cos", "Cost of sales", terms=_t(["5000", "5050"], -1)),
                L("gp", "Gross profit", "subtotal", sum_keys=["rev", "cos"]),
                L("oi", "Other operating income", terms=_t(["4100", "4150", "4400"], -1)),
                L("sd", "Selling and distribution expenses", terms=_t(["5300"], -1)),
                L("ga", "General and administrative expenses",
                  terms=_t(["5100", "5200", "5400", "5450", "5460", "5800"], -1), note="N10"),
            ]
            op_keys = ["gp", "oi", "sd", "ga"]
            if inv_in_op:
                pl.append(L("inv_op", "Income from investments (main business activity)",
                            terms=_t(["4200", "4300"], -1)))
                op_keys.append("inv_op")
            if fin_in_op:
                pl.append(L("fin_op", "Interest expense on financing provided to customers",
                            terms=_t(["5500"], -1)))
                op_keys.append("fin_op")
            pl.append(L("op", "Operating profit / (loss)", "subtotal", sum_keys=op_keys))
            pl.append(L("h_inv", "INVESTING CATEGORY", "header"))
            pl.append(L("eq", "Share of profit of equity-accounted investees", terms=_t(["4500"], -1), note="N7"))
            pbfit_keys = ["op", "eq"]
            if not inv_in_op:
                pl.append(L("inv", "Dividend and interest income", terms=_t(["4200", "4300"], -1)))
                pbfit_keys.append("inv")
            pl.append(L("pbfit", "Profit / (loss) before financing and income taxes", "subtotal",
                        sum_keys=pbfit_keys))
            pl.append(L("h_fin", "FINANCING CATEGORY", "header"))
            pbt_keys = ["pbfit"]
            if not fin_in_op:
                pl.append(L("fin", "Interest expense on borrowings", terms=_t(["5500"], -1)))
                pbt_keys.append("fin")
            pl.append(L("pbt", "Profit / (loss) before income taxes", "subtotal", sum_keys=pbt_keys))
            pl += [
                L("h_tax", "INCOME TAXES CATEGORY", "header"),
                L("tax", "Income tax expense", terms=_t(["5600"], -1)),
                L("ktax", "KFAS, NLST and Zakat", terms=_t(["5700"], -1), note="N9"),
                L("cont", "Profit / (loss) from continuing operations", "subtotal", sum_keys=["pbt", "tax", "ktax"]),
                L("h_disc", "DISCONTINUED OPERATIONS CATEGORY", "header"),
                L("disc", "Profit / (loss) from discontinued operations", terms=_t(["4900"], -1)),
                L("np", "Profit / (loss) for the period", "total", sum_keys=["cont", "disc"]),
            ]
        pl += [
            L("sp1", "", "spacer"),
            L("h_attr", "Profit attributable to:", "header"),
            L("own", "Owners of the Parent", terms=_t(PL_CODES + ["3500"], -1)),
            L("nci", "Non-controlling interests", terms=_t(["3500"], 1), note="N6"),
            L("np2", "", "total", sum_keys=["own", "nci"]),
        ]
        S["pl"] = pl

        # ------------------------------------------------ OCI
        S["oci"] = [
            L("np", "Profit for the period", terms=_t(PL_CODES, -1)),
            L("h", "Other comprehensive income — items that may be reclassified to profit or loss:", "header"),
            L("fctr", "Exchange differences on translation of foreign operations (IAS 21)",
              terms=_delta(["3300"], -1)),
            L("tci", "Total comprehensive income for the period", "total", sum_keys=["np", "fctr"]),
        ]

        # ------------------------------------------------ financial position
        if ifrs18:
            nca = [L("ppe", "Property, plant and equipment", terms=_t(["1300"])),
                   L("gw", "Goodwill", terms=_t(["1450"]), note="N5"),
                   L("intg", "Intangible assets", terms=_t(["1400"]))]
        else:
            nca = [L("ppe", "Property, plant and equipment", terms=_t(["1300"])),
                   L("intg", "Intangible assets and goodwill", terms=_t(["1400", "1450"]), note="N5")]
        nca += [L("jv", "Investments in joint ventures and associates", terms=_t(["1550"]), note="N7"),
                L("isub", "Investment in subsidiaries (uneliminated)", terms=_t(["1500"])),
                L("lrp", "Loans to related parties", terms=_t(["1600"]))]
        nca_keys = [l.key for l in nca]
        bs = [L("h_a", "ASSETS", "header"), L("h_nca", "Non-current assets", "header")] + nca + [
            L("tnca", "Total non-current assets", "subtotal", sum_keys=nca_keys),
            L("h_ca", "Current assets", "header"),
            L("inv", "Inventories", terms=_t(["1200"])),
            L("tr", "Trade and other receivables", terms=_t(["1100"])),
            L("drp", "Amounts due from related parties", terms=_t(["1150"])),
            L("cash", "Cash and cash equivalents", terms=_t(["1000"])),
            L("tca", "Total current assets", "subtotal", sum_keys=["inv", "tr", "drp", "cash"]),
            L("ta", "TOTAL ASSETS", "total", sum_keys=["tnca", "tca"]),
            L("sp1", "", "spacer"),
            L("h_el", "EQUITY AND LIABILITIES", "header"),
            L("h_eq", "Equity", "header"),
            L("sc", "Share capital", terms=_t(["3000"], -1)),
            L("sr", "Statutory reserve", terms=_t(["3100"], -1), note="N9"),
            L("fctr", "Foreign currency translation reserve", terms=_t(["3300"], -1)),
            L("re", "Retained earnings", terms=_t(["3200", "3250", "3500"] + PL_CODES, -1)),
            L("eqo", "Equity attributable to owners of the Parent", "subtotal", sum_keys=["sc", "sr", "fctr", "re"]),
            L("ncib", "Non-controlling interests", terms=_t(["3400"], -1), note="N6"),
            L("te", "Total equity", "subtotal", sum_keys=["eqo", "ncib"]),
            L("h_ncl", "Non-current liabilities", "header"),
            L("ltb", "Long-term borrowings", terms=_t(["2200"], -1)),
            L("lfrp", "Loans from related parties", terms=_t(["2250"], -1)),
            L("tncl", "Total non-current liabilities", "subtotal", sum_keys=["ltb", "lfrp"]),
            L("h_cl", "Current liabilities", "header"),
            L("tp", "Trade and other payables", terms=_t(["2000"], -1)),
            L("dtrp", "Amounts due to related parties", terms=_t(["2050"], -1)),
            L("stb", "Short-term borrowings", terms=_t(["2100"], -1)),
            L("itp", "Income tax payable", terms=_t(["2300"], -1)),
            L("kp", "KFAS, NLST and Zakat payable", terms=_t(["2350"], -1), note="N9"),
            L("susp", "Intercompany suspense (unreconciled)", terms=_t(["2999"], -1), note="N8"),
            L("tcl", "Total current liabilities", "subtotal", sum_keys=["tp", "dtrp", "stb", "itp", "kp", "susp"]),
            L("tl", "Total liabilities", "subtotal", sum_keys=["tncl", "tcl"]),
            L("tel", "TOTAL EQUITY AND LIABILITIES", "total", sum_keys=["te", "tl"]),
        ]
        S["bs"] = bs

        # ------------------------------------------------ cash flow (IAS 7 indirect)
        self._evaluate(r, S["pl"])
        eq_div = sum(x["dividends"] for x in r.notes["equity_method"].get(CY, []))
        nci_div = r.notes["nci_dividends_paid"].get(CY, 0.0)
        wc_codes = [("drec", "(Increase) / decrease in trade and other receivables", ["1100"]),
                    ("dinv", "(Increase) / decrease in inventories", ["1200"]),
                    ("drp", "Movement in related-party balances", ["1150", "2050"]),
                    ("dpay", "Increase / (decrease) in trade and other payables", ["2000"]),
                    ("dsus", "Movement in intercompany suspense", ["2999"])]
        if not ifrs18:
            cf = [L("h_op", "Cash flows from operating activities", "header"),
                  L("start", "Profit before KFAS, NLST, Zakat and income tax",
                    terms=_t([c for c in PL_CODES if c not in ("5600", "5700", "4900")], -1)),
                  L("h_adj", "Adjustments for:", "header"),
                  L("da", "Depreciation and amortisation", terms=_t(["5200"])),
                  L("finc", "Finance costs", terms=_t(["5500"])),
                  L("invi", "Investment income", terms=_t(["4200", "4300"])),
                  L("eqr", "Share of results of joint ventures and associates", terms=_t(["4500"]))]
            adj_keys = ["start", "da", "finc", "invi", "eqr"]
        else:
            op_terms = [c for c in PL_CODES if COA[c].ifrs18_cat == "OPERATING"]
            if biz in (BUSINESS_INVESTING, BUSINESS_FINANCING):
                op_terms += ["4200", "4300"]
            if biz == BUSINESS_FINANCING:
                op_terms += ["5500"]
            cf = [L("h_op", "Cash flows from operating activities", "header"),
                  L("start", "Operating profit / (loss)", terms=_t(op_terms, -1)),
                  L("h_adj", "Adjustments for:", "header"),
                  L("da", "Depreciation and amortisation", terms=_t(["5200"]))]
            adj_keys = ["start", "da"]
            if biz in (BUSINESS_INVESTING, BUSINESS_FINANCING):
                cf.append(L("invi", "Investment income classified in investing activities", terms=_t(["4200", "4300"])))
                adj_keys.append("invi")
            if biz == BUSINESS_FINANCING:
                cf.append(L("finc", "Interest expense classified in financing activities", terms=_t(["5500"])))
                adj_keys.append("finc")
        for k, lbl, codes in wc_codes:
            cf.append(L(k, lbl, terms=_delta(codes, -1)))
            adj_keys.append(k)
        cf += [
            L("cgo", "Cash generated from operations", "subtotal", sum_keys=list(adj_keys)),
            L("taxp", "KFAS, NLST, Zakat and income taxes paid",
              terms=_t(["5600", "5700"], -1) + _delta(["2300", "2350"], -1)),
            L("nop", "Net cash from operating activities", "subtotal", sum_keys=["cgo", "taxp"]),
            L("h_inv", "Cash flows from investing activities", "header"),
            L("capex", "Purchase of property, plant, equipment and intangibles",
              terms=_delta(["1300", "1400"], -1) + _t(["5200"], -1)),
            L("divjv", "Dividends received from joint ventures and associates", const_cy=eq_div, py_available=False),
            L("invr", "Dividends and interest received", terms=_t(["4200", "4300"], -1), py_available=False),
            L("lrp", "Loans to related parties", terms=_delta(["1600"], -1)),
            L("ninv", "Net cash used in investing activities", "subtotal", sum_keys=["capex", "divjv", "invr", "lrp"]),
            L("h_fin", "Cash flows from financing activities", "header"),
            L("borr", "Net proceeds from / (repayment of) borrowings", terms=_delta(["2100", "2200", "2250"], -1)),
            L("intp", "Interest paid", terms=_t(["5500"], -1), py_available=False),
            L("divp", "Dividends paid to owners of the Parent", terms=_t(["3250"], -1), py_available=False),
            L("divn", "Dividends paid to non-controlling interests", const_cy=-nci_div, py_available=False),
            L("shc", "Proceeds from issue of share capital", terms=_delta(["3000"], -1)),
            L("nfin", "Net cash used in financing activities", "subtotal", sum_keys=["borr", "intp", "divp", "divn", "shc"]),
            L("sp1", "", "spacer"),
            L("net", "Net increase / (decrease) in cash and cash equivalents", "subtotal",
              sum_keys=["nop", "ninv", "nfin"]),
            L("open", "Cash and cash equivalents at the beginning of the period", terms=_t(["1000"], 1, -1)),
        ]
        S["cf"] = cf
        self._evaluate(r, cf, cf=True)
        net = next(l for l in cf if l.key == "net").cy or 0.0
        delta_cash = r.bal(CY, "1000") - r.bal(PY, "1000")
        fx_effect = round(delta_cash - net, 3)
        cf += [
            L("fx", "Effect of exchange rate changes on cash and cash equivalents", const_cy=fx_effect,
              py_available=False),
            L("close", "Cash and cash equivalents at the end of the period", "total",
              sum_keys=["net", "open", "fx"]),
        ]
        for l in cf:  # PY column not available without the pre-comparative balance sheet
            if l.is_amount:
                l.py_available = False
        self._evaluate(r, S["oci"])
        self._evaluate(r, S["bs"])
        # control lines appear only when they carry a balance (uneliminated investment, IC suspense)
        S["bs"] = [l for l in S["bs"] if not (l.key in ("isub", "susp", "lrp", "lfrp", "drp", "dtrp")
                                              and abs(l.cy or 0) < 0.5 and abs(l.py or 0) < 0.5)]
        self._evaluate(r, cf, cf=True)
        for l in cf:
            l.py = None
        r.statements = S

    # ----------------------------------------------------- step 7: notes
    def _build_notes(self, r: ConsolidationResult):
        cfg = self.cfg
        # FX
        ccys = sorted({e.currency for e in cfg.entities if e.currency != cfg.reporting_currency})
        r.notes["fx"] = [dict(currency=c, closing_cy=cfg.fx(c).closing_cy, average_cy=cfg.fx(c).average_cy,
                              closing_py=cfg.fx(c).closing_py, average_py=cfg.fx(c).average_py,
                              fils_cy=cfg.fx(c).fils_cy, fils_py=cfg.fx(c).fils_py,
                              cbk_date_cy=cfg.fx(c).cbk_date_cy, cbk_date_py=cfg.fx(c).cbk_date_py,
                              source=cfg.fx(c).source, overridden=cfg.fx(c).overridden) for c in ccys]
        # Structure
        r.notes["structure"] = [dict(
            name=e.name, jurisdiction=e.jurisdiction, currency=e.currency, direct=e.direct_pct,
            effective=e.effective_pct, nci=e.nci_pct, method=METHOD_LABELS.get(e.method, e.method),
            parent=cfg.entity_name(e.parent_id) if e.parent_id else "—", is_parent=e.is_parent)
            for e in cfg.entities]
        # Expenses by nature (operating category)
        nat: dict[str, dict[str, float]] = {}
        for pid in (CY, PY):
            for code, a in COA.items():
                if a.kind == "X" and a.nature:
                    nat.setdefault(a.nature, {CY: 0.0, PY: 0.0})
                    nat[a.nature][pid] += r.bal(pid, code)
        r.notes["by_nature"] = [dict(nature=k, cy=v[CY], py=v[PY]) for k, v in nat.items()]
        # MPMs
        r.notes["mpm"] = self._mpm(r)
        # IC summary
        r.notes["ic_adjustments"] = [dict(adj_id=a.adj_id, entity=cfg.entity_name(a.entity_id),
                                          counterparty=cfg.entity_name(a.counterparty_id), reason=a.reason,
                                          dr=a.dr_code, cr=a.cr_code, amount_local=a.amount_local,
                                          currency=(cfg.entity(a.entity_id).currency if cfg.entity(a.entity_id) else ""),
                                          txn_currency=a.txn_currency, txn_amount=a.txn_amount,
                                          narration=a.narration, posted_by=a.posted_by, posted_at=a.posted_at)
                                     for a in cfg.ic_adjustments]
        # Segment-style contribution by entity (translated profit)
        contrib = []
        for e in cfg.entities:
            tr = r.translated[CY][e.entity_id]
            rev = -sum(tr.get(c, 0.0) for c in ("4000", "4050"))
            profit = -sum(v for c, v in tr.items() if c in PL_CODES)
            contrib.append(dict(entity=e.name, currency=e.currency, revenue=rev, profit=profit,
                                method=e.method, full=e.is_full))
        r.notes["contribution"] = contrib

    def _mpm(self, r: ConsolidationResult) -> list[dict]:
        out = []
        op_cy = r.value("pl", "op", CY)
        op_py = r.value("pl", "op", PY)
        nci_subs = [e for e in r.full_entities if e.method == METHOD_FULL_NCI and e.nci_pct > 0]
        for m in self.cfg.mpms:
            if not m.enabled:
                continue
            items = []
            tot = {CY: 0.0, PY: 0.0}
            for a in m.adjustments:
                row = dict(label=a.label, tax_rate=a.tax_rate)
                for pid in (CY, PY):
                    amt = sum(r.bal(pid, c) for c in a.codes)
                    if pid == CY:
                        amt += a.fixed_amount
                    tax = -amt * a.tax_rate / 100.0
                    nci_amt = 0.0
                    for e in nci_subs:
                        sub_amt = sum(r.translated[pid][e.entity_id].get(c, 0.0) for c in a.codes)
                        nci_amt += -sub_amt * (1 - a.tax_rate / 100.0) * e.nci_pct / 100.0
                    row[pid] = amt
                    row[f"tax_{pid}"] = tax
                    row[f"nci_{pid}"] = nci_amt
                    tot[pid] += amt
                items.append(row)
            out.append(dict(name=m.name, description=m.description, base_label="Operating profit / (loss)",
                            base_cy=op_cy, base_py=op_py, items=items,
                            mpm_cy=op_cy + tot[CY], mpm_py=op_py + tot[PY]))
        return out

    # ----------------------------------------------------- step 8: checks
    def _build_checks(self, r: ConsolidationResult):
        cfg = self.cfg
        C = r.checks

        def chk(name, passed, detail="", blocking=False):
            C.append(dict(name=name, passed=bool(passed), detail=detail, blocking=blocking))

        chk("Holding structure confirmed & locked", cfg.structure_locked,
            f"Signed off by {cfg.signoff.confirmed_by} at {cfg.signoff.timestamp} (hash {cfg.signoff.version_hash})"
            if cfg.structure_locked else "Confirm & lock the holding structure before final export", True)
        for e in cfg.entities:
            dr, cr = e.tb_totals()
            pdr, pcr = e.tb_totals(prior=True)
            chk(f"TB balanced (Dr = Cr) — {e.name}", e.tb_balanced() and (not (pdr or pcr) or e.tb_balanced(True)),
                f"CY Dr {dr:,.2f} / Cr {cr:,.2f}; PY Dr {pdr:,.2f} / Cr {pcr:,.2f} ({e.currency})", True)
        missing = [c for c in {e.currency for e in cfg.entities} if c != cfg.reporting_currency
                   and (cfg.fx(c).closing_cy in (0, 1.0) or cfg.fx(c).average_cy in (0, 1.0))]
        chk("Exchange rates available for all functional currencies", not missing,
            "Missing: " + ", ".join(missing) if missing else "Closing & average CBK rates loaded", True)
        for pid in (CY, PY):
            tot = round(sum(r.consolidated[pid].values()), 2)
            chk(f"Consolidation worksheet balances ({pid})", abs(tot) < 0.05, f"Net {tot:,.2f} KWD", True)
        unbalanced = [j.jv_no for pid in (CY, PY) for j in r.jvs[pid] if not j.balanced]
        chk("All elimination JVs balanced (Dr = Cr)", not unbalanced, ", ".join(unbalanced) or
            f"{len(r.jvs[CY])} CY / {len(r.jvs[PY])} PY journals", True)
        inv = r.bal(CY, "1500")
        chk("Investment in subsidiaries fully eliminated (IFRS 3)", abs(inv) < 0.5, f"Residual {inv:,.2f} KWD")
        parent = cfg.parent
        if parent:
            p1500 = parent.balances().get("1500", 0.0)
            costs = sum(e.investment_cost_kwd for e in cfg.entities if e.is_full and not e.is_parent)
            chk("Parent investment ledger agrees to acquisition costs", abs(p1500 - costs) < 0.5,
                f"Ledger {p1500:,.0f} vs structure {costs:,.0f}")
        unrec = [m for m in r.matches if m.status != "RECONCILED"]
        chk("All intercompany balances reconciled", not unrec,
            f"{len(unrec)} unreconciled pair(s), variance {r.ic_total_variance_kwd:,.3f} KWD" if unrec
            else f"{len(r.matches)} pairs agreed (0.00 KWD variance)")
        susp = sum(abs(l.net) for j in r.jvs[CY] for l in j.lines if l.code == "2999")
        chk("Intercompany suspense cleared", susp < 0.005,
            f"Gross suspense postings {susp:,.3f} KWD (net {r.bal(CY, '2999'):,.3f})")
        ta, tel = r.value("bs", "ta"), r.value("bs", "tel")
        chk("Statement of financial position balances", abs(ta - tel) < 0.05,
            f"Assets {ta:,.0f} = Equity & liabilities {tel:,.0f}", True)
        # IC schedule ties to TB (CY, local currency)
        issues = []
        for e in cfg.entities:
            loc = r.local_adjusted[CY][e.entity_id]
            sched: dict[str, float] = {}
            for l in r.ic_lines[CY][e.entity_id]:
                _, rc, pc, _ = IC_TYPES[l.ic_type]
                code = rc if l.role == "R" else pc
                sched[code] = sched.get(code, 0.0) + l.local_amount
            for code, amt in sched.items():
                tb_amt = abs(loc.get(code, 0.0)) if code != "3250" else None
                if code == "3250":
                    continue  # dividends declared include external shareholders
                if tb_amt is not None and tb_amt + 0.01 < abs(amt):
                    issues.append(f"{e.name} {code}: schedule {amt:,.2f} > TB {tb_amt:,.2f}")
        chk("IC schedules agree to trial balances", not issues, "; ".join(issues) or "All IC schedules supported by TB")
        cf_close = r.value("cf", "close")
        chk("Cash flow closing cash agrees to balance sheet", abs(cf_close - r.bal(CY, "1000")) < 0.05,
            f"{cf_close:,.0f} KWD")
        if r.errors:
            chk("Engine diagnostics", False, " | ".join(r.errors[:5]))

    def _build_kpis(self, r: ConsolidationResult):
        rev = r.value("pl", "rev")
        np_ = r.value("pl", "np")
        op = r.value("pl", "op")
        da = r.bal(CY, "5200")
        te = r.value("bs", "te")
        debt = r.value("bs", "ltb") + r.value("bs", "stb")
        cash = r.value("bs", "cash")
        r.kpis = dict(
            revenue=rev, revenue_py=r.value("pl", "rev", PY),
            operating_profit=op, operating_profit_py=r.value("pl", "op", PY),
            ebitda=op + da, net_profit=np_, net_profit_py=r.value("pl", "np", PY),
            owners_profit=r.value("pl", "own"), nci_profit=r.value("pl", "nci"),
            total_assets=r.value("bs", "ta"), total_equity=te, net_debt=debt - cash,
            gearing=(debt - cash) / te if te else 0.0,
            op_margin=op / rev if rev else 0.0, net_margin=np_ / rev if rev else 0.0,
            ic_variance=r.ic_total_variance_kwd, ic_reconciled=r.ic_reconciled,
            checks_passed=sum(1 for c in r.checks if c["passed"]), checks_total=len(r.checks),
        )


# ----------------------------------------------------------------------------
# IC adjustment helpers (used by engine and UI)
# ----------------------------------------------------------------------------
def adjustment_ic_lines(a: ICAdjustment) -> list[ICLine]:
    """IC schedule lines generated by a posted reconciliation journal: every IC GL account
    touched by the journal moves the matching IC schedule (same counterparty)."""
    out = []
    for code, posted_side in ((a.dr_code, "Dr"), (a.cr_code, "Cr")):
        if code not in IC_ACCOUNT_MAP:
            continue
        t, role, inc_side = IC_ACCOUNT_MAP[code]
        sign = 1.0 if posted_side == inc_side else -1.0
        out.append(ICLine(a.counterparty_id, t, role, a.txn_currency, sign * a.txn_amount,
                          sign * a.amount_local, reference=f"{a.adj_id} {a.reason}"))
    return out


def suggest_adjustment(cfg: GroupConfig, m: ICMatch, target: Optional[str] = None) -> dict:
    """Pre-fill a reconciliation entry for an unreconciled match: by default book the missing side
    in the book that recorded less (the usual cut-off cause); `target` forces the book."""
    t_lbl, r_code, p_code, is_pl = IC_TYPES[m.ic_type]
    if target in (m.receivable_entity, m.payable_entity):
        rec_short = target == m.receivable_entity
    else:
        rec_short = m.variance_txn < 0       # receivable side recorded less
    target = m.receivable_entity if rec_short else m.payable_entity
    counter = m.payable_entity if rec_short else m.receivable_entity
    e = cfg.entity(target)
    rt = "AVERAGE" if is_pl else "CLOSING"
    txn_amt = abs(m.variance_txn)
    # the chosen book recorded MORE than its counterparty -> reverse the excess there
    target_in_excess = abs(m.variance_txn) > 0 and (m.variance_txn > 0) == rec_short
    if e.currency == m.txn_currency:
        local = txn_amt
    else:
        txn_rate = 1.0 if m.txn_currency == cfg.reporting_currency else cfg.fx(m.txn_currency).rate(rt)
        loc_rate = 1.0 if e.currency == cfg.reporting_currency else cfg.fx(e.currency).rate("CLOSING")
        local = txn_amt * txn_rate / loc_rate if loc_rate else txn_amt
    if rec_short:  # receivable / income side short
        dr, cr = (r_code, "4400") if COA[r_code].kind == "A" else ("1150", r_code)
        reason = "Unrecorded Invoice / Fee"
    else:          # payable / expense side short
        if m.ic_type == "TRADE":
            dr, cr, reason = "5050", p_code, "Goods in Transit"
        elif m.ic_type == "SALES":
            dr, cr, reason = p_code, "2050", "Goods in Transit"
        elif COA[p_code].kind == "L":
            dr, cr, reason = "1000", p_code, "Cash in Transit"
        else:
            dr, cr, reason = p_code, "2050", "Unrecorded Invoice / Fee"
    if target_in_excess:
        dr, cr, reason = cr, dr, "Write-off of Immaterial Difference"
    return dict(entity_id=target, counterparty_id=counter, ic_type=m.ic_type, reason=reason,
                dr_code=dr, cr_code=cr, amount_local=round(local, 3), txn_currency=m.txn_currency,
                txn_amount=round(txn_amt, 3),
                narration=f"{reason}: {t_lbl} with {cfg.entity_name(counter)} "
                          f"({m.txn_currency} {txn_amt:,.2f}) recognised at period end.")


def make_adjustment(cfg: GroupConfig, **kw) -> ICAdjustment:
    from models import ICAdjustmentIn
    if ICAdjustmentIn is not None:
        ICAdjustmentIn(**{k: kw[k] for k in ("entity_id", "counterparty_id", "ic_type", "reason", "dr_code",
                                              "cr_code", "amount_local", "txn_currency", "txn_amount")},
                       narration=kw.get("narration", ""))
    return ICAdjustment(adj_id=new_adjustment_id(), posted_by=kw.pop("posted_by", cfg.preparer), **kw)


def validate_structure(cfg: GroupConfig) -> tuple[list[str], list[str]]:
    """Hard errors block the Confirm & Lock sign-off; warnings are shown for review."""
    from models import METHOD_ASSOCIATE, METHOD_FULL_100, METHOD_JV, METHOD_PARENT
    errors, warnings = [], []
    parents = [e for e in cfg.entities if e.is_parent]
    if len(parents) != 1:
        errors.append(f"Exactly one Parent entity is required (found {len(parents)}).")
    ids = {e.entity_id for e in cfg.entities}
    for e in cfg.entities:
        if not e.name.strip():
            errors.append("An entity has no name.")
        if not (0.0 <= e.direct_pct <= 100.0) or not (0.0 <= e.effective_pct <= 100.0):
            errors.append(f"{e.name}: ownership must be between 0.00% and 100.00%.")
        if e.is_parent:
            if e.method != METHOD_PARENT:
                errors.append(f"{e.name}: the Parent must use the Parent treatment.")
            continue
        if e.parent_id and e.parent_id not in ids:
            errors.append(f"{e.name}: holding company not found.")
        p = e.effective_pct
        if e.method == METHOD_FULL_100 and abs(p - 100.0) > 1e-6:
            errors.append(f"{e.name}: wholly-owned treatment requires 100.00% (is {p:.2f}%).")
        if e.method == METHOD_FULL_NCI and not (50.0 < p < 100.0):
            errors.append(f"{e.name}: >50% to <100% subsidiary treatment requires an interest in that range (is {p:.2f}%).")
        if e.method == METHOD_JV and abs(p - 50.0) > 1e-6:
            warnings.append(f"{e.name}: joint venture at {p:.2f}% — confirm joint control under IFRS 11.7.")
        if e.method == METHOD_ASSOCIATE and not (20.0 <= p < 50.0):
            warnings.append(f"{e.name}: associate at {p:.2f}% — confirm significant influence under IAS 28.5–6.")
        if e.historical_rate <= 0:
            errors.append(f"{e.name}: historical (acquisition) rate must be positive.")
        if e.investment_cost_kwd <= 0:
            warnings.append(f"{e.name}: cost of investment is nil — goodwill and equity pick-up will be unreliable.")
        if not e.tb:
            warnings.append(f"{e.name}: no trial balance uploaded yet.")
        elif not e.tb_balanced():
            warnings.append(f"{e.name}: trial balance does not balance (Dr ≠ Cr).")
    return errors, warnings


def run_consolidation(cfg: GroupConfig) -> ConsolidationResult:
    return ConsolidationEngine(cfg).run()
'''

##############################################################################################################
# MODULE: demo_data.py
##############################################################################################################
_MODULES['demo_data'] = r'''"""
demo_data.py — Built-in demonstration presets.

Group: Al-Kuwait Holding K.S.C.P. (Kuwait, KWD) — reporting date 31 Dec 2026
  * Gulf Trading LLC            UAE           AED  100%  Full consolidation (IFRS 10)
  * Cape Industrial (Pty) Ltd   South Africa  ZAR   70%  Full consolidation, 30% NCI
  * Thames Logistics JV Ltd     United Kingdom GBP  50%  Joint venture, equity method (IFRS 11 / IAS 28)

"Balanced" preset: every intercompany pair agrees to the fils.
"IC cut-off mismatch" preset: Gulf Trading has not yet booked a KWD 12,000 shipment
that the Parent invoiced on 30 Dec 2026 (goods in transit) — both the trade
balance and the sales/purchases pair show a KWD 12,000 variance until a
reconciliation entry is passed.

Trial balances carry current-year and comparative (31 Dec 2025) columns. Opening
retained earnings are derived so that every TB balances (Dr = Cr) in local currency.
"""
from __future__ import annotations

from models import (Entity, FXRate, GroupConfig, HoldingSignoff, ICLine, METHOD_FULL_100,
                    METHOD_FULL_NCI, METHOD_JV, METHOD_PARENT, STANDARD_IAS1, TBLine,
                    account_name, default_mpms)

# KWD per unit
DEMO_RATES = {
    "AED": dict(closing_cy=0.08424, average_cy=0.08360, closing_py=0.08315, average_py=0.08350,
                fils_cy=84.240, fils_py=83.150, cbk_date_cy="2026-12-31", cbk_date_py="2025-12-31"),
    "ZAR": dict(closing_cy=0.01690, average_cy=0.01710, closing_py=0.01680, average_py=0.01700,
                fils_cy=16.900, fils_py=16.800, cbk_date_cy="2026-12-31", cbk_date_py="2025-12-31"),
    "GBP": dict(closing_cy=0.40316, average_cy=0.40000, closing_py=0.41200, average_py=0.39500,
                fils_cy=403.160, fils_py=412.000, cbk_date_cy="2026-12-31", cbk_date_py="2025-12-31"),
}

P, UAE, ZA, UK = "EPARENT01", "EUAE00002", "EZAR00003", "EGBPJV004"


PL = {"4000", "4050", "4100", "4150", "4200", "4300", "4400", "4500", "4900", "5000", "5050", "5100",
      "5200", "5300", "5400", "5450", "5460", "5500", "5600", "5700", "5800"}


def _kuwait_appropriations(profit: float, sc: float, sr_open: float) -> float:
    """Statutory reserve transfer + KFAS + NLST + Zakat (same rules as the engine)."""
    base = max(0.0, profit)
    sr = min(0.10 * base, max(0.0, 0.5 * sc - sr_open))
    return round(sr + 0.01 * (base - sr) + 0.025 * base + 0.01 * base, 2), round(sr, 2)


def _tb(balances: dict[str, tuple[float, float]], kuwait_parent: bool = False) -> list[TBLine]:
    """balances: code -> (CY signed, PY signed), Dr positive.

    PY opening retained earnings (3200) is plugged so the comparative TB balances; CY opening
    retained earnings is rolled forward from the PY closing position (PY RE + PY profit − PY
    dividends − Kuwait appropriations) and CY cash (1000) is the balancing figure, so the two
    years articulate and the cash flow statement is meaningful.
    """
    b = dict(balances)
    py_rest = sum(v[1] for k, v in b.items() if k != "3200")
    py_re = round(-py_rest, 2)
    py_profit = -sum(v[1] for k, v in b.items() if k in PL)
    py_div = b.get("3250", (0, 0))[1]
    cy_re = py_re - py_profit + py_div        # credit-natured (negative) balances
    if kuwait_parent:
        approp, sr = _kuwait_appropriations(py_profit, -b["3000"][1], -b["3100"][1])
        cy_re += approp - sr                  # levies paid out of RE; SR moved to 3100
        b["3100"] = (round(b["3100"][1] - sr, 2), b["3100"][1])
    b["3200"] = (round(cy_re, 2), py_re)
    cy_rest = sum(v[0] for k, v in b.items() if k != "1000")
    b["1000"] = (round(-cy_rest, 2), b["1000"][1])
    lines = []
    for code in sorted(b):
        c, p = b[code]
        lines.append(TBLine(code, account_name(code),
                            debit=round(max(c, 0.0), 2), credit=round(max(-c, 0.0), 2),
                            prior_debit=round(max(p, 0.0), 2), prior_credit=round(max(-p, 0.0), 2)))
    return lines


def build_demo(mismatch: bool = False) -> GroupConfig:
    r = DEMO_RATES
    git_kwd = 12000.0 if mismatch else 0.0                     # goods in transit (KWD)
    git_aed_bs = round(git_kwd / r["AED"]["closing_cy"], 2)     # payable side, closing
    git_aed_pl = git_aed_bs                                      # booked at same AED amount

    uae_pay_cy = round(45000 / r["AED"]["closing_cy"], 2)       # 534,188.03
    uae_pay_py = round(38000 / r["AED"]["closing_py"], 2)
    uae_pur_cy = round(360000 / r["AED"]["average_cy"], 2)      # 4,306,220.10
    uae_pur_py = round(300000 / r["AED"]["average_py"], 2)
    za_fee_cy = round(30000 / r["ZAR"]["average_cy"], 2)
    za_fee_py = round(25000 / r["ZAR"]["average_py"], 2)
    za_loan_cy = round(200000 / r["ZAR"]["closing_cy"], 2)
    za_loan_py = round(200000 / r["ZAR"]["closing_py"], 2)
    p_div_za_cy = round(7_000_000 * r["ZAR"]["average_cy"], 2)  # 119,700
    p_div_za_py = round(3_500_000 * r["ZAR"]["average_py"], 2)  # 59,500
    p_div_uk_cy = round(100_000 * r["GBP"]["average_cy"], 2)    # 40,000
    p_div_uk_py = round(40_000 * r["GBP"]["average_py"], 2)     # 15,800
    p_roy_cy = round(15_000 * r["GBP"]["average_cy"], 2)        # 6,000
    p_roy_py = round(12_000 * r["GBP"]["average_py"], 2)        # 4,740

    parent = Entity(
        P, "Al-Kuwait Holding K.S.C.P.", "Kuwait", "KWD", 100.0, 100.0, METHOD_PARENT, None, True,
        historical_rate=1.0,
        tb=_tb({
            "1000": (820000, 610000), "1100": (1150000, 1020000), "1150": (45000, 38000),
            "1200": (940000, 870000), "1300": (3200000, 3050000), "1400": (150000, 170000),
            "1500": (2400000, 2400000), "1550": (400000, 400000), "1600": (200000, 200000),
            "2000": (-880000, -790000), "2100": (-600000, -500000), "2200": (-1500000, -1700000),
            "3000": (-4000000, -4000000), "3100": (-886704, -820000), "3250": (500000, 400000),
            "4000": (-6800000, -6100000), "4050": (-360000, -300000), "4100": (-30000, -25000),
            "4150": (-p_roy_cy, -p_roy_py), "4200": (-(p_div_za_cy + p_div_uk_cy), -(p_div_za_py + p_div_uk_py)),
            "4300": (-18000, -15000), "5000": (4450000, 4000000), "5100": (820000, 760000),
            "5200": (290000, 270000), "5300": (410000, 380000), "5400": (330000, 310000),
            "5500": (120000, 125000), "5800": (22000, 8000),
        }, kuwait_parent=True),
        ic_lines=[
            ICLine(UAE, "TRADE", "R", "KWD", 45000, 45000, 38000, 38000, "INV-2026-1187"),
            ICLine(UAE, "SALES", "R", "KWD", 360000, 360000, 300000, 300000, "Sales ledger"),
            ICLine(ZA, "MGMT_FEE", "R", "KWD", 30000, 30000, 25000, 25000, "MSA 2024"),
            ICLine(ZA, "LOAN", "R", "KWD", 200000, 200000, 200000, 200000, "Loan agreement 2023"),
            ICLine(ZA, "DIVIDEND", "R", "ZAR", 7_000_000, p_div_za_cy, 3_500_000, p_div_za_py, "Final dividend"),
            ICLine(UK, "ROYALTY", "R", "GBP", 15000, p_roy_cy, 12000, p_roy_py, "Brand licence"),
            ICLine(UK, "DIVIDEND", "R", "GBP", 100000, p_div_uk_cy, 40000, p_div_uk_py, "JV distribution"),
        ],
        tb_source="Built-in demo", ic_source="Built-in demo",
    )

    uae = Entity(
        UAE, "Gulf Trading LLC", "United Arab Emirates", "AED", 100.0, 100.0, METHOD_FULL_100, P, False,
        historical_rate=0.08200, investment_cost_kwd=1_500_000,
        acq_share_capital_local=10_000_000, acq_reserves_local=4_000_000,
        tb=_tb({
            "1000": (2100000, 1800000), "1100": (5200000, 4700000), "1200": (3800000, 3500000),
            "1300": (9500000, 9800000), "2000": (-2900000, -2600000),
            "2050": (-(uae_pay_cy - git_aed_bs), -uae_pay_py),
            "2100": (-1000000, -1200000), "2300": (-310000, -280000), "3000": (-10000000, -10000000),
            "4000": (-24000000, -21500000), "5000": (12500000, 11500000),
            "5050": (uae_pur_cy - git_aed_pl, uae_pur_py),
            "5100": (2400000, 2250000), "5200": (800000, 780000), "5300": (900000, 850000),
            "5400": (600000, 560000), "5500": (90000, 100000), "5600": (310000, 280000),
        }),
        ic_lines=[
            ICLine(P, "TRADE", "P", "KWD", 45000 - git_kwd, uae_pay_cy - git_aed_bs, 38000, uae_pay_py, "AP ledger"),
            ICLine(P, "SALES", "P", "KWD", 360000 - git_kwd, uae_pur_cy - git_aed_pl, 300000, uae_pur_py, "Purchases ledger"),
        ],
        tb_source="Built-in demo", ic_source="Built-in demo",
    )

    za = Entity(
        ZA, "Cape Industrial (Pty) Ltd", "South Africa", "ZAR", 70.0, 70.0, METHOD_FULL_NCI, P, False,
        historical_rate=0.02000, investment_cost_kwd=900_000,
        acq_share_capital_local=40_000_000, acq_reserves_local=20_000_000,
        tb=_tb({
            "1000": (18000000, 15000000), "1100": (32000000, 29000000), "1200": (25000000, 23000000),
            "1300": (75000000, 72000000), "1400": (5000000, 6000000), "2000": (-21000000, -19500000),
            "2200": (-30000000, -33000000), "2250": (-za_loan_cy, -za_loan_py), "2300": (-4200000, -3800000),
            "3000": (-40000000, -40000000), "3250": (10000000, 5000000), "4000": (-160000000, -150000000),
            "5000": (98000000, 93000000), "5100": (22000000, 21000000), "5200": (7500000, 7200000),
            "5300": (6000000, 5800000), "5400": (4500000, 4300000), "5450": (za_fee_cy, za_fee_py),
            "5500": (3600000, 3900000), "5600": (4200000, 3800000), "5800": (300000, 150000),
        }),
        ic_lines=[
            ICLine(P, "MGMT_FEE", "P", "KWD", 30000, za_fee_cy, 25000, za_fee_py, "MSA 2024"),
            ICLine(P, "LOAN", "P", "KWD", 200000, za_loan_cy, 200000, za_loan_py, "Loan agreement 2023"),
            ICLine(P, "DIVIDEND", "P", "ZAR", 7_000_000, 7_000_000, 3_500_000, 3_500_000, "Final dividend 70%"),
        ],
        tb_source="Built-in demo", ic_source="Built-in demo",
    )

    uk = Entity(
        UK, "Thames Logistics JV Ltd", "United Kingdom", "GBP", 50.0, 50.0, METHOD_JV, P, False,
        historical_rate=0.38000, investment_cost_kwd=400_000,
        acq_share_capital_local=1_000_000, acq_reserves_local=500_000,
        tb=_tb({
            "1000": (600000, 500000), "1100": (1400000, 1300000), "1300": (2600000, 2500000),
            "2000": (-900000, -850000), "2200": (-1000000, -1100000), "2300": (-120000, -100000),
            "3000": (-1000000, -1000000), "3250": (200000, 80000), "4000": (-6500000, -6000000),
            "5000": (3900000, 3650000), "5100": (1200000, 1150000), "5200": (280000, 270000),
            "5400": (300000, 290000), "5460": (15000, 12000), "5500": (60000, 65000), "5600": (185000, 160000),
        }),
        ic_lines=[
            ICLine(P, "ROYALTY", "P", "GBP", 15000, 15000, 12000, 12000, "Brand licence"),
            ICLine(P, "DIVIDEND", "P", "GBP", 100000, 100000, 40000, 40000, "JV distribution 50%"),
        ],
        tb_source="Built-in demo", ic_source="Built-in demo",
    )

    cfg = GroupConfig(
        group_name="Al-Kuwait Holding Group",
        parent_name=parent.name,
        financial_year=2026, period="FY", standard=STANDARD_IAS1,
        entities=[parent, uae, za, uk],
        fx_rates={k: FXRate(k, source="DEMO", **v) for k, v in DEMO_RATES.items()},
        mpms=default_mpms(),
        signoff=HoldingSignoff(),
        demo_label="Demo with IC Cut-Off Mismatch" if mismatch else "Balanced Demo",
    )
    return cfg
'''

##############################################################################################################
# MODULE: importers.py
##############################################################################################################
_MODULES['importers'] = r'''"""
importers.py — Trial balance and intercompany statement uploads (.xlsx / .xls / .csv).

Trial balance columns (header names are matched case-insensitively, common synonyms accepted):
  Account Code | Account Name | Debit | Credit | Prior Debit | Prior Credit
  (alternatively a single signed "Balance" / "Prior Balance" column, debit positive)

Intercompany statement columns:
  Counterparty (entity name or ID) | IC Type (TRADE, LOAN, SALES, MGMT_FEE, ROYALTY, DIVIDEND) |
  Role (R = receivable / income, P = payable / expense) | Txn Currency | Txn Amount | Local Amount |
  Prior Txn Amount | Prior Local Amount | Reference

Account codes must exist in the group chart of accounts (models.COA).
"""
from __future__ import annotations

import re
from pathlib import Path

from models import COA, IC_TYPES, Entity, GroupConfig, ICLine, ICRowIn, TBLine, TBRowIn, account_name

TB_SYNONYMS = {
    "code": ["account code", "code", "gl code", "gl account", "account no", "account number", "acct", "account"],
    "name": ["account name", "name", "description", "account description"],
    "debit": ["debit", "dr", "debit cy", "current debit"],
    "credit": ["credit", "cr", "credit cy", "current credit"],
    "prior_debit": ["prior debit", "debit py", "comparative debit", "prior dr", "py debit"],
    "prior_credit": ["prior credit", "credit py", "comparative credit", "prior cr", "py credit"],
    "balance": ["balance", "closing balance", "net balance", "balance cy"],
    "prior_balance": ["prior balance", "balance py", "comparative balance", "opening balance"],
}
IC_SYNONYMS = {
    "counterparty_id": ["counterparty", "counterparty id", "counterparty entity", "intercompany partner", "partner"],
    "ic_type": ["ic type", "type", "transaction type"],
    "role": ["role", "side", "direction"],
    "txn_currency": ["txn currency", "transaction currency", "currency"],
    "txn_amount": ["txn amount", "transaction amount", "amount"],
    "local_amount": ["local amount", "amount local", "functional amount"],
    "prior_txn_amount": ["prior txn amount", "prior transaction amount", "prior amount"],
    "prior_local_amount": ["prior local amount", "prior amount local"],
    "reference": ["reference", "ref", "document", "narration"],
}


class ImportErrorList(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("\n".join(errors[:25]))
        self.errors = errors


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", str(s).strip().lower()).strip()


def _read(path: str):
    import pandas as pd
    p = Path(path)
    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
    else:
        df = pd.read_excel(p, dtype=str).fillna("")
    df.columns = [_norm(c) for c in df.columns]
    return df


def _map_columns(df, synonyms: dict[str, list[str]]) -> dict[str, str]:
    cols = list(df.columns)
    out = {}
    for field, names in synonyms.items():
        for n in names:
            if n in cols:
                out[field] = n
                break
    return out


def parse_trial_balance(path: str) -> list[TBLine]:
    df = _read(path)
    m = _map_columns(df, TB_SYNONYMS)
    if "code" not in m:
        raise ImportErrorList(["No 'Account Code' column found."])
    signed = "debit" not in m and "balance" in m
    if not signed and ("debit" not in m or "credit" not in m):
        raise ImportErrorList(["Provide Debit and Credit columns, or a signed Balance column."])
    lines: dict[str, TBLine] = {}
    errors = []

    def num(v):
        s = str(v).replace(",", "").strip()
        if s.startswith("(") and s.endswith(")"):
            s = "-" + s[1:-1]
        return float(s) if s not in ("", "-", "nan") else 0.0

    for i, row in df.iterrows():
        raw_code = str(row[m["code"]]).strip()
        if not raw_code:
            continue
        try:
            if signed:
                b = num(row[m["balance"]])
                pb = num(row[m["prior_balance"]]) if "prior_balance" in m else 0.0
                rec = dict(code=raw_code, name=row.get(m.get("name", ""), ""),
                           debit=max(b, 0), credit=max(-b, 0), prior_debit=max(pb, 0), prior_credit=max(-pb, 0))
            else:
                rec = dict(code=raw_code, name=row.get(m.get("name", ""), ""),
                           debit=num(row[m["debit"]]), credit=num(row[m["credit"]]),
                           prior_debit=num(row[m["prior_debit"]]) if "prior_debit" in m else 0.0,
                           prior_credit=num(row[m["prior_credit"]]) if "prior_credit" in m else 0.0)
            v = TBRowIn(**rec) if TBRowIn else None
            code = v.code if v else raw_code
            if code not in COA:
                errors.append(f"Row {i + 2}: account {code} is not in the group chart of accounts.")
                continue
            l = lines.setdefault(code, TBLine(code, account_name(code)))
            l.debit += v.debit if v else rec["debit"]
            l.credit += v.credit if v else rec["credit"]
            l.prior_debit += v.prior_debit if v else rec["prior_debit"]
            l.prior_credit += v.prior_credit if v else rec["prior_credit"]
        except Exception as exc:
            errors.append(f"Row {i + 2}: {exc}")
    if errors:
        raise ImportErrorList(errors)
    if not lines:
        raise ImportErrorList(["The file contains no trial balance rows."])
    for l in lines.values():  # net each account to a single side
        net, pnet = l.debit - l.credit, l.prior_debit - l.prior_credit
        l.debit, l.credit = round(max(net, 0), 3), round(max(-net, 0), 3)
        l.prior_debit, l.prior_credit = round(max(pnet, 0), 3), round(max(-pnet, 0), 3)
    return sorted(lines.values(), key=lambda x: x.code)


def parse_ic_statement(path: str, cfg: GroupConfig, owner: Entity) -> list[ICLine]:
    df = _read(path)
    m = _map_columns(df, IC_SYNONYMS)
    missing = [f for f in ("counterparty_id", "ic_type", "role", "txn_amount") if f not in m]
    if missing:
        raise ImportErrorList([f"Missing column(s): {', '.join(missing)}"])
    by_name = {e.name.strip().lower(): e.entity_id for e in cfg.entities}
    ids = {e.entity_id for e in cfg.entities}
    out, errors = [], []
    for i, row in df.iterrows():
        cp_raw = str(row[m["counterparty_id"]]).strip()
        if not cp_raw or cp_raw.startswith(("#", "<")):  # blank, comment or template placeholder rows
            continue
        cp = cp_raw if cp_raw in ids else by_name.get(cp_raw.lower())
        if not cp:
            errors.append(f"Row {i + 2}: counterparty '{cp_raw}' is not an entity in the group.")
            continue
        if cp == owner.entity_id:
            errors.append(f"Row {i + 2}: an entity cannot be its own counterparty.")
            continue
        rec = {f: row[c] for f, c in m.items()}
        rec["counterparty_id"] = cp
        rec.setdefault("txn_currency", owner.currency)
        rec["txn_currency"] = str(rec["txn_currency"]).strip().upper() or owner.currency
        if not str(rec.get("local_amount", "")).strip():
            rec["local_amount"] = rec["txn_amount"] if rec["txn_currency"] == owner.currency else 0
        try:
            v = ICRowIn(**rec)
            out.append(ICLine(v.counterparty_id, v.ic_type, v.role, v.txn_currency, v.txn_amount, v.local_amount,
                              v.prior_txn_amount, v.prior_local_amount, v.reference))
        except Exception as exc:
            errors.append(f"Row {i + 2}: {exc}")
    if errors:
        raise ImportErrorList(errors)
    return out


def write_templates(folder: str) -> list[str]:
    import csv
    p = Path(folder)
    p.mkdir(parents=True, exist_ok=True)
    tb = p / "Trial_Balance_Template.csv"
    with tb.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Account Code", "Account Name", "Debit", "Credit", "Prior Debit", "Prior Credit"])
        for code, a in COA.items():
            if code in ("1450", "2999", "3300", "3400", "3500", "4500"):
                continue  # consolidation-only accounts
            w.writerow([code, a.name, "", "", "", ""])
    ic = p / "Intercompany_Statement_Template.csv"
    with ic.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Counterparty", "IC Type", "Role", "Txn Currency", "Txn Amount", "Local Amount",
                    "Prior Txn Amount", "Prior Local Amount", "Reference"])
        w.writerow(["<entity name>", "TRADE", "R", "KWD", "0", "0", "0", "0", "Invoice ref"])
        for t, (lbl, rc, pc, _) in IC_TYPES.items():
            w.writerow([f"# {t}: {lbl} — R books {rc}, P books {pc}"])
    return [str(tb), str(ic)]
'''

##############################################################################################################
# MODULE: export_excel.py
##############################################################################################################
_MODULES['export_excel'] = r'''"""
export_excel.py — Dynamic, formula-driven consolidation workbook (openpyxl).

Every number that can be derived inside Excel is a live formula:
  2_Group_Structure_&_CBK_FX : closing rate = CBK fils / 1000, NCI % = 1 − effective %
  3_Translated_TBs_KWD       : adjusted local = TB + IC adjustment; rate = VLOOKUP into the FX /
                               entity tables by IAS 21 rate type; KWD = local × rate; FCTR plug =
                               −SUMIF(entity)
  4_IC_Recon_&_Adjustments   : variance = receivable − payable; status = IF(ABS(variance) < 0.005, …)
  5_Elimination_JVs          : net = Dr − Cr; JV totals and balance flags
  6_Consolidation_Worksheet  : entity columns = SUMIFS(translated TBs); eliminations = SUMIFS(JVs);
                               consolidated = aggregate + eliminations
  7_Consolidated_FS          : every line = SUMPRODUCT(SUMIF(worksheet codes …)); subtotals = SUM
  8_Notes_&_Schedules        : goodwill, NCI, equity method, Kuwait levies (formula chain), MPMs
  1_Executive_Checks         : PASS / FAIL formulas over the sheets above
"""
from __future__ import annotations

from datetime import datetime

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as CL

from consolidation_engine import CY, PY, ConsolidationResult, StatementLine
from models import COA, IC_TYPES, METHOD_LABELS, STANDARD_IFRS18, STANDARD_LABELS, BUSINESS_ACTIVITY_LABELS

FOREST, PINE, BRASS, CHAMPAGNE, ALABASTER, HAIRLINE, CHARCOAL = (
    "1B3B36", "2C5951", "B5943B", "F5F0E1", "F8F9F8", "DCE3E0", "1E2423")
NUM = '#,##0;(#,##0);"–"'
NUM3 = '#,##0.000;(#,##0.000);"–"'
RATE = '0.000000'
PCT = '0.00%'
FONT = "Segoe UI"

F_TITLE = Font(name=FONT, size=16, bold=True, color="FFFFFF")
F_SUB = Font(name=FONT, size=10, color=CHAMPAGNE)
F_HDR = Font(name=FONT, size=10, bold=True, color="FFFFFF")
F_BOLD = Font(name=FONT, size=10, bold=True, color=CHARCOAL)
F_BODY = Font(name=FONT, size=10, color=CHARCOAL)
F_SECTION = Font(name=FONT, size=12, bold=True, color=FOREST)
FILL_FOREST = PatternFill("solid", fgColor=FOREST)
FILL_PINE = PatternFill("solid", fgColor=PINE)
FILL_BRASS = PatternFill("solid", fgColor=BRASS)
FILL_CHAMP = PatternFill("solid", fgColor=CHAMPAGNE)
FILL_ALAB = PatternFill("solid", fgColor=ALABASTER)
THIN = Side(style="thin", color=HAIRLINE)
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
TOP_BRASS = Border(top=Side(style="thin", color=BRASS), bottom=Side(style="double", color=BRASS))
TOP_LINE = Border(top=Side(style="thin", color=PINE))

S1, S2, S3, S4, S5, S6, S7, S8 = ("1_Executive_Checks", "2_Group_Structure_&_CBK_FX", "3_Translated_TBs_KWD",
                                  "4_IC_Recon_&_Adjustments", "5_Elimination_JVs", "6_Consolidation_Worksheet",
                                  "7_Consolidated_FS", "8_Notes_&_Schedules")


def q(sheet: str) -> str:
    return f"'{sheet}'"


def banner(ws, title: str, subtitle: str, width: int = 12):
    ws.sheet_view.showGridLines = False
    for c in range(1, width + 1):
        ws.cell(1, c).fill = FILL_FOREST
        ws.cell(2, c).fill = FILL_FOREST
        ws.cell(3, c).fill = FILL_BRASS
    ws.row_dimensions[1].height = 30
    ws.row_dimensions[3].height = 4
    ws.cell(1, 1, title).font = F_TITLE
    ws.cell(2, 1, subtitle).font = F_SUB


def header_row(ws, row: int, headers: list[str], col: int = 1, fill=FILL_PINE):
    for i, h in enumerate(headers):
        c = ws.cell(row, col + i, h)
        c.font = F_HDR
        c.fill = fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BOX
    ws.row_dimensions[row].height = 30


def put(ws, row, col, value, fmt=None, bold=False, fill=None, align=None, border=BOX):
    c = ws.cell(row, col, value)
    c.font = F_BOLD if bold else F_BODY
    if fmt:
        c.number_format = fmt
        c.alignment = Alignment(horizontal="right")
    if align:
        c.alignment = Alignment(horizontal=align, wrap_text=align == "left")
    if fill:
        c.fill = fill
    if border:
        c.border = border
    return c


def widths(ws, spec: dict[int, float]):
    for col, w in spec.items():
        ws.column_dimensions[CL(col)].width = w


class ExcelExporter:
    def __init__(self, r: ConsolidationResult):
        self.r = r
        self.cfg = r.cfg
        self.wb = Workbook()
        self.refs: dict[str, str] = {}   # named cells for cross-sheet formulas

    # ------------------------------------------------------------------
    def export(self, path: str) -> str:
        wb = self.wb
        wb.remove(wb.active)
        for name in (S1, S2, S3, S4, S5, S6, S7, S8):
            wb.create_sheet(name)
        self._s2_structure_fx()
        self._s3_translated()
        self._s4_ic()
        self._s5_jvs()
        self._s6_worksheet()
        self._s7_fs()
        self._s8_notes()
        self._s1_checks()
        wb.active = 0
        wb.calculation.fullCalcOnLoad = True
        wb.save(path)
        return path

    # ------------------------------------------------------------------ 2
    def _s2_structure_fx(self):
        cfg, r = self.cfg, self.r
        ws = self.wb[S2]
        banner(ws, "Group Structure & CBK Exchange Rates",
               f"{cfg.group_name} — reporting date {cfg.reporting_date:%d %B %Y} — comparative {cfg.comparative_date:%d %B %Y}", 14)
        put(ws, 5, 1, "GROUP HOLDING STRUCTURE", bold=True, border=None).font = F_SECTION
        hdr = ["Entity ID", "Entity", "Jurisdiction", "Currency", "Direct %", "Effective %", "NCI %",
               "IFRS treatment", "Historical rate", "Cost of investment (KWD)", "Share capital at acq. (local)",
               "Pre-acq. reserves (local)", "Net assets at acq. (KWD)", "Full consolidation?"]
        header_row(ws, 6, hdr)
        row = 7
        self.ent_first = row
        for e in cfg.entities:
            put(ws, row, 1, e.entity_id)
            put(ws, row, 2, e.name, align="left")
            put(ws, row, 3, e.jurisdiction)
            put(ws, row, 4, e.currency)
            put(ws, row, 5, e.direct_pct / 100, PCT)
            put(ws, row, 6, e.effective_pct / 100, PCT)
            put(ws, row, 7, f'=IF(N{row}="Yes",IF(F{row}>=1,0,1-F{row}),0)', PCT)
            put(ws, row, 8, METHOD_LABELS.get(e.method, e.method), align="left")
            put(ws, row, 9, e.historical_rate, RATE)
            put(ws, row, 10, e.investment_cost_kwd, NUM)
            put(ws, row, 11, e.acq_share_capital_local, NUM)
            put(ws, row, 12, e.acq_reserves_local, NUM)
            put(ws, row, 13, f"=(K{row}+L{row})*I{row}", NUM)
            put(ws, row, 14, "Yes" if e.is_full else "No (equity method)")
            row += 1
        self.ent_last = row - 1
        self.ent_range = f"{q(S2)}!$A${self.ent_first}:$N${self.ent_last}"

        row += 1
        so = cfg.signoff
        put(ws, row, 1, "HOLDING STRUCTURE SIGN-OFF", bold=True, border=None).font = F_SECTION
        row += 1
        for k, v in [("Status", "CONFIRMED & LOCKED" if cfg.structure_locked else "NOT CONFIRMED"),
                     ("Confirmed by", so.confirmed_by or "—"), ("Role", so.role or "—"),
                     ("Timestamp", so.timestamp or "—"), ("Structure version hash", so.version_hash or "—"),
                     ("Current structure hash", cfg.structure_hash()), ("Comment", so.comment or "—")]:
            put(ws, row, 1, k, bold=True, fill=FILL_CHAMP)
            ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=5)
            put(ws, row, 2, v, align="left")
            row += 1
        self.refs["locked"] = f"{q(S2)}!$B${row - 7}"

        row += 1
        put(ws, row, 1, "CENTRAL BANK OF KUWAIT EXCHANGE RATES (KWD per unit; CBK quotes fils per unit ÷ 1,000)",
            bold=True, border=None).font = F_SECTION
        row += 1
        header_row(ws, row, ["Currency", "CBK fils (CY)", "Closing rate CY", "Average rate CY", "CBK fils (PY)",
                             "Closing rate PY", "Average rate PY", "CBK rate date CY", "CBK rate date PY",
                             "Source", "Manual override?"])
        row += 1
        self.fx_first = row
        put(ws, row, 1, cfg.reporting_currency)
        for col, v in ((2, 1000), (3, 1), (4, 1), (5, 1000), (6, 1), (7, 1)):
            put(ws, row, col, v, RATE if col not in (2, 5) else NUM3)
        put(ws, row, 10, "Base currency")
        row += 1
        for fx in r.notes["fx"]:
            put(ws, row, 1, fx["currency"])
            put(ws, row, 2, fx["fils_cy"], NUM3)
            closing_cy_formula = not fx["overridden"] and abs(fx["fils_cy"] / 1000 - fx["closing_cy"]) < 1e-7
            closing_py_formula = not fx["overridden"] and abs(fx["fils_py"] / 1000 - fx["closing_py"]) < 1e-7
            put(ws, row, 3, f"=B{row}/1000" if closing_cy_formula else fx["closing_cy"], RATE)
            put(ws, row, 4, fx["average_cy"], RATE)
            put(ws, row, 5, fx["fils_py"], NUM3)
            put(ws, row, 6, f"=E{row}/1000" if closing_py_formula else fx["closing_py"], RATE)
            put(ws, row, 7, fx["average_py"], RATE)
            put(ws, row, 8, fx["cbk_date_cy"] or "—")
            put(ws, row, 9, fx["cbk_date_py"] or "—")
            put(ws, row, 10, fx["source"])
            put(ws, row, 11, "Yes" if fx["overridden"] else "No")
            row += 1
        self.fx_last = row - 1
        self.fx_range = f"{q(S2)}!$A${self.fx_first}:$G${self.fx_last}"
        widths(ws, {1: 13, 2: 32, 3: 20, 4: 11, 5: 12, 6: 12, 7: 12, 8: 44, 9: 14, 10: 16, 11: 16, 12: 16, 13: 16, 14: 14})
        ws.freeze_panes = "A7"

    # ------------------------------------------------------------------ 3
    def _rate_formula(self, row: int, period: str) -> str:
        # columns: A id, C currency, F rate type
        cc, ca = (3, 4) if period == CY else (6, 7)
        return (f'=IF(F{row}="HIST",VLOOKUP(A{row},{self.ent_range},9,FALSE),'
                f'IF(C{row}="{self.cfg.reporting_currency}",1,'
                f'VLOOKUP(C{row},{self.fx_range},IF(F{row}="AVERAGE",{ca},{cc}),FALSE)))')

    def _s3_translated(self):
        cfg = self.cfg
        ws = self.wb[S3]
        banner(ws, "Translated Trial Balances (IAS 21) — KWD",
               "Assets & liabilities @ closing • income & expenses @ average • share capital & reserves @ historical • "
               "difference to FCTR", 15)
        hdr = ["Entity ID", "Entity", "Currency", "Code", "Account", "Rate type", "Local CY (TB)",
               "IC adjustments CY", "Local CY (adjusted)", "Rate CY", "KWD CY", "Local PY", "Rate PY", "KWD PY",
               "Consolidation"]
        header_row(ws, 5, hdr)
        row = 6
        first = row
        adj_by: dict[tuple, float] = {}
        for a in cfg.ic_adjustments:
            adj_by[(a.entity_id, a.dr_code)] = adj_by.get((a.entity_id, a.dr_code), 0.0) + a.amount_local
            adj_by[(a.entity_id, a.cr_code)] = adj_by.get((a.entity_id, a.cr_code), 0.0) - a.amount_local
        for e in cfg.entities:
            cy = e.balances()
            py = e.balances(prior=True)
            codes = sorted(set(cy) | set(py) | {c for (eid, c) in adj_by if eid == e.entity_id})
            for code in codes:
                acct = COA.get(code)
                put(ws, row, 1, e.entity_id)
                put(ws, row, 2, e.name, align="left")
                put(ws, row, 3, e.currency)
                put(ws, row, 4, code)
                put(ws, row, 5, acct.name if acct else code, align="left")
                put(ws, row, 6, acct.rate_type if acct else "CLOSING")
                put(ws, row, 7, round(cy.get(code, 0.0), 3), NUM)
                put(ws, row, 8, round(adj_by.get((e.entity_id, code), 0.0), 3), NUM)
                put(ws, row, 9, f"=G{row}+H{row}", NUM)
                put(ws, row, 10, self._rate_formula(row, CY), RATE)
                put(ws, row, 11, f"=I{row}*J{row}", NUM)
                put(ws, row, 12, round(py.get(code, 0.0), 3), NUM)
                put(ws, row, 13, self._rate_formula(row, PY), RATE)
                put(ws, row, 14, f"=L{row}*M{row}", NUM)
                put(ws, row, 15, "Full" if e.is_full else "Equity method")
                row += 1
        last = row - 1
        row += 1
        put(ws, row, 1, "IAS 21.39(c) translation differences → Foreign currency translation reserve",
            bold=True, border=None).font = F_SECTION
        row += 1
        for e in cfg.entities:
            put(ws, row, 1, e.entity_id)
            put(ws, row, 2, e.name, align="left")
            put(ws, row, 3, e.currency)
            put(ws, row, 4, "3300")
            put(ws, row, 5, "Translation difference to FCTR", align="left")
            put(ws, row, 6, "PLUG")
            put(ws, row, 11, f"=-SUMIF($A${first}:$A${last},A{row},$K${first}:$K${last})", NUM, fill=FILL_CHAMP)
            put(ws, row, 14, f"=-SUMIF($A${first}:$A${last},A{row},$N${first}:$N${last})", NUM, fill=FILL_CHAMP)
            put(ws, row, 15, "Full" if e.is_full else "Equity method")
            row += 1
        self.tb_last = row - 1
        self.tb_first = first
        row += 1
        put(ws, row, 10, "Check Σ KWD", bold=True)
        put(ws, row, 11, f"=ROUND(SUM(K{first}:K{self.tb_last}),2)", NUM, bold=True, fill=FILL_CHAMP)
        put(ws, row, 14, f"=ROUND(SUM(N{first}:N{self.tb_last}),2)", NUM, bold=True, fill=FILL_CHAMP)
        self.refs["tb_check"] = f"{q(S3)}!$K${row}"
        self.refs["tb_check_py"] = f"{q(S3)}!$N${row}"
        widths(ws, {1: 12, 2: 28, 3: 9, 4: 8, 5: 40, 6: 10, 7: 16, 8: 14, 9: 16, 10: 11, 11: 15, 12: 16, 13: 11, 14: 15, 15: 14})
        ws.freeze_panes = "G6"
        ws.auto_filter.ref = f"A5:O{last}"

    # ------------------------------------------------------------------ 4
    def _s4_ic(self):
        cfg, r = self.cfg, self.r
        ws = self.wb[S4]
        banner(ws, "Intercompany Reconciliation & Adjustments",
               "Pairwise matching in transaction currency • 0.005 tolerance • unreconciled differences held in IC suspense", 13)
        hdr = ["Pair", "IC type", "Receivable / income entity", "Payable / expense entity", "Txn currency",
               "Receivable (txn)", "Payable (txn)", "Variance (txn)", "Receivable KWD", "Payable KWD",
               "Variance KWD", "Status", "Eliminated?"]
        header_row(ws, 5, hdr)
        row = 6
        first = row
        for m in r.matches:
            put(ws, row, 1, m.pair_key)
            put(ws, row, 2, IC_TYPES[m.ic_type][0], align="left")
            put(ws, row, 3, cfg.entity_name(m.receivable_entity), align="left")
            put(ws, row, 4, cfg.entity_name(m.payable_entity), align="left")
            put(ws, row, 5, m.txn_currency)
            put(ws, row, 6, m.receivable_txn, NUM3)
            put(ws, row, 7, m.payable_txn, NUM3)
            put(ws, row, 8, f"=ROUND(F{row}-G{row},3)", NUM3)
            put(ws, row, 9, m.receivable_kwd, NUM3)
            put(ws, row, 10, m.payable_kwd, NUM3)
            put(ws, row, 11, m.variance_kwd, NUM3)
            put(ws, row, 12, f'=IF(AND(ABS(H{row})<0.005,F{row}<>0,G{row}<>0),"RECONCILED",'
                             f'IF(OR(F{row}=0,G{row}=0),"ONE-SIDED","UNRECONCILED"))')
            put(ws, row, 13, "Yes — 100%" if m.eliminated else "No — equity-accounted counterparty")
            row += 1
        last = max(row - 1, first)
        rng = f"L{first}:L{last}"
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"RECONCILED"'],
                                                      fill=PatternFill("solid", fgColor="DDEFE3"),
                                                      font=Font(name=FONT, bold=True, color="1E6B3A")))
        ws.conditional_formatting.add(rng, CellIsRule(operator="notEqual", formula=['"RECONCILED"'],
                                                      fill=PatternFill("solid", fgColor="F8E1DC"),
                                                      font=Font(name=FONT, bold=True, color="9B2C1F")))
        row += 1
        put(ws, row, 1, "Overall status", bold=True, fill=FILL_CHAMP)
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
        put(ws, row, 2, f'=IF(COUNTIF({rng},"RECONCILED")=ROWS({rng}),"ALL INTERCOMPANY BALANCES RECONCILED (0.00 KWD VARIANCE)",'
                        f'"UNRECONCILED INTERCOMPANY VARIANCES DETECTED")', bold=True)
        put(ws, row, 10, "Σ |variance| KWD", bold=True)
        put(ws, row, 11, f'=SUMPRODUCT(ABS(K{first}:K{last})*(L{first}:L{last}<>"RECONCILED"))', NUM3, bold=True)
        self.refs["ic_status"] = f"{q(S4)}!$B${row}"
        self.refs["ic_var"] = f"{q(S4)}!$K${row}"
        row += 2
        put(ws, row, 1, "IC_Reconciliation_Adjustments — posted reconciliation journals", bold=True,
            border=None).font = F_SECTION
        row += 1
        header_row(ws, row, ["Adj ID", "Target book", "Counterparty", "Reason", "Dr account", "Cr account",
                             "Amount (local)", "Local ccy", "Txn ccy", "Txn amount", "Narration", "Posted by", "Posted at"])
        row += 1
        if not r.notes["ic_adjustments"]:
            put(ws, row, 1, "No reconciliation entries posted.", align="left")
        for a in r.notes["ic_adjustments"]:
            vals = [a["adj_id"], a["entity"], a["counterparty"], a["reason"],
                    f'{a["dr"]} {COA[a["dr"]].name}', f'{a["cr"]} {COA[a["cr"]].name}', a["amount_local"],
                    a["currency"], a["txn_currency"], a["txn_amount"], a["narration"], a["posted_by"], a["posted_at"]]
            for i, v in enumerate(vals, 1):
                put(ws, row, i, v, NUM3 if i in (7, 10) else None, align=None if i in (7, 10) else "left")
            row += 1
        widths(ws, {1: 30, 2: 26, 3: 28, 4: 28, 5: 24, 6: 24, 7: 16, 8: 14, 9: 15, 10: 15, 11: 44, 12: 16, 13: 34})
        ws.freeze_panes = "A6"

    # ------------------------------------------------------------------ 5
    def _s5_jvs(self):
        r = self.r
        ws = self.wb[S5]
        banner(ws, "Elimination & Consolidation Journal Vouchers",
               "IFRS 3 • IAS 21 • IFRS 10 (NCI, B86 intra-group) • IFRS 11 / IAS 28 equity method • Kuwait statutory", 11)
        header_row(ws, 5, ["Period", "JV No", "Title", "Category", "Standard reference", "Code", "Account",
                           "Debit KWD", "Credit KWD", "Net KWD", "Entity"])
        row = 6
        first = row
        self.jv_totals = []
        for pid in (CY, PY):
            for jv in r.jvs[pid]:
                start = row
                for ln in jv.lines:
                    put(ws, row, 1, pid)
                    put(ws, row, 2, jv.jv_no)
                    put(ws, row, 3, jv.title, align="left")
                    put(ws, row, 4, jv.category, align="left")
                    put(ws, row, 5, jv.standard_ref, align="left")
                    put(ws, row, 6, ln.code)
                    put(ws, row, 7, ln.account, align="left")
                    put(ws, row, 8, round(ln.dr, 3), NUM)
                    put(ws, row, 9, round(ln.cr, 3), NUM)
                    put(ws, row, 10, f"=H{row}-I{row}", NUM)
                    put(ws, row, 11, ln.entity, align="left")
                    row += 1
                put(ws, row, 7, f"Total {jv.jv_no}", bold=True, fill=FILL_CHAMP)
                put(ws, row, 8, f"=SUM(H{start}:H{row - 1})", NUM, bold=True, fill=FILL_CHAMP)
                put(ws, row, 9, f"=SUM(I{start}:I{row - 1})", NUM, bold=True, fill=FILL_CHAMP)
                put(ws, row, 10, f'=IF(ABS(H{row}-I{row})<0.01,"Balanced","OUT OF BALANCE")', bold=True, fill=FILL_CHAMP)
                ws.cell(row, 1, "TOTAL")
                self.jv_totals.append(row)
                row += 1
        self.jv_last = row - 1
        self.jv_first = first
        row += 1
        put(ws, row, 7, "Σ all JVs (must be nil)", bold=True)
        put(ws, row, 10, f'=ROUND(SUMIF(A{first}:A{self.jv_last},"CY",J{first}:J{self.jv_last})+'
                         f'SUMIF(A{first}:A{self.jv_last},"PY",J{first}:J{self.jv_last}),2)', NUM, bold=True,
            fill=FILL_CHAMP)
        self.refs["jv_check"] = f"{q(S5)}!$J${row}"
        put(ws, row + 1, 7, "Unbalanced JVs", bold=True)
        put(ws, row + 1, 10, f'=COUNTIF(J{first}:J{self.jv_last},"OUT OF BALANCE")', bold=True, fill=FILL_CHAMP)
        self.refs["jv_unbal"] = f"{q(S5)}!$J${row + 1}"
        widths(ws, {1: 8, 2: 12, 3: 52, 4: 30, 5: 30, 6: 8, 7: 40, 8: 15, 9: 15, 10: 15, 11: 28})
        ws.freeze_panes = "A6"
        ws.auto_filter.ref = f"A5:K{self.jv_last}"

    # ------------------------------------------------------------------ 6
    def _s6_worksheet(self):
        r = self.r
        ws = self.wb[S6]
        full = r.full_entities
        n = len(full)
        banner(ws, "Consolidation Worksheet (KWD)",
               "Σ translated TBs of fully consolidated entities + elimination JVs = consolidated balances", 7 + 2 * (n + 3))
        tb_rng = lambda col: f"{q(S3)}!${col}${self.tb_first}:${col}${self.tb_last}"
        jv_rng = lambda col: f"{q(S5)}!${col}${self.jv_first}:${col}${self.jv_last}"
        hdr = ["Code", "Account", "Type"] + [f"{e.name} CY" for e in full] + ["Aggregate CY", "Eliminations CY",
                                                                           "CONSOLIDATED CY"] \
            + [f"{e.name} PY" for e in full] + ["Aggregate PY", "Eliminations PY", "CONSOLIDATED PY"]
        header_row(ws, 6, hdr)
        for i, e in enumerate(full):  # entity ids above headers for SUMIFS
            ws.cell(5, 4 + i, e.entity_id).font = Font(name=FONT, size=8, color="8A9590")
            ws.cell(5, 4 + n + 3 + i, e.entity_id).font = Font(name=FONT, size=8, color="8A9590")
        c_agg_cy, c_el_cy, c_cons_cy = 4 + n, 5 + n, 6 + n
        o = n + 3
        c_agg_py, c_el_py, c_cons_py = c_agg_cy + o, c_el_cy + o, c_cons_cy + o
        row = 7
        first = row
        codes = sorted(COA)
        for code in codes:
            a = COA[code]
            put(ws, row, 1, code)
            put(ws, row, 2, a.name, align="left")
            put(ws, row, 3, {"A": "Asset", "L": "Liability", "E": "Equity", "I": "Income", "X": "Expense"}[a.kind])
            for i, e in enumerate(full):
                ecol = CL(4 + i)
                put(ws, row, 4 + i, f"=SUMIFS({tb_rng('K')},{tb_rng('A')},{ecol}$5,{tb_rng('D')},$A{row})", NUM)
                ecol2 = CL(4 + o + i)
                put(ws, row, 4 + o + i, f"=SUMIFS({tb_rng('N')},{tb_rng('A')},{ecol2}$5,{tb_rng('D')},$A{row})", NUM)
            put(ws, row, c_agg_cy, f"=SUM({CL(4)}{row}:{CL(3 + n)}{row})", NUM, fill=FILL_ALAB)
            put(ws, row, c_el_cy, f'=SUMIFS({jv_rng("J")},{jv_rng("A")},"CY",{jv_rng("F")},$A{row})', NUM, fill=FILL_ALAB)
            put(ws, row, c_cons_cy, f"={CL(c_agg_cy)}{row}+{CL(c_el_cy)}{row}", NUM, bold=True, fill=FILL_CHAMP)
            put(ws, row, c_agg_py, f"=SUM({CL(4 + o)}{row}:{CL(3 + o + n)}{row})", NUM, fill=FILL_ALAB)
            put(ws, row, c_el_py, f'=SUMIFS({jv_rng("J")},{jv_rng("A")},"PY",{jv_rng("F")},$A{row})', NUM, fill=FILL_ALAB)
            put(ws, row, c_cons_py, f"={CL(c_agg_py)}{row}+{CL(c_el_py)}{row}", NUM, bold=True, fill=FILL_CHAMP)
            row += 1
        last = row - 1
        put(ws, row, 2, "TOTAL (must be nil)", bold=True, border=TOP_BRASS)
        for c in list(range(4, c_cons_cy + 1)) + list(range(4 + o, c_cons_py + 1)):
            put(ws, row, c, f"=ROUND(SUM({CL(c)}{first}:{CL(c)}{last}),2)", NUM, bold=True, border=TOP_BRASS)
        self.refs["ws_check_cy"] = f"{q(S6)}!${CL(c_cons_cy)}${row}"
        self.refs["ws_check_py"] = f"{q(S6)}!${CL(c_cons_py)}${row}"
        self.ws_code = f"{q(S6)}!$A${first}:$A${last}"
        self.ws_cy = f"{q(S6)}!${CL(c_cons_cy)}${first}:${CL(c_cons_cy)}${last}"
        self.ws_py = f"{q(S6)}!${CL(c_cons_py)}${first}:${CL(c_cons_py)}${last}"
        widths(ws, {1: 8, 2: 40, 3: 10})
        for c in range(4, c_cons_py + 1):
            ws.column_dimensions[CL(c)].width = 17
        ws.freeze_panes = "D7"

    # ------------------------------------------------------------------ 7
    def _terms_formula(self, terms, period: str) -> str:
        groups: dict[tuple, list[str]] = {}
        for coef, code, off in terms:
            src = (CY if off == 0 else PY) if period == CY else PY
            groups.setdefault((coef, src), []).append(code)
        parts = []
        for (coef, src), codes in groups.items():
            rng = self.ws_cy if src == CY else self.ws_py
            arr = "{" + ",".join(f'"{c}"' for c in codes) + "}"
            core = (f"SUMIF({self.ws_code},\"{codes[0]}\",{rng})" if len(codes) == 1
                    else f"SUMPRODUCT(SUMIF({self.ws_code},{arr},{rng}))")
            if coef == 1:
                parts.append(f"+{core}")
            elif coef == -1:
                parts.append(f"-{core}")
            else:
                parts.append(f"+({coef})*{core}")
        f = "".join(parts)
        return f[1:] if f.startswith("+") else f

    def _statement(self, ws, row: int, title: str, lines: list[StatementLine], show_py: bool = True) -> int:
        put(ws, row, 1, title, bold=True, border=None).font = F_SECTION
        row += 1
        header_row(ws, row, ["", "Note", f"{self.cfg.reporting_date:%d %b %Y}\nKWD",
                             f"{self.cfg.comparative_date:%d %b %Y}\nKWD" if show_py else "Comparative"])
        ws.cell(row, 1).value = "KWD"
        row += 1
        pos: dict[str, int] = {}
        for l in lines:
            if l.style == "spacer":
                row += 1
                continue
            bold = l.style in ("subtotal", "total", "header")
            fill = FILL_CHAMP if l.style == "total" else None
            border = TOP_BRASS if l.style == "total" else (TOP_LINE if l.style == "subtotal" else None)
            c = put(ws, row, 1, l.label, bold=bold, fill=fill, border=border, align="left")
            if l.style == "header":
                c.font = Font(name=FONT, size=10, bold=True, color=PINE)
            put(ws, row, 2, l.note, fill=fill, border=border)
            if l.is_amount:
                pos[l.key] = row
                for col, period in ((3, CY), (4, PY)):
                    if period == PY and (not show_py or l.py is None and not l.sum_keys):
                        put(ws, row, col, "—" if show_py else None, fill=fill, border=border, align="right")
                        continue
                    if l.sum_keys:
                        if period == PY and l.py is None:
                            put(ws, row, col, "—", fill=fill, border=border, align="right")
                            continue
                        refs = "+".join(f"{CL(col)}{pos[k]}" for k in l.sum_keys if k in pos)
                        const = l.const_cy if period == CY else l.const_py
                        f = f"={refs}" + (f"+{round(const, 3)}" if const else "")
                    elif l.terms:
                        f = "=" + self._terms_formula(l.terms, period)
                        const = l.const_cy if period == CY else l.const_py
                        if const:
                            f += f"+({round(const, 3)})"
                    else:
                        f = round(l.cy if period == CY else (l.py or 0.0), 3)
                    put(ws, row, col, f, NUM, bold=bold, fill=fill, border=border)
            row += 1
        self.refs.update({f"{title}:{k}": f"{q(S7)}!$C${v}" for k, v in pos.items()})
        return row + 1

    def _s7_fs(self):
        cfg, r = self.cfg, self.r
        ws = self.wb[S7]
        std = STANDARD_LABELS[cfg.standard]
        banner(ws, f"{cfg.group_name} — Consolidated Financial Statements",
               f"Presented under {std} • {cfg.period_label} {cfg.financial_year} • Kuwaiti Dinars", 5)
        row = 5
        pl_title = ("CONSOLIDATED STATEMENT OF PROFIT OR LOSS (IFRS 18 categories)" if cfg.standard == STANDARD_IFRS18
                    else "CONSOLIDATED STATEMENT OF PROFIT OR LOSS (IAS 1, by function)")
        row = self._statement(ws, row, pl_title, r.statements["pl"])
        self.pl_title = pl_title
        row = self._statement(ws, row, "CONSOLIDATED STATEMENT OF COMPREHENSIVE INCOME", r.statements["oci"])
        row = self._statement(ws, row, "CONSOLIDATED STATEMENT OF FINANCIAL POSITION", r.statements["bs"])
        start = ("Operating profit / (loss)" if cfg.standard == STANDARD_IFRS18 else "Profit before tax")
        row = self._statement(ws, row, f"CONSOLIDATED STATEMENT OF CASH FLOWS (IAS 7 indirect, from {start})",
                              r.statements["cf"], show_py=False)
        widths(ws, {1: 66, 2: 7, 3: 18, 4: 18})
        ws.freeze_panes = "A5"

    # ------------------------------------------------------------------ 8
    def _s8_notes(self):
        cfg, r = self.cfg, self.r
        ws = self.wb[S8]
        banner(ws, "Notes & Supporting Schedules", "Goodwill • NCI • Equity method • Kuwait statutory • "
               "Expenses by nature • MPM reconciliation", 10)
        row = 5

        def section(title):
            nonlocal row
            put(ws, row, 1, title, bold=True, border=None).font = F_SECTION
            row += 1

        section("N5  Goodwill (IFRS 3.32) — proportionate-share NCI")
        header_row(ws, row, ["Subsidiary", "Currency", "Consideration KWD", "NCI at acquisition", "Net assets at acq. KWD",
                             "Goodwill (historical) KWD", "Goodwill (local)", "Closing rate", "Goodwill (closing) KWD",
                             "Retranslation to FCTR"])
        row += 1
        for g in r.notes["goodwill"][CY]:
            put(ws, row, 1, g["entity"], align="left")
            put(ws, row, 2, g["currency"])
            put(ws, row, 3, g["cost"], NUM)
            put(ws, row, 4, g["nci_acq"], NUM)
            put(ws, row, 5, g["na_acq_kwd"], NUM)
            put(ws, row, 6, f"=C{row}+D{row}-E{row}", NUM, bold=True)
            put(ws, row, 7, f"=F{row}/{g['hist_rate']}", NUM)
            put(ws, row, 8, g["closing_rate"], RATE)
            put(ws, row, 9, f"=IF(F{row}>0,G{row}*H{row},0)", NUM, bold=True, fill=FILL_CHAMP)
            put(ws, row, 10, f"=I{row}-IF(F{row}>0,F{row},0)", NUM)
            row += 1
        row += 1

        section("N6  Non-controlling interests (IFRS 10.22, IFRS 12.12)")
        header_row(ws, row, ["Subsidiary", "NCI %", "NCI at acquisition", "Share of post-acq. reserves",
                             "Share of FCTR", "Share of profit", "Dividends to NCI", "NCI closing"])
        row += 1
        for x in r.notes["nci"][CY]:
            put(ws, row, 1, x["entity"], align="left")
            put(ws, row, 2, x["nci_pct"] / 100, PCT)
            put(ws, row, 3, x["nci_acq"], NUM)
            put(ws, row, 4, x["post_acq"], NUM)
            put(ws, row, 5, x["fctr"], NUM)
            put(ws, row, 6, x["nci_profit"], NUM)
            put(ws, row, 7, -x["dividends"], NUM)
            put(ws, row, 8, f"=SUM(C{row}:G{row})", NUM, bold=True, fill=FILL_CHAMP)
            row += 1
        row += 1

        section("N7  Investments in joint ventures and associates (IFRS 11, IAS 28)")
        header_row(ws, row, ["Investee", "Interest %", "Cost", "Share of opening post-acq. reserves",
                             "Share of profit", "Distributions received", "Translation (FCTR)", "Carrying amount"])
        row += 1
        for x in r.notes["equity_method"][CY]:
            put(ws, row, 1, x["entity"], align="left")
            put(ws, row, 2, x["pct"] / 100, PCT)
            put(ws, row, 3, x["cost"], NUM)
            put(ws, row, 4, x["share_open_reserves"], NUM)
            put(ws, row, 5, x["share_profit"], NUM)
            put(ws, row, 6, -x["dividends"], NUM)
            put(ws, row, 7, x["fx"], NUM)
            put(ws, row, 8, f"=SUM(C{row}:G{row})", NUM, bold=True, fill=FILL_CHAMP)
            row += 1
        row += 1

        section("N9  Kuwait statutory deductions & statutory reserve (Parent Company)")
        k = r.notes["kuwait"].get(CY)
        if k:
            rows = [
                ("Parent profit before KFAS, NLST and Zakat", k["base"], None),
                ("Share capital", k["share_capital"], None),
                ("Statutory reserve — opening", k["sr_open"], None),
                ("Transfer to statutory reserve (10%, capped at 50% of capital)",
                 f"=MIN(10%*C{row},MAX(0,50%*C{row + 1}-C{row + 2}))", "sr"),
                ("KFAS 1% (after statutory reserve transfer)", f"=1%*(C{row}-C{row + 3})", None),
                ("NLST 2.5%", f"=2.5%*C{row}", None),
                ("Zakat 1%", f"=1%*C{row}", None),
                ("Total KFAS, NLST and Zakat", f"=SUM(C{row + 4}:C{row + 6})", "tot"),
                ("Statutory reserve — closing", f"=C{row + 2}+C{row + 3}", None),
            ]
            for i, (lbl, v, tag) in enumerate(rows):
                put(ws, row + i, 1, lbl, bold=tag is not None, align="left")
                ws.merge_cells(start_row=row + i, start_column=1, end_row=row + i, end_column=2)
                put(ws, row + i, 3, v, NUM, bold=tag is not None, fill=FILL_CHAMP if tag else None)
            row += len(rows) + 1
        else:
            put(ws, row, 1, "Not applicable (levies already recorded in the Parent TB or automatic calculation disabled).",
                align="left")
            row += 2

        section("N10  Operating expenses by nature" + (" (IFRS 18.83 — mandatory disclosure)"
                                                       if cfg.standard == STANDARD_IFRS18 else ""))
        header_row(ws, row, ["Nature", "", f"{cfg.reporting_date:%Y} KWD", f"{cfg.comparative_date:%Y} KWD"])
        row += 1
        s0 = row
        for x in r.notes["by_nature"]:
            put(ws, row, 1, x["nature"], align="left")
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
            put(ws, row, 3, x["cy"], NUM)
            put(ws, row, 4, x["py"], NUM)
            row += 1
        put(ws, row, 1, "Total operating expenses", bold=True, border=TOP_BRASS)
        put(ws, row, 3, f"=SUM(C{s0}:C{row - 1})", NUM, bold=True, border=TOP_BRASS)
        put(ws, row, 4, f"=SUM(D{s0}:D{row - 1})", NUM, bold=True, border=TOP_BRASS)
        row += 2

        if cfg.standard == STANDARD_IFRS18:
            section("N11  Management-defined performance measures (IFRS 18.117–125)")
            for m in r.notes["mpm"]:
                put(ws, row, 1, m["name"], bold=True, fill=FILL_CHAMP, align="left")
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
                row += 1
                put(ws, row, 1, m["description"], align="left", border=None)
                ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
                ws.row_dimensions[row].height = 30
                row += 1
                header_row(ws, row, ["Reconciling item", "", "Amount CY", "Income tax effect", "Effect on NCI", "Amount PY"])
                row += 1
                put(ws, row, 1, m["base_label"] + " (IFRS 18 subtotal)", align="left")
                put(ws, row, 3, m["base_cy"], NUM)
                put(ws, row, 6, m["base_py"], NUM)
                b0 = row
                row += 1
                for it in m["items"]:
                    put(ws, row, 1, it["label"], align="left")
                    put(ws, row, 3, it[CY], NUM)
                    put(ws, row, 4, it[f"tax_{CY}"], NUM)
                    put(ws, row, 5, it[f"nci_{CY}"], NUM)
                    put(ws, row, 6, it[PY], NUM)
                    row += 1
                put(ws, row, 1, m["name"], bold=True, border=TOP_BRASS)
                put(ws, row, 3, f"=SUM(C{b0}:C{row - 1})", NUM, bold=True, border=TOP_BRASS)
                put(ws, row, 6, f"=SUM(F{b0}:F{row - 1})", NUM, bold=True, border=TOP_BRASS)
                row += 2
        widths(ws, {1: 48, 2: 12, 3: 18, 4: 18, 5: 18, 6: 18, 7: 16, 8: 16, 9: 18, 10: 18})

    # ------------------------------------------------------------------ 1
    def _s1_checks(self):
        cfg, r = self.cfg, self.r
        ws = self.wb[S1]
        banner(ws, f"{cfg.group_name} — Executive Checks Dashboard",
               f"{STANDARD_LABELS[cfg.standard]} • {cfg.period_label} {cfg.financial_year} • "
               f"generated {datetime.now():%d %b %Y %H:%M} by {cfg.preparer}", 6)
        row = 5
        put(ws, row, 1, "KEY FIGURES (live links to 7_Consolidated_FS)", bold=True, border=None).font = F_SECTION
        row += 1
        header_row(ws, row, ["Metric", "KWD", "", "", "", ""])
        row += 1
        pl = self.pl_title
        kp = [("Revenue", f"{pl}:rev"), ("Operating profit / (loss)", f"{pl}:op"),
              ("Profit for the period", f"{pl}:np"), ("Attributable to owners of the Parent", f"{pl}:own"),
              ("Attributable to NCI", f"{pl}:nci"),
              ("Total assets", "CONSOLIDATED STATEMENT OF FINANCIAL POSITION:ta"),
              ("Total equity", "CONSOLIDATED STATEMENT OF FINANCIAL POSITION:te")]
        for lbl, key in kp:
            put(ws, row, 1, lbl, align="left")
            ref = self.refs.get(key)
            put(ws, row, 2, f"={ref}" if ref else 0, NUM, bold=True, fill=FILL_CHAMP)
            row += 1
        row += 1
        put(ws, row, 1, "CONTROL CHECKS", bold=True, border=None).font = F_SECTION
        row += 1
        header_row(ws, row, ["Check", "Result", "Detail", "", "", ""])
        row += 1
        first = row
        ta = self.refs.get("CONSOLIDATED STATEMENT OF FINANCIAL POSITION:ta")
        tel = self.refs.get("CONSOLIDATED STATEMENT OF FINANCIAL POSITION:tel")
        formula_checks = [
            ("Translated TBs net to nil (CY / PY)",
             f'=IF(AND(ABS({self.refs["tb_check"]})<0.05,ABS({self.refs["tb_check_py"]})<0.05),"PASS","FAIL")',
             "3_Translated_TBs_KWD"),
            ("Consolidation worksheet balances (CY / PY)",
             f'=IF(AND(ABS({self.refs["ws_check_cy"]})<0.05,ABS({self.refs["ws_check_py"]})<0.05),"PASS","FAIL")',
             "6_Consolidation_Worksheet"),
            ("All elimination JVs balanced", f'=IF(AND({self.refs["jv_unbal"]}=0,ABS({self.refs["jv_check"]})<0.05),"PASS","FAIL")',
             "5_Elimination_JVs"),
            ("Statement of financial position balances", f'=IF(ABS({ta}-{tel})<0.05,"PASS","FAIL")', "7_Consolidated_FS"),
            ("Intercompany reconciliation", f'=IF({self.refs["ic_var"]}<0.005,"PASS","FAIL")',
             f'={self.refs["ic_status"]}'),
            ("Holding structure confirmed & locked", "PASS" if cfg.structure_locked else "FAIL",
             f"{cfg.signoff.confirmed_by} • {cfg.signoff.timestamp} • hash {cfg.signoff.version_hash}"
             if cfg.structure_locked else "Not confirmed"),
        ]
        for name, f, detail in formula_checks:
            put(ws, row, 1, name, align="left")
            put(ws, row, 2, f, bold=True, align="center")
            ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=6)
            put(ws, row, 3, detail, align="left")
            row += 1
        for c in r.checks:
            if c["name"].startswith(("Consolidation worksheet", "All elimination", "Statement of financial",
                                     "All intercompany", "Holding structure")):
                continue
            put(ws, row, 1, c["name"], align="left")
            put(ws, row, 2, "PASS" if c["passed"] else "FAIL", bold=True, align="center")
            ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=6)
            put(ws, row, 3, c["detail"], align="left")
            row += 1
        rng = f"B{first}:B{row - 1}"
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"PASS"'],
                                                      fill=PatternFill("solid", fgColor="DDEFE3"),
                                                      font=Font(name=FONT, bold=True, color="1E6B3A")))
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"FAIL"'],
                                                      fill=PatternFill("solid", fgColor="F8E1DC"),
                                                      font=Font(name=FONT, bold=True, color="9B2C1F")))
        row += 1
        put(ws, row, 1, "Presentation standard", bold=True, fill=FILL_CHAMP)
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
        put(ws, row, 2, STANDARD_LABELS[cfg.standard] + (
            f" — main business activity: {BUSINESS_ACTIVITY_LABELS[cfg.business_activity]}"
            if cfg.standard == STANDARD_IFRS18 else ""), align="left")
        widths(ws, {1: 46, 2: 18, 3: 30, 4: 20, 5: 20, 6: 20})


def export_excel(r: ConsolidationResult, path: str) -> str:
    return ExcelExporter(r).export(path)
'''

##############################################################################################################
# MODULE: export_word_pdf.py
##############################################################################################################
_MODULES['export_word_pdf'] = r'''"""
export_word_pdf.py — Statutory consolidated financial statements + full explanatory notes.

One document model (a list of blocks) is built from the consolidation result and rendered to
  * .docx via python-docx (native Word tables and styles)
  * .pdf  via reportlab   (platypus flowables)
so both formats always carry identical content, in the active IAS 1 / IFRS 18 presentation.
"""
from __future__ import annotations

from datetime import datetime

from consolidation_engine import CY, PY, ConsolidationResult, StatementLine, fmt
from models import BUSINESS_ACTIVITY_LABELS, IC_TYPES, STANDARD_IFRS18, STANDARD_LABELS

FOREST, PINE, BRASS, CHAMPAGNE, CHARCOAL, HAIRLINE = "1B3B36", "2C5951", "B5943B", "F5F0E1", "1E2423", "DCE3E0"


# ----------------------------------------------------------------------------
# Document model
# ----------------------------------------------------------------------------
class Doc:
    def __init__(self):
        self.blocks: list[tuple] = []

    def title(self, text, sub=""):
        self.blocks.append(("title", text, sub))

    def h1(self, text):
        self.blocks.append(("h1", text))

    def h2(self, text):
        self.blocks.append(("h2", text))

    def p(self, text, italic=False):
        self.blocks.append(("p", text, italic))

    def bullet(self, text):
        self.blocks.append(("bullet", text))

    def table(self, headers, rows, widths=None, styles=None, numeric_from=1):
        """styles: per-row 'line'|'subtotal'|'total'|'header'."""
        self.blocks.append(("table", headers, rows, widths, styles or ["line"] * len(rows), numeric_from))

    def pagebreak(self):
        self.blocks.append(("pagebreak",))


def _note_no(n: str) -> str:
    return n[1:] if n.startswith("N") else n


def _stmt_rows(lines: list[StatementLine], show_py=True):
    rows, styles = [], []
    for l in lines:
        if l.style == "spacer":
            rows.append(["", "", "", ""] if show_py else ["", "", ""])
            styles.append("line")
            continue
        if l.style == "header":
            rows.append([l.label, "", "", ""] if show_py else [l.label, "", ""])
            styles.append("header")
            continue
        r = [l.label, _note_no(l.note), fmt(l.cy)]
        if show_py:
            r.append(fmt(l.py))
        rows.append(r)
        styles.append(l.style)
    return rows, styles


def build_document(r: ConsolidationResult) -> Doc:
    cfg = r.cfg
    d = Doc()
    ifrs18 = cfg.standard == STANDARD_IFRS18
    rd, cd = cfg.reporting_date, cfg.comparative_date
    cyh, pyh = f"{rd:%d %b %Y}\nKWD", f"{cd:%d %b %Y}\nKWD"
    period_word = "year" if cfg.period == "FY" else "period"

    d.title(cfg.group_name.upper(),
            f"{cfg.parent_name} and its subsidiaries\nConsolidated financial statements for the {period_word} "
            f"ended {rd:%d %B %Y}\nPresented under {STANDARD_LABELS[cfg.standard]}\nAll amounts in Kuwaiti Dinars (KWD)")
    d.pagebreak()

    # ---------------- statements
    pl_title = ("Consolidated statement of profit or loss" +
                (" (IFRS 18 — classified by operating, investing, financing, income taxes and discontinued operations categories)"
                 if ifrs18 else " (IAS 1 — expenses by function)"))
    d.h1(pl_title)
    rows, st = _stmt_rows(r.statements["pl"])
    d.table(["", "Note", cyh, pyh], rows, [0.58, 0.08, 0.17, 0.17], st, 2)
    d.h1("Consolidated statement of comprehensive income")
    rows, st = _stmt_rows(r.statements["oci"])
    d.table(["", "Note", cyh, pyh], rows, [0.58, 0.08, 0.17, 0.17], st, 2)
    d.pagebreak()
    d.h1("Consolidated statement of financial position")
    rows, st = _stmt_rows(r.statements["bs"])
    d.table(["", "Note", cyh, pyh], rows, [0.58, 0.08, 0.17, 0.17], st, 2)
    d.pagebreak()
    d.h1("Consolidated statement of cash flows (IAS 7, indirect method)")
    d.p("Operating cash flows are reconciled from " + ("operating profit / (loss), the IFRS 18 subtotal"
        if ifrs18 else "profit before KFAS, NLST, Zakat and income tax") +
        ". Interest paid is classified as financing; dividends and interest received as investing.", italic=True)
    rows, st = _stmt_rows(r.statements["cf"], show_py=False)
    d.table(["", "Note", f"{rd:%d %b %Y}\nKWD"], rows, [0.70, 0.08, 0.22], st, 2)
    d.p("Comparative cash flow information requires the statement of financial position at the beginning of the "
        "comparative period and is presented in the prior-year financial statements.", italic=True)
    d.pagebreak()

    # ---------------- notes
    d.h1("Notes to the consolidated financial statements")

    d.h2("1. Group holding structure and sign-off")
    d.p(f"{cfg.parent_name} (the \"Parent Company\") is incorporated in Kuwait. The consolidated financial statements "
        f"comprise the Parent Company and its subsidiaries (together, the \"Group\") and the Group's interests in joint "
        f"ventures and associates. The holding structure below was reviewed and confirmed before consolidation.")
    rows = [[s["name"], s["jurisdiction"], s["currency"], f"{s['direct']:.2f}%", f"{s['effective']:.2f}%",
             f"{s['nci']:.2f}%", s["method"]] for s in r.notes["structure"]]
    d.table(["Entity", "Jurisdiction", "Functional\ncurrency", "Direct", "Effective", "NCI", "IFRS treatment"],
            rows, [0.2, 0.13, 0.09, 0.08, 0.09, 0.07, 0.34], numeric_from=3)
    so = cfg.signoff
    d.table(["Holding structure sign-off", ""], [
        ["Status", "CONFIRMED & LOCKED" if cfg.structure_locked else "NOT CONFIRMED — DRAFT"],
        ["Confirmed by", so.confirmed_by or "—"], ["Role", so.role or "—"],
        ["Timestamp", so.timestamp or "—"], ["Structure version hash", so.version_hash or "—"],
        ["Preparer's comment", so.comment or "—"]], [0.35, 0.65], numeric_from=9)

    d.h2("2. Basis of preparation")
    d.p("The consolidated financial statements have been prepared in accordance with IFRS Accounting Standards as "
        "issued by the International Accounting Standards Board and the requirements of the Kuwait Commercial "
        "Companies Law No. 1 of 2016, as amended, and its Executive Regulations. They are prepared on the historical "
        "cost basis and presented in Kuwaiti Dinars, the Parent Company's functional and presentation currency.")
    if ifrs18:
        d.p("Presentation and disclosure: the Group applies IFRS 18 Presentation and Disclosure in Financial "
            "Statements (effective for annual periods beginning on or after 1 January 2027; "
            + ("early adopted" if cfg.financial_year < 2027 else "applied") +
            "). Income and expenses are classified into the operating, investing, financing, income taxes and "
            "discontinued operations categories, and the subtotals 'Operating profit / (loss)' and 'Profit / (loss) "
            "before financing and income taxes' are presented. The Group's main business activity is assessed as "
            f"'{BUSINESS_ACTIVITY_LABELS[cfg.business_activity]}'. Goodwill is presented as a separate line item. "
            "Comparative information has been restated in accordance with the transition requirements of IFRS 18.")
    else:
        d.p("Presentation: the Group applies IAS 1 Presentation of Financial Statements. Expenses are analysed by "
            "function. IFRS 18 Presentation and Disclosure in Financial Statements, issued in April 2024, is "
            "effective for annual periods beginning on or after 1 January 2027 and will replace IAS 1; the Group is "
            "assessing its impact, principally on the structure of the statement of profit or loss, the disclosure "
            "of management-defined performance measures and the aggregation of information.")
    if cfg.period != "FY":
        d.p(f"These are interim condensed consolidated financial statements for the {cfg.period_label} "
            f"{cfg.financial_year} prepared in accordance with IAS 34. The comparative statement of financial "
            f"position is as at {cd:%d %B %Y}.")

    d.h2("3. Revenue and entity contribution")
    rows = [[c["entity"], c["currency"], fmt(c["revenue"]), fmt(c["profit"]),
             "Full" if c["full"] else "Equity method"] for c in r.notes["contribution"]]
    d.table(["Entity (translated, before eliminations)", "Ccy", "Revenue KWD", "Profit KWD", "Basis"], rows,
            [0.42, 0.08, 0.17, 0.17, 0.16], numeric_from=2)
    d.p("Revenue from contracts with customers is recognised under IFRS 15 when control of goods or services "
        "transfers to the customer. Intra-group sales are eliminated in full on consolidation (note 8).")

    d.h2("4. Material accounting policies and exchange rates")
    for t in [
        "Basis of consolidation (IFRS 10): subsidiaries are entities controlled by the Group and are consolidated "
        "from the date control is obtained. Intra-group balances, transactions, income, expenses and dividends are "
        "eliminated in full (IFRS 10.B86).",
        "Business combinations (IFRS 3): the acquisition method is applied. Non-controlling interests are measured at "
        "their proportionate share of the acquiree's identifiable net assets. Goodwill is the excess of consideration "
        "plus NCI over identifiable net assets, is not amortised and is tested annually for impairment (IAS 36).",
        "Joint arrangements and associates (IFRS 11, IAS 28): joint ventures and associates are accounted for using "
        "the equity method; the Group's share of profit is presented in the investing category under IFRS 18.",
        "Foreign currency (IAS 21): the results and financial position of foreign operations are translated into KWD "
        "— assets and liabilities at the closing rate, income and expenses at average rates for the period, equity "
        "at historical rates — with differences recognised in other comprehensive income and accumulated in the "
        "foreign currency translation reserve. Goodwill is treated as an asset of the foreign operation (IAS 21.47).",
        "Exchange rates are the official rates published by the Central Bank of Kuwait (CBK). Where CBK did not "
        "publish on the reporting date (Friday, Saturday or a public holiday) the rate of the immediately preceding "
        "published business day is used. Average rates are the mean of daily CBK rates for the period.",
    ]:
        d.bullet(t)
    rows = [[f["currency"], f"{f['fils_cy']:,.3f}", f"{f['closing_cy']:.6f}", f["cbk_date_cy"] or "—",
             f"{f['average_cy']:.6f}", f"{f['closing_py']:.6f}", f["cbk_date_py"] or "—",
             f["source"] + (" (override)" if f["overridden"] else "")] for f in r.notes["fx"]]
    d.table(["Ccy", "CBK fils", f"Closing {rd:%Y}", "CBK date", f"Average {rd:%Y}", f"Closing {cd:%Y}",
             "CBK date", "Source"], rows, [0.07, 0.11, 0.13, 0.13, 0.13, 0.13, 0.13, 0.17], numeric_from=1)

    d.h2("5. Goodwill")
    rows = [[g["entity"], fmt(g["cost"]), fmt(g["nci_acq"]), fmt(g["na_acq_kwd"]), fmt(g["gw_hist"]),
             fmt(g["fx"]), fmt(g["gw_closing"])] for g in r.notes["goodwill"][CY]]
    tot = sum(g["gw_closing"] for g in r.notes["goodwill"][CY])
    rows.append(["Total goodwill", "", "", "", "", "", fmt(tot)])
    d.table(["Subsidiary", "Consideration", "NCI", "Net assets\nacquired", "Goodwill at\nacquisition",
             "Translation", "Carrying\namount"], rows, [0.28, 0.12, 0.12, 0.12, 0.12, 0.12, 0.12],
            ["line"] * (len(rows) - 1) + ["total"], 1)
    d.p("Goodwill is allocated to the cash-generating units represented by each subsidiary. The recoverable amounts "
        "were determined on a value-in-use basis; no impairment was identified.")

    d.h2("6. Non-controlling interests")
    rows = [[x["entity"], f"{x['nci_pct']:.2f}%", fmt(x["nci_acq"]), fmt(x["post_acq"]), fmt(x["fctr"]),
             fmt(x["nci_profit"]), fmt(-x["dividends"]), fmt(x["nci_closing"])] for x in r.notes["nci"][CY]]
    if rows:
        d.table(["Subsidiary", "NCI %", "At acquisition", "Post-acq.\nreserves", "FCTR", "Profit", "Dividends",
                 "Closing NCI"], rows, [0.24, 0.08, 0.11, 0.11, 0.11, 0.11, 0.11, 0.13], numeric_from=1)
    else:
        d.p("All subsidiaries are wholly owned; there are no non-controlling interests.")

    d.h2("7. Investments in joint ventures and associates")
    rows = [[x["entity"], f"{x['pct']:.2f}%", fmt(x["cost"]), fmt(x["share_open_reserves"]), fmt(x["share_profit"]),
             fmt(-x["dividends"]), fmt(x["fx"]), fmt(x["carrying"])] for x in r.notes["equity_method"][CY]]
    if rows:
        d.table(["Investee", "Interest", "Cost", "Opening\nreserves", "Share of\nprofit", "Distributions",
                 "Translation", "Carrying\namount"], rows, [0.24, 0.08, 0.11, 0.11, 0.11, 0.12, 0.11, 0.12],
                numeric_from=1)
    else:
        d.p("The Group has no joint ventures or associates.")

    d.h2("8. Intercompany reconciliation and eliminations")
    status = ("ALL INTERCOMPANY BALANCES RECONCILED (0.00 KWD VARIANCE)" if r.ic_reconciled
              else f"UNRECONCILED INTERCOMPANY VARIANCES DETECTED ({r.ic_total_variance_kwd:,.3f} KWD)")
    d.p(f"Reconciliation status: {status}.")
    rows = [[f"{cfg.entity_name(m.receivable_entity)} / {cfg.entity_name(m.payable_entity)}",
             IC_TYPES[m.ic_type][0], m.txn_currency, fmt(m.receivable_txn, 2), fmt(m.payable_txn, 2),
             fmt(m.variance_txn, 2), m.status, "Yes" if m.eliminated else "No"] for m in r.matches]
    d.table(["Counterparties", "Type", "Ccy", "Receivable", "Payable", "Variance", "Status", "Elim."], rows,
            [0.27, 0.17, 0.06, 0.11, 0.11, 0.09, 0.12, 0.07], numeric_from=3)
    if r.notes["ic_adjustments"]:
        d.p("Reconciliation entries posted before consolidation (IC_Reconciliation_Adjustments):")
        rows = [[a["adj_id"], a["entity"], a["reason"], f"Dr {a['dr']} / Cr {a['cr']}",
                 f"{a['currency']} {a['amount_local']:,.2f}", a["narration"]] for a in r.notes["ic_adjustments"]]
        d.table(["Ref", "Book", "Reason", "Accounts", "Amount", "Narration"], rows,
                [0.13, 0.17, 0.15, 0.15, 0.14, 0.26], numeric_from=9)

    d.h2("9. Kuwait statutory deductions and statutory reserve")
    k = r.notes["kuwait"].get(CY)
    if k:
        rows = [["Parent Company profit before KFAS, NLST and Zakat", fmt(k["base"])],
                ["Transfer to statutory reserve (10%)" + (" — capped at 50% of share capital" if k["capped"] else ""),
                 fmt(k["sr_transfer"])],
                ["Contribution to KFAS (1% of profit after statutory reserve transfer)", fmt(k["kfas"])],
                ["National Labour Support Tax (2.5%)", fmt(k["nlst"])],
                ["Zakat (1%)", fmt(k["zakat"])],
                ["Total KFAS, NLST and Zakat", fmt(k["total"])],
                ["Statutory reserve at period end", fmt(k["sr_closing"])],
                ["Statutory reserve ceiling (50% of share capital)", fmt(k["sr_cap"])]]
        d.table(["", "KWD"], rows, [0.75, 0.25], ["line"] * 5 + ["total", "line", "line"], 1)
        d.p("KFAS is computed under the Kuwait Foundation for the Advancement of Sciences resolution; NLST under "
            "Law No. 19 of 2000; Zakat under Law No. 46 of 2006. The statutory reserve is required by the Companies "
            "Law; transfers may be discontinued once the reserve exceeds 50% of paid-up share capital.")
    else:
        d.p("Levies are recognised in the Parent Company's own trial balance; no consolidation adjustment was required.")

    d.h2("10. Operating expenses by nature" + (" (IFRS 18.83)" if ifrs18 else ""))
    rows = [[x["nature"], fmt(x["cy"]), fmt(x["py"])] for x in r.notes["by_nature"]]
    rows.append(["Total operating expenses", fmt(sum(x["cy"] for x in r.notes["by_nature"])),
                 fmt(sum(x["py"] for x in r.notes["by_nature"]))])
    d.table(["", f"{rd:%Y} KWD", f"{cd:%Y} KWD"], rows, [0.6, 0.2, 0.2], ["line"] * (len(rows) - 1) + ["total"], 1)

    if ifrs18:
        d.h2("11. Management-defined performance measures (IFRS 18.117–125)")
        d.p("The following measures are used in public communications outside the financial statements to convey "
            "management's view of an aspect of the Group's financial performance. They are not defined by IFRS "
            "Accounting Standards and may not be comparable with similarly titled measures of other entities.")
        for m in r.notes["mpm"]:
            d.p(f"{m['name']}: {m['description']}")
            rows = [[f"{m['base_label']} (IFRS 18 subtotal)", fmt(m["base_cy"]), "", "", fmt(m["base_py"])]]
            for it in m["items"]:
                rows.append([it["label"], fmt(it[CY]), fmt(it[f"tax_{CY}"]), fmt(it[f"nci_{CY}"]), fmt(it[PY])])
            rows.append([m["name"], fmt(m["mpm_cy"]), "", "", fmt(m["mpm_py"])])
            d.table(["Reconciliation", f"{rd:%Y}", "Tax effect", "NCI effect", f"{cd:%Y}"], rows,
                    [0.44, 0.14, 0.14, 0.14, 0.14], ["line"] * (len(rows) - 1) + ["total"], 1)
        nxt = 12
    else:
        nxt = 11

    d.h2(f"{nxt}. Consolidation journal entries")
    rows = []
    for jv in r.jvs[CY]:
        rows.append([f"{jv.jv_no} — {jv.title}", "", "", ""])
        for ln in jv.lines:
            rows.append([f"    {ln.code} {ln.account}", jv.standard_ref if ln is jv.lines[0] else "",
                         fmt(ln.dr) if ln.dr else "", fmt(ln.cr) if ln.cr else ""])
    sty = ["header" if not x[1] and not x[2] and not x[3] else "line" for x in rows]
    d.table(["Journal / account", "Reference", "Debit KWD", "Credit KWD"], rows, [0.5, 0.22, 0.14, 0.14], sty, 2)

    d.h2(f"{nxt + 1}. Approval of the consolidated financial statements")
    d.p(f"These consolidated financial statements were prepared by {cfg.preparer} on {datetime.now():%d %B %Y} and "
        f"are subject to approval by the Board of Directors and the Ordinary General Assembly of the shareholders.")
    return d


# ----------------------------------------------------------------------------
# Word renderer
# ----------------------------------------------------------------------------
def export_word(r: ConsolidationResult, path: str) -> str:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    d = build_document(r)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    usable = 17.0

    st = doc.styles["Normal"]
    st.font.name = "Segoe UI"
    st.font.size = Pt(9.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Segoe UI")
    for name, size, color in (("Heading 1", 15, FOREST), ("Heading 2", 11.5, PINE)):
        s = doc.styles[name]
        s.font.name = "Segoe UI"
        s.font.size = Pt(size)
        s.font.bold = True
        s.font.color.rgb = RGBColor.from_string(color)

    def shade(cell, hex_):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hex_)
        tcPr.append(shd)

    def borders(cell, top=None, bottom=None):
        tcPr = cell._tc.get_or_add_tcPr()
        b = OxmlElement("w:tcBorders")
        for edge, spec in (("top", top), ("bottom", bottom)):
            if spec:
                el = OxmlElement(f"w:{edge}")
                el.set(qn("w:val"), spec[0])
                el.set(qn("w:sz"), str(spec[1]))
                el.set(qn("w:color"), spec[2])
                b.append(el)
        tcPr.append(b)

    # footer
    fp = sec.footer.paragraphs[0]
    fp.text = f"{r.cfg.group_name} — consolidated financial statements {r.cfg.reporting_date:%d %b %Y} — {STANDARD_LABELS[r.cfg.standard]}"
    fp.runs[0].font.size = Pt(7.5)
    fp.runs[0].font.color.rgb = RGBColor.from_string("6B7772")

    for b in d.blocks:
        kind = b[0]
        if kind == "title":
            for _ in range(6):
                doc.add_paragraph()
            p = doc.add_paragraph()
            run = p.add_run(b[1])
            run.font.size, run.font.bold = Pt(26), True
            run.font.color.rgb = RGBColor.from_string(FOREST)
            p2 = doc.add_paragraph()
            r2 = p2.add_run("━" * 18)
            r2.font.color.rgb = RGBColor.from_string(BRASS)
            for line in b[2].split("\n"):
                q = doc.add_paragraph()
                rr = q.add_run(line)
                rr.font.size = Pt(12)
                rr.font.color.rgb = RGBColor.from_string(CHARCOAL)
        elif kind == "h1":
            doc.add_heading(b[1], level=1)
        elif kind == "h2":
            doc.add_heading(b[1], level=2)
        elif kind == "p":
            p = doc.add_paragraph()
            run = p.add_run(b[1])
            run.italic = b[2]
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif kind == "bullet":
            p = doc.add_paragraph(b[1], style="List Bullet")
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif kind == "pagebreak":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif kind == "table":
            headers, rows, widths, styles, numeric_from = b[1:]
            n = len(headers)
            widths = widths or [1.0 / n] * n
            t = doc.add_table(rows=1, cols=n)
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            t.autofit = False
            for i, h in enumerate(headers):
                c = t.rows[0].cells[i]
                c.width = Cm(usable * widths[i])
                c.text = ""
                run = c.paragraphs[0].add_run(h)
                run.font.bold, run.font.size = True, Pt(8.5)
                run.font.color.rgb = RGBColor(255, 255, 255)
                shade(c, PINE)
                if i >= numeric_from:
                    c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            for row, style in zip(rows, styles):
                cells = t.add_row().cells
                for i, v in enumerate(row):
                    c = cells[i]
                    c.width = Cm(usable * widths[i])
                    c.text = ""
                    run = c.paragraphs[0].add_run(str(v))
                    run.font.size = Pt(8.5)
                    run.font.bold = style in ("subtotal", "total", "header")
                    if style == "header":
                        run.font.color.rgb = RGBColor.from_string(PINE)
                    if i >= numeric_from:
                        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    if style == "total":
                        shade(c, CHAMPAGNE)
                        borders(c, ("single", 6, BRASS), ("double", 6, BRASS))
                    elif style == "subtotal":
                        borders(c, ("single", 4, PINE))
                    else:
                        borders(c, None, ("single", 2, HAIRLINE))
            doc.add_paragraph()
    doc.save(path)
    return path


# ----------------------------------------------------------------------------
# PDF renderer
# ----------------------------------------------------------------------------
def export_pdf(r: ConsolidationResult, path: str) -> str:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_JUSTIFY
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                    SimpleDocTemplate, Spacer, Table, TableStyle)
    from xml.sax.saxutils import escape

    d = build_document(r)
    C = lambda h: colors.HexColor("#" + h)
    ss = getSampleStyleSheet()
    base = ParagraphStyle("b", parent=ss["Normal"], fontName="Helvetica", fontSize=8.8, leading=12,
                          textColor=C(CHARCOAL), alignment=TA_JUSTIFY, spaceAfter=5)
    ital = ParagraphStyle("i", parent=base, fontName="Helvetica-Oblique")
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18,
                        textColor=C(FOREST), spaceBefore=6, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14,
                        textColor=C(PINE), spaceBefore=10, spaceAfter=5)
    cell = ParagraphStyle("c", parent=base, fontSize=7.8, leading=9.5, alignment=0, spaceAfter=0)
    cell_b = ParagraphStyle("cb", parent=cell, fontName="Helvetica-Bold")
    cell_r = ParagraphStyle("cr", parent=cell, alignment=2)
    cell_rb = ParagraphStyle("crb", parent=cell_r, fontName="Helvetica-Bold")
    hdr = ParagraphStyle("hd", parent=cell_b, textColor=colors.white)
    hdr_r = ParagraphStyle("hdr", parent=hdr, alignment=2)
    usable = A4[0] - 3.6 * cm

    story = []
    for b in d.blocks:
        kind = b[0]
        if kind == "title":
            story.append(Spacer(1, 6 * cm))
            story.append(Paragraph(escape(b[1]), ParagraphStyle("t", parent=h1, fontSize=24, leading=30)))
            story.append(Table([[""]], colWidths=[6 * cm], rowHeights=[3],
                               style=[("BACKGROUND", (0, 0), (-1, -1), C(BRASS))]))
            story.append(Spacer(1, 0.5 * cm))
            for line in b[2].split("\n"):
                story.append(Paragraph(escape(line), ParagraphStyle("st", parent=base, fontSize=12, leading=17)))
        elif kind == "h1":
            story.append(Paragraph(escape(b[1]), h1))
        elif kind == "h2":
            story.append(Paragraph(escape(b[1]), h2))
        elif kind == "p":
            story.append(Paragraph(escape(b[1]), ital if b[2] else base))
        elif kind == "bullet":
            story.append(ListFlowable([ListItem(Paragraph(escape(b[1]), base), leftIndent=10)],
                                      bulletType="bullet", start="•", leftIndent=10))
        elif kind == "pagebreak":
            story.append(PageBreak())
        elif kind == "table":
            headers, rows, widths, styles, numeric_from = b[1:]
            n = len(headers)
            widths = widths or [1.0 / n] * n
            data = [[Paragraph(escape(h).replace("\n", "<br/>"), hdr_r if i >= numeric_from else hdr)
                     for i, h in enumerate(headers)]]
            for row, style in zip(rows, styles):
                bold = style in ("subtotal", "total", "header")
                out = []
                for i, v in enumerate(row):
                    s = (cell_rb if bold else cell_r) if i >= numeric_from else (cell_b if bold else cell)
                    txt = escape(str(v)).replace("\n", "<br/>").replace("    ", "&nbsp;&nbsp;&nbsp;&nbsp;")
                    if style == "header":
                        txt = f'<font color="#{PINE}">{txt}</font>'
                    out.append(Paragraph(txt, s))
                data.append(out)
            t = Table(data, colWidths=[usable * w for w in widths], repeatRows=1)
            cmds = [("BACKGROUND", (0, 0), (-1, 0), C(PINE)),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.25, C(HAIRLINE))]
            for i, style in enumerate(styles, start=1):
                if style == "total":
                    cmds += [("BACKGROUND", (0, i), (-1, i), C(CHAMPAGNE)),
                             ("LINEABOVE", (0, i), (-1, i), 0.8, C(BRASS)),
                             ("LINEBELOW", (0, i), (-1, i), 1.2, C(BRASS))]
                elif style == "subtotal":
                    cmds.append(("LINEABOVE", (0, i), (-1, i), 0.6, C(PINE)))
            t.setStyle(TableStyle(cmds))
            story.append(t if len(rows) > 25 else KeepTogether(t))
            story.append(Spacer(1, 8))

    def on_page(canvas, doc_):
        canvas.saveState()
        canvas.setFillColor(C(FOREST))
        canvas.rect(0, A4[1] - 0.55 * cm, A4[0], 0.55 * cm, fill=1, stroke=0)
        canvas.setFillColor(C(BRASS))
        canvas.rect(0, A4[1] - 0.62 * cm, A4[0], 0.07 * cm, fill=1, stroke=0)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(C("6B7772"))
        canvas.drawString(1.8 * cm, 1.0 * cm,
                          f"{r.cfg.group_name} — consolidated financial statements {r.cfg.reporting_date:%d %b %Y} — "
                          f"{STANDARD_LABELS[r.cfg.standard]}")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {doc_.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title=f"{r.cfg.group_name} consolidated financial statements",
                            author=r.cfg.preparer)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return path
'''

##############################################################################################################
# MODULE: export_board_ppt.py
##############################################################################################################
_MODULES['export_board_ppt'] = r'''"""
export_board_ppt.py — 10-slide native, editable Executive Board Report (python-pptx).

Nordic Forest & Brass: Deep Nordic Forest #1B3B36, Pine #2C5951, Brushed Brass #B5943B,
Champagne #F5F0E1, Crisp White #FFFFFF, Charcoal Slate #1E2423.
All tables, charts and shapes are native PowerPoint objects (fully editable).
"""
from __future__ import annotations

from datetime import datetime

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from consolidation_engine import CY, PY, ConsolidationResult, fmt
from models import BUSINESS_ACTIVITY_LABELS, IC_TYPES, STANDARD_IFRS18, STANDARD_LABELS

FOREST = RGBColor(0x1B, 0x3B, 0x36)
PINE = RGBColor(0x2C, 0x59, 0x51)
BRASS = RGBColor(0xB5, 0x94, 0x3B)
CHAMPAGNE = RGBColor(0xF5, 0xF0, 0xE1)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CHARCOAL = RGBColor(0x1E, 0x24, 0x23)
ALABASTER = RGBColor(0xF8, 0xF9, 0xF8)
HAIRLINE = RGBColor(0xDC, 0xE3, 0xE0)
MUTED = RGBColor(0x6B, 0x77, 0x72)
GOOD = RGBColor(0x1E, 0x6B, 0x3A)
BAD = RGBColor(0x9B, 0x2C, 0x1F)
FONT = "Segoe UI"
W, H = Inches(13.333), Inches(7.5)


class Deck:
    def __init__(self, r: ConsolidationResult):
        self.r = r
        self.cfg = r.cfg
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]
        self.n = 0

    # ------------------------------------------------------------- primitives
    def text(self, slide, x, y, w, h, txt, size=12, bold=False, color=CHARCOAL, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, font=FONT):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = tf.margin_right = Inches(0.05)
        lines = txt.split("\n") if isinstance(txt, str) else txt
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            run = p.add_run()
            run.text = line
            run.font.size, run.font.bold, run.font.name = Pt(size), bold, font
            run.font.color.rgb = color
        return tb

    def rect(self, slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None):
        s = slide.shapes.add_shape(shape, x, y, w, h)
        s.fill.solid()
        s.fill.fore_color.rgb = fill
        if line is None:
            s.line.fill.background()
        else:
            s.line.color.rgb = line
            s.line.width = Pt(0.75)
        s.shadow.inherit = False
        if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            s.adjustments[0] = radius
        return s

    def new_slide(self, title: str, kicker: str = ""):
        self.n += 1
        s = self.prs.slides.add_slide(self.blank)
        self.rect(s, 0, 0, W, H, WHITE)
        self.rect(s, 0, 0, W, Inches(1.0), FOREST)
        self.rect(s, 0, Inches(1.0), W, Inches(0.06), BRASS)
        self.text(s, Inches(0.5), Inches(0.12), Inches(10), Inches(0.35), kicker.upper(), 10, True, BRASS)
        self.text(s, Inches(0.5), Inches(0.38), Inches(11.5), Inches(0.6), title, 24, True, WHITE)
        self.text(s, Inches(0.5), Inches(7.08), Inches(9), Inches(0.3),
                  f"{self.cfg.group_name} • Board Report • {self.cfg.period_label} {self.cfg.financial_year} • "
                  f"{STANDARD_LABELS[self.cfg.standard]}", 8, color=MUTED)
        self.text(s, Inches(12.0), Inches(7.08), Inches(0.9), Inches(0.3), f"{self.n} / 10", 8, color=MUTED,
                  align=PP_ALIGN.RIGHT)
        return s

    def table(self, slide, x, y, w, rows, col_w=None, header=True, font=10, totals=(), row_h=0.3, numeric_from=1):
        nr, nc = len(rows), len(rows[0])
        gt = slide.shapes.add_table(nr, nc, x, y, w, Inches(row_h * nr))
        t = gt.table
        if col_w:
            for i, cw in enumerate(col_w):
                t.columns[i].width = Emu(int(w * cw))
        for ri, row in enumerate(rows):
            t.rows[ri].height = Inches(row_h)
            for ci, v in enumerate(row):
                c = t.cell(ri, ci)
                c.margin_left = c.margin_right = Inches(0.06)
                c.margin_top = c.margin_bottom = Inches(0.02)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                tf = c.text_frame
                tf.paragraphs[0].text = ""
                run = tf.paragraphs[0].add_run()
                run.text = str(v)
                run.font.size, run.font.name = Pt(font), FONT
                tf.paragraphs[0].alignment = PP_ALIGN.RIGHT if ci >= numeric_from and ri > 0 or (
                    ci >= numeric_from and header) else PP_ALIGN.LEFT
                c.fill.solid()
                if header and ri == 0:
                    c.fill.fore_color.rgb = PINE
                    run.font.bold, run.font.color.rgb = True, WHITE
                elif ri in totals:
                    c.fill.fore_color.rgb = CHAMPAGNE
                    run.font.bold, run.font.color.rgb = True, FOREST
                else:
                    c.fill.fore_color.rgb = WHITE if ri % 2 else ALABASTER
                    run.font.color.rgb = CHARCOAL
        return gt

    def _line(self, slide, x1, y1, x2, y2):
        c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
        c.line.color.rgb = BRASS
        c.line.width = Pt(1.5)
        return c

    def chart_style(self, chart, legend=True):
        chart.font.name, chart.font.size = FONT, Pt(10)
        chart.font.color.rgb = CHARCOAL
        chart.has_legend = legend
        if legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False

    def kpi(self, slide, x, y, label, value, sub, good=True):
        card = self.rect(slide, x, y, Inches(2.95), Inches(1.6), WHITE, HAIRLINE, MSO_SHAPE.ROUNDED_RECTANGLE, 0.06)
        self.rect(slide, x, y + Inches(0.18), Inches(0.07), Inches(1.24), BRASS)
        self.text(slide, x + Inches(0.22), y + Inches(0.12), Inches(2.6), Inches(0.3), label.upper(), 9, True, PINE)
        self.text(slide, x + Inches(0.22), y + Inches(0.45), Inches(2.6), Inches(0.6), value, 24, True, FOREST)
        self.text(slide, x + Inches(0.22), y + Inches(1.1), Inches(2.6), Inches(0.35), sub, 10, True,
                  GOOD if good else BAD)
        return card

    # ------------------------------------------------------------- slides
    def s1_title(self):
        self.n += 1
        s = self.prs.slides.add_slide(self.blank)
        self.rect(s, 0, 0, W, H, FOREST)
        self.rect(s, Inches(0.8), Inches(2.55), Inches(1.6), Inches(0.07), BRASS)
        self.text(s, Inches(0.8), Inches(1.6), Inches(11), Inches(0.5), "BOARD OF DIRECTORS • EXECUTIVE REPORT", 14,
                  True, BRASS)
        self.text(s, Inches(0.8), Inches(2.75), Inches(11.5), Inches(1.2), self.cfg.group_name, 40, True, WHITE)
        self.text(s, Inches(0.8), Inches(3.75), Inches(11.5), Inches(0.6),
                  f"Consolidated results — {self.cfg.period_label} {self.cfg.financial_year}", 22, False, CHAMPAGNE)
        self.text(s, Inches(0.8), Inches(4.5), Inches(11.5), Inches(1.0),
                  f"Presented under {STANDARD_LABELS[self.cfg.standard]}\nReporting date {self.cfg.reporting_date:%d %B %Y}"
                  f" • Kuwaiti Dinars • CBK closing rates", 14, False, HAIRLINE)
        self.rect(s, 0, H - Inches(0.5), W, Inches(0.5), PINE)
        self.text(s, Inches(0.8), H - Inches(0.43), Inches(11.5), Inches(0.35),
                  f"Prepared by {self.cfg.preparer} • {datetime.now():%d %B %Y} • Strictly confidential", 10,
                  False, CHAMPAGNE)

    def s2_summary(self):
        r, k = self.r, self.r.kpis
        s = self.new_slide("Executive summary", "Group performance at a glance")

        def yoy(a, b):
            if not b:
                return "n/a vs prior year", True
            ch = (a - b) / abs(b)
            return f"{'▲' if ch >= 0 else '▼'} {abs(ch):.1%} vs prior year", ch >= 0

        cards = [("Revenue", k["revenue"], k["revenue_py"]),
                 ("Operating profit", k["operating_profit"], k["operating_profit_py"]),
                 ("Profit for the period", k["net_profit"], k["net_profit_py"]),
                 ("Total equity", k["total_equity"], r.value("bs", "te", PY))]
        for i, (lbl, v, p) in enumerate(cards):
            sub, good = yoy(v, p)
            self.kpi(s, Inches(0.5 + i * 3.1), Inches(1.35), lbl, f"KWD {v / 1e6:,.2f}m", sub, good)
        self.rect(s, Inches(0.5), Inches(3.2), Inches(12.3), Inches(3.6), CHAMPAGNE, None,
                  MSO_SHAPE.ROUNDED_RECTANGLE, 0.03)
        self.text(s, Inches(0.8), Inches(3.35), Inches(11), Inches(0.4), "KEY MESSAGES FOR THE BOARD", 12, True, FOREST)
        ic = ("All intercompany balances reconciled (0.00 KWD variance)." if r.ic_reconciled else
              f"Unreconciled intercompany variances of KWD {r.ic_total_variance_kwd:,.0f} require resolution.")
        msgs = [
            f"Operating margin {k['op_margin']:.1%} and net margin {k['net_margin']:.1%}; EBITDA of KWD {k['ebitda']:,.0f}.",
            f"Profit attributable to owners of the Parent KWD {k['owners_profit']:,.0f}; non-controlling interests "
            f"KWD {k['nci_profit']:,.0f}.",
            f"Net debt KWD {k['net_debt']:,.0f}; gearing (net debt / equity) {k['gearing']:.1%}.",
            ic,
            f"Control checks: {k['checks_passed']} of {k['checks_total']} passed"
            + ("; holding structure confirmed & locked." if self.cfg.structure_locked else
               "; holding structure NOT yet confirmed."),
        ]
        self.text(s, Inches(0.8), Inches(3.85), Inches(11.8), Inches(2.8), [f"•  {m}" for m in msgs], 14,
                  False, CHARCOAL)

    def s3_structure(self):
        cfg = self.cfg
        s = self.new_slide("Group holding structure", "IFRS 10 • IFRS 11 • IAS 28")
        parent = cfg.parent
        subs = [e for e in cfg.entities if not e.is_parent]
        pw = Inches(4.2)
        px = (W - pw) // 2
        self.rect(s, px, Inches(1.35), pw, Inches(1.0), FOREST, None, MSO_SHAPE.ROUNDED_RECTANGLE, 0.1)
        self.text(s, px, Inches(1.4), pw, Inches(0.9),
                  [parent.name, f"{parent.jurisdiction} • {parent.currency} • Parent"], 13, True, WHITE,
                  PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
        n = max(1, len(subs))
        bw = min(Inches(3.6), int((W - Inches(1.0)) / n) - Inches(0.25))
        total_w = n * bw + (n - 1) * Inches(0.25)
        x0 = (W - total_w) // 2
        for i, e in enumerate(subs):
            x = x0 + i * (bw + Inches(0.25))
            y = Inches(3.2)
            full = e.is_full
            self.rect(s, x, y, bw, Inches(2.0), WHITE, BRASS if full else PINE,
                            MSO_SHAPE.ROUNDED_RECTANGLE, 0.08)
            self.rect(s, x, y, bw, Inches(0.12), BRASS if full else PINE)
            meth = ("Full consolidation (IFRS 10)" if full else
                    "Equity method (IFRS 11 / IAS 28)")
            self.text(s, x + Inches(0.1), y + Inches(0.2), bw - Inches(0.2), Inches(1.8),
                      [e.name, f"{e.jurisdiction} • {e.currency}", f"Effective interest {e.effective_pct:.2f}%",
                       f"NCI {e.nci_pct:.2f}%" if full else "No NCI (equity-accounted)", meth],
                      11, False, CHARCOAL, PP_ALIGN.CENTER)
            self._line(s, x + bw // 2, Inches(2.75), x + bw // 2, y)
        bus_y = Inches(2.75)
        self._line(s, px + pw // 2, Inches(2.35), px + pw // 2, bus_y)
        if n > 1:
            self._line(s, x0 + bw // 2, bus_y, x0 + (n - 1) * (bw + Inches(0.25)) + bw // 2, bus_y)
        so = cfg.signoff
        badge = ("HOLDING STRUCTURE CONFIRMED & LOCKED" if cfg.structure_locked else "HOLDING STRUCTURE NOT CONFIRMED")
        self.rect(s, Inches(0.5), Inches(5.6), Inches(12.3), Inches(1.2), CHAMPAGNE, None,
                  MSO_SHAPE.ROUNDED_RECTANGLE, 0.06)
        self.text(s, Inches(0.8), Inches(5.7), Inches(11.8), Inches(1.0),
                  [badge, f"Confirmed by {so.confirmed_by or '—'} ({so.role or '—'}) • {so.timestamp or '—'} • "
                          f"structure version hash {so.version_hash or '—'}"],
                  12, True, GOOD if cfg.structure_locked else BAD)

    def s4_pl(self):
        r = self.r
        s = self.new_slide("Consolidated profit or loss", "IFRS 18 categories" if self.cfg.standard == STANDARD_IFRS18
                           else "IAS 1 — by function")
        keys = ["rev", "gp", "op", "pbfit", "pbt", "np", "own", "nci"]
        rows = [["KWD", f"{self.cfg.financial_year}", f"{self.cfg.financial_year - 1}", "Change"]]
        tot = []
        for k in keys:
            l = r.line("pl", k)
            if not l:
                continue
            ch = ((l.cy - l.py) / abs(l.py)) if l.py else 0.0
            rows.append([l.label, fmt(l.cy), fmt(l.py), f"{ch:+.1%}"])
            if k in ("op", "np"):
                tot.append(len(rows) - 1)
        self.table(s, Inches(0.5), Inches(1.35), Inches(6.4), rows, [0.5, 0.18, 0.18, 0.14], totals=tot, font=11,
                   row_h=0.42)
        cd = CategoryChartData()
        cd.categories = ["Revenue", "Gross profit", "Operating profit", "Profit for the period"]
        cd.add_series(str(self.cfg.financial_year - 1), [r.value("pl", k, PY) / 1e6 for k in ("rev", "gp", "op", "np")])
        cd.add_series(str(self.cfg.financial_year), [r.value("pl", k) / 1e6 for k in ("rev", "gp", "op", "np")])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(7.2), Inches(1.3), Inches(5.7), Inches(5.5), cd)
        ch = gf.chart
        self.chart_style(ch)
        ch.has_title = True
        ch.chart_title.text_frame.text = "KWD millions"
        ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(11)
        for ser, col in zip(ch.series, (PINE, BRASS)):
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = col
        pl = ch.plots[0]
        pl.has_data_labels = True
        pl.data_labels.number_format = '0.00'
        pl.data_labels.number_format_is_linked = False
        pl.data_labels.font.size = Pt(9)
        pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
        ch.value_axis.has_major_gridlines = True
        ch.value_axis.major_gridlines.format.line.color.rgb = HAIRLINE
        ch.value_axis.tick_labels.font.size = Pt(9)

    def s5_bs(self):
        r = self.r
        s = self.new_slide("Consolidated financial position", "Assets, equity and liabilities")
        keys = ["tnca", "tca", "ta", "eqo", "ncib", "te", "tncl", "tcl", "tel"]
        rows = [["KWD", f"{self.cfg.reporting_date:%d %b %Y}", f"{self.cfg.comparative_date:%d %b %Y}"]]
        tot = []
        for k in keys:
            l = r.line("bs", k)
            rows.append([l.label.title() if l.label.isupper() else l.label, fmt(l.cy), fmt(l.py)])
            if k in ("ta", "tel"):
                tot.append(len(rows) - 1)
        self.table(s, Inches(0.5), Inches(1.35), Inches(6.4), rows, [0.52, 0.24, 0.24], totals=tot, font=11,
                   row_h=0.45)
        cd = CategoryChartData()
        items = [("PPE", "ppe"), ("Goodwill & intangibles", None), ("JVs & associates", "jv"),
                 ("Inventories", "inv"), ("Receivables", "tr"), ("Cash", "cash")]
        vals = []
        for lbl, key in items:
            if key is None:
                v = r.bal(CY, "1400") + r.bal(CY, "1450")
            else:
                v = r.value("bs", key)
            vals.append(max(v, 0) / 1e6)
        cd.categories = [i[0] for i in items]
        cd.add_series("Assets", vals)
        gf = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(7.3), Inches(1.3), Inches(5.6), Inches(5.5), cd)
        ch = gf.chart
        self.chart_style(ch)
        ch.legend.position = XL_LEGEND_POSITION.RIGHT
        palette = [FOREST, PINE, BRASS, RGBColor(0x8F, 0xA8, 0x9E), RGBColor(0xD9, 0xC6, 0x8E), CHARCOAL]
        for i, pt in enumerate(ch.series[0].points):
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = palette[i % len(palette)]
        ch.plots[0].has_data_labels = True
        ch.plots[0].data_labels.number_format = '0.0%'
        ch.plots[0].data_labels.show_percentage = True
        ch.plots[0].data_labels.show_value = False
        ch.plots[0].data_labels.font.size = Pt(9)
        ch.plots[0].data_labels.font.color.rgb = WHITE

    def s6_cf(self):
        r = self.r
        s = self.new_slide("Consolidated cash flows", "IAS 7 — indirect method")
        parts = [("Opening cash", r.value("cf", "open")), ("Operating", r.value("cf", "nop")),
                 ("Investing", r.value("cf", "ninv")), ("Financing", r.value("cf", "nfin")),
                 ("FX effect", r.value("cf", "fx")), ("Closing cash", r.value("cf", "close"))]
        # waterfall via stacked columns (invisible base)
        base, up, down, run = [], [], [], 0.0
        for i, (lbl, v) in enumerate(parts):
            if i in (0, len(parts) - 1):
                base.append(0)
                up.append(v / 1e6)
                down.append(0)
                run = v
            else:
                nxt = run + v
                base.append(min(run, nxt) / 1e6)
                up.append(v / 1e6 if v > 0 else 0)
                down.append(-v / 1e6 if v < 0 else 0)
                run = nxt
        cd = CategoryChartData()
        cd.categories = [p[0] for p in parts]
        cd.add_series("base", base)
        cd.add_series("Inflow", up)
        cd.add_series("Outflow", down)
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Inches(0.5), Inches(1.3), Inches(7.4), Inches(5.6), cd)
        ch = gf.chart
        self.chart_style(ch, legend=False)
        ch.series[0].format.fill.background()
        ch.series[1].format.fill.solid()
        ch.series[1].format.fill.fore_color.rgb = PINE
        ch.series[2].format.fill.solid()
        ch.series[2].format.fill.fore_color.rgb = BRASS
        ch.plots[0].gap_width = 60
        ch.value_axis.major_gridlines.format.line.color.rgb = HAIRLINE
        ch.value_axis.tick_labels.font.size = Pt(9)
        ch.has_title = True
        ch.chart_title.text_frame.text = "Cash bridge, KWD millions"
        ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(11)
        rows = [["KWD", f"{self.cfg.financial_year}"]]
        for k in ("cgo", "taxp", "nop", "capex", "ninv", "borr", "divp", "divn", "nfin", "net", "fx", "close"):
            l = r.line("cf", k)
            if l:
                rows.append([l.label, fmt(l.cy)])
        self.table(s, Inches(8.2), Inches(1.35), Inches(4.7), rows, [0.7, 0.3],
                   totals=[i for i, x in enumerate(rows) if x[0].startswith(("Net cash", "Cash and"))], font=9,
                   row_h=0.4)

    def s7_contribution(self):
        r = self.r
        s = self.new_slide("Contribution by entity", "Translated results before eliminations")
        c = r.notes["contribution"]
        cd = CategoryChartData()
        cd.categories = [x["entity"] for x in c]
        cd.add_series("Revenue (KWD m)", [x["revenue"] / 1e6 for x in c])
        cd.add_series("Profit (KWD m)", [x["profit"] / 1e6 for x in c])
        gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.5), Inches(1.3), Inches(7.4), Inches(5.6), cd)
        ch = gf.chart
        self.chart_style(ch)
        for ser, col in zip(ch.series, (PINE, BRASS)):
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = col
        ch.plots[0].has_data_labels = True
        ch.plots[0].data_labels.number_format = '0.00'
        ch.plots[0].data_labels.number_format_is_linked = False
        ch.plots[0].data_labels.font.size = Pt(9)
        ch.value_axis.major_gridlines.format.line.color.rgb = HAIRLINE
        ch.category_axis.tick_labels.font.size = Pt(9)
        rows = [["Entity", "Basis", "Profit KWD"]]
        for x in c:
            rows.append([x["entity"], "Full" if x["full"] else "Equity", fmt(x["profit"])])
        self.table(s, Inches(8.2), Inches(1.35), Inches(4.7), rows, [0.55, 0.17, 0.28], font=10, row_h=0.45,
                   numeric_from=2)
        nci = sum(x["nci_profit"] for x in r.notes["nci"][CY])
        eq = r.value("pl", "eq")
        self.text(s, Inches(8.2), Inches(4.2), Inches(4.7), Inches(2.2),
                  [f"Share of JV / associate results recognised: KWD {eq:,.0f}",
                   f"Profit attributable to NCI: KWD {nci:,.0f}",
                   f"Intra-group items eliminated: {sum(1 for m in r.matches if m.eliminated)} pairs"], 12, False,
                  CHARCOAL)

    def s8_ic(self):
        r = self.r
        s = self.new_slide("Intercompany reconciliation & eliminations", "IFRS 10.B86 — 100% intra-group elimination")
        ok = r.ic_reconciled
        self.rect(s, Inches(0.5), Inches(1.3), Inches(12.3), Inches(0.7), RGBColor(0xDD, 0xEF, 0xE3) if ok
                  else RGBColor(0xF8, 0xE1, 0xDC), None, MSO_SHAPE.ROUNDED_RECTANGLE, 0.15)
        self.text(s, Inches(0.7), Inches(1.35), Inches(12), Inches(0.6),
                  "ALL INTERCOMPANY BALANCES RECONCILED (0.00 KWD VARIANCE)" if ok else
                  f"UNRECONCILED INTERCOMPANY VARIANCES DETECTED — KWD {r.ic_total_variance_kwd:,.2f}",
                  16, True, GOOD if ok else BAD, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
        rows = [["Receivable / income", "Payable / expense", "Type", "Ccy", "Receivable", "Payable", "Variance", "Status"]]
        for m in r.matches[:10]:
            rows.append([self.cfg.entity_name(m.receivable_entity), self.cfg.entity_name(m.payable_entity),
                         IC_TYPES[m.ic_type][0], m.txn_currency, fmt(m.receivable_txn), fmt(m.payable_txn),
                         fmt(m.variance_txn, 2), m.status])
        self.table(s, Inches(0.5), Inches(2.2), Inches(12.3), rows, [0.18, 0.18, 0.17, 0.05, 0.11, 0.11, 0.09, 0.11],
                   font=9, row_h=0.36, numeric_from=4)
        adj = len(self.cfg.ic_adjustments)
        self.text(s, Inches(0.5), Inches(6.45), Inches(12.3), Inches(0.5),
                  f"{adj} reconciliation entr{'y' if adj == 1 else 'ies'} posted • "
                  f"{len(r.jvs[CY])} consolidation journals generated, all balanced (Dr = Cr)", 11, True, PINE)

    def s9_fx_kuwait(self):
        r = self.r
        s = self.new_slide("CBK exchange rates & Kuwait statutory deductions", "IAS 21 • Companies Law • KFAS • NLST • Zakat")
        rows = [["Ccy", "CBK fils", "Closing", "CBK date", "Average"]]
        for f in r.notes["fx"]:
            rows.append([f["currency"], f"{f['fils_cy']:,.3f}", f"{f['closing_cy']:.6f}", f["cbk_date_cy"] or "—",
                         f"{f['average_cy']:.6f}"])
        self.table(s, Inches(0.5), Inches(1.35), Inches(6.2), rows, [0.12, 0.2, 0.22, 0.24, 0.22], font=11,
                   row_h=0.45)
        self.text(s, Inches(0.5), Inches(1.45 + 0.45 * len(rows)), Inches(6.2), Inches(1.2),
                  "Official CBK closing rates (fils ÷ 1,000 = KWD per unit). Non-publishing dates roll back to the "
                  "preceding CBK business day.", 10, False, MUTED)
        k = r.notes["kuwait"].get(CY)
        rows = [["Parent Company", "KWD"]]
        tot = []
        if k:
            rows += [["Profit before KFAS, NLST & Zakat", fmt(k["base"])],
                     ["Statutory reserve transfer (10%)", fmt(k["sr_transfer"])],
                     ["KFAS (1%)", fmt(k["kfas"])], ["NLST (2.5%)", fmt(k["nlst"])], ["Zakat (1%)", fmt(k["zakat"])],
                     ["Total statutory deductions", fmt(k["total"])]]
            tot = [6]
        else:
            rows.append(["Recorded in Parent TB", "—"])
        self.table(s, Inches(7.1), Inches(1.35), Inches(5.8), rows, [0.66, 0.34], totals=tot, font=11, row_h=0.45)

    def s10_mpm_controls(self):
        r, cfg = self.r, self.cfg
        if cfg.standard == STANDARD_IFRS18:
            s = self.new_slide("Management-defined performance measures & controls", "IFRS 18.117–125")
            rows = [["Measure", f"{cfg.financial_year}", f"{cfg.financial_year - 1}", "IFRS subtotal"]]
            for m in r.notes["mpm"]:
                rows.append([m["name"], fmt(m["mpm_cy"]), fmt(m["mpm_py"]), fmt(m["base_cy"])])
            self.table(s, Inches(0.5), Inches(1.35), Inches(6.2), rows, [0.4, 0.2, 0.2, 0.2], font=11, row_h=0.45)
            self.text(s, Inches(0.5), Inches(1.5 + 0.45 * len(rows)), Inches(6.2), Inches(1.4),
                      f"Main business activity: {BUSINESS_ACTIVITY_LABELS[cfg.business_activity]}. MPMs are reconciled "
                      "to 'Operating profit / (loss)' in note 11 with income-tax and NCI effects.", 10, False, MUTED)
        else:
            s = self.new_slide("IFRS 18 readiness & control checks", "Effective 1 January 2027")
            self.text(s, Inches(0.5), Inches(1.35), Inches(6.2), Inches(4.5),
                      ["IFRS 18 replaces IAS 1 for periods beginning on or after 1 January 2027:",
                       "•  New operating / investing / financing categories in profit or loss",
                       "•  Mandatory subtotals: operating profit; profit before financing and income taxes",
                       "•  MPMs (e.g. Adjusted EBITDA) reconciled in a single audited note",
                       "•  Operating expenses by nature disclosed when presented by function",
                       f"•  Toggle the presentation standard in the app to preview the IFRS 18 view "
                       f"(operating profit KWD {r.value('pl', 'op'):,.0f})."], 12, False, CHARCOAL)
        rows = [["Control check", "Result"]]
        for c in r.checks[:13]:
            rows.append([c["name"][:58], "PASS" if c["passed"] else "FAIL"])
        gt = self.table(s, Inches(7.1), Inches(1.35), Inches(5.8), rows, [0.8, 0.2], font=9, row_h=0.36)
        for i, c in enumerate(r.checks[:13], start=1):
            run = gt.table.cell(i, 1).text_frame.paragraphs[0].runs[0]
            run.font.bold = True
            run.font.color.rgb = GOOD if c["passed"] else BAD
        self.rect(s, Inches(0.5), Inches(6.2), Inches(6.2), Inches(0.7), BRASS, None, MSO_SHAPE.ROUNDED_RECTANGLE, 0.2)
        self.text(s, Inches(0.6), Inches(6.25), Inches(6.0), Inches(0.6),
                  "Board resolution requested: approve the consolidated financial statements", 12, True, WHITE,
                  PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)

    def build(self, path: str) -> str:
        self.s1_title()
        self.s2_summary()
        self.s3_structure()
        self.s4_pl()
        self.s5_bs()
        self.s6_cf()
        self.s7_contribution()
        self.s8_ic()
        self.s9_fx_kuwait()
        self.s10_mpm_controls()
        self.prs.save(path)
        return path


def export_board_ppt(r: ConsolidationResult, path: str) -> str:
    return Deck(r).build(path)
'''

##############################################################################################################
# MODULE: reporting_pack.py
##############################################################################################################
_MODULES['reporting_pack'] = r'''"""
reporting_pack.py — One-click "Complete Reporting Pack" (xlsx + docx + pdf + pptx).
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from consolidation_engine import ConsolidationResult, run_consolidation
from models import GroupConfig


class ExportBlocked(RuntimeError):
    pass


def pack_basename(cfg: GroupConfig) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", cfg.group_name).strip("_")
    return f"{slug}_{cfg.period}{cfg.financial_year}_{cfg.standard}_{datetime.now():%Y%m%d_%H%M%S}"


def generate_pack(cfg: GroupConfig, out_dir: str | Path, result: Optional[ConsolidationResult] = None,
                  progress: Optional[Callable[[str], None]] = None, allow_unlocked: bool = False) -> dict[str, str]:
    from export_board_ppt import export_board_ppt
    from export_excel import export_excel
    from export_word_pdf import export_pdf, export_word

    say = progress or (lambda _m: None)
    if not cfg.structure_locked and not allow_unlocked:
        raise ExportBlocked("Final export is blocked: confirm & lock the holding structure first.")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    say("Running consolidation …")
    r = result or run_consolidation(cfg)
    base = out / pack_basename(cfg)
    files = {}
    say("Building formula-driven Excel workbook …")
    files["xlsx"] = export_excel(r, str(base) + "_Consolidation.xlsx")
    say("Writing Word financial statements & notes …")
    files["docx"] = export_word(r, str(base) + "_Financial_Statements.docx")
    say("Rendering PDF financial statements & notes …")
    files["pdf"] = export_pdf(r, str(base) + "_Financial_Statements.pdf")
    say("Composing Board Report deck …")
    files["pptx"] = export_board_ppt(r, str(base) + "_Board_Report.pptx")
    say("Reporting pack complete.")
    return files
'''

##############################################################################################################
# MODULE: ui_theme.py
##############################################################################################################
_MODULES['ui_theme'] = r'''"""
ui_theme.py — "Nordic Forest & Brass" design system for the Qt (PySide6) interface.

* Colour tokens, typography and the application-wide Qt Style Sheet (QSS).
* Vector icons from QtAwesome (Material Design Icons 6) rendered in the palette colours.
* An application event filter that gives every push button its icon automatically, so buttons
  created later (table cell buttons, dialogs) are styled consistently.
* Soft drop shadows for elevated surfaces (KPI tiles, dialogs).
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional

os.environ.setdefault("QT_API", "pyside6")  # QtAwesome uses QtPy — bind it to PySide6

from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QPushButton, QWidget

try:  # icons are cosmetic: the application still runs if QtAwesome is unavailable
    import qtawesome as _qta
except Exception:  # pragma: no cover
    _qta = None

# ---------------------------------------------------------------------------
# colour tokens
# ---------------------------------------------------------------------------
FOREST, PINE, BRASS, CHAMPAGNE = "#1B3B36", "#2C5951", "#B5943B", "#F5F0E1"
ALABASTER, WHITE, HAIRLINE, CHARCOAL, MUTED = "#F8F9F8", "#FFFFFF", "#DCE3E0", "#1E2423", "#6B7772"
GOOD, GOOD_BG, BAD, BAD_BG = "#1E6B3A", "#DDEFE3", "#9B2C1F", "#F8E1DC"
CANVAS = "#F3F5F4"          # workspace background, a shade below the white cards
HEAD_BG = "#EEF3F1"         # table header surface
RAIL_TEXT, RAIL_ICON = "#C9D7D1", "#8FAAA0"
BRASS_DARK, BRASS_SOFT = "#9E7F2E", "#FBF8EF"
DISABLED = "#A9B3AF"


# ---------------------------------------------------------------------------
# icons
# ---------------------------------------------------------------------------
def icon(name: str, color: str = PINE, selected: Optional[str] = None, disabled: str = DISABLED) -> QIcon:
    """Material Design icon (QtAwesome 'mdi6.*' names). Returns an empty icon if unavailable."""
    if _qta is None:
        return QIcon()
    try:
        opts = dict(color=color, color_disabled=disabled, color_active=color)
        if selected:
            opts["color_selected"] = selected
        return _qta.icon(name, **opts)
    except Exception:
        return QIcon()


def pixmap(name: str, color: str, size: int) -> QPixmap:
    ic = icon(name, color)
    return ic.pixmap(QSize(size, size)) if not ic.isNull() else QPixmap()


# Navigation rail icons (one per workspace view, in order)
NAV_ICONS = ["mdi6.tune-variant", "mdi6.sitemap-outline", "mdi6.currency-usd", "mdi6.swap-horizontal-bold",
             "mdi6.file-chart-outline"]

# Button text (prefix, '&&' collapsed) -> icon name. First match wins.
BUTTON_ICONS = [
    ("Load Balanced Demo", "mdi6.scale-balance"),
    ("Load Demo with IC", "mdi6.alert-decagram-outline"),
    ("New Blank Group", "mdi6.file-plus-outline"),
    ("Add MPM", "mdi6.plus"),
    ("Add item", "mdi6.plus"),
    ("Add Subsidiary", "mdi6.domain-plus"),
    ("Remove", "mdi6.trash-can-outline"),
    ("Restore defaults", "mdi6.restore"),
    ("Save upload templates", "mdi6.file-download-outline"),
    ("Confirm & Lock", "mdi6.lock-check-outline"),
    ("Unlock", "mdi6.lock-open-variant-outline"),
    ("Upload TB", "mdi6.table-arrow-up"),
    ("Upload IC", "mdi6.file-upload-outline"),
    ("Fetch Closing Rates", "mdi6.cloud-download-outline"),
    ("Clear override", "mdi6.eraser"),
    ("Post entry", "mdi6.check-decagram-outline"),
    ("Re-run IC check", "mdi6.refresh"),
    ("Reverse selected", "mdi6.undo-variant"),
    ("Pass Reconciliation Entry", "mdi6.pencil-plus-outline"),
    ("Browse", "mdi6.folder-search-outline"),
    ("Generate Complete Reporting Pack", "mdi6.package-variant-closed-check"),
    ("Open folder", "mdi6.folder-open-outline"),
    ("Cancel", "mdi6.close"),
    ("OK", "mdi6.check"),
    ("Save", "mdi6.content-save-outline"),
]


def button_icon_name(text: str) -> Optional[str]:
    t = text.replace("&&", "&").strip()
    for prefix, name in BUTTON_ICONS:
        if t.startswith(prefix):
            return name
    return None


def decorate_button(b: QPushButton):
    """Give a push button its palette-coloured icon (white on primary, red on danger)."""
    if b.property("_decorated") or b.objectName() in ("seg", "segL", "segR"):
        return
    name = button_icon_name(b.text())
    if not name:
        return
    obj = b.objectName()
    color = WHITE if obj == "primary" else BAD if obj == "danger" else PINE
    b.setIcon(icon(name, color, disabled="#F7F3E7" if obj == "primary" else DISABLED))
    b.setIconSize(QSize(16, 16))
    b.setProperty("_decorated", True)
    b.setCursor(Qt.PointingHandCursor)


class _ButtonDecorator(QObject):
    """Application-wide filter: decorates each QPushButton when Qt first polishes it."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Polish and isinstance(obj, QPushButton):
            decorate_button(obj)
        return False


def add_shadow(w: QWidget, blur: int = 22, dy: int = 3, alpha: int = 28):
    eff = QGraphicsDropShadowEffect(w)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    eff.setColor(QColor(27, 59, 54, alpha))
    w.setGraphicsEffect(eff)


# ---------------------------------------------------------------------------
# style sheet
# ---------------------------------------------------------------------------
_ASSET_DIR = Path(tempfile.gettempdir()) / "alkuwait_ui_assets"


def _assets() -> dict[str, str]:
    """Render small indicator images (check mark, chevrons) used by the QSS. Paths use '/'."""
    out = {}
    if _qta is None:
        return out
    try:
        _ASSET_DIR.mkdir(parents=True, exist_ok=True)
        for key, name, color, size in (("check", "mdi6.check-bold", WHITE, 14),
                                       ("chev", "mdi6.chevron-down", PINE, 16),
                                       ("chev_dis", "mdi6.chevron-down", DISABLED, 16)):
            p = _ASSET_DIR / f"{key}.png"
            pm = pixmap(name, color, size * 2)  # 2x for high-DPI screens
            if not pm.isNull() and pm.save(str(p)):
                out[key] = p.as_posix()
    except Exception:
        pass
    return out


THEME_QSS = f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif; font-size: 10pt; color: {CHARCOAL}; }}
QMainWindow, QWidget#workspace, QDialog {{ background: {CANVAS}; }}
QToolTip {{ background: {FOREST}; color: {WHITE}; border: none; padding: 6px 9px; border-radius: 6px; font-size: 9pt; }}

/* ---- navigation rail ---- */
QWidget#rail {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #1F443E, stop:1 {FOREST}); }}
QLabel#brand {{ color: {WHITE}; font-size: 13.5pt; font-weight: 700; }}
QLabel#brandSub {{ color: {BRASS}; font-size: 7.5pt; font-weight: 700; letter-spacing: 1.5px; }}
QLabel#railSection {{ color: #7F9C92; font-size: 7.5pt; font-weight: 700; letter-spacing: 1.5px; padding: 0 24px; }}
QLabel#railFoot {{ color: #7F9C92; font-size: 7.5pt; padding: 6px 24px 16px 24px; }}
QFrame#railCtx {{ background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); border-radius: 10px; }}
QLabel#ctxLabel {{ color: #7F9C92; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#ctxValue {{ color: {WHITE}; font-size: 9.5pt; font-weight: 600; }}
QLabel#ctxMeta {{ color: {RAIL_TEXT}; font-size: 8.5pt; }}
QListWidget#nav {{ background: transparent; border: none; outline: none; padding: 4px 0; }}
QListWidget#nav::item {{ color: {RAIL_TEXT}; padding: 10px 12px; margin: 2px 14px; border-radius: 8px; font-weight: 500; }}
QListWidget#nav::item:hover {{ background: rgba(255,255,255,0.07); color: {WHITE}; }}
QListWidget#nav::item:selected {{ background: {PINE}; color: {WHITE}; font-weight: 600; border-left: 3px solid {BRASS}; }}

/* ---- header ---- */
QFrame#header {{ background: {WHITE}; border-bottom: 1px solid {HAIRLINE}; }}
QLabel#crumb {{ color: {BRASS}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#pageTitle {{ font-size: 17pt; font-weight: 700; color: {FOREST}; }}
QLabel#pageSub {{ color: {MUTED}; font-size: 9pt; }}

/* ---- surfaces ---- */
QLabel#sectionTitle {{ font-size: 11pt; font-weight: 700; color: {FOREST}; }}
QLabel#hint {{ color: {MUTED}; font-size: 9pt; }}
QFrame#card {{ background: {WHITE}; border: 1px solid {HAIRLINE}; border-radius: 10px; }}
QFrame#callout {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {CHAMPAGNE}, stop:1 #FBF8EE);
                  border: 1px solid #E8DDBF; border-radius: 10px; }}
QFrame#kpi {{ background: {WHITE}; border: 1px solid {HAIRLINE}; border-radius: 12px; }}
QLabel#kpiLabel {{ color: {MUTED}; font-size: 8pt; font-weight: 700; letter-spacing: 0.8px; }}
QLabel#kpiValue {{ color: {FOREST}; font-size: 17pt; font-weight: 700; }}
QLabel#kpiUnit {{ color: {BRASS}; font-size: 8pt; font-weight: 700; }}
QLabel#kpiIcon {{ background: {CHAMPAGNE}; border-radius: 10px; }}
QGroupBox {{ background: {WHITE}; border: 1px solid {HAIRLINE}; border-radius: 10px; margin-top: 0px;
             padding: 44px 16px 16px 16px; font-size: 11pt; font-weight: 700; color: {FOREST}; }}
QGroupBox::title {{ subcontrol-origin: padding; subcontrol-position: top left; left: 18px; top: 14px; padding: 0; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}

/* ---- buttons ---- */
QPushButton {{ background: {WHITE}; border: 1px solid #CFD9D5; border-radius: 8px; padding: 7px 14px; min-height: 20px;
               font-weight: 600; color: {FOREST}; }}
QPushButton:hover {{ border-color: {BRASS}; background: {BRASS_SOFT}; }}
QPushButton:pressed {{ background: {CHAMPAGNE}; }}
QPushButton:focus {{ outline: none; }}
QPushButton:disabled {{ color: {DISABLED}; background: #F1F3F2; border-color: #E4E9E7; }}
QPushButton#primary {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #C2A24A, stop:1 {BRASS});
                       color: {WHITE}; border: 1px solid {BRASS_DARK}; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #CDAF58, stop:1 #BE9D42); }}
QPushButton#primary:pressed {{ background: {BRASS_DARK}; }}
QPushButton#primary:disabled {{ background: #DCD2B2; color: #F7F3E7; border-color: #DCD2B2; }}
QPushButton#danger {{ color: {BAD}; }}
QPushButton#danger:hover {{ border-color: {BAD}; background: #FDF3F1; }}
QPushButton#segL, QPushButton#segR, QPushButton#seg {{ background: transparent; border: none; border-radius: 15px;
               padding: 6px 16px; color: {PINE}; font-weight: 600; }}
QPushButton#segL:hover, QPushButton#segR:hover {{ background: rgba(44,89,81,0.08); }}
QPushButton#segL:checked, QPushButton#segR:checked, QPushButton#seg:checked {{ background: {FOREST}; color: {WHITE}; }}
QWidget#segTrack {{ background: #E9EFEC; border-radius: 18px; }}

/* ---- inputs ---- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {{ background: {WHITE}; border: 1px solid #CFD9D5; border-radius: 8px;
               padding: 6px 10px; min-height: 20px; selection-background-color: {CHAMPAGNE}; selection-color: {CHARCOAL}; }}
QPlainTextEdit, QTextEdit {{ background: {WHITE}; border: 1px solid #CFD9D5; border-radius: 8px; padding: 6px 8px;
               selection-background-color: {CHAMPAGNE}; selection-color: {CHARCOAL}; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: #B7C5BF; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
               border: 1px solid {BRASS}; background: #FFFEFA; }}
QLineEdit:read-only {{ background: #F6F8F7; color: {MUTED}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ background: #F1F3F2; color: {DISABLED}; }}
QComboBox::drop-down {{ border: none; width: 26px; subcontrol-position: center right; }}
QComboBox QAbstractItemView {{ background: {WHITE}; border: 1px solid {HAIRLINE}; border-radius: 8px; padding: 4px;
               selection-background-color: {CHAMPAGNE}; selection-color: {FOREST}; outline: none; }}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 2px 8px; border-radius: 6px; }}

/* ---- tables & trees ---- */
QTableWidget, QTableView, QTreeWidget, QListWidget {{ background: {WHITE}; border: 1px solid {HAIRLINE}; border-radius: 10px;
               gridline-color: #EDF1EF; alternate-background-color: #FAFBFA; selection-background-color: {CHAMPAGNE};
               selection-color: {CHARCOAL}; outline: none; }}
QTableView::item, QTreeView::item {{ padding: 0 6px; }}
QTableView::item:hover, QTreeView::item:hover {{ background: #F3F7F5; }}
QTableView::item:selected, QTreeView::item:selected {{ background: {CHAMPAGNE}; color: {CHARCOAL}; }}
QHeaderView {{ background: {HEAD_BG}; border: none; border-top-left-radius: 10px; border-top-right-radius: 10px; }}
QHeaderView::section {{ background: {HEAD_BG}; color: {PINE}; padding: 8px 8px; border: none;
               border-bottom: 1px solid #CFDAD5; border-right: 1px solid #E2E9E6; font-weight: 700; font-size: 8.5pt; }}
QHeaderView::section:first {{ border-top-left-radius: 10px; }}
QTableCornerButton::section {{ background: {HEAD_BG}; border: none; }}

/* ---- widgets embedded in table cells ---- */
QTableView QComboBox {{ padding: 2px 6px; border-radius: 6px; min-height: 18px; }}
QTableView QComboBox::drop-down {{ width: 18px; }}
QTableView QPushButton {{ padding: 3px 10px; border-radius: 6px; min-height: 18px; }}
QTableView QLabel {{ margin: 3px 6px; }}

/* ---- tabs (pill style) ---- */
QTabWidget::pane {{ border: 1px solid {HAIRLINE}; border-radius: 10px; background: {WHITE}; top: 8px; }}
QTabWidget::tab-bar {{ left: 0px; }}
QTabBar::tab {{ background: transparent; padding: 7px 16px; margin-right: 6px; color: {MUTED}; border-radius: 15px;
               font-weight: 600; border: 1px solid transparent; }}
QTabBar::tab:hover {{ color: {FOREST}; background: #E7EEEB; }}
QTabBar::tab:selected {{ color: {WHITE}; background: {FOREST}; }}

/* ---- scroll bars (slim) ---- */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C5D1CC; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {PINE}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C5D1CC; border-radius: 3px; min-width: 30px; }}
QScrollBar::handle:horizontal:hover {{ background: {PINE}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

/* ---- misc ---- */
QProgressBar {{ border: none; border-radius: 3px; background: #E3EAE7; text-align: center; max-height: 6px; color: transparent; }}
QProgressBar::chunk {{ background: {BRASS}; border-radius: 3px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; }}
QCheckBox::indicator:unchecked {{ background: {WHITE}; border: 1px solid #B7C5BF; }}
QCheckBox::indicator:unchecked:hover {{ border-color: {BRASS}; }}
QCheckBox::indicator:checked {{ background: {BRASS}; border: 1px solid {BRASS_DARK}; }}
QMessageBox QLabel {{ font-size: 10pt; }}

QLabel#toast {{ background: {FOREST}; color: {WHITE}; border-left: 4px solid {BRASS}; border-radius: 10px;
               padding: 12px 18px; font-size: 9.5pt; font-weight: 600; }}

/* ---- status pills, chips and banners ---- */
QLabel[badge="ok"] {{ background: {GOOD_BG}; color: {GOOD}; border: none; border-radius: 11px; padding: 3px 11px; font-weight: 700; font-size: 8.5pt; }}
QLabel[badge="bad"] {{ background: {BAD_BG}; color: {BAD}; border: none; border-radius: 11px; padding: 3px 11px; font-weight: 700; font-size: 8.5pt; }}
QLabel[badge="brass"] {{ background: {CHAMPAGNE}; color: #7A6223; border: none; border-radius: 11px; padding: 3px 11px; font-weight: 700; font-size: 8.5pt; }}
QLabel[badge="neutral"] {{ background: #EEF2F0; color: {MUTED}; border: none; border-radius: 11px; padding: 3px 11px; font-weight: 700; font-size: 8.5pt; }}
QLabel[chip="ok"] {{ background: {GOOD_BG}; color: {GOOD}; border-radius: 10px; padding: 4px 12px; font-weight: 700; font-size: 8.5pt; }}
QLabel[chip="bad"] {{ background: {BAD_BG}; color: {BAD}; border-radius: 10px; padding: 4px 12px; font-weight: 700; font-size: 8.5pt; }}
QLabel[chip="brass"] {{ background: {CHAMPAGNE}; color: #7A6223; border-radius: 10px; padding: 4px 12px; font-weight: 700; font-size: 8.5pt; }}
QLabel[chip="neutral"] {{ background: #EEF2F0; color: {MUTED}; border-radius: 10px; padding: 4px 12px; font-weight: 700; font-size: 8.5pt; }}
QLabel[banner="ok"] {{ background: {GOOD_BG}; color: {GOOD}; border: 1px solid #B9DCC4; border-left: 5px solid {GOOD}; border-radius: 10px; padding: 12px 16px; font-size: 12pt; font-weight: 800; }}
QLabel[banner="bad"] {{ background: {BAD_BG}; color: {BAD}; border: 1px solid #EBC3BA; border-left: 5px solid {BAD}; border-radius: 10px; padding: 12px 16px; font-size: 12pt; font-weight: 800; }}
QLabel[banner="lock"] {{ background: {CHAMPAGNE}; color: {GOOD}; border: 1px solid {BRASS}; border-left: 5px solid {BRASS}; border-radius: 10px; padding: 10px 14px; font-size: 11pt; font-weight: 800; }}
QLabel[banner="unlock"] {{ background: #F1F4F3; color: {MUTED}; border: 1px dashed #B8C4BF; border-radius: 10px; padding: 10px 14px; font-size: 10.5pt; font-weight: 700; }}
"""


def theme_qss() -> str:
    """Full style sheet including the rendered indicator images (check mark, combo chevron)."""
    a = _assets()
    extra = ""
    if "check" in a:
        extra += f'QCheckBox::indicator:checked {{ image: url("{a["check"]}"); }}\n'
    if "chev" in a:
        extra += (f'QComboBox::down-arrow {{ image: url("{a["chev"]}"); width: 14px; height: 14px; }}\n'
                  f'QComboBox::down-arrow:disabled {{ image: url("{a.get("chev_dis", a["chev"])}"); }}\n')
    return THEME_QSS + extra


def apply_theme(app: QApplication):
    """Apply palette, style sheet and the automatic button-icon decorator to the application."""
    app.setStyle("Fusion")
    pal = app.palette()
    for role, col in ((QPalette.Window, CANVAS), (QPalette.Base, WHITE), (QPalette.AlternateBase, "#FAFBFA"),
                      (QPalette.Highlight, CHAMPAGNE), (QPalette.HighlightedText, CHARCOAL),
                      (QPalette.Text, CHARCOAL), (QPalette.WindowText, CHARCOAL), (QPalette.Button, WHITE),
                      (QPalette.ButtonText, FOREST), (QPalette.ToolTipBase, FOREST), (QPalette.ToolTipText, WHITE)):
        pal.setColor(role, QColor(col))
    app.setPalette(pal)
    app.setStyleSheet(theme_qss())
    if not getattr(app, "_ak_decorator", None):
        app._ak_decorator = _ButtonDecorator(app)
        app.installEventFilter(app._ak_decorator)
'''

##############################################################################################################
# MODULE: ui_main.py
##############################################################################################################
_MODULES['ui_main'] = r'''"""
ui_main.py — Enterprise PySide6 desktop interface ("Nordic Forest & Brass").

Layout: Deep Nordic Forest navigation rail • top status header (IAS 1 / IFRS 18 toggle + live
status badges) • five workspace views:
  1. Reporting Setup & Presentation Standard (IFRS 18 business activity + MPM editor)
  2. Entities & Holding Structure (ownership tiers, uploads, hierarchy tree, Confirm & Lock gate)
  3. CBK Closing Rate Console (QThread fetch, rollback, fils→KWD, manual overrides)
  4. Intercompany Reconciliation & Adjustment Workbench (live status, Pass Reconciliation Entry)
  5. Live Preview & One-Click Reporting Pack export (QThread)
"""
from __future__ import annotations

import copy
from datetime import datetime
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QScrollArea, QSpinBox, QSplitter, QStackedWidget,
                               QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from cbk_fx_service import CBKFxService, is_cbk_non_publishing_day
from consolidation_engine import (CY, ConsolidationResult, fmt, make_adjustment, run_consolidation,
                                  suggest_adjustment, validate_structure)
from demo_data import build_demo
from importers import ImportErrorList, parse_ic_statement, parse_trial_balance, write_templates
from models import (ADJUSTMENT_REASONS, BUSINESS_ACTIVITY_LABELS, COA, EQUITY_METHODS, IC_TYPES, METHOD_ASSOCIATE,
                    METHOD_FULL_100, METHOD_FULL_NCI, METHOD_JV, METHOD_LABELS, METHOD_PARENT, PERIODS,
                    STANDARD_IAS1, STANDARD_IFRS18, SUPPORTED_CURRENCIES, Entity,
                    GroupConfig, HoldingSignoff, MPMAdjustment, MPMDefinition, default_mpms, new_entity_id)
from reporting_pack import generate_pack
from state_store import StateStore

from ui_theme import (BAD, BAD_BG, BRASS, CHAMPAGNE, GOOD, GOOD_BG, NAV_ICONS, PINE, THEME_QSS, WHITE, add_shadow,
                      apply_theme, icon, pixmap)

__all__ = ["MainWindow", "run_app", "THEME_QSS", "tabular_font", "apply_theme"]


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def tabular_font(bold: bool = False, size: float = 9.5) -> QFont:
    f = QFont("Segoe UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    try:  # Qt ≥ 6.7: OpenType tabular numerals
        f.setFeature(QFont.Tag("tnum"), 1)
    except Exception:
        pass
    return f


def set_badge(label: QLabel, text: str, kind: str, prop: str = "badge"):
    label.setText(text)
    label.setProperty(prop, kind)
    label.style().unpolish(label)
    label.style().polish(label)


def num_item(v: Optional[float], dp: int = 0, bold=False, fill: Optional[str] = None, color: Optional[str] = None,
             editable=False) -> QTableWidgetItem:
    it = QTableWidgetItem(fmt(v, dp) if isinstance(v, (int, float)) or v is None else str(v))
    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    it.setFont(tabular_font(bold))
    if fill:
        it.setBackground(QBrush(QColor(fill)))
    if color:
        it.setForeground(QBrush(QColor(color)))
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


def text_item(t: str, bold=False, fill=None, color=None, editable=False) -> QTableWidgetItem:
    it = QTableWidgetItem(t)
    f = tabular_font(bold)
    it.setFont(f)
    if fill:
        it.setBackground(QBrush(QColor(fill)))
    if color:
        it.setForeground(QBrush(QColor(color)))
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    return it


def card(parent=None, name="card") -> QFrame:
    f = QFrame(parent)
    f.setObjectName(name)
    return f


def section_title(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("sectionTitle")
    return l


def hint(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("hint")
    l.setWordWrap(True)
    return l


def setup_table(t: QTableWidget, headers: list[str], stretch_col: Optional[int] = 0):
    t.setColumnCount(len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.horizontalHeader().setHighlightSections(False)
    t.verticalHeader().setDefaultSectionSize(30)
    if stretch_col is not None:
        t.horizontalHeader().setSectionResizeMode(stretch_col, QHeaderView.Stretch)


# ----------------------------------------------------------------------------
# background workers
# ----------------------------------------------------------------------------
class FetchRatesWorker(QThread):
    progress = Signal(str)
    done = Signal(dict, list)

    def __init__(self, cfg: GroupConfig, db_path: str, offline: bool):
        super().__init__()
        self.currencies = sorted({e.currency for e in cfg.entities})
        self.reporting_date, self.comparative_date = cfg.reporting_date, cfg.comparative_date
        self.existing = copy.deepcopy(cfg.fx_rates)
        self.db_path, self.offline = db_path, offline

    def run(self):
        store = StateStore(self.db_path)  # thread-local connection
        try:
            svc = CBKFxService(store)
            rates, errors = svc.fetch_group_rates(self.currencies, self.reporting_date, self.comparative_date,
                                                  self.existing, self.offline, self.progress.emit)
            self.done.emit(rates, errors)
        except Exception as exc:
            self.done.emit({}, [str(exc)])
        finally:
            store.close()


class ExportWorker(QThread):
    progress = Signal(str)
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, cfg: GroupConfig, out_dir: str):
        super().__init__()
        self.cfg = copy.deepcopy(cfg)
        self.out_dir = out_dir

    def run(self):
        try:
            files = generate_pack(self.cfg, self.out_dir, progress=self.progress.emit)
            self.done.emit(files)
        except Exception as exc:
            self.failed.emit(str(exc))


# ----------------------------------------------------------------------------
# header widgets
# ----------------------------------------------------------------------------
class StandardToggle(QWidget):
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("segTrack")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.b1 = QPushButton("IAS 1  (Current)")
        self.b1.setObjectName("segL")
        self.b2 = QPushButton("IFRS 18  (New)")
        self.b2.setObjectName("segR")
        self.grp = QButtonGroup(self)
        for b in (self.b1, self.b2):
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.grp.addButton(b)
            lay.addWidget(b)
        self.b1.setToolTip("IAS 1 Presentation of Financial Statements — function P&L, goodwill within intangibles")
        self.b2.setToolTip("IFRS 18 Presentation and Disclosure in Financial Statements — mandatory for annual "
                           "periods beginning on or after 1 January 2027; early adoption permitted")
        self.b1.clicked.connect(lambda: self.changed.emit(STANDARD_IAS1))
        self.b2.clicked.connect(lambda: self.changed.emit(STANDARD_IFRS18))

    def set_standard(self, s: str):
        (self.b2 if s == STANDARD_IFRS18 else self.b1).setChecked(True)


# ----------------------------------------------------------------------------
# Page 1 — Reporting Setup
# ----------------------------------------------------------------------------
class SetupPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("workspace")
        scroll.setWidget(body)
        outer.addWidget(scroll)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(16)

        # demo presets
        demo = card(name="callout")
        dl = QHBoxLayout(demo)
        dl.setContentsMargins(16, 12, 16, 12)
        demo_lbl = QLabel("<b>Built-in demo presets</b> — Kuwait Parent (KWD), 100% UAE subsidiary (AED), "
                          "70% South Africa subsidiary (ZAR), 50% UK joint venture (GBP)")
        demo_lbl.setWordWrap(True)
        dl.addWidget(demo_lbl, 1)
        b1 = QPushButton("Load Balanced Demo")
        b2 = QPushButton("Load Demo with IC Cut-Off Mismatch")
        b3 = QPushButton("New Blank Group")
        b1.clicked.connect(lambda: self.main.load_config(build_demo(False)))
        b2.clicked.connect(lambda: self.main.load_config(build_demo(True)))
        b3.clicked.connect(self.main.new_blank_group)
        for b in (b1, b2, b3):
            dl.addWidget(b)
        lay.addWidget(demo)

        grid = QHBoxLayout()
        grid.setSpacing(16)
        lay.addLayout(grid)

        # reporting entity
        g1 = QGroupBox("Reporting entity && period")
        f = QFormLayout(g1)
        f.setLabelAlignment(Qt.AlignRight)
        f.setVerticalSpacing(10)
        self.group_name = QLineEdit()
        self.parent_name = QLineEdit()
        self.currency = QComboBox()
        self.currency.addItem("KWD — Kuwaiti Dinar")
        self.currency.setEnabled(False)
        self.year = QSpinBox()
        self.year.setRange(2015, 2040)
        self.year.setButtonSymbols(QSpinBox.NoButtons)
        self.period = QComboBox()
        for k, (lbl, _) in PERIODS.items():
            self.period.addItem(lbl, k)
        self.preparer = QLineEdit()
        self.levies = QCheckBox("Compute KFAS 1%, NLST 2.5%, Zakat 1% and 10% statutory reserve for the Parent")
        self.mapping = QLabel()
        self.mapping.setWordWrap(True)
        self.mapping.setObjectName("hint")
        f.addRow("Group name", self.group_name)
        f.addRow("Parent company", self.parent_name)
        f.addRow("Reporting currency", self.currency)
        f.addRow("Financial year", self.year)
        f.addRow("Period type", self.period)
        f.addRow("Preparer", self.preparer)
        f.addRow("", self.levies)
        f.addRow("Comparatives", self.mapping)
        grid.addWidget(g1, 1)

        # presentation standard
        g2 = QGroupBox("Presentation standard")
        v2 = QVBoxLayout(g2)
        self.std_toggle = StandardToggle()
        v2.addWidget(self.std_toggle, 0, Qt.AlignLeft)
        self.std_text = hint("")
        v2.addWidget(self.std_text)
        self.biz_box = QWidget()
        bf = QFormLayout(self.biz_box)
        bf.setContentsMargins(0, 8, 0, 0)
        self.biz = QComboBox()
        for k, lbl in BUSINESS_ACTIVITY_LABELS.items():
            self.biz.addItem(lbl, k)
        bf.addRow("Main business activity", self.biz)
        bf.addRow("", hint("Determines whether income from investments and financing is classified in the "
                           "operating category (IFRS 18.49–58)."))
        v2.addWidget(self.biz_box)
        v2.addStretch(1)
        grid.addWidget(g2, 1)

        # MPM editor
        self.mpm_box = QGroupBox("Management-defined performance measures (IFRS 18.117–125)")
        mv = QVBoxLayout(self.mpm_box)
        mv.addWidget(hint("Each MPM is reconciled to 'Operating profit / (loss)'. Adjustments add back the consolidated "
                          "balance of the listed GL accounts plus any fixed management adjustment; the income-tax "
                          "and NCI effects of each reconciling item are disclosed."))
        top = QHBoxLayout()
        self.mpm_list = QTableWidget()
        setup_table(self.mpm_list, ["Measure", "Description", "Enabled"], 1)
        self.mpm_list.setMaximumHeight(150)
        self.mpm_list.setColumnWidth(0, 220)
        self.mpm_list.setSelectionMode(QAbstractItemView.SingleSelection)
        top.addWidget(self.mpm_list, 1)
        bcol = QVBoxLayout()
        add_m = QPushButton("Add MPM")
        del_m = QPushButton("Remove MPM")
        rst = QPushButton("Restore defaults")
        add_m.clicked.connect(self.add_mpm)
        del_m.clicked.connect(self.del_mpm)
        rst.clicked.connect(self.reset_mpms)
        for b in (add_m, del_m, rst):
            bcol.addWidget(b)
        bcol.addStretch(1)
        top.addLayout(bcol)
        mv.addLayout(top)
        mv.addWidget(section_title("Reconciling items for the selected measure"))
        bot = QHBoxLayout()
        self.adj_table = QTableWidget()
        setup_table(self.adj_table, ["Reconciling item", "GL account codes (comma-separated)", "Fixed amount KWD",
                                     "Tax rate %"], 0)
        self.adj_table.setMinimumHeight(170)
        for i, w in ((1, 260), (2, 150), (3, 100)):
            self.adj_table.setColumnWidth(i, w)
        bot.addWidget(self.adj_table, 1)
        bc2 = QVBoxLayout()
        add_a = QPushButton("Add item")
        del_a = QPushButton("Remove item")
        add_a.clicked.connect(self.add_adj)
        del_a.clicked.connect(self.del_adj)
        bc2.addWidget(add_a)
        bc2.addWidget(del_a)
        bc2.addStretch(1)
        bot.addLayout(bc2)
        mv.addLayout(bot)
        self.mpm_result = hint("")
        mv.addWidget(self.mpm_result)
        lay.addWidget(self.mpm_box)
        lay.addStretch(1)

        # signals
        for w in (self.group_name, self.parent_name, self.preparer):
            w.textEdited.connect(self.on_edit)
        self.year.valueChanged.connect(self.on_edit)
        self.period.currentIndexChanged.connect(self.on_edit)
        self.levies.toggled.connect(self.on_edit)
        self.biz.currentIndexChanged.connect(self.on_edit)
        self.std_toggle.changed.connect(self.main.set_standard)
        self.mpm_list.itemSelectionChanged.connect(self.load_adjustments)
        self.mpm_list.itemChanged.connect(self.on_mpm_edit)
        self.adj_table.itemChanged.connect(self.on_adj_edit)

    # -------------------------------------------------------------
    def load(self):
        cfg = self.main.cfg
        self._loading = True
        self.group_name.setText(cfg.group_name)
        self.parent_name.setText(cfg.parent_name)
        self.year.setValue(cfg.financial_year)
        self.period.setCurrentIndex(max(0, self.period.findData(cfg.period)))
        self.preparer.setText(cfg.preparer)
        self.levies.setChecked(cfg.auto_kuwait_levies)
        self.biz.setCurrentIndex(max(0, self.biz.findData(cfg.business_activity)))
        self.std_toggle.set_standard(cfg.standard)
        self.mpm_list.setRowCount(0)
        for m in cfg.mpms:
            self._append_mpm_row(m)
        self._loading = False
        if cfg.mpms:
            self.mpm_list.selectRow(0)
        self.load_adjustments()
        self.update_standard_view()

    def update_standard_view(self):
        cfg = self.main.cfg
        ifrs18 = cfg.standard == STANDARD_IFRS18
        self.biz_box.setVisible(ifrs18)
        self.mpm_box.setVisible(ifrs18)
        self.std_toggle.set_standard(cfg.standard)
        if ifrs18:
            early = cfg.financial_year < 2027
            self.std_text.setText(
                "IFRS 18 — five categories (operating, investing, financing, income taxes, discontinued operations), "
                "mandatory subtotals 'Operating profit / (loss)' and 'Profit / (loss) before financing and income "
                "taxes', goodwill presented separately, IAS 7 cash flow from operating profit, operating expenses by "
                "nature and MPM reconciliation notes. " +
                ("Early adoption: FY%d precedes the 1 January 2027 effective date." % cfg.financial_year if early
                 else "Mandatory for this period."))
        else:
            self.std_text.setText(
                "IAS 1 — function-based P&L (gross profit → operating profit → finance costs → profit before tax → "
                "net profit), goodwill within intangible assets, IAS 7 indirect cash flow from profit before tax.")
        rd, cd = cfg.reporting_date, cfg.comparative_date
        self.mapping.setText(
            f"Reporting date <b>{rd:%d %b %Y}</b> ({rd:%A}) • comparative statement of financial position and cash-flow "
            f"opening balances <b>{cd:%d %b %Y}</b> • profit or loss comparative: the {'year' if cfg.period == 'FY' else 'period'} "
            f"ended {cd:%d %b %Y}" + (" — CBK does not publish on this date; rates roll back to the preceding business day."
                                     if is_cbk_non_publishing_day(rd) else ""))
        r = self.main.result
        if r and ifrs18 and r.notes.get("mpm"):
            self.mpm_result.setText("  •  ".join(f"<b>{m['name']}</b>: KWD {m['mpm_cy']:,.0f}" for m in r.notes["mpm"]))

    def on_edit(self, *_):
        if self._loading:
            return
        cfg = self.main.cfg
        cfg.group_name = self.group_name.text().strip() or cfg.group_name
        cfg.parent_name = self.parent_name.text().strip() or cfg.parent_name
        if cfg.parent:
            cfg.parent.name = cfg.parent_name if not self.main.cfg.structure_locked else cfg.parent.name
        cfg.financial_year = self.year.value()
        cfg.period = self.period.currentData()
        cfg.preparer = self.preparer.text().strip() or cfg.preparer
        cfg.auto_kuwait_levies = self.levies.isChecked()
        cfg.business_activity = self.biz.currentData()
        self.update_standard_view()
        self.main.schedule_refresh()

    # ---- MPMs
    def _append_mpm_row(self, m: MPMDefinition):
        r = self.mpm_list.rowCount()
        self.mpm_list.insertRow(r)
        self.mpm_list.setItem(r, 0, text_item(m.name, True, editable=True))
        self.mpm_list.setItem(r, 1, text_item(m.description, editable=True))
        chk = QTableWidgetItem()
        chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        chk.setCheckState(Qt.Checked if m.enabled else Qt.Unchecked)
        self.mpm_list.setItem(r, 2, chk)

    def current_mpm(self) -> Optional[MPMDefinition]:
        r = self.mpm_list.currentRow()
        if 0 <= r < len(self.main.cfg.mpms):
            return self.main.cfg.mpms[r]
        return None

    def on_mpm_edit(self, item: QTableWidgetItem):
        if self._loading:
            return
        r = item.row()
        if r >= len(self.main.cfg.mpms):
            return
        m = self.main.cfg.mpms[r]
        if item.column() == 0:
            m.name = item.text().strip() or m.name
        elif item.column() == 1:
            m.description = item.text().strip()
        else:
            m.enabled = item.checkState() == Qt.Checked
        self.main.schedule_refresh()

    def load_adjustments(self):
        self._loading = True
        self.adj_table.setRowCount(0)
        m = self.current_mpm()
        if m:
            for a in m.adjustments:
                r = self.adj_table.rowCount()
                self.adj_table.insertRow(r)
                self.adj_table.setItem(r, 0, text_item(a.label, editable=True))
                self.adj_table.setItem(r, 1, text_item(", ".join(a.codes), editable=True))
                self.adj_table.setItem(r, 2, num_item(a.fixed_amount, editable=True))
                self.adj_table.setItem(r, 3, num_item(a.tax_rate, 2, editable=True))
        self._loading = False

    def on_adj_edit(self, item: QTableWidgetItem):
        if self._loading:
            return
        m = self.current_mpm()
        if not m or item.row() >= len(m.adjustments):
            return
        a = m.adjustments[item.row()]
        txt = item.text().strip()
        try:
            if item.column() == 0:
                a.label = txt or a.label
            elif item.column() == 1:
                codes = [c.strip() for c in txt.replace(";", ",").split(",") if c.strip()]
                bad = [c for c in codes if c not in COA]
                if bad:
                    raise ValueError(f"Unknown GL account(s): {', '.join(bad)}")
                a.codes = codes
            elif item.column() == 2:
                a.fixed_amount = float(txt.replace(",", "").replace("(", "-").replace(")", "") or 0)
            elif item.column() == 3:
                a.tax_rate = float(txt.replace("%", "") or 0)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid MPM adjustment", str(exc))
            QTimer.singleShot(0, self.load_adjustments)
            return
        self.main.schedule_refresh()

    def add_mpm(self):
        m = MPMDefinition("New measure", "Describe why this measure is useful to users.", "OPERATING_PROFIT", [])
        self.main.cfg.mpms.append(m)
        self._loading = True
        self._append_mpm_row(m)
        self._loading = False
        self.mpm_list.selectRow(self.mpm_list.rowCount() - 1)
        self.main.schedule_refresh()

    def del_mpm(self):
        r = self.mpm_list.currentRow()
        if 0 <= r < len(self.main.cfg.mpms):
            del self.main.cfg.mpms[r]
            self.load()
            self.main.schedule_refresh()

    def reset_mpms(self):
        self.main.cfg.mpms = default_mpms()
        self.load()
        self.main.schedule_refresh()

    def add_adj(self):
        m = self.current_mpm()
        if m:
            m.adjustments.append(MPMAdjustment("New reconciling item", [], 0.0, 0.0))
            self.load_adjustments()
            self.main.schedule_refresh()

    def del_adj(self):
        m = self.current_mpm()
        r = self.adj_table.currentRow()
        if m and 0 <= r < len(m.adjustments):
            del m.adjustments[r]
            self.load_adjustments()
            self.main.schedule_refresh()


# ----------------------------------------------------------------------------
# Holding structure confirmation dialog
# ----------------------------------------------------------------------------
class StructureConfirmDialog(QDialog):
    def __init__(self, main: "MainWindow", warnings: list[str]):
        super().__init__(main)
        self.main = main
        cfg = main.cfg
        self.setWindowTitle("Confirm & Lock Holding Structure")
        self.resize(900, 620)
        v = QVBoxLayout(self)
        v.setSpacing(12)
        title = QLabel("Review and sign off the group holding structure")
        title.setObjectName("pageTitle")
        v.addWidget(title)
        v.addWidget(hint("Confirming records your sign-off of ownership percentages, NCI splits and the IFRS 10 / "
                         "IFRS 11 / IAS 28 classification of every entity. Ownership fields are locked during "
                         "consolidation; unlocking later resets this confirmation and flags eliminations for re-run."))
        t = QTableWidget()
        setup_table(t, ["Entity", "Held by", "Ccy", "Direct %", "Effective %", "NCI %", "IFRS treatment"], 6)
        for e in cfg.entities:
            r = t.rowCount()
            t.insertRow(r)
            t.setItem(r, 0, text_item(e.name, e.is_parent))
            t.setItem(r, 1, text_item(cfg.entity_name(e.parent_id) if e.parent_id else "—"))
            t.setItem(r, 2, text_item(e.currency))
            t.setItem(r, 3, num_item(e.direct_pct, 2))
            t.setItem(r, 4, num_item(e.effective_pct, 2))
            t.setItem(r, 5, num_item(e.nci_pct, 2))
            t.setItem(r, 6, text_item(METHOD_LABELS[e.method]))
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        v.addWidget(t, 1)
        if warnings:
            w = card(name="callout")
            wl = QVBoxLayout(w)
            wl.addWidget(QLabel("<b>Review points</b>"))
            for x in warnings:
                wl.addWidget(hint("•  " + x))
            v.addWidget(w)
        form = QFormLayout()
        self.by = QLineEdit(cfg.signoff.confirmed_by or cfg.preparer)
        self.role = QLineEdit(cfg.signoff.role or "Group Financial Controller")
        self.comment = QLineEdit(cfg.signoff.comment or "")
        form.addRow("Confirmed by *", self.by)
        form.addRow("Role", self.role)
        form.addRow("Comment", self.comment)
        form.addRow("Structure version hash", QLabel(f"<code>{cfg.structure_hash()}</code>"))
        v.addLayout(form)
        self.ack = QCheckBox("I have reviewed the ownership percentages, NCI splits and IFRS 10 / IFRS 11 / IAS 28 "
                             "classifications above and confirm they are complete and accurate.")
        v.addWidget(self.ack)
        bb = QDialogButtonBox()
        self.ok = QPushButton("Confirm && Lock")
        self.ok.setObjectName("primary")
        cancel = QPushButton("Cancel")
        bb.addButton(self.ok, QDialogButtonBox.AcceptRole)
        bb.addButton(cancel, QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.ack.toggled.connect(self._validate)
        self.by.textChanged.connect(self._validate)
        self._validate()

    def _validate(self, *_):
        self.ok.setEnabled(self.ack.isChecked() and bool(self.by.text().strip()))


# ----------------------------------------------------------------------------
# Page 2 — Entities & Holding Structure
# ----------------------------------------------------------------------------
COLS = ["Entity name", "Trial balance", "TB check", "IC statement", "IC lines", "Jurisdiction", "Currency",
        "Held by", "Direct %", "Effective %", "NCI %", "Holding pattern & consolidation method", "Hist. rate",
        "Cost of inv. KWD", "Share cap. at acq.", "Reserves at acq."]
C_NAME, C_TB, C_TBS, C_IC, C_ICS, C_JUR, C_CCY, C_HELD, C_DIR, C_EFF, C_NCI, C_METH, C_HIST, C_COST, C_SC, C_RES = range(16)
STRUCT_COLS = {C_NAME, C_DIR, C_EFF, C_HIST, C_COST, C_SC, C_RES}
SUB_METHODS = [METHOD_FULL_100, METHOD_FULL_NCI, METHOD_JV, METHOD_ASSOCIATE]


class EntitiesPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(12)

        bar = QHBoxLayout()
        self.add_btn = QPushButton("Add Subsidiary / Investee")
        self.add_btn.setObjectName("primary")
        self.del_btn = QPushButton("Remove selected")
        self.del_btn.setObjectName("danger")
        tmpl = QPushButton("Save upload templates…")
        self.add_btn.clicked.connect(self.add_entity)
        self.del_btn.clicked.connect(self.remove_entity)
        tmpl.clicked.connect(self.save_templates)
        bar.addWidget(self.add_btn)
        bar.addWidget(self.del_btn)
        bar.addStretch(1)
        bar.addWidget(tmpl)
        lay.addLayout(bar)

        split = QSplitter(Qt.Vertical)
        lay.addWidget(split, 1)
        self.table = QTableWidget()
        setup_table(self.table, COLS, None)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        widths = [210, 135, 120, 135, 95, 120, 90, 180, 80, 85, 70, 330, 85, 120, 120, 120]
        for i, w in enumerate(widths):
            self.table.setColumnWidth(i, w)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.itemChanged.connect(self.on_item)
        split.addWidget(self.table)

        lower = QWidget()
        ll = QHBoxLayout(lower)
        ll.setContentsMargins(0, 8, 0, 0)
        ll.setSpacing(16)
        tree_card = card()
        tl = QVBoxLayout(tree_card)
        tl.setContentsMargins(16, 14, 16, 14)
        tl.addWidget(section_title("Group ownership hierarchy"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Entity", "Ccy", "Effective voting rights", "NCI", "IFRS treatment"])
        self.tree.setColumnWidth(0, 260)
        self.tree.setColumnWidth(1, 50)
        self.tree.setColumnWidth(2, 150)
        self.tree.setColumnWidth(3, 70)
        self.tree.setAlternatingRowColors(True)
        tl.addWidget(self.tree, 1)
        ll.addWidget(tree_card, 3)

        lock_card = card()
        kl = QVBoxLayout(lock_card)
        kl.setContentsMargins(16, 14, 16, 14)
        kl.setSpacing(10)
        kl.addWidget(section_title("Holding structure confirmation"))
        self.lock_badge = QLabel()
        self.lock_badge.setAlignment(Qt.AlignCenter)
        self.lock_badge.setMinimumHeight(44)
        self.lock_badge.setWordWrap(True)
        kl.addWidget(self.lock_badge)
        self.lock_info = hint("")
        kl.addWidget(self.lock_info)
        self.confirm_btn = QPushButton("Confirm && Lock Holding Structure")
        self.confirm_btn.setObjectName("primary")
        self.confirm_btn.setMinimumHeight(40)
        self.unlock_btn = QPushButton("Unlock to Modify Structure")
        self.confirm_btn.clicked.connect(self.confirm)
        self.unlock_btn.clicked.connect(self.unlock)
        kl.addWidget(self.confirm_btn)
        kl.addWidget(self.unlock_btn)
        kl.addWidget(section_title("Sign-off audit trail"))
        self.history = QListWidget()
        self.history.setMaximumHeight(130)
        kl.addWidget(self.history)
        kl.addStretch(1)
        ll.addWidget(lock_card, 2)
        split.addWidget(lower)
        split.setSizes([360, 330])

    # -------------------------------------------------------------
    def load(self):
        cfg = self.main.cfg
        locked = cfg.structure_locked
        self._loading = True
        self.table.setRowCount(0)
        for e in cfg.entities:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self._fill_row(r, e, locked)
        self._loading = False
        self.add_btn.setEnabled(not locked)
        self.del_btn.setEnabled(not locked)
        self.refresh_status()

    def _fill_row(self, r: int, e: Entity, locked: bool):
        cfg = self.main.cfg
        struct_editable = not locked

        def it(val, col, numeric=False, dp=2, editable=True):
            item = num_item(val, dp, editable=editable) if numeric else text_item(str(val), editable=editable)
            if numeric:
                item.setText(f"{val:,.{dp}f}")
            item.setData(Qt.UserRole, e.entity_id)
            self.table.setItem(r, col, item)
            return item

        it(e.name, C_NAME, editable=struct_editable).setFont(tabular_font(e.is_parent))
        it(e.jurisdiction, C_JUR)
        ccy = QComboBox()
        ccy.addItems(SUPPORTED_CURRENCIES if e.currency in SUPPORTED_CURRENCIES else SUPPORTED_CURRENCIES + [e.currency])
        ccy.setCurrentText(e.currency)
        ccy.setEnabled(struct_editable and not e.is_parent)
        ccy.currentTextChanged.connect(lambda t, eid=e.entity_id: self.set_field(eid, "currency", t))
        self.table.setCellWidget(r, C_CCY, ccy)
        held = QComboBox()
        if e.is_parent:
            held.addItem("— (ultimate parent)", None)
            held.setEnabled(False)
        else:
            for o in cfg.entities:
                if o.entity_id != e.entity_id and o.is_full:
                    held.addItem(o.name, o.entity_id)
            held.setCurrentIndex(max(0, held.findData(e.parent_id)))
            held.setEnabled(struct_editable)
            held.currentIndexChanged.connect(lambda _i, eid=e.entity_id, w=held: self.set_field(eid, "parent_id", w.currentData()))
        self.table.setCellWidget(r, C_HELD, held)
        it(e.direct_pct, C_DIR, True, 2, struct_editable and not e.is_parent)
        it(e.effective_pct, C_EFF, True, 2, struct_editable and not e.is_parent)
        it(e.nci_pct, C_NCI, True, 2, False).setForeground(QBrush(QColor(PINE)))
        meth = QComboBox()
        if e.is_parent:
            meth.addItem(METHOD_LABELS[METHOD_PARENT], METHOD_PARENT)
            meth.setEnabled(False)
        else:
            for m in SUB_METHODS:
                meth.addItem(METHOD_LABELS[m], m)
            meth.setCurrentIndex(max(0, meth.findData(e.method)))
            meth.setEnabled(struct_editable)
            meth.currentIndexChanged.connect(lambda _i, eid=e.entity_id, w=meth: self.set_method(eid, w.currentData()))
        self.table.setCellWidget(r, C_METH, meth)
        it(e.historical_rate, C_HIST, True, 6, struct_editable and not e.is_parent)
        it(e.investment_cost_kwd, C_COST, True, 0, struct_editable and not e.is_parent)
        it(e.acq_share_capital_local, C_SC, True, 0, struct_editable and not e.is_parent)
        it(e.acq_reserves_local, C_RES, True, 0, struct_editable and not e.is_parent)
        tb_btn = QPushButton("Upload TB…")
        tb_btn.clicked.connect(lambda _=False, eid=e.entity_id: self.upload_tb(eid))
        self.table.setCellWidget(r, C_TB, tb_btn)
        ic_btn = QPushButton("Upload IC…")
        ic_btn.clicked.connect(lambda _=False, eid=e.entity_id: self.upload_ic(eid))
        self.table.setCellWidget(r, C_IC, ic_btn)
        for col in (C_TBS, C_ICS):
            lbl = QLabel()
            lbl.setAlignment(Qt.AlignCenter)
            w = QWidget()
            wl = QHBoxLayout(w)
            wl.setContentsMargins(4, 2, 4, 2)
            wl.addWidget(lbl)
            self.table.setCellWidget(r, col, w)
        self._badges(r, e)

    def _badges(self, r: int, e: Entity):
        tbw = self.table.cellWidget(r, C_TBS)
        icw = self.table.cellWidget(r, C_ICS)
        if not tbw or not icw:
            return
        tbl, icl = tbw.findChild(QLabel), icw.findChild(QLabel)
        if not e.tb:
            set_badge(tbl, "No TB", "neutral")
        else:
            dr, cr = e.tb_totals()
            if e.tb_balanced():
                set_badge(tbl, "✓ Dr = Cr", "ok")
            else:
                set_badge(tbl, f"✗ Diff {dr - cr:,.2f}", "bad")
            tbl.setToolTip(f"{e.tb_source}\nCY Dr {dr:,.2f} / Cr {cr:,.2f} {e.currency}")
        if e.ic_lines:
            set_badge(icl, f"{len(e.ic_lines)} lines", "brass")
            icl.setToolTip(e.ic_source)
        else:
            set_badge(icl, "None", "neutral")

    def refresh_status(self):
        cfg = self.main.cfg
        locked = cfg.structure_locked
        if locked:
            set_badge(self.lock_badge, "✔  HOLDING STRUCTURE CONFIRMED & LOCKED", "lock", "banner")
            so = cfg.signoff
            self.lock_info.setText(f"Confirmed by <b>{so.confirmed_by}</b> ({so.role}) on {so.timestamp}<br>"
                                   f"Structure version hash <code>{so.version_hash}</code>")
        else:
            set_badge(self.lock_badge, "HOLDING STRUCTURE NOT CONFIRMED", "unlock", "banner")
            self.lock_info.setText("Final consolidation export is blocked until the structure is confirmed."
                                   + ("<br><b style='color:#9B2C1F'>Structure changed since last sign-off — "
                                      "eliminations flagged for re-run.</b>" if cfg.needs_rerun and cfg.signoff.version_hash else ""))
        self.confirm_btn.setEnabled(not locked)
        self.unlock_btn.setEnabled(locked)
        # tree
        self.tree.clear()
        kids: dict = {}
        for e in cfg.entities:
            kids.setdefault(e.parent_id if not e.is_parent else "__root__", []).append(e)

        def add(parent_item, e: Entity):
            item = QTreeWidgetItem([e.name, e.currency, f"{e.effective_pct:.2f}%",
                                    f"{e.nci_pct:.2f}%" if e.is_full and not e.is_parent else "—",
                                    METHOD_LABELS[e.method].split(" — ")[-1] if not e.is_parent else "Parent — IFRS 10 reporting entity"])
            for c in (2, 3):
                item.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            if e.is_parent:
                f = tabular_font(True)
                item.setFont(0, f)
            if e.method in EQUITY_METHODS:
                item.setForeground(4, QBrush(QColor(BRASS)))
            if parent_item is None:
                self.tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            for c in kids.get(e.entity_id, []):
                add(item, c)

        for root in kids.get("__root__", []):
            add(None, root)
        orphans = [e for e in cfg.entities if not e.is_parent and e.parent_id not in {x.entity_id for x in cfg.entities}]
        for o in orphans:
            add(None, o)
        self.tree.expandAll()
        self.history.clear()
        for h in self.main.store.signoff_history()[:20]:
            self.history.addItem(f"{h['created_at']}  •  {h['action']}  •  {h['confirmed_by'] or ''}  •  {h['version_hash'] or ''}")
        for r in range(self.table.rowCount()):
            e = cfg.entities[r] if r < len(cfg.entities) else None
            if e:
                self._badges(r, e)

    # ---- edits
    def _entity(self, eid) -> Optional[Entity]:
        return self.main.cfg.entity(eid)

    def on_item(self, item: QTableWidgetItem):
        if self._loading:
            return
        e = self._entity(item.data(Qt.UserRole))
        if not e:
            return
        col, txt = item.column(), item.text().strip()
        try:
            if col == C_NAME:
                e.name = txt or e.name
                if e.is_parent:
                    self.main.cfg.parent_name = e.name
            elif col == C_JUR:
                e.jurisdiction = txt
            else:
                val = float(txt.replace(",", "").replace("%", "") or 0)
                if col in (C_DIR, C_EFF):
                    if not 0.0 <= val <= 100.0:
                        raise ValueError("Ownership must be between 0.00% and 100.00%")
                    if col == C_DIR:
                        e.direct_pct = val
                        holder = self._entity(e.parent_id)
                        e.effective_pct = round(val * (holder.effective_pct if holder else 100.0) / 100.0, 4)
                    else:
                        e.effective_pct = val
                elif col == C_HIST:
                    if val <= 0:
                        raise ValueError("Historical rate must be positive")
                    e.historical_rate = val
                elif col == C_COST:
                    e.investment_cost_kwd = val
                elif col == C_SC:
                    e.acq_share_capital_local = val
                elif col == C_RES:
                    e.acq_reserves_local = val
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid value", str(exc))
        if col != C_JUR:
            self.main.cfg.needs_rerun = True
        QTimer.singleShot(0, self.load)  # never rebuild the table inside its own itemChanged signal
        self.main.schedule_refresh()

    def set_field(self, eid, field_name, value):
        if self._loading:
            return
        e = self._entity(eid)
        if not e:
            return
        setattr(e, field_name, value)
        if field_name == "parent_id":
            holder = self._entity(value)
            e.effective_pct = round(e.direct_pct * (holder.effective_pct if holder else 100.0) / 100.0, 4)
        if field_name == "currency":
            fx = self.main.cfg.fx(value)
            if value != self.main.cfg.reporting_currency and fx.closing_cy not in (0, 1.0):
                e.historical_rate = fx.closing_cy
        self.main.cfg.needs_rerun = True
        QTimer.singleShot(0, self.load)
        self.main.schedule_refresh()

    def set_method(self, eid, method):
        if self._loading:
            return
        e = self._entity(eid)
        if not e:
            return
        e.method = method
        if method == METHOD_FULL_100:
            e.direct_pct = e.effective_pct = 100.0
        elif method == METHOD_FULL_NCI and not (50 < e.effective_pct < 100):
            e.direct_pct = e.effective_pct = 70.0
        elif method == METHOD_JV:
            e.direct_pct = e.effective_pct = 50.0
        elif method == METHOD_ASSOCIATE and not (20 <= e.effective_pct < 50):
            e.direct_pct = e.effective_pct = 30.0
        self.main.cfg.needs_rerun = True
        QTimer.singleShot(0, self.load)
        self.main.schedule_refresh()

    def add_entity(self):
        cfg = self.main.cfg
        p = cfg.parent
        ccy = "USD"
        e = Entity(new_entity_id(), f"New Subsidiary {len(cfg.entities)}", "", ccy, 100.0, 100.0, METHOD_FULL_100,
                   p.entity_id if p else None, False,
                   historical_rate=cfg.fx(ccy).closing_cy if cfg.fx(ccy).closing_cy not in (0, 1.0) else 0.30)
        cfg.entities.append(e)
        cfg.needs_rerun = True
        self.load()
        self.table.selectRow(self.table.rowCount() - 1)
        self.main.schedule_refresh()

    def remove_entity(self):
        r = self.table.currentRow()
        cfg = self.main.cfg
        if not (0 <= r < len(cfg.entities)):
            return
        e = cfg.entities[r]
        if e.is_parent:
            QMessageBox.information(self, "Parent entity", "The Parent entity cannot be removed.")
            return
        if QMessageBox.question(self, "Remove entity", f"Remove {e.name} and its intercompany lines from the group?") \
                != QMessageBox.Yes:
            return
        cfg.entities.remove(e)
        for o in cfg.entities:
            o.ic_lines = [l for l in o.ic_lines if l.counterparty_id != e.entity_id]
            if o.parent_id == e.entity_id:
                o.parent_id = cfg.parent.entity_id if cfg.parent else None
        cfg.ic_adjustments = [a for a in cfg.ic_adjustments if e.entity_id not in (a.entity_id, a.counterparty_id)]
        cfg.needs_rerun = True
        self.load()
        self.main.schedule_refresh()

    def upload_tb(self, eid):
        e = self._entity(eid)
        path, _ = QFileDialog.getOpenFileName(self, f"Trial balance — {e.name}", str(Path.home()),
                                              "Trial balance (*.xlsx *.xls *.csv)")
        if not path:
            return
        try:
            e.tb = parse_trial_balance(path)
            e.tb_source = f"{Path(path).name} • loaded {datetime.now():%d %b %Y %H:%M}"
        except ImportErrorList as exc:
            QMessageBox.critical(self, "Trial balance rejected", "\n".join(exc.errors[:20]))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Trial balance rejected", str(exc))
            return
        dr, cr = e.tb_totals()
        if not e.tb_balanced():
            QMessageBox.warning(self, "Trial balance out of balance",
                                f"{e.name}: Dr {dr:,.2f} ≠ Cr {cr:,.2f} ({e.currency}). It was loaded but will fail the "
                                f"Dr = Cr control check until corrected.")
        self.load()
        self.main.schedule_refresh()

    def upload_ic(self, eid):
        e = self._entity(eid)
        path, _ = QFileDialog.getOpenFileName(self, f"Intercompany statement — {e.name}", str(Path.home()),
                                              "Intercompany statement (*.xlsx *.xls *.csv)")
        if not path:
            return
        try:
            e.ic_lines = parse_ic_statement(path, self.main.cfg, e)
            e.ic_source = f"{Path(path).name} • loaded {datetime.now():%d %b %Y %H:%M}"
        except ImportErrorList as exc:
            QMessageBox.critical(self, "IC statement rejected", "\n".join(exc.errors[:20]))
            return
        except Exception as exc:
            QMessageBox.critical(self, "IC statement rejected", str(exc))
            return
        self.load()
        self.main.schedule_refresh()

    def save_templates(self):
        folder = QFileDialog.getExistingDirectory(self, "Save upload templates to…", str(Path.home()))
        if folder:
            files = write_templates(folder)
            QMessageBox.information(self, "Templates saved", "\n".join(files))

    def confirm(self):
        cfg = self.main.cfg
        errors, warnings = validate_structure(cfg)
        if errors:
            QMessageBox.critical(self, "Structure cannot be confirmed", "Resolve the following first:\n\n• " +
                                 "\n• ".join(errors))
            return
        dlg = StructureConfirmDialog(self.main, warnings)
        if dlg.exec() != QDialog.Accepted:
            return
        cfg.signoff = HoldingSignoff(True, dlg.by.text().strip(), dlg.role.text().strip(),
                                     datetime.now().isoformat(timespec="seconds"), cfg.structure_hash(),
                                     dlg.comment.text().strip())
        cfg.needs_rerun = False
        self.main.store.log_signoff("CONFIRMED & LOCKED", cfg.signoff, cfg.to_json()[:200000])
        self.load()
        self.main.refresh()

    def unlock(self):
        cfg = self.main.cfg
        if QMessageBox.question(self, "Unlock holding structure",
                                "Unlocking resets the sign-off and flags all downstream eliminations for re-run. "
                                "Final export will be blocked until the structure is confirmed again.\n\nContinue?") \
                != QMessageBox.Yes:
            return
        so = copy.copy(cfg.signoff)
        cfg.signoff.confirmed = False
        cfg.needs_rerun = True
        self.main.store.log_signoff("UNLOCKED", so, "")
        self.load()
        self.main.refresh()


# ----------------------------------------------------------------------------
# Page 3 — CBK FX console
# ----------------------------------------------------------------------------
FX_COLS = ["Currency", "CBK fils CY", "Closing CY (KWD)", "CBK rate date CY", "Average CY", "CBK fils PY",
           "Closing PY (KWD)", "CBK rate date PY", "Average PY", "Source", "Override"]


class FxPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self._loading = False
        self.worker: Optional[FetchRatesWorker] = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(12)

        top = QHBoxLayout()
        info = card()
        il = QGridLayout(info)
        il.setContentsMargins(16, 12, 16, 12)
        self.sel_date = QLabel()
        self.act_date = QLabel()
        self.cmp_date = QLabel()
        for i, (k, w) in enumerate((("Selected reporting date", self.sel_date), ("Actual CBK rate date", self.act_date),
                                    ("Comparative date", self.cmp_date))):
            lbl = QLabel(k.upper())
            lbl.setObjectName("kpiLabel")
            w.setObjectName("kpiValue")
            w.setStyleSheet("font-size: 13pt;")
            il.addWidget(lbl, 0, i)
            il.addWidget(w, 1, i)
        top.addWidget(info, 1)
        btns = QVBoxLayout()
        self.fetch_btn = QPushButton("Fetch Closing Rates from CBK")
        self.fetch_btn.setObjectName("primary")
        self.fetch_btn.setMinimumHeight(40)
        self.fetch_btn.clicked.connect(self.fetch)
        self.offline = QCheckBox("Offline — use cached CBK rates only")
        self.reset_btn = QPushButton("Clear override on selected")
        self.reset_btn.clicked.connect(self.clear_override)
        btns.addWidget(self.fetch_btn)
        btns.addWidget(self.offline)
        btns.addWidget(self.reset_btn)
        top.addLayout(btns)
        lay.addLayout(top)
        lay.addWidget(hint("Source: Central Bank of Kuwait, https://www.cbk.gov.kw/en/monetary-policy/market-operations/"
                           "exchange-rates/{iso}. CBK quotes fils per unit; KWD per unit = fils ÷ 1,000. If CBK did not "
                           "publish on the reporting date (Friday, Saturday or a Kuwait holiday) the service steps back "
                           "day by day to the preceding published business day. Average = mean of daily CBK rates for "
                           "the period. Edit any rate to apply a manual override."))
        self.table = QTableWidget()
        setup_table(self.table, FX_COLS, None)
        for i, w in enumerate([80, 110, 140, 140, 120, 110, 140, 140, 120, 150, 80]):
            self.table.setColumnWidth(i, w)
        self.table.itemChanged.connect(self.on_item)
        lay.addWidget(self.table, 2)

        hl = QHBoxLayout()
        hist_card = card()
        hcl = QVBoxLayout(hist_card)
        hcl.setContentsMargins(16, 12, 16, 12)
        hcl.addWidget(section_title("Historical equity rates (acquisition date, IAS 21.39)"))
        self.hist = QTableWidget()
        setup_table(self.hist, ["Entity", "Currency", "Historical rate (KWD per unit)"], 0)
        self.hist.setColumnWidth(1, 80)
        self.hist.setColumnWidth(2, 220)
        self.hist.itemChanged.connect(self.on_hist)
        hcl.addWidget(self.hist)
        self.hist_note = hint("")
        hcl.addWidget(self.hist_note)
        hl.addWidget(hist_card, 1)
        log_card = card()
        lcl = QVBoxLayout(log_card)
        lcl.setContentsMargins(16, 12, 16, 12)
        lcl.addWidget(section_title("CBK fetch log"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        lcl.addWidget(self.log)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        lcl.addWidget(self.progress)
        hl.addWidget(log_card, 1)
        lay.addLayout(hl, 1)

    def load(self):
        cfg = self.main.cfg
        rd = cfg.reporting_date
        self.sel_date.setText(f"{rd:%a %d %b %Y}")
        dates = sorted({cfg.fx(c).cbk_date_cy for c in self._ccys() if cfg.fx(c).cbk_date_cy})
        self.act_date.setText(", ".join(datetime.fromisoformat(d).strftime("%a %d %b %Y") for d in dates) or "—")
        self.cmp_date.setText(f"{cfg.comparative_date:%a %d %b %Y}")
        self._loading = True
        self.table.setRowCount(0)
        for c in self._ccys():
            fx = cfg.fx(c)
            r = self.table.rowCount()
            self.table.insertRow(r)
            row = [text_item(c, True),
                   num_item(fx.fils_cy, 3, editable=True), num_item(fx.closing_cy, 6, True, CHAMPAGNE, editable=True),
                   text_item(fx.cbk_date_cy or "—"), num_item(fx.average_cy, 6, editable=True),
                   num_item(fx.fils_py, 3, editable=True), num_item(fx.closing_py, 6, editable=True),
                   text_item(fx.cbk_date_py or "—"), num_item(fx.average_py, 6, editable=True),
                   text_item(fx.source, color=BAD if "PROVISIONAL" in fx.source else None),
                   text_item("Yes" if fx.overridden else "No", fx.overridden, CHAMPAGNE if fx.overridden else None)]
            for i, itm in enumerate(row):
                itm.setData(Qt.UserRole, c)
                if i in (1, 2, 4, 5, 6, 8):
                    itm.setText(f"{[fx.fils_cy, fx.closing_cy, None, fx.average_cy, fx.fils_py, fx.closing_py, None, fx.average_py][i - 1]:,.{3 if i in (1, 5) else 6}f}")
                self.table.setItem(r, i, itm)
        self.hist.setRowCount(0)
        locked = cfg.structure_locked
        for e in cfg.entities:
            if e.currency == cfg.reporting_currency:
                continue
            r = self.hist.rowCount()
            self.hist.insertRow(r)
            self.hist.setItem(r, 0, text_item(e.name))
            self.hist.setItem(r, 1, text_item(e.currency))
            it = num_item(e.historical_rate, 6, editable=not locked)
            it.setText(f"{e.historical_rate:.6f}")
            it.setData(Qt.UserRole, e.entity_id)
            self.hist.setItem(r, 2, it)
        self.hist_note.setText("Historical rates are part of the locked holding structure — unlock on the Entities "
                               "page to edit." if locked else "Editable — changes alter the structure version hash.")
        self._loading = False

    def _ccys(self):
        cfg = self.main.cfg
        return sorted({e.currency for e in cfg.entities if e.currency != cfg.reporting_currency})

    def on_item(self, item: QTableWidgetItem):
        if self._loading:
            return
        c = item.data(Qt.UserRole)
        fx = self.main.cfg.fx(c)
        try:
            val = float(item.text().replace(",", ""))
            if val <= 0:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Invalid rate", "Rates must be positive numbers.")
            QTimer.singleShot(0, self.load)
            return
        col = item.column()
        if col == 1:
            fx.fils_cy, fx.closing_cy = val, val / 1000.0
        elif col == 2:
            fx.closing_cy, fx.fils_cy = val, val * 1000.0
        elif col == 4:
            fx.average_cy = val
        elif col == 5:
            fx.fils_py, fx.closing_py = val, val / 1000.0
        elif col == 6:
            fx.closing_py, fx.fils_py = val, val * 1000.0
        elif col == 8:
            fx.average_py = val
        else:
            return
        fx.overridden = True
        fx.source = "MANUAL OVERRIDE"
        self.log.appendPlainText(f"{datetime.now():%H:%M:%S}  {c}: manual override of {FX_COLS[col]} → {val}")
        QTimer.singleShot(0, self.load)
        self.main.schedule_refresh()

    def on_hist(self, item: QTableWidgetItem):
        if self._loading or item.column() != 2:
            return
        e = self.main.cfg.entity(item.data(Qt.UserRole))
        try:
            v = float(item.text().replace(",", ""))
            if v <= 0:
                raise ValueError
            e.historical_rate = v
            self.main.cfg.needs_rerun = True
        except ValueError:
            QMessageBox.warning(self, "Invalid rate", "Historical rate must be a positive number.")
        QTimer.singleShot(0, self.load)
        self.main.schedule_refresh()

    def clear_override(self):
        r = self.table.currentRow()
        if r < 0:
            return
        c = self.table.item(r, 0).text()
        fx = self.main.cfg.fx(c)
        fx.overridden = False
        fx.source = "CBK (re-fetch required)"
        self.load()
        self.log.appendPlainText(f"{c}: override cleared — fetch from CBK to refresh.")

    def fetch(self):
        if self.worker and self.worker.isRunning():
            return
        self.fetch_btn.setEnabled(False)
        self.progress.show()
        self.log.appendPlainText(f"— {datetime.now():%d %b %Y %H:%M:%S}  Fetching CBK closing rates for "
                                 f"{self.main.cfg.reporting_date:%d %b %Y} and {self.main.cfg.comparative_date:%d %b %Y} …")
        self.worker = FetchRatesWorker(self.main.cfg, str(self.main.store.path), self.offline.isChecked())
        self.worker.progress.connect(self.log.appendPlainText)
        self.worker.done.connect(self.fetched)
        self.worker.start()

    def fetched(self, rates: dict, errors: list):
        self.progress.hide()
        self.fetch_btn.setEnabled(True)
        cfg = self.main.cfg
        for c, fx in rates.items():
            cfg.fx_rates[c] = fx
        if errors:
            self.log.appendPlainText("Completed with errors:\n  " + "\n  ".join(errors) +
                                     "\nExisting / manual rates were retained for the affected currencies.")
        else:
            self.log.appendPlainText(f"Completed: {len(rates)} currencies updated from CBK.")
        self.load()
        self.main.refresh()


# ----------------------------------------------------------------------------
# IC adjustment dialog
# ----------------------------------------------------------------------------
class ICAdjustmentDialog(QDialog):
    def __init__(self, main: "MainWindow", match):
        super().__init__(main)
        self.main = main
        self.m = match
        cfg = main.cfg
        self.setWindowTitle("Pass Reconciliation Entry")
        self.resize(720, 560)
        v = QVBoxLayout(self)
        t = QLabel("Pass Reconciliation Entry")
        t.setObjectName("pageTitle")
        v.addWidget(t)
        v.addWidget(hint(f"{IC_TYPES[match.ic_type][0]} — {cfg.entity_name(match.receivable_entity)} "
                         f"(receivable / income {match.txn_currency} {match.receivable_txn:,.2f}) vs "
                         f"{cfg.entity_name(match.payable_entity)} (payable / expense {match.txn_currency} "
                         f"{match.payable_txn:,.2f}) • variance {match.txn_currency} {match.variance_txn:,.2f}"))
        f = QFormLayout()
        f.setVerticalSpacing(10)
        self.target = QComboBox()
        for eid in (match.receivable_entity, match.payable_entity):
            self.target.addItem(f"{cfg.entity_name(eid)} ({cfg.entity(eid).currency})", eid)
        self.counter = QLabel()
        self.reason = QComboBox()
        self.reason.addItems(ADJUSTMENT_REASONS)
        self.dr = QComboBox()
        self.cr = QComboBox()
        for code, a in COA.items():
            self.dr.addItem(f"{code} — {a.name}", code)
            self.cr.addItem(f"{code} — {a.name}", code)
        self.amount = QDoubleSpinBox()
        self.amount.setRange(0, 1e12)
        self.amount.setDecimals(3)
        self.amount.setGroupSeparatorShown(True)
        self.amount.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.txn_amount = QDoubleSpinBox()
        self.txn_amount.setRange(0, 1e12)
        self.txn_amount.setDecimals(3)
        self.txn_amount.setGroupSeparatorShown(True)
        self.txn_amount.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.txn_amount.setSuffix(f"  {match.txn_currency}")
        self.narr = QTextEdit()
        self.narr.setMaximumHeight(70)
        f.addRow("Target entity book", self.target)
        f.addRow("Counterparty", self.counter)
        f.addRow("Adjustment reason", self.reason)
        f.addRow("Debit GL account", self.dr)
        f.addRow("Credit GL account", self.cr)
        f.addRow("Amount (target book currency)", self.amount)
        f.addRow("IC schedule amount (txn currency)", self.txn_amount)
        f.addRow("Narration", self.narr)
        v.addLayout(f)
        self.check = QLabel()
        v.addWidget(self.check)
        bb = QDialogButtonBox()
        self.post = QPushButton("Post entry && re-run IC check")
        self.post.setObjectName("primary")
        bb.addButton(self.post, QDialogButtonBox.AcceptRole)
        bb.addButton(QPushButton("Cancel"), QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.target.currentIndexChanged.connect(self.prefill)
        for w in (self.dr, self.cr):
            w.currentIndexChanged.connect(self.validate)
        self.amount.valueChanged.connect(self.validate)
        sugg = suggest_adjustment(cfg, match)
        self.target.setCurrentIndex(max(0, self.target.findData(sugg["entity_id"])))
        self.prefill()

    def prefill(self, *_):
        cfg = self.main.cfg
        s = suggest_adjustment(cfg, self.m, self.target.currentData())
        e = cfg.entity(s["entity_id"])
        self.counter.setText(cfg.entity_name(s["counterparty_id"]))
        self.reason.setCurrentText(s["reason"])
        self.dr.setCurrentIndex(self.dr.findData(s["dr_code"]))
        self.cr.setCurrentIndex(self.cr.findData(s["cr_code"]))
        self.amount.setSuffix(f"  {e.currency}")
        self.amount.setValue(s["amount_local"])
        self.txn_amount.setValue(s["txn_amount"])
        self.narr.setPlainText(s["narration"])
        self.suggestion = s
        self.validate()

    def validate(self, *_):
        dr, cr, amt = self.dr.currentData(), self.cr.currentData(), self.amount.value()
        ok = dr != cr and amt > 0
        ccy = self.main.cfg.entity(self.target.currentData()).currency
        if ok:
            set_badge(self.check, f"Dr {dr} {ccy} {amt:,.3f}  =  Cr {cr} {ccy} {amt:,.3f}   ✓ balanced", "ok")
        else:
            set_badge(self.check, "Debit and credit accounts must differ and the amount must be positive", "bad")
        self.post.setEnabled(ok)

    def values(self) -> dict:
        s = self.suggestion
        return dict(entity_id=self.target.currentData(), counterparty_id=s["counterparty_id"], ic_type=self.m.ic_type,
                    reason=self.reason.currentText(), dr_code=self.dr.currentData(), cr_code=self.cr.currentData(),
                    amount_local=round(self.amount.value(), 3), txn_currency=self.m.txn_currency,
                    txn_amount=round(self.txn_amount.value(), 3), narration=self.narr.toPlainText().strip())


# ----------------------------------------------------------------------------
# Page 4 — IC workbench
# ----------------------------------------------------------------------------
class IcPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(12)
        self.banner = QLabel()
        self.banner.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.banner)
        bar = QHBoxLayout()
        self.summary = hint("")
        bar.addWidget(self.summary, 1)
        rerun = QPushButton("Re-run IC check")
        rerun.clicked.connect(lambda: self.main.refresh())
        bar.addWidget(rerun)
        lay.addLayout(bar)
        self.table = QTableWidget()
        setup_table(self.table, ["Receivable / income entity", "Payable / expense entity", "IC type", "Txn ccy",
                                 "Receivable (txn)", "Payable (txn)", "Variance (txn)", "Variance KWD", "Status",
                                 "Elimination", "Action"], None)
        for i, w in enumerate([175, 175, 150, 60, 115, 115, 110, 115, 125, 175, 215]):
            self.table.setColumnWidth(i, w)
        # display order: who / what / status / KWD variance / action first, transaction detail after
        hh = self.table.horizontalHeader()
        for logical, visual in ((8, 3), (7, 4), (10, 5)):
            hh.moveSection(hh.visualIndex(logical), visual)
        self.table.verticalHeader().setDefaultSectionSize(38)
        lay.addWidget(self.table, 3)
        lay.addWidget(section_title("IC_Reconciliation_Adjustments — posted reconciliation journals"))
        self.adj = QTableWidget()
        setup_table(self.adj, ["Ref", "Target book", "Counterparty", "Reason", "Debit", "Credit", "Amount",
                               "Txn amount", "Narration", "Posted"], 8)
        lay.addWidget(self.adj, 2)
        b2 = QHBoxLayout()
        b2.addStretch(1)
        rev = QPushButton("Reverse selected entry")
        rev.setObjectName("danger")
        rev.clicked.connect(self.reverse)
        b2.addWidget(rev)
        lay.addLayout(b2)

    def update_result(self, r: ConsolidationResult):
        cfg = self.main.cfg
        if r.ic_reconciled:
            set_badge(self.banner, "✔  ALL INTERCOMPANY BALANCES RECONCILED (0.00 KWD VARIANCE)", "ok", "banner")
        else:
            set_badge(self.banner, f"⚠  UNRECONCILED INTERCOMPANY VARIANCES DETECTED — KWD {r.ic_total_variance_kwd:,.3f}",
                      "bad", "banner")
        n_un = sum(1 for m in r.matches if m.status != "RECONCILED")
        self.summary.setText(f"{len(r.matches)} intercompany pairs matched across {len(cfg.entities)} entities • "
                             f"{n_un} unreconciled • {len(cfg.ic_adjustments)} reconciliation entries posted • "
                             f"auto re-run on every TB, FX or structure change")
        self.table.setRowCount(0)
        for m in r.matches:
            row = self.table.rowCount()
            self.table.insertRow(row)
            ok = m.status == "RECONCILED"
            cells = [text_item(cfg.entity_name(m.receivable_entity)), text_item(cfg.entity_name(m.payable_entity)),
                     text_item(IC_TYPES[m.ic_type][0]), text_item(m.txn_currency),
                     num_item(m.receivable_txn, 2), num_item(m.payable_txn, 2),
                     num_item(m.variance_txn, 2, not ok, color=None if ok else BAD),
                     num_item(m.variance_kwd, 3, not ok, color=None if ok else BAD),
                     text_item(m.status, True, GOOD_BG if ok else BAD_BG, GOOD if ok else BAD),
                     text_item("100% eliminated" if m.eliminated else "Retained (equity-accounted)")]
            for i, c in enumerate(cells):
                self.table.setItem(row, i, c)
            if not ok:
                b = QPushButton("Pass Reconciliation Entry")
                b.setObjectName("primary")
                b.clicked.connect(lambda _=False, mm=m: self.pass_entry(mm))
                self.table.setCellWidget(row, 10, b)
            else:
                self.table.setItem(row, 10, text_item("—"))
        self.adj.setRowCount(0)
        for a in cfg.ic_adjustments:
            row = self.adj.rowCount()
            self.adj.insertRow(row)
            e = cfg.entity(a.entity_id)
            vals = [a.adj_id, cfg.entity_name(a.entity_id), cfg.entity_name(a.counterparty_id), a.reason,
                    f"{a.dr_code} {COA[a.dr_code].name}", f"{a.cr_code} {COA[a.cr_code].name}"]
            for i, v in enumerate(vals):
                self.adj.setItem(row, i, text_item(v, i == 0))
            self.adj.setItem(row, 6, num_item(a.amount_local, 3))
            self.adj.item(row, 6).setText(f"{e.currency if e else ''} {a.amount_local:,.3f}")
            self.adj.setItem(row, 7, num_item(a.txn_amount, 3))
            self.adj.item(row, 7).setText(f"{a.txn_currency} {a.txn_amount:,.3f}")
            self.adj.setItem(row, 8, text_item(a.narration))
            self.adj.setItem(row, 9, text_item(f"{a.posted_by} • {a.posted_at}"))
        self.adj.resizeColumnsToContents()
        self.adj.horizontalHeader().setSectionResizeMode(8, QHeaderView.Stretch)

    def pass_entry(self, m):
        dlg = ICAdjustmentDialog(self.main, m)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            adj = make_adjustment(self.main.cfg, posted_by=self.main.cfg.preparer, **dlg.values())
        except Exception as exc:
            QMessageBox.critical(self, "Entry rejected", str(exc))
            return
        self.main.cfg.ic_adjustments.append(adj)
        self.main.store.record_adjustment(adj)
        self.main.refresh()
        r = self.main.result
        still = [x for x in r.matches if x.pair_key == m.pair_key and x.status != "RECONCILED"]
        self.main.flash(f"Posted {adj.adj_id} to {self.main.cfg.entity_name(adj.entity_id)} — "
                        + ("pair still unreconciled" if still else "pair now reconciled"))

    def reverse(self):
        r = self.adj.currentRow()
        cfg = self.main.cfg
        if not (0 <= r < len(cfg.ic_adjustments)):
            return
        a = cfg.ic_adjustments[r]
        if QMessageBox.question(self, "Reverse entry", f"Reverse {a.adj_id} ({a.reason})?") != QMessageBox.Yes:
            return
        cfg.ic_adjustments.remove(a)
        self.main.store.mark_adjustment_reversed(a.adj_id)
        self.main.refresh()


# ----------------------------------------------------------------------------
# Page 5 — Preview & export
# ----------------------------------------------------------------------------
class PreviewPage(QWidget):
    def __init__(self, main: "MainWindow"):
        super().__init__()
        self.main = main
        self.worker: Optional[ExportWorker] = None
        self.last_files: dict = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(12)

        kpis = QHBoxLayout()
        self.kpi_labels = {}
        kpis.setSpacing(14)
        for key, title, ico in (("revenue", "Revenue", "mdi6.cash-multiple"),
                                ("operating_profit", "Operating profit", "mdi6.chart-line-variant"),
                                ("net_profit", "Profit for the period", "mdi6.trending-up"),
                                ("total_assets", "Total assets", "mdi6.domain"),
                                ("total_equity", "Total equity", "mdi6.scale-balance")):
            f = card(name="kpi")
            add_shadow(f)
            fl = QVBoxLayout(f)
            fl.setContentsMargins(16, 14, 16, 14)
            fl.setSpacing(6)
            top = QHBoxLayout()
            ic = QLabel()
            ic.setObjectName("kpiIcon")
            ic.setFixedSize(32, 32)
            ic.setAlignment(Qt.AlignCenter)
            ic.setPixmap(pixmap(ico, BRASS, 18))
            top.addWidget(ic)
            top.addStretch(1)
            unit = QLabel("KWD")
            unit.setObjectName("kpiUnit")
            top.addWidget(unit, 0, Qt.AlignTop)
            fl.addLayout(top)
            t = QLabel(title.upper())
            t.setObjectName("kpiLabel")
            vl = QLabel("—")
            vl.setObjectName("kpiValue")
            vl.setFont(tabular_font(True, 17))
            fl.addWidget(t)
            fl.addWidget(vl)
            kpis.addWidget(f)
            self.kpi_labels[key] = vl
        lay.addLayout(kpis)

        self.rerun_flag = QLabel()
        self.rerun_flag.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.rerun_flag)

        self.tabs = QTabWidget()
        self.t_pl, self.t_oci, self.t_bs, self.t_cf, self.t_jv, self.t_ws, self.t_ck = (QTableWidget() for _ in range(7))
        for t, name in ((self.t_pl, "Profit or Loss"), (self.t_oci, "Comprehensive Income"),
                        (self.t_bs, "Financial Position"), (self.t_cf, "Cash Flows"), (self.t_jv, "Elimination JVs"),
                        (self.t_ws, "Consolidation Worksheet"), (self.t_ck, "Control Checks")):
            self.tabs.addTab(t, name)
        lay.addWidget(self.tabs, 1)

        ex = card()
        el = QHBoxLayout(ex)
        el.setContentsMargins(16, 12, 16, 12)
        el.addWidget(QLabel("<b>Output folder</b>"))
        self.out_dir = QLineEdit(str(Path.home() / "Documents" / "AlKuwait_Reporting_Packs"))
        el.addWidget(self.out_dir, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        el.addWidget(browse)
        self.gen_btn = QPushButton("Generate Complete Reporting Pack  (.xlsx • .docx • .pdf • .pptx)")
        self.gen_btn.setObjectName("primary")
        self.gen_btn.setMinimumHeight(40)
        self.gen_btn.clicked.connect(self.generate)
        el.addWidget(self.gen_btn)
        self.open_btn = QPushButton("Open folder")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.out_dir.text())))
        el.addWidget(self.open_btn)
        lay.addWidget(ex)
        self.status = hint("")
        lay.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        lay.addWidget(self.progress)

    def _statement(self, t: QTableWidget, lines, show_py=True):
        cfg = self.main.cfg
        hdr = ["", "Note", f"{cfg.reporting_date:%d %b %Y}"] + ([f"{cfg.comparative_date:%d %b %Y}"] if show_py else [])
        t.clear()
        setup_table(t, hdr, 0)
        t.setSelectionMode(QAbstractItemView.NoSelection)
        t.setRowCount(0)
        for l in lines:
            r = t.rowCount()
            t.insertRow(r)
            if l.style == "spacer":
                t.setRowHeight(r, 10)
                continue
            bold = l.style in ("subtotal", "total", "header")
            fill = CHAMPAGNE if l.style == "total" else None
            color = PINE if l.style == "header" else None
            t.setItem(r, 0, text_item(("    " if l.style == "line" else "") + l.label, bold, fill, color))
            t.setItem(r, 1, text_item(l.note.replace("N", ""), False, fill))
            if l.is_amount:
                t.setItem(r, 2, num_item(l.cy, 0, bold, fill))
                if show_py:
                    t.setItem(r, 3, num_item(l.py, 0, bold, fill))
            else:
                for c in range(2, 4 if show_py else 3):
                    t.setItem(r, c, text_item("", False, fill))
        t.setColumnWidth(1, 60)
        t.setColumnWidth(2, 160)
        if show_py:
            t.setColumnWidth(3, 160)

    def update_result(self, r: ConsolidationResult):
        cfg = self.main.cfg
        for k, lbl in self.kpi_labels.items():
            lbl.setText(f"{r.kpis.get(k, 0):,.0f}")
        if not cfg.structure_locked:
            set_badge(self.rerun_flag, "Holding structure not confirmed — previews are DRAFT and final export is "
                                       "blocked" + (" • eliminations flagged for re-run after unlock" if cfg.needs_rerun
                                                    and cfg.signoff.version_hash else ""), "bad", "banner")
            self.rerun_flag.show()
        else:
            self.rerun_flag.hide()
        self._statement(self.t_pl, r.statements["pl"])
        self._statement(self.t_oci, r.statements["oci"])
        self._statement(self.t_bs, r.statements["bs"])
        self._statement(self.t_cf, r.statements["cf"], show_py=False)
        # JVs
        t = self.t_jv
        t.clear()
        setup_table(t, ["JV / account", "Category", "Reference", "Debit KWD", "Credit KWD"], 0)
        t.setRowCount(0)
        for jv in r.jvs[CY]:
            row = t.rowCount()
            t.insertRow(row)
            t.setItem(row, 0, text_item(f"{jv.jv_no}  {jv.title}", True, CHAMPAGNE))
            t.setItem(row, 1, text_item(jv.category, False, CHAMPAGNE))
            t.setItem(row, 2, text_item(jv.standard_ref, False, CHAMPAGNE))
            t.setItem(row, 3, num_item(jv.total_dr, 0, True, CHAMPAGNE))
            t.setItem(row, 4, num_item(jv.total_cr, 0, True, CHAMPAGNE))
            t.item(row, 0).setToolTip(jv.narrative)
            for ln in jv.lines:
                row = t.rowCount()
                t.insertRow(row)
                t.setItem(row, 0, text_item(f"      {ln.code}  {ln.account}" + (f"   ({ln.entity})" if ln.entity else "")))
                t.setItem(row, 1, text_item(""))
                t.setItem(row, 2, text_item(""))
                t.setItem(row, 3, num_item(ln.dr if ln.dr else None))
                t.setItem(row, 4, num_item(ln.cr if ln.cr else None))
                if not ln.dr:
                    t.item(row, 3).setText("")
                if not ln.cr:
                    t.item(row, 4).setText("")
        for c, w in ((1, 230), (2, 230), (3, 140), (4, 140)):
            t.setColumnWidth(c, w)
        # worksheet
        t = self.t_ws
        full = r.full_entities
        t.clear()
        setup_table(t, ["Code", "Account"] + [e.name for e in full] + ["Aggregate", "Eliminations", "Consolidated"], 1)
        t.setRowCount(0)
        for code in sorted(COA):
            vals = [r.translated[CY][e.entity_id].get(code, 0.0) for e in full]
            agg, el, cons = r.aggregate[CY].get(code, 0.0), r.elim_net[CY].get(code, 0.0), r.consolidated[CY].get(code, 0.0)
            if not any(abs(x) > 0.0005 for x in vals + [agg, el, cons]):
                continue
            row = t.rowCount()
            t.insertRow(row)
            t.setItem(row, 0, text_item(code))
            t.setItem(row, 1, text_item(COA[code].name))
            for i, v in enumerate(vals + [agg, el, cons]):
                t.setItem(row, 2 + i, num_item(v, 0, i == len(vals) + 2, CHAMPAGNE if i == len(vals) + 2 else None))
        row = t.rowCount()
        t.insertRow(row)
        t.setItem(row, 1, text_item("TOTAL (Dr + / Cr −) — must be nil", True))
        for i in range(len(full) + 3):
            if i < len(full):
                v = sum(r.translated[CY][full[i].entity_id].values())
            else:
                d = [r.aggregate, r.elim_net, r.consolidated][i - len(full)][CY]
                v = sum(d.values())
            t.setItem(row, 2 + i, num_item(round(v, 2), 0, True, CHAMPAGNE))
        t.setColumnWidth(0, 60)
        for i in range(len(full) + 3):
            t.setColumnWidth(2 + i, 140)
        # checks
        t = self.t_ck
        t.clear()
        setup_table(t, ["Control check", "Result", "Detail"], 2)
        t.setRowCount(0)
        for c in r.checks:
            row = t.rowCount()
            t.insertRow(row)
            t.setItem(row, 0, text_item(c["name"], True))
            t.setItem(row, 1, text_item("PASS" if c["passed"] else "FAIL", True, GOOD_BG if c["passed"] else BAD_BG,
                                        GOOD if c["passed"] else BAD))
            t.setItem(row, 2, text_item(c["detail"]))
        t.setColumnWidth(0, 420)
        t.setColumnWidth(1, 80)
        self.gen_btn.setEnabled(cfg.structure_locked and not (self.worker and self.worker.isRunning()))
        self.gen_btn.setToolTip("" if cfg.structure_locked else
                                "Confirm & lock the holding structure on the Entities page to enable final export.")
        if not cfg.structure_locked:
            self.status.setText("Export blocked: the holding structure must be confirmed & locked first.")
        elif not r.ic_reconciled:
            self.status.setText("Note: unreconciled intercompany variances are held in IC suspense and will be "
                                "flagged as FAIL in the reporting pack.")
        elif not self.last_files:
            self.status.setText("Ready to export.")

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, "Output folder", self.out_dir.text())
        if d:
            self.out_dir.setText(d)

    def generate(self):
        cfg = self.main.cfg
        if not cfg.structure_locked:
            QMessageBox.warning(self, "Export blocked", "Confirm & lock the holding structure first.")
            return
        self.gen_btn.setEnabled(False)
        self.progress.show()
        self.worker = ExportWorker(cfg, self.out_dir.text())
        self.worker.progress.connect(self.status.setText)
        self.worker.done.connect(self.done)
        self.worker.failed.connect(self.failed)
        self.worker.start()

    def done(self, files: dict):
        self.progress.hide()
        self.last_files = files
        self.gen_btn.setEnabled(True)
        self.open_btn.setEnabled(True)
        self.status.setText("Reporting pack generated:  " + "  •  ".join(Path(p).name for p in files.values()))
        self.main.flash("Complete reporting pack generated (.xlsx, .docx, .pdf, .pptx)")

    def failed(self, msg: str):
        self.progress.hide()
        self.gen_btn.setEnabled(self.main.cfg.structure_locked)
        QMessageBox.critical(self, "Export failed", msg)
        self.status.setText("Export failed: " + msg)


# ----------------------------------------------------------------------------
# Main window
# ----------------------------------------------------------------------------
PAGES = [("Reporting Setup", "Presentation standard, period and MPMs"),
         ("Entities & Structure", "Ownership tiers, uploads and holding structure sign-off"),
         ("CBK FX Rates", "Central Bank of Kuwait closing & average rates"),
         ("IC Reconciliation", "Pairwise matching and reconciliation entries"),
         ("Preview & Export", "Consolidated statements and the reporting pack")]


class MainWindow(QMainWindow):
    def __init__(self, store: StateStore, cfg: GroupConfig):
        super().__init__()
        self.store = store
        self.cfg = cfg
        self.result: Optional[ConsolidationResult] = None
        self.setWindowTitle("Al-Kuwait IFRS Consolidation Suite")
        self.resize(1500, 920)
        self.setMinimumSize(1180, 720)

        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        rail = QWidget()
        rail.setObjectName("rail")
        rail.setAttribute(Qt.WA_StyledBackground, True)
        rail.setFixedWidth(256)
        rl = QVBoxLayout(rail)
        rl.setContentsMargins(0, 22, 0, 0)
        rl.setSpacing(0)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(22, 0, 18, 0)
        brand_row.setSpacing(12)
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(f"background: {BRASS}; border-radius: 10px;")
        logo.setPixmap(pixmap("mdi6.bank-outline", WHITE, 24))
        brand_row.addWidget(logo)
        bt = QVBoxLayout()
        bt.setSpacing(1)
        b = QLabel("Al-Kuwait")
        b.setObjectName("brand")
        bs = QLabel("IFRS CONSOLIDATION")
        bs.setObjectName("brandSub")
        bt.addWidget(b)
        bt.addWidget(bs)
        brand_row.addLayout(bt, 1)
        rl.addLayout(brand_row)
        rl.addSpacing(28)
        sec = QLabel("WORKFLOW")
        sec.setObjectName("railSection")
        rl.addWidget(sec)
        rl.addSpacing(6)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.ElideRight)
        self.nav.setIconSize(QSize(19, 19))
        self.nav.setCursor(Qt.PointingHandCursor)
        for i, (t, _) in enumerate(PAGES):
            it = QListWidgetItem(icon(NAV_ICONS[i], "#8FAAA0", selected=BRASS), f"  {t}", self.nav)
            it.setToolTip(f"Step {i + 1} — {PAGES[i][1]}")
        rl.addWidget(self.nav, 1)
        ctx = card(name="railCtx")
        cl = QVBoxLayout(ctx)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(3)
        cl_lbl = QLabel("ACTIVE GROUP")
        cl_lbl.setObjectName("ctxLabel")
        self.ctx_name = QLabel()
        self.ctx_name.setObjectName("ctxValue")
        self.ctx_name.setWordWrap(True)
        self.ctx_meta = QLabel()
        self.ctx_meta.setObjectName("ctxMeta")
        self.ctx_meta.setWordWrap(True)
        for w_ in (cl_lbl, self.ctx_name, self.ctx_meta):
            cl.addWidget(w_)
        cwrap = QHBoxLayout()
        cwrap.setContentsMargins(14, 0, 14, 10)
        cwrap.addWidget(ctx)
        rl.addLayout(cwrap)
        foot = QLabel("IFRS 3 · 10 · 11 · 18  ·  IAS 1 · 7 · 21 · 27 · 28\nKuwait Companies Law  ·  CBK rates  ·  v1.0")
        foot.setObjectName("railFoot")
        rl.addWidget(foot)
        h.addWidget(rail)

        right = QWidget()
        right.setObjectName("workspace")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(28, 14, 24, 14)
        hl.setSpacing(8)
        tv = QVBoxLayout()
        tv.setSpacing(2)
        self.crumb = QLabel()
        self.crumb.setObjectName("crumb")
        self.page_title = QLabel()
        self.page_title.setObjectName("pageTitle")
        self.page_sub = QLabel()
        self.page_sub.setObjectName("pageSub")
        tv.addWidget(self.crumb)
        tv.addWidget(self.page_title)
        tv.addWidget(self.page_sub)
        hl.addLayout(tv, 1)
        self.b_struct, self.b_ic, self.b_checks = QLabel(), QLabel(), QLabel()
        for w_ in (self.b_struct, self.b_ic, self.b_checks):
            hl.addWidget(w_, 0, Qt.AlignVCenter)
        self.b_flash = QLabel(self)  # floating toast notification (bottom-right), not part of any layout
        self.b_flash.setObjectName("toast")
        add_shadow(self.b_flash, blur=26, dy=4, alpha=60)
        self.b_flash.hide()
        hl.addSpacing(14)
        self.toggle = StandardToggle()
        self.toggle.changed.connect(self.set_standard)
        hl.addWidget(self.toggle, 0, Qt.AlignVCenter)
        rv.addWidget(header)

        self.stack = QStackedWidget()
        self.setup_page = SetupPage(self)
        self.entities_page = EntitiesPage(self)
        self.fx_page = FxPage(self)
        self.ic_page = IcPage(self)
        self.preview_page = PreviewPage(self)
        for p in (self.setup_page, self.entities_page, self.fx_page, self.ic_page, self.preview_page):
            p.setObjectName("workspace") if not p.objectName() else None
            self.stack.addWidget(p)
        rv.addWidget(self.stack, 1)
        h.addWidget(right, 1)

        self.nav.currentRowChanged.connect(self.go)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)
        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self.b_flash.hide)

        self.load_config(cfg, save=False)
        self.nav.setCurrentRow(0)

    # -------------------------------------------------------------
    def go(self, i: int):
        self.stack.setCurrentIndex(i)
        self.crumb.setText(f"STEP {i + 1} OF {len(PAGES)}")
        self.page_title.setText(PAGES[i][0])
        self.page_sub.setText(PAGES[i][1])
        self.ctx_name.setText(self.cfg.group_name)
        std = "IFRS 18" if self.cfg.standard == STANDARD_IFRS18 else "IAS 1"
        self.ctx_meta.setText(f"{self.cfg.period_label} {self.cfg.financial_year}\n{std}  ·  "
                              f"{len(self.cfg.entities)} entities  ·  KWD")
        if i == 2:
            self.fx_page.load()

    def load_config(self, cfg: GroupConfig, save: bool = True):
        self.cfg = cfg
        self.toggle.set_standard(cfg.standard)
        self.setup_page.load()
        self.entities_page.load()
        self.fx_page.load()
        self.refresh(save=save)
        if cfg.demo_label and save:
            self.flash(f"{cfg.demo_label} loaded")

    def new_blank_group(self):
        if QMessageBox.question(self, "New blank group", "Discard the current group and start a blank one?") \
                != QMessageBox.Yes:
            return
        from models import Entity as _E
        p = _E(new_entity_id(), "Parent Company K.S.C.P.", "Kuwait", "KWD", 100.0, 100.0, METHOD_PARENT, None, True)
        self.load_config(GroupConfig(group_name="New Group", parent_name=p.name, entities=[p], mpms=default_mpms()))

    def set_standard(self, std: str):
        if self.cfg.standard == std:
            return
        self.cfg.standard = std
        self.toggle.set_standard(std)
        self.setup_page.update_standard_view()
        self.refresh()
        self.flash(f"Presentation switched to {'IFRS 18' if std == STANDARD_IFRS18 else 'IAS 1'}")

    def schedule_refresh(self):
        self._timer.start()

    def refresh(self, save: bool = True):
        self._timer.stop()
        try:
            self.result = run_consolidation(self.cfg)
        except Exception as exc:  # keep the UI alive; surface the problem
            QMessageBox.critical(self, "Consolidation error", f"{type(exc).__name__}: {exc}")
            return
        r = self.result
        cfg = self.cfg
        if cfg.structure_locked:
            set_badge(self.b_struct, "●  STRUCTURE LOCKED", "ok", "chip")
        else:
            set_badge(self.b_struct, "●  STRUCTURE NOT CONFIRMED", "bad", "chip")
        if r.ic_reconciled:
            set_badge(self.b_ic, "●  IC RECONCILED", "ok", "chip")
        else:
            set_badge(self.b_ic, f"●  IC VARIANCE {r.ic_total_variance_kwd:,.0f} KWD", "bad", "chip")
        k = r.kpis
        set_badge(self.b_checks, f"●  CHECKS {k['checks_passed']}/{k['checks_total']}",
                  "ok" if k["checks_passed"] == k["checks_total"] else "brass", "chip")
        self.b_checks.setToolTip("\n".join(("✓ " if c["passed"] else "✗ ") + c["name"] for c in r.checks))
        self.entities_page.refresh_status()
        self.ic_page.update_result(r)
        self.preview_page.update_result(r)
        self.setup_page.update_standard_view()
        self.go(self.stack.currentIndex())
        if save:
            try:
                self.store.save_group(cfg)
            except Exception as exc:
                self.store.log("ERROR", f"save failed: {exc}")

    def flash(self, msg: str):
        self.b_flash.setToolTip(msg)
        self.b_flash.setText("✓   " + (msg if len(msg) <= 90 else msg[:89] + "…"))
        self.b_flash.adjustSize()
        self._place_toast()
        self.b_flash.show()
        self.b_flash.raise_()
        self._flash_timer.start(4500)

    def _place_toast(self):
        t = self.b_flash
        t.move(self.width() - t.width() - 28, self.height() - t.height() - 28)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.b_flash.isVisible():
            self._place_toast()

    def closeEvent(self, ev):
        try:
            self.store.save_group(self.cfg)
        finally:
            super().closeEvent(ev)


def run_app(store: StateStore, cfg: GroupConfig, argv=None) -> int:
    import sys
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName("Al-Kuwait IFRS Consolidation Suite")
    apply_theme(app)
    app.setFont(tabular_font(False, 10))
    app.setWindowIcon(icon("mdi6.bank-outline", BRASS))
    w = MainWindow(store, cfg)
    w.show()
    return app.exec()
'''

##############################################################################################################
# MODULE: build_standalone.py
##############################################################################################################
_MODULES['build_standalone'] = r'''"""
build_standalone.py — Package the suite as a portable single-file executable (PyInstaller).

    python build_standalone.py            → dist/AlKuwaitConsolidation(.exe)

PyInstaller itself is installed silently if missing. The frozen build skips the bootstrap
installer because every dependency is bundled.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_NAME = "AlKuwaitConsolidation"
HIDDEN_IMPORTS = [
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
    "openpyxl", "docx", "reportlab", "reportlab.graphics", "pptx", "pandas", "numpy",
    "requests", "bs4", "lxml", "lxml.etree", "pydantic", "qtawesome", "qtpy",
    "bootstrap", "models", "state_store", "cbk_fx_service", "consolidation_engine", "demo_data",
    "importers", "export_excel", "export_word_pdf", "export_board_ppt", "reporting_pack", "ui_theme", "ui_main",
]
COLLECT_DATA = ["pptx", "docx", "reportlab", "qtawesome"]   # templates / fonts shipped inside these packages


def ensure_pyinstaller() -> None:
    if importlib.util.find_spec("PyInstaller") is None:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                               "--no-input", "pyinstaller"])


def build() -> Path:
    import bootstrap
    bootstrap.ensure_dependencies()
    ensure_pyinstaller()
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--clean",
           "--name", APP_NAME, "--distpath", str(HERE / "dist"), "--workpath", str(HERE / "build"),
           "--specpath", str(HERE / "build"), "--paths", str(HERE)]
    for h in HIDDEN_IMPORTS:
        cmd += ["--hidden-import", h]
    for pkg in COLLECT_DATA:
        cmd += ["--collect-data", pkg]
    cmd += ["--exclude-module", "tkinter.test", "--exclude-module", "matplotlib"]
    cmd.append(str(HERE / "main.py"))
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(HERE))
    exe = HERE / "dist" / (APP_NAME + (".exe" if os.name == "nt" else ""))
    print(f"\nStandalone executable: {exe}")
    return exe


if __name__ == "__main__":
    build()
'''


##############################################################################################################
# Import hook: serves the modules above to Python's import system by name
##############################################################################################################
import importlib.abc
import importlib.util
import linecache
import sys


class _BundleImporter(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname in _MODULES:
            return importlib.util.spec_from_loader(fullname, self, origin=f"{__file__}::{fullname}.py")
        return None

    def create_module(self, spec):
        return None  # default module creation

    def exec_module(self, module):
        name = module.__name__
        src = _MODULES[name]
        filename = f"<{name}.py in {__file__}>"
        linecache.cache[filename] = (len(src), None, src.splitlines(True), filename)  # readable tracebacks
        module.__file__ = __file__
        exec(compile(src, filename, "exec"), module.__dict__)


if not any(isinstance(f, _BundleImporter) for f in sys.meta_path):
    sys.meta_path.insert(0, _BundleImporter())


if __name__ == "__main__":
    import main as _app_main
    sys.exit(_app_main.main())
