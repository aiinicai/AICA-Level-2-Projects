"""Offline and privacy guards: no network code, local-only server, safe logs."""

from __future__ import annotations

import ast
import logging
import re
import tomllib
from pathlib import Path

import pytest

from core.log import SafeFormatter, safe_trace

ROOT = Path(__file__).resolve().parent.parent
# Folders that make up the running app. tools\ holds developer build scripts
# (they download Python and packages when building) and is not shipped in the
# portable edition, so it is not checked here.
APP_DIRS = ("core", "exports", "ui", "sample_data")
NETWORK_MODULES = {"requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "socket", "ssl",
                   "smtplib", "ftplib", "poplib", "imaplib", "telnetlib", "webbrowser", "xmlrpc"}
URL = re.compile(r"\b(?:https?|ftp|wss?)://([^\s'\"/<>)]+)", re.I)
LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")


def app_sources() -> list[Path]:
    files = [ROOT / "app.py"]
    for d in APP_DIRS:
        if (ROOT / d).exists():
            files += sorted((ROOT / d).rglob("*.py"))
    return [f for f in files if "__pycache__" not in f.parts]


def test_no_network_imports():
    bad = []
    for path in app_sources():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for n in names:
                if n.split(".")[0] in NETWORK_MODULES:
                    bad.append(f"{path.relative_to(ROOT)}:{node.lineno} imports {n}")
    assert not bad, "network modules imported:\n" + "\n".join(bad)


def test_no_external_urls_in_code_or_config():
    files = app_sources() + sorted((ROOT / "config").rglob("*.json")) + [ROOT / ".streamlit" / "config.toml"]
    bad = []
    for path in files:
        for m in URL.finditer(path.read_text(encoding="utf-8")):
            host = m.group(1).split(":")[0].lower()
            if not host.startswith(LOCAL_HOSTS):
                bad.append(f"{path.relative_to(ROOT)}: {m.group(0)}")
    assert not bad, "external URLs found:\n" + "\n".join(bad)


def test_streamlit_config_is_local_only():
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["browser"]["gatherUsageStats"] is False
    assert cfg["server"]["address"] == "localhost"
    assert cfg["server"]["headless"] is False
    assert cfg["global"]["developmentMode"] is False
    assert cfg["client"]["showErrorDetails"] is False


def test_launchers_disable_usage_stats():
    if not (ROOT / "run.bat").exists():
        pytest.skip("portable edition: started by Payroll Studio.exe, not run.bat")
    bat = (ROOT / "run.bat").read_text(encoding="utf-8")
    assert "--browser.gatherUsageStats false" in bat
    assert "--server.address localhost" in bat


def test_log_traces_withhold_exception_messages(tmp_path):
    secret = "Ramesh Kumar 123456789012"
    log = logging.getLogger("studio_test_safe")
    log.propagate = False
    handler = logging.FileHandler(tmp_path / "t.log", encoding="utf-8")
    handler.setFormatter(SafeFormatter("%(levelname)s %(message)s"))
    log.addHandler(handler)
    try:
        try:
            try:
                float(secret)
            except ValueError as inner:
                raise RuntimeError(f"bad cell {secret}") from inner
        except RuntimeError:
            log.exception("Unhandled error on page %s", "Column mapping")
    finally:
        handler.close()
        log.removeHandler(handler)
    text = (tmp_path / "t.log").read_text(encoding="utf-8")
    assert "Unhandled error on page Column mapping" in text
    assert "RuntimeError" in text and "ValueError" in text and "test_offline.py" in text
    assert "Ramesh" not in text and "123456789012" not in text


def test_safe_trace_has_no_message():
    try:
        raise KeyError("EMP-00042")
    except KeyError as exc:
        out = safe_trace(exc)
    assert "KeyError" in out and "EMP-00042" not in out
