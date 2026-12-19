"""Opening a data folder: the right month is shown and a wrong folder is refused, never silently created."""
import re
import subprocess
import sys
from pathlib import Path

from expclaim.web import create_app

ROOT = Path(__file__).resolve().parents[1]


def _login(c, pw="demo1234"):
    t = re.search(r'_csrf" value="(\w+)', c.get("/login").get_data(as_text=True)).group(1)
    c.post("/login", data={"password": pw, "_csrf": t})


def test_opens_on_latest_month_with_data(demo):
    p, _ = demo
    c = create_app(p["root"], testing=True).test_client()
    _login(c)
    h = c.get("/").get_data(as_text=True)
    assert "<h1>2026-11" in h and 'All imported lines</td><td class="num">19' in h


def test_empty_month_points_to_months_with_data(demo):
    p, _ = demo
    c = create_app(p["root"], testing=True).test_client()
    _login(c)
    h = c.get("/?ym=2026-12").get_data(as_text=True)
    assert "No lines in 2026-12" in h and "2026-11</a> (19 lines)" in h


def test_cli_refuses_missing_data_folder(tmp_path):
    missing = tmp_path / "data-redy"
    r = subprocess.run([sys.executable, "-m", "expclaim", "--data", str(missing), "--no-browser"],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "No ExpClaim database" in r.stderr
    assert not missing.exists()                      # nothing created silently


def test_describe_shows_loaded_data(demo):
    from expclaim.__main__ import describe
    p, _ = demo
    assert describe(p["db"]).startswith("Firm: Sample & Associates")
