"""Application screens."""
from __future__ import annotations

from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget


class Page(QWidget):
    title = ""
    subtitle = ""

    def __init__(self, main):
        super().__init__()
        self.main = main
        self.ctx = main.ctx
        self.tasks = main.tasks
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(18, 14, 18, 18)
        self.lay.setSpacing(12)
        self.scroll.setWidget(self.body)
        outer.addWidget(self.scroll)

    def refresh(self):
        """Reload data from the database (called when the page is shown)."""
