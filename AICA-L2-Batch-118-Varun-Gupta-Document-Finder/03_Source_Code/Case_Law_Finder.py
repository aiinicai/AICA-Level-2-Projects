#!/usr/bin/env python3
"""
DOCUMENT FINDER — Windows desktop program
Search Word (.docx, .doc), PDF and TXT files, review results, and export to Excel.

Install:  pip install pymupdf python-docx openpyxl
Legacy .doc: pip install pywin32 (requires installed Microsoft Word)
Run:      python Case_Law_Finder.py
"""

from __future__ import annotations

import datetime as dt
import os
import queue
import random
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

APP_NAME = "Document Finder"
TAGLINE = "Find any word or phrase in your documents."
DEMO_PHRASE = "Mira Sen v. Cedar Finance"
BAD_EXCEL_START = re.compile(r"^[=+@\-\t\r]")
BAD_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def excel_safe(value):
    """Treat potentially dangerous document text as literal Excel text."""
    if not isinstance(value, str):
        return value
    value = BAD_EXCEL_CHARS.sub("", value)[:32000]
    if BAD_EXCEL_START.match(value):
        return "'" + value
    return value


def normalize_excerpt(text: str, match_start: int, match_end: int) -> str:
    start = max(0, match_start - 175)
    end = min(len(text), match_end + 245)
    front = "…" if start else ""
    back = "…" if end < len(text) else ""
    before = re.sub(r"\s+", " ", text[start:match_start])
    matched = re.sub(r"\s+", " ", text[match_start:match_end])
    after = re.sub(r"\s+", " ", text[match_end:end])
    return (front + before + "⟦" + matched + "⟧" + after + back)[:1100]


def build_search_terms(text: str, mode: str):
    """Build forgiving term regexes: ignore case and varying punctuation/line breaks.

    E.g., 'ABC v. CIT' can match 'ABC vs CIT' and line-wrapped parties.
    """
    phrases = [s.strip() for s in text.splitlines() if s.strip()]
    if mode.startswith("Any word") or mode.startswith("All words"):
        phrases = [w for line in phrases for w in re.findall(r"\w+", line)]
    phrases = list(dict.fromkeys(phrases))
    result = []
    for phrase in phrases:
        tokens = re.findall(r"\w+", phrase, flags=re.UNICODE)
        if not tokens:
            continue
        parts = []
        for token in tokens:
            if token.casefold() in {"v", "vs", "versus"}:
                parts.append(r"(?:v|vs|versus)")
            else:
                parts.append(re.escape(token))
        pattern = r"(?<!\w)" + r"[\W_]+".join(parts) + r"(?!\w)"
        result.append((phrase, re.compile(pattern, flags=re.IGNORECASE | re.UNICODE)))
    return result


def is_all_mode(mode):
    return mode.startswith("All ")


def iter_docx_contents(path: Path):
    from docx import Document
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(str(path))
    paragraph_number = 0
    table_number = 0
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            paragraph_number += 1
            txt = Paragraph(child, document).text
            if txt.strip():
                yield f"Paragraph {paragraph_number}", txt
        elif isinstance(child, CT_Tbl):
            table_number += 1
            table = Table(child, document)
            seen_cells = set()
            for r, row in enumerate(table.rows, start=1):
                for c, cell in enumerate(row.cells, start=1):
                    cell_id = id(cell._tc)
                    if cell_id in seen_cells:
                        continue
                    seen_cells.add(cell_id)
                    for paragraph in cell.paragraphs:
                        if paragraph.text.strip():
                            yield f"Table {table_number}, row {r}, column {c}", paragraph.text
                    for nested in cell.tables:
                        for sub_row in nested.rows:
                            for sub_cell in sub_row.cells:
                                if sub_cell.text.strip():
                                    yield f"Nested table {table_number}, row {r}", sub_cell.text

    # Most documents do not use headers/footers for citations, but search them too.
    seen_parts = set()
    for section_number, section in enumerate(document.sections, start=1):
        for label, part in (("Header", section.header), ("Footer", section.footer)):
            part_id = str(part.part.partname)
            if part_id in seen_parts:
                continue
            seen_parts.add(part_id)
            for p in part.paragraphs:
                if p.text.strip():
                    yield f"{label}, section {section_number}", p.text
            for table in part.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            yield f"{label} table, section {section_number}", cell.text


def get_word_application():
    """Initialize Microsoft Word from the worker thread, only when .doc exists."""
    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise RuntimeError(
            "Legacy .doc support needs 'pip install pywin32' and Microsoft Word. "
            "Alternatively, save this document as .docx."
        ) from exc
    pythoncom.CoInitialize()
    word = None
    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        return word, pythoncom
    except Exception:
        pythoncom.CoUninitialize()
        raise


def iter_doc_contents(path: Path, word):
    if word is None:
        raise RuntimeError(
            "Microsoft Word not available for legacy .doc. Install Word and pywin32, "
            "or convert the file to .docx."
        )
    doc = None
    try:
        doc = word.Documents.Open(str(path), False, True, False)
        full_text = doc.Content.Text
        for number, paragraph in enumerate(re.split(r"\r|\x0b", full_text), start=1):
            if paragraph.strip():
                yield f"Paragraph {number}", paragraph
    finally:
        if doc is not None:
            doc.Close(False)


def iter_pdf_contents(path: Path, stats: dict):
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("PDF support requires: pip install pymupdf") from exc
    with pymupdf.open(str(path)) as pdf:
        if pdf.needs_pass:
            raise RuntimeError("Password-protected PDF: unlock it before searching.")
        for i in range(len(pdf)):
            page = pdf.load_page(i)
            text = page.get_text("text", sort=True)
            if len(text.strip()) < 35:
                stats["low_text_pages"] += 1
            if text.strip():
                yield f"Page {i + 1}", text


def scan_file(path: Path, terms, mode: str, options: dict, word, stats: dict):
    matched_terms = set()
    details = []
    mentions = 0
    max_extracts = options["max_extracts"]

    def inspect(location, content):
        nonlocal mentions
        if not content:
            return
        for label, regex in terms:
            for found in regex.finditer(content):
                mentions += 1
                matched_terms.add(label)
                if len(details) < max_extracts:
                    details.append({
                        "term": label,
                        "matched": found.group(0)[:130],
                        "location": location,
                        "excerpt": normalize_excerpt(content, found.start(), found.end()),
                    })

    if options["filenames"]:
        inspect("File name", path.name)

    ext = path.suffix.casefold()
    if ext == ".pdf":
        chunks = iter_pdf_contents(path, stats)
    elif ext == ".docx":
        chunks = iter_docx_contents(path)
    elif ext == ".doc":
        chunks = iter_doc_contents(path, word)
    elif ext == ".txt":
        chunks = iter_txt_contents(path)
    else:
        return None

    for location, content in chunks:
        if options["cancel"].is_set():
            return None
        inspect(location, content)

    if not matched_terms:
        return None
    if is_all_mode(mode) and len(matched_terms) != len(terms):
        return None

    stat = path.stat()
    return {
        "path": path,
        "terms": sorted(matched_terms, key=str.casefold),
        "mentions": mentions,
        "details": details,
        "size_kb": round(stat.st_size / 1024, 1),
        "modified": dt.datetime.fromtimestamp(stat.st_mtime),
    }


def iter_txt_contents(path: Path):
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="cp1252", errors="replace")
    for number, section in enumerate(text.split("\f"), 1):
        yield f"Section {number}", section


