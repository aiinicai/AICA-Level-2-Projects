"""Financial Statement Preview, Traceability Drilldown & Version Control Page (Section 17)."""
import json
import shutil
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QLineEdit,
    QComboBox, QTextEdit, QDialog, QFileDialog, QInputDialog,
)
from app.utils.decimal_utils import format_indian_number, to_decimal, ZERO
from app.ui.context import AppContext


class TraceDialog(QDialog):
    """Shows underlying Trial Balance ledgers & Adjustments for a clicked FS line."""
    def __init__(self, title: str, rows: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Calculation Breakdown — {title}")
        self.resize(720, 380)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>Source Ledgers & Adjustments for:</b> {title}"))
        tbl = QTableWidget(len(rows), 6)
        tbl.setHorizontalHeaderLabels(["Source", "Ledger Name", "Classification", "CY Dr", "CY Cr", "PY Net"])
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for r, row in enumerate(rows):
            tbl.setItem(r, 0, QTableWidgetItem(row.get("source", "")))
            tbl.setItem(r, 1, QTableWidgetItem(row.get("ledger_name", "")))
            tbl.setItem(r, 2, QTableWidgetItem(row.get("classification", "")))
            tbl.setItem(r, 3, QTableWidgetItem(format_indian_number(row.get("cy_debit", 0))))
            tbl.setItem(r, 4, QTableWidgetItem(format_indian_number(row.get("cy_credit", 0))))
            py_net = to_decimal(row.get("py_debit")) - to_decimal(row.get("py_credit"))
            tbl.setItem(r, 5, QTableWidgetItem(format_indian_number(abs(py_net))))
        lay.addWidget(tbl)
        btn = QPushButton("Close")
        btn.clicked.connect(self.accept)
        lay.addWidget(btn)


class FSPreviewPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._bundle = None
        self._font_pt = 10
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        hdr = QLabel("Financial Statement Preview & Traceability")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Search line item...")
        self.ed_search.setMaximumWidth(200)
        self.ed_search.textChanged.connect(self._highlight_search)
        top.addWidget(self.ed_search)

        btn_zin = QPushButton("Zoom +")
        btn_zin.clicked.connect(lambda: self._zoom(1))
        btn_zout = QPushButton("Zoom -")
        btn_zout.clicked.connect(lambda: self._zoom(-1))
        btn_ver = QPushButton("Save Version")
        btn_ver.clicked.connect(self._save_version)
        btn_wp = QPushButton("Attach Working Paper")
        btn_wp.clicked.connect(self._attach_wp)
        btn_ref = QPushButton("Refresh Re-grouping & Calculations")
        btn_ref.setProperty("primary", "true")
        btn_ref.clicked.connect(self.refresh)

        for b in (btn_zin, btn_zout, btn_ver, btn_wp, btn_ref):
            top.addWidget(b)
        layout.addLayout(top)

        self.lbl_bs_status = QLabel("")
        self.lbl_bs_status.setStyleSheet("font-weight: bold; padding: 6px; border-radius: 4px;")
        layout.addWidget(self.lbl_bs_status)

        self.tabs = QTabWidget()
        self.tbl_bs = self._make_table(["Particulars", "Note", "Current Year", "Previous Year"])
        self.tbl_bs.cellDoubleClicked.connect(self._on_bs_trace)

        self.tbl_pl = self._make_table(["Particulars", "Note", "Current Year", "Previous Year"])
        self.tbl_pl.cellDoubleClicked.connect(self._on_pl_trace)

        self.txt_n1_3 = QTextEdit()
        self.txt_n1_3.setReadOnly(True)
        self.tbl_n4_6 = self._make_table(["Note / Particulars", "Current Year", "Previous Year"])
        self.tbl_n7_10 = self._make_table(["Note / Particulars", "Current Year", "Previous Year"])
        self.tbl_n11 = self._make_table(["Asset Class", "Open GB", "Additions", "Disposals", "Close GB", "Open Dep", "CY Dep", "Close Dep", "Net Block"])
        self.tbl_n12_18 = self._make_table(["Note / Particulars", "Current Year", "Previous Year"])
        self.tbl_n19_26 = self._make_table(["Note / Particulars", "Current Year", "Previous Year"])
        self.tbl_cf = self._make_table(["Particulars", "Current Year", "Previous Year"])
        self.tbl_disc = self._make_table(["Category", "Title", "Details", "Current Year", "Previous Year"])
        self.tbl_anx = self._make_table(["Annexure / Ledger Particulars", "Source", "Current Year", "Previous Year"])

        self.tabs.addTab(self.tbl_bs, "Balance Sheet")
        self.tabs.addTab(self.tbl_pl, "Statement of P&L")
        self.tabs.addTab(self.tbl_cf, "Cash Flow Statement")
        self.tabs.addTab(self.txt_n1_3, "Notes 1–3")
        self.tabs.addTab(self.tbl_n4_6, "Notes 4–6")
        self.tabs.addTab(self.tbl_n7_10, "Notes 7–10")
        self.tabs.addTab(self.tbl_n11, "Note 11 (PPE)")
        self.tabs.addTab(self.tbl_n12_18, "Notes 12–18")
        self.tabs.addTab(self.tbl_n19_26, "Notes 19–26")
        self.tabs.addTab(self.tbl_disc, "Additional Disclosures")
        self.tabs.addTab(self.tbl_anx, "Annexures (Ledger-wise)")
        layout.addWidget(self.tabs, 1)

        hint = QLabel("Tip: Double-click any Balance Sheet or Statement of P&L line item to trace its underlying Trial Balance ledgers & Adjustments.")
        hint.setStyleSheet("color: #64748B; font-size: 9pt;")
        layout.addWidget(hint)

    def _make_table(self, headers: list[str]) -> QTableWidget:
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        t.setAlternatingRowColors(True)
        return t

    def _zoom(self, delta: int):
        self._font_pt = max(7, min(16, self._font_pt + delta))
        f = QFont("Segoe UI", self._font_pt)
        for tbl in (self.tbl_bs, self.tbl_pl, self.tbl_n4_6, self.tbl_n7_10, self.tbl_n11, self.tbl_n12_18, self.tbl_n19_26, self.tbl_cf, self.tbl_disc):
            tbl.setFont(f)
        self.txt_n1_3.setFont(f)

    def _highlight_search(self, text: str):
        q = text.strip().lower()
        w = self.tabs.currentWidget()
        if isinstance(w, QTableWidget):
            for r in range(w.rowCount()):
                it = w.item(r, 0)
                match = bool(q and it and q in it.text().lower())
                if it:
                    it.setBackground(Qt.GlobalColor.yellow if match else Qt.GlobalColor.transparent)

    def refresh(self):
        bundle = self.ctx.compute_fs()
        if not bundle:
            return
        self._bundle = bundle
        fs = bundle["fs_result"]
        bs = fs["balance_sheet"]
        pl = fs["profit_and_loss"]
        notes = fs["notes"]

        diff_cy = bs["difference"]["cy"]
        if diff_cy == ZERO:
            self.lbl_bs_status.setText(f"Balance Sheet Tallied | Total Assets = Total {bs['terminology']} & Liabilities = Rs. {format_indian_number(bs['total_assets']['cy'])}")
            self.lbl_bs_status.setStyleSheet("background-color: #DCFCE7; color: #166534; font-weight: bold; padding: 6px; border-radius: 4px;")
        else:
            self.lbl_bs_status.setText(f"Balance Sheet Difference: Rs. {format_indian_number(diff_cy)} (Check Unmapped Ledgers or Adjustments)")
            self.lbl_bs_status.setStyleSheet("background-color: #FEE2E2; color: #991B1B; font-weight: bold; padding: 6px; border-radius: 4px;")

        # Populate Balance Sheet
        bs_rows: list[tuple[str, str, str, str, bool, str]] = []
        bs_rows.append((f"I. {bs['terminology'].upper()} AND LIABILITIES", "", "", "", True, ""))
        bs_rows.append((f"1. {bs['terminology']}", "", "", "", True, ""))
        for it in bs["owners_funds"]:
            bs_rows.append((it["label"], it["note"], self._f(it["cy"]), self._f(it["py"]), bool(it.get("is_header")), it.get("cls", "")))
        bs_rows.append((f"Total {bs['terminology']}", "", self._f(bs["owners_funds_total"]["cy"]), self._f(bs["owners_funds_total"]["py"]), True, ""))
        bs_rows.append(("2. Non-current Liabilities", "", "", "", True, ""))
        for it in bs["non_current_liabilities"]:
            bs_rows.append((it["label"], it["note"], self._f(it["cy"]), self._f(it["py"]), False, it.get("cls", "")))
        bs_rows.append(("Total Non-current Liabilities", "", self._f(bs["ncl_total"]["cy"]), self._f(bs["ncl_total"]["py"]), True, ""))
        bs_rows.append(("3. Current Liabilities", "", "", "", True, ""))
        for it in bs["current_liabilities"]:
            bs_rows.append((it["label"], it["note"], self._f(it["cy"]), self._f(it["py"]), False, it.get("cls", "")))
        bs_rows.append(("Total Current Liabilities", "", self._f(bs["cl_total"]["cy"]), self._f(bs["cl_total"]["py"]), True, ""))
        bs_rows.append(("TOTAL", "", self._f(bs["total_liabilities"]["cy"]), self._f(bs["total_liabilities"]["py"]), True, ""))
        bs_rows.append(("II. ASSETS", "", "", "", True, ""))
        bs_rows.append(("1. Non-current Assets", "", "", "", True, ""))
        for it in bs["non_current_assets"]:
            bs_rows.append((it["label"], it["note"], self._f(it["cy"]), self._f(it["py"]), bool(it.get("is_header")), it.get("cls", "")))
        bs_rows.append(("Total Non-current Assets", "", self._f(bs["nca_total"]["cy"]), self._f(bs["nca_total"]["py"]), True, ""))
        bs_rows.append(("2. Current Assets", "", "", "", True, ""))
        for it in bs["current_assets"]:
            bs_rows.append((it["label"], it["note"], self._f(it["cy"]), self._f(it["py"]), False, it.get("cls", "")))
        bs_rows.append(("Total Current Assets", "", self._f(bs["ca_total"]["cy"]), self._f(bs["ca_total"]["py"]), True, ""))
        bs_rows.append(("TOTAL", "", self._f(bs["total_assets"]["cy"]), self._f(bs["total_assets"]["py"]), True, ""))

        self._fill_4col(self.tbl_bs, bs_rows)

        # Populate Statement of P&L
        pl_rows = []
        for r in pl["rows"]:
            lbl = f"{r['code']}. {r['label']}" if r["code"] else r["label"]
            is_b = bool(r.get("is_total") or r.get("is_subtotal") or r.get("is_header"))
            pl_rows.append((lbl, r["note"], self._f(r["cy"]), self._f(r["py"]), is_b, r.get("orig_note", r["note"])))
        self._fill_4col(self.tbl_pl, pl_rows)

        # Populate Notes 1-3 text
        n1, n2, n3 = notes["1"], notes["2"], notes["3"]
        html = f"<h3>{n1['title']}</h3><p><b>{n1['entity_name']}</b> ({n1['entity_type']})<br/>{n1['principal_activity']}<br/>{n1['address']}<br/>{n1['narrative']}</p>"
        html += f"<h3>{n2['title']}</h3>"
        for p in n2["policies"]:
            html += f"<p><b>{p['heading']}:</b> {p['policy_text']}</p>"
        html += f"<h3>{n3['title']} — 3a Owners'/Partners' Capital Account</h3>"
        if n3["partners"]:
            html += "<table border='1' cellspacing='0' cellpadding='4' width='100%'><tr style='background:#1B2A4A;color:white;'>"
            for h in [
                "Sr. No.", "Name of Partner/ Proprietor/ Owner", "Share of profit/ (loss) (%)",
                "Opening Balance", "Capital Introduced", "Remuneration", "Interest",
                "Withdrawals", "Share of Profit / Loss", "Closing Balance",
            ]:
                html += f"<th>{h}</th>"
            html += "</tr>"
            tot_op = tot_in = tot_rm = tot_it = tot_wd = tot_pr = tot_cl = ZERO
            for idx_p, p in enumerate(n3["partners"], start=1):
                op = to_decimal(p["capital_opening"])
                intro = to_decimal(p["capital_introduced"])
                rem = to_decimal(p["remuneration"])
                intr = to_decimal(p["interest_on_capital"])
                wd = to_decimal(p["withdrawals"])
                prof = to_decimal(p["share_of_profit"])
                cl = op + intro + rem + intr + prof - wd
                tot_op += op; tot_in += intro; tot_rm += rem; tot_it += intr; tot_wd += wd; tot_pr += prof; tot_cl += cl
                html += (
                    f"<tr><td align='center'>{p.get('serial_no', idx_p)}</td><td>{p['name']}</td>"
                    f"<td align='center'>{p['psr_percent']}%</td>"
                    f"<td align='right'>{format_indian_number(op, show_zero_as_dash=True)}</td>"
                    f"<td align='right'>{format_indian_number(intro, show_zero_as_dash=True)}</td>"
                    f"<td align='right'>{format_indian_number(rem, show_zero_as_dash=True)}</td>"
                    f"<td align='right'>{format_indian_number(intr, show_zero_as_dash=True)}</td>"
                    f"<td align='right'>{format_indian_number(wd, show_zero_as_dash=True)}</td>"
                    f"<td align='right'>{format_indian_number(prof, show_zero_as_dash=True)}</td>"
                    f"<td align='right'><b>{format_indian_number(cl, show_zero_as_dash=True)}</b></td></tr>"
                )
            html += (
                f"<tr style='background:#F1F5F9;font-weight:bold;'><td></td><td>Total</td><td></td>"
                f"<td align='right'>{format_indian_number(tot_op, show_zero_as_dash=True)}</td>"
                f"<td align='right'>{format_indian_number(tot_in, show_zero_as_dash=True)}</td>"
                f"<td align='right'>{format_indian_number(tot_rm, show_zero_as_dash=True)}</td>"
                f"<td align='right'>{format_indian_number(tot_it, show_zero_as_dash=True)}</td>"
                f"<td align='right'>{format_indian_number(tot_wd, show_zero_as_dash=True)}</td>"
                f"<td align='right'>{format_indian_number(tot_pr, show_zero_as_dash=True)}</td>"
                f"<td align='right'>{format_indian_number(tot_cl, show_zero_as_dash=True)}</td></tr></table>"
            )
        self.txt_n1_3.setHtml(html)

        # Populate Notes 4-6, 7-10, 12-18, 19-26
        self._fill_notes_table(self.tbl_n4_6, notes, ["4", "5", "6"])
        self._fill_notes_table(self.tbl_n7_10, notes, ["7", "8", "9", "10"])
        self._fill_notes_table(self.tbl_n12_18, notes, ["12", "13", "14", "15", "16", "17", "18"])
        self._fill_notes_table(self.tbl_n19_26, notes, ["19", "20", "21", "22", "23", "24", "25", "26"])

        # Note 11 (PPE + Capital Work in Progress table below)
        sched = notes["11"]["schedule"]
        cwip = notes["11"].get("cwip_schedule", {})
        n11_rows = []
        for bucket in (sched["tangible_by_class"], sched["intangible_by_class"]):
            for cls_name, v in bucket.items():
                n11_rows.append([
                    cls_name, self._f(v["opening_gross_block"]), self._f(v["additions"]),
                    self._f(v["disposals"]), self._f(v["closing_gross_block"]),
                    self._f(v["opening_acc_dep"]), self._f(v["current_year_dep"]),
                    self._f(v["closing_acc_dep"]), self._f(v["closing_net_block"]),
                ])
        n11_rows.append(["", "", "", "", "", "", "", "", ""])
        n11_rows.append(["Capital Work in Progress", "Current Year", "Previous Year", "", "", "", "", "", ""])
        n11_rows.append(["Opening Balance", self._f(cwip.get("opening_cy")), self._f(cwip.get("opening_py")), "", "", "", "", "", ""])
        n11_rows.append(["Add: Additions during the year", self._f(cwip.get("additions_cy")), self._f(cwip.get("additions_py")), "", "", "", "", "", ""])
        n11_rows.append(["Less: Capitalized during the year", self._f(cwip.get("capitalized_cy")), self._f(cwip.get("capitalized_py")), "", "", "", "", "", ""])
        n11_rows.append(["Closing Balance", self._f(cwip.get("closing_cy")), self._f(cwip.get("closing_py")), "", "", "", "", "", ""])
        self.tbl_n11.setRowCount(len(n11_rows))
        for r, vals in enumerate(n11_rows):
            for c, val in enumerate(vals):
                self.tbl_n11.setItem(r, c, QTableWidgetItem(val))

        # Cash Flow (optional)
        cf = bundle["cash_flow"]
        cf_enabled = bool(cf.get("is_applicable") and not cf.get("exemption_availed"))
        self.tabs.setTabVisible(2, cf_enabled)
        if cf_enabled:
            self.tbl_cf.setRowCount(len(cf["rows"]))
            for r, cr in enumerate(cf["rows"]):
                self.tbl_cf.setItem(r, 0, QTableWidgetItem(cr["label"]))
                self.tbl_cf.setItem(r, 1, QTableWidgetItem(self._f(cr["cy"])))
                self.tbl_cf.setItem(r, 2, QTableWidgetItem(self._f(cr["py"])))
        else:
            self.tbl_cf.setRowCount(0)

        # Disclosures
        discs = bundle["disclosures"]
        self.tbl_disc.setRowCount(len(discs))
        for r, d in enumerate(discs):
            self.tbl_disc.setItem(r, 0, QTableWidgetItem(d["category"]))
            self.tbl_disc.setItem(r, 1, QTableWidgetItem(d["title"]))
            self.tbl_disc.setItem(r, 2, QTableWidgetItem(d.get("details", "")))
            self.tbl_disc.setItem(r, 3, QTableWidgetItem(self._f(d.get("cy_amount"))))
            self.tbl_disc.setItem(r, 4, QTableWidgetItem(self._f(d.get("py_amount"))))

        # Annexures (Ledger-wise, separate at the last)
        anx_rows = []
        for anx in fs.get("annexures", []):
            anx_rows.append((anx["title"], "", "", "", True))
            for ln in anx["lines"]:
                anx_rows.append((f"  {ln['ledger_name']}", ln.get("source", ""), self._f(ln["cy"]), self._f(ln["py"]), False))
            anx_rows.append(("  Total", "", self._f(anx["total_cy"]), self._f(anx["total_py"]), True))
        self._fill_4col(self.tbl_anx, [(lbl, src, cy, py, is_b, "") for (lbl, src, cy, py, is_b) in anx_rows])

    def _f(self, v) -> str:
        if v is None:
            return ""
        return format_indian_number(v, show_zero_as_dash=True)

    def _fill_4col(self, tbl: QTableWidget, rows: list[tuple[str, str, str, str, bool, str]]):
        tbl.setRowCount(len(rows))
        bold_f = QFont("Segoe UI", self._font_pt, QFont.Weight.Bold)
        for r, (lbl, note, cy, py, is_b, meta) in enumerate(rows):
            it0 = QTableWidgetItem(lbl)
            it0.setData(Qt.ItemDataRole.UserRole, meta)
            it1 = QTableWidgetItem(note)
            it1.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it2 = QTableWidgetItem(cy)
            it2.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it3 = QTableWidgetItem(py)
            it3.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if is_b:
                for it in (it0, it1, it2, it3):
                    it.setFont(bold_f)
            tbl.setItem(r, 0, it0)
            tbl.setItem(r, 1, it1)
            tbl.setItem(r, 2, it2)
            tbl.setItem(r, 3, it3)

    def _fill_notes_table(self, tbl: QTableWidget, notes: dict, keys: list[str]):
        rows = []
        for k in keys:
            n = notes[k]
            if n.get("is_blank"):
                continue
            rows.append((n["title"], "", "", True))
            note_rows = n.get("rows") or [{"label": ln["ledger_name"], "cy": ln["cy"], "py": ln["py"]} for ln in n.get("lines", [])]
            for nr in note_rows:
                rows.append((f"  {nr.get('label', '')}", self._f(nr["cy"]), self._f(nr["py"]), False))
        tbl.setRowCount(len(rows))
        bold_f = QFont("Segoe UI", self._font_pt, QFont.Weight.Bold)
        for r, (lbl, cy, py, is_b) in enumerate(rows):
            it0 = QTableWidgetItem(lbl)
            it1 = QTableWidgetItem(cy)
            it1.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it2 = QTableWidgetItem(py)
            it2.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if is_b:
                for it in (it0, it1, it2):
                    it.setFont(bold_f)
            tbl.setItem(r, 0, it0)
            tbl.setItem(r, 1, it1)
            tbl.setItem(r, 2, it2)

    def _on_bs_trace(self, row: int, _col: int):
        if not self._bundle:
            return
        it = self.tbl_bs.item(row, 0)
        note_it = self.tbl_bs.item(row, 1)
        note_no = note_it.text() if note_it else ""
        cls_name = it.data(Qt.ItemDataRole.UserRole) if it else ""
        rows = self._bundle["fs_result"]["trace_by_cls"].get(cls_name) or self._bundle["fs_result"]["trace_by_note"].get(note_no, [])
        if rows:
            TraceDialog(it.text(), rows, self).exec()

    def _on_pl_trace(self, row: int, _col: int):
        if not self._bundle:
            return
        it = self.tbl_pl.item(row, 0)
        note_it = self.tbl_pl.item(row, 1)
        note_no = (it.data(Qt.ItemDataRole.UserRole) if it else "") or (note_it.text() if note_it else "")
        rows = self._bundle["fs_result"]["trace_by_note"].get(note_no, [])
        if rows:
            TraceDialog(it.text(), rows, self).exec()

    def _save_version(self):
        if not self._bundle or not self.ctx.active_fy_id:
            return
        labels = ["Draft 1", "Draft 2", "Final Draft", "Final"]
        choice, ok = QInputDialog.getItem(self, "Save Version", "Select Version Label:", labels, 0, True)
        if ok and choice:
            snap = {
                "total_assets": str(self._bundle["fs_result"]["balance_sheet"]["total_assets"]["cy"]),
                "net_profit": str(self._bundle["fs_result"]["profit_and_loss"]["net_profit_cy"]),
            }
            self.ctx.repo.save_fs_version(self.ctx.active_fy_id, choice, snap)
            QMessageBox.information(self, "Version Saved", f"Snapshot saved as '{choice}'.")

    def _attach_wp(self):
        if not self.ctx.active_fy_id:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Attach Supporting Working Paper", "", "All Files (*.*)")
        if not path:
            return
        note_ref, ok = QInputDialog.getText(self, "Note Reference", "Enter Note / Schedule Reference (e.g. Note 11):")
        if not ok:
            return
        folders = self.ctx.get_active_fy_folders()
        dest = folders["Working_Papers"] / Path(path).name if folders else Path(path)
        if folders:
            shutil.copy2(path, dest)
        self.ctx.repo.add_working_paper(self.ctx.active_fy_id, note_ref or "General", Path(path).name, str(dest))
        QMessageBox.information(self, "Attached", f"Working paper saved to:\n{dest}")
