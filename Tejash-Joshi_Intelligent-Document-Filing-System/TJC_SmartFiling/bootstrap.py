"""One-click setup and launch for TJC SmartFiling (development/office deployment without the installer).

Uses only the Python standard library. Steps:
  1. check Python version            5. configure OCR language data
  2. create isolated environment      6. initialise database and settings
  3. install missing pinned packages  7. health check
  4. configure Tesseract OCR          8. launch the application
Offline: put wheels in ./wheels (see installer/build_offline_package.ps1) and they are used instead of the internet.
Never uploads anything; pip contacts only the official Python Package Index when no ./wheels folder exists.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VPY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
VPYW = VENV / ("Scripts/pythonw.exe" if os.name == "nt" else "bin/python")
REQ = ROOT / "requirements.txt"
WHEELS = ROOT / "wheels"
VENDOR = ROOT / "vendor"
STAMP = VENV / ".requirements.sha256"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MIN_PY, MAX_PY = (3, 10), (3, 13)


class SetupError(Exception):
    pass


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, creationflags=NOWIN, **kw)
    if r.returncode != 0:
        raise SetupError((r.stderr or r.stdout or "").strip()[-1500:])
    return r.stdout


def tesseract_dir() -> Path | None:
    cands = [ROOT / "vendor" / "tesseract", Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR",
             Path(r"C:\Program Files\Tesseract-OCR"), Path(r"C:\Program Files (x86)\Tesseract-OCR")]
    for c in cands:
        if (c / "tesseract.exe").exists():
            return c
    w = shutil.which("tesseract")
    return Path(w).parent if w else None


def step_python(log):
    v = sys.version_info[:2]
    if not (MIN_PY <= v <= MAX_PY):
        raise SetupError(f"Python {v[0]}.{v[1]} found; 3.10 to 3.13 is required. Install Python 3.12 or use TJC_SmartFiling_Setup.exe.")
    log(f"Python {sys.version.split()[0]} OK")


def step_venv(log):
    if VPY.exists():
        log("Application environment found")
        return
    log("Creating isolated application environment…")
    run([sys.executable, "-m", "venv", VENV])


def step_packages(log):
    want = sha256(REQ)
    if STAMP.exists() and STAMP.read_text().strip() == want:
        # verify quickly that imports still work
        try:
            run([VPY, "-c", "import PySide6, fitz, openpyxl, rapidfuzz, docx, xlrd, watchdog, cv2, PIL, dateutil, pytesseract"])
            log("All components already installed")
            return
        except SetupError:
            log("Some components are damaged; repairing…")
    cmd = [VPY, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "-r", REQ]
    if WHEELS.is_dir() and any(WHEELS.glob("*.whl")):
        cmd += ["--no-index", "--find-links", WHEELS]
        log("Installing components from the offline package…")
    else:
        log("Installing components from the official Python Package Index (one time)…")
    run(cmd, timeout=1800)
    STAMP.write_text(want)
    log("Components installed")


def step_tesseract(log):
    d = tesseract_dir()
    if d:
        log(f"OCR engine found: {d}")
        return
    inst = next(iter(sorted(VENDOR.glob("tesseract*-setup*.exe"))), None) if VENDOR.exists() else None
    if inst:
        expected = inst.with_suffix(".sha256")
        if not expected.exists() or expected.read_text().split()[0].lower() != sha256(inst):
            raise SetupError(f"The bundled OCR installer {inst.name} failed its integrity check (missing or wrong .sha256 file).")
        target = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR"
        log("Installing the offline OCR engine (no administrator rights needed)…")
        run([inst, "/S", f"/D={target}"], timeout=900)
        if (target / "tesseract.exe").exists():
            log("OCR engine installed")
            return
    log("OCR engine not available — text PDFs, Excel and Word work; scanned documents go to the Exception Centre. "
        "See documentation/TROUBLESHOOTING.md to add OCR.")


def step_langs(log):
    d = tesseract_dir()
    src = VENDOR / "tessdata"
    if not d or not src.is_dir():
        return
    dst = d / "tessdata"
    for f in src.glob("*.traineddata"):
        if not (dst / f.name).exists():
            try:
                shutil.copy2(f, dst / f.name)
                log(f"OCR language installed: {f.stem}")
            except OSError:
                log(f"Could not copy OCR language {f.stem} (no permission for {dst})")


def step_database(log):
    log("Initialising database and settings…")
    run([VPY, "-c", "import sys; sys.path.insert(0, r'%s'); from database.database_manager import Database; "
                    "from utils.paths import default_reports_dir; db=Database(); print(db.schema_version()); "
                    "default_reports_dir().mkdir(parents=True, exist_ok=True)" % ROOT])


def step_health(log):
    out = run([VPY, "-c", "import sys; sys.path.insert(0, r'%s'); from database.database_manager import Database; "
                          "from core.ocr_engine import OCREngine; db=Database(); "
                          "print('db', db.integrity_ok()); print('ocr', OCREngine().available())" % ROOT])
    if "db True" not in out:
        raise SetupError("Database integrity check failed")
    log("Health check passed" + ("" if "ocr True" in out else " (OCR not installed)"))


STEPS = [("Checking system requirements", step_python), ("Preparing application environment", step_venv),
         ("Installing missing components", step_packages), ("Configuring OCR engine", step_tesseract),
         ("Installing OCR languages", step_langs), ("Initialising database", step_database),
         ("Verifying installation", step_health)]


def launch():
    exe = VPYW if VPYW.exists() else VPY
    subprocess.Popen([str(exe), str(ROOT / "main.py")], cwd=str(ROOT), creationflags=NOWIN)


def run_console():
    for title, fn in STEPS:
        print(f"== {title}")
        fn(print)
    print("Application ready")


def run_gui():
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("TJC SmartFiling — Setup")
    root.geometry("560x330")
    root.configure(bg="white")
    tk.Label(root, text="TJC SmartFiling", font=("Segoe UI", 16, "bold"), fg="#1F3A68", bg="white").pack(pady=(16, 2))
    stage = tk.Label(root, text="Starting…", font=("Segoe UI", 10), bg="white")
    stage.pack()
    bar = ttk.Progressbar(root, length=480, maximum=len(STEPS) + 1)
    bar.pack(pady=10)
    box = tk.Text(root, height=8, width=70, font=("Consolas", 8), relief="flat", bg="#F4F6FA")
    box.pack(padx=16)
    btns = tk.Frame(root, bg="white")
    btns.pack(pady=8)
    state = {"ok": False}

    def log(msg):
        root.after(0, lambda: (box.insert("end", msg + "\n"), box.see("end")))

    def work():
        try:
            for i, (title, fn) in enumerate(STEPS):
                root.after(0, lambda t=title, i=i: (stage.config(text=t + "…"), bar.config(value=i)))
                fn(log)
            root.after(0, lambda: (stage.config(text="Application ready", fg="#2E7D32"), bar.config(value=len(STEPS) + 1)))
            state["ok"] = True
            root.after(600, lambda: (launch(), root.destroy()))
        except Exception as e:
            msg = str(e) if isinstance(e, SetupError) else traceback.format_exc(limit=3)
            log("ERROR: " + msg)
            root.after(0, lambda: (stage.config(text="Setup could not finish. Check the internet connection or the offline "
                                                     "package, then press Retry.", fg="#C62828"), retry.pack(side="left", padx=6)))

    def start():
        retry.pack_forget()
        stage.config(fg="black")
        threading.Thread(target=work, daemon=True).start()
    retry = tk.Button(btns, text="Retry", command=start, width=12)
    tk.Button(btns, text="Close", command=root.destroy, width=12).pack(side="right", padx=6)
    start()
    root.mainloop()


if __name__ == "__main__":
    if "--console" in sys.argv:
        run_console()
        if "--no-launch" not in sys.argv:
            launch()
    else:
        try:
            run_gui()
        except ImportError:  # no tkinter
            run_console()
            launch()
