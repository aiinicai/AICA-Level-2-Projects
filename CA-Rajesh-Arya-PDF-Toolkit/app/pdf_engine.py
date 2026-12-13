"""
pdf_engine.py - the processing core of PDF Toolkit.

Every function here is independent of the user interface, so the same code is
used by the desktop app (pdf_toolkit_app.py), the command line (pdf_cli.py)
and any script of your own.

Features
    merge_pdfs        merge PDFs (and JPG/PNG/TIFF scans) into one PDF
    build_pages       page editor: rotate / delete / reorder / insert pages
    protect_pdf, unlock_pdf, inspect_pdf, sanitize_pdf   security tools
    stamp_pdf         page numbers, header/footer, watermark, Bates, images
    split_pdf         split by every page, page ranges, every N pages,
                      selected pages, or maximum file size (portal limits)
    redact_pdf        TRUE redaction: the text, image pixels and drawings
                      under each box are deleted from the file, then the
                      document is scrubbed and rewritten, and re-checked
    compress_pdf      reduce file size (image down-sampling + clean-up)
    pdf_to_excel      extract tables to an .xlsx workbook

Built on PyMuPDF (https://pymupdf.readthedocs.io) and openpyxl.
"""
from __future__ import annotations

import contextlib
import functools
import io
import math
import os
import re
import shutil
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import pymupdf
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

__version__ = "1.0.0"

# Character boxes the height of the font size (instead of the full
# ascender-to-descender height). Redaction boxes then cover exactly the
# matched line and never clip letters on the line above or below.
pymupdf.TOOLS.set_small_glyph_heights(True)

ProgressFn = Optional[Callable[[float, str], None]]

# Text extraction flags for redaction. Ligatures are expanded ("ﬁ" -> "fi"),
# so a search for "Confirmation" also finds text typeset with an fi-ligature.
CHAR_FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP
SEARCH_FLAGS = CHAR_FLAGS | pymupdf.TEXT_DEHYPHENATE

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif"}
PDF_EXTS = {".pdf"}


# --------------------------------------------------------------------------
# Errors and small helpers
# --------------------------------------------------------------------------
class PDFToolError(Exception):
    """An error with a message that can be shown to the user as-is."""


class PasswordRequired(PDFToolError):
    def __init__(self, path: str):
        super().__init__(f"'{Path(path).name}' is password-protected.")
        self.path = str(path)


def _report(progress: ProgressFn, fraction: float, message: str = "") -> None:
    if progress:
        progress(max(0.0, min(1.0, fraction)), message)


def human_size(num_bytes: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if num_bytes < 1024 or unit == "GB":
            return f"{num_bytes:,.0f} {unit}" if unit == "bytes" else f"{num_bytes:,.2f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.2f} GB"


def unique_path(path: str | Path) -> str:
    """Return `path`, or `name (2).ext`, `name (3).ext` ... if it already exists."""
    p = Path(path)
    if not p.exists():
        return str(p)
    k = 2
    while True:
        candidate = p.with_name(f"{p.stem} ({k}){p.suffix}")
        if not candidate.exists():
            return str(candidate)
        k += 1


def _same_file(a: str | Path, b: str | Path) -> bool:
    try:
        return os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b)
    except OSError:
        return False


def _guard_output(output: str | Path, inputs: Sequence[str | Path]) -> None:
    for src in inputs:
        if Path(output).resolve() == Path(src).resolve() or _same_file(output, src):
            raise PDFToolError(
                "The output file cannot be the same as an input file. "
                "Please choose a different name - originals are never overwritten."
            )


def open_pdf(path: str | Path, password: Optional[str] = None) -> pymupdf.Document:
    """Open a PDF, unlocking it with `password` if it is encrypted."""
    path = str(path)
    if not os.path.exists(path):
        raise PDFToolError(f"File not found: {path}")
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # corrupt / unreadable
        raise PDFToolError(f"Could not open '{Path(path).name}': {exc}") from exc
    if not doc.is_pdf:
        doc.close()
        raise PDFToolError(f"'{Path(path).name}' is not a PDF file.")
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise PasswordRequired(path)
    return doc


def needs_password(path: str | Path) -> bool:
    if Path(path).suffix.lower() not in PDF_EXTS:
        return False
    try:
        with pymupdf.open(str(path)) as doc:
            return bool(doc.needs_pass)
    except Exception:
        return False


def check_password(path: str | Path, password: str) -> bool:
    try:
        with pymupdf.open(str(path)) as doc:
            return bool(doc.authenticate(password))
    except Exception:
        return False


def page_count(path: str | Path, password: Optional[str] = None) -> int:
    if Path(path).suffix.lower() in IMAGE_EXTS:
        with pymupdf.open(str(path)) as img:
            return img.page_count
    doc = open_pdf(path, password)
    try:
        return doc.page_count
    finally:
        doc.close()


def _save(doc: pymupdf.Document, output: str | Path, **options) -> None:
    """Write a complete new file (never an incremental update)."""
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    opts = dict(garbage=3, deflate=True)
    opts.update(options)
    doc.save(str(output), **opts)


# --------------------------------------------------------------------------
# Page-range parsing:  "1-3, 5, 8-end"
# --------------------------------------------------------------------------
def parse_page_spec(spec: str, n_pages: int) -> List[List[int]]:
    """
    Parse a page specification into groups of 0-based page numbers.

    "1-3, 5, 8-end"  ->  [[0, 1, 2], [4], [7, ..., n-1]]
    Accepts "end"/"last", open ranges ("8-"), and reversed ranges ("5-3").
    """
    if spec is None:
        raise PDFToolError("No pages specified.")
    spec = spec.replace("–", "-").replace("—", "-")

    def to_num(tok: str) -> int:
        tok = tok.strip().lower()
        if tok in ("end", "last", "n"):
            return n_pages
        if not tok.isdigit():
            raise PDFToolError(f"'{tok}' is not a page number. Use e.g. 1-3, 5, 8-end")
        value = int(tok)
        if value < 1 or value > n_pages:
            raise PDFToolError(f"Page {value} is out of range - the document has {n_pages} page{'s' if n_pages != 1 else ''}.")
        return value

    groups: List[List[int]] = []
    for part in re.split(r"[,;]", spec):
        part = part.strip().replace(" ", "")
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start, stop = to_num(a or "1"), to_num(b or "end")
            pages = range(start, stop + 1) if start <= stop else range(start, stop - 1, -1)
        else:
            pages = [to_num(part)]
        groups.append([p - 1 for p in pages])
    if not groups:
        raise PDFToolError("No pages specified. Use e.g. 1-3, 5, 8-end")
    return groups


def _copy_pages(src: pymupdf.Document, pages: Sequence[int]) -> pymupdf.Document:
    """New document holding `pages` of `src` (consecutive runs copied together)."""
    out = pymupdf.open()
    i = 0
    while i < len(pages):
        j = i
        while j + 1 < len(pages) and pages[j + 1] == pages[j] + 1:
            j += 1
        out.insert_pdf(src, from_page=pages[i], to_page=pages[j])
        i = j + 1
    return out


# --------------------------------------------------------------------------
# 1. MERGE
# --------------------------------------------------------------------------
def _append_image(out: pymupdf.Document, path: str) -> int:
    """Append an image file (each frame of a multi-page TIFF) as A4 pages."""
    added = 0
    with pymupdf.open(path) as img:
        for i in range(img.page_count):
            pdf_bytes = img.convert_to_pdf(from_page=i, to_page=i)
            with pymupdf.open("pdf", pdf_bytes) as one:
                src_rect = one[0].rect
                a4 = pymupdf.paper_rect("a4")
                if src_rect.width > src_rect.height:  # landscape image -> landscape page
                    a4 = pymupdf.Rect(0, 0, a4.height, a4.width)
                page = out.new_page(width=a4.width, height=a4.height)
                margin = 18  # 1/4 inch
                target = pymupdf.Rect(margin, margin, a4.width - margin, a4.height - margin)
                page.show_pdf_page(target, one, 0, keep_proportion=True)
                added += 1
    return added


def merge_pdfs(
    inputs: Sequence[str],
    output: str,
    passwords: Optional[Dict[str, str]] = None,
    bookmarks: bool = True,
    progress: ProgressFn = None,
) -> dict:
    """Merge PDFs and images, in the order given, into `output`."""
    if len(inputs) < 1:
        raise PDFToolError("Add at least one file to merge.")
    _guard_output(output, inputs)
    passwords = passwords or {}
    out = pymupdf.open()
    toc: list = []
    for i, path in enumerate(inputs):
        name = Path(path).name
        _report(progress, i / len(inputs), f"Adding {name}")
        start = out.page_count
        src_toc: list = []
        if Path(path).suffix.lower() in IMAGE_EXTS:
            _append_image(out, str(path))
        else:
            src = open_pdf(path, passwords.get(str(path)))
            try:
                src_toc = src.get_toc(simple=True)
                out.insert_pdf(src)
            finally:
                src.close()
        if bookmarks and out.page_count > start:
            toc.append([1, Path(path).stem, start + 1])
            toc.extend([lvl + 1, title, pg + start] for lvl, title, pg in src_toc if pg >= 1)

    if bookmarks and toc:
        try:
            out.set_toc(toc)
        except Exception:  # an input had a malformed outline - keep file-level bookmarks
            out.set_toc([e for e in toc if e[0] == 1])

    _report(progress, 0.95, "Saving")
    _save(out, output)
    pages = out.page_count
    out.close()
    _report(progress, 1.0, "Done")
    return {"output": str(output), "pages": pages, "files": len(inputs)}


# --------------------------------------------------------------------------
# 2. SPLIT
# --------------------------------------------------------------------------
SPLIT_MODES = {
    "each": "Every page as a separate PDF",
    "ranges": "By page ranges (one PDF per range)",
    "every_n": "Every N pages",
    "extract": "Extract selected pages into one PDF",
    "size": "By maximum file size (MB)",
    "bookmarks": "One PDF per top-level bookmark",
}


