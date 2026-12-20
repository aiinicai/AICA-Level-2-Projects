"""dropzone.py - v2: one drop area plus a Browse button. Emits the list of file paths."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class DropZone(QFrame):
    files = Signal(list)

    def __init__(self, title, hint="", filters="PDF or JSON (*.pdf *.json)", multi=True, parent=None):
        super().__init__(parent)
        self.filters, self.multi = filters, multi
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumHeight(96)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        t = QLabel(title)
        t.setObjectName("dropTitle")
        t.setAlignment(Qt.AlignCenter)
        lay.addWidget(t)
        if hint:
            h = QLabel(hint)
            h.setObjectName("hint")
            h.setWordWrap(True)
            h.setAlignment(Qt.AlignCenter)
            lay.addWidget(h)
        row = QHBoxLayout()
        row.addStretch()
        b = QPushButton("Browse...")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(self.browse)
        row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

    def browse(self):
        if self.multi:
            paths, _ = QFileDialog.getOpenFileNames(self, "Choose files", "", self.filters)
        else:
            p, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", self.filters)
            paths = [p] if p else []
        if paths:
            self.files.emit(paths)

    def _set_hover(self, on):
        self.setProperty("hover", on)
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._set_hover(True)

    def dragLeaveEvent(self, e):
        self._set_hover(False)

    def dropEvent(self, e):
        self._set_hover(False)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if not self.multi:
            paths = paths[:1]
        if paths:
            e.acceptProposedAction()
            self.files.emit(paths)
