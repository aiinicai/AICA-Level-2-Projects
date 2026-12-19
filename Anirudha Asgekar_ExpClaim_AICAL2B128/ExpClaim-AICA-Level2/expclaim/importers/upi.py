"""UPI screenshot reading.

OCR uses Tesseract through pytesseract when both are installed; otherwise the user types the
UPI reference, amount and date. OCR output is always shown on the review screen for checking.
"""
import io
import os
import re
import shutil
from pathlib import Path

from ..util import parse_date, to_paise

REF_PATTERNS = [
    r"UPI\s*(?:transaction|txn|ref(?:erence)?)\.?\s*(?:ID|No\.?|number)?\s*[:\-]?\s*(\d{12})",
    r"UTR\s*(?:No\.?|number)?\s*[:\-]?\s*(\d{12})",
    r"(?:Ref(?:erence)?\s*(?:No|ID)\.?)\s*[:\-]?\s*(\d{12})",
    r"(?<!\d)(\d{12})(?!\d)",
]
AMOUNT_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d{1,2})?)", re.I)
DATE_RE = re.compile(r"(\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})")
# OCR often drops or garbles the Rupee sign (reads it as '%', '&', 'z' or nothing): accept a line that
# holds only an amount, optionally behind one non-digit character.
BARE_AMOUNT_RE = re.compile(r"^\s*[^\w\s]?\s*([\d,]+\.\d{2})\s*$", re.M)
PAYEE_RE = re.compile(r"(?:Paid to|To:?|Sent to)\s+([A-Za-z0-9 .&'-]{2,60})", re.I)


WINDOWS_DEFAULTS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]


def tesseract_path() -> str | None:
    """$EXPCLAIM_TESSERACT, else tesseract on PATH, else the default Windows install folders."""
    candidates = [os.environ.get("EXPCLAIM_TESSERACT"), shutil.which("tesseract"), *WINDOWS_DEFAULTS]
    return next((c for c in candidates if c and Path(c).is_file()), None)


def ocr_available() -> bool:
    try:
        import pytesseract
        path = tesseract_path()
        if not path:
            return False
        pytesseract.pytesseract.tesseract_cmd = path
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def ocr_image(data: bytes) -> str:
    import pytesseract
    ocr_available()                                   # sets the Tesseract path
    from PIL import Image
    return pytesseract.image_to_string(Image.open(io.BytesIO(data)))


def parse_upi_text(text: str) -> dict:
    """Extract upi_ref, amount (paise), txn_date, payee from OCR text. Missing fields are None."""
    out = {"upi_ref": None, "amount": None, "txn_date": None, "payee": None}
    for pat in REF_PATTERNS:
        m = re.search(pat, text, re.I)
        if m:
            out["upi_ref"] = m.group(1)
            break
    m = AMOUNT_RE.search(text) or BARE_AMOUNT_RE.search(text)
    if m:
        try:
            out["amount"] = to_paise(m.group(1))
        except ValueError:
            pass
    m = DATE_RE.search(text)
    if m:
        try:
            out["txn_date"] = parse_date(m.group(1).replace(",", ""))
        except ValueError:
            pass
    m = PAYEE_RE.search(text)
    if m:
        out["payee"] = m.group(1).strip().splitlines()[0]
    return out