def safe_filename(name: str, limit: int = 80) -> str:
    """A name that is safe on macOS / Windows: no slashes, colons, quotes etc."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .-")
    return (name[:limit].rstrip(" .-") or "Untitled")


def _label(pages: Sequence[int]) -> str:
    first, last = pages[0] + 1, pages[-1] + 1
    return f"p{first}" if first == last else f"p{first}-{last}"


def _bytes_of(src: pymupdf.Document, first: int, last: int) -> int:
    tmp = pymupdf.open()
    tmp.insert_pdf(src, from_page=first, to_page=last)
    size = len(tmp.tobytes(garbage=3, deflate=True))
    tmp.close()
    return size


def split_pdf(
    input_path: str,
    out_dir: str,
    mode: str = "each",
    value=None,
    password: Optional[str] = None,
    progress: ProgressFn = None,
) -> dict:
    """
    Split a PDF into `out_dir`.

    mode = "each"     every page separately
           "ranges"   value like "1-3, 4-10, 11-end"  (one file per range)
           "every_n"  value = N pages per file
           "extract"  value like "1, 3, 5-7"           (one file)
           "size"     value = maximum MB per file (e.g. 4.5)
    """
    if mode not in SPLIT_MODES:
        raise PDFToolError(f"Unknown split mode '{mode}'.")
    doc = open_pdf(input_path, password)
    try:
        n = doc.page_count
        stem = Path(input_path).stem
        width = len(str(n))

        if mode == "size":
            return _split_by_size(doc, stem, out_dir, value, progress)

        if mode == "each":
            groups = [[i] for i in range(n)]
            names = [f"{stem}_page{i + 1:0{width}d}.pdf" for i in range(n)]
        elif mode == "ranges":
            groups = parse_page_spec(str(value or ""), n)
            names = [f"{stem}_{_label(g)}.pdf" for g in groups]
        elif mode == "every_n":
            try:
                k = int(value)
                assert k >= 1
            except Exception:
                raise PDFToolError("Enter a whole number of pages (1 or more).")
            groups = [list(range(i, min(i + k, n))) for i in range(0, n, k)]
            names = [f"{stem}_part{j + 1:02d}_{_label(g)}.pdf" for j, g in enumerate(groups)]
        elif mode == "bookmarks":
            marks = {}
            for level, title, page in doc.get_toc(simple=True):
                if level == 1 and 1 <= page <= n and (page - 1) not in marks:
                    marks[page - 1] = title
            if not marks:
                raise PDFToolError("This PDF has no bookmarks to split by.")
            starts = sorted(marks)
            if starts[0] > 0:
                marks[0] = "Front pages"
                starts.insert(0, 0)
            groups = [list(range(a, b)) for a, b in zip(starts, starts[1:] + [n])]
            names = [f"{k + 1:02d} {safe_filename(marks[a])}.pdf" for k, a in enumerate(starts)]
        else:  # extract
            pages = [p for g in parse_page_spec(str(value or ""), n) for p in g]
            groups = [pages]
            names = [f"{stem}_selected_pages.pdf"]

        os.makedirs(out_dir, exist_ok=True)    # only after the request is known to be valid
        outputs = []
        for j, (group, name) in enumerate(zip(groups, names)):
            _report(progress, j / len(groups), f"Writing {name}")
            part = _copy_pages(doc, group)
            target = unique_path(Path(out_dir) / name)
            _save(part, target)
            part.close()
            outputs.append(target)
        _report(progress, 1.0, "Done")
        return {"outputs": outputs, "folder": str(out_dir), "warnings": []}
    finally:
        doc.close()


def _split_by_size(doc, stem, out_dir, max_mb, progress) -> dict:
    try:
        max_mb = float(max_mb)
        assert max_mb > 0
    except Exception:
        raise PDFToolError("Enter the maximum size in MB, e.g. 4.5")
    # Decimal megabytes with a 2% margin, so files stay under the limit
    # whichever way a portal measures "MB".
    limit = int(max_mb * 1_000_000 * 0.98)
    os.makedirs(out_dir, exist_ok=True)
    n = doc.page_count
    outputs, warnings = [], []
    start, part_no = 0, 1
    while start < n:
        _report(progress, start / n, f"Sizing part {part_no} (from page {start + 1})")
        if _bytes_of(doc, start, start) > limit:
            end = start
            warnings.append(
                f"Page {start + 1} alone is larger than {max_mb} MB - saved on its own. "
                "Compress the PDF first to bring it under the limit."
            )
        else:
            # Exponential probe, then binary search for the last page that fits.
            lo, hi, step = start, None, 1
            while True:
                cand = min(lo + step, n - 1)
                if cand == lo:
                    break
                if _bytes_of(doc, start, cand) <= limit:
                    lo, step = cand, step * 2
                    if lo == n - 1:
                        break
                else:
                    hi = cand
                    break
            if hi is not None:
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if _bytes_of(doc, start, mid) <= limit:
                        lo = mid
                    else:
                        hi = mid
            end = lo
        part = _copy_pages(doc, list(range(start, end + 1)))
        target = unique_path(Path(out_dir) / f"{stem}_part{part_no:02d}_{_label([start, end])}.pdf")
        _save(part, target)
        part.close()
        outputs.append(target)
        start, part_no = end + 1, part_no + 1
    _report(progress, 1.0, "Done")
    return {"outputs": outputs, "folder": str(out_dir), "warnings": warnings}


# --------------------------------------------------------------------------
# OCR support (optional - needs Tesseract language data, e.g. `brew install tesseract`)
# --------------------------------------------------------------------------
def find_tessdata() -> Optional[str]:
    """Locate Tesseract's 'tessdata' folder, or return None if OCR is unavailable."""
    def ok(folder: Optional[str]) -> bool:
        return bool(folder) and os.path.isdir(folder) and any(
            f.endswith(".traineddata") for f in os.listdir(folder)
        )

    env = os.environ.get("TESSDATA_PREFIX")
    if ok(env):
        return env
    for folder in (
        "/opt/homebrew/share/tessdata",            # Homebrew, Apple Silicon
        "/usr/local/share/tessdata",               # Homebrew, Intel Mac
        "/opt/local/share/tessdata",               # MacPorts
        "/usr/share/tesseract-ocr/5/tessdata",     # Linux
        "/usr/share/tesseract-ocr/4.00/tessdata",
        "/usr/share/tessdata",
    ):
        if ok(folder):
            return folder
    try:
        folder = pymupdf.get_tessdata()
        if ok(folder):
            return folder
    except Exception:
        pass
    return None


def ocr_available() -> bool:
    return find_tessdata() is not None


def _page_is_scanned(page: pymupdf.Page) -> bool:
    """True if the page is an image with no text layer at all."""
    return not page.get_text("text").strip() and bool(page.get_images())


# --------------------------------------------------------------------------
# 3. REDACT  (true redaction - content is deleted, not covered)
# --------------------------------------------------------------------------
# name -> (regular expression, description)
PRESET_PATTERNS: Dict[str, tuple] = {
    "PAN": (r"(?<![A-Z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Z0-9])", "e.g. ABCDE1234F"),
    "Aadhaar": (r"(?<!\d)[2-9]\d{3}[ \-]?\d{4}[ \-]?\d{4}(?!\d)", "12 digits, e.g. 2345 6789 0123"),
    "GSTIN": (r"(?<![A-Z0-9])\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z](?![A-Z0-9])", "e.g. 27ABCDE1234F1Z5"),
    "TAN": (r"(?<![A-Z0-9])[A-Z]{4}\d{5}[A-Z](?![A-Z0-9])", "e.g. MUMA12345B"),
    "CIN": (r"(?<![A-Z0-9])[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}(?![A-Z0-9])", "company CIN"),
    "IFSC": (r"(?<![A-Z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Z0-9])", "e.g. SBIN0001234"),
    "Mobile (India)": (r"(?:\+91[ \-]?)?(?<!\d)[6-9]\d{4}[ \-]?\d{5}(?!\d)", "10 digits, +91 optional"),
    "Email": (r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", "any e-mail address"),
    "Bank / card number": (r"(?<!\d)(?:\d[ \-]?){8,17}\d(?!\d)", "9-18 digits (broad - also hits other long numbers)"),
}


@dataclass
class RedactionSpec:
    """What to redact.

    terms     exact words/phrases (case-insensitive), one per item
    patterns  regular expressions (see PRESET_PATTERNS)
    areas     {page_index: [(x0, y0, x1, y1), ...]} boxes in page coordinates
              *as displayed* (points, origin top-left, page rotation applied)
    use_ocr   also read text inside images (scans) with Tesseract
    everywhere  text found inside your boxes is also removed wherever else it
              appears (page headers, other pages, bookmarks)
    """
    terms: List[str] = field(default_factory=list)
    patterns: List[str] = field(default_factory=list)
    areas: Dict[int, List[tuple]] = field(default_factory=dict)
    use_ocr: bool = False
    ocr_language: str = "eng"
    everywhere: bool = True

    def has_search(self) -> bool:
        return any(t.strip() for t in self.terms) or any(p.strip() for p in self.patterns)

    def is_empty(self) -> bool:
        return not self.has_search() and not any(self.areas.values())


def compile_patterns(patterns: Sequence[str]) -> List[re.Pattern]:
    compiled = []
    for pat in patterns:
        if not pat.strip():
            continue
        try:
            compiled.append(re.compile(pat))
        except re.error as exc:
            raise PDFToolError(f"Invalid pattern {pat!r}: {exc}") from exc
    return compiled


def ocr_textpage(page: pymupdf.Page, tessdata: str, language: str = "eng", dpi: int = 300):
    """Text layer for a page that includes OCR of its images (existing text kept)."""
    return page.get_textpage_ocr(flags=CHAR_FLAGS, language=language, dpi=dpi, full=False, tessdata=tessdata)


def _page_chars(page: pymupdf.Page, textpage=None) -> list:
    """Every character on the page as (char, Rect, line_id, horizontal)."""
    chars, line_id = [], 0
    raw = page.get_text("rawdict", flags=CHAR_FLAGS, textpage=textpage)
    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            line_id += 1
            cos, sin = line.get("dir", (1, 0))
            horizontal = abs(sin) < 0.05
            for span in line.get("spans", []):
                for c in span.get("chars", []):
                    r = pymupdf.Rect(c["bbox"])
                    if not r.is_empty:
                        chars.append((c["c"], r, line_id, horizontal))
    return chars


def _centre(r: pymupdf.Rect) -> pymupdf.Point:
    return pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)


def _rects_for(chars: list, indices: Sequence[int]) -> List[pymupdf.Rect]:
    """One rectangle per text line for the given character indices."""
    by_line: Dict[int, pymupdf.Rect] = {}
    for i in indices:
        _, r, line_id, _ = chars[i]
        by_line[line_id] = pymupdf.Rect(r) if line_id not in by_line else by_line[line_id] | r
    return list(by_line.values())


def _find_terms(chars: list, terms: Sequence[str]) -> List[pymupdf.Rect]:
    """
    Case-insensitive search for whole phrases across line breaks, extra
    spaces and words hyphenated at the end of a line ("Ku-" / "mar").
    """
    out: List[str] = []
    owners: List[List[int]] = []          # character indices behind each output letter
    prev_line = None
    for i, (c, _, line_id, _) in enumerate(chars):
        if prev_line is not None and line_id != prev_line:
            if len(out) >= 2 and out[-1] == "-" and out[-2].isalnum() and c.isalnum():
                out.pop()
                owners[-1] += owners.pop()      # the hyphen goes with the word
            elif out and out[-1] != " ":
                out.append(" ")
                owners.append([])
        prev_line = line_id
        if not c.strip():
            if out and out[-1] == " ":
                owners[-1].append(i)
                continue
            c = " "
        out.append(c.lower())
        owners.append([i])
    text = "".join(out)
    rects: List[pymupdf.Rect] = []
    for term in terms:
        needle = " ".join(term.split()).lower()
        if not needle:
            continue
        start = text.find(needle)
        while start != -1:
            idx = [i for pos in range(start, start + len(needle)) for i in owners[pos]]
            idx = [i for i in idx if chars[i][0].strip()]
            rects.extend(_rects_for(chars, idx))
            start = text.find(needle, start + 1)
    return rects


def _dedupe(rects: List[pymupdf.Rect]) -> List[pymupdf.Rect]:
    kept: List[pymupdf.Rect] = []
    for r in rects:
        if not any(abs(r.x0 - k.x0) < 1 and abs(r.y0 - k.y0) < 1 and abs(r.x1 - k.x1) < 1
                   and abs(r.y1 - k.y1) < 1 for k in kept):
            kept.append(r)
    return kept


def find_hits(page: pymupdf.Page, terms: Sequence[str], compiled: Sequence[re.Pattern],
              textpage=None, chars: Optional[list] = None) -> List[pymupdf.Rect]:
    """Rectangles (unrotated page coordinates) of every match on `page`."""
    chars = _page_chars(page, textpage) if chars is None else chars
    rects: List[pymupdf.Rect] = []
    terms = [t.strip() for t in terms if t.strip()]
    if terms:
        rects.extend(_find_terms(chars, terms))
        for term in terms:   # MuPDF's own search as a second opinion
            rects.extend(page.search_for(term, flags=SEARCH_FLAGS, textpage=textpage))
    if compiled:
        lines: Dict[int, list] = {}
        for n, ch in enumerate(chars):
            lines.setdefault(ch[2], []).append(n)
        for members in lines.values():
            text = "".join(chars[n][0] for n in members)
            for rx in compiled:
                for m in rx.finditer(text):
                    idx = [members[k] for k in range(m.start(), m.end()) if chars[members[k]][0].strip()]
                    rects.extend(_rects_for(chars, idx))
    return _dedupe(rects)


