"""Validation, Exception Report & Finalisation Page (Section 16 & 24I)."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QInputDialog,
)
from app.ui.context import AppContext


class ValidationPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Validation, Exception Report & Finalisation")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        btn_run = QPushButton("Run All Validation Checks")
        btn_run.setProperty("primary", "true")
        btn_run.clicked.connect(self.refresh)

        btn_override = QPushButton("Override Selected Issue")
        btn_override.clicked.connect(self._override_selected)

        self.btn_finalise = QPushButton("Finalise Financial Statements")
        self.btn_finalise.setProperty("success", "true")
        self.btn_finalise.clicked.connect(self._finalise)

        self.btn_reopen = QPushButton("Reopen Finalised Project")
        self.btn_reopen.setProperty("danger", "true")
        self.btn_reopen.clicked.connect(self._reopen)

        for b in (btn_run, btn_override, self.btn_finalise, self.btn_reopen):
            top.addWidget(b)
        layout.addLayout(top)

        self.lbl_state = QLabel("")
        self.lbl_state.setStyleSheet("font-weight: bold; padding: 6px; background: #F1F5F9; border-radius: 4px;")
        layout.addWidget(self.lbl_state)

        self.tbl = QTableWidget(0, 6)
        self.tbl.setHorizontalHeaderLabels(["Code", "Category", "Check Title", "Status", "Message", "Override Reason"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tbl, 1)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        self.ctx.compute_fs()
        fy = self.ctx.repo.get_fy(fy_id)
        issues = self.ctx.repo.get_validation_results(fy_id)

        self.lbl_state.setText(
            f"Project Status: {fy['fs_status']} | Finalised: {'Yes' if fy['is_finalised'] else 'No'}"
        )
        self.btn_finalise.setVisible(not bool(fy["is_finalised"]))
        self.btn_reopen.setVisible(bool(fy["is_finalised"]))

        self.tbl.setRowCount(len(issues))
        for r, it in enumerate(issues):
            c0 = QTableWidgetItem(it["check_code"])
            c0.setData(Qt.ItemDataRole.UserRole, it["id"])
            self.tbl.setItem(r, 0, c0)
            self.tbl.setItem(r, 1, QTableWidgetItem(it["category"]))
            self.tbl.setItem(r, 2, QTableWidgetItem(it["title"]))

            st = it["status"] + (" (Overridden)" if it["overridden"] else "")
            st_item = QTableWidgetItem(st)
            if it["status"] == "Passed":
                st_item.setForeground(Qt.GlobalColor.darkGreen)
            elif it["status"] == "Error" and not it["overridden"]:
                st_item.setForeground(Qt.GlobalColor.red)
            else:
                st_item.setForeground(Qt.GlobalColor.darkYellow)
            self.tbl.setItem(r, 3, st_item)
            self.tbl.setItem(r, 4, QTableWidgetItem(it["message"]))
            self.tbl.setItem(r, 5, QTableWidgetItem(it.get("override_reason", "")))

    def _override_selected(self):
        row = self.tbl.currentRow()
        if row < 0:
            return
        issue_id = self.tbl.item(row, 0).data(Qt.ItemDataRole.UserRole)
        reason, ok = QInputDialog.getText(self, "Override Validation", "Enter documented reason for override:")
        if ok and reason.strip():
            self.ctx.repo.override_validation_issue(issue_id, reason.strip(), fy_id=self.ctx.active_fy_id)
            self.refresh()

    def _finalise(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        issues = self.ctx.repo.get_validation_results(fy_id)
        blocking = [i for i in issues if i["status"] == "Error" and not i["overridden"]]
        if blocking:
            QMessageBox.critical(
                self,
                "Cannot Finalise",
                f"{len(blocking)} critical error(s) remain:\n• " + "\n• ".join(b["title"] for b in blocking),
            )
            return
        self.ctx.repo.finalise_fy(fy_id)
        self.refresh()
        QMessageBox.information(self, "Finalised", "Financial statements have been finalised.")

    def _reopen(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        reason, ok = QInputDialog.getText(self, "Reopen Finalised Project", "Enter reason for reopening:")
        if ok and reason.strip():
            self.ctx.repo.reopen_fy(fy_id, reason.strip())
            self.refresh()
