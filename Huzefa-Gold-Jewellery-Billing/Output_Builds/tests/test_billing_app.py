"""Run from the Output_Builds folder with:  py -m pytest tests

Uses temporary folders only; your real saved bills are never touched.
The tests that compare the HTML edition need Node.js and are skipped without it.
"""
import csv
import json
import random
import re
import shutil
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

BUILDS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BUILDS))
import billing_app as app  # noqa: E402

D = Decimal


def item(weight="0", rate="0", making="0", stone="0", desc="Ring", purity="22K"):
    return dict(desc=desc, purity=purity, weight=weight, rate=rate, making=making, stone=stone)


SAMPLE = [item("34.500", "24.300", "3.200", "18.000"), item("18.250", "23.200", "2.500"),
          item("10.000", "26.500", "0.800")]


def record(number="INV-2026-001", saved="2026-01-01T00:00:00.000Z", **changes):
    items = changes.pop("items", [item("10", "24.3", "2.5", "1")])
    raw = dict(invoiceNo=number, invoiceDate="2026-01-01", paymentMode="KNET", custName="Ali", custPhone="+965 9912 3456",
               custId="290051200456", oldGoldExchange="0.000", discountAmount="0.000", taxPercent="0",
               invoiceNotes="", items=items, savedAt=saved)
    raw.update(changes)
    return app.normalize_record(raw)


# ---------- calculations ----------
def test_sample_bill_by_hand():
    bill = app.compute_bill(SAMPLE, "120", "15", "0")
    # 34.5*24.3+34.5*3.2+18 ; 18.25*23.2+18.25*2.5 ; 10*26.5+10*0.8
    assert bill["lines"] == [D("966.750"), D("469.025"), D("273.000")]
    assert bill["totalWeight"] == D("62.750")
    assert bill["subGoldValue"] == D("1526.750")
    assert bill["subMakingValue"] == D("182.025")
    assert bill["grandTotal"] == D("1573.775")


def test_tax_is_on_amount_after_exchange_and_discount():
    bill = app.compute_bill(SAMPLE, "120", "15", "5")
    assert bill["taxAmount"] == D("78.689")  # 78.68875 rounds up
    assert bill["grandTotal"] == D("1652.464")


@pytest.mark.parametrize("value,expected", [("1.0005", "1.001"), ("2.0004", "2.000"), ("", "0.000"), (None, "0.000"),
                                            (".5", "0.500"), ("24.", "24.000"), (24.3, "24.300"), (" 7 ", "7.000")])
def test_amounts_round_half_up(value, expected):
    assert app.parse_amount(value) == D(expected)


@pytest.mark.parametrize("bad", ["-1", "abc", "1,250", "1e3", "NaN", "Infinity", "1.2.3", "٣", ".", "9" * 10])
def test_bad_amounts_are_rejected(bad):
    with pytest.raises(ValueError):
        app.parse_amount(bad)


def test_float_error_from_original_is_fixed():
    # The original formula printed 554.689 here; the exact value is 554.6895 -> 554.690
    assert app.compute_bill([item("22.852", "22.495", "1.630", "3.385")])["lines"] == [D("554.690")]


def test_invoice_always_adds_up():
    rng = random.Random(1)
    for _ in range(3000):
        items = [item(*(str(D(rng.randrange(m)) / 1000) for m in (60000, 30000, 6000, 20000)))
                 for _ in range(rng.randint(1, 6))]
        old, disc, tax = (str(D(rng.randrange(m)) / 1000) for m in (90000, 20000, 15000))
        bill = app.compute_bill(items, old, disc, tax)
        gross = bill["subGoldValue"] + bill["subMakingValue"]
        assert sum(bill["lines"]) == gross
        assert bill["grandTotal"] == gross - D(old) - D(disc) + bill["excessCredit"] + bill["taxAmount"]
        assert all(v == v.quantize(D("0.001")) for v in bill["lines"] + [bill["grandTotal"]])


def test_deductions_above_bill_are_reported_not_hidden():
    bill = app.compute_bill([item("1", "20")], "50", "0", "5")
    assert (bill["grandTotal"], bill["taxAmount"], bill["excessCredit"]) == (0, 0, D("30.000"))


def test_invalid_fields_are_named():
    bill = app.compute_bill([item("-1", "x")], "-5", "", "101")
    assert bill["errors"] == ["Item 1: Net Wt", "Item 1: Rate/g", "Old Gold Exchange", "VAT / Tax % (above 100)"]