def preview_hits(page: pymupdf.Page, spec: RedactionSpec, compiled=None, tessdata=None) -> List[pymupdf.Rect]:
    """Matches on `page` in *displayed* coordinates - for drawing a preview."""
    if not spec.has_search():
        return []
    compiled = compile_patterns(spec.patterns) if compiled is None else compiled
    tp = None
    if spec.use_ocr and tessdata and page.get_images():
        tp = ocr_textpage(page, tessdata, spec.ocr_language)
    hits = find_hits(page, spec.terms, compiled, tp)
    if tp is not None:
        hits = _snap_to_words(page, hits, tp)
    return [r * page.rotation_matrix for r in hits]


def _core_bands(chars: list, areas: List[pymupdf.Rect]) -> List[pymupdf.Rect]:
    """
    Thin rectangles through the middle of every character whose centre lies
    inside `areas`. Consecutive characters on a line share one band.

    Why: PDF viewers' glyph boxes are often taller than the visible letters.
    Removing text with the full box could also delete letters on the lines
    just above or below. A band through the middle of the selected letters
    removes exactly those letters and nothing else.
    """
    bands: List[pymupdf.Rect] = []
    run: list = []

    def core(r: pymupdf.Rect) -> pymupdf.Rect:
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        hw, hh = max(r.width * 0.25, 0.1), max(r.height * 0.2, 0.1)
        return pymupdf.Rect(cx - hw, cy - hh, cx + hw, cy + hh)

    def flush():
        if not run:
            return
        if run[0][3]:  # horizontal text: one band for the whole run
            first, last = core(run[0][1]), core(run[-1][1])
            ys = sorted((c[1].y0 + c[1].y1) / 2 for c in run)
            hs = sorted(c[1].height for c in run)
            yc, hh = ys[len(ys) // 2], max(hs[len(hs) // 2] * 0.2, 0.1)
            bands.append(pymupdf.Rect(first.x0, yc - hh, last.x1, yc + hh))
        else:          # rotated / vertical text: one small box per character
            bands.extend(core(c[1]) for c in run)
        run.clear()

    current_line = None
    for ch in chars:
        if ch[2] != current_line:
            flush()
            current_line = ch[2]
        if not ch[0].strip():
            continue                      # spaces never break a run
        if any(_centre(ch[1]) in a for a in areas):
            run.append(ch)
        else:
            flush()
    flush()
    return bands


def _snap_to_words(page: pymupdf.Page, hits: List[pymupdf.Rect], textpage) -> List[pymupdf.Rect]:
    """OCR letter positions are estimates - widen each hit to the whole OCR words it overlaps."""
    words = [pymupdf.Rect(w[:4]) for w in page.get_text("words", textpage=textpage)]
    snapped = []
    for hit in hits:
        r = pymupdf.Rect(hit)
        for w in words:
            overlap = pymupdf.Rect(hit) & w
            if not overlap.is_empty and overlap.get_area() > 0.15 * w.get_area():
                r |= w
        snapped.append(r)
    return snapped


def _visible(chars: list) -> List[str]:
    return [c[0] for c in chars if c[0].strip()]


def _unique(items: Sequence[str]) -> List[str]:
    seen, out = set(), []
    for item in items:
        key = " ".join(item.split()).lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _text_in_areas(chars: list, areas: List[pymupdf.Rect]) -> List[str]:
    """The text inside `areas`, one string per line."""
    found: List[str] = []
    run: List[str] = []
    current_line = None

    def flush():
        text = " ".join("".join(run).split())
        if text:
            found.append(text)
        run.clear()

    for c, r, line_id, _ in chars:
        if line_id != current_line:
            flush()
            current_line = line_id
        if not c.strip():
            if run:
                run.append(" ")
            continue
        if any(_centre(r) in a for a in areas):
            run.append(c)
        else:
            flush()
    flush()
    return found


def _distinctive(text: str) -> bool:
    """Only boxed text with at least 4 letters/digits is searched for elsewhere."""
    return len(re.sub(r"[\W_]", "", text)) >= 4


def boxed_texts(doc: pymupdf.Document, areas: Dict[int, List[tuple]], use_ocr: bool = False,
                tessdata: Optional[str] = None, language: str = "eng") -> List[str]:
    """Distinctive text inside the boxes drawn on each page (boxes in displayed coordinates)."""
    texts: List[str] = []
    for pno, boxes in areas.items():
        if not boxes or not 0 <= pno < doc.page_count:
            continue
        page = doc[pno]
        rects = [(pymupdf.Rect(b) * page.derotation_matrix).normalize() for b in boxes]
        tp = ocr_textpage(page, tessdata, language) if (use_ocr and tessdata and page.get_images()) else None
        texts += _text_in_areas(_page_chars(page, tp), rects)
    return _unique([t for t in texts if _distinctive(t)])


def _term_regex(term: str) -> re.Pattern:
    """Case-insensitive regex for a phrase; numbers also match with commas/spaces (12345 ~ 12,345)."""
    words = term.split()
    digits = re.sub(r"[,\s]", "", term)
    if digits.isdigit() and len(digits) >= 3:
        return re.compile(r"(?<!\d)" + r"[,\s]?".join(digits) + r"(?!\d)")
    return re.compile(r"\s+".join(re.escape(w) for w in words), re.I)


def _scrub_string(text: str, terms: Sequence[str], compiled: Sequence[re.Pattern], mark: str = "[redacted]") -> str:
    for t in terms:
        if t.strip():
            text = _term_regex(t).sub(mark, text)
    for rx in compiled:
        text = rx.sub(mark, text)
    return text


# ---- bookmarks, tags and other places outside the page content ----------
def _strip_navigation(doc: pymupdf.Document) -> int:
    """
    Delete bookmarks (outline), page labels and the accessibility tag tree.
    Reports often copy names and account numbers into these, where they
    survive even after the page itself has been redacted.
    Returns the number of bookmarks removed.
    """
    count = len(doc.get_toc(simple=True))
    doc.set_toc([])
    cat = doc.pdf_catalog()
    for key in ("Outlines", "StructTreeRoot", "MarkInfo", "PageLabels"):
        if doc.xref_get_key(cat, key)[0] != "null":
            doc.xref_set_key(cat, key, "null")
    for page in doc:
        if doc.xref_get_key(page.xref, "StructParents")[0] != "null":
            doc.xref_set_key(page.xref, "StructParents", "null")
    return count


def _clean_toc(doc: pymupdf.Document, terms: Sequence[str], compiled: Sequence[re.Pattern]) -> int:
    """Keep bookmarks but blank out redacted text in their titles. Returns titles changed."""
    toc = doc.get_toc(simple=True)
    new, changed = [], 0
    for level, title, page in toc:
        cleaned = _scrub_string(title, terms, compiled)
        changed += cleaned != title
        new.append([level, cleaned, page])
    if changed:
        try:
            doc.set_toc(new)
        except Exception:
            doc.set_toc([])
    return changed


_MARKED_TEXT_RE = re.compile(
    rb"/(ActualText|Alt)\s*(\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>)", re.S)


def _content_xrefs(doc: pymupdf.Document) -> set:
    xrefs = set()
    for page in doc:
        xrefs.update(page.get_contents())
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_is_stream(x) and doc.xref_get_key(x, "Subtype")[1] == "/Form":
                xrefs.add(x)
        except Exception:
            pass
    return xrefs


def _strip_marked_text(doc: pymupdf.Document) -> int:
    """Blank '/ActualText' and '/Alt' replacement text inside page content streams."""
    removed = 0
    for x in _content_xrefs(doc):
        try:
            data = doc.xref_stream(x)
        except Exception:
            continue
        if not data or (b"/ActualText" not in data and b"/Alt" not in data):
            continue
        new, k = _MARKED_TEXT_RE.subn(lambda m: b"/" + m.group(1) + b" ()", data)
        if k:
            doc.update_stream(x, new)
            removed += k
    return removed


# ---- reading every string stored anywhere in the file ---------------------
_LITERAL_RE = re.compile(r"\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)", re.S)
_HEX_RE = re.compile(r"<([0-9A-Fa-f\s]+)>")
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "(": "(", ")": ")", "\\": "\\"}


def _decode_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "ignore")
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", "ignore")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "ignore")
    return raw.decode("latin-1")


def _decode_literal(body: str) -> str:
    out, i = bytearray(), 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in _ESCAPES:
                out += _ESCAPES[nxt].encode("latin-1")
                i += 2
            elif nxt in "01234567":
                m = re.match(r"[0-7]{1,3}", body[i + 1:i + 4])
                out.append(int(m.group(), 8) & 0xFF)
                i += 1 + len(m.group())
            else:
                i += 2  # line continuation or unknown escape
        else:
            out += ch.encode("latin-1", "ignore")
            i += 1
    return _decode_bytes(bytes(out))


def _strings_in(src: str) -> List[str]:
    found = [_decode_literal(m.group()[1:-1]) for m in _LITERAL_RE.finditer(src)]
    for m in _HEX_RE.finditer(src):
        hx = re.sub(r"\s", "", m.group(1))
        if len(hx) % 2:
            hx += "0"
        try:
            found.append(_decode_bytes(bytes.fromhex(hx)))
        except ValueError:
            pass
    return found


def _object_kind(src: str) -> str:
    if "/Title" in src and ("/Parent" in src or "/First" in src or "/Dest" in src):
        return "bookmarks"
    if "/StructTreeRoot" in src or ("/S /" in src and "/P " in src):
        return "accessibility tags"
    if "/Nums" in src:
        return "page labels"
    if "/Subtype /Widget" in src or "/FT /" in src:
        return "form fields"
    if "/Subtype /" in src and "/Rect" in src:
        return "comments / annotations"
    if any(k in src for k in ("/Author", "/Producer", "/Creator", "/Title")):
        return "document properties"
    if "/Names" in src or "/Dests" in src:
        return "named destinations"
    return "internal data"


def _scan_file(doc: pymupdf.Document, terms: Sequence[str], compiled: Sequence[re.Pattern]) -> List[str]:
    """Search every string stored in the file - not just the visible page text."""
    term_res = [(t, _term_regex(t), re.sub(r"\s+", "", t).lower()) for t in terms if t.strip()]
    content = _content_xrefs(doc)
    hits: Dict[tuple, int] = {}
    for x in range(1, doc.xref_length()):
        try:
            src = doc.xref_object(x, compressed=False)
        except Exception:
            continue
        kind = _object_kind(src)
        strings = _strings_in(src)
        if x in content:
            try:
                strings += _strings_in(doc.xref_stream(x).decode("latin-1"))
                kind = "hidden or off-page text in the page content"
            except Exception:
                pass
        if not strings:
            continue
        hay = " ".join(strings)
        compact = re.sub(r"\s+", "", hay).lower()
        for t, rx, squashed in term_res:
            if rx.search(hay) or (len(squashed) >= 4 and squashed in compact):
                hits[(kind, t)] = hits.get((kind, t), 0) + 1
        for rx in compiled:
            for m in rx.finditer(hay):
                hits[(kind, m.group())] = hits.get((kind, m.group()), 0) + 1
    return [f"'{text}' is still stored in the file's {kind}" for (kind, text) in sorted(hits)]


