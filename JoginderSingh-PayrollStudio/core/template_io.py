"""Mapping templates as Excel or CSV, in the same layout as the Mapping grid on screen.

One row per master field, with the same columns as the grid:

    Master field | Type | Class | Group | One-time | Ignore | Delete | <file 1> | <file 2> | ... | Field ID

* The file columns (for example ``Oct-26 | Use_Case.xlsx``) hold the column heading of
  that file that feeds the field, ``A + B`` when several headings are added together,
  or ``— not in file —`` / blank.
* A last row, ``(Columns left out)``, lists headings that are ignored, separated by ``;``.
* ``Field ID`` (last column) links a row to an existing field. Leave it blank for a new
  field: the program creates one from the Master field name.
* ``Delete`` = Yes removes the field; its columns are left out of the consolidation.

Importing (``read_grid`` + ``apply_grid``) sets the Mapping grid exactly as the file says
for every loaded file whose label matches a file column. Loaded files the file does not
mention are mapped by heading rules, as with any template.

Excel and CSV use exactly this layout (Excel adds dropdowns and an About sheet with
instructions). Templates contain column headings only - never employee data.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from dataclasses import field as dc_field
from datetime import datetime
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from core.config import ConfigError
from core.mapping import (NOT_IN_FILE, MappingState, SourceInfo, _unique_id, auto_map, new_field_from_column,
                          slugify)
from core.models import (FieldRole, FieldType, MappingCell, MappingTemplate, MasterField, MeasureGroup, Profile,
                         SumRule, TemplateEntry)
from core.normalize import normalize_header

FIELD_COLS = ["Master field", "Type", "Class", "Group", "One-time", "Ignore", "Delete"]
ID_COL = "Field ID"
NO_GROUP = "-"
IGNORED_ROW = "(Columns left out)"
_EMPTY = {"", NOT_IN_FILE.lower(), "not in file", "- not in file -", "-", "—"}

_HEAD_FILL = PatternFill("solid", fgColor="14213D")
_FILE_FILL = PatternFill("solid", fgColor="0F766E")
_HEAD_FONT = Font(bold=True, color="FFFFFF")


# ----------------------------------------------------------------- export

def grid_rows(state: MappingState, sources: list[SourceInfo]) -> tuple[list[str], list[list[Any]]]:
    """Header and rows of the grid layout for the current mapping."""
    labels = [state.source_labels.get(s.source_id, s.label) for s in sources]
    header = FIELD_COLS + labels + [ID_COL]
    rows: list[list[Any]] = []
    for f in state.fields:
        row = [f.label, f.dtype.value, f.role.value, f.group.value if f.group else NO_GROUP,
               _yn(f.one_time), _yn(f.ignored), "No"]
        for s in sources:
            c = state.cell(s.source_id, f.id)
            row.append(" + ".join(c.source_cols) if c.source_cols else NOT_IN_FILE)
        rows.append(row + [f.id])
    ign = [" ; ".join(state.ignored.get(s.source_id, [])) for s in sources]
    if any(ign):
        rows.append([IGNORED_ROW, "", "", "", "", "", ""] + ign + [""])
    return header, rows


def _yn(v: bool) -> str:
    return "Yes" if v else "No"


def grid_to_excel(state: MappingState, sources: list[SourceInfo], name: str = "mapping") -> bytes:
    """Workbook: 'Mapping' sheet laid out like the on-screen grid, plus an 'About' sheet."""
    header, rows = grid_rows(state, sources)
    wb = Workbook()
    ws = wb.active
    ws.title = "Mapping"
    ws.append(header)
    for r in rows:
        ws.append(r)
    nf = len(FIELD_COLS)
    for i, c in enumerate(ws[1], 1):
        c.font = _HEAD_FONT
        c.fill = _FILE_FILL if nf < i < len(header) else _HEAD_FILL
        c.alignment = Alignment(vertical="center", wrap_text=True)
    widths = [26, 10, 12, 12, 10, 9, 9] + [30] * (len(header) - nf - 1) + [24]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = ws.cell(row=2, column=2)
    ws.auto_filter.ref = ws.dimensions
    last = len(rows) + 200
    for col, opts in ((2, [t.value for t in FieldType]), (3, [r.value for r in FieldRole]),
                      (4, [NO_GROUP] + [g.value for g in MeasureGroup]), (5, ["Yes", "No"]),
                      (6, ["Yes", "No"]), (7, ["Yes", "No"])):
        dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True)
        ws.add_data_validation(dv)
        L = get_column_letter(col)
        dv.add(f"{L}2:{L}{last}")
    grey = Font(color="94A3B8")
    for r in range(2, len(rows) + 2):
        ws.cell(row=r, column=len(header)).font = grey
        for c in range(nf + 1, len(header)):
            if ws.cell(row=r, column=c).value == NOT_IN_FILE:
                ws.cell(row=r, column=c).font = grey
    if rows and rows[-1][0] == IGNORED_ROW:
        for c in ws[len(rows) + 1]:
            c.font = Font(italic=True, color="92400E")

    ab = wb.create_sheet("About")
    for row in (
        ["Template", name], ["Created", datetime.now().strftime("%d-%b-%Y %H:%M")], [],
        ["How to use this file"],
        ["Layout", "Same as the Mapping grid in Payroll Studio: one row per master field, one column per file."],
        ["File columns", "The column heading in that file that feeds the field. Use  A + B  to add headings "
                         f"together, or  {NOT_IN_FILE}  (or blank) when the file has no such column."],
        ["Columns left out", f"The last row '{IGNORED_ROW}' lists headings to ignore, separated by ;"],
        ["New field", "Add a row with a Master field name and leave Field ID blank."],
        ["Delete", "Yes = leave the field out."],
        ["Field ID", "Links the row to an existing field. Do not change it."],
        ["Import", "Column mapping > Templates > Load a template > import this file (Excel or CSV)."],
        ["Privacy", "This file holds column headings only - no employee data."],
    ):
        ab.append(row)
    ab.column_dimensions["A"].width, ab.column_dimensions["B"].width = 18, 110
    for r in range(1, 13):
        ab[f"A{r}"].font = Font(bold=True)
        ab[f"B{r}"].alignment = Alignment(wrap_text=True, vertical="top")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def grid_to_csv(state: MappingState, sources: list[SourceInfo]) -> bytes:
    """Same layout as CSV (UTF-8 with BOM so Excel shows every character correctly)."""
    header, rows = grid_rows(state, sources)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


# ----------------------------------------------------------------- import

def _s(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _yes(v: str) -> bool:
    return v.strip().lower() in {"yes", "y", "true", "1", "x", "✓"}


def _enum(cls, v: str, what: str, where: str):
    for m in cls:
        if v.lower() in (m.value.lower(), m.name.lower()):
            return m
    raise ConfigError(f"{where}: '{v}' is not a valid {what} (use {', '.join(m.value for m in cls)}).")


def _norm_label(s: str) -> str:
    return normalize_header(s).key


def _rows_from_file(content: bytes, file_name: str) -> list[list[Any]]:
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext == "csv":
        text = content.decode("utf-8-sig", errors="replace")
        first = text.splitlines()[0] if text else ","
        try:
            dialect = csv.Sniffer().sniff(first, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [r for r in csv.reader(io.StringIO(text), dialect)]
    if ext not in ("xlsx", "xlsm"):
        raise ConfigError("Use a template file ending in .xlsx, .csv or .json.")
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - any unreadable workbook
        raise ConfigError(f"Could not read the Excel file: {exc}") from exc
    sheets = {s.lower(): s for s in wb.sheetnames}
    ws = wb[sheets.get("mapping", wb.sheetnames[0])]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


@dataclass
class GridFile:
    """What an imported grid file says, before it is applied."""

    name: str
    fields: list[MasterField]                           # kept fields, in file order
    cells: dict[str, dict[str, str]]                    # field id -> file column label -> cell text
    deleted: list[tuple[str, dict[str, str]]] = dc_field(default_factory=list)  # label, cells
    ignored: dict[str, list[str]] = dc_field(default_factory=dict)              # file label -> headings
    file_labels: list[str] = dc_field(default_factory=list)


def _parts(v: str) -> list[str]:
    """Headings in one cell: 'A + B' -> ['A', 'B']; empty / not in file -> []."""
    v = _s(v)
    if v.lower() in _EMPTY:
        return []
    return [p.strip() for p in v.split(" + ") if p.strip()] if " + " in v else [v]


def read_grid(content: bytes, file_name: str, current_fields: list[MasterField]) -> GridFile:
    """Read an Excel or CSV file in the Mapping-grid layout.

    Rows are matched to ``current_fields`` by Field ID, else by Master field name, so the
    settings that the grid does not show (rate links, totals, synonyms, masking) are kept.
    Raises :class:`ConfigError` listing every problem; nothing is applied then.
    """
    rows = _rows_from_file(content, file_name)
    while rows and not any(_s(v) for v in rows[0]):
        rows.pop(0)
    if not rows:
        raise ConfigError("The template file is empty.")
    head = [_s(h) for h in rows[0]]
    low = [h.lower() for h in head]
    if "master field" not in low:
        raise ConfigError("The file must have a 'Master field' column, as in the Mapping grid. "
                          "Export a template first to see the layout.")
    col = {c: low.index(c.lower()) for c in FIELD_COLS + [ID_COL] if c.lower() in low}
    known = {c.lower() for c in FIELD_COLS + [ID_COL, "status"]}
    file_cols = [i for i, h in enumerate(low) if h and h not in known]
    if not file_cols:
        raise ConfigError("No file columns found. After 'Delete' there should be one column per month file.")
    labels = [head[i] for i in file_cols]

    def get(row, c):
        i = col.get(c)
        return _s(row[i]) if i is not None and i < len(row) else ""

    by_id = {f.id: f for f in current_fields}
    by_label = {_norm_label(f.label): f for f in current_fields}
    g = GridFile(name=file_name.rsplit(".", 1)[0] or "imported", fields=[], cells={}, file_labels=labels)
    problems: list[str] = []
    used: dict[str, dict[str, str]] = {lb: {} for lb in labels}   # file label -> heading -> field label

    for n, row in enumerate(rows[1:], 2):
        label = get(row, "Master field")
        cells = {lb: (_s(row[i]) if i < len(row) else "") for lb, i in zip(labels, file_cols)}
        if not label and not any(cells.values()):
            continue
        if label == IGNORED_ROW:
            for lb, v in cells.items():
                hs = [h.strip() for h in v.replace(",", ";").split(";")]
                g.ignored[lb] = [h for h in hs if h and h.lower() not in _EMPTY]
            continue
        if not label:
            problems.append(f"row {n}: Master field is empty")
            continue
        if _yes(get(row, "Delete")):
            g.deleted.append((label, cells))
            continue
        where = f"row {n} ({label})"
        fid = get(row, ID_COL)
        base = by_id.get(fid) or by_label.get(_norm_label(label))
        try:
            dtype = _enum(FieldType, get(row, "Type"), "Type", where) if get(row, "Type") else None
            role = _enum(FieldRole, get(row, "Class"), "Class", where) if get(row, "Class") else None
            gv = get(row, "Group")
            group = None if gv in ("", NO_GROUP) else _enum(MeasureGroup, gv, "Group", where)
        except ConfigError as exc:
            problems.append(str(exc))
            continue
        if base is not None:
            f = base.model_copy(deep=True)
            f.label = label
            if dtype:
                f.dtype = dtype
            if role:
                f.role = role
            if "Group" in col:
                f.group = group
        else:
            role = role or FieldRole.MEASURE
            taken = [x.id for x in g.fields] + list(by_id)
            f = MasterField(id=_unique_id(slugify(fid or label), taken), label=label,
                            dtype=dtype or FieldType.NUMBER, role=role,
                            group=(group or MeasureGroup.OTHER) if role == FieldRole.MEASURE else group,
                            origin="user")
        if "One-time" in col:
            f.one_time = _yes(get(row, "One-time"))
        if "Ignore" in col:
            f.ignored = _yes(get(row, "Ignore"))
        if f.id in g.cells:
            problems.append(f"{where}: field listed twice")
            continue
        for lb, v in cells.items():
            for h in _parts(v):
                if h in used[lb]:
                    problems.append(f"{where}: heading '{h}' in column '{lb}' is already used for "
                                    f"'{used[lb][h]}' (one heading can feed one field only)")
                used[lb][h] = label
        g.fields.append(f)
        g.cells[f.id] = cells

    if problems:
        raise ConfigError("The template file has problems:\n" + "\n".join(f"- {p}" for p in problems[:15]) +
                          ("\n- ..." if len(problems) > 15 else ""))
    if not g.fields:
        raise ConfigError("The template file has no fields.")
    return g


def grid_template(g: GridFile, profile_name: str) -> MappingTemplate:
    """Heading rules from a grid file, reusable for next month's files (matched by heading)."""
    entries: dict[str, TemplateEntry] = {}
    sums: dict[str, SumRule] = {}
    for f in g.fields:
        for v in g.cells[f.id].values():
            parts = _parts(v)
            keys = [normalize_header(p).key for p in parts]
            if len(keys) == 1:
                entries.setdefault(keys[0], TemplateEntry(header_key=keys[0], header_example=parts[0],
                                                          field_id=f.id))
            elif keys:
                sums.setdefault(f"{f.id}|{'+'.join(keys)}", SumRule(field_id=f.id, header_keys=keys))
    kept = set(entries) | {k for r in sums.values() for k in r.header_keys}
    ignored = {normalize_header(h).key for hs in g.ignored.values() for h in hs}
    # headings of deleted fields are left out - unless the same heading feeds a kept field
    gone = {normalize_header(h).key for _, cells in g.deleted for v in cells.values() for h in _parts(v)}
    return MappingTemplate(
        name=g.name, profile_name=profile_name, fields=[f.model_copy(deep=True) for f in g.fields],
        entries=sorted(entries.values(), key=lambda e: e.header_key), sum_rules=list(sums.values()),
        ignored_header_keys=sorted(ignored | (gone - kept)), app_version="imported")


