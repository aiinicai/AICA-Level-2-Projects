"""OCR path: image clean-up, orientation handling and a swappable OCR engine.

``OcrEngine`` is the interface; ``RapidOcrEngine`` is the default implementation. The
model is loaded lazily and only once per process. No GUI imports.
"""
from __future__ import annotations

import logging
import math
import re
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from .models import Word


@dataclass
class OcrWord:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    conf: float


class OcrEngine(ABC):
    """Swap implementations without touching the pipeline."""

    name = "abstract"

    @abstractmethod
    def recognize(self, image: np.ndarray) -> list[OcrWord]:
        """image: BGR or gray uint8. Returns word boxes in pixel coordinates."""


class RapidOcrEngine(OcrEngine):
    name = "rapidocr"
    _lock = threading.Lock()
    _engine = None

    def _get(self):
        with RapidOcrEngine._lock:
            if RapidOcrEngine._engine is None:
                logging.getLogger("RapidOCR").setLevel(logging.ERROR)
                from rapidocr import RapidOCR  # imported lazily: heavy

                RapidOcrEngine._engine = RapidOCR(params={"Global.log_level": "error"})
                logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        return RapidOcrEngine._engine

    def recognize(self, image: np.ndarray) -> list[OcrWord]:
        eng = self._get()
        if image.ndim == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        with RapidOcrEngine._lock:  # onnxruntime sessions are shared: serialise calls
            res = eng(image, return_word_box=True)
        words: list[OcrWord] = []
        wr = getattr(res, "word_results", None)
        if wr:
            for line in wr:
                for txt, conf, box in line:
                    xs = [p[0] for p in box]
                    ys = [p[1] for p in box]
                    t = str(txt).strip()
                    if t:
                        words.append(OcrWord(t, float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)), float(conf)))
        elif getattr(res, "txts", None):
            for txt, conf, box in zip(res.txts, res.scores, res.boxes):
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                words.extend(_split_line(str(txt), float(conf), min(xs), min(ys), max(xs), max(ys)))
        return words


def _split_line(text: str, conf: float, x0: float, y0: float, x1: float, y1: float) -> list[OcrWord]:
    """Fallback: split a line box into words, apportioning x-extent by character count."""
    toks = text.split()
    if not toks:
        return []
    total = sum(len(t) for t in toks) + (len(toks) - 1)
    out, cx = [], x0
    for t in toks:
        w = (x1 - x0) * len(t) / total
        out.append(OcrWord(t, cx, y0, cx + w, y1, conf))
        cx += w + (x1 - x0) / total
    return out


_ENGINE: Optional[OcrEngine] = None


def get_engine() -> OcrEngine:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = RapidOcrEngine()
    return _ENGINE


def set_engine(engine: OcrEngine) -> None:
    global _ENGINE
    _ENGINE = engine


# ---------------------------------------------------------------------------------------------
# Image clean-up
# ---------------------------------------------------------------------------------------------

def to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 3:
        return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    return img


def estimate_skew(gray: np.ndarray) -> float:
    """Skew angle in degrees (positive = text rotated counter-clockwise), within +-15."""
    h, w = gray.shape[:2]
    scale = 1000.0 / max(h, w)
    small = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, bw = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    best, best_score = 0.0, -1.0
    ys, xs = np.nonzero(bw)
    if len(xs) < 200:
        return 0.0
    # projection-profile search: sharpest row histogram wins
    pts = np.column_stack([xs, ys]).astype(np.float32)
    cx, cy = bw.shape[1] / 2.0, bw.shape[0] / 2.0
    for coarse in (np.arange(-15, 15.01, 1.0),):
        for a in coarse:
            r = math.radians(a)
            y_rot = (pts[:, 0] - cx) * math.sin(r) + (pts[:, 1] - cy) * math.cos(r)
            hist, _ = np.histogram(y_rot, bins=int(bw.shape[0] / 2))
            score = float(np.sum(np.diff(hist) ** 2))
            if score > best_score:
                best, best_score = float(a), score
    for a in np.arange(best - 1.0, best + 1.01, 0.1):
        r = math.radians(a)
        y_rot = (pts[:, 0] - cx) * math.sin(r) + (pts[:, 1] - cy) * math.cos(r)
        hist, _ = np.histogram(y_rot, bins=int(bw.shape[0] / 2))
        score = float(np.sum(np.diff(hist) ** 2))
        if score > best_score:
            best, best_score = float(a), score
    return best


def rotate_image(img: np.ndarray, angle: float, fill: int = 255) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=fill)


def rotate_90s(img: np.ndarray, degrees: int) -> np.ndarray:
    degrees %= 360
    if degrees == 0:
        return img
    code = {90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_CLOCKWISE}[degrees]
    return cv2.rotate(img, code)


