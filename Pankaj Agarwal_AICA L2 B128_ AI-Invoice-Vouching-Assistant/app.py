"""AI Invoice Vouching Assistant - start it with RUN_ME.bat."""
import os, sys, traceback
from pathlib import Path
try:                                    # must load before PyQt on Windows
    import onnxruntime, sklearn         # noqa: F401
except Exception: pass
import engine, pdf_report, report
import pymupdf
from gst_utils import indian_format as money
from PyQt5.QtCore import QDate, QEasingCurve, QRectF, QSize, Qt, QThread, QTimer, QVariantAnimation, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import *

HERE = Path(__file__).parent
# Audit-ink palette: auditors tick in green
INK, GREEN, MINT, PAPER, TEXT, MUTE, LINE = "#0B3B2E", "#12805C", "#CFEBDD", "#F2F6F4", "#17251F", "#5A6B64", "#DCE5E0"
RED, AMBER = "#C4372C", "#B97A00"
RISK = {"High": (RED, "#FBE4E1"), "Medium": (AMBER, "#FCEFCF")}
DECIDE = {"Pending": (MUTE, "#E9EEEB"), "Confirmed": (RED, "#FBE4E1"), "Cleared": (GREEN, "#DDF2E7")}
STYLE = f"""
QWidget{{color:{TEXT};font-size:13px}} QMainWindow,QWidget#page,QStackedWidget{{background:{PAPER}}}
QWidget#side{{background:{INK}}} QWidget#side QLabel{{color:#BFD8CD;background:transparent}} QWidget#side QLabel#brand{{color:white;font-size:20px;font-weight:700}}
QPushButton#nav{{text-align:left;padding:12px 16px;border:none;border-radius:8px;color:#D6E8DF;background:transparent;font-size:14px}}
QPushButton#nav:hover{{background:#14503F}} QPushButton#nav:checked{{background:{MINT};color:{INK};font-weight:700}} QPushButton#nav:disabled{{color:#5F8575}}
QLabel#h1{{font-size:25px;font-weight:700;color:{INK}}} QLabel#h2{{font-size:15px;font-weight:700;color:{INK}}} QLabel#muted{{color:{MUTE}}}
QFrame#card{{background:white;border:1px solid {LINE};border-radius:12px}} QFrame#card QLabel{{background:transparent}}
QPushButton{{background:white;border:1px solid #B5C5BD;border-radius:8px;padding:8px 16px}} QPushButton:hover{{background:#EDF5F1}} QPushButton:focus{{border:2px solid {GREEN}}}
QPushButton:disabled{{color:#93A29B;background:#EEF2F0}}
QPushButton#main{{background:{GREEN};color:white;font-weight:700;border:none;padding:11px 24px;font-size:14px}} QPushButton#main:hover{{background:#0E6B4D}} QPushButton#main:disabled{{background:#8DB7A6}}
QPushButton#confirm{{background:{RED};color:white;font-weight:700;border:none}} QPushButton#confirm:hover{{background:#A52C22}}
QPushButton#clear{{background:{GREEN};color:white;font-weight:700;border:none}} QPushButton#clear:hover{{background:#0E6B4D}}
QLineEdit,QSpinBox,QDateEdit,QComboBox,QPlainTextEdit{{background:white;border:1px solid #BFCDC6;border-radius:7px;padding:7px}}
QLineEdit:focus,QSpinBox:focus,QDateEdit:focus,QComboBox:focus,QPlainTextEdit:focus{{border:2px solid {GREEN}}} QSpinBox:disabled{{color:#93A29B;background:#EEF2F0}}
QListWidget{{background:transparent;border:none;outline:none}} QScrollArea{{border:none;background:transparent}}
QTableWidget{{background:white;alternate-background-color:#F7FAF8;gridline-color:transparent;border:1px solid {LINE};border-radius:10px;selection-background-color:{MINT};selection-color:{TEXT}}}
QTableWidget::item{{padding:6px}} QHeaderView::section{{background:white;color:{MUTE};padding:9px 6px;border:none;border-bottom:2px solid {INK};font-weight:700}}
QProgressBar{{border:none;border-radius:5px;background:#DDE7E2;height:10px;color:transparent}} QProgressBar::chunk{{background:{GREEN};border-radius:5px}}
QWidget#side QProgressBar{{background:#1B5846}} QWidget#side QProgressBar::chunk{{background:#7FD3AE}}
QScrollBar:vertical{{width:10px;background:transparent}} QScrollBar::handle:vertical{{background:#B9C9C1;border-radius:5px;min-height:30px}} QScrollBar::add-line,QScrollBar::sub-line{{height:0;width:0}}
QScrollBar:horizontal{{height:10px;background:transparent}} QScrollBar::handle:horizontal{{background:#B9C9C1;border-radius:5px;min-width:30px}}
"""


def font(px, bold=False):
    f = QFont(QApplication.font()); f.setPixelSize(px); f.setBold(bold); return f