_NAME_STOPWORDS = {"name", "names", "account", "accounts", "client", "date", "page", "pages", "total",
                   "statement", "report", "portfolio", "redacted", "address", "copy", "final", "draft"}


def name_leaks(filename: str, strings: Sequence[str]) -> List[str]:
    """Words being redacted that also appear in a file name (e.g. 'ClientName_Redacted.pdf')."""
    stem = Path(filename).stem.lower()
    words = {w.lower() for s in strings for w in re.findall(r"[A-Za-z0-9]{4,}", s)}
    return sorted(w for w in words - _NAME_STOPWORDS if w in stem)


def redact_pdf(
    input_path: str,
    output: str,
    spec: RedactionSpec,
    password: Optional[str] = None,
    fill=(0, 0, 0),
    remove_metadata: bool = True,
    deep_clean: bool = True,
    remove_navigation: bool = True,
    remove_hidden_text: bool = False,
    progress: ProgressFn = None,
) -> dict:
    """
    Permanently remove content - nothing is merely covered.

    For every match / box:
      * the characters are deleted from the page's content stream,
      * the pixels of any image underneath are overwritten,
      * vector drawings lying wholly inside the box are deleted,
      * form fields, comments and links on top of it are deleted,
      * a filled box is drawn where the content used to be.
    Text found inside your boxes is (by default) removed wherever else it
    occurs. Bookmarks, page labels and accessibility tags - which often
    repeat names and account numbers - are removed (or, if kept, cleaned).
    Then (optional) the document is scrubbed - properties and XMP metadata,
    comments, attachments, embedded files, JavaScript, form data, thumbnails
    and "ActualText"/"Alt" replacement text - and written as a completely
    new file with unused objects garbage-collected.
    Finally every string stored in the saved file is searched again.
    """
    _guard_output(output, [input_path])
    if spec.is_empty():
        raise PDFToolError("Nothing to redact - enter words, choose a pattern, or mark areas.")
    compiled = compile_patterns(spec.patterns)
    tessdata = None
    if spec.use_ocr:
        tessdata = find_tessdata()
        if not tessdata:
            raise PDFToolError("OCR was requested but Tesseract is not installed (brew install tesseract).")

    doc = open_pdf(input_path, password)
    text_hits = area_boxes = preexisting = 0
    pages_redacted, scanned_pages, ocr_pages, warnings = [], [], [], []
    try:
        n = doc.page_count

        # Phase 1: what text is inside the boxes (yours, and redaction marks
        # already in the file)? It is then searched for everywhere else.
        _report(progress, 0.0, "Reading the marked areas")
        boxed: List[str] = []
        for pno in range(n):
            page = doc[pno]
            rects = [(pymupdf.Rect(b) * page.derotation_matrix).normalize() for b in spec.areas.get(pno, [])]
            rects += [a.rect for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
            if rects:
                tp = ocr_textpage(page, tessdata, spec.ocr_language) if (tessdata and page.get_images()) else None
                boxed += _text_in_areas(_page_chars(page, tp), rects)
        boxed = _unique([b for b in boxed if _distinctive(b)])
        terms = _unique([t.strip() for t in spec.terms if t.strip()] + (boxed if spec.everywhere else []))

        # Phase 2: redact page by page.
        for pno in range(n):
            page = doc[pno]
            _report(progress, 0.05 + pno / n * 0.8, f"Page {pno + 1} of {n}")
            has_images = bool(page.get_images())
            tp = None
            if spec.use_ocr and has_images:
                tp = ocr_textpage(page, tessdata, spec.ocr_language)
                ocr_pages.append(pno + 1)
            elif _page_is_scanned(page):
                scanned_pages.append(pno + 1)

            real_chars = _page_chars(page)                         # the actual text layer
            match_chars = _page_chars(page, tp) if tp else real_chars
            hits = find_hits(page, terms, compiled, tp, match_chars) if (terms or compiled) else []
            if tp is not None:
                hits = _snap_to_words(page, hits, tp)
            boxes = []
            for box in spec.areas.get(pno, []):
                r = (pymupdf.Rect(box) * page.derotation_matrix).normalize()
                if not r.is_empty:
                    boxes.append(r)
            if has_images:  # make sure whole letters in scanned images are covered
                hits = [r + (-r.height * 0.15, -r.height * 0.15, r.height * 0.15, r.height * 0.15) for r in hits]
            # Redaction marks drawn earlier in another program (e.g. Acrobat) but never applied
            existing = [a.rect for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
            for xref in [a.xref for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]:
                page.delete_annot(page.load_annot(xref))  # re-applied below, the safe way
            preexisting += len(existing)
            areas = hits + boxes + existing
            text_hits += len(hits)
            area_boxes += len(boxes)
            if not areas:
                continue

            def touches(rect) -> bool:
                return any(rect.intersects(a) for a in areas)

            # 0. Remove form fields, comments and links sitting on the areas.
            for xref in [w.xref for w in page.widgets() if touches(w.rect)]:
                page.delete_widget(page.load_widget(xref))
            for xref in [a.xref for a in page.annots()
                         if a.type[0] != pymupdf.PDF_ANNOT_REDACT and touches(a.rect)]:
                page.delete_annot(page.load_annot(xref))
            for link in [lk for lk in page.get_links() if touches(pymupdf.Rect(lk["from"]))]:
                page.delete_link(link)

            # 1. Delete the characters (thin bands through their middles).
            for band in _core_bands(match_chars, areas):
                page.add_redact_annot(band, fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)

            # 2. Overwrite image pixels, delete covered drawings, draw the box.
            for r in areas:
                page.add_redact_annot(r, fill=fill)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                                  text=pymupdf.PDF_REDACT_TEXT_NONE)

            # 3. Safety net: anything still inside an area is removed with its full box.
            after = _page_chars(page)
            stragglers = [c for c in after if c[0].strip() and any(_centre(c[1]) in a for a in areas)]
            if stragglers:
                for c in stragglers:
                    page.add_redact_annot(c[1], fill=False)
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                      graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                      text=pymupdf.PDF_REDACT_TEXT_REMOVE)
                after = _page_chars(page)

            # 4. Check that nothing outside the areas was lost.
            expected = Counter(_visible([c for c in real_chars
                                         if not any(_centre(c[1]) in a for a in areas)]))
            missing = expected - Counter(_visible(after))
            if missing:
                warnings.append(f"Page {pno + 1}: {sum(missing.values())} character(s) next to a "
                                "redacted area were also removed - please review that page.")
            pages_redacted.append(pno + 1)

        _report(progress, 0.86, "Cleaning bookmarks, tags and hidden text")
        bookmarks_removed = bookmarks_cleaned = 0
        if remove_navigation:
            bookmarks_removed = _strip_navigation(doc)
        else:
            bookmarks_cleaned = _clean_toc(doc, terms, compiled)
        marked_text = _strip_marked_text(doc) if deep_clean else 0
        if deep_clean or remove_metadata or remove_hidden_text:
            doc.scrub(
                attached_files=deep_clean,
                clean_pages=True,
                embedded_files=deep_clean,
                hidden_text=remove_hidden_text,
                javascript=deep_clean,
                metadata=remove_metadata,
                redactions=False,          # already applied above
                remove_links=False,        # links over redacted areas were removed above
                reset_fields=deep_clean,
                reset_responses=deep_clean,
                thumbnails=deep_clean,
                xml_metadata=remove_metadata,
            )
        if deep_clean:  # remaining comments / sticky notes / highlights
            for page in doc:
                for xref in [a.xref for a in page.annots()]:
                    page.delete_annot(page.load_annot(xref))

        _report(progress, 0.92, "Saving")
        # Full rewrite: garbage=4 drops every unreferenced object (including
        # the original page contents and bookmarks), so nothing removed can
        # be recovered.
        _save(doc, output, garbage=4, deflate=True, clean=True)
    finally:
        doc.close()

    _report(progress, 0.95, "Verifying the whole file")
    leftovers = verify_redaction(output, spec, password=password, check_metadata=remove_metadata,
                                 extra_terms=boxed)
    for word in name_leaks(output, terms):
        warnings.append(f"The file name '{Path(output).name}' contains '{word}', which you are redacting - "
                        "rename the file before sharing it.")
    _report(progress, 1.0, "Done")
    return {
        "output": str(output),
        "text_hits": text_hits,
        "area_boxes": area_boxes,
        "preexisting_marks": preexisting,
        "pages_redacted": pages_redacted,
        "scanned_pages": scanned_pages,
        "ocr_pages": ocr_pages,
        "boxed_texts": boxed,
        "bookmarks_removed": bookmarks_removed,
        "bookmarks_cleaned": bookmarks_cleaned,
        "marked_text_removed": marked_text,
        "leftovers": leftovers,
        "warnings": warnings,
    }


def redaction_self_test() -> Optional[str]:
    """
    Check that the installed PyMuPDF deletes text without moving the words
    that follow it (PyMuPDF 2.0-2.2 shift them left - see requirements.txt).
    Returns None when all is well, otherwise a warning message.
    """
    try:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 100), "Keep ABCDEFGH, keep", fontsize=12)
        before = [c[1].x0 for c in _page_chars(page) if c[0] == ","]
        page.add_redact_annot(page.search_for("ABCDEFGH", flags=SEARCH_FLAGS)[0], fill=False)
        page.apply_redactions(images=0, graphics=0, text=0)
        after = [c[1].x0 for c in _page_chars(page) if c[0] == ","]
        removed = "ABCDEFGH" not in page.get_text()
        doc.close()
        if removed and before and after and abs(before[0] - after[0]) < 0.5:
            return None
    except Exception as exc:  # pragma: no cover
        return f"Redaction self-test could not run: {exc}"
    return (f"PyMuPDF {pymupdf.__version__} moves the words after a redaction out of place. "
            "Redacted data is still removed, but layout may shift. Install the tested "
            "version with:  pip install pymupdf==1.28.2")


def verify_redaction(path: str, spec: RedactionSpec, password: Optional[str] = None,
                     check_metadata: bool = True, extra_terms: Sequence[str] = ()) -> List[str]:
    """
    Re-open the redacted file and report anything that can still be found:
    in the page text, and in every string stored anywhere in the file
    (bookmarks, tags, page labels, form fields, properties, hidden text).
    """
    found: List[str] = []
    compiled = compile_patterns(spec.patterns)
    terms = _unique([t for t in list(spec.terms) + list(extra_terms) if t.strip()])
    term_res = [(t, _term_regex(t)) for t in terms]
    doc = open_pdf(path, password)
    try:
        for pno, page in enumerate(doc):
            text = page.get_text("text", flags=SEARCH_FLAGS)
            flat = " ".join(text.split())
            joined = re.sub(r"(?<=\w)- (?=\w)", "", flat)     # words hyphenated across lines
            for t, rx in term_res:
                if rx.search(flat) or rx.search(joined):
                    found.append(f"Page {pno + 1}: '{t}' is still visible in the text")
            for line in text.splitlines():
                for rx in compiled:
                    for m in rx.finditer(line):
                        found.append(f"Page {pno + 1}: '{m.group()}' still matches a pattern")
        found += _scan_file(doc, terms, compiled)
        if doc.get_toc():
            for level, title, _ in doc.get_toc():
                if any(rx.search(title) for _, rx in term_res) or any(rx.search(title) for rx in compiled):
                    found.append(f"Bookmark '{title}' still contains redacted text")
        if check_metadata:
            meta = {k: v for k, v in (doc.metadata or {}).items()
                    if v and k not in ("format", "encryption")}
            if meta:
                found.append(f"Metadata still present: {', '.join(meta)}")
            if doc.get_xml_metadata().strip():
                found.append("XMP metadata still present")
    finally:
        doc.close()
    return _unique(found)


