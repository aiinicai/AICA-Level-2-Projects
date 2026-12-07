# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for portable Samlaun.exe (onedir).
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None
ROOT = Path(SPECPATH)
WEB = ROOT / "web"
TEMPLATES = ROOT / "app" / "templates"

datas = []
binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "app.main",
    "email_validator",
    "multipart",
    "httpx",
    "openpyxl",
    "jinja2",
    "passlib.handlers.bcrypt",
    "bcrypt",
    "jose",
    "dotenv",
]

for pkg in ("uvicorn", "fastapi", "starlette", "anyio", "httpx", "pydantic", "pydantic_settings"):
    try:
        hiddenimports += collect_submodules(pkg)
    except Exception:
        pass

for pkg in ("weasyprint", "cffi", "fontTools", "tinycss2", "cssselect2", "pyphen"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

if WEB.is_dir():
    datas.append((str(WEB), "web"))
if TEMPLATES.is_dir():
    datas.append((str(TEMPLATES), "app/templates"))

a = Analysis(
    ["run_desktop.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Samlaun",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Samlaun",
)