def test_invoice_numbering():
    nxt = app.next_invoice_number
    assert nxt([], 2026) == "INV-2026-001"
    assert nxt(["INV-2026-009", "INV-2026-002"], 2026) == "INV-2026-010"
    assert nxt(["INV-2026-999"], 2026) == "INV-2026-1000"
    assert nxt(["INV-2026-041"], 2027) == "INV-2027-042"
    assert nxt(["VIP-99123456", "REF 7", "INV-2026-003"], 2026) == "INV-2026-004"


# ---------- storage ----------
def test_history_survives_restart_and_keeps_order(tmp_path):
    store = app.Store(tmp_path)
    for n in (1, 2, 3):
        store.save(record(f"INV-2026-00{n}"))
    store.save(record("INV-2026-001", custName="Changed"))
    again = app.Store(tmp_path)
    assert [r["invoiceNo"][-1] for r in again.history()] == ["3", "2", "1"]
    assert again.get("INV-2026-001")["custName"] == "Changed"
    again.delete("INV-2026-002")
    assert len(again.history()) == 2


def test_merge_keeps_newer_copy_and_skips_junk(tmp_path):
    store = app.Store(tmp_path)
    store.save(record("A", saved="2026-05-01T00:00:00.000Z", custName="Newer"))
    result = store.merge([record("C"), record("B"), record("A", custName="Older"), None, {}, {"invoiceNo": " "}, 5])
    assert result == (2, 1, 4)
    assert store.get("A")["custName"] == "Newer"
    assert [r["invoiceNo"] for r in store.history()] == ["C", "B", "A"]


def test_incomplete_backup_record_is_repaired():
    fixed = app.normalize_record({"invoiceNo": 7, "items": [{"weight": 2, "rate": 10}, "junk"]})
    assert (fixed["invoiceNo"], fixed["custName"], fixed["grandTotal"]) == ("7", "Walk-in Customer", "20.000")


def test_old_backup_without_tax_amount():
    old = app.normalize_record(dict(invoiceNo="1", items=[], subGoldValue="100.000", subMakingValue="0.000",
                                    oldGoldExchange="", discountAmount="", taxPercent="5", grandTotal="105.000"))
    assert old["taxAmount"] == "5.000" and old["grandTotal"] == "105.000"


# ---------- exports ----------
TRICKY = [
    record("INV-2026-002", custName='=HYPERLINK("http://x","y")', custPhone="+965 9912 3456",
           items=[item("34.5", "24.3", "3.2", "18", desc='Necklace, "Bridal"\nset'), item("1", "20", "2", desc="+1+1")],
           taxPercent="5"),
    record("INV-2026-001", custName="فاطمة الصباح", custPhone="0099123456"),
]


def check_xlsx(path):
    book = load_workbook(path)
    assert book.sheetnames == ["Invoices", "Items"]
    sheet = book["Invoices"]
    assert [c.value for c in sheet[1]] == app.EXPORT_HEADERS
    assert sheet["C2"].value == TRICKY[0]["custName"] and sheet["C2"].data_type in ("s", "inlineStr")
    assert sheet["C3"].value == "فاطمة الصباح" and sheet["D3"].value == "0099123456"
    assert sheet["E2"].value == "290051200456"
    assert [round(D(str(sheet.cell(r, 15).value)), 3) for r in (2, 3)] == [D(t["grandTotal"]) for t in TRICKY]
    assert sheet["O2"].number_format == "0.000"
    frame = pd.read_excel(path, sheet_name="Items")
    assert len(frame) == 3
    assert round(frame["Line Total (KWD)"].sum(), 3) == 1257.75  # 966.75 + 22 + 269


def check_csv(path):
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == app.EXPORT_HEADERS and len(rows) == 3
    assert rows[1][2].startswith("'=")           # formula neutralised
    assert rows[1][3] == "+965 9912 3456"        # phone left alone
    assert 'Necklace, "Bridal"\nset (22K, 34.5g)' in rows[1][7]
    assert rows[2][2] == "فاطمة الصباح"
    frame = pd.read_csv(path, dtype=str)
    assert list(frame["Grand Total (KWD)"]) == [t["grandTotal"] for t in TRICKY]


def test_csv_export(tmp_path):
    app.export_csv(TRICKY, tmp_path / "a.csv")
    check_csv(tmp_path / "a.csv")


def test_xlsx_export(tmp_path):
    app.export_xlsx(TRICKY, tmp_path / "a.xlsx")
    check_xlsx(tmp_path / "a.xlsx")


def test_json_backup_round_trip(tmp_path):
    app.export_json(TRICKY, app.DEFAULT_STORE, app.DEFAULT_RATES, tmp_path / "b.json")
    invoices, payload = app.read_backup(tmp_path / "b.json")
    store = app.Store(tmp_path / "new")
    assert store.merge(invoices) == (2, 0, 0)
    assert store.history() == TRICKY
    assert payload["rates"]["22K"] == 24.3 and payload["storeProfile"] == app.DEFAULT_STORE