def render_page_png(doc: pymupdf.Document, pno: int, zoom: float) -> bytes:
    """PNG image of a page (as displayed) - used by the preview window."""
    pix = doc[pno].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    return pix.tobytes("png")


# --------------------------------------------------------------------------
# 4. COMPRESS
# --------------------------------------------------------------------------
COMPRESSION_LEVELS = {
    "light":  {"label": "Light - lossless clean-up, no quality loss"},
    "medium": {"label": "Recommended - images down to 150 dpi (good for print)",
               "dpi_threshold": 165, "dpi_target": 150, "quality": 75},
    "strong": {"label": "Strong - images down to 110 dpi (screen / e-mail)",
               "dpi_threshold": 120, "dpi_target": 110, "quality": 60},
    "max":    {"label": "Maximum - images down to 72 dpi (smallest, lowest quality)",
               "dpi_threshold": 80, "dpi_target": 72, "quality": 45},
}


def compress_pdf(
    input_path: str,
    output: str,
    level: str = "medium",
    grayscale: bool = False,
    remove_metadata: bool = False,
    password: Optional[str] = None,
    progress: ProgressFn = None,
) -> dict:
    """Reduce file size. Returns original/new sizes."""
    if level not in COMPRESSION_LEVELS:
        raise PDFToolError(f"Unknown compression level '{level}'.")
    _guard_output(output, [input_path])
    cfg = COMPRESSION_LEVELS[level]
    original = os.path.getsize(input_path)
    doc = open_pdf(input_path, password)
    try:
        if "dpi_target" in cfg or grayscale:
            _report(progress, 0.1, "Re-compressing images")
            doc.rewrite_images(
                dpi_threshold=cfg.get("dpi_threshold"),
                dpi_target=cfg.get("dpi_target", 0),
                quality=cfg.get("quality", 0),
                lossy=True, lossless=True,
                bitonal=False,              # leave 1-bit scans (already tiny) alone
                color=True, gray=True,
                set_to_gray=grayscale,
            )
        _report(progress, 0.6, "Optimising fonts")
        try:
            doc.subset_fonts()
        except Exception:
            pass  # some fonts cannot be subset - not an error
        if remove_metadata:
            doc.set_metadata({})
            doc.del_xml_metadata()
        _report(progress, 0.75, "Saving")
        _save(doc, output, garbage=4, deflate=True, deflate_images=True,
              deflate_fonts=True, clean=True, use_objstms=1)
    finally:
        doc.close()
    new = os.path.getsize(output)
    kept_original = False
    if new >= original and not grayscale and not remove_metadata:
        shutil.copyfile(input_path, output)  # already optimal - don't hand back a bigger file
        new, kept_original = original, True
    _report(progress, 1.0, "Done")
    return {
        "output": str(output),
        "original_size": original,
        "new_size": new,
        "saved_pct": (1 - new / original) * 100 if original else 0.0,
        "kept_original": kept_original,
    }


# --------------------------------------------------------------------------
# 5. PDF -> EXCEL
# --------------------------------------------------------------------------
DETECTION_MODES = {
    "auto": "Automatic (recommended)",
    "lines": "Tables with ruled lines / borders",
    "text": "Borderless tables (bank statements, ledgers)",
}
EXCEL_LAYOUTS = {
    "per_table": "One sheet per table",
    "per_page": "One sheet per page",
    "single": "All tables in one sheet",
}

_AMOUNT_RE = re.compile(
    r"""^(?P<open>\()?\s*(?P<sign>[-+−])?\s*(?:₹|rs\.?|inr)?\s*
        (?P<num>\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?|\d+\.\d+|\d+)
        \s*(?P<close>\))?(?P<trail>-)?$""",
    re.X | re.I,
)


def to_number(text: str):
    """
    '1,23,456.78' -> 123456.78, '(1,234.00)' -> -1234.0, '-500' -> -500.
    Returns None when the text should stay text: IDs, account / phone
    numbers (10+ plain digits), values with leading zeros, Dr/Cr suffixes,
    or more than 15 significant digits (Excel's precision limit).
    """
    if not text:
        return None
    m = _AMOUNT_RE.match(text.strip())
    if not m or bool(m["open"]) != bool(m["close"]):
        return None
    num = m["num"]
    plain = num.replace(",", "")
    if "," not in num and "." not in num:
        if len(num) > 1 and num.startswith("0"):
            return None
        if len(num) >= 10:
            return None
    if len(plain.replace(".", "").lstrip("0")) > 15:
        return None
    value = float(plain) if "." in plain else int(plain)
    negative = bool(m["open"]) or m["sign"] in ("-", "−") or bool(m["trail"])
    return -value if negative else value


def _clean_cell(value) -> str:
    if value is None:
        return ""
    s = str(value).replace("\r", " ").replace("\n", " ")
    s = re.sub(r"[ \t]{2,}", " ", s).strip()
    return ILLEGAL_CHARACTERS_RE.sub("", s)


def _table_rows(table, words, borderless: bool = False) -> List[List[str]]:
    """
    Fill a detected table grid with whole words (a word goes to the cell that
    contains its centre), so words are never cut across two columns.

    For borderless tables a second pass moves each word to the column whose
    typical content it overlaps most - this keeps left-aligned headings such
    as "Withdrawal" above right-aligned amounts.
    """
    ncols = table.col_count
    col_ranges: List[Optional[list]] = [None] * ncols
    row_boxes = []
    for row in table.rows:
        for j, cell in enumerate(row.cells[:ncols]):
            if cell is None:
                continue
            x0, _, x1, _ = cell
            col_ranges[j] = [x0, x1] if col_ranges[j] is None else [min(col_ranges[j][0], x0), max(col_ranges[j][1], x1)]
        row_boxes.append(pymupdf.Rect(row.bbox))
    area = pymupdf.Rect(table.bbox)
    try:
        if table.header.external:
            header = pymupdf.Rect(table.header.bbox)
            row_boxes.insert(0, header)
            area |= header
    except Exception:
        pass
    cols = [j for j in range(ncols) if col_ranges[j] is not None]
    if not cols or not row_boxes:
        return []
    area = area + (-1, -1, 1, 1)
    grid = [[[] for _ in range(ncols)] for _ in row_boxes]
    for w in words:
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if not (area.x0 <= cx <= area.x1 and area.y0 <= cy <= area.y1):
            continue
        ri = next((i for i, rb in enumerate(row_boxes) if rb.y0 - 0.5 <= cy <= rb.y1 + 0.5), None)
        if ri is None:
            ri = min(range(len(row_boxes)), key=lambda i: abs((row_boxes[i].y0 + row_boxes[i].y1) / 2 - cy))
        cj = next((j for j in cols if col_ranges[j][0] - 0.5 <= cx <= col_ranges[j][1] + 0.5), None)
        if cj is None:
            cj = min(cols, key=lambda j: min(abs(cx - col_ranges[j][0]), abs(cx - col_ranges[j][1])))
        grid[ri][cj].append(w)

    if borderless:
        # Where does each column's content usually sit? Judged from the *other*
        # rows, so a heading never stretches its own column.
        placed = {j: [(ri, w[0], w[2]) for ri, row in enumerate(grid) for w in row[j]] for j in cols}

        def span(j, skip_row):
            xs = [(a, b) for ri, a, b in placed[j] if ri != skip_row]
            if not xs:
                return None
            x0s, x1s = sorted(a for a, _ in xs), sorted(b for _, b in xs)
            k = len(xs) // 10 if len(xs) >= 10 else 0
            return x0s[k], x1s[len(x1s) - 1 - k]

        for ri, row in enumerate(grid):
            spans = {j: sp for j in cols if (sp := span(j, ri)) is not None}
            moves = []
            for cj, cell in enumerate(row):
                for w in cell:
                    best, best_overlap = cj, min(w[2], spans[cj][1]) - max(w[0], spans[cj][0]) if cj in spans else 0.0
                    for j, (a, b) in spans.items():
                        overlap = min(w[2], b) - max(w[0], a)
                        if overlap > best_overlap + 0.5:
                            best, best_overlap = j, overlap
                    if best != cj and best_overlap > 0:
                        moves.append((w, cj, best))
            for w, old_j, new_j in moves:
                row[old_j].remove(w)
                row[new_j].append(w)

    rows = []
    for row in grid:
        rows.append([_clean_cell(" ".join(w[4] for w in sorted(cell, key=lambda w: (round((w[1] + w[3]) / 6), w[0]))))
                     for cell in row])
    return rows


def _tables_on_page(page: pymupdf.Page, detection: str):
    strategies = {"auto": ["lines", "text"], "lines": ["lines"], "text": ["text"]}[detection]
    words = page.get_text("words")
    for strategy in strategies:
        try:
            with contextlib.redirect_stdout(io.StringIO()):   # silence library hints
                found = page.find_tables(strategy=strategy)
        except Exception:
            continue
        tables = []
        for t in found.tables:
            rows = _table_rows(t, words, borderless=(strategy == "text"))
            rows = [r for r in rows if any(r)]
            if rows:
                keep = [j for j in range(max(len(r) for r in rows)) if any(j < len(r) and r[j] for r in rows)]
                rows = [[r[j] if j < len(r) else "" for j in keep] for r in rows]
                tables.append(rows)
        if tables:
            return tables, strategy
    return [], None