def clean_image(rgb: np.ndarray, deskew: bool = True) -> tuple[np.ndarray, float]:
    """grayscale -> deskew -> denoise -> adaptive contrast. Returns (gray image, skew degrees)."""
    gray = to_gray(rgb)
    skew = 0.0
    if deskew:
        skew = estimate_skew(gray)
        if abs(skew) >= 0.3:
            gray = rotate_image(gray, -skew)
            # note: sign chosen so that the corrected image has horizontal text lines
    gray = cv2.medianBlur(gray, 3)                                     # salt-and-pepper noise
    gray = cv2.fastNlMeansDenoising(gray, None, h=6, templateWindowSize=5, searchWindowSize=15) if gray.size < 2_500_000 else cv2.GaussianBlur(gray, (3, 3), 0)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))        # adaptive contrast
    gray = clahe.apply(gray)
    return gray, skew


_HEADER_KW = {"patient", "name", "age", "sex", "gender", "collected", "reported", "registered", "registration", "test", "investigation",
              "result", "unit", "units", "reference", "range", "laboratory", "diagnostics", "labs", "uhid", "referred", "ref", "sample"}
_FOOTER_KW = {"page", "end", "pathologist", "consultant", "correlation", "signature", "pathology", "relate", "tested"}


def _transform_center(w: OcrWord, W: int, H: int, rot: int) -> tuple[float, float, float, float]:
    """Centre (normalised) and box size after rotating the image by *rot* degrees (see rotate_90s)."""
    cx, cy = (w.x0 + w.x1) / 2.0, (w.y0 + w.y1) / 2.0
    bw, bh = w.x1 - w.x0, w.y1 - w.y0
    if rot == 0:
        return cx / W, cy / H, bw, bh
    if rot == 180:
        return 1 - cx / W, 1 - cy / H, bw, bh
    if rot == 90:      # counter-clockwise
        return cy / H, 1 - cx / W, bh, bw
    return 1 - cy / H, cx / W, bh, bw        # 270: clockwise


def upright_score(words: list[OcrWord], W: int, H: int, rot: int) -> float:
    """Header words belong near the top and footer words near the bottom of an upright page."""
    s = 0.0
    for w in words:
        t = re.sub(r"[^a-z]", "", w.text.lower())
        if not t:
            continue
        nx, ny, bw, bh = _transform_center(w, W, H, rot)
        if t in _HEADER_KW:
            s += 1.0 if ny < 0.38 else (-1.0 if ny > 0.7 else 0.0)
        elif t in _FOOTER_KW:
            s += 1.0 if ny > 0.8 else (-1.0 if ny < 0.3 else 0.0)
        if len(t) >= 3 and bh > 1.5 * bw:
            s -= 0.15                       # vertical text is a sign of a sideways page
    return s


def tall_ratio(words: list[OcrWord]) -> float:
    cand = [w for w in words if len(w.text) >= 3]
    if not cand:
        return 0.0
    return sum(1 for w in cand if (w.y1 - w.y0) > 1.3 * (w.x1 - w.x0)) / len(cand)


@dataclass
class OcrPageResult:
    words: list[Word]
    mean_conf: float
    rotation: int
    skew: float
    image: np.ndarray            # the processed image that boxes refer to (gray)
    width_pt: float
    height_pt: float


def ocr_page(rgb_pil, page_index: int, dpi: int = 300, engine: Optional[OcrEngine] = None,
             orientation_conf_floor: float = 0.80) -> OcrPageResult:
    """Clean, OCR and (when orientation looks wrong) retry at 90/180/270 degrees."""
    engine = engine or get_engine()
    rgb = np.asarray(rgb_pil)

    def attempt(rot: int):
        img = rotate_90s(rgb, rot)
        proc, skew = clean_image(img)
        ws = engine.recognize(proc)
        return rot, skew, proc, ws

    first = attempt(0)
    rot, skew, proc, ows = first
    H0, W0 = proc.shape[:2]
    # Orientation: RapidOCR reads rotated text with high confidence, so confidence is no signal.
    # Use geometry (vertical boxes => sideways page) and where header/footer words sit.
    sideways = tall_ratio(ows) > 0.35
    candidates = (90, 270) if sideways else (0, 180)
    scores = {r: upright_score(ows, W0, H0, r) for r in candidates}
    best_rot = max(candidates, key=lambda r: (scores[r], r == candidates[0]))
    if best_rot != 0 and (scores[best_rot] > scores.get(0, -1e9) or sideways):
        rot, skew, proc, ows = attempt(best_rot)
    h_px, w_px = proc.shape[:2]
    k = 72.0 / dpi
    words = [Word(w.text, w.x0 * k, w.x1 * k, w.y0 * k, w.y1 * k, w.conf, page_index) for w in ows]
    mean = (sum(w.conf for w in ows) / len(ows)) if ows else 0.0
    return OcrPageResult(words, mean, rot, skew, proc, w_px * k, h_px * k)

