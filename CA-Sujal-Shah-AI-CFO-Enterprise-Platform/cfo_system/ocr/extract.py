"""Text extraction from PDFs and images.

Chain (first that works wins, each step is optional so the app degrades gracefully):
  1. PDF text layer (pypdf)                      - exact, instant, no OCR needed
  2. RapidOCR (ONNX runtime, pip-only)           - for scanned PDFs / photos, deploys on any host
  3. Tesseract (pytesseract + system binary)     - second opinion / fallback
"""
from __future__ import annotations

import hashlib
import io
import shutil
from dataclasses import dataclass, field

_RAPID = None


@dataclass
class OcrResult:
    text: str
    engine: str
    confidence: float | None = None       # 0-1, mean engine confidence (None for text layer)
    pages: int = 1
    notes: list[str] = field(default_factory=list)


def available_engines() -> dict[str, bool]:
    out = {"pdf-text-layer": False, "rapidocr": False, "tesseract": False}
    try:
        import pypdf  # noqa: F401
        out["pdf-text-layer"] = True
    except Exception:
        pass
    try:
        import rapidocr_onnxruntime  # noqa: F401
        out["rapidocr"] = True
    except Exception:
        pass
    try:
        import pytesseract  # noqa: F401
        out["tesseract"] = shutil.which("tesseract") is not None
    except Exception:
        pass
    return out


def _rapid():
    global _RAPID
    if _RAPID is None:
        from rapidocr_onnxruntime import RapidOCR
        _RAPID = RapidOCR()
    return _RAPID


def _rapid_text(img) -> tuple[str, float]:
    import numpy as np
    res, _ = _rapid()(np.array(img.convert("RGB")))
    if not res:
        return "", 0.0
    rows = []
    for box, txt, conf in res:
        ys = [p[1] for p in box]; xs = [p[0] for p in box]
        rows.append(dict(y=sum(ys) / 4, h=max(ys) - min(ys), x=min(xs), t=txt, c=float(conf)))
    rows.sort(key=lambda r: r["y"])
    lines, cur = [], []
    for r in rows:                                   # group boxes lying on the same visual line
        if cur and abs(r["y"] - sum(q["y"] for q in cur) / len(cur)) > 0.6 * max(r["h"], 1):
            lines.append(cur); cur = []
        cur.append(r)
    if cur:
        lines.append(cur)
    text = "\n".join("   ".join(q["t"] for q in sorted(l, key=lambda q: q["x"])) for l in lines)
    return text, sum(r["c"] for r in rows) / len(rows)


def _tess_text(img) -> str:
    import pytesseract
    return pytesseract.image_to_string(img.convert("L"))


def _pdf_images(data: bytes, dpi: int = 200):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    for page in pdf:
        yield page.render(scale=dpi / 72).to_pil()


_CACHE: dict = {}


def extract_text(name: str, data: bytes, prefer: str = "auto") -> OcrResult:
    key = (hashlib.md5(data).hexdigest(), prefer)
    if key not in _CACHE:
        _CACHE[key] = _extract_text(name, data, prefer)
    return _CACHE[key]


def _extract_text(name: str, data: bytes, prefer: str = "auto") -> OcrResult:
    """prefer: auto | rapidocr | tesseract  (applies to image / scanned-PDF input)."""
    from PIL import Image
    low = name.lower()
    notes: list[str] = []
    imgs = None
    pages = 1
    if low.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            rd = PdfReader(io.BytesIO(data))
            pages = len(rd.pages)
            txt = "\n".join((p.extract_text() or "") for p in rd.pages).strip()
            if len(txt) > 40:
                return OcrResult(txt, "pdf-text-layer", None, pages, ["Digital PDF - text layer read directly, no OCR needed."])
            notes.append("PDF has no usable text layer - treated as a scan and sent to OCR.")
        except Exception as e:                      # pragma: no cover
            notes.append(f"PDF text layer unreadable ({e}).")
        imgs = list(_pdf_images(data))
    else:
        imgs = [Image.open(io.BytesIO(data))]
    eng = available_engines()
    order = [e for e in (["rapidocr", "tesseract"] if prefer in ("auto", "rapidocr") else ["tesseract", "rapidocr"]) if eng[e]]
    if not order:
        raise RuntimeError("No OCR engine installed. Run: pip install rapidocr-onnxruntime  (or install Tesseract).")
    for e in order:
        try:
            texts, confs = [], []
            for im in imgs:
                if e == "rapidocr":
                    t, c = _rapid_text(im)
                    confs.append(c)
                else:
                    t = _tess_text(im)
                texts.append(t)
            text = "\n".join(texts).strip()
            if len(text) > 20:
                return OcrResult(text, e, (sum(confs) / len(confs)) if confs else None, len(imgs), notes)
            notes.append(f"{e} returned too little text.")
        except Exception as ex:
            notes.append(f"{e} failed: {ex}")
    return OcrResult("", "none", None, len(imgs), notes + ["No OCR engine could read this document."])
