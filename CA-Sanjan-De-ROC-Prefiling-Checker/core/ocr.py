"""
Local OCR for scanned attachments (sanction letters, deeds, NOCs).

Everything runs on the user's machine; no image ever leaves it.
Backends, in order of preference:
  1. RapidOCR (pip install rapidocr-onnxruntime) - no separate install needed
  2. Tesseract (needs the Tesseract program installed) - supports Hindi/Bengali
If neither is available, scanned pages are reported as "needs manual review".
"""
from __future__ import annotations

import io
import shutil
from dataclasses import dataclass

import pdfplumber

MIN_TEXT_CHARS = 40          # fewer characters than this on a page => treat as scanned
LOW_CONFIDENCE = 70.0        # pages below this mean confidence are flagged


@dataclass
class PageResult:
    page: int
    text: str
    source: str              # "text-layer" | "ocr:rapidocr" | "ocr:tesseract" | "unreadable"
    confidence: float | None  # 0-100 for OCR pages; None for text-layer pages

    @property
    def needs_review(self) -> bool:
        return self.source == "unreadable" or (self.confidence is not None and self.confidence < LOW_CONFIDENCE)


@dataclass
class DocText:
    name: str
    pages: list[PageResult]

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)

    @property
    def scanned_pages(self) -> int:
        return sum(1 for p in self.pages if p.source.startswith("ocr") or p.source == "unreadable")

    @property
    def review_pages(self) -> list[int]:
        return [p.page + 1 for p in self.pages if p.needs_review]


# ------------------------------------------------------------------ backends
_rapid = None


def _rapidocr():
    global _rapid
    if _rapid is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _rapid = RapidOCR()
        except Exception:
            _rapid = False
    return _rapid or None


def _tesseract_ok() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    if shutil.which("tesseract"):
        return True
    # common Windows install location
    import os
    import pytesseract
    for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if os.path.exists(p):
            pytesseract.pytesseract.tesseract_cmd = p
            return True
    return False


def available_backend() -> str | None:
    if _rapidocr():
        return "rapidocr"
    if _tesseract_ok():
        return "tesseract"
    return None


def _preprocess(img):
    """Greyscale + adaptive clean-up; improves OCR on photocopied letters."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return img.convert("L")
    arr = np.array(img.convert("L"))
    arr = cv2.fastNlMeansDenoising(arr, h=15)
    arr = cv2.adaptiveThreshold(arr, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    from PIL import Image
    return Image.fromarray(arr)


def ocr_image(img, lang: str = "eng") -> tuple[str, float]:
    backend = available_backend()
    if backend == "rapidocr":
        import numpy as np
        result, _ = _rapidocr()(np.array(img.convert("RGB")))
        if not result:
            return "", 0.0
        # result rows: [box, text, score]; rebuild lines top-to-bottom
        rows = sorted(result, key=lambda r: (round(r[0][0][1] / 12), r[0][0][0]))
        lines, last_band, cur = [], None, []
        for box, txt, score in rows:
            band = round(box[0][1] / 12)
            if last_band is not None and band != last_band:
                lines.append(" ".join(cur)); cur = []
            cur.append(txt); last_band = band
        if cur:
            lines.append(" ".join(cur))
        conf = 100.0 * sum(float(r[2]) for r in result) / len(result)
        return "\n".join(lines), conf
    if backend == "tesseract":
        text, conf = _tess(img.convert("L"), lang)
        if conf < LOW_CONFIDENCE + 5:          # poor scan: retry with clean-up
            t2, c2 = _tess(_preprocess(img), lang)
            if c2 > conf:
                text, conf = t2, c2
        return text, conf
    raise RuntimeError("No OCR engine available")


def _tess(pimg, lang):
    import pytesseract
    data = pytesseract.image_to_data(pimg, lang=lang, config="--psm 6",
                                     output_type=pytesseract.Output.DICT)
    words, confs, lines, key = [], [], [], None
    for i, w in enumerate(data["text"]):
        k = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        if k != key and words:
            lines.append(" ".join(words)); words = []
        key = k
        if w.strip():
            words.append(w)
            if float(data["conf"][i]) >= 0:
                confs.append(float(data["conf"][i]))
    if words:
        lines.append(" ".join(words))
    return "\n".join(lines), (sum(confs) / len(confs) if confs else 0.0)


# ------------------------------------------------------------------ main API
def read_document(src, name: str = "document", dpi: int = 300, lang: str = "eng",
                  progress=None) -> DocText:
    """Text of every page; OCR only for pages without a usable text layer."""
    if isinstance(src, (bytes, bytearray)):
        src = io.BytesIO(src)
    pages = []
    backend = None
    with pdfplumber.open(src) as pdf:
        n = len(pdf.pages)
        for i, pg in enumerate(pdf.pages):
            if progress:
                progress(i, n)
            txt = pg.extract_text() or ""
            if len(txt.strip()) >= MIN_TEXT_CHARS:
                pages.append(PageResult(i, txt, "text-layer", None))
                continue
            backend = backend or available_backend()
            if not backend:
                pages.append(PageResult(i, txt, "unreadable", None))
                continue
            img = pg.to_image(resolution=dpi).original
            text, conf = ocr_image(img, lang)
            pages.append(PageResult(i, text, f"ocr:{backend}", round(conf, 1)))
    fields = form_field_text(src)
    if fields:
        pages.append(PageResult(len(pages), fields, "form-fields", None))
    return DocText(name, pages)


def form_field_text(src) -> str:
    """Typed values of fillable PDF forms - e.g. older MCA V2 e-forms (pre-2023), whose data sits in
    form fields rather than in the page text. Returned as 'FieldName: value' lines."""
    try:
        import pypdf
        if hasattr(src, "seek"):
            src.seek(0)
        fields = pypdf.PdfReader(src).get_fields() or {}
    except Exception:
        return ""
    out = []
    for k, v in fields.items():
        val = v.get("/V") if isinstance(v, dict) else None
        if val is None or isinstance(val, dict):
            continue
        sv = str(val).strip()
        if not sv or sv in ("/Off", "0", "JSDISABLE") or len(sv) > 300 or "$" in sv:
            continue
        label = k.split(".")[-1].replace("[0]", "")
        if label.lower().startswith(("hidden", "identify", "call_id", "readerver", "hostapp", "doc_ready",
                                     "extractedversion", "version", "sid", "form_id")):
            continue
        out.append(f"{label}: {sv.lstrip('/')}")
    return "Form field values:\n" + "\n".join(out) if len(out) >= 3 else ""


def read_image(src, name: str = "image", lang: str = "eng") -> DocText:
    from PIL import Image
    img = Image.open(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src)
    if not available_backend():
        return DocText(name, [PageResult(0, "", "unreadable", None)])
    text, conf = ocr_image(img, lang)
    return DocText(name, [PageResult(0, text, f"ocr:{available_backend()}", round(conf, 1))])
