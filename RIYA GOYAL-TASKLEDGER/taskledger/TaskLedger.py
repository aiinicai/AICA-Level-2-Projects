"""
TaskLedger  -  client work register & billing tracker (PyQt5)
==============================================================
Record every task done for every client (UDIN, GST amendment, GST refund ...),
mark each as Billed / Unbilled, and never miss an invoice.

  * Runs quietly in the system tray (close button hides it, it keeps working)
  * Auto-installs the libraries it needs on first run (PyQt5, openpyxl)
  * Saves everything in a local SQLite database
  * Automatic daily backup + manual backup / restore (zip files)
  * Reports: Print, Print preview, Save as PDF, Save as Excel
    (client-wise or period-wise, Billed and Pending-to-Bill kept separate)
  * Optional: start with the computer, desktop shortcut, pending-invoice reminders

Run:      python TaskLedger.py
Install:  python TaskLedger.py --install     (shortcut + start-with-system, then runs)
Hidden:   python TaskLedger.py --background  (starts straight into the tray)
"""
import os
import sys
import subprocess
import importlib
import importlib.util

# ───────────────────── 1. make sure the libraries exist ─────────────────────
REQUIRED = {"PyQt5": "PyQt5", "openpyxl": "openpyxl"}


def ensure_packages():
    if getattr(sys, "frozen", False):
        return
    missing = [pip for mod, pip in REQUIRED.items() if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    print("First run: installing required libraries:", ", ".join(missing))
    base = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    for extra in ([], ["--user"], ["--break-system-packages"]):
        try:
            subprocess.check_call(base + extra + missing)
            break
        except (subprocess.CalledProcessError, OSError):
            continue
    importlib.invalidate_caches()
    still = [m for m in REQUIRED if importlib.util.find_spec(m) is None]
    if still:
        raise SystemExit("Could not install: %s\nPlease run:  pip install %s" % (still, " ".join(missing)))


ensure_packages()

import html
import json
import shutil
import sqlite3
import tempfile
import zipfile
import calendar
import datetime as dt

from PyQt5.QtCore import (Qt, QDate, QTimer, QSettings, QSize, QStandardPaths)
from PyQt5.QtGui import (QIcon, QPixmap, QPainter, QColor, QFont, QPen, QPainterPath,
                         QTextDocument, QKeySequence)
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtPrintSupport import QPrinter, QPrintDialog, QPrintPreviewDialog
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFormLayout, QGridLayout,
    QLabel, QPushButton, QLineEdit, QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QPlainTextEdit,
    QDialog, QDialogButtonBox, QMessageBox, QFileDialog, QStackedWidget, QSplitter, QFrame,
    QToolButton, QMenu, QAction, QSystemTrayIcon, QCheckBox, QInputDialog, QGroupBox)
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ───────────────────────────── constants ─────────────────────────────
APP_NAME = "TaskLedger"
BILLED, UNBILLED = "Billed", "Unbilled"
ACCENT = "#2563EB"
AMBER, GREEN = "#FFF4D6", "#DFF5E5"
SCRIPT = os.path.abspath(__file__)
TASK_TYPES = [
    "UDIN generated", "GST registration", "GST amendment", "GST refund applied",
    "GST refund follow-up", "GSTR-1 filed", "GSTR-3B filed", "GSTR-9 / 9C filed",
    "GST notice reply", "GST cancellation / revocation", "Income tax return filed",
    "TDS return filed", "Tax audit / 3CD", "Certificate issued", "Consultation / meeting", "Other",
]


def default_home():
    if os.environ.get("TASKLEDGER_HOME"):
        return os.environ["TASKLEDGER_HOME"]
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
    return os.path.expanduser("~/.taskledger")


DATA_DIR = default_home()
DB_PATH = os.path.join(DATA_DIR, "taskledger.db")
os.makedirs(DATA_DIR, exist_ok=True)


def show_date(iso):
    try:
        return dt.datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")
    except (ValueError, TypeError):
        return iso or ""


def money(v):
    return "{:,.2f}".format(v or 0)


