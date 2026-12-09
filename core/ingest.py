"""PDF ingest: open (with optional password), hash, page count, text/scan classification.

Never raises on bad input: callers get an :class:`IngestError` with a code and a plain
message that is safe to show to the user (it never contains document content).
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from typing import Optional

import pdfplumber
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from .dates import parse_pdf_metadata_date
from .models import PageInfo, Word


class IngestError(Exception):
    """code: EMPTY | NOT_PDF | CORRUPT | PASSWORD_REQUIRED | WRONG_PASSWORD | NO_PAGES | UNREADABLE"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PdfHandle:
    path: str
    sha256: str
    page_count: int
    pdfium_doc: pdfium.PdfDocument
    plumber: pdfplumber.PDF
    metadata_date: Optional[str] = None
    password_used: bool = False
    _closed: bool = field(default=False, repr=False)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for obj in (self.plumber, self.pdfium_doc):
            try:
                obj.close()
            except Exception:  # pragma: no cover - best effort
                pass


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def open_pdf(path: str, password: Optional[str] = None) -> PdfHandle:
    """Open *path*. The password is used only for this call and is never stored."""
    try:
        size = os.path.getsize(path)
    except OSError:
        raise IngestError("UNREADABLE", "The file could not be read (missing or access denied).")
    if size == 0:
        raise IngestError("EMPTY", "The file is empty (0 bytes).")
    try:
        with open(path, "rb") as f:
            head = f.read(1024)
    except OSError:
        raise IngestError("UNREADABLE", "The file could not be read (missing or access denied).")
    if b"%PDF" not in head:
        raise IngestError("NOT_PDF", "This does not look like a PDF file.")
    try:
        digest = file_sha256(path)
    except OSError:
        raise IngestError("UNREADABLE", "The file could not be read (missing or access denied).")

    try:
        doc = pdfium.PdfDocument(path, password=password)
    except pdfium.PdfiumError as e:
        if getattr(e, "err_code", None) == pdfium_c.FPDF_ERR_PASSWORD:
            if password:
                raise IngestError("WRONG_PASSWORD", "The password was not accepted for this PDF.")
            raise IngestError("PASSWORD_REQUIRED", "This PDF is password protected.")
        raise IngestError("CORRUPT", "The PDF is damaged or not a valid PDF file.")
    except Exception:
        raise IngestError("CORRUPT", "The PDF is damaged or not a valid PDF file.")

    try:
        n = len(doc)
    except Exception:
        doc.close()
        raise IngestError("CORRUPT", "The PDF is damaged or not a valid PDF file.")
    if n == 0:
        doc.close()
        raise IngestError("NO_PAGES", "The PDF has no pages.")

    try:
        plumber = pdfplumber.open(path, password=password or "")
    except Exception:
        # pdfminer cannot read it although pdfium can: keep going with OCR-only handling
        plumber = None  # type: ignore[assignment]

    meta_date = None
    try:
        md = doc.get_metadata_dict()
        meta_date = parse_pdf_metadata_date(md.get("CreationDate") or md.get("ModDate"))
    except Exception:
        pass
    return PdfHandle(path, digest, n, doc, plumber, meta_date, bool(password))  # type: ignore[arg-type]


def extract_text_words(h: PdfHandle, page_index: int) -> tuple[PageInfo, list[Word]]:
    """Words with coordinates (points, top-left origin) from the PDF text layer."""
    page = h.pdfium_doc[page_index]
    w, hgt = page.get_size()
    info = PageInfo(index=page_index, width=float(w), height=float(hgt), kind="text")
    words: list[Word] = []
    if h.plumber is not None:
        try:
            pp = h.plumber.pages[page_index]
            info.width, info.height = float(pp.width), float(pp.height)
            for wd in pp.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False, use_text_flow=False):
                t = wd["text"].strip()
                if t:
                    words.append(Word(t, float(wd["x0"]), float(wd["x1"]), float(wd["top"]), float(wd["bottom"]), 1.0, page_index))
        except Exception:
            words = []
    info.char_count = sum(len(x.text) for x in words)
    return info, words


def looks_like_garbled_text(words: list[Word]) -> bool:
    """A text layer made of (cid:NN) placeholders is useless: treat the page as a scan."""
    if not words:
        return False
    bad = sum(1 for w in words if "(cid:" in w.text or "�" in w.text)
    return bad / len(words) > 0.2


def render_page(h: PdfHandle, page_index: int, dpi: int = 300):
    """Render a page to a PIL image (RGB)."""
    page = h.pdfium_doc[page_index]
    bitmap = page.render(scale=dpi / 72.0)
    return bitmap.to_pil().convert("RGB")
