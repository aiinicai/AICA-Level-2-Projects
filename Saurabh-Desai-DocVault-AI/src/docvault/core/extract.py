"""Local text extraction for PDF, DOCX, XLSX, CSV, TXT and images (via optional OCR).

All readers open files read-only. Password-protected and corrupt files are detected and
reported instead of raising.
"""
from __future__ import annotations

import csv
import io
import logging
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .pathsafe import fs_path

logging.getLogger("pypdf").setLevel(logging.ERROR)

OLE_MAGIC = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
MAX_CHARS = 200_000


@dataclass
class ExtractionResult:
    status: str  # ok | no_text | empty | password_protected | corrupt | unsupported | ocr_unavailable | skipped
    text: str = ""
    method: str = ""
    message: str = ""
    pages: int = 0

    @property
    def password_protected(self) -> bool:
        return self.status == "password_protected"


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _read_head(path: Path, n: int = 8) -> bytes:
    with open(fs_path(path), "rb") as f:
        return f.read(n)


def extract_pdf(path: Path, ocr=None) -> ExtractionResult:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    try:
        reader = PdfReader(fs_path(path), strict=False)
        note = ""
        if reader.is_encrypted:
            try:
                ok = reader.decrypt("")
            except Exception:
                ok = 0
            if not ok:
                return ExtractionResult("password_protected", method="pypdf",
                                        message="PDF requires a password to open; content not extracted.")
            note = "PDF has an owner password (restrictions) but opens without a user password."
        parts, pages = [], len(reader.pages)
        for page in reader.pages:
            parts.append(page.extract_text() or "")
            if sum(len(p) for p in parts) > MAX_CHARS:
                break
        text = "\n".join(parts).strip()
        if not text and ocr is not None and ocr.available:
            text = _ocr_pdf_images(reader, ocr)
            if text.strip():
                return ExtractionResult("ok", text[:MAX_CHARS], "pypdf+ocr", note or "Text obtained by OCR", pages)
        if not text:
            msg = "No embedded text (possibly a scanned PDF)."
            if ocr is None or not ocr.available:
                msg += " OCR is not available."
            return ExtractionResult("no_text", "", "pypdf", msg, pages)
        return ExtractionResult("ok", text[:MAX_CHARS], "pypdf", note, pages)
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError, IndexError, zipfile.BadZipFile) as exc:
        return ExtractionResult("corrupt", method="pypdf", message=f"PDF could not be parsed: {type(exc).__name__}")
    except Exception as exc:  # defensive: malformed files can raise many types
        if "password" in str(exc).lower() or "encrypt" in str(exc).lower():
            return ExtractionResult("password_protected", method="pypdf", message=str(exc)[:200])
        return ExtractionResult("corrupt", method="pypdf", message=f"PDF could not be parsed: {type(exc).__name__}: {str(exc)[:150]}")


def _ocr_pdf_images(reader, ocr, max_pages: int = 5) -> str:
    from PIL import Image
    out = []
    for page in list(reader.pages)[:max_pages]:
        try:
            for img in page.images:
                with Image.open(io.BytesIO(img.data)) as im:
                    out.append(ocr.image_to_text(im))
        except Exception:
            continue
    return "\n".join(out)


def extract_docx(path: Path) -> ExtractionResult:
    if _read_head(path) == OLE_MAGIC:
        return ExtractionResult("password_protected", method="python-docx",
                                message="Office document is encrypted (password protected) or in legacy format.")
    try:
        import docx
        d = docx.Document(fs_path(path))
        parts = [p.text for p in d.paragraphs if p.text]
        for t in d.tables:
            for row in t.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        text = "\n".join(parts).strip()
        return ExtractionResult("ok" if text else "no_text", text[:MAX_CHARS], "python-docx",
                                "" if text else "Document contains no text")
    except zipfile.BadZipFile:
        return ExtractionResult("corrupt", method="python-docx", message="DOCX file is not a valid Office Open XML package.")
    except Exception as exc:
        return ExtractionResult("corrupt", method="python-docx", message=f"DOCX could not be read: {type(exc).__name__}")


