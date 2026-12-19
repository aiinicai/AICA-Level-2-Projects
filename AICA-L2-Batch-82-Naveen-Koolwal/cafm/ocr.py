"""Tesseract OCR with image preprocessing."""
from __future__ import annotations
import os, shutil
from pathlib import Path

_COMMON = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
           str(Path.home() / "AppData/Local/Programs/Tesseract-OCR/tesseract.exe")]
_cache: dict = {}


def find_tesseract(cfg_ocr: dict) -> str | None:
    key = cfg_ocr.get("tesseract_cmd", "")
    if key in _cache:
        return _cache[key]
    cands = [cfg_ocr.get("tesseract_cmd"), os.environ.get("TESSERACT_CMD"), shutil.which("tesseract"), *_COMMON]
    found = next((c for c in cands if c and Path(c).exists()), None)
    _cache[key] = found
    return found


def preprocess(img):
    """Grayscale -> upscale small -> denoise -> autocontrast -> Otsu binarise."""
    from PIL import ImageOps, ImageFilter
    g = ImageOps.grayscale(img)
    if max(g.size) < 1600:
        f = 1600 / max(g.size)
        g = g.resize((int(g.width * f), int(g.height * f)))
    g = g.filter(ImageFilter.MedianFilter(3))
    g = ImageOps.autocontrast(g, cutoff=1)
    hist = g.histogram()
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    wb = sb = 0.0
    best, thr = -1.0, 128
    for t in range(256):
        wb += hist[t]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += t * hist[t]
        mb, mf = sb / wb, (sum_all - sb) / wf
        var = wb * wf * (mb - mf) ** 2
        if var > best:
            best, thr = var, t
    return g.point(lambda p: 255 if p > thr else 0)


def ocr_image(img, cfg_ocr: dict) -> tuple[str, float | None, str | None]:
    """Return (text, mean_confidence 0-100, error)."""
    cmd = find_tesseract(cfg_ocr)
    if not cmd:
        return "", None, "tesseract_not_found"
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = cmd
        pre = preprocess(img)
        data = pytesseract.image_to_data(pre, lang=cfg_ocr.get("lang", "eng"), config="--psm 6",
                                         output_type=pytesseract.Output.DICT, timeout=120)
        words, confs = [], []
        for t, c in zip(data["text"], data["conf"]):
            try:
                c = float(c)
            except ValueError:
                continue
            if t.strip() and c >= 0:
                words.append(t)
                confs.append(c)
        # rebuild lines for regex friendliness
        text = pytesseract.image_to_string(pre, lang=cfg_ocr.get("lang", "eng"), config="--psm 6", timeout=120)
        return text, (sum(confs) / len(confs) if confs else 0.0), None
    except Exception as e:  # noqa: BLE001
        return "", None, f"ocr_error:{e}"
