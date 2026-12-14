"""Rules Manager UI: view, filter, edit, add, disable, and review FY-versioned JSON rules."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.config import DEFAULT_FY, STALE_RULE_DAYS, SUPPORTED_FYS
from app.engine.rule_loader import load_rules_for_fy, save_rules_for_act
from app.models.rule import ComplianceRule


class RuleEditorDialog(QDialog):
    """Dialog to edit an existing rule or create a new rule."""

    def __init__(self, rule: Optional[ComplianceRule] = None, fy: str = DEFAULT_FY, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Compliance Rule" if rule else "Add New Compliance Rule")
        self.setMinimumSize(620, 560)
        self._orig = rule

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.id_edit = QLineEdit(rule.id if rule else "CUSTOM_RULE_01")
        self.id_edit.setReadOnly(rule is not None)
        self.act_edit = QLineEdit(rule.act if rule else "Income Tax")
        self.prov_edit = QLineEdit(rule.provision if rule else "")
        self.prov_old_edit = QLineEdit(rule.provision_old or "" if rule else "")
        self.prov_new_edit = QLineEdit(rule.provision_new or "" if rule else "")
        self.title_edit = QLineEdit(rule.title if rule else "")
        self.cond_edit = QLineEdit(rule.condition if rule else "True")
        self.result_combo = QComboBox()
        self.result_combo.addItems(["Mandatory", "Voluntary", "Review", "Not Applicable"])
        if rule:
            self.result_combo.setCurrentText(rule.result_type)

        self.expl_edit = QTextEdit(rule.explanation if rule else "")
        self.expl_edit.setMaximumHeight(70)
        self.action_edit = QTextEdit(rule.action_required if rule else "")
        self.action_edit.setMaximumHeight(60)
        self.due_edit = QLineEdit(rule.due_dates if rule else "")
        self.freq_combo = QComboBox()
        self.freq_combo.addItems(["One-time", "Monthly", "Quarterly", "Half-Yearly", "Annual", "Event-based"])
        if rule:
            self.freq_combo.setCurrentText(rule.frequency)

        self.reg_chk = QCheckBox("Requires Registration")
        self.reg_chk.setChecked(rule.registration_required if rule else False)
        self.reg_ref_edit = QLineEdit(rule.registration_ref if rule else "")
        self.source_edit = QLineEdit(rule.source_notification if rule else "")
        self.reviewed_edit = QLineEdit(rule.last_reviewed_date if rule else date.today().isoformat())
        self.enabled_chk = QCheckBox("Rule Enabled")
        self.enabled_chk.setChecked(rule.enabled if rule else True)

        form.addRow("Rule ID:", self.id_edit)
        form.addRow("Act:", self.act_edit)
        form.addRow("Provision:", self.prov_edit)
        form.addRow("Old Section (1961):", self.prov_old_edit)
        form.addRow("New Section (2025):", self.prov_new_edit)
        form.addRow("Title:", self.title_edit)
        form.addRow("Condition (Python expr):", self.cond_edit)
        form.addRow("Result Type:", self.result_combo)
        form.addRow("Explanation:", self.expl_edit)
        form.addRow("Action Required:", self.action_edit)
        form.addRow("Frequency:", self.freq_combo)
        form.addRow("Due Dates:", self.due_edit)
        form.addRow("Registration:", self.reg_chk)
        form.addRow("Registration Ref:", self.reg_ref_edit)
        form.addRow("Source Notification:", self.source_edit)
        form.addRow("Last Reviewed (YYYY-MM-DD):", self.reviewed_edit)
        form.addRow("Status:", self.enabled_chk)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self._fy = fy

    def to_rule(self) -> ComplianceRule:
        base = self._orig.model_dump() if self._orig else {}
        base.update(
            {
                "id": self.id_edit.text().strip(),
                "act": self.act_edit.text().strip(),
                "provision": self.prov_edit.text().strip(),
                "provision_old": self.prov_old_edit.text().strip() or None,
                "provision_new": self.prov_new_edit.text().strip() or None,
                "title": self.title_edit.text().strip(),
                "condition": self.cond_edit.text().strip() or "False",
                "result_type": self.result_combo.currentText(),
                "explanation": self.expl_edit.toPlainText().strip(),
                "action_required": self.action_edit.toPlainText().strip(),
                "frequency": self.freq_combo.currentText(),
                "due_dates": self.due_edit.text().strip(),
                "registration_required": self.reg_chk.isChecked(),
                "registration_ref": self.reg_ref_edit.text().strip(),
                "source_notification": self.source_edit.text().strip(),
                "last_reviewed_date": self.reviewed_edit.text().strip() or date.today().isoformat(),
                "enabled": self.enabled_chk.isChecked(),
                "applicable_for_FY": self._orig.applicable_for_FY if self._orig else [self._fy],
            }
        )
        return ComplianceRule.model_validate(base)


class RulesManagerView(QWidget):
    """Manage FY-versioned compliance rules with 6-month staleness alerts."""

    rules_updated = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._by_stem: Dict[str, List[ComplianceRule]] = {}
        self._flat_entries: List[tuple[str, ComplianceRule]] = []

        lay = QVBoxLayout(self)

        self.stale_banner = QLabel()
        self.stale_banner.setObjectName("staleBanner")
        self.stale_banner.setWordWrap(True)
        self.stale_banner.hide()
        lay.addWidget(self.stale_banner)

        top = QHBoxLayout()
        top.addWidget(QLabel("Financial Year:"))
        self.fy_combo = QComboBox()
        self.fy_combo.addItems(SUPPORTED_FYS)
        self.fy_combo.setCurrentText(DEFAULT_FY)
        self.fy_combo.currentTextChanged.connect(self.reload_rules)
        top.addWidget(self.fy_combo)

        top.addWidget(QLabel("Module / File:"))
        self.stem_combo = QComboBox()
        self.stem_combo.currentTextChanged.connect(self._refresh_table)
        top.addWidget(self.stem_combo)
        top.addStretch()

        add_btn = QPushButton("Add Rule")
        add_btn.clicked.connect(self._add_rule)
        edit_btn = QPushButton("Edit Selected")
        edit_btn.setObjectName("secondaryBtn")
        edit_btn.clicked.connect(self._edit_selected)
        toggle_btn = QPushButton("Enable / Disable")
        toggle_btn.setObjectName("secondaryBtn")
        toggle_btn.clicked.connect(self._toggle_selected)
        review_btn = QPushButton("Mark Reviewed Today")
        review_btn.setObjectName("accentBtn")
        review_btn.clicked.connect(self._mark_reviewed_today)

        for b in (add_btn, edit_btn, toggle_btn, review_btn):
            top.addWidget(b)
        lay.addLayout(top)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Act", "Title", "Enabled", "Last Reviewed", "Verify?"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._edit_selected)
        lay.addWidget(self.table)

        self.reload_rules()

    def reload_rules(self) -> None:
        fy = self.fy_combo.currentText()
        all_rules, by_stem = load_rules_for_fy(fy)
        self._by_stem = by_stem

        self.stem_combo.blockSignals(True)
        self.stem_combo.clear()
        self.stem_combo.addItem("All Modules")
        self.stem_combo.addItems(sorted(by_stem.keys()))
        self.stem_combo.blockSignals(False)

        stale = [r for r in all_rules if r.is_stale(max_days=STALE_RULE_DAYS)]
        if stale:
            self.stale_banner.setText(
                f"Warning: {len(stale)} rule(s) in FY {fy} were last reviewed more than 6 months ago. "
                "Please verify statutory thresholds and click 'Mark Reviewed Today' after checking."
            )
            self.stale_banner.show()
        else:
            self.stale_banner.hide()

        self._refresh_table()

    def _refresh_table(self) -> None:
        stem_sel = self.stem_combo.currentText()
        entries: List[tuple[str, ComplianceRule]] = []
        for stem, rules in sorted(self._by_stem.items()):
            if stem_sel != "All Modules" and stem != stem_sel:
                continue
            for r in rules:
                entries.append((stem, r))

        self._flat_entries = entries
        self.table.setRowCount(len(entries))
        for row, (_, r) in enumerate(entries):
            self.table.setItem(row, 0, QTableWidgetItem(r.id))
            self.table.setItem(row, 1, QTableWidgetItem(r.act))
            self.table.setItem(row, 2, QTableWidgetItem(r.title))
            self.table.setItem(row, 3, QTableWidgetItem("Yes" if r.enabled else "Disabled"))

            rev_item = QTableWidgetItem(r.last_reviewed_date)
            if r.is_stale(max_days=STALE_RULE_DAYS):
                rev_item.setBackground(QColor("#FEF3C7"))
                rev_item.setForeground(QColor("#92400E"))
            self.table.setItem(row, 4, rev_item)
            self.table.setItem(row, 5, QTableWidgetItem("Yes" if r.verify_before_use else "No"))

    def _selected_entry(self) -> Optional[tuple[str, ComplianceRule]]:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Rules Manager", "Please select a rule row first.")
            return None
        return self._flat_entries[rows[0].row()]

    def _edit_selected(self) -> None:
        sel = self._selected_entry()
        if not sel:
            return
        stem, rule = sel
        fy = self.fy_combo.currentText()
        dlg = RuleEditorDialog(rule, fy=fy, parent=self)
        if dlg.exec():
            updated = dlg.to_rule()
            rules = self._by_stem[stem]
            for i, r in enumerate(rules):
                if r.id == updated.id:
                    rules[i] = updated
                    break
            save_rules_for_act(fy, stem, rules)
            self.reload_rules()
            self.rules_updated.emit()

    def _add_rule(self) -> None:
        stem_sel = self.stem_combo.currentText()
        stem = stem_sel if stem_sel != "All Modules" else (next(iter(self._by_stem.keys()), "custom_rules"))
        fy = self.fy_combo.currentText()
        dlg = RuleEditorDialog(None, fy=fy, parent=self)
        if dlg.exec():
            new_rule = dlg.to_rule()
            self._by_stem.setdefault(stem, []).append(new_rule)
            save_rules_for_act(fy, stem, self._by_stem[stem])
            self.reload_rules()
            self.rules_updated.emit()

    def _toggle_selected(self) -> None:
        sel = self._selected_entry()
        if not sel:
            return
        stem, rule = sel
        rule.enabled = not rule.enabled
        save_rules_for_act(self.fy_combo.currentText(), stem, self._by_stem[stem])
        self.reload_rules()
        self.rules_updated.emit()

    def _mark_reviewed_today(self) -> None:
        sel = self._selected_entry()
        if not sel:
            return
        stem, rule = sel
        rule.last_reviewed_date = date.today().isoformat()
        rule.verify_before_use = False
        save_rules_for_act(self.fy_combo.currentText(), stem, self._by_stem[stem])
        self.reload_rules()
        self.rules_updated.emit()