def _text_lines(page: pymupdf.Page) -> List[List[str]]:
    """Fallback: every text line as a row, split into cells at wide gaps."""
    words = page.get_text("words")
    if not words:
        return []
    words.sort(key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    rows, current, cy = [], [], None
    for w in words:
        c = (w[1] + w[3]) / 2
        if cy is None or abs(c - cy) <= max(2.0, (w[3] - w[1]) * 0.45):
            current.append(w)
            cy = c if cy is None else cy
        else:
            rows.append(current)
            current, cy = [w], c
    if current:
        rows.append(current)
    table = []
    for row in rows:
        row.sort(key=lambda w: w[0])
        cells, cell = [], [row[0][4]]
        for prev, w in zip(row, row[1:]):
            gap = w[0] - prev[2]
            if gap > max((prev[3] - prev[1]) * 0.9, 5):
                cells.append(" ".join(cell))
                cell = [w[4]]
            else:
                cell.append(w[4])
        cells.append(" ".join(cell))
        table.append([_clean_cell(c) for c in cells])
    return table


def _unique_sheet_name(wb: Workbook, name: str) -> str:
    name = re.sub(r"[\[\]\*\?/\\:]", "-", name)[:31]
    base, k = name, 2
    while name in wb.sheetnames:
        suffix = f" ({k})"
        name = base[: 31 - len(suffix)] + suffix
        k += 1
    return name


HEADER_FONT = Font(bold=True)
HEADER_FILL = PatternFill("solid", fgColor="DDE7F3")
CAPTION_FONT = Font(bold=True, size=12, color="1F3864")


def _write_rows(ws, rows, start_row: int, convert_numbers: bool) -> int:
    """Write a table at `start_row`; first row styled as header. Returns next free row."""
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = ws.cell(row=start_row + i, column=j + 1)
            number = to_number(value) if (convert_numbers and i > 0) else None
            if number is not None:
                cell.value = number
                cell.number_format = "#,##0.00" if isinstance(number, float) else "0"
            else:
                cell.value = value if value != "" else None
            if i == 0:
                cell.font = HEADER_FONT
                cell.fill = HEADER_FILL
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    return start_row + len(rows)


def _autofit(ws) -> None:
    widths: Dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                length = len(str(cell.value)) if not isinstance(cell.value, float) else len(f"{cell.value:,.2f}")
                widths[cell.column] = max(widths.get(cell.column, 0), length)
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(8, min(width + 2, 60))


def pdf_to_excel(
    input_path: str,
    output: str,
    pages: str = "",
    detection: str = "auto",
    layout: str = "per_table",
    convert_numbers: bool = True,
    use_ocr: bool = False,
    ocr_language: str = "eng",
    password: Optional[str] = None,
    progress: ProgressFn = None,
) -> dict:
    """Extract tables from a PDF into an Excel workbook."""
    if detection not in DETECTION_MODES:
        raise PDFToolError(f"Unknown detection mode '{detection}'.")
    if layout not in EXCEL_LAYOUTS:
        raise PDFToolError(f"Unknown layout '{layout}'.")
    tessdata = find_tessdata() if use_ocr else None
    if use_ocr and not tessdata:
        raise PDFToolError("OCR was requested but Tesseract is not installed (brew install tesseract).")

    doc = open_pdf(input_path, password)
    extracted = []   # (page_no, table_no, rows, method)
    notes: List[str] = []
    try:
        n = doc.page_count
        page_list = ([p for g in parse_page_spec(pages, n) for p in g] if pages and pages.strip()
                     else list(range(n)))
        for i, pno in enumerate(page_list):
            _report(progress, i / len(page_list) * 0.9, f"Reading page {pno + 1}")
            page, ocr_doc, method_note = doc[pno], None, ""
            if _page_is_scanned(page):
                if not use_ocr:
                    notes.append(f"Page {pno + 1}: scanned image with no text layer - "
                                 "turn on OCR to read it.")
                    continue
                pix = page.get_pixmap(dpi=300)
                ocr_doc = pymupdf.open("pdf", pix.pdfocr_tobytes(language=ocr_language, tessdata=tessdata))
                page, method_note = ocr_doc[0], " (OCR - please check figures)"
            try:
                tables, strategy = _tables_on_page(page, detection)
                if tables:
                    for k, rows in enumerate(tables, start=1):
                        extracted.append((pno + 1, k, rows, f"{strategy}{method_note}"))
                elif detection == "auto":
                    rows = _text_lines(page)
                    if rows:
                        extracted.append((pno + 1, 1, rows, f"text lines{method_note}"))
                        notes.append(f"Page {pno + 1}: no table grid found - text exported line by line.")
                    else:
                        notes.append(f"Page {pno + 1}: no text found.")
                else:
                    notes.append(f"Page {pno + 1}: no tables found with this detection mode.")
            finally:
                if ocr_doc is not None:
                    ocr_doc.close()
    finally:
        doc.close()

    _report(progress, 0.92, "Writing Excel workbook")
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary["A1"] = "PDF to Excel"
    summary["A1"].font = Font(bold=True, size=14)
    summary.append(["Source file", Path(input_path).name])
    summary.append(["Pages read", len(page_list)])
    summary.append(["Tables exported", len(extracted)])
    summary.append([])
    summary.append(["Page", "Table", "Rows", "Columns", "Method", "Sheet"])
    for c in summary[summary.max_row]:
        c.font, c.fill = HEADER_FONT, HEADER_FILL
    index_rows = []

    if layout == "per_table":
        for pno, k, rows, method in extracted:
            ws = wb.create_sheet(_unique_sheet_name(wb, f"P{pno} T{k}"))
            _write_rows(ws, rows, 1, convert_numbers)
            ws.freeze_panes = "A2"
            _autofit(ws)
            index_rows.append((pno, k, rows, method, ws.title))
    else:
        sheets: Dict[str, object] = {}
        for pno, k, rows, method in extracted:
            key = f"Page {pno}" if layout == "per_page" else "All tables"
            if key not in sheets:
                sheets[key] = [wb.create_sheet(_unique_sheet_name(wb, key)), 1]
            ws, row_no = sheets[key]
            caption = ws.cell(row=row_no, column=1, value=f"Page {pno} - Table {k}")
            caption.font = CAPTION_FONT
            sheets[key][1] = _write_rows(ws, rows, row_no + 1, convert_numbers) + 1
            index_rows.append((pno, k, rows, method, ws.title))
        for ws, _ in sheets.values():
            _autofit(ws)

    for pno, k, rows, method, sheet in index_rows:
        summary.append([pno, k, len(rows), max(len(r) for r in rows), method, sheet])
        link = summary.cell(row=summary.max_row, column=6)
        link.hyperlink = f"#'{sheet}'!A1"
        link.font = Font(color="0563C1", underline="single")
    if notes:
        summary.append([])
        summary.append(["Notes"])
        summary.cell(row=summary.max_row, column=1).font = HEADER_FONT
        for note in notes:
            summary.append([note])
    for col, width in zip("ABCDEF", (16, 8, 8, 9, 30, 14)):
        summary.column_dimensions[col].width = width

    Path(output).parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
    _report(progress, 1.0, "Done")
    return {"output": str(output), "tables": len(extracted), "pages": len(page_list), "notes": notes}


# --------------------------------------------------------------------------
# 6. PAGE TOOLS  (rotate / delete / reorder / insert / export as images)
# --------------------------------------------------------------------------
@dataclass
class PageRef:
    """One page of the document being assembled in the page editor."""
    source: Optional[str]          # PDF it comes from; None = new blank page
    index: int = 0                 # page number in that PDF (0-based)
    rotate: int = 0                # extra rotation in degrees (multiple of 90)
    width: float = 595.0           # size of a blank page (points)
    height: float = 842.0


def build_pages(pages: Sequence[PageRef], output: str, passwords: Optional[Dict[str, str]] = None,
                progress: ProgressFn = None) -> dict:
    """Write a new PDF made of `pages`, in that order, with their rotations."""
    if not pages:
        raise PDFToolError("There are no pages left to save.")
    _guard_output(output, sorted({p.source for p in pages if p.source}))
    passwords = passwords or {}
    out, sources = pymupdf.open(), {}
    try:
        for i, ref in enumerate(pages):
            _report(progress, i / len(pages) * 0.9, f"Page {i + 1} of {len(pages)}")
            if ref.source is None:
                out.new_page(width=ref.width, height=ref.height)
            else:
                if ref.source not in sources:
                    sources[ref.source] = open_pdf(ref.source, passwords.get(ref.source))
                out.insert_pdf(sources[ref.source], from_page=ref.index, to_page=ref.index)
            if ref.rotate % 360:
                page = out[-1]
                page.set_rotation((page.rotation + ref.rotate) % 360)
        _report(progress, 0.92, "Saving")
        _save(out, output, garbage=3, deflate=True)
        count = out.page_count
    finally:
        out.close()
        for d in sources.values():
            d.close()
    _report(progress, 1.0, "Done")
    return {"output": str(output), "pages": count}


def render_thumbnail(doc: pymupdf.Document, index: int, height: int = 150, rotate: int = 0) -> bytes:
    """Small PNG of a page (with extra rotation) for the page editor."""
    page = doc[index]
    zoom = height / max(page.rect.height, page.rect.width)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom).prerotate(rotate % 360), alpha=False)
    return pix.tobytes("png")


def export_images(input_path: str, out_dir: str, pages: str = "", fmt: str = "png", dpi: int = 150,
                  password: Optional[str] = None, progress: ProgressFn = None) -> dict:
    """Save pages as PNG or JPG images."""
    fmt = "jpg" if fmt.lower() in ("jpg", "jpeg") else "png"
    doc = open_pdf(input_path, password)
    try:
        n = doc.page_count
        indices = ([p for g in parse_page_spec(pages, n) for p in g] if pages and pages.strip()
                   else list(range(n)))
        os.makedirs(out_dir, exist_ok=True)
        stem, width, outputs = Path(input_path).stem, len(str(n)), []
        for k, i in enumerate(indices):
            _report(progress, k / len(indices), f"Page {i + 1}")
            pix = doc[i].get_pixmap(dpi=int(dpi), alpha=False)
            target = unique_path(Path(out_dir) / f"{stem}_page{i + 1:0{width}d}.{fmt}")
            if fmt == "jpg":
                pix.save(target, output="jpg", jpg_quality=90)
            else:
                pix.save(target)
            outputs.append(target)
    finally:
        doc.close()
    _report(progress, 1.0, "Done")
    return {"outputs": outputs, "folder": str(out_dir)}


# --------------------------------------------------------------------------
# 7. SECURITY  (password-protect, unlock, pre-send check, clean)
# --------------------------------------------------------------------------
def protect_pdf(input_path: str, output: str, open_password: str = "", permissions_password: str = "",
                allow_print: bool = True, allow_copy: bool = True, allow_edit: bool = True,
                allow_annotate: bool = True, password: Optional[str] = None,
                progress: ProgressFn = None) -> dict:
    """
    Encrypt with AES-256. `open_password` is needed to open the file;
    permissions (print / copy / edit / comment) can be limited, guarded by
    `permissions_password` (one is generated if left blank).
    """
    import secrets
    restricted = not (allow_print and allow_copy and allow_edit and allow_annotate)
    if not open_password and not restricted:
        raise PDFToolError("Enter a password to open the file, or switch off at least one permission.")
    _guard_output(output, [input_path])
    generated = ""
    owner = permissions_password
    if not owner:
        if restricted:
            owner = generated = secrets.token_urlsafe(12)
        else:
            owner = open_password
    perm = pymupdf.PDF_PERM_ACCESSIBILITY
    if allow_print:
        perm |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
    if allow_copy:
        perm |= pymupdf.PDF_PERM_COPY
    if allow_edit:
        perm |= pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE
    if allow_annotate:
        perm |= pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
    doc = open_pdf(input_path, password)
    try:
        _report(progress, 0.3, "Encrypting")
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(output), garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 owner_pw=owner, user_pw=open_password or "", permissions=perm)
    finally:
        doc.close()
    with pymupdf.open(str(output)) as check:      # make sure it really is locked
        if open_password and not check.needs_pass:
            raise PDFToolError("The file could not be encrypted.")
    _report(progress, 1.0, "Done")
    return {"output": str(output), "generated_permissions_password": generated, "restricted": restricted}


def unlock_pdf(input_path: str, output: str, passwords: Sequence[str] = (), progress: ProgressFn = None) -> dict:
    """Save a copy without password or restrictions. Needs the open password if there is one."""
    _guard_output(output, [input_path])
    try:
        doc = pymupdf.open(str(input_path))
    except Exception as exc:
        raise PDFToolError(f"Could not open '{Path(input_path).name}': {exc}") from exc
    try:
        was_locked, was_encrypted = doc.needs_pass, doc.is_encrypted
        if doc.needs_pass:
            if not any(p and doc.authenticate(p) for p in passwords):
                raise PDFToolError(f"None of the passwords opens '{Path(input_path).name}'.")
        doc.save(str(output), garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE)
    finally:
        doc.close()
    _report(progress, 1.0, "Done")
    return {"output": str(output), "had_password": was_locked, "was_encrypted": was_encrypted}


def batch(func, files: Sequence[str], suffix: str, progress: ProgressFn = None, **kwargs) -> List[dict]:
    """Run `func(input, output, **kwargs)` on several files; output saved next to each as name<suffix>.pdf."""
    results = []
    for i, path in enumerate(files):
        _report(progress, i / max(len(files), 1), Path(path).name)
        out = unique_path(Path(path).with_name(f"{Path(path).stem}{suffix}.pdf"))
        try:
            res = func(path, out, **kwargs)
            res.update(source=str(path), ok=True)
        except PDFToolError as exc:
            res = {"source": str(path), "ok": False, "error": str(exc)}
        results.append(res)
    _report(progress, 1.0, "Done")
    return results


