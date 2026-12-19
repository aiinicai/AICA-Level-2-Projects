# PyInstaller spec.  Build with:  pyinstaller --noconfirm --clean CAFileManager.spec
# Set CAFM_ONEFILE=1 to produce a single-file exe instead of a folder.
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

onefile = os.environ.get("CAFM_ONEFILE") == "1"
datas = [("cafm/schema.sql", "cafm"), ("templates", "templates"), ("config.example.json", ".")]
for pkg in ("pdfplumber", "pdfminer", "docx", "reportlab", "openpyxl", "imagehash", "pptx"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass
hidden = collect_submodules("cafm") + ["pymupdf", "fitz", "pytesseract", "watchdog.observers", "watchdog.observers.read_directory_changes",
                                        "PySide6.QtSvg", "yaml", "pandas", "openpyxl.cell._writer"]
excludes = ["tkinter", "matplotlib", "IPython", "pytest", "notebook", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
            "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization"]

a = Analysis(["main.py"], pathex=["."], datas=datas, hiddenimports=hidden, excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
if onefile:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="CAFileManager", console=False, upx=False, icon="templates/app.ico")
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="CAFileManager", console=False, upx=False, icon="templates/app.ico")
    coll = COLLECT(exe, a.binaries, a.datas, name="CAFileManager", upx=False)
