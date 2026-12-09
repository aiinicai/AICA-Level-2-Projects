# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec: one-folder, windowed, no UPX, Agg-only matplotlib, no tkinter, trimmed Qt, RapidOCR models bundled.
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.dirname(SPEC))

datas = [
    (os.path.join(ROOT, "data"), "data"),                 # parameter dictionary, units, glossary, selftest PDFs
    (os.path.join(ROOT, "assets"), "assets"),
]
datas += collect_data_files("rapidocr")                   # ONNX models + yaml configs live inside the wheel
datas += collect_data_files("matplotlib", includes=["mpl-data/matplotlibrc", "mpl-data/fonts/ttf/DejaVuSans*.ttf",
                                                    "mpl-data/fonts/ttf/DejaVuSerif*.ttf", "mpl-data/fonts/afm/*", "mpl-data/fonts/pdfcorefonts/*"])
datas += collect_data_files("pdfminer")                   # CMap data used by pdfplumber
datas += collect_data_files("pypdfium2")
datas += collect_data_files("pypdfium2_raw")
datas += collect_data_files("reportlab")

binaries = []
binaries += collect_dynamic_libs("pypdfium2_raw")
binaries += collect_dynamic_libs("onnxruntime")

hiddenimports = collect_submodules("rapidocr")
hiddenimports += ["xlsxwriter", "matplotlib.backends.backend_agg", "rapidfuzz.fuzz", "rapidfuzz.process", "dateutil.parser"]

excludes = [
    "tkinter", "_tkinter", "turtle",
    # Qt modules MedCompare never loads (QtNetwork is excluded too: the app never touches a network)
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuick3D", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtSql", "PySide6.QtBluetooth",
    "PySide6.QtNfc", "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtSerialBus",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtStateMachine", "PySide6.QtTextToSpeech", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtSvg", "PySide6.QtSvgWidgets", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtTest", "PySide6.QtUiTools", "PySide6.QtXml", "PySide6.QtConcurrent", "PySide6.QtDBus", "PySide6.QtSpatialAudio",
    # only the Agg backend is used
    "matplotlib.backends.backend_tkagg", "matplotlib.backends.backend_tk", "matplotlib.backends.backend_qt", "matplotlib.backends.backend_qtagg",
    "matplotlib.backends.backend_qt5agg", "matplotlib.backends.backend_wx", "matplotlib.backends.backend_wxagg", "matplotlib.backends.backend_gtk3",
    "matplotlib.backends.backend_gtk4", "matplotlib.backends.backend_webagg", "matplotlib.backends.backend_macosx", "matplotlib.backends.backend_nbagg",
    # development-only
    "pytest", "pytest_qt", "IPython", "jupyter", "notebook", "sphinx", "setuptools", "pip", "wheel", "pypdf", "openpyxl", "tests",
    "torch", "tensorflow", "scipy", "pandas", "sklearn",
]

a = Analysis(
    [os.path.join(ROOT, "app", "main.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MedCompare",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                       # no UPX: it triggers antivirus false positives
    console=False,                   # windowed
    icon=os.path.join(ROOT, "assets", "icon.ico"),
    version=os.path.join(ROOT, "version_info.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MedCompare")
