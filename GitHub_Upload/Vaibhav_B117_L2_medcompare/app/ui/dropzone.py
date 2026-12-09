"""Drag-and-drop target (files and folders) with Add buttons as the keyboard-friendly alternative."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class DropZone(QFrame):
    paths_dropped = Signal(list)          # list[str] of local files and folders

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(120)
        lay = QVBoxLayout(self)
        self.label = QLabel("Drop PDF reports or a folder here")
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setObjectName("dropLabel")
        lay.addWidget(self.label)
        row = QHBoxLayout()
        row.addStretch(1)
        self.add_files = QPushButton("Add PDF files...")
        self.add_folder = QPushButton("Add folder...")
        self.add_files.clicked.connect(self._pick_files)
        self.add_folder.clicked.connect(self._pick_folder)
        row.addWidget(self.add_files)
        row.addWidget(self.add_folder)
        row.addStretch(1)
        lay.addLayout(row)

    # -- buttons ----------------------------------------------------------------------------------
    def _pick_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Choose PDF reports", "", "PDF files (*.pdf)")
        if files:
            self.paths_dropped.emit(files)

    def _pick_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choose a folder of PDF reports")
        if d:
            self.paths_dropped.emit([d])

    # -- drag and drop ----------------------------------------------------------------------------
    @staticmethod
    def _local_paths(event) -> list[str]:
        return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]

    def _hover(self, on: bool) -> None:
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() and self._local_paths(event):
            event.acceptProposedAction()
            self._hover(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._hover(False)

    def dropEvent(self, event) -> None:
        self._hover(False)
        paths = self._local_paths(event)
        if paths:
            event.acceptProposedAction()
            self.paths_dropped.emit(paths)