def extract_xlsx(path: Path) -> ExtractionResult:
    if _read_head(path) == OLE_MAGIC:
        return ExtractionResult("password_protected", method="openpyxl",
                                message="Workbook is encrypted (password protected) or in legacy format.")
    try:
        import openpyxl
        wb = openpyxl.load_workbook(fs_path(path), read_only=True, data_only=True)
        parts, total = [], 0
        try:
            for ws in wb.worksheets:
                parts.append(f"[Sheet] {ws.title}")
                for row in ws.iter_rows(values_only=True):
                    line = " | ".join(str(v) for v in row if v is not None)
                    if line:
                        parts.append(line)
                        total += len(line)
                    if total > MAX_CHARS:
                        break
        finally:
            wb.close()
        text = "\n".join(parts).strip()
        return ExtractionResult("ok", text[:MAX_CHARS], "openpyxl")
    except zipfile.BadZipFile:
        return ExtractionResult("corrupt", method="openpyxl", message="XLSX file is not a valid workbook package.")
    except Exception as exc:
        return ExtractionResult("corrupt", method="openpyxl", message=f"Workbook could not be read: {type(exc).__name__}")


def extract_textfile(path: Path, is_csv: bool) -> ExtractionResult:
    try:
        with open(fs_path(path), "rb") as f:
            raw = f.read(MAX_CHARS * 2)
        if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return ExtractionResult("corrupt", method="text", message="File appears to be binary, not text.")
        text = _decode(raw)
        if is_csv:
            rows = csv.reader(io.StringIO(text))
            text = "\n".join(" | ".join(r) for r in rows)
        text = text.strip()
        return ExtractionResult("ok" if text else "no_text", text[:MAX_CHARS], "csv" if is_csv else "text")
    except csv.Error as exc:
        return ExtractionResult("corrupt", method="csv", message=f"CSV could not be parsed: {exc}")


def extract_image(path: Path, ocr=None) -> ExtractionResult:
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(fs_path(path)) as im:
            im.verify()
        if ocr is None or not ocr.available:
            return ExtractionResult("ocr_unavailable", method="pillow",
                                    message="Image is valid; text not extracted because OCR is not available/enabled.")
        with Image.open(fs_path(path)) as im:
            text = ocr.image_to_text(im).strip()
        return ExtractionResult("ok" if text else "no_text", text[:MAX_CHARS], "tesseract-ocr",
                                "" if text else "OCR found no readable text")
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        return ExtractionResult("corrupt", method="pillow", message=f"Image could not be read: {type(exc).__name__}")
    except Exception as exc:
        return ExtractionResult("corrupt", method="ocr", message=f"OCR failed: {type(exc).__name__}: {str(exc)[:150]}")


def extract_text(path: Path | str, size: int | None = None, ocr=None) -> ExtractionResult:
    path = Path(path)
    ext = path.suffix.lower()
    try:
        if size is None:
            size = path.stat().st_size
        if size == 0:
            return ExtractionResult("empty", message="File is empty (0 bytes).")
        if ext == ".pdf":
            return extract_pdf(path, ocr)
        if ext == ".docx":
            return extract_docx(path)
        if ext == ".xlsx":
            return extract_xlsx(path)
        if ext in (".csv", ".txt"):
            return extract_textfile(path, ext == ".csv")
        if ext in IMAGE_EXT:
            return extract_image(path, ocr)
        return ExtractionResult("unsupported", message=f"Content extraction not supported for '{ext or 'no extension'}'.")
    except PermissionError:
        return ExtractionResult("unreadable", message="Permission denied or file is locked by another process.")
    except FileNotFoundError:
        return ExtractionResult("unreadable", message="File disappeared before it could be read.")
    except OSError as exc:
        return ExtractionResult("unreadable", message=f"File could not be read: {exc}")
