# PyInstaller spec - builds dist\TJC_SmartFiling\TJC_SmartFiling.exe (one-folder build, no Python needed on target)
# Run from the project root:  .venv\Scripts\pyinstaller installer\TJC_SmartFiling.spec --noconfirm
import os
from pathlib import Path

ROOT = Path(SPECPATH).parent
datas = [
    (str(ROOT / "config"), "config"),
    (str(ROOT / "database" / "migrations"), "database/migrations"),
    (str(ROOT / "assets"), "assets"),
]
# Bundle Tesseract (portable copy placed in vendor\tesseract by installer\fetch_tesseract.ps1), if present
tess = ROOT / "vendor" / "tesseract"
if (tess / "tesseract.exe").exists():
    datas.append((str(tess), "vendor/tesseract"))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=["openpyxl.cell._writer", "xlrd", "docx", "rapidfuzz.fuzz", "watchdog.observers.read_directory_changes"],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)
icon = ROOT / "assets" / "app.ico"
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="TJC_SmartFiling", console=False,
          icon=str(icon) if icon.exists() else None, version=None)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="TJC_SmartFiling")