def label(text="", name=None, wrap=False):
    x = QLabel(text); x.setWordWrap(wrap); x.setTextFormat(Qt.PlainText)
    if name: x.setObjectName(name)
    return x


def card(pad=18):
    f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f); v.setContentsMargins(pad, pad - 2, pad, pad - 2); v.setSpacing(8); return f, v


def button(text, name=None, slot=None):
    b = QPushButton(text); b.setCursor(Qt.PointingHandCursor)
    if name: b.setObjectName(name)
    if slot: b.clicked.connect(lambda *_: slot())
    return b


def pill(q, right, y, text, colours):
    """Draws a small rounded tag whose right edge is at `right`; returns its left edge."""
    q.setFont(font(11, True)); w = QFontMetrics(q.font()).horizontalAdvance(text) + 18; r = QRectF(right - w, y, w, 20)
    q.setPen(Qt.NoPen); q.setBrush(QColor(colours[1])); q.drawRoundedRect(r, 10, 10); q.setPen(QColor(colours[0])); q.drawText(r, Qt.AlignCenter, text); return right - w


class Worker(QThread):
    step = pyqtSignal(int, str); done = pyqtSignal(object); failed = pyqtSignal(str)
    def __init__(self, *args): super().__init__(); self.args = args
    def run(self):
        try: self.done.emit(engine.run(*self.args, progress=self.step.emit))
        except Exception as e: traceback.print_exc(); self.failed.emit(str(e))


class Ring(QWidget):
    """Share of vouched entries that agreed."""
    def __init__(self): super().__init__(); self.setMinimumSize(190, 190); self.good = self.n = 0; self.k = 1.0
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHint(QPainter.Antialiasing); s = min(self.width(), self.height()) - 26; r = QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s)
        share = self.good / self.n if self.n else 0
        q.setPen(QPen(QColor("#F0B5AF") if self.n else QColor(LINE), 20, cap=Qt.FlatCap)); q.drawArc(r, 0, 5760)
        q.setPen(QPen(QColor(GREEN), 20, cap=Qt.FlatCap)); q.drawArc(r, 1440, -int(5760 * share * self.k))
        q.setPen(QColor(INK)); q.setFont(font(36, True)); q.drawText(r.adjusted(0, -14, 0, -14), Qt.AlignCenter, f"{share * self.k:.0%}")
        q.setPen(QColor(MUTE)); q.setFont(font(12)); q.drawText(r.adjusted(0, 30, 0, 30), Qt.AlignCenter, "agreed")


class Bars(QWidget):
    """Exceptions by type. Click a row to open those items."""
    picked = pyqtSignal(str)
    def __init__(self): super().__init__(); self.rows = []; self.k = 1.0; self.hot = -1; self.setMouseTracking(True); self.setCursor(Qt.PointingHandCursor)
    def load(self, rows): self.rows = rows; self.setMinimumHeight(len(rows) * 31 + 4); self.update()
    def mouseMoveEvent(self, e): self.hot = e.y() // 31; self.update()
    def leaveEvent(self, _): self.hot = -1; self.update()
    def mousePressEvent(self, e):
        if 0 <= e.y() // 31 < len(self.rows): self.picked.emit(self.rows[e.y() // 31][0])
    def paintEvent(self, _):
        q = QPainter(self); q.setRenderHint(QPainter.Antialiasing); top = max([r[1] for r in self.rows] or [1]); x0 = 165; span = self.width() - x0 - 130
        for i, (name, n, value, risk) in enumerate(self.rows):
            y = i * 31
            if i == self.hot: q.setPen(Qt.NoPen); q.setBrush(QColor("#EDF5F1")); q.drawRoundedRect(QRectF(0, y, self.width(), 30), 6, 6)
            q.setPen(QColor(TEXT)); q.setFont(font(13)); q.drawText(QRectF(8, y, x0 - 10, 30), Qt.AlignVCenter, name)
            w = max(8, span * n / top * self.k); q.setPen(Qt.NoPen); q.setBrush(QColor(RISK[risk][0])); q.drawRoundedRect(QRectF(x0, y + 9, w, 12), 4, 4)
            q.setPen(QColor(TEXT)); q.setFont(font(13, True)); q.drawText(QRectF(x0 + w + 8, y, 30, 30), Qt.AlignVCenter, str(n))
            q.setPen(QColor(MUTE)); q.setFont(font(12)); q.drawText(QRectF(self.width() - 110, y, 102, 30), Qt.AlignVCenter | Qt.AlignRight, money(value))