def template_from_grid(content: bytes, file_name: str, current_fields: list[MasterField],
                       profile_name: str) -> MappingTemplate:
    """Read a grid file and return it as a mapping template (heading rules)."""
    return grid_template(read_grid(content, file_name, current_fields), profile_name)


def apply_grid(g: GridFile, profile: Profile, sources: list[SourceInfo]) -> tuple[MappingState, list[str]]:
    """Build the mapping from a grid file.

    For every loaded file whose label matches a file column in the grid, the mapping is
    set **exactly** as written: each cell's heading(s) feed that field, deleted fields are
    removed and their headings left out, and the '(Columns left out)' row is honoured.
    Loaded files that the grid does not mention are mapped by heading rules (like a template).
    Raises :class:`ConfigError` if a heading in the grid does not exist in its file.
    """
    t = grid_template(g, profile.name)
    state = auto_map(profile, sources, t)
    by_label = {state.source_labels[s.source_id]: s for s in sources}
    matched = [(lb, by_label[lb]) for lb in g.file_labels if lb in by_label]
    notes: list[str] = []
    if not matched:
        notes.append("The month columns in the file do not match the loaded files, so the file was applied "
                     "as heading rules. Check the grid.")
        return state, notes

    problems: list[str] = []
    new_fields: list[MasterField] = []
    exact: dict[str, dict[str, MappingCell]] = {}
    ignored: dict[str, list[str]] = {}
    taken = {f.id for f in g.fields} | {f.id for f in state.fields}
    for lb, src in matched:
        names = {c.name for c in src.columns}
        cells: dict[str, MappingCell] = {}
        used: set[str] = set()
        for f in g.fields:
            parts = _parts(g.cells[f.id].get(lb, ""))
            if not parts:
                continue
            missing = [p for p in parts if p not in names]
            if missing:
                problems.append(f"{f.label}: column '{missing[0]}' is not in {lb}")
                continue
            cells[f.id] = MappingCell(source_cols=parts, status="template", confidence=100,
                                      method="imported file", confirmed=True)
            used.update(parts)
        left = list(g.ignored.get(lb, []))
        left += [h for _, c in g.deleted for h in _parts(c.get(lb, ""))]
        ign = list(dict.fromkeys(h for h in left if h in names and h not in used))
        for c in src.columns:
            if c.name in used or c.name in ign:
                continue
            nf = new_field_from_column(c, taken)  # a heading the file does not mention
            taken.add(nf.id)
            new_fields.append(nf)
            cells[nf.id] = MappingCell(source_cols=[c.name], status="new", confidence=100,
                                       method="new field", confirmed=True)
        exact[src.source_id], ignored[src.source_id] = cells, ign
    if problems:
        raise ConfigError("The file does not match the loaded files:\n" +
                          "\n".join(f"- {p}" for p in problems[:15]) + ("\n- ..." if len(problems) > 15 else ""))

    for sid, cells in exact.items():
        state.cells[sid] = cells
        state.ignored[sid] = ignored[sid]
    # fields: the file's fields in its order, then new headings, then anything other files still use
    keep = {f.id: f for f in g.fields}
    order = list(g.fields) + new_fields
    for f in state.fields:
        if f.id in keep or any(f.id == n.id for n in new_fields):
            continue
        if any(state.cells[s].get(f.id) and state.cells[s][f.id].source_cols
               for s in state.sources if s not in exact):
            order.append(f)
    state.fields = order
    ids = {f.id for f in order}
    for s in state.sources:
        state.cells[s] = {k: v for k, v in state.cells[s].items() if k in ids}
        for f in order:
            state.cells[s].setdefault(f.id, MappingCell(status="missing", method="not in file"))
    if g.deleted:
        notes.append(f"{len(g.deleted)} field(s) deleted; their columns are now in 'Columns left out'.")
    if new_fields:
        notes.append(f"{len(new_fields)} column(s) not mentioned in the file were added as new fields: "
                     + ", ".join(f.label for f in new_fields[:8]) + ("..." if len(new_fields) > 8 else ""))
    unmatched = [lb for lb in g.file_labels if lb not in by_label]
    if unmatched:
        notes.append("Not loaded, so skipped: " + ", ".join(unmatched))
    others = [state.source_labels[s] for s in state.sources if s not in exact]
    if others:
        notes.append("Not in the file, mapped by heading rules: " + ", ".join(others))
    return state, notes