def list_files(folder: Path, extensions: set, recursive: bool, errors: list, cancel):
    matches = []
    if recursive:
        def on_error(exc):
            errors.append((str(getattr(exc, "filename", folder)), str(exc)))
        for current, dirs, files in os.walk(str(folder), onerror=on_error, followlinks=False):
            if cancel.is_set():
                break
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for name in files:
                path = Path(current) / name
                if path.suffix.casefold() in extensions and not name.startswith("~$"):
                    matches.append(path)
    else:
        for path in folder.iterdir():
            if path.is_file() and path.suffix.casefold() in extensions and not path.name.startswith("~$"):
                matches.append(path)
    return sorted(matches, key=lambda p: str(p).casefold())



class ReportTable:
    def __init__(self, name, subtitle, headers, widths, rows, empty_message):
        self.name = name
        self.subtitle = subtitle
        self.headers = headers
        self.widths = widths
        self.rows = rows
        self.empty_message = empty_message


def build_report(folder, terms, mode, options, results, errors, stats, cancelled):
    files = []
    extracts = []
    for number, result in enumerate(sorted(results, key=lambda r: (-r["mentions"], r["path"].name.casefold())), 1):
        path = result["path"]
        details = result["details"]
        locations = list(dict.fromkeys(detail["location"] for detail in details))
        preview = next((d["excerpt"] for d in details if d["location"] != "File name"),
                       details[0]["excerpt"] if details else "")
        files.append((number, path.name, path.suffix[1:].upper(), ", ".join(result["terms"]),
                      result["mentions"], ", ".join(locations[:12]), preview, path.parent.name,
                      str(path.parent.relative_to(folder)), None, None, str(path), result["size_kb"],
                      result["modified"], len(details)))
        for detail in details:
            extracts.append((len(extracts) + 1, path.name, detail["term"], detail["matched"],
                             detail["location"], detail["excerpt"], path.parent.name, None, None, str(path)))

    settings = [
        ("Search folder", str(folder)),
        ("Search text", "; ".join(label for label, _ in terms)),
        ("Match mode", mode),
        ("File types", ", ".join(sorted(options["extensions"]))),
        ("Include subfolders", "Yes" if options["recursive"] else "No"),
        ("Search file names too", "Yes" if options["filenames"] else "No"),
        ("Search status", "Cancelled · partial results" if cancelled else "Completed"),
        ("Documents examined", stats["examined"]),
        ("Documents containing matching search terms", len(files)),
        ("Total matching mentions", sum(r["mentions"] for r in results)),
        ("Detailed extracts saved", len(extracts)),
        ("Max extracts per matched file", options["max_extracts"]),
        ("PDF pages with little selectable text", stats["low_text_pages"]),
        ("Skipped / error entries", len(errors)),
        ("Created on", dt.datetime.now().strftime("%d-%b-%Y %I:%M %p")),
        ("Searchable text", "PDFs need selectable text. Text in scanned pages and embedded images is skipped."),
        ("Search detail", "PDF: physical page number; DOCX: paragraph or table; DOC: Word paragraph; TXT: section."),
        ("About sample limit", "Mention count includes all hits. Matching Extracts saves only the first N hits per file."),
        ("Link use", "Excel security settings may ask you to confirm opening a local file."),
    ]
    return (
        ReportTable("Matching Files", f"{len(files):,} matching documents",
                    ("No.", "File name", "Type", "Search term(s) found", "No. of mentions",
                     "Page / paragraph references", "Recognisable extract", "Folder name", "Subfolder path",
                     "OPEN FILE", "OPEN FOLDER", "Full file path", "File size (KB)", "Last modified", "Extracts saved"),
                    (7, 37, 9, 32, 17, 30, 79, 25, 37, 18, 18, 68, 16, 24, 14), files,
                    "No matching documents. Try a shorter phrase or a different spelling."),
        ReportTable("Matching Extracts", "⟦Brackets⟧ mark the exact words found.",
                    ("No.", "File name", "Search term", "Matched words", "Page / paragraph", "Extract from document",
                     "Folder name", "OPEN FILE", "OPEN FOLDER", "Full file path"),
                    (7, 38, 27, 29, 30, 98, 26, 17, 17, 68), extracts, "No extracts found."),
        ReportTable("Search Summary", "Settings and totals for this search.",
                    ("Particular", "Value"), (48, 105), settings, ""),
        ReportTable("Skipped or Errors", "Files or folders the app could not read.",
                    ("No.", "File or folder", "Reason / next action"), (7, 82, 113),
                    [(index, filename, reason) for index, (filename, reason) in enumerate(errors, 1)],
                    "No skipped files or errors."),
    )