class ItemCard(QStyledItemDelegate):
    """Draws each exception as a card in the list."""
    def sizeHint(self, o, i): return QSize(100, 74)
    def paint(self, q, o, i):
        e = i.data(Qt.UserRole); on = bool(o.state & QStyle.State_Selected); q.save(); q.setRenderHint(QPainter.Antialiasing); r = QRectF(o.rect).adjusted(1, 3, -7, -3)
        path = QPainterPath(); path.addRoundedRect(r, 10, 10); q.fillPath(path, QColor("#E3F4EB" if on else "white")); q.setPen(QPen(QColor(GREEN if on else LINE), 2 if on else 1)); q.drawPath(path)
        q.setPen(Qt.NoPen); q.setBrush(QColor(RISK[e["Risk"]][0])); q.drawEllipse(QRectF(r.x() + 14, r.y() + 16, 10, 10))
        edge = pill(q, r.right() - 12, r.y() + 11, e["Decision"], DECIDE[e["Decision"]]); x = r.x() + 34
        q.setPen(QColor(INK)); q.setFont(font(14, True)); q.drawText(QRectF(x, r.y() + 10, edge - x - 8, 22), Qt.AlignVCenter, e["Exception"])
        q.setPen(QColor(MUTE)); q.setFont(font(12)); w = r.right() - x - 12
        q.drawText(QRectF(x, r.y() + 36, w, 20), Qt.AlignVCenter, QFontMetrics(q.font()).elidedText(f"{e['Voucher No']}   {e['Vendor']}", Qt.ElideRight, int(w))); q.restore()


class CorrectDialog(QDialog):
    """Lets the auditor type what is really printed when the AI misreads a field."""
    def __init__(self, parent, inv, row, start):
        super().__init__(parent); self.inv, self.row = inv, row; self.setWindowTitle("Correct AI reading"); self.setMinimumWidth(500); self.setStyleSheet("QDialog{background:white}")
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10); v.addWidget(label("What is printed on the invoice?", "h2")); self.pic = QLabel(); self.pic.setAlignment(Qt.AlignCenter); self.pic.setStyleSheet(f"background:#F2F6F4;border:1px solid {LINE};border-radius:8px;padding:6px"); v.addWidget(self.pic)
        g = QGridLayout(); g.setColumnStretch(1, 1); g.setVerticalSpacing(9); self.which = QComboBox(); [self.which.addItem(t[0].upper() + t[1:], n) for n, t in engine.NAMES.items()]; self.read = label(); self.reg = label(); self.edit = QLineEdit()
        for k, (t, w) in enumerate((("Field", self.which), ("AI read", self.read), ("Register shows", self.reg), ("Correct value", self.edit))): g.addWidget(label(t, "muted"), k, 0); g.addWidget(w, k, 1)
        v.addLayout(g); self.err = label("", wrap=True); self.err.setStyleSheet(f"color:{RED};font-weight:700"); self.err.hide(); v.addWidget(self.err)
        v.addWidget(label("Type exactly what the invoice shows, even if the register is different. The change is recorded in your reports. The invoice and register are not altered.", "muted", True))
        h = QHBoxLayout(); h.addStretch(); c = button("Cancel", slot=self.reject); c.setAutoDefault(False); h.addWidget(c); ok = button("Save and check again", "main", self.save); ok.setDefault(True); h.addWidget(ok); v.addLayout(h)
        self.which.setCurrentIndex(max(0, self.which.findData(start))); self.which.currentIndexChanged.connect(self.load); self.load()

    def load(self, *_):
        n = self.which.currentData(); f = self.inv.fields.get(n) or engine.Field(); col = {"invoice_no": "Invoice No", "date": "Invoice Date", "gstin": "Vendor GSTIN", "taxable": "Taxable Value", "total": "Total", "cgst": "CGST", "sgst": "SGST", "igst": "IGST"}.get(n)
        t = engine.show_value(n, f.value); self.read.setText(f"{t}   ({f.confidence:.0%} confidence)"); self.reg.setText(engine.show_value(n, self.row[col]) if self.row is not None and col else "-")
        self.edit.setText("" if f.value is None else t); self.edit.selectAll(); self.edit.setFocus(); self.err.hide(); self.pic.setVisible(bool(f.box))
        if f.box:
            dpr = self.devicePixelRatioF(); x0, y0, x1, y1 = f.box
            with pymupdf.open(self.inv.path) as d:
                pg = d[f.page]; clip = pymupdf.Rect(x0 - 12, y0 - 5, x1 + 12, y1 + 5) & pg.rect; z = min(3.2, 430 / clip.width); p = pg.get_pixmap(matrix=pymupdf.Matrix(z * dpr, z * dpr), clip=clip)
            pm = QPixmap.fromImage(QImage(p.samples, p.width, p.height, p.stride, QImage.Format_RGB888).copy()); pm.setDevicePixelRatio(dpr); self.pic.setPixmap(pm)

    def save(self):
        try: self.value = engine.parse_value(self.which.currentData(), self.edit.text())
        except ValueError as e: self.err.setText(str(e)); self.err.show(); return
        self.name = self.which.currentData(); self.accept()


