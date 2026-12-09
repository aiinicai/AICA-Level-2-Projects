"""Small shared UI helpers (colours live in theme.py)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from core.models import DISCLAIMER


def disclaimer_label() -> QLabel:
    lab = QLabel(DISCLAIMER)
    lab.setObjectName("disclaimer")
    lab.setWordWrap(True)
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lab


def hint(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("hint")
    lab.setWordWrap(True)
    return lab