def write_report(destination: Path, tables):
    """Export the same rows displayed in the app, with working local file links."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("Excel export requires: pip install openpyxl") from exc

    navy = "17324D"
    workbook = Workbook()
    for index, table in enumerate(tables):
        sheet = workbook.active if index == 0 else workbook.create_sheet()
        sheet.title = table.name
        count = len(table.headers)
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=count)
        sheet.cell(1, 1, f"DOCUMENT FINDER | {table.name.upper()}")
        sheet["A1"].font = Font(name="Aptos Display", size=17, bold=True, color="FFFFFF")
        sheet.row_dimensions[1].height = 34
        sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=count)
        sheet.cell(2, 1, table.subtitle)
        for column, (header, width) in enumerate(zip(table.headers, table.widths), 1):
            sheet.cell(1, column).fill = PatternFill("solid", fgColor=navy)
            cell = sheet.cell(4, column, header)
            cell.fill = PatternFill("solid", fgColor=navy)
            cell.font = Font(name="Aptos", size=10, bold=True, color="FFFFFF")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            sheet.column_dimensions[get_column_letter(column)].width = width
        sheet.row_dimensions[4].height = 30

        path_index = table.headers.index("Full file path") if "Full file path" in table.headers else None
        for row_number, values in enumerate(table.rows, 5):
            path = Path(values[path_index]) if path_index is not None else None
            background = "FFFFFF" if row_number % 2 else "F4F7FA"
            for column, (header, value) in enumerate(zip(table.headers, values), 1):
                cell = sheet.cell(row_number, column, excel_safe(value))
                cell.fill = PatternFill("solid", fgColor=background)
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if header in ("OPEN FILE", "OPEN FOLDER"):
                    target = path if header == "OPEN FILE" else path.parent
                    cell.value = "OPEN DOCUMENT" if header == "OPEN FILE" else "OPEN FOLDER"
                    cell.hyperlink = target.as_uri()
                    cell.font = Font(name="Aptos", size=10, color="185ABC", underline="single", bold=True)
                if isinstance(value, dt.datetime):
                    cell.number_format = "dd-mmm-yyyy hh:mm"
            sheet.row_dimensions[row_number].height = 74 if path else 38
        if not table.rows:
            sheet.cell(5, 2, table.empty_message)
        sheet.freeze_panes = "C5" if path_index is not None else "A5"
        sheet.auto_filter.ref = f"A4:{get_column_letter(count)}{max(5, len(table.rows) + 4)}"
        sheet.sheet_view.showGridLines = False
        sheet.print_title_rows = "1:4"

    # Leave an existing workbook intact if export fails, including when Excel locks it.
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".xlsx", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        workbook.save(temporary)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def do_search(folder, search_text, mode, options, event_queue):
    results = []
    errors = []
    stats = {"examined": 0, "low_text_pages": 0}
    word = None
    pythoncom = None
    try:
        terms = build_search_terms(search_text, mode)
        event_queue.put(("status", "Listing documents …"))
        files = list_files(folder, options["extensions"], options["recursive"], errors, options["cancel"])
        event_queue.put(("listed", len(files), len(errors)))
        if not options["cancel"].is_set() and any(f.suffix.casefold() == ".doc" for f in files):
            try:
                word, pythoncom = get_word_application()
            except Exception as exc:
                errors.append(("Legacy .doc files", f"Microsoft Word integration unavailable: {exc}"))

        next_update = 0
        for file in files:
            if options["cancel"].is_set():
                break
            now = time.monotonic()
            if now >= next_update:
                event_queue.put(("progress", stats["examined"], len(files), len(results), len(errors), file.name))
                next_update = now + 0.12
            try:
                finding = scan_file(file, terms, mode, options, word, stats)
                if finding:
                    results.append(finding)
            except Exception as exc:
                errors.append((str(file), f"{type(exc).__name__}: {exc}"))
            stats["examined"] += 1

        event_queue.put(("progress", stats["examined"], len(files), len(results), len(errors), ""))
        event_queue.put(("status", "Preparing results…"))
        cancelled = options["cancel"].is_set()
        tables = build_report(folder, terms, mode, options, results, errors, stats, cancelled)
        event_queue.put(("done", tables, stats["examined"], cancelled, folder))
    except Exception as exc:
        event_queue.put(("fatal", f"{type(exc).__name__}: {exc}"))
    finally:
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        if pythoncom is not None:
            pythoncom.CoUninitialize()




def demo_pages(number, page_count, cancel, report_page):
    case = DEMO_PHRASE if number % 2 else "Anil Das v. Juniper Trading"
    topics = ("a disputed invoice", "a lease renewal", "a delayed shipment", "a deposit refund")
    records = ("signed correspondence", "payment records", "delivery notes", "meeting minutes")
    for page_number in range(1, page_count + 1):
        if cancel.is_set():
            return
        report_page(page_number)
        yield (case, f"Demo document {number} | Page {page_number} of {page_count}",
               "This is a fictional document for demonstrating file search.",
               f"The sample concerns {random.choice(topics)}. The parties reviewed {random.choice(records)}.")


def write_demo_file(target, pages, cancel):
    temporary = target.with_suffix(".tmp")
    try:
        if target.suffix == ".pdf":
            import pymupdf

            with pymupdf.open() as pdf:
                for lines in pages:
                    page = pdf.new_page()
                    page.insert_text((56, 66), APP_NAME.upper(), fontsize=18, color=(0.25, 0.15, 0.55))
                    page.insert_text((56, 110), "\n".join(lines), fontsize=11)
                if not cancel.is_set():
                    pdf.save(str(temporary))
        elif target.suffix == ".docx":
            from docx import Document

            document = Document()
            for index, lines in enumerate(pages):
                if index:
                    document.add_page_break()
                document.add_heading(lines[0], level=1)
                for line in lines[1:]:
                    document.add_paragraph(line)
            if not cancel.is_set():
                document.save(temporary)
        else:
            with temporary.open("w", encoding="utf-8") as text:
                for index, lines in enumerate(pages):
                    if index:
                        text.write("\f\n")
                    text.write("\n".join(lines) + "\n")
        if cancel.is_set():
            return False
        temporary.replace(target)
        return True
    finally:
        temporary.unlink(missing_ok=True)


def create_demo_files(parent, file_count, page_count, folder_count, formats, cancel, events):
    root = None
    files_written = 0
    folders_created = 0
    error = None
    next_update = 0
    try:
        root = Path(tempfile.mkdtemp(prefix="Document_Finder_Demo_", dir=parent))
        group_size, remainder = divmod(file_count, max(1, folder_count))
        for group in range(max(1, folder_count)):
            if cancel.is_set():
                break
            folder = root
            if folder_count:
                folder = root / f"Folder_{group + 1:03d}"
                folder.mkdir()
                folders_created += 1
            for _ in range(group_size + (group < remainder)):
                if cancel.is_set():
                    break
                number = files_written + 1
                extension = formats[files_written % len(formats)]
                target = folder / f"Demo_File_{number:04d}{extension}"

                def report_page(page_number):
                    nonlocal next_update
                    now = time.monotonic()
                    if now >= next_update:
                        events.put(("progress", files_written + folders_created,
                                    f"Creating {target.name} · page {page_number:,} of {page_count:,}"))
                        next_update = now + 0.15

                pages = demo_pages(number, page_count, cancel, report_page)
                if write_demo_file(target, pages, cancel):
                    files_written += 1
            now = time.monotonic()
            if now >= next_update:
                events.put(("progress", files_written + folders_created, f"Created {folders_created:,} subfolders"))
                next_update = now + 0.15
    except Exception as exc:
        error = str(exc)
    events.put(("done", root, files_written, folders_created, cancel.is_set(), error))


class DemoDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Create demo files")
        self.transient(app)
        self.resizable(True, False)
        self.minsize(590, 375)
        self.configure(background="#F1F0FA")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.cancel = threading.Event()
        self.events = queue.Queue()
        self.busy = False
        self.root_path = None

        panel = ttk.Frame(self, padding=18)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(0, weight=1)
        ttk.Label(panel, text="Create demo files", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(panel, text="Generate PDF, Word and text files with varied fictional content.",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(0, 12))

        fields = ttk.Frame(panel)
        fields.grid(row=2, column=0, sticky="ew")
        self.counts = []
        self.inputs = []
        for i, (label, default) in enumerate((("Total files", "6"), ("Pages per file", "3"), ("Subfolders", "2"))):
            fields.columnconfigure(i, weight=1, uniform="counts")
            ttk.Label(fields, text=label).grid(row=0, column=i, sticky="w")
            var = tk.StringVar(value=default)
            entry = ttk.Entry(fields, textvariable=var, width=10)
            entry.grid(row=1, column=i, sticky="ew", padx=(0, 10 if i < 2 else 0), pady=(4, 0))
            self.counts.append(var)
            self.inputs.append(entry)
        formats = ttk.Frame(panel)
        formats.grid(row=3, column=0, sticky="w", pady=(6, 10))
        self.formats = {}
        for extension, label in ((".pdf", "PDF"), (".docx", "Word"), (".txt", "Text")):
            selected = tk.BooleanVar(value=True)
            self.formats[extension] = selected
            check = ttk.Checkbutton(formats, text=label, variable=selected, style="Export.TCheckbutton")
            check.pack(side="left", padx=(0, 12))
            self.inputs.append(check)
        ttk.Label(formats, text="TXT uses page breaks. Use 0 for no subfolders.",
                  style="Muted.TLabel").pack(side="left")

        ttk.Label(panel, text="Save demo folder inside").grid(row=4, column=0, sticky="w")
        destination = ttk.Frame(panel)
        destination.grid(row=5, column=0, sticky="ew", pady=(4, 9))
        documents = Path.home() / "Documents"
        self.parent_path = tk.StringVar(value=str(documents if documents.is_dir() else Path.home()))
        browse = ttk.Button(destination, text="Browse…", command=self.browse)
        browse.pack(side="right", padx=(7, 0))
        path_entry = ttk.Entry(destination, textvariable=self.parent_path)
        path_entry.pack(side="left", fill="x", expand=True)
        self.inputs.extend((path_entry, browse))

        self.progress = ttk.Progressbar(panel, mode="determinate")
        self.progress.grid(row=6, column=0, sticky="ew")
        self.status = tk.StringVar(value="The app creates a new demo folder at the selected location.")
        ttk.Label(panel, textvariable=self.status, style="Muted.TLabel", wraplength=536).grid(
            row=7, column=0, sticky="w", pady=(4, 7))
        ttk.Label(panel, text="Generated folder path").grid(row=8, column=0, sticky="w")
        self.output = tk.StringVar()
        ttk.Entry(panel, textvariable=self.output, state="readonly").grid(row=9, column=0, sticky="ew", pady=(4, 10))

        actions = ttk.Frame(panel)
        actions.grid(row=10, column=0, sticky="ew")
        self.generate_btn = ttk.Button(actions, text="Generate files", style="Accent.TButton", command=self.generate)
        self.generate_btn.pack(side="left")
        self.close_btn = ttk.Button(actions, text="Close", command=self.close)
        self.close_btn.pack(side="right")
        self.open_btn = ttk.Button(actions, text="Open folder", state="disabled", command=self.open_folder)
        self.open_btn.pack(side="left", padx=(7, 0))
        self.use_btn = ttk.Button(actions, text="Use demo in Search", state="disabled", command=self.use_demo)
        self.use_btn.pack(side="left", padx=(7, 0))
        self.wait_visibility()
        self.grab_set()
        self.inputs[0].focus_set()

    def browse(self):
        path = filedialog.askdirectory(parent=self, title="Choose where to create demo files",
                                       initialdir=self.parent_path.get())
        if path:
            self.parent_path.set(path)

    def generate(self):
        if self.busy:
            return
        try:
            files, pages, folders = (int(field.get()) for field in self.counts)
            if files < 1 or pages < 1 or folders < 0:
                raise ValueError
        except ValueError:
            self.status.set("Enter at least 1 file and 1 page per file. Subfolders can be 0 or more.")
            return
        formats = tuple(extension for extension, selected in self.formats.items() if selected.get())
        if not formats:
            self.status.set("Select at least one file format.")
            return
        try:
            entered_path = self.parent_path.get().strip().strip('"')
            parent = Path(entered_path).expanduser().resolve() if entered_path else None
            if parent is None or not parent.is_dir():
                raise ValueError
        except (OSError, RuntimeError, ValueError):
            self.status.set("Choose an existing destination folder.")
            return

        self.busy = True
        self.cancel.clear()
        for button in (self.generate_btn, self.open_btn, self.use_btn, *self.inputs):
            button.configure(state="disabled")
        self.close_btn.configure(text="Cancel generation")
        self.output.set("")
        self.status.set("Creating demo folder…")
        self.work_units = files + folders
        self.progress.configure(value=0)
        self.generated_formats = formats
        threading.Thread(target=create_demo_files, args=(parent, files, pages, folders, formats, self.cancel, self.events),
                         daemon=True).start()
        self.after(100, self.check_progress)

    def check_progress(self):
        try:
            while True:
                tag, *values = self.events.get_nowait()
                if tag == "progress":
                    done, label = values
                    self.progress.configure(value=done * 100 // self.work_units)
                    if not self.cancel.is_set():
                        self.status.set(label)
                else:
                    self.show_output(*values)
                    return
        except queue.Empty:
            self.after(100, self.check_progress)

    def show_output(self, path, files, folders, cancelled, error):
        self.busy = False
        self.root_path = path
        self.progress.configure(value=(files + folders) * 100 // self.work_units)
        self.output.set(str(path) if path else "")
        if path:
            self.open_btn.configure(state="normal")
        if files:
            self.use_btn.configure(state="normal")
        for widget in (self.generate_btn, *self.inputs):
            widget.configure(state="normal")
        self.close_btn.configure(text="Close", state="normal")
        counts = f"Created {files:,} files and {folders:,} subfolders."
        if error is not None:
            self.status.set(f"{counts} Generation stopped.")
            messagebox.showerror(APP_NAME, error, parent=self)
        elif cancelled:
            self.status.set(f"Generation cancelled. {counts}")
        else:
            self.status.set(counts)

    def open_folder(self):
        self.app.open_path(self.root_path)

    def use_demo(self):
        self.app.folder_var.set(str(self.root_path))
        self.app.search_box.delete("1.0", "end")
        self.app.search_box.insert("1.0", DEMO_PHRASE)
        self.app.recursive_var.set(True)
        self.app.mode_var.set("Any phrase (OR)")
        for extension, selected in self.app.file_vars.items():
            selected.set(extension in self.generated_formats)
        self.destroy()

    def close(self):
        if self.busy:
            self.cancel.set()
            self.status.set("Cancelling… completed files will remain in the demo folder.")
            self.close_btn.configure(state="disabled")
        else:
            self.destroy()


def display_value(value):
    if isinstance(value, dt.datetime):
        return value.strftime("%d-%b-%Y %H:%M")
    return "" if value is None else str(value)


class ResultsTable(ttk.Frame):
    PAGE_SIZE = 250

    def __init__(self, parent, table, open_path, show_extracts):
        super().__init__(parent, padding=(14, 12), style="Card.TFrame")
        self.table = table
        self.indices = [i for i, header in enumerate(table.headers) if header not in ("OPEN FILE", "OPEN FOLDER")]
        self.path_index = table.headers.index("Full file path") if "Full file path" in table.headers else None
        self.filtered = table.rows
        self.page = 0
        self.sort_column = None
        self.reverse = False
        self.file_filter = None
        self.pending_filter = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(self, style="Card.TFrame")
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        self.subtitle = ttk.Label(toolbar, text=table.subtitle, style="CardMuted.TLabel")
        self.subtitle.pack(side="left")
        self.filter_var = tk.StringVar()
        ttk.Button(toolbar, text="Clear", command=self.clear_filter).pack(side="right", padx=(6, 0))
        filter_input = ttk.Entry(toolbar, textvariable=self.filter_var, width=25)
        filter_input.pack(side="right")
        ttk.Label(toolbar, text="Filter rows", style="Card.TLabel").pack(side="right", padx=(0, 8))
        self.filter_var.trace_add("write", self.schedule_filter)
        filter_input.bind("<Return>", lambda _event: self.apply_filter())

        grid = ttk.Frame(self, style="Card.TFrame")
        grid.grid(row=1, column=0, sticky="nsew")
        grid.rowconfigure(0, weight=1)
        grid.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(grid, columns=[str(i) for i in self.indices], show="headings", selectmode="browse",
                                 height=7)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y = ttk.Scrollbar(grid, orient="vertical", command=self.tree.yview)
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x = ttk.Scrollbar(grid, orient="horizontal", command=self.tree.xview)
        scroll_x.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree.tag_configure("stripe", background="#F6F5FE")
        for index in self.indices:
            header = table.headers[index]
            width = table.widths[index] * 7
            width = {"File name": 220, "Search term(s) found": 180, "No. of mentions": 140,
                     "Page / paragraph references": 200, "Search term": 140,
                     "Matched words": 145, "Page / paragraph": 160}.get(header, width)
            self.tree.column(str(index), width=width, minwidth=42, stretch=False,
                             anchor="e" if header in ("No.", "No. of mentions", "File size (KB)", "Extracts saved") else "w")
        self.update_headings()

        actions = ttk.Frame(self, style="Card.TFrame")
        actions.grid(row=2, column=0, sticky="ew", pady=(9, 8))
        self.next_button = ttk.Button(actions, text="Next", command=lambda: self.move_page(1))
        self.next_button.pack(side="right", padx=(6, 0))
        self.previous_button = ttk.Button(actions, text="Previous", command=lambda: self.move_page(-1))
        self.previous_button.pack(side="right", padx=(10, 0))
        self.row_count = ttk.Label(actions, style="CardMuted.TLabel")
        self.row_count.pack(side="right")
        self.selection_buttons = []
        if self.path_index is not None:
            for label, callback in (
                ("Open document", lambda path: open_path(path)),
                ("Open folder", lambda path: open_path(path.parent)),
                ("View file extracts", show_extracts if table.name == "Matching Files" else None),
            ):
                if callback is not None:
                    button = ttk.Button(actions, text=label, command=lambda action=callback: self.use_path(action))
                    button.pack(side="left", padx=(0, 6))
                    self.selection_buttons.append(button)
            self.tree.bind("<Double-1>", lambda event: self.open_row(event, open_path))

        self.preview_button = ttk.Button(actions, text="Hide details", command=self.toggle_preview)
        self.preview_button.pack(side="left", padx=(0, 6))
        self.preview = ttk.Frame(self, style="Card.TFrame")
        self.preview.grid(row=3, column=0, sticky="ew")
        ttk.Label(self.preview, text="Selected row", style="CardHeading.TLabel").pack(anchor="w", pady=(0, 4))
        detail = ttk.Frame(self.preview, style="Card.TFrame")
        detail.pack(fill="x")
        self.detail = tk.Text(detail, height=5, wrap="word", font=("Segoe UI", 10), state="disabled",
                              relief="flat", padx=11, pady=7, background="#F1EFFF", foreground="#211B41")
        self.detail.tag_configure("field", font=("Segoe UI", 10, "bold"))
        detail_scroll = ttk.Scrollbar(detail, orient="vertical", command=self.detail.yview)
        detail_scroll.pack(side="right", fill="y")
        self.detail.configure(yscrollcommand=detail_scroll.set)
        self.detail.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.update_detail)
        self.render_page()

    def toggle_preview(self):
        if self.preview.winfo_manager():
            self.preview.grid_remove()
            self.preview_button.configure(text="Show details")
        else:
            self.preview.grid()
            self.preview_button.configure(text="Hide details")

    def update_headings(self):
        for index in self.indices:
            arrow = ("  ▼" if self.reverse else "  ▲") if index == self.sort_column else ""
            self.tree.heading(str(index), text=self.table.headers[index] + arrow,
                              command=lambda col=index: self.sort(col))

    def sort(self, index):
        self.reverse = not self.reverse if index == self.sort_column else False
        self.sort_column = index
        self.update_headings()
        self.apply_filter()

    def schedule_filter(self, *_):
        if self.pending_filter is not None:
            self.after_cancel(self.pending_filter)
        self.pending_filter = self.after(180, self.apply_filter)

    def destroy(self):
        if self.pending_filter is not None:
            self.after_cancel(self.pending_filter)
        super().destroy()

    def clear_filter(self):
        self.file_filter = None
        self.subtitle.configure(text=self.table.subtitle)
        self.filter_var.set("")
        self.apply_filter()

    def show_for_file(self, path):
        self.file_filter = str(path)
        name = path.name
        self.subtitle.configure(text=f"Extracts for {name if len(name) <= 45 else name[:42] + '…'}")
        self.filter_var.set("")
        self.apply_filter()

    def apply_filter(self):
        if self.pending_filter is not None:
            self.after_cancel(self.pending_filter)
            self.pending_filter = None
        query = self.filter_var.get().strip().casefold()
        rows = self.table.rows
        if self.file_filter is not None:
            rows = [row for row in rows if row[self.path_index] == self.file_filter]
        if query:
            rows = [row for row in rows if any(query in display_value(row[i]).casefold() for i in self.indices)]
        if self.sort_column is not None:
            def sort_key(row):
                value = row[self.sort_column]
                return (1, value.casefold()) if isinstance(value, str) else (0, value)

            rows = sorted(rows, key=sort_key, reverse=self.reverse)
        self.filtered = rows
        self.page = 0
        self.render_page()

    def move_page(self, offset):
        self.page += offset
        self.render_page()

    def render_page(self):
        start = self.page * self.PAGE_SIZE
        stop = min(start + self.PAGE_SIZE, len(self.filtered))
        self.tree.delete(*self.tree.get_children())
        for index in range(start, stop):
            row = self.filtered[index]
            self.tree.insert("", "end", iid=str(index), values=[display_value(row[i]) for i in self.indices],
                             tags=("stripe",) if index % 2 else ())
        self.tree.yview_moveto(0)
        self.row_count.configure(text=f"{start + 1:,}–{stop:,} of {len(self.filtered):,}" if stop else "0 rows")
        self.previous_button.configure(state="normal" if start else "disabled")
        self.next_button.configure(state="normal" if stop < len(self.filtered) else "disabled")
        self.update_detail()

    def selected_row(self):
        selection = self.tree.selection()
        return self.filtered[int(selection[0])] if selection else None

    def update_detail(self, _event=None):
        row = self.selected_row()
        for button in self.selection_buttons:
            button.configure(state="normal" if row is not None else "disabled")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if row is not None:
            if self.table.name == "Search Summary":
                self.detail.insert("end", row[0] + "\n", "field")
                self.detail.insert("end", display_value(row[1]))
            else:
                preferred = ("File name", "Page / paragraph", "Extract from document", "Recognisable extract")
                labels = self.table.headers
                ordered_indices = sorted(self.indices, key=lambda i: preferred.index(labels[i])
                                         if labels[i] in preferred else len(preferred))
                for index in ordered_indices:
                    self.detail.insert("end", labels[index] + "\n", "field")
                    self.detail.insert("end", display_value(row[index]) + "\n")
        elif not self.table.rows:
            self.detail.insert("end", self.table.empty_message)
        elif not self.filtered:
            self.detail.insert("end", "No rows match the current filter.")
        elif self.file_filter is not None:
            self.detail.insert("end", f"Showing extracts for {Path(self.file_filter).name}. Select a row to read it in full.")
        else:
            self.detail.insert("end", "Select a row to read its full details.")
        self.detail.configure(state="disabled")

    def use_path(self, action):
        row = self.selected_row()
        if row is not None:
            action(Path(row[self.path_index]))

    def open_row(self, event, open_path):
        row = self.tree.identify_row(event.y)
        if row:
            open_path(Path(self.filtered[int(row)][self.path_index]))


class CaseLawApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1120x730")
        self.minsize(870, 650)
        self.configure(background="#F1F0FA")
        self.events = queue.Queue()
        self.cancel_event = threading.Event()
        self.running = False
        self.exporting = False
        self.tables = None
        self.results_folder = None
        self.last_export = None
        self.on_results = False

        self.configure_styles()
        banner = tk.Frame(self, background="#171333", padx=22, pady=10)
        banner.pack(fill="x")
        tk.Frame(banner, background="#A791FF", width=5, height=27).pack(side="left", padx=(0, 10))
        tk.Label(banner, text=APP_NAME, font=("Segoe UI", 18, "bold"),
                 foreground="white", background="#171333").pack(side="left")
        self.view_btn = ttk.Button(banner, text="Results", style="Nav.TButton", command=self.show_results, state="disabled")
        self.view_btn.pack(side="right")
        self.search_nav = ttk.Button(banner, text="Search", style="NavSelected.TButton", command=self.show_search)
        self.search_nav.pack(side="right", padx=(0, 8))

        pages = ttk.Frame(self, padding=(18, 12))
        pages.pack(fill="both", expand=True)
        pages.columnconfigure(0, weight=1)
        pages.rowconfigure(0, weight=1)
        self.search_page = ttk.Frame(pages)
        self.results_page = ttk.Frame(pages)
        for page in (self.search_page, self.results_page):
            page.grid(row=0, column=0, sticky="nsew")
        self.build_search_page()
        self.build_results_page()
        self.show_search()
        self.after(100, self.process_events)


    def configure_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), foreground="#211B41")
        style.configure("TFrame", background="#F1F0FA")
        style.configure("TLabel", background="#F1F0FA")
        style.configure("Muted.TLabel", foreground="#585373")
        style.configure("Title.TLabel", font=("Segoe UI", 25, "bold"), foreground="#1B1638")
        style.configure("Card.TFrame", background="white")
        style.configure("Card.TLabel", background="white")
        style.configure("CardMuted.TLabel", background="white", foreground="#585373")
        style.configure("CardHeading.TLabel", background="white", font=("Segoe UI", 11, "bold"))
        style.configure("TCheckbutton", background="white")
        style.map("TCheckbutton", background=[("active", "#EFEBFF")])
        style.configure("Export.TCheckbutton", background="#F1F0FA")
        style.configure("TButton", background="#F7F5FF", bordercolor="#D9D3F0", padding=(10, 5))
        style.map("TButton", background=[("pressed", "#DED6FA"), ("active", "#EDE8FF")])
        style.configure("Accent.TButton", background="#5941D1", foreground="white", bordercolor="#5941D1",
                        font=("Segoe UI", 10, "bold"), padding=(15, 7))
        style.map("Accent.TButton", background=[("disabled", "#E6E1F6"), ("pressed", "#3C278F"), ("active", "#4931B6")],
                  foreground=[("disabled", "#686183"), ("!disabled", "white")])
        style.configure("Nav.TButton", background="#2B2358", foreground="#F4F0FF", bordercolor="#4A3F76", padding=(16, 6))
        style.map("Nav.TButton", background=[("active", "#44367D")],
                  foreground=[("disabled", "#AAA1C6"), ("!disabled", "#F4F0FF")])
        style.configure("NavSelected.TButton", background="#B7A6FF", foreground="#191336", bordercolor="#B7A6FF",
                        font=("Segoe UI", 10, "bold"), padding=(16, 6))
        style.map("NavSelected.TButton", background=[("active", "#CBBDFF")])
        for widget in ("TEntry", "TCombobox", "TSpinbox"):
            style.configure(widget, padding=4, bordercolor="#D0C8EA", fieldbackground="#FCFBFF")
        style.configure("TNotebook", background="#F1F0FA", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(15, 8), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", "#5941D1"), ("active", "#DDD4FE"), ("!selected", "#E8E2F9")],
                  foreground=[("selected", "white"), ("!selected", "#36285F")])
        style.configure("Treeview", rowheight=30, bordercolor="#E1DBF4", background="white", fieldbackground="white")
        style.configure("Treeview.Heading", background="#EAE4FF", foreground="#36285F",
                        font=("Segoe UI", 10, "bold"), padding=6)
        style.map("Treeview.Heading", background=[("active", "#D9CDFC")])
        style.map("Treeview", background=[("selected", "#DCD1FF")], foreground=[("selected", "#24175B")])
        style.configure("Live.Horizontal.TProgressbar", background="#65E6B9", troughcolor="#352D62",
                        bordercolor="#352D62", lightcolor="#65E6B9", darkcolor="#65E6B9")

    def build_search_page(self):
        page = self.search_page
        page.columnconfigure(0, weight=3, minsize=470)
        page.columnconfigure(1, weight=2, minsize=300)
        page.rowconfigure(2, weight=1)
        ttk.Label(page, text="Search your documents", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(page, text=TAGLINE,
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 14))

        form = ttk.Frame(page, padding=(17, 14), style="Card.TFrame")
        form.grid(row=2, column=0, sticky="nsew", padx=(0, 12))
        form.columnconfigure(0, weight=1)
        form.rowconfigure(3, weight=1)
        ttk.Label(form, text="Folder to search", style="CardHeading.TLabel").grid(row=0, column=0, sticky="w")
        folder = ttk.Frame(form, style="Card.TFrame")
        folder.grid(row=1, column=0, sticky="ew", pady=(5, 10))
        self.folder_var = tk.StringVar()
        ttk.Button(folder, text="Choose folder…", style="Accent.TButton", command=self.choose_folder).pack(side="right", padx=(8, 0))
        self.folder_input = ttk.Entry(folder, textvariable=self.folder_var)
        self.folder_input.pack(side="left", fill="x", expand=True)

        ttk.Label(form, text="Words or phrases", style="CardHeading.TLabel").grid(row=2, column=0, sticky="w")
        editor = ttk.Frame(form, style="Card.TFrame")
        editor.grid(row=3, column=0, sticky="nsew", pady=(5, 0))
        self.search_box = tk.Text(editor, height=3, width=22, wrap="word", font=("Segoe UI", 11), padx=10, pady=7,
                                  relief="flat", highlightbackground="#D0C8EA", highlightcolor="#5941D1",
                                  highlightthickness=1, undo=True, background="#FCFBFF", foreground="#211B41",
                                  insertbackground="#211B41", selectbackground="#DCD1FF")
        scroll = ttk.Scrollbar(editor, orient="vertical", command=self.search_box.yview)
        scroll.pack(side="right", fill="y")
        self.search_box.configure(yscrollcommand=scroll.set)
        self.search_box.pack(side="left", fill="both", expand=True)

        tools = ttk.Frame(form, style="Card.TFrame")
        tools.grid(row=4, column=0, sticky="ew", pady=(6, 8))
        ttk.Label(tools, text="One phrase per line", style="CardMuted.TLabel").pack(side="left")
        ttk.Button(tools, text="Load text file…", command=self.load_terms).pack(side="right")
        ttk.Button(tools, text="Paste", command=self.paste_terms).pack(side="right", padx=(0, 6))

        options = ttk.Frame(form, style="Card.TFrame")
        options.grid(row=5, column=0, sticky="ew", pady=(0, 8))
        options.columnconfigure(0, weight=1)
        options.columnconfigure(1, weight=1)
        modes = ("Any phrase (OR)", "All phrases in each file (AND)", "Any word (OR)", "All words in each file (AND)")
        self.mode_var = tk.StringVar(value=modes[0])
        ttk.Label(options, text="Match method", style="CardHeading.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Combobox(options, textvariable=self.mode_var, values=modes, state="readonly", width=22).grid(
            row=1, column=0, sticky="ew", pady=(3, 2), padx=(0, 14))

        ttk.Label(options, text="File types", style="CardHeading.TLabel").grid(row=0, column=1, sticky="w")
        file_types = ttk.Frame(options, style="Card.TFrame")
        file_types.grid(row=1, column=1, sticky="w")
        file_types_entries = ((".pdf", "PDF"), (".docx", ".docx"), (".doc", ".doc"), (".txt", "TXT"))
        self.file_vars = {extension: tk.BooleanVar(value=True) for extension, _ in file_types_entries}
        for extension, label in file_types_entries:
            ttk.Checkbutton(file_types, text=label, variable=self.file_vars[extension]).pack(side="left", padx=(0, 5))
        self.recursive_var = tk.BooleanVar(value=True)
        self.filenames_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(options, text="Include subfolders", variable=self.recursive_var).grid(row=2, column=0, sticky="w")
        ttk.Checkbutton(options, text="Also search file names", variable=self.filenames_var).grid(row=2, column=1, sticky="w")
        limit = ttk.Frame(form, style="Card.TFrame")
        limit.grid(row=6, column=0, sticky="ew")
        ttk.Label(limit, text="Max extracts per file", style="Card.TLabel").pack(side="left")
        self.limit_var = tk.StringVar(value="100")
        ttk.Spinbox(limit, from_=1, to=1000, width=6, textvariable=self.limit_var).pack(side="left", padx=(8, 0))

        footer = ttk.Frame(form, style="Card.TFrame")
        footer.grid(row=7, column=0, sticky="ew", pady=(12, 0))
        self.run_btn = ttk.Button(footer, text="Start search", style="Accent.TButton", command=self.run_search)
        self.run_btn.pack(side="left")
        self.cancel_btn = ttk.Button(footer, text="Cancel search", command=self.cancel_search, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))
        self.demo_btn = ttk.Button(footer, text="Create demo files…", command=lambda: DemoDialog(self))
        self.demo_btn.pack(side="right")
        self.bind("<Control-Return>", lambda _event: self.run_search() if not self.on_results else None)
        self.build_progress_panel(page)

    def build_progress_panel(self, page):
        panel = tk.Frame(page, background="#211A47", padx=18, pady=17)
        panel.grid(row=2, column=1, sticky="nsew")
        tk.Label(panel, text="Search progress", background="#211A47", foreground="white",
                 font=("Segoe UI", 17, "bold")).pack(anchor="w")

        self.status_var = tk.StringVar(value="Ready to search")
        self.file_var = tk.StringVar(value="Choose a folder and enter a search phrase to begin.")
        self.percent_var = tk.StringVar(value="0%")
        tk.Label(panel, textvariable=self.percent_var, background="#211A47", foreground="#65E6B9",
                 font=("Segoe UI", 32, "bold")).pack(anchor="w", pady=(12, 0))
        self.bar = ttk.Progressbar(panel, style="Live.Horizontal.TProgressbar", mode="determinate", maximum=100)
        self.bar.pack(fill="x", pady=(2, 12))
        tk.Label(panel, textvariable=self.status_var, background="#211A47", foreground="white",
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        current = tk.Label(panel, textvariable=self.file_var, background="#211A47", foreground="#CDC3EF",
                           font=("Segoe UI", 10), height=2, justify="left", anchor="nw")
        current.pack(fill="x", pady=(4, 15))
        current.bind("<Configure>", lambda event: current.configure(wraplength=max(1, event.width - 2)))

        metrics = tk.Frame(panel, background="#211A47")
        metrics.pack(fill="x")
        self.search_counts = [tk.StringVar(value="0") for _ in range(3)]
        for i, (value, label, color) in enumerate(zip(self.search_counts, ("Checked", "Matches", "Errors"),
                                                       ("#C4B4FF", "#65E6B9", "#FFD179"))):
            metrics.columnconfigure(i, weight=1, uniform="metrics")
            tile = tk.Frame(metrics, background="#352D62", padx=6, pady=8)
            tile.grid(row=0, column=i, sticky="ew", padx=(0, 5 if i < 2 else 0))
            tk.Label(tile, textvariable=value, background="#352D62", foreground=color,
                     font=("Segoe UI", 15, "bold")).pack()
            tk.Label(tile, text=label, background="#352D62", foreground="white",
                     font=("Segoe UI", 9)).pack()
        tk.Label(panel, text="PDF pages need selectable text.", background="#211A47", foreground="#CDC3EF",
                 font=("Segoe UI", 9)).pack(side="bottom", anchor="w", pady=(10, 0))

    def build_results_page(self):
        page = self.results_page
        page.columnconfigure(0, weight=1)
        page.rowconfigure(2, weight=1)
        heading = ttk.Frame(page)
        heading.grid(row=0, column=0, sticky="ew")
        ttk.Label(heading, text="Search results", style="Title.TLabel").pack(side="left")
        self.export_btn = ttk.Button(heading, text="Export to Excel…", style="Accent.TButton", command=self.export)
        self.export_btn.pack(side="right")
        self.fullscreen_btn = ttk.Button(heading, text="Full screen (F11)", command=self.toggle_fullscreen)
        self.fullscreen_btn.pack(side="right", padx=(0, 8))

        summary = ttk.Frame(page)
        summary.grid(row=1, column=0, sticky="ew", pady=(7, 10))
        self.result_counts = [tk.StringVar(value="0") for _ in range(4)]
        tiles = (("Matching files", "#E8E0FF", "#442795"), ("Extracts", "#DEF8EF", "#075B49"),
                 ("Files checked", "#E4EDFF", "#233A77"), ("Skipped or errors", "#FFF0D5", "#70460D"))
        for i, (value, (label, background, foreground)) in enumerate(zip(self.result_counts, tiles)):
            summary.columnconfigure(i, weight=1, uniform="summary")
            card = tk.Frame(summary, background=background, padx=10, pady=4)
            card.grid(row=0, column=i, sticky="ew", padx=(0, 7 if i < 3 else 0))
            tk.Label(card, textvariable=value, background=background, foreground=foreground,
                     font=("Segoe UI", 15, "bold")).pack(side="left", padx=(0, 6))
            tk.Label(card, text=label, background=background, foreground=foreground,
                     font=("Segoe UI", 9)).pack(side="left")

        self.notebook = ttk.Notebook(page)
        self.notebook.grid(row=2, column=0, sticky="nsew")
        self.notebook.enable_traversal()
        footer = ttk.Frame(page)
        footer.grid(row=3, column=0, sticky="ew", pady=(7, 0))
        self.open_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(footer, text="Open after export", variable=self.open_var,
                        style="Export.TCheckbutton").pack(side="right")
        self.results_notice = ttk.Label(footer, style="Muted.TLabel")
        self.results_notice.pack(side="left", padx=(0, 12))
        self.export_status = ttk.Label(footer, style="Muted.TLabel", wraplength=550)
        self.export_status.pack(side="left")
        self.bind("<F11>", lambda _event: self.toggle_fullscreen())
        self.bind("<Escape>", lambda _event: self.set_fullscreen(False) if self.attributes("-fullscreen") else None)

    def show_search(self):
        if self.on_results:
            self.set_fullscreen(False)
            if self.search_window_state == "normal":
                if sys.platform == "win32":
                    self.state("normal")
                else:
                    self.attributes("-zoomed", False)
        self.on_results = False
        self.results_page.grid_remove()
        self.search_page.grid()
        self.search_nav.configure(style="NavSelected.TButton")
        self.view_btn.configure(style="Nav.TButton")
        self.folder_input.focus_set()

    def show_results(self):
        if self.tables is None or self.on_results:
            return
        self.on_results = True
        self.search_window_state = self.state() if sys.platform == "win32" else (
            "zoomed" if self.attributes("-zoomed") else "normal")
        self.search_page.grid_remove()
        self.results_page.grid()
        self.search_nav.configure(style="Nav.TButton")
        self.view_btn.configure(style="NavSelected.TButton")
        if sys.platform == "win32":
            self.state("zoomed")
        else:
            self.attributes("-zoomed", True)
        self.notebook.focus_set()

    def set_fullscreen(self, enabled):
        self.attributes("-fullscreen", enabled)
        self.fullscreen_btn.configure(text="Exit full screen (Esc)" if enabled else "Full screen (F11)")

    def toggle_fullscreen(self):
        if self.on_results:
            self.set_fullscreen(not self.attributes("-fullscreen"))


    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Choose the folder containing your documents")
        if folder:
            self.folder_var.set(folder)

    def paste_terms(self):
        try:
            self.search_box.insert("insert", self.clipboard_get())
        except tk.TclError:
            messagebox.showinfo(APP_NAME, "The clipboard does not contain text.", parent=self)

    def load_terms(self):
        file = filedialog.askopenfilename(parent=self, title="Load search phrases", filetypes=[("Text files", "*.txt")])
        if file:
            try:
                content = Path(file).read_text(encoding="utf-8-sig")
                existing = self.search_box.get("1.0", "end-1c")
                self.search_box.insert("end", ("\n" if existing and not existing.endswith("\n") else "") + content)
            except (OSError, UnicodeError) as exc:
                messagebox.showerror(APP_NAME, str(exc), parent=self)

    def run_search(self):
        if self.running or self.exporting:
            return
        folder_text = self.folder_var.get().strip().strip('"').strip()
        try:
            folder = Path(folder_text).expanduser().resolve() if folder_text else None
            if folder is None or not folder.is_dir():
                raise ValueError("Choose an existing folder to search.")
            search_text = self.search_box.get("1.0", "end-1c")
            mode = self.mode_var.get()
            if not build_search_terms(search_text, mode):
                raise ValueError("Enter at least one word or phrase.")
            extensions = {ext for ext, selected in self.file_vars.items() if selected.get()}
            if not extensions:
                raise ValueError("Select at least one file type.")
            try:
                max_extracts = int(self.limit_var.get())
            except ValueError:
                max_extracts = 0
            if not 1 <= max_extracts <= 1000:
                raise ValueError("Enter an extract limit between 1 and 1000.")
        except (OSError, RuntimeError, ValueError) as exc:
            messagebox.showwarning(APP_NAME, str(exc), parent=self)
            return

        options = {"extensions": extensions, "recursive": self.recursive_var.get(),
                   "filenames": self.filenames_var.get(), "max_extracts": max_extracts, "cancel": self.cancel_event}
        self.cancel_event.clear()
        self.running = True
        self.run_btn.configure(state="disabled")
        self.demo_btn.configure(state="disabled")
        self.view_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.bar.configure(mode="indeterminate", value=0)
        self.bar.start(15)
        self.percent_var.set("…")
        self.status_var.set("Finding documents…")
        self.file_var.set("Scanning the selected folder.")
        for count in self.search_counts:
            count.set("0")
        threading.Thread(target=do_search, args=(folder, search_text, mode, options, self.events), daemon=True).start()

    def cancel_search(self):
        self.cancel_event.set()
        self.status_var.set("Cancelling…")
        self.file_var.set("Matches already found will appear in Results.")
        self.cancel_btn.configure(state="disabled")

    def finish_search(self):
        self.running = False
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.run_btn.configure(state="normal")
        self.demo_btn.configure(state="normal")
        self.cancel_btn.configure(state="disabled")
        self.view_btn.configure(state="normal" if self.tables is not None else "disabled")

    def populate_results(self, tables, examined, cancelled, folder):
        self.tables = tables
        self.results_folder = folder
        self.last_export = None
        for child in self.notebook.winfo_children():
            child.destroy()
        self.result_tabs = {}
        for table in tables:
            tab = ResultsTable(self.notebook, table, self.open_path, self.show_extracts)
            self.notebook.add(tab, text=table.name)
            self.result_tabs[table.name] = tab
        self.notebook.select(0)
        files, extracts, _summary, errors = tables
        counts = (len(files.rows), len(extracts.rows), examined, len(errors.rows))
        for label, value in zip(self.result_counts, counts):
            label.set(f"{value:,}")
        self.results_notice.configure(text="Partial results · search cancelled" if cancelled else "")
        self.export_status.configure(text="")
        self.status_var.set("Search cancelled" if cancelled else "Search complete")
        self.file_var.set("Partial matches are available in Results." if cancelled else "Open Results to review the findings.")
        self.show_results()

    def show_extracts(self, path):
        tab = self.result_tabs["Matching Extracts"]
        tab.show_for_file(path)
        self.notebook.select(tab)

    def open_path(self, path):
        try:
            if sys.platform == "win32":
                os.startfile(path)
            else:
                import subprocess
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Could not open {path}\n\n{exc}", parent=self)

    def export(self):
        if self.exporting or self.tables is None:
            return
        initial = self.last_export or self.results_folder / f"Document_Finder_Search_{dt.datetime.now():%Y%m%d_%H%M%S}.xlsx"
        filename = filedialog.asksaveasfilename(parent=self, title="Export Excel report", initialfile=initial.name,
                                               initialdir=initial.parent, defaultextension=".xlsx",
                                               filetypes=[("Excel workbook", "*.xlsx")])
        if not filename:
            return
        destination = Path(filename)
        if destination.suffix.casefold() != ".xlsx":
            destination = destination.with_suffix(".xlsx")
            if destination.exists() and not messagebox.askyesno(APP_NAME, f"Replace {destination.name}?", parent=self):
                return
        tables = self.tables
        open_after = self.open_var.get()
        self.exporting = True
        self.run_btn.configure(state="disabled")
        self.export_btn.configure(state="disabled")
        self.export_status.configure(text="Exporting Excel report…")

        def save():
            try:
                write_report(destination, tables)
            except Exception as exc:
                self.events.put(("export_error", str(exc)))
            else:
                self.events.put(("exported", destination, open_after))

        threading.Thread(target=save).start()

    def process_events(self):
        try:
            while True:
                tag, *values = self.events.get_nowait()
                if tag == "status" and not self.cancel_event.is_set():
                    self.status_var.set(values[0])
                elif tag == "listed":
                    total, errors = values
                    self.bar.stop()
                    self.bar.configure(mode="determinate", value=0)
                    self.percent_var.set("0%")
                    self.search_counts[2].set(f"{errors:,}")
                    if not self.cancel_event.is_set():
                        self.status_var.set(f"Found {total:,} files")
                        self.file_var.set("Opening documents…")
                elif tag == "progress":
                    current, total, found, errors, filename = values
                    percentage = current * 100 // max(1, total)
                    self.bar.configure(value=percentage)
                    self.percent_var.set(f"{percentage}%")
                    for label, value in zip(self.search_counts, (current, found, errors)):
                        label.set(f"{value:,}")
                    if not self.cancel_event.is_set():
                        self.status_var.set(f"{current:,} of {total:,} files checked")
                        self.file_var.set(filename if len(filename) <= 62 else f"{filename[:44]}…{filename[-17:]}")
                elif tag == "done":
                    self.populate_results(*values)
                    self.finish_search()
                    if not values[2]:
                        self.bar.configure(value=100)
                        self.percent_var.set("100%")
                elif tag == "fatal":
                    self.finish_search()
                    self.status_var.set("Search could not finish")
                    self.file_var.set("Review the error and try again.")
                    self.percent_var.set("—")
                    messagebox.showerror(APP_NAME, values[0], parent=self)
                elif tag in ("exported", "export_error"):
                    self.exporting = False
                    self.run_btn.configure(state="normal")
                    self.export_btn.configure(state="normal")
                    if tag == "exported":
                        self.last_export, open_after = values
                        self.export_status.configure(text=f"Saved {self.last_export}")
                        if open_after:
                            self.open_path(self.last_export)
                    else:
                        self.export_status.configure(text="Excel export failed.")
                        messagebox.showerror(APP_NAME, f"Could not save the Excel report.\n\n{values[0]}", parent=self)
        except queue.Empty:
            pass
        self.after(100, self.process_events)


if __name__ == "__main__":
    CaseLawApp().mainloop()
