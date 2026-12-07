"""Client Master & Financial Year Project Management Page (Section 5 & 20)."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox, QFormLayout,
    QLineEdit, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QCheckBox, QDialog, QDialogButtonBox,
)
from app.models.enums import EntityType
from app.ui.context import AppContext
from app.utils.date_utils import format_date_dmy


class EditClientDialog(QDialog):
    def __init__(self, client: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Edit Client — {client['client_code']}")
        self.resize(420, 280)
        lay = QFormLayout(self)

        self.ed_name = QLineEdit(client.get("name", ""))
        self.cb_type = QComboBox()
        self.cb_type.addItems([e.value for e in EntityType])
        self.cb_type.setCurrentText(client.get("entity_type", "Proprietorship"))
        self.ed_pan = QLineEdit(client.get("pan", ""))
        self.ed_gstin = QLineEdit(client.get("gstin", ""))
        self.ed_email = QLineEdit(client.get("contact_email", ""))
        self.ed_phone = QLineEdit(client.get("contact_phone", ""))

        lay.addRow("Client / Entity Name *:", self.ed_name)
        lay.addRow("Entity Type *:", self.cb_type)
        lay.addRow("PAN:", self.ed_pan)
        lay.addRow("GSTIN:", self.ed_gstin)
        lay.addRow("Email:", self.ed_email)
        lay.addRow("Contact No.:", self.ed_phone)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addRow(btns)


class EditFYDialog(QDialog):
    def __init__(self, fy: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Edit FY Project — {fy['client_name']}")
        self.resize(420, 260)
        lay = QFormLayout(self)

        self.ed_fy_label = QLineEdit(fy.get("fy_label", ""))
        self.ed_start = QLineEdit(format_date_dmy(fy.get("start_date", "")))
        self.ed_end = QLineEdit(format_date_dmy(fy.get("end_date", "")))
        self.ed_prev_fy = QLineEdit(fy.get("previous_fy_label", ""))
        self.chk_first_fs = QCheckBox("First Financial Statement (Disable Comparatives)")
        self.chk_first_fs.setChecked(bool(fy.get("is_first_fs")))

        lay.addRow("Financial Year *:", self.ed_fy_label)
        lay.addRow("Start Date (YYYY-MM-DD):", self.ed_start)
        lay.addRow("End Date (YYYY-MM-DD):", self.ed_end)
        lay.addRow("Previous FY:", self.ed_prev_fy)
        lay.addRow("", self.chk_first_fs)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addRow(btns)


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

        # Right: Create Financial Year Project + Client Edit/Delete
        grp_fy = QGroupBox("Manage Client & Create Financial Year Project")
        ffy = QFormLayout(grp_fy)
        client_sel_row = QHBoxLayout()
        self.cb_fy_client = QComboBox()
        btn_edit_client = QPushButton("Edit Client")
        btn_edit_client.clicked.connect(self._edit_selected_client)
        btn_del_client = QPushButton("Delete Client")
        btn_del_client.setProperty("danger", "true")
        btn_del_client.clicked.connect(self._delete_selected_client)
        client_sel_row.addWidget(self.cb_fy_client, 1)
        client_sel_row.addWidget(btn_edit_client)
        client_sel_row.addWidget(btn_del_client)

        self.ed_fy_label = QLineEdit("2025-26")
        self.ed_start = QLineEdit("01-04-2025")
        self.ed_end = QLineEdit("31-03-2026")
        self.ed_prev_fy = QLineEdit("2024-25")
        self.chk_first_fs = QCheckBox("First Financial Statement (Disable Comparatives)")
        self.cb_carry_from = QComboBox()
        self.cb_carry_from.addItem("None (Fresh Project)", None)

        ffy.addRow("Select Client *:", client_sel_row)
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

        # Existing Projects Table with Open / Edit FY / Delete FY
        grp_list = QGroupBox("All Clients & Financial Year Projects")
        gl = QVBoxLayout(grp_list)
        self.tbl = QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels([
            "Code", "Client Name", "Entity Type", "FY", "TB Status", "Mapping", "FS Status", "Actions"
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Interactive)
        self.tbl.setColumnWidth(7, 230)
        self.tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.verticalHeader().setDefaultSectionSize(34)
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

            act_w = QWidget()
            hl = QHBoxLayout(act_w)
            hl.setContentsMargins(2, 2, 2, 2)
            hl.setSpacing(4)
            cid, fid = f["client_id"], f["id"]

            btn_open = QPushButton("Open")
            btn_open.setProperty("primary", "true")
            btn_open.clicked.connect(lambda _, c=cid, x=fid: self._open(c, x))

            btn_edit = QPushButton("Edit FY")
            btn_edit.clicked.connect(lambda _, x=fid: self._edit_fy(x))

            btn_del = QPushButton("Delete FY")
            btn_del.setProperty("danger", "true")
            btn_del.clicked.connect(lambda _, x=fid: self._delete_fy(x))

            hl.addWidget(btn_open)
            hl.addWidget(btn_edit)
            hl.addWidget(btn_del)
            self.tbl.setCellWidget(r, 7, act_w)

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

    def _edit_selected_client(self):
        client_id = self.cb_fy_client.currentData()
        if not client_id:
            QMessageBox.warning(self, "No Client", "Select a Client first.")
            return
        client = self.ctx.repo.get_client(client_id)
        if not client:
            return
        dlg = EditClientDialog(client, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_name = dlg.ed_name.text().strip()
            if not new_name:
                QMessageBox.warning(self, "Validation", "Client name cannot be empty.")
                return
            self.ctx.repo.update_client(
                client_id=client_id,
                name=new_name,
                entity_type=dlg.cb_type.currentText(),
                pan=dlg.ed_pan.text(),
                gstin=dlg.ed_gstin.text(),
                contact_email=dlg.ed_email.text(),
                contact_phone=dlg.ed_phone.text(),
            )
            if self.ctx.active_client_id == client_id and self.ctx.on_project_changed:
                self.ctx.on_project_changed()
            self.refresh()
            QMessageBox.information(self, "Updated", f"Client '{new_name}' updated successfully.")

    def _delete_selected_client(self):
        client_id = self.cb_fy_client.currentData()
        if not client_id:
            QMessageBox.warning(self, "No Client", "Select a Client first.")
            return
        client = self.ctx.repo.get_client(client_id)
        if not client:
            return
        ans = QMessageBox.warning(
            self,
            "Delete Client Master",
            f"Delete client '{client['name']}' ({client['client_code']}) and ALL of its Financial Year projects?\nThis cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.repo.delete_client(client_id)
        if self.ctx.active_client_id == client_id:
            self.ctx.active_client_id = None
            self.ctx.active_fy_id = None
            if self.ctx.on_project_changed:
                self.ctx.on_project_changed()
        self.refresh()
        QMessageBox.information(self, "Deleted", f"Client '{client['name']}' deleted.")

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

    def _edit_fy(self, fy_id: int):
        fy = self.ctx.repo.get_fy(fy_id)
        if not fy:
            return
        dlg = EditFYDialog(fy, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            lbl = dlg.ed_fy_label.text().strip()
            if not lbl:
                QMessageBox.warning(self, "Validation", "Financial Year label cannot be empty.")
                return
            try:
                self.ctx.repo.update_financial_year(
                    fy_id=fy_id,
                    fy_label=lbl,
                    start_date=dlg.ed_start.text(),
                    end_date=dlg.ed_end.text(),
                    previous_fy_label=dlg.ed_prev_fy.text(),
                    is_first_fs=dlg.chk_first_fs.isChecked(),
                )
            except Exception as exc:
                QMessageBox.critical(self, "Error", f"Could not update FY project: {exc}")
                return
            if self.ctx.active_fy_id == fy_id and self.ctx.on_project_changed:
                self.ctx.on_project_changed()
            self.refresh()
            QMessageBox.information(self, "Updated", f"FY project '{lbl}' updated.")

    def _delete_fy(self, fy_id: int):
        fy = self.ctx.repo.get_fy(fy_id)
        if not fy:
            return
        ans = QMessageBox.warning(
            self,
            "Delete FY Project",
            f"Delete Financial Year project '{fy['client_name']} — {fy['fy_label']}' and all its Trial Balance, Mapping, Adjustments & FS data?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.repo.delete_financial_year(fy_id)
        if self.ctx.active_fy_id == fy_id:
            self.ctx.active_fy_id = None
            if self.ctx.on_project_changed:
                self.ctx.on_project_changed()
        self.refresh()
        QMessageBox.information(self, "Deleted", f"FY project '{fy['fy_label']}' deleted.")

    def _open(self, client_id: int, fy_id: int):
        self.ctx.set_active_project(client_id, fy_id)
        if self.ctx.navigate_to:
            self.ctx.navigate_to("entity_info")
