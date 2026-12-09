"""Themes: every text/background pair must be readable (WCAG contrast >= 4.5), and switching must work and persist."""
from __future__ import annotations

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from app.ui import theme
from app.ui.main_window import MainWindow
from core.settings import Settings, load_settings


def _lum(hexcol: str) -> float:
    c = QColor(hexcol)

    def ch(v: int) -> float:
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


PAIRS = [("text", "window"), ("text", "base"), ("text", "alt"), ("text", "button"), ("text", "hover"), ("text", "pressed"), ("text", "header"),
         ("primary_text", "primary"), ("muted", "window"), ("muted", "base"), ("heading", "window"), ("heading", "drop_bg"),
         ("heading", "drop_hover"), ("disc_fg", "disc_bg"), ("warn", "window"), ("error", "window"), ("selection_text", "selection"),
         ("text", "drop_bg")]


@pytest.mark.parametrize("name", ["light", "dark"])
def test_every_text_background_pair_is_readable(name):
    t = theme.TOKENS[name]
    bad = [(fg, bg, round(contrast(t[fg], t[bg]), 2)) for fg, bg in PAIRS if contrast(t[fg], t[bg]) < 4.5]
    assert not bad, bad


@pytest.mark.parametrize("name", ["light", "dark"])
def test_buttons_are_readable_in_the_applied_stylesheet(qtbot, name):
    w = MainWindow(Settings())
    qtbot.addWidget(w)
    theme.apply_theme(name)
    t = theme.tokens()
    assert f"QPushButton {{ padding: 6px 14px; border: 1px solid {t['button_border']}; border-radius: 4px; background: {t['button']}; color: {t['text']}" in \
        QApplication.instance().styleSheet()
    pal = QApplication.instance().palette()
    assert contrast(pal.color(QPalette.ColorRole.ButtonText).name(), pal.color(QPalette.ColorRole.Button).name()) >= 4.5
    assert contrast(pal.color(QPalette.ColorRole.Text).name(), pal.color(QPalette.ColorRole.Base).name()) >= 4.5


def test_system_follows_the_os_scheme(qtbot, monkeypatch):
    monkeypatch.setattr(theme, "resolve", lambda n: n if n in ("light", "dark") else "dark")
    assert theme.apply_theme("system") == "dark" and theme.current() == "dark"


def test_theme_selector_switches_and_persists(qtbot):
    w = MainWindow(Settings())
    qtbot.addWidget(w)
    idx = w.theme_combo.findData("dark")
    w.theme_combo.setCurrentIndex(idx)
    assert theme.current() == "dark" and w.settings.theme == "dark"
    assert load_settings().theme == "dark"                         # remembered for next start
    w.theme_combo.setCurrentIndex(w.theme_combo.findData("light"))
    assert theme.current() == "light" and load_settings().theme == "light"
    w.theme_combo.setCurrentIndex(w.theme_combo.findData("system"))
    assert load_settings().theme == "system"
