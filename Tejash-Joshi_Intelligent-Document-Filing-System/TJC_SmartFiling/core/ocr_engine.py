"""Offline OCR via Tesseract with OpenCV pre-processing. Degrades gracefully when Tesseract is absent."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from utils.logging_utils import get_logger
from utils.paths import resource_dir

log = get_logger("ocr")

_CANDIDATE_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


def find_tesseract() -> str | None:
    bundled = resource_dir() / "vendor" / "tesseract" / "tesseract.exe"
    local = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe"
    for p in (bundled, local):
        if p.exists():
            return str(p)
    w = shutil.which("tesseract")
    if w:
        return w
    for p in _CANDIDATE_PATHS:
        if Path(p).exists():
            return p
    return None


def word_key(w: str) -> str:
    """Normalised form of a word for confidence look-ups (upper case, edge punctuation removed)."""
    return w.strip(" .,:;|()[]{}'\"").upper()


def find_tessdata(exe: str | None) -> Path | None:
    """Language data folder. Prefer the high-accuracy data kept in the app's data folder (English, Hindi,
    Gujarati, orientation), then data bundled with the app, then the data installed with Tesseract."""
    from utils.paths import data_dir
    for d in (data_dir() / "tessdata", resource_dir() / "vendor" / "tessdata",
              Path(exe).parent / "tessdata" if exe else None):
        if d is not None and (d / "eng.traineddata").exists():
            return d
    return None


class OCRUnavailable(RuntimeError):
    pass


class OCREngine:
    def __init__(self, languages: list[str] | None = None):
        self.languages = languages or ["eng"]
        self.exe = find_tesseract()
        self._langs_cache: list[str] | None = None
        if self.exe:
            try:
                import pytesseract
                pytesseract.pytesseract.tesseract_cmd = self.exe
                tessdata = find_tessdata(self.exe)
                if tessdata:
                    os.environ["TESSDATA_PREFIX"] = str(tessdata)
            except ImportError:
                self.exe = None

    def available(self) -> bool:
        return bool(self.exe)

    def installed_languages(self) -> list[str]:
        if not self.exe:
            return []
        if self._langs_cache is None:
            try:
                out = subprocess.run([self.exe, "--list-langs"], capture_output=True, text=True, timeout=20,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
                self._langs_cache = [l.strip() for l in out.splitlines()[1:] if l.strip() and l.strip() != "osd"]
            except Exception:
                self._langs_cache = []
        return self._langs_cache

    def status(self) -> dict:
        return {"available": self.available(), "path": self.exe or "", "languages": self.installed_languages(),
                "wanted": self.languages}

    def _lang_string(self) -> str:
        have = set(self.installed_languages())
        langs = [l for l in self.languages if not have or l in have] or ["eng"]
        return "+".join(langs)

    # ---- pre-processing -------------------------------------------------
    @staticmethod
    def preprocess(img):
        """img: numpy BGR/gray array. Returns binarised, de-skewed grayscale."""
        import cv2
        import numpy as np
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        h, w = g.shape[:2]
        if max(h, w) < 1600:  # resolution adjustment (upscale small scans)
            s = 1600 / max(h, w)
            g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        g = cv2.fastNlMeansDenoising(g, None, 10, 7, 21)  # noise removal
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        g = clahe.apply(g)  # contrast enhancement
        bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        # skew correction
        coords = np.column_stack(np.where(bw < 128))
        if len(coords) > 500:
            angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
            angle = -(90 + angle) if angle < -45 else -angle
            if 0.3 < abs(angle) < 15:
                M = cv2.getRotationMatrix2D((bw.shape[1] / 2, bw.shape[0] / 2), angle, 1.0)
                bw = cv2.warpAffine(bw, M, (bw.shape[1], bw.shape[0]), flags=cv2.INTER_CUBIC,
                                    borderMode=cv2.BORDER_REPLICATE)
        return bw

    def _fix_orientation(self, img):
        """Automatic orientation detection with Tesseract OSD; returns rotated image."""
        import cv2
        import pytesseract
        try:
            osd = pytesseract.image_to_osd(img, output_type=pytesseract.Output.DICT, config="--psm 0")
            rot = int(osd.get("rotate", 0))
            conf = float(osd.get("orientation_conf", 0))
            if rot and conf > 2.0:
                code = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(rot)
                if code is not None:
                    return cv2.rotate(img, code)
        except Exception:
            pass
        return img

    last_confidence: float = 0.0

    @staticmethod
    def _upscale_gray(img):
        """Grayscale, upscaled so small print (phone photos, low-dpi scans) is ~30 px high for Tesseract."""
        import cv2
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        long_side = max(g.shape[:2])
        if long_side < 3000:
            s = min(3.0, 3000 / long_side)
            g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        return g

    @staticmethod
    def _flatten_background(g):
        """Remove shadows / uneven lighting of phone photos (background division)."""
        import cv2
        d = cv2.fastNlMeansDenoising(g, None, 5, 7, 21)
        k = max(31, (min(g.shape[:2]) // 40) | 1)
        return cv2.divide(d, cv2.medianBlur(d, k), scale=255)

    def _run(self, img, psm: int):
        import pytesseract
        d = pytesseract.image_to_data(img, lang=self._lang_string(), config=f"--oem 1 --psm {psm}",
                                      output_type=pytesseract.Output.DICT)
        confs, lines, word_conf = [], {}, {}
        for i, w in enumerate(d["text"]):
            if not w.strip():
                continue
            c = float(d["conf"][i])
            if c >= 0:
                confs.append(c)
                k = word_key(w)
                if k:
                    word_conf[k] = max(word_conf.get(k, 0.0), c)
            key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
            lines.setdefault(key, []).append(w)
        text = "\n".join(" ".join(ws) for _k, ws in sorted(lines.items()))
        return text, (sum(confs) / len(confs) if confs else 0.0), word_conf

    # Every pass of the last page read: [(text, mean confidence, {word: confidence})]. Used to decide which
    # individual values (date, invoice number, names) were read reliably enough to be put into a filename.
    last_passes: list = []

    def ocr_array(self, img) -> str:
        """OCR one page. Reads the plain upscaled image (automatic layout); if that reads poorly, also a
        shadow-flattened version and a single-block layout, and keeps the most confident text. All passes are
        kept in last_passes. GSTINs are repaired with their check character."""
        if not self.exe:
            raise OCRUnavailable("Tesseract OCR is not installed")
        from utils.validation_utils import repair_ocr_identifiers
        g = self._fix_orientation(self._upscale_gray(img))
        passes = [self._run(g, 3)]
        if passes[0][1] < 80:
            passes.append(self._run(self._flatten_background(g), 6))
            passes.append(self._run(g, 6))
        out = []
        for text, conf, wc in passes:
            fixed = repair_ocr_identifiers(text)
            for tok in set(fixed.split()) - set(text.split()):
                wc[word_key(tok)] = 100.0        # verified by the GSTIN check character
            out.append((fixed, conf, wc))
        self.last_passes = out
        best = max(out, key=lambda p: p[1])
        self.last_confidence = best[1]
        return best[0]

    def ocr_image_file(self, path: Path) -> str:
        import cv2
        import numpy as np
        data = np.fromfile(str(path), dtype=np.uint8)  # handles unicode paths on Windows
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if img is None:
            from PIL import Image
            img = np.array(Image.open(path).convert("RGB"))[:, :, ::-1]
        return self.ocr_array(img)

    def ocr_pixmap(self, pix) -> str:
        import numpy as np
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        if pix.n == 4:
            arr = arr[:, :, :3]
        if pix.n >= 3:
            arr = arr[:, :, ::-1].copy()
        return self.ocr_array(arr)
