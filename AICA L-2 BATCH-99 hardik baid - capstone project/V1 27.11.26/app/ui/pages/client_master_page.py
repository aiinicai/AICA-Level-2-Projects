"""Client Master & Financial Year Project Management Page (Section 5 & 20)."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox, QFormLayout,
    QLineEdit, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QCheckBox,
)
from app.models.enums import EntityType
from app.ui.context import AppContext


class ClientMasterPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        hdr = QLabel("Client Master & Financial Year Projects")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(hdr)

        top = QHBoxLayout()

        # Left: Create New Client
        grp_client = QGroupBox("Create New Client")
        fc = QFormLayout(grp_client)
        self.ed_cname = QLineEdit()
        self.ed_cname.setPlaceholderText("e.g., M/s Sharma Traders")
        self.cb_ctype = QComboBox()
        self.cb_ctype.addItems([e.value for e in EntityType])
        self.ed_pan = QLineEdit()
        self.ed_gstin = QLineEdit()
        self.ed_email = QLineEdit()
        self.ed_phone = QLineEdit()
        fc.addRow("Client / Entity Name *:", self.ed_cname)
        fc.addRow("Entity Type *:", self.cb_ctype)
        fc.addRow("PAN:", self.ed_pan)
        fc.addRow("GSTIN:", self.ed_gstin)
        fc.addRow("Email:", self.ed_email)
        fc.addRow("Contact No.:", self.ed_phone)

        btn_create_client = QPushButton("Save New Client")
        btn_create_client.setProperty("primary", "true")
        btn_create_client.clicked.connect(self._create_client)
        fc.addRow("", btn_create_client)
        top.addWidget(grp_client)

        # Right: Create Financial Year Project
        grp_fy = QGroupBox("Create New Financial Year Project")
        ffy = QFormLayout(grp_fy)
        self.cb_fy_client = QComboBox()
        self.ed_fy_label = QLineEdit("2025-26")
        self.ed_start = QLineEdit("2025-04-01")
        self.ed_end = QLineEdit("2026-03-31")
        self.ed_prev_fy = QLineEdit("2024-25")
        self.chk_first_fs = QCheckBox("First Financial Statement (Disable Comparatives)")
        self.cb_carry_from = QComboBox()
        self.cb_carry_from.addItem("None (Fresh Project)", None)

        ffy.addRow("Select Client *:", self.cb_fy_client)
        ffy.addRow("Financial Year *:", self.ed_fy_label)
        ffy.addRow("Start Date (YYYY-MM-DD):", self.ed_start)
        ffy.addRow("End Date (YYYY-MM-DD):", self.ed_end)
        ffy.addRow("Previous FY:", self.ed_prev_fy)
        ffy.addRow("", self.chk_first_fs)
        ffy.addRow("Carry Forward From:", self.cb_carry_from)

        btn_create_fy = QPushButton("Create FY Project & Open")
        btn_create_fy.setProperty("primary", "true")
        btn_create_fy.clicked.connect(self._create_fy)
        ffy.addRow("", btn_create_fy)
        top.addWidget(grp_fy)

        layout.addLayout(top)

        # Existing Projects Table
        grp_list = QGroupBox("All Clients & Financial Year Projects")
        gl = QVBoxLayout(grp_list)
        self.tbl = QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels([
            "Code", "Client Name", "Entity Type", "FY", "TB Status", "Mapping", "FS Status", "Action"
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl.setAlternatingRowColors(True)
        gl.addWidget(self.tbl)
        layout.addWidget(grp_list, 1)

    def refresh(self):
        clients = self.ctx.repo.list_clients()
        self.cb_fy_client.clear()
        for c in clients:
            self.cb_fy_client.addItem(f"{c['client_code']} - {c['name']}", c["id"])

        fys = self.ctx.repo.list_financial_years()
        self.cb_carry_from.clear()
        self.cb_carry_from.addItem("None (Fresh Project)", None)
        for f in fys:
            self.cb_carry_from.addItem(f"{f['client_name']} ({f['fy_label']})", f["id"])

        self.tbl.setRowCount(len(fys))
        for r, f in enumerate(fys):
            self.tbl.setItem(r, 0, QTableWidgetItem(f["client_code"]))
            self.tbl.setItem(r, 1, QTableWidgetItem(f["client_name"]))
            self.tbl.setItem(r, 2, QTableWidgetItem(f["entity_type"]))
            self.tbl.setItem(r, 3, QTableWidgetItem(f["fy_label"]))
            self.tbl.setItem(r, 4, QTableWidgetItem(f["tb_status"]))
            self.tbl.setItem(r, 5, QTableWidgetItem(f["mapping_status"]))
            self.tbl.setItem(r, 6, QTableWidgetItem(f["fs_status"]))
            btn = QPushButton("Open Project")
            btn.setProperty("primary", "true")
            cid, fid = f["client_id"], f["id"]
            btn.clicked.connect(lambda _, c=cid, x=fid: self._open(c, x))
            self.tbl.setCellWidget(r, 7, btn)

    def _create_client(self):
        name = self.ed_cname.text().strip()
        if not name:
            QMessageBox.warning(self, "Validation", "Client / Entity Name is required.")
            return
        etype = self.cb_ctype.currentText()
        if "LLP" in etype:
            QMessageBox.warning(
                self,
                "LLP Framework Warning",
                "The ICAI Guidance Note on Financial Statements of Non-Corporate Entities excludes LLPs. A separate LLP financial reporting framework is required.",
            )
        self.ctx.repo.create_client(
            name=name,
            entity_type=etype,
            pan=self.ed_pan.text(),
            gstin=self.ed_gstin.text(),
            contact_email=self.ed_email.text(),
            contact_phone=self.ed_phone.text(),
            clients_root=self.ctx.paths["clients_dir"],
        )
        self.ed_cname.clear()
        self.ed_pan.clear()
        self.ed_gstin.clear()
        self.refresh()
        QMessageBox.information(self, "Saved", f"Client '{name}' created successfully.")

    def _create_fy(self):
        client_id = self.cb_fy_client.currentData()
        if not client_id:
            QMessageBox.warning(self, "Validation", "Please create and select a Client first.")
            return
        fy_label = self.ed_fy_label.text().strip()
        if not fy_label:
            QMessageBox.warning(self, "Validation", "Financial Year label is required.")
            return
        try:
            fy_id = self.ctx.repo.create_financial_year(
                client_id=client_id,
                fy_label=fy_label,
                start_date=self.ed_start.text().strip(),
                end_date=self.ed_end.text().strip(),
                previous_fy_label=self.ed_prev_fy.text().strip(),
                is_first_fs=self.chk_first_fs.isChecked(),
                comparatives_applicable=not self.chk_first_fs.isChecked(),
                clients_root=self.ctx.paths["clients_dir"],
            )
            carry_id = self.cb_carry_from.currentData()
            if carry_id:
                self.ctx.repo.carry_forward_from_fy(carry_id, fy_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Could not create FY project: {exc}")
            return
        self.refresh()
        self._open(client_id, fy_id)

    def _open(self, client_id: int, fy_id: int):
        self.ctx.set_active_project(client_id, fy_id)
        if self.ctx.navigate_to:
            self.ctx.navigate_to("entity_info")