def make_icon(size=128):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(ACCENT)); p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, size - 8, size - 8, size * 0.22, size * 0.22)
    pen = QPen(QColor("white"), size * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    path = QPainterPath()
    path.moveTo(size * 0.27, size * 0.53); path.lineTo(size * 0.44, size * 0.70); path.lineTo(size * 0.74, size * 0.34)
    p.drawPath(path)
    p.end()
    return QIcon(pm), pm


# ───────────────────────────── database ─────────────────────────────
class DB:
    def __init__(self, path=DB_PATH):
        self.path = path
        self.connect()

    def connect(self):
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS clients(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
                gstin TEXT, pan TEXT, contact TEXT, notes TEXT);
            CREATE TABLE IF NOT EXISTS tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                task_date TEXT NOT NULL, task_type TEXT, description TEXT, fee REAL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'Unbilled', invoice_no TEXT, remark TEXT);
            CREATE INDEX IF NOT EXISTS ix_task_date ON tasks(task_date);
            CREATE INDEX IF NOT EXISTS ix_task_client ON tasks(client_id);""")
        self.con.commit()

    # clients
    def clients(self, search=""):
        q = "%" + search.strip() + "%"
        return self.con.execute(
            """SELECT c.*,
                 (SELECT COUNT(*) FROM tasks t WHERE t.client_id=c.id) AS total,
                 (SELECT COUNT(*) FROM tasks t WHERE t.client_id=c.id AND t.status='Unbilled') AS pending,
                 (SELECT IFNULL(SUM(fee),0) FROM tasks t WHERE t.client_id=c.id AND t.status='Unbilled') AS pending_amt
               FROM clients c WHERE c.name LIKE ? OR IFNULL(c.gstin,'') LIKE ? ORDER BY c.name COLLATE NOCASE""",
            (q, q)).fetchall()

    def client(self, cid):
        return self.con.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()

    def save_client(self, cid, name, gstin, pan, contact, notes):
        if cid:
            self.con.execute("UPDATE clients SET name=?,gstin=?,pan=?,contact=?,notes=? WHERE id=?",
                             (name, gstin, pan, contact, notes, cid))
        else:
            cid = self.con.execute("INSERT INTO clients(name,gstin,pan,contact,notes) VALUES(?,?,?,?,?)",
                                   (name, gstin, pan, contact, notes)).lastrowid
        self.con.commit()
        return cid

    def delete_client(self, cid):
        self.con.execute("DELETE FROM clients WHERE id=?", (cid,)); self.con.commit()

    # tasks
    def tasks(self, client_id=None, start=None, end=None, status=None):
        sql, args = "SELECT t.*, c.name AS client FROM tasks t JOIN clients c ON c.id=t.client_id WHERE 1=1", []
        if client_id:
            sql += " AND t.client_id=?"; args.append(client_id)
        if start:
            sql += " AND t.task_date>=?"; args.append(start)
        if end:
            sql += " AND t.task_date<=?"; args.append(end)
        if status in (BILLED, UNBILLED):
            sql += " AND t.status=?"; args.append(status)
        sql += " ORDER BY c.name COLLATE NOCASE, t.task_date, t.id"
        return self.con.execute(sql, args).fetchall()

    def task(self, tid):
        return self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()

    def save_task(self, tid, client_id, d, ttype, desc, fee, status, inv, remark):
        if status == UNBILLED:
            inv = ""
        if tid:
            self.con.execute("""UPDATE tasks SET client_id=?,task_date=?,task_type=?,description=?,fee=?,
                                status=?,invoice_no=?,remark=? WHERE id=?""",
                             (client_id, d, ttype, desc, fee, status, inv, remark, tid))
        else:
            self.con.execute("""INSERT INTO tasks(client_id,task_date,task_type,description,fee,status,
                                invoice_no,remark) VALUES(?,?,?,?,?,?,?,?)""",
                             (client_id, d, ttype, desc, fee, status, inv, remark))
        self.con.commit()

    def set_status(self, ids, status, invoice_no=""):
        for i in ids:
            self.con.execute("UPDATE tasks SET status=?, invoice_no=? WHERE id=?",
                             (status, invoice_no if status == BILLED else "", i))
        self.con.commit()

    def delete_tasks(self, ids):
        for i in ids:
            self.con.execute("DELETE FROM tasks WHERE id=?", (i,))
        self.con.commit()

    def totals(self):
        r = self.con.execute("""SELECT COUNT(*) n, IFNULL(SUM(status='Unbilled'),0) p,
                                IFNULL(SUM(CASE WHEN status='Unbilled' THEN fee END),0) pf FROM tasks""").fetchone()
        return r["n"], r["p"], r["pf"]

    # backup / restore
    def backup_to(self, zip_path):
        fd, tmp = tempfile.mkstemp(suffix=".db"); os.close(fd)
        try:
            dst = sqlite3.connect(tmp)
            self.con.backup(dst); dst.close()
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(tmp, "taskledger.db")
                z.writestr("info.json", json.dumps({"app": APP_NAME, "created": dt.datetime.now().isoformat()}))
        finally:
            os.remove(tmp)

    def restore_from(self, file_path, safety_zip):
        fd, tmp = tempfile.mkstemp(suffix=".db"); os.close(fd)
        try:
            if zipfile.is_zipfile(file_path):
                with zipfile.ZipFile(file_path) as z, open(tmp, "wb") as out:
                    out.write(z.read("taskledger.db"))
            else:
                shutil.copyfile(file_path, tmp)
            chk = sqlite3.connect(tmp)
            names = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            chk.close()
            if not {"clients", "tasks"} <= names:
                raise ValueError("This file is not a TaskLedger backup.")
            self.backup_to(safety_zip)          # keep a copy of what we are about to replace
            self.con.close()
            shutil.copyfile(tmp, self.path)
            self.connect()
        finally:
            os.remove(tmp)


# ───────────────────────────── reports ─────────────────────────────
def _split(rows):
    return [r for r in rows if r["status"] == UNBILLED], [r for r in rows if r["status"] == BILLED]


def report_html(title, subtitle, rows):
    esc = lambda s: html.escape(str(s or "")).replace("\n", "<br>")
    pending, billed = _split(rows)
    pf, bf = sum(t["fee"] or 0 for t in pending), sum(t["fee"] or 0 for t in billed)

    def section(label, data, bg):
        out = ["<h3>%s &nbsp;(%d)</h3>" % (label, len(data))]
        if not data:
            return out[0] + "<p>Nothing in this section.</p>"
        out.append('<table width="100%" border="1" cellspacing="0" cellpadding="4" style="border-color:#bbb">'
                   '<tr bgcolor="#444444" style="color:white"><th>Date</th><th>Client</th><th>Task</th>'
                   '<th>Details</th><th>Fee (Rs.)</th><th>Invoice</th><th>Remark</th></tr>')
        for t in data:
            out.append('<tr bgcolor="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td align="right">%s</td>'
                       '<td>%s</td><td>%s</td></tr>' % (bg, show_date(t["task_date"]), esc(t["client"]),
                                                       esc(t["task_type"]), esc(t["description"]), money(t["fee"]),
                                                       esc(t["invoice_no"]), esc(t["remark"])))
        out.append('<tr><td colspan="4" align="right"><b>Total</b></td><td align="right"><b>%s</b></td>'
                   '<td colspan="2"></td></tr></table>' % money(sum(t["fee"] or 0 for t in data)))
        return "".join(out)

    return ("""<html><body style="font-family:Arial; font-size:9pt">
      <h2 style="color:%s">%s</h2><p>%s</p>
      <table border="1" cellspacing="0" cellpadding="5" style="border-color:#bbb">
        <tr bgcolor="%s" style="color:white"><th></th><th>Tasks</th><th>Amount (Rs.)</th></tr>
        <tr bgcolor="%s"><td>Pending to be billed</td><td align="right">%d</td><td align="right">%s</td></tr>
        <tr bgcolor="%s"><td>Billed</td><td align="right">%d</td><td align="right">%s</td></tr>
        <tr><td><b>Total</b></td><td align="right"><b>%d</b></td><td align="right"><b>%s</b></td></tr>
      </table>%s<br>%s
      <p style="color:#777">Generated %s</p></body></html>""" % (
        ACCENT, esc(title), esc(subtitle), ACCENT, AMBER, len(pending), money(pf), GREEN, len(billed), money(bf),
        len(rows), money(pf + bf),
        section("PENDING TO BE BILLED - raise invoices", pending, AMBER),
        section("BILLED", billed, GREEN), dt.datetime.now().strftime("%d-%m-%Y %H:%M")))


def make_printer():
    pr = QPrinter(QPrinter.HighResolution)
    pr.setPageSize(QPrinter.A4); pr.setOrientation(QPrinter.Landscape)
    pr.setPageMargins(10, 10, 10, 10, QPrinter.Millimeter)
    return pr


def report_doc(title, subtitle, rows):
    doc = QTextDocument(); doc.setHtml(report_html(title, subtitle, rows)); return doc


def save_pdf(path, title, subtitle, rows):
    pr = make_printer(); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path)
    report_doc(title, subtitle, rows).print_(pr)


def export_excel(path, title, subtitle, rows):
    pending, billed = _split(rows)
    wb = Workbook()
    thin = Side(style="thin", color="BBBBBB"); border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hfill, hfont = PatternFill("solid", fgColor="2563EB"), Font(bold=True, color="FFFFFF")
    fills = {UNBILLED: PatternFill("solid", fgColor="FFF4D6"), BILLED: PatternFill("solid", fgColor="DFF5E5")}
    cols = ["Date", "Client", "Task", "Description", "Fee (Rs.)", "Status", "Invoice No", "Remark"]
    widths = [12, 28, 24, 50, 14, 11, 16, 32]

    def sheet(ws, data, heading, name):
        ws.title = name
        ws["A1"] = heading; ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = subtitle; ws["A2"].font = Font(italic=True, color="555555")
        for i, c in enumerate(cols, 1):
            cell = ws.cell(row=4, column=i, value=c)
            cell.fill, cell.font, cell.border = hfill, hfont, border
            cell.alignment = Alignment(horizontal="center")
            ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]
        r = 5
        for t in data:
            vals = [show_date(t["task_date"]), t["client"], t["task_type"], t["description"], t["fee"] or 0,
                    t["status"], t["invoice_no"], t["remark"]]
            for i, v in enumerate(vals, 1):
                c = ws.cell(row=r, column=i, value=v); c.border = border
                c.alignment = Alignment(wrap_text=True, vertical="top")
                if i == 5:
                    c.number_format = "#,##0.00"
                if i == 6:
                    c.fill = fills[t["status"]]
            r += 1
        if data:
            ws.cell(row=r, column=4, value="TOTAL").font = Font(bold=True)
            c = ws.cell(row=r, column=5, value="=SUM(E5:E%d)" % (r - 1)); c.font = Font(bold=True)
            c.number_format = "#,##0.00"
        ws.freeze_panes = "A5"; ws.auto_filter.ref = "A4:H%d" % max(5, r - 1)

    ws = wb.active; ws.title = "Summary"
    ws["A1"] = title; ws["A1"].font = Font(bold=True, size=15)
    ws["A2"] = subtitle; ws["A2"].font = Font(italic=True, color="555555")
    heads = ["Client", "Total Tasks", "Pending to Bill (nos)", "Pending Amount (Rs.)", "Billed (nos)", "Billed Amount (Rs.)"]
    for i, h in enumerate(heads, 1):
        c = ws.cell(row=4, column=i, value=h); c.fill, c.font, c.border = hfill, hfont, border
        c.alignment = Alignment(horizontal="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = 30 if i == 1 else 20
    per = {}
    for t in rows:
        d = per.setdefault(t["client"], [0, 0, 0.0, 0, 0.0]); d[0] += 1
        if t["status"] == UNBILLED:
            d[1] += 1; d[2] += t["fee"] or 0
        else:
            d[3] += 1; d[4] += t["fee"] or 0
    r = 5
    for name in sorted(per, key=str.lower):
        for i, v in enumerate([name] + per[name], 1):
            c = ws.cell(row=r, column=i, value=v); c.border = border
            if i in (4, 6):
                c.number_format = "#,##0.00"
            if i in (3, 4) and per[name][1]:
                c.fill = fills[UNBILLED]
        r += 1
    if per:
        ws.cell(row=r, column=1, value="GRAND TOTAL").font = Font(bold=True)
        for i in range(2, 7):
            L = get_column_letter(i)
            c = ws.cell(row=r, column=i, value="=SUM(%s5:%s%d)" % (L, L, r - 1)); c.font = Font(bold=True)
            c.border = border
            if i in (4, 6):
                c.number_format = "#,##0.00"
    sheet(wb.create_sheet(), pending, "PENDING TO BE BILLED - raise invoices for these", "Pending to Bill")
    sheet(wb.create_sheet(), billed, "BILLED TASKS", "Billed")
    sheet(wb.create_sheet(), rows, "ALL ENTRIES", "All Entries")
    wb.save(path)


# ───────────────────── system integration (install / autostart) ─────────────────────
def launcher_command(extra=""):
    if getattr(sys, "frozen", False):
        return sys.executable, extra.strip()
    exe = sys.executable
    if os.name == "nt":
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        exe = w if os.path.exists(w) else exe
    return exe, ('"%s" %s' % (SCRIPT, extra)).strip()


def set_autostart(enable):
    exe, args = launcher_command("--background")
    if os.name == "nt":
        d = os.path.join(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
        f = os.path.join(d, APP_NAME + ".vbs")
        if enable:
            os.makedirs(d, exist_ok=True)
            with open(f, "w") as fh:
                fh.write('CreateObject("WScript.Shell").Run """%s"" %s", 0, False\n' % (exe, args.replace('"', '""')))
        elif os.path.exists(f):
            os.remove(f)
    elif sys.platform == "darwin":
        f = os.path.expanduser("~/Library/LaunchAgents/com.taskledger.plist")
        if enable:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w") as fh:
                fh.write('<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>'
                         '<key>Label</key><string>com.taskledger</string><key>ProgramArguments</key><array>'
                         '<string>%s</string><string>%s</string><string>--background</string></array>'
                         '<key>RunAtLoad</key><true/></dict></plist>' % (sys.executable, SCRIPT))
        elif os.path.exists(f):
            os.remove(f)
    else:
        f = os.path.expanduser("~/.config/autostart/%s.desktop" % APP_NAME)
        if enable:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w") as fh:
                fh.write(_desktop_entry("--background"))
        elif os.path.exists(f):
            os.remove(f)


