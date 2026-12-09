"""
Generic Excel import engine used by every master (and later by leave data).

How an import works:
  1. read()      – find the header row (it may not be row 1), map columns by
                   header name (extra / reordered columns are fine).
  2. validate()  – check each row; mark it New / Update / No change / Error.
  3. Preview     – the screen shows the result; nothing is saved yet.
  4. apply()     – on Confirm, saves only the valid rows, in one transaction.
  5. error_report() – downloadable Excel with the problems highlighted.

To support a new master, write a subclass with `columns`, `check_row` and `save_row`.
"""
import re
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from core import excel
from core.audit import audit_reason
from core.dates import fmt, parse_date

from .validators import clean_text


def header_key(text) -> str:
    return re.sub(r"[^a-z0-9]", "", clean_text(text).lower())


@dataclass
class Col:
    key: str
    header: str
    required: bool = False
    aliases: tuple = ()
    help: str = ""
    choices: tuple = ()
    width: int = 18

    def keys(self):
        return {header_key(self.header), *(header_key(a) for a in self.aliases)}


@dataclass
class RowResult:
    row_no: int
    raw: dict
    data: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    action: str = "new"               # new | update | unchanged | error
    changes: dict = field(default_factory=dict)
    target: object = None             # existing record being updated

    @property
    def ok(self):
        return not self.errors

    @property
    def action_label(self):
        return {"new": "New", "update": "Update", "unchanged": "No change", "error": "Error"}[self.action]


class ImportFileError(Exception):
    """The whole file can't be used (wrong file, no header row, ...)."""


