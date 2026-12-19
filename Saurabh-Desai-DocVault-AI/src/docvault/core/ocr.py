"""Optional offline OCR using a locally installed Tesseract executable.

If Tesseract is not installed the application continues to work; image documents are then
inventoried and hashed but their content is marked as 'OCR unavailable'.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

COMMON_LOCATIONS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


class OcrEngine:
    def __init__(self, configured_path: str = ""):
        self.path: str | None = None
        self.version: str | None = None
        self.error: str | None = None
        self.detect(configured_path)

    def detect(self, configured_path: str = "") -> bool:
        candidates = []
        if configured_path:
            candidates.append(configured_path)
        found = shutil.which("tesseract")
        if found:
            candidates.append(found)
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(str(Path(local) / "Programs" / "Tesseract-OCR" / "tesseract.exe"))
        candidates += COMMON_LOCATIONS
        self.path, self.version, self.error = None, None, "Tesseract OCR executable not found"
        for c in candidates:
            if c and Path(c).is_file():
                try:
                    out = subprocess.run([c, "--version"], capture_output=True, text=True, timeout=10,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    first = (out.stdout or out.stderr).splitlines()[0] if (out.stdout or out.stderr) else ""
                    self.path, self.version, self.error = c, first.strip(), None
                    return True
                except Exception as exc:  # pragma: no cover - environment specific
                    self.error = f"Tesseract found but could not run: {exc}"
        return False

    @property
    def available(self) -> bool:
        return self.path is not None

    def status_text(self) -> str:
        if self.available:
            return f"Available ({self.version or 'Tesseract'})"
        return "Not installed – OCR disabled (images are inventoried without text)"

    def image_to_text(self, image) -> str:
        if not self.available:
            raise RuntimeError("OCR is not available")
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = self.path
        return pytesseract.image_to_string(image, timeout=120)
