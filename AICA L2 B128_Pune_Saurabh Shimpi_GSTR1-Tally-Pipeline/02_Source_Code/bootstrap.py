"""Runtime dependency bootstrapper (runs at application initiation).

Checks that every third-party runtime library required by GSTR-1 & TallyPrime
Pipeline is importable in the active Python environment, and automatically
installs any missing packages from PyPI before the GUI imports them.

No-op when running as a frozen PyInstaller executable (libraries are bundled).
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import site
import subprocess
import sys
from typing import Callable, Iterable


# (import_name, pip_requirement_spec)
RUNTIME_REQUIREMENTS: tuple[tuple[str, str], ...] = (
    ("PyQt6", "PyQt6>=6.6.0"),
    ("pymupdf", "pymupdf>=1.24.0"),
    ("requests", "requests>=2.31.0"),
    ("openpyxl", "openpyxl>=3.1.0"),
)


def _refresh_import_paths() -> None:
    """Ensure freshly installed user/system site-packages become immediately importable."""
    importlib.invalidate_caches()
    try:
        user_site = site.getusersitepackages()
        if user_site and os.path.isdir(user_site):
            site.addsitedir(user_site)
            if user_site not in sys.path:
                sys.path.append(user_site)
        for sp in site.getsitepackages():
            if sp and os.path.isdir(sp):
                site.addsitedir(sp)
    except Exception:
        pass


def _show_error_dialog(title: str, message: str) -> None:
    """Display an OS message box even under pythonw.exe (no console)."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
            return
        except Exception:
            pass
    sys.stderr.write(f"{title}: {message}\n")


def find_missing_requirements(
    requirements: Iterable[tuple[str, str]] = RUNTIME_REQUIREMENTS,
) -> list[tuple[str, str]]:
    """Return [(import_name, pip_spec), ...] for modules not currently importable."""
    missing: list[tuple[str, str]] = []
    for mod_name, pip_spec in requirements:
        if importlib.util.find_spec(mod_name) is None:
            missing.append((mod_name, pip_spec))
    return missing


def _run_pip_install(
    specs: list[str],
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> tuple[bool, str]:
    exec_fn = runner or subprocess.run
    creationflags = subprocess.CREATE_NO_WINDOW if (sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW")) else 0

    # Ensure pip exists in minimal recipient Python installations
    pip_check = exec_fn(
        [sys.executable, "-m", "pip", "--version"],
        capture_output=True,
        text=True,
        creationflags=creationflags,
    )
    if pip_check.returncode != 0:
        exec_fn(
            [sys.executable, "-m", "ensurepip", "--upgrade"],
            capture_output=True,
            text=True,
            creationflags=creationflags,
        )

    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        *specs,
    ]
    res = exec_fn(cmd, capture_output=True, text=True, creationflags=creationflags)
    if res.returncode == 0:
        return True, (res.stdout or "").strip()

    # Fallback explicitly to --user when Program Files Python site-packages is read-only
    user_res = exec_fn(
        [*cmd[:5], "--user", *cmd[5:]],
        capture_output=True,
        text=True,
        creationflags=creationflags,
    )
    if user_res.returncode == 0:
        return True, (user_res.stdout or "").strip()

    err_detail = (user_res.stderr or user_res.stdout or res.stderr or res.stdout or "Unknown pip error").strip()
    return False, err_detail


def ensure_required_libraries(
    requirements: Iterable[tuple[str, str]] = RUNTIME_REQUIREMENTS,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    notify_on_failure: bool = True,
) -> list[str]:
    """Check & auto-install missing libraries at initiation.

    Returns the list of pip package specs that were installed (empty when
    already satisfied or running inside a frozen PyInstaller binary).
    """
    if getattr(sys, "frozen", False):
        return []
    if os.environ.get("GSTR1_SKIP_AUTO_INSTALL") == "1":
        return []

    req_list = list(requirements)
    missing = find_missing_requirements(req_list)
    if not missing:
        return []

    specs = [spec for _, spec in missing]
    ok, detail = _run_pip_install(specs, runner=runner)
    if not ok:
        msg = (
            "Failed to automatically install required Python libraries:\n"
            f"{', '.join(specs)}\n\n"
            f"Details:\n{detail[-800:]}\n\n"
            "Check internet connectivity or run:\n"
            f'"{sys.executable}" -m pip install -r requirements.txt'
        )
        if notify_on_failure:
            _show_error_dialog("Dependency Installation Failed", msg)
        raise RuntimeError(msg)

    _refresh_import_paths()
    return specs
