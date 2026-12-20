"""
Portal helper.

Opens the income-tax e-filing portal in the CA's own normal browser (a new tab
in Chrome / Edge / Firefox, whatever is the default) and watches the Downloads
folder. The CA logs in as usual, typing the PAN, password and OTP into the
portal, and downloads the ITR JSON / ITR-V and the intimation. Every new .json,
.pdf or .zip file that appears in the Downloads folder after the helper was
started is read into memory and handed to the Upload documents screen.

The app never sees the portal password or OTP, and nothing is automated inside
the portal. (The portal refuses automated browsers, so the helper does not use
one.) Files in the Downloads folder are left where they are.
"""
from __future__ import annotations

import io
import os
import threading
import time
import webbrowser
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

LOGIN_URL = "https://eportal.incometax.gov.in/iec/foservices/#/login"
WATCH_SUFFIXES = (".json", ".pdf", ".zip")
PARTIAL_SUFFIXES = (".crdownload", ".part", ".tmp", ".partial")
WATCH_MINUTES = 30


def default_downloads_folder() -> Path:
    """The user's Downloads folder (Windows, macOS and Linux)."""
    if os.name == "nt":
        try:
            import winreg
            key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                return Path(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
        except Exception:
            pass
    return Path.home() / "Downloads"


def unpack(name: str, data: bytes) -> List[Tuple[str, bytes]]:
    """Return the JSON / PDF files inside a download (unzipping a .zip)."""
    if name.lower().endswith(".zip"):
        out = []
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.lower().endswith((".json", ".pdf")):
                    out.append((os.path.basename(n), z.read(n)))
        return out
    return [(name, data)]


@dataclass
class PortalSession:
    status: str = "Not started"
    running: bool = False
    folder: str = ""
    files: List[Tuple[str, bytes]] = field(default_factory=list)
    error: str = ""
    _stop: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _thread: Optional[threading.Thread] = None

    # -------------------------------------------------------------- public
    def start(self, folder: Optional[str] = None, open_browser: bool = True,
              url: str = LOGIN_URL, poll_s: float = 1.0) -> None:
        if self.running:
            return
        path = Path(folder) if folder else default_downloads_folder()
        if not path.is_dir():
            self.error = f"Downloads folder not found: {path}"
            return
        self.folder, self.error = str(path), ""
        self._stop.clear()
        self.running = True
        started = time.time()
        if open_browser:
            webbrowser.open_new_tab(url)
        self.status = ("Portal opened in your browser. Log in, then download the JSON / ITR-V and the "
                       f"intimation. Watching {path} for new files.")
        self._thread = threading.Thread(target=self._watch, args=(path, started, poll_s), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def take_files(self) -> List[Tuple[str, bytes]]:
        with self._lock:
            out, self.files = self.files, []
        return out

    # -------------------------------------------------------------- worker
    def _add(self, name: str, data: bytes) -> None:
        try:
            items = unpack(name, data)
        except zipfile.BadZipFile:
            return
        with self._lock:
            self.files.extend(items)
        self.status = f"Caught download: {name}"

    def _watch(self, folder: Path, started: float, poll_s: float) -> None:
        seen: Dict[str, float] = {}
        sizes: Dict[str, int] = {}
        deadline = started + WATCH_MINUTES * 60
        try:
            while not self._stop.is_set() and time.time() < deadline:
                for p in folder.iterdir():
                    low = p.name.lower()
                    if not p.is_file() or low.endswith(PARTIAL_SUFFIXES) or not low.endswith(WATCH_SUFFIXES):
                        continue
                    st = p.stat()
                    if st.st_mtime < started - 2 or seen.get(p.name) == st.st_mtime:
                        continue
                    # Wait until the size stops changing (download finished).
                    if sizes.get(p.name) != st.st_size:
                        sizes[p.name] = st.st_size
                        continue
                    seen[p.name] = st.st_mtime
                    self._add(p.name, p.read_bytes())
                self._stop.wait(poll_s)
            if self._stop.is_set():
                self.status = "Stopped watching the Downloads folder."
            else:
                self.status = f"Stopped watching after {WATCH_MINUTES} minutes."
        except Exception as e:
            self.error = str(e)
        finally:
            self.running = False


def classify(files: List[Tuple[str, bytes]], passwords) -> Tuple[Optional[Tuple[str, bytes]], Optional[Tuple[str, bytes]]]:
    """Pick the filed return (JSON preferred, else ITR-V) and the intimation from downloads.
    The newest file of each kind wins."""
    from .importers import PdfPasswordError, pdf_text

    filed_json = filed_itrv = intimation = None
    for name, data in files:
        low = name.lower()
        if low.endswith(".json"):
            filed_json = (name, data)
        elif low.endswith(".pdf"):
            try:
                text = pdf_text(data, list(passwords)).lower()
            except PdfPasswordError:
                raise
            except Exception:
                continue
            if "intimation" in text:
                intimation = (name, data)
            elif "acknowledgement" in text or "itr-v" in text:
                filed_itrv = (name, data)
    return (filed_json or filed_itrv), intimation
