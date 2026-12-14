"""CA Firm Settings dialog for PDF branding."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app.db.repository import FirmSettings


class SettingsDialog(QDialog):
    """Configure CA firm name, membership number, contact details, and logo."""

    def __init__(self, settings: FirmSettings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("CA Firm & Report Settings")
        self.setMinimumWidth(500)
        self._settings = settings

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.firm_name_edit = QLineEdit(settings.firm_name)
        self.membership_edit = QLineEdit(settings.membership_no)
        self.contact_edit = QLineEdit(settings.contact_info)

        logo_row = QHBoxLayout()
        self.logo_edit = QLineEdit(settings.logo_path)
        self.logo_edit.setPlaceholderText("Optional PNG/JPG logo for PDF cover & header")
        browse_btn = QPushButton("Browse...")
        browse_btn.setObjectName("secondaryBtn")
        browse_btn.clicked.connect(self._browse_logo)
        logo_row.addWidget(self.logo_edit)
        logo_row.addWidget(browse_btn)

        form.addRow("CA Firm Name:", self.firm_name_edit)
        form.addRow("FRN / Membership No.:", self.membership_edit)
        form.addRow("Contact Details:", self.contact_edit)
        form.addRow("Firm Logo:", logo_row)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Firm Logo", "", "Images (*.png *.jpg *.jpeg)"
        )
        if path:
            self.logo_edit.setText(path)

    def get_settings(self) -> FirmSettings:
        return FirmSettings(
            firm_name=self.firm_name_edit.text().strip() or "Chartered Accountants",
            membership_no=self.membership_edit.text().strip(),
            contact_info=self.contact_edit.text().strip(),
            logo_path=self.logo_edit.text().strip(),
        )
