# -*- mode: python ; coding: utf-8 -*-
# PyInstaller one-folder build specification for DocVault AI.
# Build with:  .venv\Scripts\python -m PyInstaller --noconfirm --clean DocVaultAI.spec
import sys
from pathlib import Path

ROOT = Path(SPECPATH)

# Python 3.15 keeps the stable-ABI forwarder python3t.dll in <python>\abi3t-compat, which the interpreter adds to
# the DLL search path but PyInstaller does not collect. cryptography's _rust.pyd links against it, so without it
# backup encryption and PDF AES fail inside the executable ("DLL load failed while importing _rust").
EXTRA_BINARIES = []
for _cand in (Path(sys.base_prefix) / "abi3t-compat" / "python3t.dll", Path(sys.base_prefix) / "python3t.dll"):
    if _cand.exists():
        EXTRA_BINARIES.append((str(_cand), "."))
        break

# Qt modules the application never imports - excluded to keep the bundle small.
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtQuick", "PySide6.QtQml",
    "PySide6.QtQuickWidgets", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors", "PySide6.QtSerialPort",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtHelp",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvgWidgets", "PySide6.QtGraphs",
    "PySide6.QtNetwork", "tkinter", "matplotlib", "IPython", "pytest", "PyInstaller",
]

a = Analysis(
    [str(ROOT / "src" / "docvault" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=EXTRA_BINARIES,
    datas=[(str(ROOT / "src" / "docvault" / "assets"), "docvault/assets")],
    hiddenimports=[
        "sklearn.utils._typedefs", "sklearn.utils._heap", "sklearn.utils._sorting",
        "sklearn.utils._vector_sentinel", "sklearn.neighbors._partition_nodes",
        "watchdog.observers.read_directory_changes", "watchdog.observers.winapi",
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    # LGPL: keep the PySide6/shiboken6 Python modules as plain, replaceable .py files (not inside the PYZ archive)
    module_collection_mode={"PySide6": "py", "shiboken6": "py"},
    noarchive=False,
)
# Drop Qt binaries pulled in by hooks that the widgets-only application never loads.
DROP = ("opengl32sw.dll", "qt6quick", "qt6qml", "qt6pdf", "qt6virtualkeyboard", "qpdf.dll",
        "qtvirtualkeyboardplugin", "/translations/", "\\translations\\",
        # networking is never used by DocVault (offline by design)
        "qt6network", "qtnetwork.pyd", "/plugins/tls/", "/plugins/networkinformation/", "qtuiotouchplugin",
        # platform/image plugins the app never uses (images are read with Pillow, UI shows PNG only)
        "qdirect2d", "qicns", "qtga", "qwbmp", "qwebp", "qtiff")


def _keep(entry):
    dest = entry[0].lower().replace("\\", "/")
    return not any(d.replace("\\", "/") in dest for d in DROP)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DocVaultAI",
    icon=str(ROOT / "assets" / "docvault.ico"),
    console=False,
    debug=False,
    strip=False,
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="DocVaultAI",
)
