"""First-run dependency check and (logged, venv-only) installation of optional components.

Rules
* Installs only into the active virtualenv. Never globally, never as root, never system packages.
* Everything downloaded goes to the project-local cache (``.cache/``) and is logged with source URL
  and version in ``.cache/bootstrap.log``. Nothing is fetched silently.
* A failure disables only the dependent feature (e.g. PDF/PNG chart export); the app keeps working.
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata as md
import os
import platform
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = Path(os.environ.get("FVA_CACHE_DIR", PROJECT_ROOT / ".cache"))
LOG_FILE = CACHE_DIR / "bootstrap.log"
PYPI_URL = "https://pypi.org/simple"

REQUIRED: dict[str, str] = {
    "fastapi": "0.110.0", "uvicorn": "0.27.0", "python-multipart": "0.0.9", "pandas": "2.2.0", "numpy": "1.26.0", "plotly": "5.24.0",
    "openpyxl": "3.1.0", "xlsxwriter": "3.2.0", "pydantic": "2.6.0", "python-pptx": "0.6.23",
}
OPTIONAL_PIP: dict[str, str] = {"kaleido": "1.0.0", "anthropic": "0.40.0", "xlrd": "2.0.1"}
FONT_URL = "https://github.com/notofonts/notofonts.github.io/raw/main/fonts/NotoSans/hinted/ttf/NotoSans-Regular.ttf"
MIN_PY = (3, 11)


@dataclass
class Step:
    name: str
    status: str            # ok | installed | missing | failed | skipped
    detail: str = ""


@dataclass
class BootstrapReport:
    steps: list[Step] = field(default_factory=list)
    features: dict[str, tuple[bool, str]] = field(default_factory=dict)

    def feature(self, name: str) -> bool:
        return self.features.get(name, (False, ""))[0]

    def message(self, name: str) -> str:
        return self.features.get(name, (False, "not checked"))[1]

    @property
    def required_ok(self) -> bool:
        return all(s.status in ("ok", "installed") for s in self.steps if s.name.startswith("required:"))


# --------------------------------------------------------------------------- helpers
def _vtuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def installed_version(pkg: str) -> str | None:
    try:
        return md.version(pkg)
    except md.PackageNotFoundError:
        return None


def meets(pkg: str, minimum: str) -> bool:
    v = installed_version(pkg)
    return v is not None and _vtuple(v) >= _vtuple(minimum)


def log(line: str, log_file: Path | None = None) -> None:
    lf = log_file or LOG_FILE
    lf.parent.mkdir(parents=True, exist_ok=True)
    with lf.open("a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")


def in_virtualenv() -> bool:
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix) or bool(os.environ.get("VIRTUAL_ENV"))


def is_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def can_install() -> tuple[bool, str]:
    """Installation guard: active venv only, never root."""
    if sys.version_info < MIN_PY:
        return False, f"Python {MIN_PY[0]}.{MIN_PY[1]}+ required (running {platform.python_version()})."
    if not in_virtualenv():
        return False, "Not running inside a virtual environment; refusing to install (run setup first)."
    if is_root():
        return False, "Running as root; refusing to install."
    return True, ""


def pip_install(spec: str, runner: Callable[[list[str]], subprocess.CompletedProcess] | None = None) -> tuple[bool, str]:
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", spec]
    run = runner or (lambda c: subprocess.run(c, capture_output=True, text=True, timeout=600))
    try:
        r = run(cmd)
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"
    return (r.returncode == 0), (r.stdout or "")[-300:] if r.returncode == 0 else (r.stderr or "")[-400:]


def connectors_hint(system: str | None = None) -> str:
    """Exact OS-level command for the optional ODBC connectors extra. Printed, never executed."""
    s = (system or platform.system()).lower()
    if s == "linux":
        return ("Debian/Ubuntu:  sudo apt-get install -y unixodbc unixodbc-dev  and install Microsoft's msodbcsql18 per "
                "https://learn.microsoft.com/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server\n"
                "RHEL/Fedora:    sudo dnf install -y unixODBC unixODBC-devel")
    if s == "darwin":
        return "brew install unixodbc && brew tap microsoft/mssql-release && brew install msodbcsql18"
    if s == "windows":
        return "Install 'ODBC Driver 18 for SQL Server' (msodbcsql.msi) from Microsoft; no unixODBC needed on Windows."
    return "Install unixODBC and your database's ODBC driver using your OS package manager."


def chromium_system_libs_hint() -> str:
    return "If Chromium fails to start on Linux:  sudo apt-get install -y libnss3 libatk-bridge2.0-0 libcups2 libxkbcommon0 libgbm1 libasound2"


# --------------------------------------------------------------------------- steps
def check_required(report: BootstrapReport) -> None:
    for pkg, minimum in REQUIRED.items():
        v = installed_version(pkg)
        ok = v is not None and _vtuple(v) >= _vtuple(minimum)
        report.steps.append(Step(f"required:{pkg}", "ok" if ok else "missing", f"{v or 'not installed'} (need >= {minimum})"))


def ensure_pip_optional(report: BootstrapReport, progress: Callable[[str], None], runner=None) -> None:
    ok_install, why = can_install()
    for pkg, minimum in OPTIONAL_PIP.items():
        if meets(pkg, minimum):
            report.steps.append(Step(f"optional:{pkg}", "ok", installed_version(pkg) or ""))
            continue
        if not ok_install:
            report.steps.append(Step(f"optional:{pkg}", "skipped", why))
            progress(f"skip {pkg}: {why}")
            continue
        progress(f"installing {pkg}>={minimum} from {PYPI_URL}")
        ok, out = pip_install(f"{pkg}>={minimum}", runner)
        importlib.invalidate_caches()
        if ok:
            report.steps.append(Step(f"optional:{pkg}", "installed", installed_version(pkg) or ""))
            log(f"INSTALLED {pkg}=={installed_version(pkg)} source={PYPI_URL}")
        else:
            report.steps.append(Step(f"optional:{pkg}", "failed", out))
            log(f"FAILED {pkg} source={PYPI_URL} reason={out[-200:]}")
        progress(f"{pkg}: {'ok' if ok else 'failed'}")


def ensure_chromium(report: BootstrapReport, progress: Callable[[str], None]) -> None:
    """Chromium runtime for kaleido static export. Downloaded into the project cache (Linux only)."""
    if installed_version("kaleido") is None:
        report.steps.append(Step("chromium", "skipped", "kaleido not installed"))
        return
    if platform.system() != "Linux":
        report.steps.append(Step("chromium", "ok", "kaleido uses the system Chrome/Edge on this OS"))
        return
    target = CACHE_DIR / "chrome"
    try:
        import kaleido  # type: ignore

        progress(f"checking Chromium runtime (cache: {target})")
        if hasattr(kaleido, "get_chrome_sync"):
            target.mkdir(parents=True, exist_ok=True)
            path = kaleido.get_chrome_sync(path=str(target))
            report.steps.append(Step("chromium", "installed", str(path)))
            log(f"CHROMIUM path={path} kaleido={installed_version('kaleido')} source=chrome-for-testing (via kaleido.get_chrome_sync)")
        else:
            report.steps.append(Step("chromium", "skipped", "kaleido < 1.0 bundles its own renderer"))
    except Exception as exc:  # noqa: BLE001
        report.steps.append(Step("chromium", "failed", f"{type(exc).__name__}: {exc}. {chromium_system_libs_hint()}"))
        log(f"FAILED chromium reason={exc}")


def ensure_font(report: BootstrapReport, progress: Callable[[str], None], fetch: Callable[[str], bytes] | None = None) -> None:
    """Noto Sans (has the rupee sign and Indian-format digits) for PDF output."""
    dest = CACHE_DIR / "fonts" / "NotoSans-Regular.ttf"
    if dest.exists():
        report.steps.append(Step("font:NotoSans", "ok", str(dest)))
        return
    try:
        progress(f"downloading font from {FONT_URL}")
        data = (fetch or (lambda u: urllib.request.urlopen(u, timeout=30).read()))(FONT_URL)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        report.steps.append(Step("font:NotoSans", "installed", str(dest)))
        log(f"FONT NotoSans-Regular.ttf source={FONT_URL} bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()[:16]}")
    except Exception as exc:  # noqa: BLE001
        report.steps.append(Step("font:NotoSans", "failed", f"{type(exc).__name__}: {exc}"))
        log(f"FAILED font source={FONT_URL} reason={exc}")


def check_engines(report: BootstrapReport) -> None:
    for eng in ("openpyxl", "xlsxwriter"):
        try:
            importlib.import_module(eng)
            report.steps.append(Step(f"engine:{eng}", "ok", installed_version(eng) or ""))
        except Exception as exc:  # noqa: BLE001
            report.steps.append(Step(f"engine:{eng}", "failed", str(exc)))


def derive_features(report: BootstrapReport) -> None:
    by = {s.name: s for s in report.steps}
    ok = lambda n: n in by and by[n].status in ("ok", "installed")  # noqa: E731
    report.features["excel_export"] = (ok("engine:xlsxwriter") and ok("engine:openpyxl"), "" if ok("engine:xlsxwriter") else "XlsxWriter/openpyxl missing: Excel export disabled.")
    chart_ok = ok("optional:kaleido") and (ok("chromium") or by.get("chromium", Step("", "")).status == "skipped" and platform.system() != "Linux")
    report.features["chart_export"] = (chart_ok, "" if chart_ok else "Static chart/PDF export disabled (kaleido or Chromium unavailable). Everything else works.")
    report.features["llm"] = (ok("optional:anthropic"), "" if ok("optional:anthropic") else "anthropic package missing: free-form questions disabled.")
    report.features["legacy_xls"] = (ok("optional:xlrd"), "" if ok("optional:xlrd") else "xlrd missing: .xls files cannot be read (use .xlsx or .csv).")
    report.features["pdf_font"] = (ok("font:NotoSans"), "" if ok("font:NotoSans") else "Indian-format PDF font unavailable: PDF export uses default fonts.")


def run_bootstrap(progress: Callable[[str], None] | None = None, install: bool = True, runner=None, fetch=None) -> BootstrapReport:
    """Run all checks. ``progress`` gets one line per step (the app shows it in st.status)."""
    pr = progress or (lambda m: None)
    rep = BootstrapReport()
    if sys.version_info < MIN_PY:
        rep.steps.append(Step("python", "failed", f"Python {MIN_PY[0]}.{MIN_PY[1]}+ required, found {platform.python_version()}"))
        return rep
    rep.steps.append(Step("python", "ok", platform.python_version()))
    pr("checking required packages")
    check_required(rep)
    check_engines(rep)
    if install:
        ensure_pip_optional(rep, pr, runner)
        ensure_chromium(rep, pr)
        ensure_font(rep, pr, fetch)
    derive_features(rep)
    pr("done")
    return rep