def _desktop_entry(extra=""):
    icon = os.path.join(DATA_DIR, "icon.png")
    return ("[Desktop Entry]\nType=Application\nName=%s\nComment=Client work register & billing tracker\n"
            "Exec=\"%s\" \"%s\" %s\nIcon=%s\nTerminal=false\nCategories=Office;\n" % (
                APP_NAME, sys.executable, SCRIPT, extra, icon))


def create_shortcut():
    """Desktop shortcut (and Start-menu / application-menu entry on Linux). Returns a message."""
    make_icon(256)[1].save(os.path.join(DATA_DIR, "icon.png"))
    if os.name == "nt":
        exe, args = launcher_command()
        work_dir = os.path.dirname(exe) if getattr(sys, "frozen", False) else os.path.dirname(SCRIPT)
        ps = ('$desk=[Environment]::GetFolderPath("Desktop");'
              '$lnk=Join-Path $desk "%s.lnk";'
              '$s=(New-Object -ComObject WScript.Shell).CreateShortcut($lnk);$s.TargetPath="%s";'
              '$s.Arguments=\'%s\';$s.WorkingDirectory="%s";$s.Save()' % (APP_NAME, exe, args, work_dir))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        return "Desktop shortcut created."
    if sys.platform == "darwin":
        return "On macOS, drag the script to the Dock or use Settings > start with system."
    made = []
    for d in (os.path.expanduser("~/.local/share/applications"), os.path.expanduser("~/Desktop")):
        if os.path.isdir(d) or d.endswith("applications"):
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, APP_NAME + ".desktop")
            with open(p, "w") as fh:
                fh.write(_desktop_entry())
            os.chmod(p, 0o755); made.append(p)
    return "Shortcut created:\n" + "\n".join(made)


# ───────────────────────────── dialogs ─────────────────────────────
class ClientDialog(QDialog):
    def __init__(self, parent, db, cid=None):
        super().__init__(parent)
        self.db, self.cid = db, cid
        self.setWindowTitle("Edit client" if cid else "New client"); self.setMinimumWidth(420)
        row = db.client(cid) if cid else None
        form = QFormLayout()
        self.f = {}
        for key, lab in (("name", "Client name *"), ("gstin", "GSTIN"), ("pan", "PAN"),
                         ("contact", "Contact"), ("notes", "Notes")):
            e = QLineEdit(row[key] if row and row[key] else "")
            form.addRow(lab, e); self.f[key] = e
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save); bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self); lay.addLayout(form); lay.addWidget(bb)

    def save(self):
        v = {k: w.text().strip() for k, w in self.f.items()}
        if not v["name"]:
            return QMessageBox.warning(self, "Required", "Client name is required.")
        try:
            self.cid = self.db.save_client(self.cid, v["name"], v["gstin"].upper(), v["pan"].upper(),
                                           v["contact"], v["notes"])
        except sqlite3.IntegrityError:
            return QMessageBox.warning(self, "Duplicate", "A client with this name already exists.")
        self.accept()