@pytest.mark.parametrize("content", ["", "not json", "{}", '{"invoices": 5}', "7"])
def test_bad_backup_is_rejected(tmp_path, content):
    (tmp_path / "x.json").write_text(content)
    with pytest.raises(ValueError):
        app.read_backup(tmp_path / "x.json")


def test_pdf_invoice(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    bill = record(items=SAMPLE, oldGoldExchange="120", discountAmount="15", taxPercent="5", custName="Fatima <b>&",
                  invoiceNotes="Line one\nLine two")
    app.export_pdf(bill, app.DEFAULT_STORE, tmp_path / "a.pdf")
    text = " ".join(pypdf.PdfReader(tmp_path / "a.pdf").pages[0].extract_text().split())
    for expected in ("AL-NOOR GOLD & JEWELLERY", "INV-2026-001", "Fatima <b>&", "966.750", "1526.750", "182.025",
                     "78.689", "1652.464", "Line two", "Customer Signature"):
        assert expected in text, expected


def test_pdf_long_bill_runs_to_several_pages(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    bill = record(items=SAMPLE * 25, invoiceNotes="عربي " * 80, custName="فاطمة")
    app.export_pdf(bill, app.DEFAULT_STORE, tmp_path / "a.pdf")
    assert len(pypdf.PdfReader(tmp_path / "a.pdf").pages) >= 2


# ---------- user interface ----------
@pytest.fixture
def ui(tmp_path):
    window = app.BillingApp(app.Store(tmp_path))
    window.alerts, window.questions, window.answer = [], [], True
    window.alert = window.alerts.append
    window.ask = lambda text: (window.questions.append(text), window.answer)[1]
    window.open_file = lambda path: None
    window.crashes = []
    window.report_callback_exception = lambda *error: window.crashes.append(error)
    yield window
    window.update()
    assert window.crashes == []
    window.destroy()


def test_ui_sample_save_print_load(ui):
    ui.load_sample()
    ui.update()
    assert ui.total_labels["grandTotal"]["text"] == "1573.775 KWD"
    pdf = ui.save_and_print()
    assert pdf.read_bytes().startswith(b"%PDF")
    assert ui.store.get(ui.editing)["grandTotal"] == "1573.775"
    ui.new_bill()
    assert ui.invoice_no.get() == f"INV-{date.today().year}-002"
    ui.load_invoice(f"INV-{date.today().year}-001")
    assert len(ui.rows) == 3 and ui.cust_name.get() == "Fatima Al-Sabah"
    assert ui.questions == [] and ui.alerts == []


def test_ui_does_not_silently_overwrite_another_bill(ui):
    ui.load_sample()
    ui.save_bill()
    number = ui.editing
    ui.new_bill()
    ui.rows[0]["weight"].set("1")
    ui.invoice_no.set(number)
    ui.answer = False
    assert ui.save_bill() is None and "already exists" in ui.questions[-1]
    assert ui.store.get(number)["grandTotal"] == "1573.775"


def test_ui_rejects_bad_and_empty_bills(ui):
    assert ui.save_bill() is None                         # empty
    ui.rows[0]["weight"].set("-5")
    assert ui.save_bill() is None and "Net Wt" in ui.alerts[-1]
    ui.rows[0]["weight"].set("5")
    ui.invoice_date.set("2026-02-30")
    assert ui.save_bill() is None and "Date" in ui.alerts[-1]
    assert ui.store.history() == []


def test_ui_rate_change_rules(ui):
    ui.rows[0]["weight"].set("10")
    hand_typed = ui.add_row({"weight": "1", "rate": "23.000"})
    ui.rate_vars["22K"].set("25")
    ui.commit_rates()
    assert ui.rows[0]["rate"].get() == "25.000"           # follows the panel
    assert hand_typed["rate"].get() == "23.000"           # hand-typed: untouched
    ui.save_bill()
    ui.rate_vars["22K"].set("30")
    ui.commit_rates()
    assert ui.rows[0]["rate"].get() == "25.000"           # saved bill: untouched
    ui.rate_vars["22K"].set("oops")
    ui.commit_rates()
    assert ui.rate_vars["22K"].get() == "30.000"
    assert app.Store(ui.store.folder).get_setting("rates", {})["22K"] == 30.0


def test_ui_purity_rows_and_history(ui):
    row = ui.rows[0]
    row["purity"].set("18K")
    ui.on_purity(row)
    assert row["rate"].get() == "19.875"
    ui.remove_row(row)
    assert len(ui.rows) == 1 and ui.alerts
    row["weight"].set("2")
    ui.save_bill()
    ui.toggle_history()
    ui.search.set("no such customer")
    assert not ui.tree.get_children()
    ui.search.set("walk-in")
    assert len(ui.tree.get_children()) == 1
    ui.tree.selection_set(ui.tree.get_children()[0])
    ui.delete_selected()
    assert ui.store.history() == [] and ui.is_dirty()


def test_ui_restore_backup(ui, tmp_path):
    path = tmp_path / "backup.json"
    app.export_json(TRICKY, {**app.DEFAULT_STORE, "storeName": "MY SHOP"}, {**app.DEFAULT_RATES, "21K": "22.222"}, path)
    ui.import_backup(path)
    assert len(ui.store.history()) == 2
    assert ui.store_vars["storeName"].get() == "MY SHOP" and ui.rates["21K"] == "22.222"
    assert ui.invoice_no.get().endswith("-003")
    path.write_text("broken")
    ui.import_backup(path)
    assert "valid Gold Billing" in ui.alerts[-1] and len(ui.store.history()) == 2


# ---------- offline guarantee and HTML edition ----------
def test_no_network_code():
    source = (BUILDS / "billing_app.py").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|from) (socket|http|urllib|requests|ssl)\b", source, re.M)
    assert "http" not in source


HTML = BUILDS / "Gold_Jewellery_Billing_Offline.html"


def test_html_is_self_contained():
    html = HTML.read_text(encoding="utf-8")
    assert not re.search(r"<link\b|<script[^>]+src=|@import|url\(|fetch\(|XMLHttpRequest|https?://(?!schemas\.openxmlformats\.org)",
                         html)


@pytest.fixture(scope="module")
def node(tmp_path_factory):
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    folder = tmp_path_factory.mktemp("js")
    script = re.search(r"<script>\n(.*)</script>", HTML.read_text(encoding="utf-8"), re.S).group(1)
    (folder / "app.js").write_text(script, encoding="utf-8")

    def run(code, data):
        (folder / "in.json").write_text(json.dumps(data), encoding="utf-8")
        (folder / "run.js").write_text(
            "const fs=require('fs');const app=require('./app.js');const input=JSON.parse(fs.readFileSync('in.json','utf8'));"
            + code, encoding="utf-8")
        done = subprocess.run(["node", "run.js"], cwd=folder, capture_output=True, text=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout) if done.stdout.strip() else folder
    return run


def test_html_and_python_calculate_identically(node):
    rng = random.Random(2)
    cases = [[[item(v, "24.3", "2.5")], "", "", "5"] for v in ("", "-1", "abc", "1.0005", ".5", "3.", "1e3")]
    for _ in range(5000):
        def number(top):
            return f"{rng.random() * top:.{rng.randint(0, 5)}f}"
        cases.append([[item(number(90), number(30), number(6), number(40)) for _ in range(rng.randint(1, 5))],
                      number(200), number(50), number(16)])
    html = node("console.log(JSON.stringify(input.map(c=>app.computeBill(...c))))", cases)
    for case, theirs in zip(cases, html):
        ours = {k: ([str(x) for x in v] if k == "lines" else v if k == "errors" else str(v))
                for k, v in app.compute_bill(*case).items()}
        assert ours == theirs, case


def test_html_numbering_and_date(node):
    lists = [[], ["INV-2026-009"], ["INV-2025-999", "VIP-99123456"]]
    assert node("console.log(JSON.stringify(input.map(l=>app.nextInvoiceNumber(l,2026))))", lists) == [
        app.next_invoice_number(x, 2026) for x in lists]
    assert node("console.log(JSON.stringify(app.localDate(new Date(2026,0,5,0,30))))", 0) == "2026-01-05"


def test_html_exports_match(node, tmp_path):
    folder = node("fs.writeFileSync('o.csv',app.buildCsv(input));fs.writeFileSync('o.xlsx',app.buildXlsx(input));", TRICKY)
    check_csv(folder / "o.csv")
    check_xlsx(folder / "o.xlsx")
    app.export_csv(TRICKY, tmp_path / "p.csv")
    assert (folder / "o.csv").read_bytes() == (tmp_path / "p.csv").read_bytes()


def test_html_merge_matches(node, tmp_path):
    current = [record("A", saved="2026-05-01T00:00:00.000Z", custName="Newer")]
    incoming = [record("C"), record("B"), record("A", custName="Older"), None, {}, {"invoiceNo": "X", "items": 4}]
    html = node("console.log(JSON.stringify(app.mergeHistory(input[0],input[1])))", [current, incoming])
    store = app.Store(tmp_path)
    store.save(current[0])
    assert [html["restored"], html["kept"], html["skipped"]] == list(store.merge(incoming))
    assert [r["invoiceNo"] for r in html["list"]] == [r["invoiceNo"] for r in store.history()]