class Main(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("AI Invoice Vouching Assistant"); self.res = None; self.shown = []; self.dirty = False; self.next_timer = QTimer(self); self.next_timer.setSingleShot(True); self.next_timer.timeout.connect(self.go_next)
        a = QApplication.primaryScreen().availableGeometry(); self.resize(min(1320, a.width() - 40), min(820, a.height() - 60))
        root = QWidget(); self.setCentralWidget(root); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QWidget(); side.setObjectName("side"); side.setAttribute(Qt.WA_StyledBackground); side.setFixedWidth(214); v = QVBoxLayout(side); v.setContentsMargins(14, 24, 14, 20); v.setSpacing(6)
        v.addWidget(label("AI Invoice\nVouching", "brand")); v.addWidget(label("Purchase audit assistant")); v.addSpacing(22); self.nav = []
        for k, t in enumerate(("Set up", "Dashboard", "Exceptions", "All entries")):
            b = button(t, "nav", lambda k=k: self.go_to(k)); b.setCheckable(True); b.setEnabled(k == 0); v.addWidget(b); self.nav.append(b)
        v.addStretch(); self.side_text = label("No review started", wrap=True); self.side_bar = QProgressBar(); self.side_bar.setTextVisible(False); self.side_bar.setFixedHeight(8)
        v.addWidget(self.side_text); v.addWidget(self.side_bar); v.addSpacing(10); v.addWidget(label("Runs on this computer.\nNo data is uploaded.", wrap=True)); h.addWidget(side)
        self.pages = QStackedWidget(); h.addWidget(self.pages, 1)
        for p in (self.page_setup(), self.page_dash(), self.page_exceptions(), self.page_all()): self.pages.addWidget(p)
        self.go_to(0)

    def go_to(self, k):
        self.next_timer.stop()
        self.pages.setCurrentIndex(k); [b.setChecked(i == k) for i, b in enumerate(self.nav)]
        if k == 1: self.animate()
        if k == 2: QTimer.singleShot(0, self.select)

    def page(self, title, sub, extra=()):
        w = QWidget(); w.setObjectName("page"); w.setAttribute(Qt.WA_StyledBackground); v = QVBoxLayout(w); v.setContentsMargins(26, 20, 26, 20); v.setSpacing(12); h = QHBoxLayout(); t = QVBoxLayout(); t.setSpacing(2)
        t.addWidget(label(title, "h1")); s = label(sub, "muted"); t.addWidget(s); h.addLayout(t); h.addStretch()
        for x in extra: h.addWidget(x)
        v.addLayout(h); return w, v, s

    # ---------------- set up
    def page_setup(self):
        w, v, _ = self.page("Set up the audit", "Invoices can be PDFs, scans or phone photos (JPG, PNG), in any layout.")
        f, b = card(22); g = QGridLayout(); g.setColumnStretch(1, 1); g.setVerticalSpacing(11); g.setHorizontalSpacing(14); b.addLayout(g); S = engine.Settings
        self.reg = QLineEdit(str(HERE / "sample_data" / "Purchase_Register.xlsx")); self.fold = QLineEdit(str(HERE / "sample_data" / "invoices")); self.client = QLineEdit("Demo Manufacturing Private Limited"); self.gst = QLineEdit(S.buyer_gstin)
        self.pickset = QComboBox(); self.pickset.addItems(["Sample: 16 mixed formats with 2 phone photos", "Sample: 50 standard invoices", "My own files"]); self.pickset.currentIndexChanged.connect(self.use_sample); g.addWidget(label("Data"), 0, 0); g.addWidget(self.pickset, 0, 1)
        for r, (t, e, fn) in enumerate([("Purchase register", self.reg, self.pick_reg), ("Invoice folder", self.fold, self.pick_fold), ("Client name", self.client, None), ("Client GSTIN", self.gst, None)], 1):
            g.addWidget(label(t), r, 0); g.addWidget(e, r, 1); fn and g.addWidget(button("Browse", slot=fn), r, 2)
        h = QHBoxLayout(); self.d1 = QDateEdit(QDate(S.fy_start.year, S.fy_start.month, S.fy_start.day)); self.d2 = QDateEdit(QDate(S.fy_end.year, S.fy_end.month, S.fy_end.day))
        for d in (self.d1, self.d2): d.setDisplayFormat("dd-MM-yyyy"); d.setMinimumWidth(120)
        h.addWidget(self.d1); h.addWidget(label("to")); h.addWidget(self.d2); h.addStretch(); g.addWidget(label("Year under audit"), 5, 0); g.addLayout(h, 5, 1)
        h = QHBoxLayout(); self.mode = QComboBox(); self.mode.addItems(["Vouch all entries", "Vouch an A/B/C sample"]); self.mode.setMinimumWidth(190); h.addWidget(self.mode); self.pct = []
        for n, p in (("A %", 100), ("B %", 50), ("C %", 25)):
            s = QSpinBox(); s.setRange(0, 100); s.setValue(p); s.setEnabled(False); s.setMinimumWidth(66); self.pct.append(s); h.addSpacing(6); h.addWidget(label(n)); h.addWidget(s)
        self.mode.currentIndexChanged.connect(lambda k: [s.setEnabled(k == 1) for s in self.pct]); h.addStretch(); g.addWidget(label("Selection"), 6, 0); g.addLayout(h, 6, 1)
        g.addWidget(label("A is the top 70% of value, B the next 20%, C the last 10%. Duplicates are always tested on the full register.", "muted", True), 7, 1, 1, 2); v.addWidget(f); self.use_sample(0)
        f, b = card(22); h = QHBoxLayout(); self.go = button("Start vouching", "main", self.start); h.addWidget(self.go); h.addSpacing(12); c = QVBoxLayout(); self.msg = label("Ready to start", "h2"); self.bar = QProgressBar(); self.bar.setTextVisible(False); self.bar.setFixedHeight(10)
        c.addWidget(self.msg); c.addWidget(self.bar); h.addLayout(c, 1); b.addLayout(h); v.addWidget(f); v.addStretch(); return w

    def use_sample(self, k):
        if k < 2: d = HERE / ("sample_data_mixed", "sample_data")[k]; self.reg.setText(str(d / "Purchase_Register.xlsx")); self.fold.setText(str(d / "invoices"))
        else: self.reg.clear(); self.fold.clear()

    def pick_reg(self):
        p, _ = QFileDialog.getOpenFileName(self, "Purchase register", self.reg.text(), "Excel (*.xlsx *.xlsm)"); p and (self.own_files(), self.reg.setText(p))
    def pick_fold(self):
        p = QFileDialog.getExistingDirectory(self, "Invoice folder", self.fold.text()); p and (self.own_files(), self.fold.setText(p))
    def own_files(self): self.pickset.blockSignals(True); self.pickset.setCurrentIndex(2); self.pickset.blockSignals(False)

    def start(self):
        if not self.may_discard("Start again?"): return
        s = engine.Settings(buyer_gstin=self.gst.text().strip().upper(), buyer_name=self.client.text().strip(), fy_start=self.d1.date().toPyDate(), fy_end=self.d2.date().toPyDate(),
                            sample_mode=self.mode.currentIndex() == 1, pct_a=self.pct[0].value(), pct_b=self.pct[1].value(), pct_c=self.pct[2].value())
        if not engine.gstin_is_valid(s.buyer_gstin): QMessageBox.warning(self, "Client GSTIN", "The client GSTIN is not valid. Please check it."); return
        self.go.setEnabled(False); self.w = Worker(self.reg.text(), self.fold.text(), s)
        self.w.step.connect(lambda p, m: (self.bar.setValue(p), self.msg.setText(m))); self.w.done.connect(self.finished); self.w.failed.connect(self.failed); self.w.start()

    def may_discard(self, title):
        """Asks first if there are decisions or remarks that were not saved to PDF or Excel."""
        return not self.dirty or QMessageBox.question(self, title, "Some decisions or remarks are not saved to PDF or Excel yet. They will be lost. Continue?") == QMessageBox.Yes

    def restart(self):
        if not self.may_discard("Start new audit?"): return
        self.res = None; self.shown = []; self.dirty = False; self.list.clear(); self.all.setRowCount(0); self.bars.load([]); self.targets = {}; self.ring.n = self.ring.good = 0
        self.bar.setValue(0); self.msg.setText("Ready to start"); self.side_text.setText("No review started"); self.side_bar.setValue(0)
        [b.setEnabled(k == 0) for k, b in enumerate(self.nav)]; self.go_to(0)

    def closeEvent(self, e): e.accept() if self.may_discard("Close the app?") else e.ignore()

    def failed(self, m): self.go.setEnabled(True); self.msg.setText("Stopped"); QMessageBox.critical(self, "Could not finish", m)

    def finished(self, res):
        self.dirty = False; self.msg.setText("Finished"); self.go.setEnabled(True); [b.setEnabled(True) for b in self.nav]; self.show_results(res); self.go_to(1)

    def show_results(self, res):
        self.res = res; df, ex = res["register"], res["exceptions"]; bad = {e["Voucher No"] for e in ex}; sel = df[df["Selected"]]; val = df.set_index("Voucher No")["Total"]
        self.ring.n = len(sel); self.ring.good = int((~sel["Voucher No"].isin(bad)).sum())
        self.targets = {"Entries vouched": len(sel), "High-risk items": sum(e["Risk"] == "High" for e in ex), "Scans and photos": sum(i.scanned for i in res["invoices"]), "QR codes checked": sum(bool(i.qr) for i in res["invoices"])}
        kinds = list(dict.fromkeys(e["Exception"] for e in ex)); rows = []
        for k in kinds:
            g = [e for e in ex if e["Exception"] == k]; rows.append((k, len(g), sum(val.get(e["Voucher No"], 0) for e in g), g[0]["Risk"]))
        rows.sort(key=lambda r: (r[3] != "High", -r[1], -r[2])); self.bars.load(rows); at = sum(val.get(x, 0) for x in bad)
        self.headline.setText(f"{len(bad - {'-'})} of {len(df)} entries need your attention"); self.dash_sub.setText(f"{self.client.text()}, {res['settings'].fy_start:%d-%m-%Y} to {res['settings'].fy_end:%d-%m-%Y}")
        self.risk_text.setText(f"These entries total Rs. {money(at)}, out of a register of Rs. {money(df['Total'].sum())}. This is the value to review, not a confirmed error.")
        self.filter.blockSignals(True); self.filter.clear(); self.filter.addItems(["All exceptions"] + [r[0] for r in rows]); self.filter.blockSignals(False)
        self.fill_all(); self.fill(); self.review_count()

    # ---------------- dashboard
    def page_dash(self):
        w, v, self.dash_sub = self.page("Dashboard", "", (button("Start new audit", slot=self.restart), button("Export Excel", slot=self.export), button("Save PDF report", "main", self.save_pdf))); h = QHBoxLayout(); h.setSpacing(12); f, b = card(); x = QHBoxLayout(); self.ring = Ring(); x.addWidget(self.ring); c = QVBoxLayout(); c.addStretch()
        self.headline = label("", wrap=True); self.headline.setStyleSheet(f"font-size:21px;font-weight:700;color:{INK}"); self.risk_text = label("", "muted", True); c.addWidget(self.headline); c.addWidget(self.risk_text); r = QHBoxLayout(); r.addWidget(button("Review exceptions", slot=lambda: self.go_to(2))); r.addStretch(); c.addSpacing(6); c.addLayout(r); c.addStretch(); x.addSpacing(10); x.addLayout(c, 1); b.addLayout(x); h.addWidget(f, 3)
        g = QGridLayout(); g.setSpacing(12); self.nums = {}; self.targets = {}
        for k, (t, col) in enumerate((("Entries vouched", INK), ("High-risk items", RED), ("Scans and photos", GREEN), ("QR codes checked", GREEN))):
            f, b = card(14); n = label("0"); n.setStyleSheet(f"font-size:32px;font-weight:700;color:{col}"); b.addWidget(n); b.addWidget(label(t, "muted")); self.nums[t] = n; g.addWidget(f, k // 2, k % 2)
        h.addLayout(g, 2); v.addLayout(h); f, b = card(); r = QHBoxLayout(); r.addWidget(label("Exceptions by type", "h2")); r.addStretch(); r.addWidget(label("Red is high risk, amber is medium. Value of entries in Rs.", "muted")); b.addLayout(r)
        self.bars = Bars(); self.bars.picked.connect(self.open_kind); s = QScrollArea(); s.setWidget(self.bars); s.setWidgetResizable(True); s.viewport().setStyleSheet("background:white"); b.addWidget(s); v.addWidget(f, 1)
        self.anim = QVariantAnimation(self); self.anim.setDuration(800); self.anim.setStartValue(0.0); self.anim.setEndValue(1.0); self.anim.setEasingCurve(QEasingCurve.OutCubic); self.anim.valueChanged.connect(self.frame); return w

    def animate(self): self.anim.stop(); self.anim.start()
    def frame(self, k):
        self.ring.k = self.bars.k = k; self.ring.update(); self.bars.update(); [self.nums[t].setText(str(round(n * k))) for t, n in self.targets.items()]
    def open_kind(self, k): self.filter.setCurrentText(k); self.go_to(2)

    # ---------------- exceptions
    def page_exceptions(self):
        w, v, _ = self.page("Exceptions", "Check each item against the invoice, then decide.", (button("Export Excel", slot=self.export), button("Save PDF report", "main", self.save_pdf))); sp = QSplitter(); sp.setHandleWidth(12); sp.setChildrenCollapsible(False); v.addWidget(sp, 1)
        a = QWidget(); b = QVBoxLayout(a); b.setContentsMargins(0, 0, 0, 0); self.filter = QComboBox(); self.filter.currentIndexChanged.connect(self.fill); b.addWidget(self.filter)
        self.list = QListWidget(); self.list.setItemDelegate(ItemCard()); self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel); self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.list.currentRowChanged.connect(lambda *_: (self.next_timer.stop(), self.select())); b.addWidget(self.list); sp.addWidget(a)
        a = QWidget(); b = QVBoxLayout(a); b.setContentsMargins(0, 0, 0, 0); b.setSpacing(10); f, c = card(16); self.why = label("", wrap=True); self.why.setStyleSheet(f"font-size:14px;font-weight:700;color:{INK}"); self.cmp = label("", wrap=True); self.query = label("", "muted", True)
        self.rem = QLineEdit(); self.rem.setPlaceholderText("Type your remarks here"); self.rem.textEdited.connect(self.save_remark); [c.addWidget(x) for x in (self.why, self.cmp, self.query, self.rem)]; r = QHBoxLayout()
        for t, n, d in (("Confirm exception", "confirm", "Confirmed"), ("Clear, no issue", "clear", "Cleared"), ("Reset", None, "Pending")): r.addWidget(button(t, n, lambda d=d: self.decide(d)))
        self.fix = button("Correct AI reading", slot=self.correct); r.addWidget(self.fix)
        r.addStretch(); c.addLayout(r); b.addWidget(f); self.cap = label("", "muted"); self.cap.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); b.addWidget(self.cap)
        self.img = QLabel(); self.img.setAlignment(Qt.AlignTop | Qt.AlignHCenter); self.sc = QScrollArea(); self.sc.setWidget(self.img); self.sc.setWidgetResizable(True); self.sc.viewport().setStyleSheet("background:#DFE8E3"); b.addWidget(self.sc, 1); sp.addWidget(a); sp.setSizes([340, 680]); return w

    def fill(self, *_):
        if not self.res: return
        k = self.filter.currentText(); self.shown = [e for e in self.res["exceptions"] if k == "All exceptions" or e["Exception"] == k]; self.list.blockSignals(True); self.list.clear()
        for e in self.shown: it = QListWidgetItem(); it.setData(Qt.UserRole, dict(e)); it.setData(Qt.AccessibleTextRole, f"{e['Exception']} {e['Voucher No']}"); self.list.addItem(it)
        self.list.blockSignals(False)
        if self.shown: self.list.setCurrentRow(0)

    def current(self):
        r = self.list.currentRow(); return self.shown[r] if 0 <= r < len(self.shown) else None

    def select(self):
        e = self.current()
        if not e: return
        self.why.setText(e["Reason"]); t = "\n".join(f"{k}: {e[k]}" for k in ("Register shows", "Invoice shows") if e[k]); self.cmp.setText(t); self.cmp.setVisible(bool(t)); self.query.setText(("What to do: " if e["Exception"] == "Manual review" else "Ask the client: ") + e["Suggested query"]); self.fix.setEnabled(bool(e["File"])); self.rem.setText(e["Auditor remarks"])
        inv = next((i for i in self.res["invoices"] if i.file == e["File"]), None)
        if not inv: self.img.setPixmap(QPixmap()); self.img.setText("\n\nThere is no invoice to show for this entry."); self.cap.setText(""); return
        dpr = self.devicePixelRatioF(); f = inv.fields.get(e["Field"]); no = f.page if f and f.box else 0
        with pymupdf.open(inv.path) as d:
            z = min(2.2, max(.9, (self.sc.viewport().width() - 30) / d[no].rect.width)); p = d[no].get_pixmap(matrix=pymupdf.Matrix(z * dpr, z * dpr))
        pm = QPixmap.fromImage(QImage(p.samples, p.width, p.height, p.stride, QImage.Format_RGB888).copy()); pm.setDevicePixelRatio(dpr); q = QPainter(pm); q.setRenderHint(QPainter.Antialiasing)
        if f and f.box:
            x0, y0, x1, y1 = f.box; q.setPen(QPen(QColor(RED), 2.5)); q.setBrush(QColor(255, 206, 0, 80)); q.drawRoundedRect(QRectF(x0 * z - 5, y0 * z - 4, (x1 - x0) * z + 10, (y1 - y0) * z + 8), 5, 5)
        if e["Decision"] != "Pending": self.stamp(q, p.width / dpr, e["Decision"], z)
        q.end(); self.img.setPixmap(pm)
        if f and f.box: QTimer.singleShot(0, lambda y=int(f.box[1] * z): self.sc.ensureVisible(0, y, 0, 110))
        self.cap.setText(f"{inv.file}     {'Phone photo, straightened and read by AI' if inv.photo else 'Scanned, read by AI' if inv.scanned else 'Digital PDF'}{f'     Page {no + 1} of {inv.pages}' if inv.pages > 1 else ''}     {inv.qr_status}" + ("     Entered by auditor" if e["Field"] in inv.corrections else f"     Confidence {f.confidence:.0%}" if f else ""))

    def stamp(self, q, width, text, z):
        """On-screen rubber stamp showing the auditor's decision. The PDF itself is never changed."""
        c = QColor(DECIDE[text][0]); c.setAlpha(205); q.save(); q.translate(width * .5, 335 * z); q.rotate(-12); q.setBrush(Qt.NoBrush); q.setFont(font(int(27 * z), True)); w = QFontMetrics(q.font()).horizontalAdvance(text.upper()) + 44 * z; h = 48 * z
        q.setPen(QPen(c, 3.5 * z)); q.drawRoundedRect(QRectF(-w / 2, -h / 2, w, h), 8, 8); q.setPen(QPen(c, 1.2 * z)); q.drawRoundedRect(QRectF(-w / 2 + 5 * z, -h / 2 + 5 * z, w - 10 * z, h - 10 * z), 5, 5); q.drawText(QRectF(-w / 2, -h / 2, w, h), Qt.AlignCenter, text.upper()); q.restore()

    def save_remark(self, t):
        e = self.current()
        self.next_timer.stop()
        if e: e["Auditor remarks"] = t; self.dirty = True

    def decide(self, d):
        e = self.current()
        if e: e["Decision"] = d; self.dirty = True; self.list.currentItem().setData(Qt.UserRole, dict(e)); self.select(); self.review_count()
        self.next_timer.stop()
        if e and d != "Pending": self.next_timer.start(650)      # leave the stamp visible for a moment, then move on

    def correct(self):
        self.next_timer.stop(); e = self.current()
        if not e or not e["File"]: return
        inv = next(i for i in self.res["invoices"] if i.file == e["File"]); df = self.res["register"]; row = df[df["Voucher No"] == e["Voucher No"]]
        dlg = CorrectDialog(self, inv, row.iloc[0] if len(row) else None, e["Field"] or "invoice_no")
        if dlg.exec_() != QDialog.Accepted: return
        key = lambda x: (x["Voucher No"], x["Exception"], x["Reason"]); old = {key(x) for x in self.res["exceptions"]}
        self.show_results(engine.correct(self.res, inv.file, dlg.name, dlg.value)); self.dirty = True
        fresh = [x for x in self.res["exceptions"] if x["File"] == inv.file and x["Decision"] == "Pending" and key(x) not in old]
        target = fresh[0] if fresh else next((x for x in self.shown if x["File"] == inv.file and x["Field"] == dlg.name), None)
        if target in self.shown: self.list.setCurrentRow(self.shown.index(target))
        if fresh: QMessageBox.information(self, "Checked again", "The value is saved. Please review: " + ", ".join(x["Exception"] for x in fresh) + ".")
        else: self.next_timer.start(1100)

    def go_next(self):
        """Opens the next pending item in the list, going back to the top if needed."""
        if not self.res: return
        r, n = self.list.currentRow(), len(self.shown)
        for k in [(r + i) % n for i in range(1, n)] if n else []:
            if self.shown[k]["Decision"] == "Pending": self.list.setCurrentRow(k); self.list.scrollToItem(self.list.currentItem()); return
        left = sum(e["Decision"] == "Pending" for e in self.res["exceptions"])
        if left:
            QMessageBox.information(self, "This type is finished", f"{left} exceptions of other types are still pending."); self.filter.setCurrentIndex(0)
            self.list.setCurrentRow(next(k for k, e in enumerate(self.shown) if e["Decision"] == "Pending"))
        elif QMessageBox.question(self, "Review complete", "All exceptions are reviewed. Save the PDF report now?") == QMessageBox.Yes: self.save_pdf()

    def review_count(self):
        ex = self.res["exceptions"]; n = sum(e["Decision"] != "Pending" for e in ex); self.side_text.setText(f"{n} of {len(ex)} exceptions reviewed"); self.side_bar.setMaximum(max(1, len(ex))); self.side_bar.setValue(n)

    # ---------------- all entries
    def page_all(self):
        w, v, _ = self.page("All entries", "Every register entry and its result."); t = self.all = QTableWidget(0, 7); t.setHorizontalHeaderLabels(["Voucher", "Vendor", "Invoice no", "Ledger", "Total (Rs.)", "Class", "Result"]); t.verticalHeader().hide(); t.verticalHeader().setDefaultSectionSize(36)
        t.setShowGrid(False); t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.horizontalHeader().setStretchLastSection(True); t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        [t.setColumnWidth(c, x) for c, x in enumerate((88, 225, 135, 215, 110, 56))]; v.addWidget(t, 1); return w

    def fill_all(self):
        df = self.res["register"]; self.all.setRowCount(len(df)); by = {}
        for e in self.res["exceptions"]: by.setdefault(e["Voucher No"], []).append(e)
        for r, (_, x) in enumerate(df.iterrows()):
            bad = by.get(x["Voucher No"]); out = ", ".join(dict.fromkeys(e["Exception"] for e in bad)) if bad else "Agreed" if x["Selected"] else "Not selected"
            for c, t in enumerate((x["Voucher No"], x["Vendor Name"], x["Invoice No"], x["Ledger"], money(x["Total"]), x["Class"], out)):
                it = QTableWidgetItem(str(t)); self.all.setItem(r, c, it)
                if c == 4: it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 6: it.setForeground(QBrush(QColor(RISK["High" if any(e["Risk"] == "High" for e in bad) else "Medium"][0] if bad else GREEN if x["Selected"] else MUTE))); it.setFont(font(13, True))

    def export(self): self.save_as("Vouching_Working_Paper.xlsx", "Excel (*.xlsx)", report.write)
    def save_pdf(self): self.save_as("Vouching_Report.pdf", "PDF (*.pdf)", pdf_report.write)

    def save_as(self, name, kind, writer):
        if not self.res: return
        p, _ = QFileDialog.getSaveFileName(self, "Save as", str(HERE / name), kind)
        if not p: return
        try: writer(self.res, p, self.client.text())
        except Exception as e:
            traceback.print_exc(); QMessageBox.warning(self, "Could not save", f"If this file is already open, close it and try again.\n\n{e}"); return
        self.dirty = False
        if hasattr(os, "startfile"): os.startfile(p)
        else: QMessageBox.information(self, "Saved", p)


if __name__ == "__main__":
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling); QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv); app.setStyle("Fusion"); app.setFont(QFont("Segoe UI", 10)); app.setStyleSheet(STYLE); m = Main(); m.show(); sys.exit(app.exec_())