class TaskDialog(QDialog):
    def __init__(self, parent, db, client_id=None, tid=None):
        super().__init__(parent)
        self.db, self.tid = db, tid
        self.setWindowTitle("Edit task entry" if tid else "New task entry"); self.setMinimumWidth(500)
        t = db.task(tid) if tid else None
        form = QFormLayout()
        self.client = QComboBox()
        for c in db.clients():
            self.client.addItem(c["name"], c["id"])
        cid = t["client_id"] if t else client_id
        if cid is not None and self.client.findData(cid) >= 0:
            self.client.setCurrentIndex(self.client.findData(cid))
        self.date = QDateEdit(QDate.fromString(t["task_date"], "yyyy-MM-dd") if t else QDate.currentDate())
        self.date.setCalendarPopup(True); self.date.setDisplayFormat("dd-MM-yyyy")
        self.ttype = QComboBox(); self.ttype.setEditable(True); self.ttype.addItems(TASK_TYPES)
        self.ttype.setCurrentText(t["task_type"] if t else TASK_TYPES[0])
        self.desc = QPlainTextEdit(t["description"] if t and t["description"] else "")
        self.desc.setPlaceholderText("UDIN no., ARN, period, refund amount ..."); self.desc.setFixedHeight(80)
        self.fee = QDoubleSpinBox(); self.fee.setRange(0, 99999999); self.fee.setDecimals(2)
        self.fee.setGroupSeparatorShown(True); self.fee.setValue(t["fee"] or 0 if t else 0)
        self.status = QComboBox(); self.status.addItems([UNBILLED, BILLED])
        self.status.setCurrentText(t["status"] if t else UNBILLED)
        self.inv = QLineEdit(t["invoice_no"] if t and t["invoice_no"] else "")
        self.remark = QLineEdit(t["remark"] if t and t["remark"] else "")
        for lab, w in (("Client", self.client), ("Date", self.date), ("Task type", self.ttype),
                       ("Details", self.desc), ("Fee to bill (Rs.)", self.fee), ("Billing status", self.status),
                       ("Invoice no.", self.inv), ("Remark", self.remark)):
            form.addRow(lab, w)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save); bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self); lay.addLayout(form); lay.addWidget(bb)

    def save(self):
        if self.client.currentData() is None:
            return QMessageBox.warning(self, "No client", "Add a client first.")
        ttype = self.ttype.currentText().strip()
        if not ttype:
            return QMessageBox.warning(self, "Required", "Task type is required.")
        self.db.save_task(self.tid, self.client.currentData(), self.date.date().toString("yyyy-MM-dd"), ttype,
                          self.desc.toPlainText().strip(), self.fee.value(), self.status.currentText(),
                          self.inv.text().strip(), self.remark.text().strip())
        self.accept()


# ───────────────────────────── widgets ─────────────────────────────
def make_table(with_client):
    heads = (["Date", "Client", "Task", "Details", "Fee (Rs.)", "Status", "Invoice No", "Remark"] if with_client else
             ["Date", "Task", "Details", "Fee (Rs.)", "Status", "Invoice No", "Remark"])
    tb = QTableWidget(0, len(heads))
    tb.setHorizontalHeaderLabels(heads)
    tb.verticalHeader().setVisible(False)
    tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setSelectionMode(QAbstractItemView.ExtendedSelection)
    tb.setShowGrid(False)
    hh = tb.horizontalHeader(); hh.setSectionResizeMode(QHeaderView.Interactive); hh.setStretchLastSection(True)
    widths = [90, 170, 150, 100, 95, 85, 100, 150] if with_client else [90, 160, 100, 95, 85, 100, 150]
    for i, w in enumerate(widths):
        tb.setColumnWidth(i, w)
    hh.setSectionResizeMode(3 if with_client else 2, QHeaderView.Stretch)   # Details column takes the spare width
    return tb


def fill_table(tb, rows, with_client):
    tb.setRowCount(len(rows))
    for r, t in enumerate(rows):
        vals = [show_date(t["task_date"])] + ([t["client"]] if with_client else []) + [
            t["task_type"], (t["description"] or "").replace("\n", " "), money(t["fee"]), t["status"],
            t["invoice_no"] or "", t["remark"] or ""]
        bg = QColor(AMBER if t["status"] == UNBILLED else GREEN)
        for c, v in enumerate(vals):
            it = QTableWidgetItem(str(v)); it.setBackground(bg); it.setForeground(QColor("#1b2430"))
            if c == (4 if with_client else 3):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if c == 0:
                it.setData(Qt.UserRole, t["id"])
            tb.setItem(r, c, it)


def selected_ids(tb):
    return sorted({int(tb.item(i.row(), 0).data(Qt.UserRole)) for i in tb.selectionModel().selectedRows()})


class ReportButton(QToolButton):
    """'Report' drop-down: Print / Preview / Save PDF / Save Excel for whatever `provider()` returns."""
    def __init__(self, win, provider):
        super().__init__()
        self.win, self.provider = win, provider
        self.setText("Report  ▾"); self.setPopupMode(QToolButton.InstantPopup); self.setObjectName("primary")
        m = QMenu(self)
        for text, fn in (("Print…", self.do_print), ("Print preview…", self.do_preview),
                         ("Save as PDF…", self.do_pdf), ("Save as Excel…", self.do_excel)):
            m.addAction(text, fn)
        self.setMenu(m)

    def _data(self):
        title, sub, rows, stem = self.provider()
        if not rows:
            QMessageBox.information(self.win, "No data", "There are no entries to report."); return None
        return title, sub, rows, stem

    def do_print(self):
        d = self._data()
        if d:
            pr = make_printer(); dlg = QPrintDialog(pr, self.win)
            if dlg.exec_() == QDialog.Accepted:
                report_doc(*d[:3]).print_(pr)

    def do_preview(self):
        d = self._data()
        if d:
            doc = report_doc(*d[:3]); dlg = QPrintPreviewDialog(make_printer(), self.win)
            dlg.paintRequested.connect(lambda p: doc.print_(p)); dlg.resize(1000, 700); dlg.exec_()

    def _save(self, ext, label, fn):
        d = self._data()
        if not d:
            return
        path, _ = QFileDialog.getSaveFileName(self.win, "Save report", os.path.join(
            os.path.expanduser("~"), "Documents" if os.path.isdir(os.path.expanduser("~/Documents")) else "",
            d[3] + ext), label)
        if not path:
            return
        try:
            fn(path, *d[:3])
        except PermissionError:
            return QMessageBox.warning(self.win, "Cannot save", "Close the file if it is open elsewhere and retry.")
        self.win.opened(path)

    def do_pdf(self):
        self._save(".pdf", "PDF (*.pdf)", save_pdf)

    def do_excel(self):
        self._save(".xlsx", "Excel (*.xlsx)", export_excel)


class ClientsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.db, self.cid = win, win.db, None
        split = QSplitter(); lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(split)
        # left
        left = QWidget(); ll = QVBoxLayout(left)
        ll.addWidget(self._h("Clients"))
        self.search = QLineEdit(); self.search.setPlaceholderText("Search name or GSTIN…")
        self.search.textChanged.connect(lambda: self.refresh(keep=True))
        self.list = QListWidget(); self.list.currentItemChanged.connect(self.on_select)
        ll.addWidget(self.search); ll.addWidget(self.list)
        bl = QHBoxLayout()
        for text, fn, name in (("+ Add", self.add_client, "primary"), ("Edit", self.edit_client, ""),
                               ("Delete", self.delete_client, "danger")):
            b = QPushButton(text); b.setObjectName(name); b.clicked.connect(fn); bl.addWidget(b)
        ll.addLayout(bl)
        # right
        right = QWidget(); rl = QVBoxLayout(right)
        self.title = self._h("Select a client"); self.sub = QLabel(""); self.sub.setObjectName("muted")
        rl.addWidget(self.title); rl.addWidget(self.sub)
        tl = QHBoxLayout()
        for text, fn, name in (("+ New entry", self.add_task, "primary"), ("Edit", self.edit_task, ""),
                               ("Mark billed", self.mark_billed, "success"), ("Mark unbilled", self.mark_unbilled, "warn"),
                               ("Delete", self.delete_task, "danger")):
            b = QPushButton(text); b.setObjectName(name); b.clicked.connect(fn); tl.addWidget(b)
        tl.addStretch()
        self.flt = QComboBox(); self.flt.addItems(["All", UNBILLED, BILLED]); self.flt.currentIndexChanged.connect(self.refresh_tasks)
        tl.addWidget(QLabel("Show:")); tl.addWidget(self.flt)
        tl.addWidget(ReportButton(win, self.report))
        rl.addLayout(tl)
        self.table = make_table(False); self.table.doubleClicked.connect(lambda: self.edit_task())
        rl.addWidget(self.table)
        self.summary = QLabel(""); self.summary.setObjectName("summary"); rl.addWidget(self.summary)
        split.addWidget(left); split.addWidget(right); split.setStretchFactor(1, 1); split.setSizes([300, 900])
        self.ids = []

    @staticmethod
    def _h(text):
        l = QLabel(text); l.setObjectName("h1"); return l

    def refresh(self, select=None, keep=False):
        sel = select or (self.cid if keep else None)
        self.list.blockSignals(True); self.list.clear()
        for c in self.db.clients(self.search.text()):
            it = QListWidgetItem(c["name"] + ("   ● %d" % c["pending"] if c["pending"] else "") +
                                 ("\n" + c["gstin"] if c["gstin"] else ""))
            it.setData(Qt.UserRole, c["id"]); self.list.addItem(it)
            if c["id"] == sel:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.cid = sel if self.list.currentItem() else None
        self.refresh_tasks()

    def select_client(self, cid):
        self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.refresh(select=cid)

    def on_select(self, cur, _):
        self.cid = cur.data(Qt.UserRole) if cur else None
        self.refresh_tasks()

    def refresh_tasks(self):
        if not self.cid:
            self.title.setText("Select a client"); self.sub.setText(""); self.summary.setText("")
            self.table.setRowCount(0); return
        c = self.db.client(self.cid)
        self.title.setText(c["name"])
        self.sub.setText("   |   ".join(x for x in (c["gstin"] and "GSTIN: " + c["gstin"],
                                                     c["pan"] and "PAN: " + c["pan"], c["contact"]) if x))
        f = self.flt.currentText()
        fill_table(self.table, self.db.tasks(client_id=self.cid, status=None if f == "All" else f), False)
        allr = self.db.tasks(client_id=self.cid); p = [t for t in allr if t["status"] == UNBILLED]
        self.summary.setText("Total %d tasks     Pending to bill: %d (Rs. %s)     Billed: %d" % (
            len(allr), len(p), money(sum(t["fee"] or 0 for t in p)), len(allr) - len(p)))

    def report(self):
        if not self.cid:
            return "", "", [], ""
        c = self.db.client(self.cid)
        return ("Client Report - " + c["name"], "GSTIN: %s" % (c["gstin"] or "-"),
                self.db.tasks(client_id=self.cid), c["name"].replace(" ", "_"))

    def _need(self):
        if not self.cid:
            QMessageBox.information(self, "Select client", "Please select a client first.")
        return self.cid

    def add_client(self):
        d = ClientDialog(self, self.db)
        if d.exec_():
            self.win.refresh_all(select=d.cid)

    def edit_client(self):
        if self._need() and ClientDialog(self, self.db, self.cid).exec_():
            self.win.refresh_all()

    def delete_client(self):
        if self._need() and QMessageBox.question(self, "Delete client",
                "Delete this client and ALL their task entries? This cannot be undone.") == QMessageBox.Yes:
            self.db.delete_client(self.cid); self.cid = None; self.win.refresh_all()

    def add_task(self):
        if self._need() and TaskDialog(self, self.db, self.cid).exec_():
            self.win.refresh_all()

    def _ids(self):
        ids = selected_ids(self.table)
        if not ids:
            QMessageBox.information(self, "Select entries", "Select one or more task entries first.")
        return ids

    def edit_task(self):
        ids = self._ids()
        if ids and TaskDialog(self, self.db, self.cid, ids[0]).exec_():
            self.win.refresh_all()

    def delete_task(self):
        ids = self._ids()
        if ids and QMessageBox.question(self, "Delete", "Delete %d selected entr%s?" % (
                len(ids), "y" if len(ids) == 1 else "ies")) == QMessageBox.Yes:
            self.db.delete_tasks(ids); self.win.refresh_all()

    def mark_billed(self):
        ids = self._ids()
        if ids:
            inv, ok = QInputDialog.getText(self, "Mark as billed", "Invoice number for %d task(s) (optional):" % len(ids))
            if ok:
                self.db.set_status(ids, BILLED, inv.strip()); self.win.refresh_all()

    def mark_unbilled(self):
        ids = self._ids()
        if ids:
            self.db.set_status(ids, UNBILLED); self.win.refresh_all()


