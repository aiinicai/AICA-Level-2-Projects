"""5-Tab Client Business Profile Input Form with tooltips and Pydantic validation."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QDoubleValidator, QIntValidator
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import (
    BUSINESS_NATURES,
    CONSTITUTIONS,
    DEFAULT_FY,
    INDIAN_STATES,
    REGISTRATION_KEYS,
    SUPPORTED_FYS,
)
from app.models.client import (
    ClientAssessmentInput,
    EntityProfile,
    ExistingRegistrations,
    Financials,
    PaymentsTransactions,
    People,
)


def _num_edit(placeholder: str, tooltip: str, is_int: bool = False, allow_neg: bool = False) -> QLineEdit:
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    edit.setToolTip(tooltip)
    if is_int:
        v = QIntValidator(0, 10_000_000, edit)
    else:
        bottom = -1e14 if allow_neg else 0.0
        v = QDoubleValidator(bottom, 1e14, 2, edit)
        v.setNotation(QDoubleValidator.Notation.StandardNotation)
    edit.setValidator(v)
    return edit


def _parse_opt_float(edit: QLineEdit) -> Optional[float]:
    txt = edit.text().strip().replace(",", "")
    if not txt:
        return None
    return float(txt)


def _parse_float(edit: QLineEdit, default: float = 0.0) -> float:
    val = _parse_opt_float(edit)
    return default if val is None else val


def _parse_opt_int(edit: QLineEdit) -> Optional[int]:
    txt = edit.text().strip().replace(",", "")
    if not txt:
        return None
    return int(txt)


class ClientInputTabs(QWidget):
    """Tabbed input form covering Entity, Financials, People, Payments, and Existing Registrations."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        # Top quick-action bar
        bar = QHBoxLayout()
        info_lbl = QLabel(
            "Enter client details across the 5 tabs. Leave unknown thresholds blank to trigger 'Review / Borderline'."
        )
        info_lbl.setStyleSheet("color: #475569; font-style: italic;")
        bar.addWidget(info_lbl)
        bar.addStretch()

        sample_btn = QPushButton("Load Sample Pvt Ltd")
        sample_btn.setObjectName("secondaryBtn")
        sample_btn.setToolTip("Populate a realistic sample Private Limited company for quick testing.")
        sample_btn.clicked.connect(self.load_sample_data)
        bar.addWidget(sample_btn)

        clear_btn = QPushButton("Reset Form")
        clear_btn.setObjectName("secondaryBtn")
        clear_btn.clicked.connect(self.reset_form)
        bar.addWidget(clear_btn)
        root.addLayout(bar)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        self._build_tab1_entity()
        self._build_tab2_financials()
        self._build_tab3_people()
        self._build_tab4_payments()
        self._build_tab5_registrations()

    # ------------------------------------------------------------------ Tab 1
    def _build_tab1_entity(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(10)

        self.client_name = QLineEdit()
        self.client_name.setPlaceholderText("e.g., Apex Precision Components Pvt. Ltd.")
        self.client_name.setToolTip("Full legal or trade name of the client entity.")

        self.pan = QLineEdit()
        self.pan.setPlaceholderText("e.g., AABCA1234E (10 chars)")
        self.pan.setMaxLength(10)
        self.pan.setToolTip("10-character PAN (5 letters, 4 digits, 1 letter). Leave blank if not yet allotted.")

        self.constitution = QComboBox()
        self.constitution.addItems(CONSTITUTIONS)
        self.constitution.setCurrentText("Private Ltd")
        self.constitution.setToolTip("Legal form of the business; drives Companies Act, LLP, and ITR form rules.")

        self.fy_combo = QComboBox()
        self.fy_combo.addItems(SUPPORTED_FYS)
        self.fy_combo.setCurrentText(DEFAULT_FY)
        self.fy_combo.setToolTip("Financial Year being assessed (note: Income-tax Act, 2025 applies from FY 2026-27).")

        self.inc_date = QDateEdit()
        self.inc_date.setCalendarPopup(True)
        self.inc_date.setDate(QDate(2020, 4, 1))
        self.inc_date.setToolTip("Date of incorporation or commencement of business.")

        self.states_list = QListWidget()
        self.states_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self.states_list.setMaximumHeight(130)
        self.states_list.setToolTip("Select all Indian states/UTs where the client has offices or supplies.")
        for st in INDIAN_STATES:
            item = QListWidgetItem(st)
            self.states_list.addItem(item)
            if st == "Maharashtra":
                item.setSelected(True)

        self.special_state_chk = QCheckBox("Operates in GST Special Category State (NE States / HP / UK / J&K)")
        self.special_state_chk.setToolTip("Lowers GST registration threshold to INR 10L / 20L.")

        self.nature_checks: Dict[str, QCheckBox] = {}
        nature_box = QWidget()
        nature_grid = QGridLayout(nature_box)
        nature_grid.setContentsMargins(0, 0, 0, 0)
        for idx, nat in enumerate(BUSINESS_NATURES):
            chk = QCheckBox(nat)
            chk.setToolTip(f"Check if entity is engaged in {nat}.")
            if nat == "Services":
                chk.setChecked(True)
            self.nature_checks[nat] = chk
            nature_grid.addWidget(chk, idx // 3, idx % 3)

        self.listed_chk = QCheckBox("Listed on a recognised Stock Exchange")
        self.listed_chk.setToolTip("Triggers SEBI LODR, Independent/Woman Director, KMP, Secretarial Audit, Ind AS.")

        self.fdi_chk = QCheckBox("Has Foreign Direct Investment (FDI) / Foreign Shareholding")
        self.fdi_chk.setToolTip("Triggers FEMA FLA/FC-GPR review and Companies Act BEN-2 (SBO) review.")

        form.addRow("Client Name *:", self.client_name)
        form.addRow("PAN:", self.pan)
        form.addRow("Constitution:", self.constitution)
        form.addRow("Financial Year Assessed:", self.fy_combo)
        form.addRow("Date of Incorporation:", self.inc_date)
        form.addRow("State(s) of Operation:", self.states_list)
        form.addRow("", self.special_state_chk)
        form.addRow("Nature of Business:", nature_box)
        form.addRow("Listing Status:", self.listed_chk)
        form.addRow("Foreign Holding (FDI):", self.fdi_chk)

        scroll.setWidget(w)
        self.tabs.addTab(scroll, "1. Entity Profile")

    # ------------------------------------------------------------------ Tab 2
    def _build_tab2_financials(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(8)

        self.turnover_curr = _num_edit("INR (blank = unknown)", "Current FY turnover in INR. Used for Tax Audit, MSME, etc.")
        self.turnover_prev = _num_edit("INR (blank = unknown)", "Immediately preceding FY turnover in INR. Used for CSR, s.194Q, e-Invoicing, Small Co.")
        self.agg_gst_turnover = _num_edit("INR (defaults to current turnover if blank)", "PAN-India aggregate turnover for GST threshold & GSTR-9/9C.")
        self.export_turnover = _num_edit("0", "Annual export turnover of goods/services in INR (triggers IEC/LUT).")
        self.net_profit = _num_edit("INR", "Net profit as per financials (triggers CSR s.135 if >= INR 5 Cr).", allow_neg=True)
        self.net_worth = _num_edit("INR", "Paid-up capital + free reserves (CSR >= 500 Cr, Ind AS >= 250 Cr).", allow_neg=True)
        self.paid_up_capital = _num_edit("0", "Paid-up share capital / partner contribution in INR (Small Co <= 4 Cr, KMP >= 10 Cr).")
        self.reserves = _num_edit("0", "Reserves & surplus in INR.", allow_neg=True)
        self.borrowings = _num_edit("0", "Total borrowings from banks/FIs/deposits in INR (Internal Audit / Secretarial Audit).")
        self.public_deposits = _num_edit("0", "Public deposits / exempted receipts u/s 73 (DPT-3).")
        self.inv_pm = _num_edit("INR", "Investment in Plant & Machinery / Equipment (WDV per ITR) for MSME classification.")
        self.cash_rec_pct = _num_edit("0", "Cash receipts as % of total receipts (<= 5% unlocks INR 10 Cr Tax Audit limit).")
        self.cash_pay_pct = _num_edit("0", "Cash payments as % of total payments (<= 5% unlocks INR 10 Cr Tax Audit limit).")
        self.book_profit = _num_edit("INR", "Book profit for MAT u/s 115JB / AMT u/s 115JC.", allow_neg=True)
        self.total_assets = _num_edit("INR", "Total assets as per Balance Sheet.")
        self.tp_txn = _num_edit("0", "International or Specified Domestic Transactions value in INR (Form 3CEB).")
        self.msme_overdue = _num_edit("0", "Dues to Micro/Small suppliers overdue > 45 days as on 31 Mar (s.43B(h) & MSME-1).")

        form.addRow("Turnover (Current FY):", self.turnover_curr)
        form.addRow("Turnover (Previous FY):", self.turnover_prev)
        form.addRow("Aggregate Turnover (GST Basis):", self.agg_gst_turnover)
        form.addRow("Export Turnover:", self.export_turnover)
        form.addRow("Net Profit:", self.net_profit)
        form.addRow("Net Worth:", self.net_worth)
        form.addRow("Paid-up Share Capital / Contribution:", self.paid_up_capital)
        form.addRow("Reserves & Surplus:", self.reserves)
        form.addRow("Borrowings (Banks/FIs):", self.borrowings)
        form.addRow("Public / Exempted Deposits:", self.public_deposits)
        form.addRow("Investment in Plant & Machinery:", self.inv_pm)
        form.addRow("Cash Receipts (%):", self.cash_rec_pct)
        form.addRow("Cash Payments (%):", self.cash_pay_pct)
        form.addRow("Book Profit (MAT/AMT):", self.book_profit)
        form.addRow("Total Assets:", self.total_assets)
        form.addRow("Intl / Specified Domestic Txns:", self.tp_txn)
        form.addRow("Overdue Dues to MSME Suppliers (>45d):", self.msme_overdue)

        scroll.setWidget(w)
        self.tabs.addTab(scroll, "2. Financials")

    # ------------------------------------------------------------------ Tab 3
    def _build_tab3_people(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(8)

        self.total_emp = _num_edit("Count (blank = unknown)", "Total regular employees (EPF >= 20, ESI >= 10, POSH >= 10, Gratuity >= 10).", is_int=True)
        self.emp_15k = _num_edit("0", "Employees drawing basic+DA <= INR 15,000/month (compulsory EPF).", is_int=True)
        self.emp_21k = _num_edit("0", "Employees drawing gross wages INR 15,001 to 21,000/month (ESIC ceiling).", is_int=True)
        self.emp_above_21k = _num_edit("0", "Employees drawing > INR 21,000/month.", is_int=True)
        self.contract_labour = _num_edit("0", "Max contract workers on any day (CLRA >= 20).", is_int=True)
        self.female_emp = _num_edit("0", "Number of female employees (Maternity Benefit / POSH).", is_int=True)
        self.directors_count = QSpinBox()
        self.directors_count.setRange(0, 100)
        self.directors_count.setValue(2)
        self.directors_count.setToolTip("Number of Directors (Company) or Partners (LLP/Firm).")

        self.women_dir_count = QSpinBox()
        self.women_dir_count.setRange(0, 50)
        self.women_dir_count.setToolTip("Women Directors currently on the Board.")

        self.indep_dir_count = QSpinBox()
        self.indep_dir_count.setRange(0, 50)
        self.indep_dir_count.setToolTip("Independent Directors currently on the Board.")

        self.kmp_chk = QCheckBox("Full-time KMP (CS / CFO / MD) already in place")
        self.kmp_chk.setToolTip("Check if a Whole-time Company Secretary / CFO is already appointed.")

        self.establishments = QSpinBox()
        self.establishments.setRange(0, 500)
        self.establishments.setValue(1)
        self.establishments.setToolTip("Total offices, branches, or shops (Shops & Establishment / PT).")

        form.addRow("Total Employees:", self.total_emp)
        form.addRow("Employees <= INR 15,000/m:", self.emp_15k)
        form.addRow("Employees INR 15,001–21,000/m:", self.emp_21k)
        form.addRow("Employees > INR 21,000/m:", self.emp_above_21k)
        form.addRow("Contract Labour Count:", self.contract_labour)
        form.addRow("Female Employees:", self.female_emp)
        form.addRow("Directors / Partners Count:", self.directors_count)
        form.addRow("Women Directors:", self.women_dir_count)
        form.addRow("Independent Directors:", self.indep_dir_count)
        form.addRow("KMP Status:", self.kmp_chk)
        form.addRow("Establishments / Branches:", self.establishments)

        scroll.setWidget(w)
        self.tabs.addTab(scroll, "3. People")

    # ------------------------------------------------------------------ Tab 4
    def _build_tab4_payments(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(8)

        self.pay_salary = _num_edit("0", "Annual salary paid (s.192 TDS).")
        self.pay_contractor = _num_edit("0", "Annual contractor payments (s.194C TDS if > INR 1,00,000).")
        self.pay_prof = _num_edit("0", "Annual professional/technical fees (s.194J TDS if > INR 50,000 / 30,000).")
        self.pay_rent = _num_edit("0", "Annual rent for premises/machinery (s.194I TDS if > INR 2,40,000).")
        self.pay_comm = _num_edit("0", "Annual commission/brokerage (s.194H TDS if > INR 20,000 / 15,000).")
        self.pay_interest = _num_edit("0", "Annual non-bank interest paid (s.194A TDS if > INR 5,000).")
        self.pay_goods = _num_edit("0", "Annual goods purchases from a single seller (s.194Q if > INR 50L & prev TO > 10Cr).")
        self.pay_property = _num_edit("0", "Immovable property purchase value (s.194IA 1% TDS if >= INR 50L).")
        self.pay_nonres = _num_edit("0", "Annual payments to non-residents (s.195, Form 15CA/15CB, Form 27Q).")

        self.interstate_chk = QCheckBox("Makes Inter-State Taxable Supplies (triggers s.24 GST)")
        self.rcm_chk = QCheckBox("Liable under GST Reverse Charge Mechanism (RCM)")
        self.impexp_chk = QCheckBox("Engaged in Imports / Exports (triggers IEC & LUT)")

        form.addRow("Salary (Annual, s.192):", self.pay_salary)
        form.addRow("Contractor Payments (s.194C):", self.pay_contractor)
        form.addRow("Professional / Tech Fees (s.194J):", self.pay_prof)
        form.addRow("Rent Paid (s.194I):", self.pay_rent)
        form.addRow("Commission / Brokerage (s.194H):", self.pay_comm)
        form.addRow("Interest Paid (s.194A):", self.pay_interest)
        form.addRow("Purchase of Goods (s.194Q):", self.pay_goods)
        form.addRow("Property Purchase Value (s.194IA):", self.pay_property)
        form.addRow("Payments to Non-Residents (s.195):", self.pay_nonres)
        form.addRow("GST Inter-State:", self.interstate_chk)
        form.addRow("GST Reverse Charge:", self.rcm_chk)
        form.addRow("Import / Export:", self.impexp_chk)

        scroll.setWidget(w)
        self.tabs.addTab(scroll, "4. Payments & Txns")

    # ------------------------------------------------------------------ Tab 5
    def _build_tab5_registrations(self) -> None:
        w = QWidget()
        layout = QVBoxLayout(w)

        grp = QGroupBox("Existing Registrations Held by Client (Check all that are already obtained)")
        grid = QGridLayout(grp)
        self.reg_checks: Dict[str, QCheckBox] = {}
        for idx, (key, label) in enumerate(REGISTRATION_KEYS):
            chk = QCheckBox(label)
            chk.setToolTip(f"If unchecked and {key} is triggered, ComplianceRadar will flag it as a Registration GAP.")
            self.reg_checks[key] = chk
            grid.addWidget(chk, idx // 2, idx % 2)
        layout.addWidget(grp)

        opt_grp = QGroupBox("Optional Modules")
        opt_lay = QVBoxLayout(opt_grp)
        self.optional_labour_chk = QCheckBox(
            "Include 'Other Labour & State Laws' (Professional Tax, Shops & Est., Gratuity, Bonus, CLRA, POSH, Min. Wages, OSH)"
        )
        self.optional_labour_chk.setChecked(True)
        opt_lay.addWidget(self.optional_labour_chk)
        layout.addWidget(opt_grp)
        layout.addStretch()

        self.tabs.addTab(w, "5. Existing Registrations")

    # ------------------------------------------------------------------ Model I/O
    def to_model(self) -> ClientAssessmentInput:
        """Validate all inputs via Pydantic and return ClientAssessmentInput."""
        selected_states = [
            self.states_list.item(i).text()
            for i in range(self.states_list.count())
            if self.states_list.item(i).isSelected()
        ] or ["Maharashtra"]

        selected_natures = [
            nat for nat, chk in self.nature_checks.items() if chk.isChecked()
        ] or ["Services"]

        qd = self.inc_date.date()
        inc_dt = date(qd.year(), qd.month(), qd.day())

        entity = EntityProfile(
            client_name=self.client_name.text(),
            pan=self.pan.text(),
            constitution=self.constitution.currentText(),
            date_of_incorporation=inc_dt,
            states_of_operation=selected_states,
            special_category_state=self.special_state_chk.isChecked(),
            nature_of_business=selected_natures,
            is_listed=self.listed_chk.isChecked(),
            has_fdi=self.fdi_chk.isChecked(),
            financial_year=self.fy_combo.currentText(),
        )

        financials = Financials(
            turnover_current_fy=_parse_opt_float(self.turnover_curr),
            turnover_previous_fy=_parse_opt_float(self.turnover_prev),
            aggregate_turnover_gst=_parse_opt_float(self.agg_gst_turnover),
            export_turnover=_parse_float(self.export_turnover),
            net_profit=_parse_opt_float(self.net_profit),
            net_worth=_parse_opt_float(self.net_worth),
            paid_up_capital=_parse_float(self.paid_up_capital),
            reserves=_parse_float(self.reserves),
            borrowings=_parse_float(self.borrowings),
            public_deposits=_parse_float(self.public_deposits),
            investment_plant_machinery=_parse_opt_float(self.inv_pm),
            cash_receipts_pct=_parse_float(self.cash_rec_pct),
            cash_payments_pct=_parse_float(self.cash_pay_pct),
            book_profit=_parse_opt_float(self.book_profit),
            total_assets=_parse_opt_float(self.total_assets),
            international_domestic_txn_value=_parse_float(self.tp_txn),
            msme_overdue_amount=_parse_float(self.msme_overdue),
        )

        people = People(
            total_employees=_parse_opt_int(self.total_emp),
            employees_upto_15000=int(_parse_float(self.emp_15k)),
            employees_15001_to_21000=int(_parse_float(self.emp_21k)),
            employees_above_21000=int(_parse_float(self.emp_above_21k)),
            contract_labour_count=int(_parse_float(self.contract_labour)),
            female_employees=int(_parse_float(self.female_emp)),
            directors_partners_count=self.directors_count.value(),
            women_directors_count=self.women_dir_count.value(),
            independent_directors_count=self.indep_dir_count.value(),
            has_kmp_cs_cfo=self.kmp_chk.isChecked(),
            establishments_count=self.establishments.value(),
        )

        payments = PaymentsTransactions(
            salary_annual=_parse_float(self.pay_salary),
            contractor_annual=_parse_float(self.pay_contractor),
            professional_fees_annual=_parse_float(self.pay_prof),
            rent_annual=_parse_float(self.pay_rent),
            commission_annual=_parse_float(self.pay_comm),
            interest_annual=_parse_float(self.pay_interest),
            purchase_of_goods_annual=_parse_float(self.pay_goods),
            property_purchase_value=_parse_float(self.pay_property),
            non_resident_payments_annual=_parse_float(self.pay_nonres),
            interstate_supplies=self.interstate_chk.isChecked(),
            rcm_supplies=self.rcm_chk.isChecked(),
            imports_exports=self.impexp_chk.isChecked(),
        )

        regs = ExistingRegistrations(**{k: chk.isChecked() for k, chk in self.reg_checks.items()})

        return ClientAssessmentInput(
            entity=entity,
            financials=financials,
            people=people,
            payments=payments,
            registrations=regs,
            include_optional_labour=self.optional_labour_chk.isChecked(),
        )

    def load_model(self, data: ClientAssessmentInput) -> None:
        """Populate all 5 tabs from a saved ClientAssessmentInput."""
        e = data.entity
        self.client_name.setText(e.client_name)
        self.pan.setText(e.pan)
        self.constitution.setCurrentText(e.constitution)
        self.fy_combo.setCurrentText(e.financial_year)
        if e.date_of_incorporation:
            self.inc_date.setDate(
                QDate(e.date_of_incorporation.year, e.date_of_incorporation.month, e.date_of_incorporation.day)
            )
        for i in range(self.states_list.count()):
            item = self.states_list.item(i)
            item.setSelected(item.text() in e.states_of_operation)
        self.special_state_chk.setChecked(e.special_category_state)
        for nat, chk in self.nature_checks.items():
            chk.setChecked(nat in e.nature_of_business)
        self.listed_chk.setChecked(e.is_listed)
        self.fdi_chk.setChecked(e.has_fdi)

        f = data.financials
        self._set_opt(self.turnover_curr, f.turnover_current_fy)
        self._set_opt(self.turnover_prev, f.turnover_previous_fy)
        self._set_opt(self.agg_gst_turnover, f.aggregate_turnover_gst)
        self.export_turnover.setText(str(f.export_turnover))
        self._set_opt(self.net_profit, f.net_profit)
        self._set_opt(self.net_worth, f.net_worth)
        self.paid_up_capital.setText(str(f.paid_up_capital))
        self.reserves.setText(str(f.reserves))
        self.borrowings.setText(str(f.borrowings))
        self.public_deposits.setText(str(f.public_deposits))
        self._set_opt(self.inv_pm, f.investment_plant_machinery)
        self.cash_rec_pct.setText(str(f.cash_receipts_pct))
        self.cash_pay_pct.setText(str(f.cash_payments_pct))
        self._set_opt(self.book_profit, f.book_profit)
        self._set_opt(self.total_assets, f.total_assets)
        self.tp_txn.setText(str(f.international_domestic_txn_value))
        self.msme_overdue.setText(str(f.msme_overdue_amount))

        p = data.people
        self._set_opt(self.total_emp, p.total_employees)
        self.emp_15k.setText(str(p.employees_upto_15000))
        self.emp_21k.setText(str(p.employees_15001_to_21000))
        self.emp_above_21k.setText(str(p.employees_above_21000))
        self.contract_labour.setText(str(p.contract_labour_count))
        self.female_emp.setText(str(p.female_employees))
        self.directors_count.setValue(p.directors_partners_count)
        self.women_dir_count.setValue(p.women_directors_count)
        self.indep_dir_count.setValue(p.independent_directors_count)
        self.kmp_chk.setChecked(p.has_kmp_cs_cfo)
        self.establishments.setValue(p.establishments_count)

        pay = data.payments
        self.pay_salary.setText(str(pay.salary_annual))
        self.pay_contractor.setText(str(pay.contractor_annual))
        self.pay_prof.setText(str(pay.professional_fees_annual))
        self.pay_rent.setText(str(pay.rent_annual))
        self.pay_comm.setText(str(pay.commission_annual))
        self.pay_interest.setText(str(pay.interest_annual))
        self.pay_goods.setText(str(pay.purchase_of_goods_annual))
        self.pay_property.setText(str(pay.property_purchase_value))
        self.pay_nonres.setText(str(pay.non_resident_payments_annual))
        self.interstate_chk.setChecked(pay.interstate_supplies)
        self.rcm_chk.setChecked(pay.rcm_supplies)
        self.impexp_chk.setChecked(pay.imports_exports)

        for key, chk in self.reg_checks.items():
            chk.setChecked(data.registrations.has_registration(key))
        self.optional_labour_chk.setChecked(data.include_optional_labour)

    @staticmethod
    def _set_opt(edit: QLineEdit, val: Optional[float | int]) -> None:
        edit.setText("" if val is None else str(val))

    def reset_form(self) -> None:
        blank = ClientAssessmentInput(entity=EntityProfile(client_name="New Client"))
        self.load_model(blank)
        self.client_name.clear()

    def load_sample_data(self) -> None:
        sample = ClientAssessmentInput(
            entity=EntityProfile(
                client_name="Apex Precision Tech Pvt. Ltd.",
                pan="AABCA4821K",
                constitution="Private Ltd",
                date_of_incorporation=date(2021, 6, 15),
                states_of_operation=["Maharashtra", "Karnataka"],
                nature_of_business=["Manufacturing", "Services", "Import/Export"],
                financial_year=DEFAULT_FY,
            ),
            financials=Financials(
                turnover_current_fy=85_000_000,
                turnover_previous_fy=62_000_000,
                aggregate_turnover_gst=85_000_000,
                export_turnover=12_000_000,
                net_profit=7_500_000,
                net_worth=32_000_000,
                paid_up_capital=10_000_000,
                reserves=22_000_000,
                borrowings=15_000_000,
                investment_plant_machinery=28_000_000,
                cash_receipts_pct=1.5,
                cash_payments_pct=2.0,
                msme_overdue_amount=350_000,
            ),
            people=People(
                total_employees=24,
                employees_upto_15000=8,
                employees_15001_to_21000=6,
                employees_above_21000=10,
                contract_labour_count=5,
                female_employees=7,
                directors_partners_count=2,
                establishments_count=2,
            ),
            payments=PaymentsTransactions(
                salary_annual=9_600_000,
                contractor_annual=850_000,
                professional_fees_annual=420_000,
                rent_annual=1_440_000,
                commission_annual=180_000,
                interstate_supplies=True,
                imports_exports=True,
            ),
            registrations=ExistingRegistrations(
                PAN=True,
                TAN=True,
                GSTIN=True,
                MCA_ROC=True,
                UDYAM=False,
                EPF=False,
                ESIC=False,
                IEC=False,
            ),
            include_optional_labour=True,
        )
        self.load_model(sample)