def inspect_pdf(path: str, password: Optional[str] = None, progress: ProgressFn = None) -> List[dict]:
    """
    Everything a PDF carries besides its visible pages - checked before you
    send it out. Returns findings: {"level": "ok"|"info"|"warn", "title", "detail"}.
    """
    found: List[dict] = []

    def add(level, title, detail=""):
        found.append({"level": level, "title": title, "detail": detail})

    raw_size = os.path.getsize(path)
    with open(path, "rb") as fh:
        eof_count = fh.read().count(b"%%EOF")
    doc = open_pdf(path, password)
    try:
        add("info", f"{doc.page_count} pages · {human_size(raw_size)}", f"File name: {Path(path).name}")
        add("info" if doc.is_encrypted else "ok",
            "Password-protected" if doc.is_encrypted else "Not password-protected")
        # earlier versions kept inside the file
        expected = 2 if getattr(doc, "is_fast_webaccess", False) else 1
        if eof_count > expected:
            add("warn", f"Contains {eof_count - expected} earlier version(s) of itself",
                "Saved with 'incremental' updates - earlier, possibly unredacted content can be recovered. "
                "Clean & save a copy to remove them.")
        meta = {k: v for k, v in (doc.metadata or {}).items() if v and k not in ("format", "encryption")}
        if meta:
            add("warn", "Document properties are filled in",
                "\n".join(f"{k}: {v}" for k, v in meta.items()))
        if doc.get_xml_metadata().strip():
            add("warn", "XMP metadata present", f"{len(doc.get_xml_metadata())} characters of hidden metadata")
        toc = doc.get_toc(simple=True)
        if toc:
            titles = "\n".join(f"• {t}" for _, t, _ in toc[:12]) + ("\n…" if len(toc) > 12 else "")
            add("warn", f"{len(toc)} bookmark(s)", titles)
        cat = doc.pdf_catalog()
        if doc.xref_get_key(cat, "PageLabels")[0] != "null":
            add("info", "Custom page labels present")
        if doc.xref_get_key(cat, "StructTreeRoot")[0] != "null":
            add("info", "Accessibility tags present", "Tags can hold copies of text (ActualText / Alt).")
        notes, redact_marks, widgets_with_values = [], 0, []
        for page in doc:
            for a in page.annots():
                if a.type[0] == pymupdf.PDF_ANNOT_REDACT:
                    redact_marks += 1
                    continue
                text = (a.info.get("content") or "").strip()
                notes.append(f"p{page.number + 1} {a.type[1]}" + (f": {text[:80]}" if text else ""))
            for w in page.widgets():
                if w.field_value not in (None, "", "Off", False):
                    widgets_with_values.append(f"p{page.number + 1} {w.field_name}: {str(w.field_value)[:60]}")
        if redact_marks:
            add("warn", f"{redact_marks} redaction mark(s) NOT applied",
                "The text under these marks is still in the file. Apply them with Redact.")
        if notes:
            add("warn", f"{len(notes)} comment(s) / annotation(s)", "\n".join(notes[:12]))
        if widgets_with_values:
            add("warn", f"{len(widgets_with_values)} filled form field(s)", "\n".join(widgets_with_values[:12]))
        if doc.embfile_count():
            add("warn", f"{doc.embfile_count()} attached file(s)", "\n".join(doc.embfile_names()[:12]))
        js = False
        for x in range(1, doc.xref_length()):
            try:
                src = doc.xref_object(x, compressed=True)
            except Exception:
                continue
            if "/JavaScript" in src or "/JS" in src:
                js = True
                break
        if js:
            add("warn", "Contains JavaScript", "Scripts can run when the file is opened.")
        uris = sorted({lk.get("uri") for page in doc for lk in page.get_links() if lk.get("uri")})
        if uris:
            add("info", f"{len(uris)} web / e-mail link(s)", "\n".join(uris[:10]))
        try:
            layers = doc.get_ocgs()
        except Exception:
            layers = {}
        if layers:
            hidden = [v.get("name", "?") for v in layers.values() if not v.get("on", True)]
            add("warn" if hidden else "info", f"{len(layers)} layer(s)" + (f", {len(hidden)} hidden" if hidden else ""),
                "\n".join(f"• {v.get('name', '?')}{' (hidden)' if not v.get('on', True) else ''}"
                          for v in list(layers.values())[:10]))
        invisible, white, offpage = [], [], []
        for page in doc:
            try:
                trace = page.get_texttrace()
            except Exception:
                trace = []
            area = page.rect
            for span in trace:
                text = "".join(chr(c[0]) for c in span.get("chars", ()) if c[0] > 31).strip()
                if not text:
                    continue
                box = pymupdf.Rect(span["bbox"]) * page.rotation_matrix
                if span.get("type") == 3 or span.get("opacity", 1) == 0:
                    invisible.append((page.number + 1, text))
                elif tuple(span.get("color", (0, 0, 0))) == (1.0, 1.0, 1.0):
                    white.append((page.number + 1, text))
                if not box.intersects(area):
                    offpage.append((page.number + 1, text))

        def sample(items):
            pages = sorted({p for p, _ in items})
            words = " ".join(t for _, t in items)[:160]
            return f"Pages {', '.join(map(str, pages[:15]))}{' …' if len(pages) > 15 else ''}\n“{words}…”"

        if invisible:
            add("info", "Invisible text layer",
                "Normal for scanned PDFs that were OCR'd; otherwise it is hidden text.\n" + sample(invisible))
        if white:
            add("warn", "White text (may be invisible on a white page)",
                sample(white) + "\nIf it shouldn't be there, remove it with Redact.")
        if offpage:
            add("warn", "Text placed outside the visible page",
                sample(offpage) + "\nIt can't be seen but can be copied or searched.")
    finally:
        doc.close()
    if not any(f["level"] == "warn" for f in found):
        add("ok", "Nothing hidden found", "No properties, bookmarks, comments, attachments, scripts or hidden text.")
    return found


def sanitize_pdf(input_path: str, output: str, remove_metadata: bool = True, remove_navigation: bool = True,
                 remove_comments: bool = True, remove_attachments: bool = True, remove_form_data: bool = True,
                 remove_links: bool = False, remove_hidden_text: bool = False, password: Optional[str] = None,
                 progress: ProgressFn = None) -> dict:
    """Save a clean copy: hidden content removed and every earlier version dropped."""
    _guard_output(output, [input_path])
    doc = open_pdf(input_path, password)
    try:
        _report(progress, 0.2, "Cleaning")
        bookmarks = _strip_navigation(doc) if remove_navigation else 0
        if remove_comments:
            for page in doc:
                for xref in [a.xref for a in page.annots()]:
                    page.delete_annot(page.load_annot(xref))
        doc.scrub(attached_files=remove_attachments, clean_pages=True, embedded_files=remove_attachments,
                  hidden_text=remove_hidden_text, javascript=remove_attachments, metadata=remove_metadata,
                  redactions=True, redact_images=pymupdf.PDF_REDACT_IMAGE_PIXELS, remove_links=remove_links,
                  reset_fields=remove_form_data, reset_responses=remove_comments, thumbnails=True,
                  xml_metadata=remove_metadata)
        if remove_attachments:
            _strip_marked_text(doc)
        _report(progress, 0.7, "Saving")
        _save(doc, output, garbage=4, deflate=True, clean=True)
    finally:
        doc.close()
    _report(progress, 1.0, "Done")
    return {"output": str(output), "bookmarks_removed": bookmarks}


# --------------------------------------------------------------------------
# 8. STAMPING  (page numbers, header/footer, watermark, Bates/annexure, images)
# --------------------------------------------------------------------------
BUILTIN_FONTS = {
    "Helvetica": "helv", "Helvetica Bold": "hebo", "Helvetica Oblique": "heit",
    "Times": "tiro", "Times Bold": "tibo", "Times Italic": "tiit",
    "Courier": "cour", "Courier Bold": "cobo",
}
POPULAR_FONTS = ["Arial", "Arial Bold", "Arial Italic", "Arial Unicode", "Calibri", "Calibri Bold", "Cambria",
                 "Georgia", "Georgia Bold", "Verdana", "Verdana Bold", "Tahoma", "Tahoma Bold", "Trebuchet MS",
                 "Times New Roman", "Times New Roman Bold", "Courier New", "Courier New Bold", "Futura",
                 "Gill Sans", "Optima", "Didot", "Baskerville", "Avenir Next", "Helvetica Neue",
                 "Kohinoor Devanagari", "Devanagari Sangam MN", "ITF Devanagari", "Impact", "Copperplate",
                 "Rockwell", "Palatino", "Menlo", "SF Pro", "Inter", "Roboto", "DejaVu Sans", "Fira Sans"]
STAMP_POSITIONS = ["top-left", "top-center", "top-right", "middle-left", "center", "middle-right",
                   "bottom-left", "bottom-center", "bottom-right"]
STAMP_DESIGNS = {"plain": "Plain text", "outline": "Outlined box", "filled": "Filled label", "stamp": "Rubber stamp"}
MM = 72 / 25.4

_font_cache: Dict[str, pymupdf.Font] = {}


def system_fonts() -> Dict[str, str]:
    """Font files on this computer: display name -> path (macOS folders first)."""
    folders = ["/System/Library/Fonts/Supplemental", "/System/Library/Fonts", "/Library/Fonts",
               str(Path.home() / "Library/Fonts"), "/usr/share/fonts"]
    found: Dict[str, str] = {}
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for root, _, files in os.walk(folder):
            for f in files:
                if f.lower().endswith((".ttf", ".otf", ".ttc")):
                    name = re.sub(r"[-_]", " ", Path(f).stem)
                    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).replace("  ", " ").strip()
                    found.setdefault(name, os.path.join(root, f))
    return dict(sorted(found.items(), key=lambda kv: kv[0].lower()))


def font_choices() -> Dict[str, str]:
    """Fonts offered in the stamp designer: built-ins, then popular fonts found on this Mac."""
    choices = {name: code for name, code in BUILTIN_FONTS.items()}
    available = system_fonts()
    lower = {k.lower(): v for k, v in available.items()}
    for name in POPULAR_FONTS:
        if name.lower() in lower:
            choices[name] = lower[name.lower()]
    return choices


def load_font(spec: str) -> pymupdf.Font:
    if spec not in _font_cache:
        try:
            _font_cache[spec] = (pymupdf.Font(spec) if spec in BUILTIN_FONTS.values()
                                 else pymupdf.Font(fontfile=spec))
        except Exception as exc:
            raise PDFToolError(f"Could not use the font '{Path(spec).name}': {exc}") from exc
    return _font_cache[spec]


def missing_glyphs(font_spec: str, text: str) -> List[str]:
    font = load_font(font_spec)
    return sorted({ch for ch in text if ch.strip() and not font.has_glyph(ord(ch))})


@dataclass
class StampStyle:
    font: str = "helv"                 # BUILTIN_FONTS code or path to a font file
    size: float = 11                   # points
    color: tuple = (0.1, 0.1, 0.1)     # text colour (RGB 0-1)
    opacity: float = 1.0               # 0-1
    angle: float = 0                   # degrees, counter-clockwise
    position: str = "bottom-center"    # one of STAMP_POSITIONS
    margin_x: float = 12               # mm from the left/right edge
    margin_y: float = 10               # mm from the top/bottom edge
    design: str = "plain"              # one of STAMP_DESIGNS
    box_color: tuple = (0.03, 0.57, 0.70)
    padding: float = 5                 # points between text and box
    border_width: float = 1.2          # points
    radius: float = 4                  # corner radius in points
    align: str = "center"              # left / center / right for multi-line text
    behind: bool = False               # place under the page content