class DirectoryPage(QWidget):
    """Client directory: every client with full details in a list; pick one to open its tasks."""
    HEADS = ["Client name", "GSTIN", "PAN", "Contact", "Notes", "Tasks", "Pending", "Pending Rs."]

    def __init__(self, win):
        super().__init__()
        self.win, self.db, self.cid = win, win.db, None
        lay = QVBoxLayout(self)
        t = QLabel("Client directory"); t.setObjectName("h1"); lay.addWidget(t)
        bar = QHBoxLayout()
        self.search = QLineEdit(); self.search.setPlaceholderText("Search name, GSTIN, PAN or contact…")
        self.search.textChanged.connect(lambda: self.refresh(keep=True)); self.search.setMinimumWidth(280)
        bar.addWidget(self.search); bar.addStretch()
        for text, fn, name in (("+ Add client", self.add, "primary"), ("Edit", self.edit, ""),
                               ("Open tasks →", self.open_tasks, "success"), ("+ Task entry", self.add_task, ""),
                               ("Delete", self.delete, "danger")):
            b = QPushButton(text); b.setObjectName(name); b.clicked.connect(fn); bar.addWidget(b)
        lay.addLayout(bar)
        self.table = QTableWidget(0, len(self.HEADS)); self.table.setHorizontalHeaderLabels(self.HEADS)
        self.table.verticalHeader().setVisible(False); self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSortingEnabled(True)
        hh = self.table.horizontalHeader(); hh.setStretchLastSection(False)
        for i, w in enumerate((230, 160, 110, 170, 220, 60, 80, 110)):
            self.table.setColumnWidth(i, w)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self.on_select)
        self.table.doubleClicked.connect(lambda: self.open_tasks())
        lay.addWidget(self.table, 1)
        # detail card for the selected client
        self.card = QGroupBox("Selected client"); cl = QGridLayout(self.card)
        self.lbl = {}
        for i, (k, lab) in enumerate((("name", "Name"), ("gstin", "GSTIN"), ("pan", "PAN"), ("contact", "Contact"),
                                      ("notes", "Notes"), ("stats", "Work summary"))):
            a = QLabel(lab + ":"); a.setObjectName("muted"); v = QLabel("-"); v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            cl.addWidget(a, i // 3, (i % 3) * 2); cl.addWidget(v, i // 3, (i % 3) * 2 + 1); self.lbl[k] = v
        lay.addWidget(self.card)
        self.count = QLabel(""); self.count.setObjectName("summary"); lay.addWidget(self.count)

    def refresh(self, select=None, keep=False):
        sel = select or (self.cid if keep else None)
        rows = self.db.clients(self.search.text())
        q = self.search.text().strip().lower()
        if q:   # also match PAN / contact in this list
            rows = [r for r in self.db.clients("") if q in " ".join(str(r[k] or "") for k in
                    ("name", "gstin", "pan", "contact")).lower()]
        self.table.blockSignals(True); self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows)); pick = -1
        for r, c in enumerate(rows):
            vals = [c["name"], c["gstin"], c["pan"], c["contact"], c["notes"], c["total"], c["pending"], money(c["pending_amt"])]
            for k, v in enumerate(vals):
                it = QTableWidgetItem("" if v is None else str(v))
                if k >= 5:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if k == 0:
                    it.setData(Qt.UserRole, c["id"])
                if c["pending"]:
                    it.setBackground(QColor(AMBER))
                it.setForeground(QColor("#1b2430")); self.table.setItem(r, k, it)
            if c["id"] == sel:
                pick = r
        self.table.setSortingEnabled(True)
        hh = self.table.horizontalHeader(); self.table.sortByColumn(max(hh.sortIndicatorSection(), 0), hh.sortIndicatorOrder())
        self.table.blockSignals(False)
        if pick >= 0:   # sorting may have moved the row, so find it again by id
            for r in range(self.table.rowCount()):
                if self.table.item(r, 0).data(Qt.UserRole) == sel:
                    self.table.selectRow(r); break
        self.cid = sel if pick >= 0 else None
        self.count.setText("%d client(s) listed" % len(rows)); self.show_card()

    def on_select(self):
        r = self.table.selectionModel().selectedRows()
        self.cid = self.table.item(r[0].row(), 0).data(Qt.UserRole) if r else None
        self.show_card()

    def show_card(self):
        c = self.db.client(self.cid) if self.cid else None
        for k in ("name", "gstin", "pan", "contact", "notes"):
            self.lbl[k].setText((c[k] if c and c[k] else "-"))
        if c:
            allr = self.db.tasks(client_id=self.cid); p = [t for t in allr if t["status"] == UNBILLED]
            last = max((t["task_date"] for t in allr), default=None)
            self.lbl["stats"].setText("%d task(s), %d pending (Rs. %s), last work %s" % (
                len(allr), len(p), money(sum(t["fee"] or 0 for t in p)), show_date(last) if last else "-"))
        else:
            self.lbl["stats"].setText("-")

    def _need(self):
        if not self.cid:
            QMessageBox.information(self, "Select client", "Select a client from the list first.")
        return self.cid

    def add(self):
        d = ClientDialog(self, self.db)
        if d.exec_():
            self.win.refresh_all(select=d.cid)

    def edit(self):
        if self._need() and ClientDialog(self, self.db, self.cid).exec_():
            self.win.refresh_all()

    def delete(self):
        if self._need() and QMessageBox.question(self, "Delete client",
                "Delete this client and ALL their task entries? This cannot be undone.") == QMessageBox.Yes:
            self.db.delete_client(self.cid); self.cid = None; self.win.refresh_all()

    def open_tasks(self):
        if self._need():
            self.win.clients_page.select_client(self.cid); self.win.go(1)

    def add_task(self):
        if self._need() and TaskDialog(self, self.db, self.cid).exec_():
            self.win.refresh_all()


class PeriodPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.db = win, win.db
        lay = QVBoxLayout(self)
        t = QLabel("Period report - all clients"); t.setObjectName("h1"); lay.addWidget(t)
        bar = QHBoxLayout()
        today = QDate.currentDate()
        self.month = QComboBox(); self.month.addItems(list(calendar.month_name)[1:]); self.month.setCurrentIndex(today.month() - 1)
        self.year = QSpinBox(); self.year.setRange(2000, 2100); self.year.setValue(today.year())
        b = QPushButton("Use month"); b.clicked.connect(self.use_month)
        self.d_from, self.d_to = QDateEdit(), QDateEdit()
        for d in (self.d_from, self.d_to):
            d.setCalendarPopup(True); d.setDisplayFormat("dd-MM-yyyy"); d.dateChanged.connect(self.refresh)
        self.status = QComboBox(); self.status.addItems(["All", UNBILLED, BILLED]); self.status.currentIndexChanged.connect(self.refresh)
        for w in (QLabel("Month"), self.month, self.year, b, QLabel("   From"), self.d_from, QLabel("To"), self.d_to,
                  QLabel("   Show"), self.status):
            bar.addWidget(w)
        bar.addStretch(); bar.addWidget(ReportButton(win, self.report)); lay.addLayout(bar)
        self.table = make_table(True); lay.addWidget(self.table)
        self.summary = QLabel(""); self.summary.setObjectName("summary"); lay.addWidget(self.summary)
        self.use_month()

    def use_month(self):
        y, m = self.year.value(), self.month.currentIndex() + 1
        self.d_from.blockSignals(True); self.d_to.blockSignals(True)
        self.d_from.setDate(QDate(y, m, 1)); self.d_to.setDate(QDate(y, m, calendar.monthrange(y, m)[1]))
        self.d_from.blockSignals(False); self.d_to.blockSignals(False)
        self.refresh()

    def _range(self):
        return self.d_from.date().toString("yyyy-MM-dd"), self.d_to.date().toString("yyyy-MM-dd")

    def refresh(self):
        s, e = self._range(); f = self.status.currentText()
        rows = self.db.tasks(start=s, end=e, status=None if f == "All" else f)
        fill_table(self.table, rows, True)
        p = [t for t in rows if t["status"] == UNBILLED]
        self.summary.setText("%d entries     Pending to bill: %d (Rs. %s)     Billed: %d" % (
            len(rows), len(p), money(sum(t["fee"] or 0 for t in p)), len(rows) - len(p)))

    def report(self):      # reports always carry both sections, Billed and Pending kept apart
        s, e = self._range()
        return ("Period Report", "Period: %s to %s   |   All clients" % (show_date(s), show_date(e)),
                self.db.tasks(start=s, end=e), "Period_%s_to_%s" % (s, e))


class SettingsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.s = win, win.settings
        lay = QVBoxLayout(self)
        t = QLabel("Settings, backup & restore"); t.setObjectName("h1"); lay.addWidget(t)

        g = QGroupBox("Background && startup"); f = QFormLayout(g)
        self.autostart = QCheckBox("Start TaskLedger automatically when I log in (runs hidden in the tray)")
        self.autostart.setChecked(self.s.value("autostart", False, bool)); self.autostart.toggled.connect(self.on_autostart)
        self.totray = QCheckBox("Closing the window keeps the app running in the system tray")
        self.totray.setChecked(self.s.value("close_to_tray", True, bool))
        self.totray.toggled.connect(lambda v: self.s.setValue("close_to_tray", v))
        self.remind = QSpinBox(); self.remind.setRange(0, 72); self.remind.setSuffix(" hours  (0 = off)")
        self.remind.setValue(self.s.value("remind_hours", 4, int)); self.remind.valueChanged.connect(self.on_remind)
        sc = QPushButton("Create desktop shortcut"); sc.clicked.connect(self.shortcut)
        f.addRow(self.autostart); f.addRow(self.totray); f.addRow("Remind me of unbilled work every", self.remind)
        f.addRow(sc)
        lay.addWidget(g)

        g2 = QGroupBox("Backup"); f2 = QFormLayout(g2)
        self.auto = QCheckBox("Automatic daily backup"); self.auto.setChecked(self.s.value("auto_backup", True, bool))
        self.auto.toggled.connect(lambda v: self.s.setValue("auto_backup", v))
        self.folder = QLineEdit(win.backup_dir()); self.folder.setReadOnly(True)
        pick = QPushButton("Change folder…"); pick.clicked.connect(self.pick_folder)
        row = QHBoxLayout(); row.addWidget(self.folder); row.addWidget(pick)
        self.keep = QSpinBox(); self.keep.setRange(3, 365); self.keep.setValue(self.s.value("keep", 30, int))
        self.keep.valueChanged.connect(lambda v: self.s.setValue("keep", v))
        self.last = QLabel(""); self.last.setObjectName("muted")
        bb = QHBoxLayout()
        for text, fn, name in (("Backup now", win.backup_now, "primary"), ("Save a copy to…", self.copy_to, ""),
                               ("Restore from backup…", self.restore, "warn"), ("Open data folder", self.open_folder, "")):
            b = QPushButton(text); b.setObjectName(name); b.clicked.connect(fn); bb.addWidget(b)
        f2.addRow(self.auto); f2.addRow("Backup folder", row); f2.addRow("Keep latest", self.keep)
        f2.addRow(self.last); f2.addRow(bb)
        lay.addWidget(g2); lay.addStretch()
        self.update_last()

    def update_last(self):
        v = self.s.value("last_backup", "")
        self.last.setText("Last backup: " + (dt.datetime.fromisoformat(v).strftime("%d-%m-%Y %H:%M") if v else "never"))

    def on_autostart(self, on):
        try:
            set_autostart(on); self.s.setValue("autostart", on)
        except Exception as e:
            QMessageBox.warning(self, "Autostart", "Could not change startup setting:\n%s" % e)
            self.autostart.blockSignals(True); self.autostart.setChecked(not on); self.autostart.blockSignals(False)

    def on_remind(self, v):
        self.s.setValue("remind_hours", v); self.win.setup_reminder()

    def shortcut(self):
        try:
            QMessageBox.information(self, "Shortcut", create_shortcut())
        except Exception as e:
            QMessageBox.warning(self, "Shortcut", "Could not create the shortcut:\n%s" % e)

    def pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Backup folder", self.folder.text())
        if d:
            self.s.setValue("backup_dir", d); self.folder.setText(d)

    def copy_to(self):
        name = "TaskLedger_backup_%s.zip" % dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        p, _ = QFileDialog.getSaveFileName(self, "Save backup copy", os.path.join(os.path.expanduser("~"), name), "Zip (*.zip)")
        if p:
            self.win.db.backup_to(p); QMessageBox.information(self, "Backup", "Backup saved:\n" + p)

    def restore(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose a backup", self.folder.text(), "Backups (*.zip *.db)")
        if not p:
            return
        if QMessageBox.question(self, "Restore", "This replaces ALL current data with the backup.\n"
                                "(A safety copy of the current data is saved first.)\n\nContinue?") != QMessageBox.Yes:
            return
        try:
            safety = os.path.join(self.win.backup_dir(), "before_restore_%s.zip" % dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
            self.win.db.restore_from(p, safety)
        except Exception as e:
            return QMessageBox.warning(self, "Restore failed", str(e))
        self.win.refresh_all(); QMessageBox.information(self, "Restore", "Data restored successfully.")

    def open_folder(self):
        self.win.opened(DATA_DIR)


# ───────────────────────────── main window ─────────────────────────────
QSS = """
* { font-family: 'Segoe UI', 'Inter', 'Ubuntu', sans-serif; font-size: 10.5pt; }
QMainWindow, QWidget#content { background: #F4F6FB; }
QWidget { color: #1b2430; }
#sidebar { background: #0F1B33; }
#sidebar QLabel { color: white; }
#sidebar QPushButton { background: transparent; color: #B8C4DC; text-align: left; padding: 11px 16px; border: none; border-radius: 8px; }
#sidebar QPushButton:hover { background: #1B2B4D; color: white; }
#sidebar QPushButton:checked { background: %(a)s; color: white; font-weight: 600; }
#kpi { color: #FFD66B; font-weight: 600; }
QLabel#h1 { font-size: 17pt; font-weight: 700; }
QLabel#muted { color: #6a7487; }
QLabel#summary { font-weight: 600; padding: 6px 2px; }
QPushButton, QToolButton { background: white; border: 1px solid #D3D9E6; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover, QToolButton:hover { background: #EAF0FF; }
#primary { background: %(a)s; color: white; border: none; font-weight: 600; }
#primary:hover { background: #1D4FD0; }
#success { background: #1E9E5A; color: white; border: none; }
#warn { background: #E39A0B; color: white; border: none; }
#danger { background: #D64545; color: white; border: none; }
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background: white; border: 1px solid #D3D9E6;
    border-radius: 7px; padding: 6px; }
QListWidget { background: white; border: 1px solid #D3D9E6; border-radius: 8px; padding: 4px; }
QListWidget::item { padding: 8px; border-radius: 6px; }
QListWidget::item:selected { background: %(a)s; color: white; }
QTableWidget { background: white; border: 1px solid #D3D9E6; border-radius: 8px; selection-background-color: %(a)s; selection-color: white; }
QHeaderView::section { background: #E8EEF9; border: none; padding: 8px; font-weight: 600; }
QGroupBox { background: white; border: 1px solid #D3D9E6; border-radius: 10px; margin-top: 14px; padding: 14px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; }
""" % {"a": ACCENT}


class MainWindow(QMainWindow):
    def __init__(self, db=None, settings=None):
        super().__init__()
        self.db = db or DB()
        self.settings = settings or QSettings(APP_NAME, APP_NAME)
        self.icon, self.pixmap = make_icon()
        self.quitting = False
        self.setWindowTitle("TaskLedger - Client Work Register"); self.setWindowIcon(self.icon)
        self.resize(1300, 780); self.setStyleSheet(QSS)

        root = QWidget(); root.setObjectName("content"); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(220)
        sl = QVBoxLayout(side); sl.setContentsMargins(12, 18, 12, 14)
        logo = QLabel(); logo.setPixmap(self.pixmap.scaled(34, 34, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        name = QLabel("TaskLedger"); name.setStyleSheet("font-size:16pt;font-weight:700;color:white")
        lr = QHBoxLayout(); lr.addWidget(logo); lr.addWidget(name); lr.addStretch(); sl.addLayout(lr); sl.addSpacing(18)
        self.stack = QStackedWidget()
        self.directory_page, self.clients_page = DirectoryPage(self), ClientsPage(self)
        self.period_page, self.settings_page = PeriodPage(self), SettingsPage(self)
        self.navs = []
        for i, (text, page) in enumerate((("Client Directory", self.directory_page), ("Clients && Tasks", self.clients_page),
                                          ("Period Report", self.period_page),
                                          ("Settings && Backup", self.settings_page))):
            b = QPushButton(text); b.setCheckable(True); b.clicked.connect(lambda _, i=i: self.go(i))
            sl.addWidget(b); self.navs.append(b); self.stack.addWidget(page)
        sl.addStretch()
        self.kpi = QLabel(""); self.kpi.setObjectName("kpi"); self.kpi.setWordWrap(True); sl.addWidget(self.kpi)
        h.addWidget(side)
        wrap = QWidget(); wl = QVBoxLayout(wrap); wl.setContentsMargins(18, 14, 18, 14); wl.addWidget(self.stack)
        h.addWidget(wrap, 1)
        self.go(0)

        self.addAction(self._act("Ctrl+N", self.new_entry)); self.addAction(self._act("Ctrl+Q", self.quit_app))

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.setup_tray()
        self.backup_timer = QTimer(self); self.backup_timer.timeout.connect(self.auto_backup); self.backup_timer.start(30 * 60 * 1000)
        self.remind_timer = QTimer(self); self.remind_timer.timeout.connect(self.remind)
        self.setup_reminder()
        QTimer.singleShot(3000, self.auto_backup)
        self.refresh_all()

    def _act(self, key, fn):
        a = QAction(self); a.setShortcut(QKeySequence(key)); a.triggered.connect(fn); return a

    def go(self, i):
        for j, b in enumerate(self.navs):
            b.setChecked(j == i)
        self.stack.setCurrentIndex(i)

    # ----- tray -----
    def setup_tray(self):
        self.tray = QSystemTrayIcon(self.icon, self)
        m = QMenu()
        m.addAction("Open TaskLedger", self.show_window)
        m.addAction("Quick add task…", self.quick_add)
        self.pending_action = m.addAction(""); self.pending_action.setEnabled(False)
        m.addSeparator()
        m.addAction("Backup now", self.backup_now)
        m.addAction("Quit", self.quit_app)
        m.aboutToShow.connect(self.update_kpi)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.toggle() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()

    def toggle(self):
        self.hide() if self.isVisible() else self.show_window()

    def show_window(self):
        self.showNormal(); self.raise_(); self.activateWindow()

    def quick_add(self):
        self.show_window(); self.new_entry()

    def new_entry(self):
        if not self.db.clients():
            QMessageBox.information(self, "No clients", "Add a client first."); self.go(0); return
        if TaskDialog(self, self.db, self.directory_page.cid or self.clients_page.cid).exec_():
            self.refresh_all()

    def notify(self, title, msg):
        if self.tray:
            self.tray.showMessage(title, msg, self.icon, 6000)

    def closeEvent(self, ev):
        if not self.quitting and self.tray and self.settings.value("close_to_tray", True, bool):
            ev.ignore(); self.hide()
            if not self.settings.value("tray_hint_shown", False, bool):
                self.notify("TaskLedger is still running", "It keeps working in the system tray. Right-click the icon to quit.")
                self.settings.setValue("tray_hint_shown", True)
        else:
            self.quit_app()

    def quit_app(self):
        self.quitting = True
        try:
            self.auto_backup()
        except Exception:
            pass
        if self.tray:
            self.tray.hide()
        QApplication.instance().quit()

    # ----- data refresh -----
    def update_kpi(self):
        n, p, pf = self.db.totals()
        self.kpi.setText("Pending to bill\n%d tasks\nRs. %s" % (p, money(pf)))
        if self.tray:
            self.tray.setToolTip("TaskLedger - %d task(s) pending to bill" % p)
            self.pending_action.setText("Pending to bill: %d (Rs. %s)" % (p, money(pf)))

    def refresh_all(self, select=None):
        self.directory_page.refresh(select=select, keep=True)
        self.clients_page.refresh(select=select, keep=True)
        self.period_page.refresh(); self.update_kpi()

    # ----- backup -----
    def backup_dir(self):
        d = self.settings.value("backup_dir", os.path.join(DATA_DIR, "backups"))
        os.makedirs(d, exist_ok=True)
        return d

    def prune_backups(self):
        d = self.backup_dir()
        files = sorted(f for f in os.listdir(d) if f.startswith("TaskLedger_backup_") and f.endswith(".zip"))
        for f in files[:-self.settings.value("keep", 30, int)]:
            try:
                os.remove(os.path.join(d, f))
            except OSError:
                pass

    def make_backup(self):
        path = os.path.join(self.backup_dir(), "TaskLedger_backup_%s.zip" % dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
        self.db.backup_to(path)
        self.settings.setValue("last_backup", dt.datetime.now().isoformat())
        self.prune_backups(); self.settings_page.update_last()
        return path

    def backup_now(self):
        try:
            p = self.make_backup()
        except Exception as e:
            return QMessageBox.warning(self, "Backup failed", str(e))
        self.notify("Backup complete", p) if not self.isVisible() else QMessageBox.information(self, "Backup", "Backup saved:\n" + p)

    def auto_backup(self):
        if not self.settings.value("auto_backup", True, bool):
            return
        last = self.settings.value("last_backup", "")
        if last and dt.datetime.fromisoformat(last).date() == dt.date.today():
            return
        try:
            self.make_backup()
        except Exception:
            pass

    # ----- reminder -----
    def setup_reminder(self):
        h = self.settings.value("remind_hours", 4, int)
        self.remind_timer.stop()
        if h > 0:
            self.remind_timer.start(h * 3600 * 1000)

    def remind(self):
        n, p, pf = self.db.totals()
        if p:
            self.notify("Pending to invoice", "%d task(s) worth Rs. %s are not billed yet." % (p, money(pf)))

    def opened(self, path):
        from PyQt5.QtGui import QDesktopServices
        from PyQt5.QtCore import QUrl
        if QMessageBox.question(self, "Saved", "Saved:\n%s\n\nOpen it now?" % path) == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# ───────────────────────────── start-up ─────────────────────────────
def main():
    args = sys.argv[1:]
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME); app.setQuitOnLastWindowClosed(False)

    # single instance: if already running, just ask it to show itself
    key = "%s-%s" % (APP_NAME, os.environ.get("USERNAME") or os.environ.get("USER") or "user")
    sock = QLocalSocket(); sock.connectToServer(key)
    if sock.waitForConnected(300):
        if "--background" not in args:
            sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(500)
        return 0
    server = QLocalServer(); QLocalServer.removeServer(key); server.listen(key)

    win = MainWindow()
    if not win.tray:
        app.setQuitOnLastWindowClosed(True)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.show_window()))

    if "--install" in args or not win.settings.value("installed", False, bool):
        win.settings.setValue("installed", True)
        if "--install" in args or QMessageBox.question(
                None, "Install TaskLedger", "Create a desktop shortcut and start TaskLedger automatically "
                "when you log in (it runs quietly in the tray)?") == QMessageBox.Yes:
            try:
                msg = create_shortcut(); set_autostart(True)
                win.settings.setValue("autostart", True); win.settings_page.autostart.setChecked(True)
                win.notify("TaskLedger installed", msg)
            except Exception as e:
                QMessageBox.warning(None, "Install", "Could not finish installing:\n%s" % e)

    if "--background" in args and win.tray:
        win.hide()
        win.notify("TaskLedger is running", "Working quietly in the tray.")
    else:
        win.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
