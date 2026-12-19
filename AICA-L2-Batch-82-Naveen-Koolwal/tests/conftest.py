import os, sys, shutil, datetime
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def make_pdf(path, lines, title="doc"):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pageCompression=0)
    c.setTitle(title)
    y = 800
    for ln in lines:
        c.drawString(50, y, ln); y -= 16
    c.save()


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CAFM_HOME", str(tmp_path / "home"))
    from cafm.config import Config
    from cafm import db
    cfg = Config({"destination_root": str(tmp_path / "Client Documents"), "quarantine_path": str(tmp_path / "Q"),
                  "database_path": str(tmp_path / "t.db"), "ocr": {"enabled": False},
                  "scan": {"use_processes": False, "workers": 2}, "watcher": {"folders": [str(tmp_path / "dl")]}})
    conn = db.open_db(cfg)
    src = tmp_path / "src"
    src.mkdir()
    return cfg, conn, src, tmp_path
