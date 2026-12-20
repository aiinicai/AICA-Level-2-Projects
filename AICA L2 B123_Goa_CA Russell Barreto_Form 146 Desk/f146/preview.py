"""preview.py - v2: a readable Form 146 preview PDF (items 1 to 34 and the verification block), saved in the
form's folder as "Form 146 preview - <client> - <remittee>.pdf". It is a working copy for checking, not the
filed form. Uses Qt's own PDF writer, so no extra package is needed."""
import html
import os

from . import model
from .fields import SECTIONS, get


def _row(item, label, value):
    v = html.escape(str(value if value not in (None, "") else "-"))
    return (f"<tr><td class='i'>{html.escape(item)}</td><td class='l'>{html.escape(label)}</td>"
            f"<td class='v'>{v}</td></tr>")


def build_html(record, data, title_note=""):
    R, E, A = record["remitter"], record["remittee"], record["accountant"]
    rows = []
    rows.append("<tr><th colspan=3>Particulars of the remitter</th></tr>")
    for i, (k, lab) in enumerate([("name", "Name"), ("address", "Address"), ("pan", "PAN"), ("status", "Status"),
                                  ("residential_status", "Residential status"), ("tan", "TAN"), ("email", "Email"),
                                  ("phone", "Contact number")], 1):
        rows.append(_row(str(i), lab, R.get(k)))
    rows.append("<tr><th colspan=3>Particulars of the remittee</th></tr>")
    for i, (k, lab) in enumerate([("name", "Name"), ("pan", "PAN, if available"), ("tin", "TIN in country of residence"),
                                  ("country", "Country of residence"), ("address", "Complete address"),
                                  ("principal_place_of_business", "Principal place of business"), ("email", "Email"),
                                  ("phone", "Contact number")], 9):
        rows.append(_row(str(i), lab, E.get(k)))
    for title, items in SECTIONS:
        if title.startswith("Office use"):
            continue
        rows.append(f"<tr><th colspan=3>{html.escape(title)}</th></tr>")
        for item, label, path, _kind in items:
            rows.append(_row(item, label, get(data, path)))
    rows.append("<tr><th colspan=3>Verification: details of the accountant</th></tr>")
    for k, lab in [("name", "Name"), ("pan", "PAN"), ("mrn", "Membership number"), ("udin", "UDIN"),
                   ("firm", "Firm"), ("frn", "FRN"), ("address", "Address"), ("place", "Place"), ("date", "Date")]:
        rows.append(_row("", lab, A.get(k)))
    rate = model.implied_rate(data)
    note = f"Implied exchange rate: Rs {rate:,.4f} per unit" if rate else ""
    return f"""<html><head><style>
      body {{ font-family: 'Segoe UI', Arial; font-size: 9pt; color: #111; }}
      h1 {{ font-size: 15pt; color: #1e3a5f; margin: 0; }}
      .sub {{ color: #555; margin: 2px 0 10px 0; }}
      table {{ border-collapse: collapse; width: 100%; }}
      th {{ background: #1e3a5f; color: white; text-align: left; padding: 5px 6px; font-size: 9.5pt; }}
      td {{ border-bottom: 1px solid #ddd; padding: 3px 6px; vertical-align: top; }}
      td.i {{ width: 8%; color: #555; }} td.l {{ width: 42%; color: #333; }} td.v {{ width: 50%; }}
    </style></head><body>
    <h1>Form No. 146 &mdash; preview</h1>
    <div class='sub'>Certificate of an accountant for payments to a non-resident (rule 220). Working copy for checking,
    not the filed form. {html.escape(title_note)}<br>{html.escape(note)}</div>
    <table>{''.join(rows)}</table>
    <p class='sub'>Prepared with Form 146 Desk. The app checks format and arithmetic only; section, rate, DTAA and
    taxability are the CA's entries.</p></body></html>"""


def file_name(record):
    return model._clean(f"Form 146 preview - {record['remitter']['name']} - {record['remittee']['name']}", 120) + ".pdf"


def write_pdf(record, data, path, title_note=""):
    """Write the preview. Needs a running QApplication (the desktop app, or the tests' offscreen one)."""
    from PySide6.QtCore import QMarginsF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    w = QPdfWriter(path)
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(14, 14, 14, 14), QPageLayout.Millimeter)
    w.setResolution(96)
    w.setTitle("Form 146 preview")
    doc = QTextDocument()
    doc.setHtml(build_html(record, data, title_note))
    doc.setPageSize(QSizeF(w.width(), w.height()))
    doc.print_(w)
    return path
