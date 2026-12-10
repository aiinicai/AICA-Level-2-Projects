import csv
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from openpyxl import Workbook, load_workbook

from ar_config import DEFAULTS
from ar_data import FIELDS, Buckets, ageing, amount, analyse, read_report, sheet_names, suggested_mapping
from ar_excel import batch, customers_for, export_view
from smart_ar import overall_view, summary_view

AS_OF = date(2026, 12, 9)
BUCKETS = Buckets((30, 60, 90, 120))


def fixture():
    return [
        ("001", "=ABC / India", "Services", "North", "0001", AS_OF - timedelta(days=30),
         AS_OF - timedelta(days=31), "INR", "1,250.50"),
        ("001", "=ABC / India", "Services", "North", "0002", AS_OF - timedelta(days=31),
         AS_OF - timedelta(days=11), "INR", "1,000.00"),
        ("001", "=ABC / India", "Services", "North", "CN1", AS_OF - timedelta(days=61),
         "", "INR", "(250.25)"),
        ("002", "Euro Partner", "Products", "Europe", "P1", "invalid", "", "EUR", "10.20"),
        ("002", "Euro Partner", "Products", "Europe", "P2", AS_OF + timedelta(days=1),
         "", "EUR", "9.80"),
    ]


def legacy_xls(path):
    # Minimal BIFF2 worksheet using text cells, supported by xlrd.
    def record(code, data):
        return struct.pack("<HH", code, len(data)) + data

    content = record(0x0009, struct.pack("<HH", 2, 0x0010))
    data = [FIELDS, ("001", "Legacy Co", "Services", "North", "0009",
                     "2026-10-01", "", "INR", "123.45")]
    for row, values in enumerate(data):
        for col, value in enumerate(values):
            encoded = value.encode("ascii")
            header = struct.pack("<HHBBBB", row, col, 0, 0, 0, len(encoded))
            content += record(0x0004, header + encoded)
    path.write_bytes(content + record(0x000A, b""))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def csv_report(self, rows):
        path = self.folder / "outstanding.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        frame = read_report(path)
        return analyse(frame, suggested_mapping(frame), AS_OF, BUCKETS)

    def test_boundaries_and_exact_totals(self):
        ages = (-1, 0, 30, 31, 60, 61, 90, 91, 120, 121, None)
        results = ("Future dated", "0-30", "0-30", "31-60", "31-60", "61-90",
                   "61-90", "91-120", "91-120", ">120", "Unknown age")
        self.assertEqual(tuple(map(BUCKETS.classify, ages)), results)
        self.assertEqual(Buckets((15, 45)).classify(16), "16-45")
        self.assertEqual(amount("1,25,000.33"), Decimal("125000.33"))
        report = self.csv_report(fixture())
        self.assertEqual(report.source_totals, {"INR": Decimal("2000.25"), "EUR": Decimal("20.00")})
        for dimensions, captions in [(("bu",), ("BU",)), (("region",), ("Region",)),
                                     (("code", "name"), ("Code", "Name")),
                                     (("bu", "region"), ("BU", "Region"))]:
            view = summary_view(report.rows, BUCKETS, dimensions, captions)
            self.assertEqual({row[len(dimensions)]: row[-1] for row in view.totals},
                             report.source_totals)

    def test_bad_rows_remain_visible_and_duplicates_reconcile(self):
        entries = fixture()
        entries.extend([entries[0], ("", "", "", "", "", "bad", "", "INR", "bad")])
        report = self.csv_report(entries)
        self.assertEqual(len(report.rows), 7)
        self.assertEqual(report.source_totals["INR"], Decimal("3250.75"))
        self.assertIn("Duplicate mapped row retained", report.rows[5].issues)
        self.assertIn("Invalid or missing amount", report.rows[6].issues)
        self.assertEqual(ageing(report.rows)[("EUR",)]["Unknown age"], Decimal("10.20"))
        self.assertEqual(report.rows[0].code, "001")
        self.assertEqual(report.rows[0].number, "0001")

    def test_xlsx_and_legacy_xls_import(self):
        path = self.folder / "ar.xlsx"
        workbook = Workbook()
        workbook.active.title = "Instructions"
        ws = workbook.create_sheet("AR")
        ws.append(FIELDS)
        for row in fixture()[1:]:
            ws.append(row)
        workbook.save(path)
        self.assertEqual(sheet_names(path), ["Instructions", "AR"])
        frame = read_report(path, "AR")
        report = analyse(frame, suggested_mapping(frame), AS_OF, BUCKETS)
        self.assertEqual(report.rows[0].issued, AS_OF - timedelta(days=31))
        xls = self.folder / "legacy.xls"
        legacy_xls(xls)
        frame = read_report(xls, sheet_names(xls)[0])
        report = analyse(frame, suggested_mapping(frame), AS_OF, BUCKETS)
        self.assertEqual(report.source_totals, {"INR": Decimal("123.45")})

    def test_exports_statements_and_batch_filters(self):
        report = self.csv_report(fixture())
        view = overall_view(report.rows, BUCKETS)
        name = self.folder / "Ageing.xlsx"
        export_view(name, "Overall Ageing", AS_OF, view.headers, view.rows, view.totals, view.percentages)
        with name.open("rb") as handle:
            ws = load_workbook(handle).active
            self.assertEqual(ws.freeze_panes, "A6")
            self.assertEqual(ws["D6"].number_format, "0.0%;[Red](0.0%);0.0%")
        groups = list(customers_for(report.rows, "balance", threshold=Decimal(100)))
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(list(customers_for(report.rows, "overdue", overdue_days=10, as_of=AS_OF))), 1)
        self.assertEqual(len(list(customers_for(report.rows, "selected", {groups[0][0]}))), 1)
        progress = []
        output, good, bad, error = batch(self.folder, groups, report, DEFAULTS.copy(),
                                         lambda *args: progress.append(args))
        self.assertEqual((good, bad, error, progress), (1, 0, "", [(1, 1)]))
        files = list(output.glob("Statement_001*.xlsx"))
        self.assertEqual(len(files), 1)
        statement = load_workbook(files[0]).active
        self.assertEqual(statement.freeze_panes, "A7")
        self.assertEqual(statement.page_setup.fitToWidth, 1)
        self.assertEqual(statement["A3"].data_type, "s")
        self.assertEqual(statement["E7"].value, -250.25)
        index = load_workbook(output / "Statement_Index.xlsx").active
        self.assertEqual(index["F5"].value, "Email Address")
        self.assertIn(index["F6"].value, (None, ""))
        self.assertEqual(index["E6"].value, 2000.25)


if __name__ == "__main__":
    unittest.main()
