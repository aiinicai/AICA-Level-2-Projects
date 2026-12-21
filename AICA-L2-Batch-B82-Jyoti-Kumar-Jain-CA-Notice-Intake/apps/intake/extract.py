"""Validation, text extraction and OCR — for files that passed the notice gate only."""
import io
import logging
import os
import zipfile

from django.conf import settings

log = logging.getLogger("ca.intake")

MAGIC = {
    ".pdf": [b"%PDF-"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"],
    ".tif": [b"II*\x00", b"MM\x00*"], ".tiff": [b"II*\x00", b"MM\x00*"],
    ".zip": [b"PK\x03\x04", b"PK\x05\x06"],
    ".docx": [b"PK\x03\x04"], ".xlsx": [b"PK\x03\x04"],
}
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".tif", ".tiff")
SCANNED_CHAR_THRESHOLD = 50
OCR_ALL_LIMIT = 30  # longer scans: first 5 and last 2 pages only
PREVIEW_PAGES = 20


class Invalid(Exception):
    pass


class NeedsPassword(Exception):
    pass


def check_type(path, name):
    ext = os.path.splitext(name)[1].lower()
    if ext not in settings.CA_ALLOWED_UPLOAD_EXT:
        raise Invalid(f"File type {ext or '(none)'} is not accepted.")
    size = os.path.getsize(path)
    if size > settings.CA_MAX_UPLOAD_MB * 1024 * 1024:
        raise Invalid(f"File is larger than {settings.CA_MAX_UPLOAD_MB} MB.")
    if size == 0:
        raise Invalid("File is empty.")
    with open(path, "rb") as fh:
        head = fh.read(16)
    if not any(head.startswith(m) for m in MAGIC.get(ext, [])):
        raise Invalid(f"The file content does not look like a {ext} file.")
    return ext


def inspect_zip(path):
    """List entries without extracting. Flags zip bombs."""
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        if len(infos) > settings.CA_ZIP_MAX_ENTRIES:
            raise Invalid("ZIP has too many entries.")
        out = []
        for i in infos:
            if i.is_dir():
                continue
            ratio = (i.file_size / i.compress_size) if i.compress_size else 0
            if ratio > settings.CA_ZIP_MAX_RATIO:
                raise Invalid("ZIP looks unsafe (compression ratio too high).")
            out.append({"name": i.filename, "size": i.file_size})
        return out


def _tesseract():
    import pytesseract

    if settings.CA_TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.CA_TESSERACT_CMD
    return pytesseract


def ocr_available():
    try:
        _tesseract().get_tesseract_version()
        return True
    except Exception:  # noqa: BLE001
        return False


def _ocr_image(img):
    return _tesseract().image_to_string(img, lang=settings.CA_OCR_LANG, config="--psm 6", timeout=120)


def open_pdf(path, password=None):
    import pymupdf as fitz

    doc = fitz.open(path)
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise NeedsPassword()
    return doc


def extract(path, ext, preview_dir, password=None):
    """Return dict(pages=[...], method, scanned, page_count, unreadable=[...], previews=n, ocr_missing=bool)."""
    from PIL import Image

    os.makedirs(preview_dir, exist_ok=True)
    result = {"pages": [], "method": "TEXT", "scanned": False, "page_count": 0, "unreadable": [], "previews": 0,
              "ocr_missing": False}
    ocr_ok = None

    def ocr(img, page_no):
        nonlocal ocr_ok
        if ocr_ok is None:
            ocr_ok = ocr_available()
        if not ocr_ok:
            result["ocr_missing"] = True
            result["unreadable"].append(page_no)
            return ""
        try:
            return _ocr_image(img)
        except Exception as e:  # noqa: BLE001
            log.warning("OCR failed on page %s: %s", page_no, type(e).__name__)
            result["unreadable"].append(page_no)
            return ""

    if ext in IMAGE_EXT:
        with Image.open(path) as im:
            frames = []
            try:
                while True:
                    frames.append(im.convert("RGB").copy())
                    im.seek(im.tell() + 1)
            except EOFError:
                pass
        for n, fr in enumerate(frames, start=1):
            result["pages"].append(ocr(fr, n))
            if n <= PREVIEW_PAGES:
                fr.thumbnail((1400, 1400))
                fr.save(os.path.join(preview_dir, f"page-{n}.png"))
                result["previews"] = n
        result.update(method="OCR", scanned=True, page_count=len(frames))
        return result

    if ext != ".pdf":
        result["method"] = "NONE"  # DOCX/XLSX: details are entered by hand
        return result

    import pymupdf as fitz  # noqa: F401

    doc = open_pdf(path, password)
    try:
        n_pages = doc.page_count
        result["page_count"] = n_pages
        ocr_pages = set(range(1, n_pages + 1)) if n_pages <= OCR_ALL_LIMIT else {1, 2, 3, 4, 5, n_pages - 1, n_pages}
        used_ocr = used_text = False
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            if len(text.strip()) < SCANNED_CHAR_THRESHOLD and page.get_images():
                result["scanned"] = True
                if i in ocr_pages:
                    pix = page.get_pixmap(dpi=300)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    text = ocr(img, i)
                    used_ocr = True
                else:
                    result["unreadable"].append(i)
            else:
                used_text = True
                if len(text.strip()) < SCANNED_CHAR_THRESHOLD:
                    text = _pdfplumber_page(path, i - 1, password) or text
            result["pages"].append(text)
            if i <= PREVIEW_PAGES:
                page.get_pixmap(dpi=110).save(os.path.join(preview_dir, f"page-{i}.png"))
                result["previews"] = i
        result["method"] = "MIXED" if (used_ocr and used_text) else ("OCR" if used_ocr else "TEXT")
    finally:
        doc.close()
    return result


def _pdfplumber_page(path, index, password):
    try:
        import pdfplumber

        with pdfplumber.open(path, password=password or "") as pdf:
            return pdf.pages[index].extract_text() or ""
    except Exception:  # noqa: BLE001
        return ""