class BaseImporter:
    title = "Records"
    template_name = "template.xlsx"
    columns: list = []
    notes: list = []                  # extra lines for the template's Notes sheet

    def __init__(self, company=None, user=None, options=None):
        self.company = company
        self.user = user
        self.options = options or {}
        self.ignored_headers = []
        self.header_row = None

    # ------------------------------------------------------------ reading
    def read(self, path):
        try:
            wb = load_workbook(path, data_only=True, read_only=True)
        except Exception:
            raise ImportFileError("This file could not be opened. Please upload an Excel .xlsx file.")
        ws = wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        lookup = {}
        for col in self.columns:
            for k in col.keys():
                lookup[k] = col.key
        best, best_score = None, 0
        for i, row in enumerate(rows[:15]):
            score = len({lookup[header_key(v)] for v in row if v is not None and header_key(v) in lookup})
            if score > best_score:
                best, best_score = i, score
        if best is None:
            raise ImportFileError(f"No header row found. Download the {self.title} template and use its column names.")
        self.header_row = best + 1

        col_map = {}
        for idx, v in enumerate(rows[best]):
            if v is None or not str(v).strip():
                continue
            key = lookup.get(header_key(v))
            if key and key not in col_map.values():
                col_map[idx] = key
            else:
                self.ignored_headers.append(clean_text(v))
        missing = [c.header for c in self.columns if c.required and c.key not in col_map.values()]
        if missing:
            raise ImportFileError("These required columns are missing: " + ", ".join(missing) + ".")

        out = []
        for offset, row in enumerate(rows[best + 1:], start=best + 2):
            raw = {key: row[idx] if idx < len(row) else None for idx, key in col_map.items()}
            if all(v is None or clean_text(v) == "" for v in raw.values()):
                continue
            out.append(RowResult(row_no=offset, raw=raw))
        return out

    # ------------------------------------------------------------ checking
    def validate(self, path):
        results = self.read(path)
        self.prepare(results)
        for r in results:
            for col in self.columns:
                if col.required and clean_text(r.raw.get(col.key)) == "":
                    r.errors.append(f"{col.header} is required.")
            if not r.errors:
                try:
                    self.check_row(r)
                except ValidationError as e:
                    r.errors.extend(e.messages)
            if r.errors:
                r.action = "error"
            elif r.data.get("_skip"):
                r.action = "unchanged"
            elif r.target is not None:
                r.action = "update" if r.changes else "unchanged"
        return results

    def prepare(self, results):
        """Hook: look at the whole file first (e.g. duplicates, names in the same file)."""

    def check_row(self, r: RowResult):
        raise NotImplementedError

    # helpers for subclasses
    def text(self, r, key, upper=False):
        s = clean_text(r.raw.get(key))
        if s.endswith(".0") and s[:-2].isdigit():
            s = s[:-2]
        return s.upper() if upper else s

    def date(self, r, key, label):
        try:
            return parse_date(r.raw.get(key))
        except ValueError as e:
            r.errors.append(f"{label}: {e}")
            return None

    def compare(self, r, obj, labels):
        """Fill r.changes with fields whose new value differs from the record."""
        for key, value in r.data.items():
            if key.startswith("_"):
                continue
            old = getattr(obj, key)
            if (old or None) != (value or None):
                r.changes[labels.get(key, key)] = [self.show(old), self.show(value)]

    @staticmethod
    def show(v):
        if hasattr(v, "strftime"):
            return fmt(v)
        return "" if v is None else str(v)

    # ------------------------------------------------------------ saving
    def apply(self, results, reason=""):
        counts = {"new": 0, "update": 0, "unchanged": 0, "error": 0}
        with transaction.atomic(), audit_reason(reason or f"{self.title} import"):
            for r in results:
                if r.action in ("new", "update"):
                    self.save_row(r)
                counts[r.action] += 1
            self.after_save(results)
        return counts

    def save_row(self, r: RowResult):
        raise NotImplementedError

    def after_save(self, results):
        """Hook: second pass, e.g. linking team leaders."""

    # ------------------------------------------------------------ workbooks
    def template_workbook(self):
        wb, ws = excel.new_workbook()
        ws.title = self.title[:31]
        required = []
        for i, col in enumerate(self.columns, start=1):
            ws.cell(row=1, column=i, value=col.header)
            if col.required:
                required.append(i)
            ws.column_dimensions[get_column_letter(i)].width = col.width
            if col.choices:
                excel.add_list_validation(ws, get_column_letter(i), 2, 2000, col.choices)
        excel.style_header_row(ws, 1, 1, len(self.columns), required)
        ws.freeze_panes = "A2"
        excel.add_footer(ws, self.user)

        notes = wb.create_sheet("Notes")
        excel.add_title(notes, f"Upasthiti – {self.title} template", "Fill the first sheet. Saffron columns are required.")
        notes.append([])
        notes.append(["Column", "Required", "What to enter"])
        excel.style_header_row(notes, 4, 1, 3)
        for col in self.columns:
            hint = col.help or (("One of: " + ", ".join(col.choices)) if col.choices else "")
            notes.append([col.header, "Yes" if col.required else "", hint])
        if self.notes:
            notes.append([])
            for line in self.notes:
                notes.append([line])
        notes.append([])
        notes.append(["Dates: DD-MM-YYYY (e.g. 16-04-2018). Re-importing updates existing records; it never creates duplicates."])
        notes.append([excel.FOOTER])
        excel.set_widths(notes, [26, 10, 90])
        return wb

    def error_report(self, results):
        wb, ws = excel.new_workbook()
        ws.title = "Import check"
        excel.add_title(ws, f"{self.title} import – check report", "Rows in red were not imported. Fix them and import the file again.")
        headers = ["Excel row", "Result"] + [c.header for c in self.columns] + ["Errors", "Warnings / changes"]
        for i, h in enumerate(headers, start=1):
            ws.cell(row=4, column=i, value=h)
        excel.style_header_row(ws, 4, 1, len(headers))
        for r in results:
            changes = "; ".join(f"{k}: '{o}' → '{n}'" for k, (o, n) in r.changes.items())
            row = [r.row_no, r.action_label] + [self.show(r.raw.get(c.key)) for c in self.columns] + \
                  ["\n".join(r.errors), "\n".join(r.warnings + ([changes] if changes else []))]
            ws.append(row)
            fill = excel.ERROR_FILL if r.errors else (excel.WARN_FILL if r.warnings else None)
            if fill:
                for cell in ws[ws.max_row]:
                    cell.fill = fill
        excel.set_widths(ws, [9, 11] + [c.width for c in self.columns] + [50, 50])
        ws.freeze_panes = "C5"
        excel.add_footer_row(ws, self.user)
        return wb
