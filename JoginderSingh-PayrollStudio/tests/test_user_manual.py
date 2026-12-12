"""User manual PDF: built offline, worked example computed by the real engine, button in the top bar."""

from __future__ import annotations

import socket

import pytest
from streamlit.testing.v1 import AppTest

from core import __version__
from exports import user_manual as um


def test_example_numbers_from_engine():
    run = um.run_example()
    assert run.rows == 16 and run.errors == 0 and run.recon_ok
    assert run.unassigned == 0
    assert [p[1] for p in run.periods] == ["Apr-25", "May-25", "Jun-25"]
    assert run.months["Headcount"].tolist() == [5, 6, 5]
    gross = run.months["Gross salary"].tolist()
    # the bridge adds up: May - leaver + raise (+ joiners) = June
    assert gross[1] - run.leaver_gross + run.raise_gross + run.joiner_gross == pytest.approx(gross[2])
    assert run.leaver_gross == 64000 and run.raise_gross == 4200  # Vikram's gross; Meena's +3,000 basic +40% HRA


def test_manual_pdf_builds_offline(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("the manual must not use the network")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    from reportlab import rl_config
    monkeypatch.setattr(rl_config, "pageCompression", 0)  # plain text streams, so words can be searched
    pdf = um.build_manual()
    assert pdf.startswith(b"%PDF") and len(pdf) > 20_000
    text = pdf.decode("latin-1")
    for words in ("User manual", "Step 1 - Upload", "Column mapping", "Validate", "Worked example",
                  "Clear all data", __version__, "Neha Joshi"):
        assert words in text, words


def test_example_files_are_dummy_and_small():
    files = um.example_files()
    assert [n for n, _ in files] == ["Apr-25.xlsx", "May-25.xlsx", "Jun-25.xlsx"]
    assert all(len(b) < 20_000 for _, b in files)


def test_manual_button_in_top_bar(tmp_path):
    script = tmp_path / "bar.py"
    script.write_text("from ui.theme import top_bar\ntop_bar()\n", encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    btn = [e for e in at.get("download_button")]
    assert btn, "User manual download button missing"
    assert "User manual" in str(btn[0].proto.label)