@dataclass
class StampSpec:
    kind: str = "text"                 # "text" or "image"
    text: str = "Page {n} of {total}"
    style: StampStyle = field(default_factory=StampStyle)
    pages: str = "all"                 # "all", "odd", "even" or e.g. "1-3, 8, last"
    skip_first: bool = False
    start: int = 1                     # first value of {n}
    bates_prefix: str = ""
    bates_digits: int = 4
    bates_suffix: str = ""
    image: str = ""                    # image file for kind="image"
    image_width_mm: float = 40
    remove_white: bool = False         # make a scanned signature's white paper transparent


STAMP_VARIABLES = {
    "{n}": "running number (starts at 'Start at')", "{total}": "last running number",
    "{page}": "physical page number", "{pages}": "pages in the file",
    "{bates}": "prefix + zero-padded number + suffix", "{file}": "file name", "{date}": "today (dd-mm-yyyy)",
}


def _stamp_targets(n_pages: int, spec: StampSpec) -> List[int]:
    sel = (spec.pages or "all").strip().lower()
    if sel in ("", "all"):
        pages = list(range(n_pages))
    elif sel == "odd":
        pages = list(range(0, n_pages, 2))
    elif sel == "even":
        pages = list(range(1, n_pages, 2))
    else:
        pages = []
        for g in parse_page_spec(sel, n_pages):
            pages += [p for p in g if p not in pages]
    if spec.skip_first:
        pages = [p for p in pages if p != 0]
    if not pages:
        raise PDFToolError("No pages selected for the stamp.")
    return pages


def _stamp_text(spec: StampSpec, number: int, total: int, pno: int, n_pages: int, stem: str) -> str:
    import datetime
    values = {"{n}": str(number), "{total}": str(total), "{page}": str(pno + 1), "{pages}": str(n_pages),
              "{bates}": f"{spec.bates_prefix}{str(number).zfill(max(0, int(spec.bates_digits)))}{spec.bates_suffix}",
              "{file}": stem, "{date}": datetime.date.today().strftime("%d-%m-%Y")}
    text = spec.text
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def _anchor(W: float, H: float, bw: float, bh: float, st: StampStyle) -> pymupdf.Point:
    vertical, _, horizontal = st.position.partition("-")
    if st.position == "center":
        vertical, horizontal = "middle", "center"
    mx, my = st.margin_x * MM, st.margin_y * MM
    x = {"left": mx + bw / 2, "right": W - mx - bw / 2}.get(horizontal, W / 2)
    y = {"top": my + bh / 2, "bottom": H - my - bh / 2}.get(vertical, H / 2)
    return pymupdf.Point(x, y)


def _rotated_size(w: float, h: float, angle: float):
    a = math.radians(angle)
    return abs(w * math.cos(a)) + abs(h * math.sin(a)), abs(w * math.sin(a)) + abs(h * math.cos(a))


def _draw_text_stamp(page: pymupdf.Page, text: str, st: StampStyle) -> None:
    font = load_font(st.font)
    lines = text.split("\n")
    size = max(1.0, float(st.size))
    asc, desc = font.ascender, font.descender
    line_h = size * 1.22
    widths = [font.text_length(ln, fontsize=size) for ln in lines]
    text_w = max(widths) if widths else 0
    text_h = size * (asc - desc) + (len(lines) - 1) * line_h
    pad = st.padding if st.design != "plain" else 0
    if st.design == "stamp":
        pad = max(pad, size * 0.45) + st.border_width * 2.5
    w, h = text_w + 2 * pad, text_h + 2 * pad
    W, H = page.rect.width, page.rect.height
    c = _anchor(W, H, *_rotated_size(w, h, st.angle), st)
    box = pymupdf.Rect(c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2)
    morph = (c, pymupdf.Matrix(st.angle))
    if st.design != "plain":
        radius = min(0.5, max(0.0, st.radius) / max(min(w, h), 1)) or None
        shape = page.new_shape()
        if st.design == "filled":
            shape.draw_rect(box, radius=radius)
            shape.finish(color=None, fill=st.box_color, morph=morph, fill_opacity=st.opacity)
        elif st.design == "outline":
            shape.draw_rect(box, radius=radius)
            shape.finish(color=st.box_color, width=st.border_width, morph=morph, stroke_opacity=st.opacity)
        else:  # rubber stamp: double border
            shape.draw_rect(box, radius=radius)
            shape.finish(color=st.box_color, width=st.border_width * 1.8, morph=morph, stroke_opacity=st.opacity)
            gap = st.border_width * 2.6
            inner = pymupdf.Rect(box.x0 + gap, box.y0 + gap, box.x1 - gap, box.y1 - gap)
            shape.draw_rect(inner, radius=radius)
            shape.finish(color=st.box_color, width=st.border_width * 0.8, morph=morph, stroke_opacity=st.opacity)
        shape.commit(overlay=True)
    tw = pymupdf.TextWriter(page.rect)
    top = box.y0 + pad
    for i, (ln, lw) in enumerate(zip(lines, widths)):
        if st.align == "left":
            x = box.x0 + pad
        elif st.align == "right":
            x = box.x1 - pad - lw
        else:
            x = box.x0 + pad + (text_w - lw) / 2
        tw.append((x, top + size * asc + i * line_h), ln, font=font, fontsize=size)
    tw.write_text(page, color=st.color, opacity=st.opacity, morph=morph)


def prepare_image(path: str, opacity: float = 1.0, remove_white: bool = False) -> pymupdf.Document:
    """A one-page PDF holding the image, with transparency / opacity applied (cached)."""
    return pymupdf.open("pdf", _prepared_image(path, os.path.getmtime(path), round(opacity, 3), remove_white))


@functools.lru_cache(maxsize=8)
def _prepared_image(path: str, mtime: float, opacity: float, remove_white: bool) -> bytes:
    try:
        pix = pymupdf.Pixmap(path)
    except Exception as exc:
        raise PDFToolError(f"Could not read the image '{Path(path).name}': {exc}") from exc
    if pix.colorspace and pix.colorspace.n not in (1, 3):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    while pix.width > 1800:
        pix.shrink(1)
    if remove_white or opacity < 0.999:
        if not pix.alpha:
            pix = pymupdf.Pixmap(pix, 1)
        n, samples = pix.n, pix.samples
        colour_channels = n - 1
        alpha = samples[n - 1::n]
        if remove_white:
            if colour_channels >= 3:
                lum = [(r + g + b) // 3 for r, g, b in zip(samples[0::n], samples[1::n], samples[2::n])]
            else:
                lum = list(samples[0::n])
            # paper (light) -> transparent; ink (dark) -> solid; smooth edge in between
            alpha = bytes(min(a, max(0, min(255, (238 - v) * 255 // 70))) for v, a in zip(lum, alpha))
        if opacity < 0.999:
            alpha = bytes(int(a * opacity) for a in alpha)
        pix.set_alpha(alpha)
    doc = pymupdf.open()
    page = doc.new_page(width=pix.width, height=pix.height)
    page.insert_image(page.rect, pixmap=pix)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _draw_image_stamp(page: pymupdf.Page, image_doc: pymupdf.Document, spec: StampSpec) -> None:
    st = spec.style
    src = image_doc[0].rect
    w = max(1.0, spec.image_width_mm * MM)
    h = w * src.height / src.width
    W, H = page.rect.width, page.rect.height
    bw, bh = _rotated_size(w, h, st.angle)
    c = _anchor(W, H, bw, bh, st)
    target = pymupdf.Rect(c.x - bw / 2, c.y - bh / 2, c.x + bw / 2, c.y + bh / 2)
    page.show_pdf_page(target, image_doc, 0, rotate=st.angle, keep_proportion=True)


class _Stamper:
    """Builds one overlay page per stamped page, in display coordinates."""

    def __init__(self, doc: pymupdf.Document, spec: StampSpec, stem: str):
        self.doc, self.spec, self.stem = doc, spec, stem
        self.targets = _stamp_targets(doc.page_count, spec)
        self.total = spec.start + len(self.targets) - 1
        self.image = None
        if spec.kind == "image":
            if not spec.image or not os.path.isfile(spec.image):
                raise PDFToolError("Choose the image to stamp (e.g. a signature or seal).")
            self.image = prepare_image(spec.image, spec.style.opacity, spec.remove_white)
        else:
            if not spec.text.strip():
                raise PDFToolError("Enter the text to stamp.")
            load_font(spec.style.font)

    def text_for(self, k: int) -> str:
        pno = self.targets[k]
        return _stamp_text(self.spec, self.spec.start + k, self.total, pno, self.doc.page_count, self.stem)

    def overlay(self, out: pymupdf.Document, k: int) -> None:
        page = self.doc[self.targets[k]]
        ov = out.new_page(width=page.rect.width, height=page.rect.height)
        if self.image is not None:
            _draw_image_stamp(ov, self.image, self.spec)
        else:
            _draw_text_stamp(ov, self.text_for(k), self.spec.style)

    @staticmethod
    def apply(page: pymupdf.Page, overlays: pymupdf.Document, k: int, behind: bool) -> None:
        full = pymupdf.Rect(0, 0, page.cropbox.width, page.cropbox.height)
        page.show_pdf_page(full, overlays, k, overlay=not behind, rotate=page.rotation, keep_proportion=False)


def stamp_pdf(input_path: str, output: str, spec: StampSpec, password: Optional[str] = None,
              progress: ProgressFn = None) -> dict:
    """Add page numbers, headers/footers, watermarks, Bates numbers or an image to pages."""
    _guard_output(output, [input_path])
    doc = open_pdf(input_path, password)
    warnings: List[str] = []
    try:
        stamper = _Stamper(doc, spec, Path(input_path).stem)
        if spec.kind == "text":
            missing = missing_glyphs(spec.style.font, stamper.text_for(0) + spec.text)
            if missing:
                warnings.append(f"The chosen font has no {' '.join(missing)} - pick another font (e.g. Arial) "
                                "to show these characters.")
        overlays = pymupdf.open()
        for k in range(len(stamper.targets)):
            _report(progress, k / len(stamper.targets) * 0.8, f"Stamping page {stamper.targets[k] + 1}")
            stamper.overlay(overlays, k)
        for k, pno in enumerate(stamper.targets):
            _Stamper.apply(doc[pno], overlays, k, spec.style.behind)
        _report(progress, 0.85, "Saving")
        try:
            doc.subset_fonts()
        except Exception:
            pass
        _save(doc, output, garbage=3, deflate=True)
        count = len(stamper.targets)
    finally:
        doc.close()
    _report(progress, 1.0, "Done")
    return {"output": str(output), "pages": count, "warnings": warnings}


def stamp_preview(doc: pymupdf.Document, pno: int, spec: StampSpec, height: int = 520,
                  stem: str = "document") -> bytes:
    """PNG of one page with the stamp applied (nothing is saved)."""
    tmp = pymupdf.open()
    tmp.insert_pdf(doc, from_page=pno, to_page=pno)
    try:
        stamper = _Stamper(doc, spec, stem)
        if pno in stamper.targets:
            k = stamper.targets.index(pno)
            overlays = pymupdf.open()
            stamper.overlay(overlays, k)
            _Stamper.apply(tmp[0], overlays, 0, spec.style.behind)
    except PDFToolError:
        pass
    page = tmp[0]
    zoom = height / max(page.rect.height, 1)
    png = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
    tmp.close()
    return png
