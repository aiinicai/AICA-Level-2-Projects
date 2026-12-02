"""Entity Information, Owner/Partner Details, and Auditor Profile Page (Section 5)."""
from decimal import Decimal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QFormLayout,
    QLineEdit, QComboBox, QCheckBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QScrollArea,
)
from app.models.enums import EntityType, TERMINOLOGY_OPTIONS, REPORTING_UNITS, ENTITY_TERMINOLOGY_DEFAULTS
from app.utils.decimal_utils import ZERO, to_decimal
from app.utils.date_utils import format_date_dmy
from app.ui.context import AppContext


class EntityInfoPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        hdr_row = QHBoxLayout()
        hdr = QLabel("Entity Information, Owners/Partners & Auditor Details")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        hdr_row.addWidget(hdr)
        hdr_row.addStretch()
        self.btn_save_all = QPushButton("Save Entity & Project Details")
        self.btn_save_all.setProperty("primary", "true")
        self.btn_save_all.clicked.connect(self._save_all)
        hdr_row.addWidget(self.btn_save_all)
        layout.addLayout(hdr_row)

        self.lbl_llp_warn = QLabel(
            "WARNING: ICAI Guidance Note for Non-Corporate Entities excludes LLPs. A separate LLP financial reporting framework is required."
        )
        self.lbl_llp_warn.setStyleSheet("background-color: #FEF3C7; color: #92400E; padding: 8px; border-radius: 4px; font-weight: bold;")
        self.lbl_llp_warn.setVisible(False)
        layout.addWidget(self.lbl_llp_warn)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # Tab A: Basic Entity Details
        tab_a = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_w = QWidget()
        fa = QFormLayout(form_w)
        self.ed_entity_name = QLineEdit()
        self.ed_trade_name = QLineEdit()
        self.cb_entity_type = QComboBox()
        self.cb_entity_type.addItems([e.value for e in EntityType])
        self.cb_entity_type.currentTextChanged.connect(self._on_entity_type_changed)
        self.cb_terminology = QComboBox()
        self.cb_terminology.addItems(TERMINOLOGY_OPTIONS)
        self.ed_reg_no = QLineEdit()
        self.ed_pan = QLineEdit()
        self.ed_tan = QLineEdit()
        self.ed_gstin = QLineEdit()
        self.ed_address = QLineEdit()
        self.ed_nature = QLineEdit()
        self.ed_activity = QLineEdit()
        self.ed_email = QLineEdit()
        self.ed_contact = QLineEdit()
        self.ed_commencement = QLineEdit()
        self.ed_date_fs = QLineEdit()
        self.ed_currency = QLineEdit("INR")
        self.cb_unit = QComboBox()
        self.cb_unit.addItems(REPORTING_UNITS)
        self.ed_prev_fy = QLineEdit()
        self.chk_first_fs = QCheckBox("This is the first financial statement")
        self.chk_comparatives = QCheckBox("Comparative figures applicable")
        self.chk_comparatives.setChecked(True)

        fa.addRow("1. Name of Entity *:", self.ed_entity_name)
        fa.addRow("2. Trade Name:", self.ed_trade_name)
        fa.addRow("3. Entity Type *:", self.cb_entity_type)
        fa.addRow("Entity Terminology:", self.cb_terminology)
        fa.addRow("4. Constitution / Registration No.:", self.ed_reg_no)
        fa.addRow("5. PAN:", self.ed_pan)
        fa.addRow("6. TAN:", self.ed_tan)
        fa.addRow("7. GSTIN:", self.ed_gstin)
        fa.addRow("8. Registered / Principal Address:", self.ed_address)
        fa.addRow("9. Nature of Business:", self.ed_nature)
        fa.addRow("10. Principal Business Activity:", self.ed_activity)
        fa.addRow("11. Email Address:", self.ed_email)
        fa.addRow("12. Contact Number:", self.ed_contact)
        fa.addRow("14. Date of Commencement:", self.ed_commencement)
        fa.addRow("15. Date of Financial Statements:", self.ed_date_fs)
        fa.addRow("16. Currency:", self.ed_currency)
        fa.addRow("17. Reporting Unit:", self.cb_unit)
        fa.addRow("18. Previous Financial Year:", self.ed_prev_fy)
        fa.addRow("19.", self.chk_first_fs)
        fa.addRow("20.", self.chk_comparatives)
        scroll.setWidget(form_w)
        ta_lay = QVBoxLayout(tab_a)
        ta_lay.addWidget(scroll)
        self.tabs.addTab(tab_a, "A. Basic Entity Details")

        # Tab B: Owners / Partners / Trustees / Karta
        tab_b = QWidget()
        tb_lay = QVBoxLayout(tab_b)
        btn_row = QHBoxLayout()
        btn_add_p = QPushButton("+ Add Owner / Partner")
        btn_add_p.setProperty("primary", "true")
        btn_add_p.clicked.connect(self._add_partner_row)
        btn_del_p = QPushButton("Remove Selected")
        btn_del_p.clicked.connect(self._remove_partner_row)
        self.lbl_psr_status = QLabel("Total PSR: 0.00%")
        btn_row.addWidget(btn_add_p)
        btn_row.addWidget(btn_del_p)
        btn_row.addStretch()
        btn_row.addWidget(self.lbl_psr_status)
        tb_lay.addLayout(btn_row)

        self.tbl_partners = QTableWidget(0, 15)
        self.tbl_partners.setHorizontalHeaderLabels([
            "Sr.", "Name", "Designation", "PAN", "Address", "PSR (%)",
            "Cap Open", "Cur Open", "Cap Intro", "Withdrawals",
            "Remuneration", "Int. on Cap", "Cap Close", "Cur Close", "Prev Cap Close",
        ])
        self.tbl_partners.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.tbl_partners.itemChanged.connect(self._update_psr_label)
        tb_lay.addWidget(self.tbl_partners)
        self.tabs.addTab(tab_b, "B. Owners / Partners / Karta / Trustees")

        # Tab C: Auditor / CA Details
        tab_c = QWidget()
        fc = QFormLayout(tab_c)
        prof_row = QHBoxLayout()
        self.cb_aud_profile = QComboBox()
        btn_load_prof = QPushButton("Load Profile")
        btn_load_prof.clicked.connect(self._load_auditor_profile)
        btn_save_prof = QPushButton("Save as Reusable Profile")
        btn_save_prof.clicked.connect(self._save_auditor_profile)
        prof_row.addWidget(self.cb_aud_profile, 1)
        prof_row.addWidget(btn_load_prof)
        prof_row.addWidget(btn_save_prof)

        self.ed_ca_name = QLineEdit()
        self.ed_ca_desig = QLineEdit("Chartered Accountant")
        self.ed_ca_mno = QLineEdit()
        self.ed_ca_firm = QLineEdit()
        self.ed_ca_frn = QLineEdit()
        self.ed_ca_addr = QLineEdit()
        self.ed_ca_email = QLineEdit()
        self.ed_ca_phone = QLineEdit()
        self.ed_ca_udin = QLineEdit()
        self.ed_ca_partner = QLineEdit()
        self.ed_ca_place = QLineEdit()
        self.ed_ca_date = QLineEdit()

        fc.addRow("Saved Profiles:", prof_row)
        fc.addRow("1. Name of Chartered Accountant:", self.ed_ca_name)
        fc.addRow("2. Designation:", self.ed_ca_desig)
        fc.addRow("3. Membership Number:", self.ed_ca_mno)
        fc.addRow("4. Firm Name:", self.ed_ca_firm)
        fc.addRow("5. Firm Registration No. (FRN):", self.ed_ca_frn)
        fc.addRow("6. Address:", self.ed_ca_addr)
        fc.addRow("7. Email:", self.ed_ca_email)
        fc.addRow("8. Contact Number:", self.ed_ca_phone)
        fc.addRow("9. UDIN (Optional):", self.ed_ca_udin)
        fc.addRow("10. Signing Partner / Proprietor:", self.ed_ca_partner)
        fc.addRow("11. Place of Signing:", self.ed_ca_place)
        fc.addRow("12. Date of Signing:", self.ed_ca_date)
        self.tabs.addTab(tab_c, "C. Auditor / CA Details")

    def _on_entity_type_changed(self, text: str):
        self.lbl_llp_warn.setVisible("LLP" in text)
        default_term = ENTITY_TERMINOLOGY_DEFAULTS.get(text, "Owners' Funds")
        idx = self.cb_terminology.findText(default_term)
        if idx >= 0:
            self.cb_terminology.setCurrentIndex(idx)

    def _add_partner_row(self):
        r = self.tbl_partners.rowCount()
        self.tbl_partners.insertRow(r)
        defaults = [str(r + 1), "", "Partner", "", "", "0.00", "0.00", "0.00", "0.00", "0.00", "0.00", "0.00", "0.00", "0.00", "0.00"]
        for c, val in enumerate(defaults):
            self.tbl_partners.setItem(r, c, QTableWidgetItem(val))

    def _remove_partner_row(self):
        row = self.tbl_partners.currentRow()
        if row >= 0:
            self.tbl_partners.removeRow(row)
            self._update_psr_label()

    def _update_psr_label(self):
        total = ZERO
        for r in range(self.tbl_partners.rowCount()):
            it = self.tbl_partners.item(r, 5)
            if it:
                total += to_decimal(it.text())
        self.lbl_psr_status.setText(f"Total PSR: {total:.2f}%")
        if total == Decimal("100.00"):
            self.lbl_psr_status.setStyleSheet("color: #16A34A; font-weight: bold;")
        else:
            self.lbl_psr_status.setStyleSheet("color: #D97706; font-weight: bold;")

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        self.cb_aud_profile.clear()
        for prof in self.ctx.repo.list_auditor_profiles():
            self.cb_aud_profile.addItem(f"{prof['profile_name']} ({prof['frn']})", prof)

        if not fy_id:
            return
        info = self.ctx.repo.get_entity_info(fy_id) or {}
        self.ed_entity_name.setText(info.get("entity_name", ""))
        self.ed_trade_name.setText(info.get("trade_name", ""))
        self.cb_entity_type.setCurrentText(info.get("entity_type", "Proprietorship"))
        self.cb_terminology.setCurrentText(info.get("terminology", "Owners' Funds"))
        self.ed_reg_no.setText(info.get("registration_no", ""))
        self.ed_pan.setText(info.get("pan", ""))
        self.ed_tan.setText(info.get("tan", ""))
        self.ed_gstin.setText(info.get("gstin", ""))
        self.ed_address.setText(info.get("address", ""))
        self.ed_nature.setText(info.get("nature_of_business", ""))
        self.ed_activity.setText(info.get("principal_activity", ""))
        self.ed_email.setText(info.get("email", ""))
        self.ed_contact.setText(info.get("contact_number", ""))
        self.ed_commencement.setText(format_date_dmy(info.get("date_of_commencement", "")))
        self.ed_date_fs.setText(format_date_dmy(info.get("date_of_fs", "")))
        self.ed_currency.setText(info.get("currency", "INR"))
        self.cb_unit.setCurrentText(info.get("reporting_unit", "Rupees"))
        self.ed_prev_fy.setText(info.get("previous_fy", ""))
        self.chk_first_fs.setChecked(bool(info.get("is_first_fs")))
        self.chk_comparatives.setChecked(bool(info.get("comparatives_applicable", 1)))

        partners = self.ctx.repo.get_owners_partners(fy_id)
        self.tbl_partners.blockSignals(True)
        self.tbl_partners.setRowCount(len(partners))
        keys = [
            "serial_no", "name", "designation", "pan", "address", "psr_percent",
            "capital_opening", "current_opening", "capital_introduced", "withdrawals",
            "remuneration", "interest_on_capital", "capital_closing", "current_closing",
            "prev_capital_closing",
        ]
        for r, p in enumerate(partners):
            for c, k in enumerate(keys):
                self.tbl_partners.setItem(r, c, QTableWidgetItem(str(p.get(k, ""))))
        self.tbl_partners.blockSignals(False)
        self._update_psr_label()

        aud = self.ctx.repo.get_fy_auditor(fy_id) or {}
        self.ed_ca_name.setText(aud.get("ca_name", ""))
        self.ed_ca_desig.setText(aud.get("designation", "Chartered Accountant"))
        self.ed_ca_mno.setText(aud.get("membership_no", ""))
        self.ed_ca_firm.setText(aud.get("firm_name", ""))
        self.ed_ca_frn.setText(aud.get("frn", ""))
        self.ed_ca_addr.setText(aud.get("address", ""))
        self.ed_ca_email.setText(aud.get("email", ""))
        self.ed_ca_phone.setText(aud.get("contact_number", ""))
        self.ed_ca_udin.setText(aud.get("udin", ""))
        self.ed_ca_partner.setText(aud.get("signing_partner", ""))
        self.ed_ca_place.setText(aud.get("place_of_signing", ""))
        self.ed_ca_date.setText(format_date_dmy(aud.get("date_of_signing", "")))

    def _load_auditor_profile(self):
        prof = self.cb_aud_profile.currentData()
        if not prof:
            return
        self.ed_ca_name.setText(prof.get("ca_name", ""))
        self.ed_ca_desig.setText(prof.get("designation", "Chartered Accountant"))
        self.ed_ca_mno.setText(prof.get("membership_no", ""))
        self.ed_ca_firm.setText(prof.get("firm_name", ""))
        self.ed_ca_frn.setText(prof.get("frn", ""))
        self.ed_ca_addr.setText(prof.get("address", ""))
        self.ed_ca_email.setText(prof.get("email", ""))
        self.ed_ca_phone.setText(prof.get("contact_number", ""))
        self.ed_ca_udin.setText(prof.get("udin", ""))
        self.ed_ca_partner.setText(prof.get("signing_partner", ""))
        self.ed_ca_place.setText(prof.get("place_of_signing", ""))
        self.ed_ca_date.setText(format_date_dmy(prof.get("date_of_signing", "")))

    def _save_auditor_profile(self):
        data = {
            "ca_name": self.ed_ca_name.text(),
            "designation": self.ed_ca_desig.text(),
            "membership_no": self.ed_ca_mno.text(),
            "firm_name": self.ed_ca_firm.text(),
            "frn": self.ed_ca_frn.text(),
            "address": self.ed_ca_addr.text(),
            "email": self.ed_ca_email.text(),
            "contact_number": self.ed_ca_phone.text(),
            "udin": self.ed_ca_udin.text(),
            "signing_partner": self.ed_ca_partner.text(),
            "place_of_signing": self.ed_ca_place.text(),
            "date_of_signing": self.ed_ca_date.text(),
        }
        self.ctx.repo.save_auditor_profile(data)
        self.refresh()
        QMessageBox.information(self, "Saved", "Auditor profile saved for reuse across projects.")

    def _save_all(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Open or create a Financial Year project first.")
            return
        if not self.ed_entity_name.text().strip():
            QMessageBox.warning(self, "Validation", "Name of Entity is required.")
            return

        self.ctx.repo.save_entity_info(fy_id, {
            "entity_name": self.ed_entity_name.text().strip(),
            "trade_name": self.ed_trade_name.text().strip(),
            "entity_type": self.cb_entity_type.currentText(),
            "terminology": self.cb_terminology.currentText(),
            "registration_no": self.ed_reg_no.text().strip(),
            "pan": self.ed_pan.text().strip(),
            "tan": self.ed_tan.text().strip(),
            "gstin": self.ed_gstin.text().strip(),
            "address": self.ed_address.text().strip(),
            "nature_of_business": self.ed_nature.text().strip(),
            "principal_activity": self.ed_activity.text().strip(),
            "email": self.ed_email.text().strip(),
            "contact_number": self.ed_contact.text().strip(),
            "date_of_commencement": self.ed_commencement.text().strip(),
            "date_of_fs": self.ed_date_fs.text().strip(),
            "currency": self.ed_currency.text().strip(),
            "reporting_unit": self.cb_unit.currentText(),
            "previous_fy": self.ed_prev_fy.text().strip(),
            "is_first_fs": self.chk_first_fs.isChecked(),
            "comparatives_applicable": self.chk_comparatives.isChecked(),
        })

        partners = []
        keys = [
            "serial_no", "name", "designation", "pan", "address", "psr_percent",
            "capital_opening", "current_opening", "capital_introduced", "withdrawals",
            "remuneration", "interest_on_capital", "capital_closing", "current_closing",
            "prev_capital_closing",
        ]
        for r in range(self.tbl_partners.rowCount()):
            row_dict = {}
            for c, k in enumerate(keys):
                it = self.tbl_partners.item(r, c)
                row_dict[k] = it.text().strip() if it else ""
            if row_dict.get("name"):
                partners.append(row_dict)

        if "Partnership" in self.cb_entity_type.currentText() and partners:
            total_psr = sum((to_decimal(p["psr_percent"]) for p in partners), ZERO)
            if total_psr != Decimal("100.00"):
                QMessageBox.warning(self, "PSR Warning", f"Partners' profit-sharing ratios total {total_psr}% (should be 100%).")

        self.ctx.repo.replace_owners_partners(fy_id, partners)

        self.ctx.repo.save_fy_auditor(fy_id, {
            "ca_name": self.ed_ca_name.text(),
            "designation": self.ed_ca_desig.text(),
            "membership_no": self.ed_ca_mno.text(),
            "firm_name": self.ed_ca_firm.text(),
            "frn": self.ed_ca_frn.text(),
            "address": self.ed_ca_addr.text(),
            "email": self.ed_ca_email.text(),
            "contact_number": self.ed_ca_phone.text(),
            "udin": self.ed_ca_udin.text(),
            "signing_partner": self.ed_ca_partner.text(),
            "place_of_signing": self.ed_ca_place.text(),
            "date_of_signing": self.ed_ca_date.text(),
        })
        QMessageBox.information(self, "Saved", "Entity, Owner/Partner, and Auditor details saved.")
