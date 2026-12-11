"""Read text from receipts on the local machine."""
from __future__ import annotations

import io
import logging
import threading
from pathlib import Path

log = logging.getLogger("expensezest.ai")
_engine = None
_engine_lock = threading.Lock()
_engine_error: str | None = None


def _ocr_engine():
    """Load the on-device OCR engine once (RapidOCR with ONNX Runtime)."""
    global _engine, _engine_error
    if _engine is not None or _engine_error is not None:
        return _engine
    with _engine_lock:
        if _engine is None and _engine_error is None:
            try:
                from rapidocr import RapidOCR
                _engine = RapidOCR()
            except Exception as exc:  # noqa: BLE001 - OCR is optional; reading falls back to PDF text
                _engine_error = str(exc)
                log.warning("OCR engine unavailable: %s", exc)
    return _engine


def ocr_status() -> dict:
    eng = _ocr_engine()
    return {"available": eng is not None, "error": _engine_error}


def ocr_image(data: bytes) -> str:
    eng = _ocr_engine()
    if eng is None:
        return ""
    try:
        result = eng(data)
    except Exception as exc:  # noqa: BLE001
        log.warning("OCR failed: %s", exc)
        return ""
    txts = getattr(result, "txts", None)
    if not txts:
        return ""
    # Rebuild lines: RapidOCR returns text boxes; group boxes that sit on the same row
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) != len(txts):
        return "\n".join(txts)
    items = []
    for box, txt in zip(boxes, txts):
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append((sum(ys) / len(ys), min(xs), max(ys) - min(ys), txt))
    items.sort()
    lines: list[list] = []
    for y, x, h, txt in items:
        if lines and abs(lines[-1][0] - y) < max(h * 0.6, 6):
            lines[-1][1].append((x, txt))
        else:
            lines.append([y, [(x, txt)]])
    return "\n".join(" ".join(t for _, t in sorted(parts)) for _, parts in lines)


def read_text(path: Path, content_type: str) -> str:
    """Return the receipt's text. PDFs use their text layer; scanned pages and images use OCR."""
    data = path.read_bytes()
    if content_type == "application/pdf":
        text = ""
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            pages = reader.pages[:5]
            text = "\n".join((p.extract_text() or "") for p in pages)
            if len(text.strip()) < 25:  # scanned PDF: OCR the embedded page images
                chunks = []
                for page in pages:
                    for img in getattr(page, "images", [])[:3]:
                        chunks.append(ocr_image(img.data))
                text = "\n".join(c for c in chunks if c)
        except Exception as exc:  # noqa: BLE001
            log.warning("PDF read failed: %s", exc)
        return text.strip()
    if content_type in ("image/jpeg", "image/png"):
        return ocr_image(data).strip()
    return ""
