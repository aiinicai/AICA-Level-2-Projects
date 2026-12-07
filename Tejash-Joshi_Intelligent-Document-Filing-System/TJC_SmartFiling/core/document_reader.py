"""Read documents into text. Never executes macros, scripts or external links."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from core.ocr_engine import OCREngine, OCRUnavailable
from utils.logging_utils import get_logger

log = get_logger("reader")

SUPPORTED = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xls", ".xlsx", ".doc", ".docx", ".csv", ".txt"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MIN_TEXT_PER_PAGE = 40  # fewer characters than this -> treat page as scanned
MAX_PAGES_OCR = 8
MAX_CHARS = 400_000


@dataclass
class DocContent:
    path: Path
    pages: list[str] = field(default_factory=list)
    page_count: int = 0
    used_ocr: bool = False
    needs_password: bool = False
    error_code: str = ""        # standard error code if unreadable
    error_detail: str = ""
    tables: list[list[list[str]]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    method: str = ""
    ocr_confidence: float = 100.0   # lowest Tesseract mean word confidence of the OCR'd pages
    ocr_passes: list = field(default_factory=list)   # every OCR reading: (text, confidence, {word: confidence})

    @property
    def text(self) -> str:
        return "\n".join(self.pages)

    @property
    def ok(self) -> bool:
        return not self.error_code


PasswordProvider = Callable[[Path], str | None]


class DocumentReader:
    def __init__(self, ocr: OCREngine | None = None, ocr_enabled: bool = True,
                 password_provider: PasswordProvider | None = None):
        self.ocr = ocr
        self.ocr_enabled = ocr_enabled
        self.password_provider = password_provider

    def read(self, path: Path) -> DocContent:
        path = Path(path)
        ext = path.suffix.lower()
        doc = DocContent(path=path)
        try:
            if ext == ".pdf":
                self._read_pdf(path, doc)
            elif ext in IMAGE_EXT:
                self._read_image(path, doc)
            elif ext == ".xlsx":
                self._read_xlsx(path, doc)
            elif ext == ".xls":
                self._read_xls(path, doc)
            elif ext == ".docx":
                self._read_docx(path, doc)
            elif ext == ".doc":
                doc.error_code, doc.error_detail = "E011", "Legacy .doc cannot be read reliably; convert to DOCX or PDF"
            elif ext in (".csv", ".txt"):
                self._read_text(path, doc)
            else:
                doc.error_code, doc.error_detail = "E011", f"Unsupported file type {ext}"
        except PermissionError as e:
            doc.error_code, doc.error_detail = "E010", f"Permission denied: {e.__class__.__name__}"
        except OCRUnavailable:
            doc.error_code, doc.error_detail = "E006", "Scanned document but Tesseract OCR is not installed"
        except Exception as e:  # corrupt / unexpected
            log.warning("read failed for %s: %s", path.name, e.__class__.__name__)
            doc.error_code, doc.error_detail = "E019", f"{e.__class__.__name__}: {str(e)[:120]}"
        if doc.ok and not "".join(doc.pages).strip():
            doc.error_code = doc.error_code or ("E006" if doc.used_ocr or ext in IMAGE_EXT or ext == ".pdf" else "E019")
            doc.error_detail = doc.error_detail or "No text could be extracted"
        doc.pages = [p[:MAX_CHARS] for p in doc.pages]
        return doc

    # ---- PDF --------------------------------------------------------------
    # (layout_text is a module-level helper below the class)
    def _read_pdf(self, path: Path, doc: DocContent) -> None:
        import fitz  # PyMuPDF
        pdf = fitz.open(str(path))
        try:
            if pdf.needs_pass:
                pw = self.password_provider(path) if self.password_provider else None
                if not pw or not pdf.authenticate(pw):
                    doc.needs_password = True
                    doc.error_code = "E005"
                    doc.error_detail = "Password-protected PDF" + (" (wrong password)" if pw else "")
                    return
            doc.page_count = pdf.page_count
            doc.method = "pdf-text"
            scanned_pages = 0
            for i, page in enumerate(pdf):
                txt = layout_text(page)
                if len(txt.strip()) < MIN_TEXT_PER_PAGE:
                    scanned_pages += 1
                    if self.ocr_enabled and self.ocr and self.ocr.available() and i < MAX_PAGES_OCR:
                        pix = page.get_pixmap(dpi=250)
                        txt = (txt + "\n" + self.ocr.ocr_pixmap(pix)).strip()
                        doc.ocr_confidence = min(doc.ocr_confidence, self.ocr.last_confidence)
                        doc.ocr_passes.extend(self.ocr.last_passes)
                        doc.used_ocr = True
                    elif self.ocr_enabled and i == 0 and not txt.strip():
                        raise OCRUnavailable()
                doc.pages.append(txt)
                if i < 3:  # tables only from first pages, text PDFs
                    try:
                        for t in page.find_tables().tables[:3]:
                            doc.tables.append([[("" if c is None else str(c)) for c in row] for row in t.extract()])
                    except Exception:
                        pass
            if doc.used_ocr:
                doc.method = "pdf-ocr" if scanned_pages == doc.page_count else "pdf-text+ocr"
            if doc.page_count > MAX_PAGES_OCR and scanned_pages > MAX_PAGES_OCR:
                doc.warnings.append(f"OCR limited to first {MAX_PAGES_OCR} pages")
        finally:
            pdf.close()

    def _read_image(self, path: Path, doc: DocContent) -> None:
        if not (self.ocr_enabled and self.ocr and self.ocr.available()):
            raise OCRUnavailable()
        doc.page_count = 1
        doc.used_ocr = True
        doc.method = "image-ocr"
        doc.pages.append(self.ocr.ocr_image_file(path))
        doc.ocr_confidence = self.ocr.last_confidence
        doc.ocr_passes.extend(self.ocr.last_passes)

    # ---- Office / text ------------------------------------------------------
    def _read_xlsx(self, path: Path, doc: DocContent) -> None:
        from openpyxl import load_workbook
        with open(path, "rb") as f:
            head = f.read(8)
        if head[:4] == b"\xd0\xcf\x11\xe0":
            doc.needs_password = True
            doc.error_code, doc.error_detail = "E005", "Encrypted workbook"
            return
        wb = load_workbook(path, read_only=True, data_only=True)  # data_only: never evaluates formulas/macros
        try:
            doc.method = "xlsx"
            for ws in wb.worksheets[:6]:
                rows = []
                for n, row in enumerate(ws.iter_rows(values_only=True)):
                    if n > 400:
                        break
                    cells = ["" if c is None else str(c) for c in row]
                    if any(cells):
                        rows.append(cells)
                doc.tables.append(rows)
                doc.pages.append(f"[Sheet: {ws.title}]\n" + "\n".join("\t".join(r) for r in rows))
            doc.page_count = len(doc.pages)
        finally:
            wb.close()

    def _read_xls(self, path: Path, doc: DocContent) -> None:
        import xlrd
        try:
            wb = xlrd.open_workbook(str(path), on_demand=True, formatting_info=False)
        except xlrd.XLRDError as e:
            if "encrypt" in str(e).lower() or "password" in str(e).lower():
                doc.needs_password = True
                doc.error_code, doc.error_detail = "E005", "Encrypted workbook"
                return
            doc.error_code, doc.error_detail = "E011", f"Legacy XLS could not be read: {str(e)[:100]}"
            return
        doc.method = "xls"
        for sh in wb.sheets()[:6]:
            rows = []
            for r in range(min(sh.nrows, 400)):
                cells = [str(c.value) if c.value not in (None, "") else "" for c in sh.row(r)]
                if any(cells):
                    rows.append(cells)
            doc.tables.append(rows)
            doc.pages.append(f"[Sheet: {sh.name}]\n" + "\n".join("\t".join(r) for r in rows))
        doc.page_count = len(doc.pages)
        wb.release_resources()

    def _read_docx(self, path: Path, doc: DocContent) -> None:
        import docx
        d = docx.Document(str(path))
        doc.method = "docx"
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        for t in d.tables:
            rows = [[c.text.strip() for c in r.cells] for r in t.rows]
            doc.tables.append(rows)
            parts.extend("\t".join(r) for r in rows)
        doc.pages.append("\n".join(parts))
        doc.page_count = 1

    def _read_text(self, path: Path, doc: DocContent) -> None:
        raw = path.read_bytes()[:3_000_000]
        for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeError:
                continue
        doc.method = "text"
        doc.pages.append(text)
        doc.page_count = 1
        if path.suffix.lower() == ".csv":
            try:
                doc.tables.append([r for r in csv.reader(io.StringIO(text))][:400])
            except csv.Error:
                pass


def layout_text(page) -> str:
    """Page text with words re-assembled into visual lines (left to right, top to bottom).

    Many billing programs write a label and its value as separate text objects ("Invoice No :" in one, "-00191"
    in another), so plain extraction puts them on different lines and the value is lost or confused with a nearby
    one. Grouping words by their position keeps "Invoice No : -00191" together. Wide gaps become three spaces."""
    try:
        words = page.get_text("words") or []
    except Exception:
        words = []
    if not words:
        return page.get_text("text") or ""
    words = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines: list[list] = []
    for w in words:
        yc, h = (w[1] + w[3]) / 2, max(w[3] - w[1], 1.0)
        if lines:
            ln = lines[-1]
            if abs(yc - ln[0]) <= 0.45 * max(h, ln[1]):
                ln[2].append(w)
                continue
        lines.append([yc, h, [w]])
    out = []
    for _yc, h, ws in lines:
        ws.sort(key=lambda w: w[0])
        s, last = "", None
        for w in ws:
            if last is not None:
                s += "   " if w[0] - last > max(h * 0.9, 6) else " "
            s += w[4]
            last = w[2]
        out.append(s)
    return "\n".join(out)
