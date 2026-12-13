"""Assemble 'PDF Toolkit.app' (macOS, Apple Silicon + Intel) and zip it.

Run:  python3 build/build_app.py      (needs internet once to download the libraries)
Result: build/dist/PDF Toolkit.app and build/dist/PDF-Toolkit-for-Mac.zip
"""
import os, plistlib, shutil, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "app"
BUILD = ROOT / "build"
WHEELS = BUILD / "wheels"
OUT = BUILD / "dist"
APP = OUT / "PDF Toolkit.app"
VERSION = "2.1.1"

shutil.rmtree(OUT, ignore_errors=True)
contents = APP / "Contents"
(contents / "MacOS").mkdir(parents=True)
res = contents / "Resources"
(res / "app").mkdir(parents=True)

# --- wheels -------------------------------------------------------------------
WHEELS.mkdir(exist_ok=True)
def pip_download(*args):
    subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps", "-d", str(WHEELS), *args], check=True)
pip_download("pymupdf==1.28.2", "--only-binary=:all:", "--platform", "macosx_11_0_arm64")
pip_download("pymupdf==1.28.2", "--only-binary=:all:", "--platform", "macosx_10_15_x86_64")
for pkg in ("customtkinter==6.0.0", "darkdetect", "packaging", "openpyxl==3.1.5", "et_xmlfile"):
    pip_download(pkg, "--only-binary=:all:")

def unpack(wheel, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(wheel) as z:
        z.extractall(dest)

for w in sorted(WHEELS.glob("*.whl")):
    if "pymupdf" in w.name:
        unpack(w, res / "lib" / ("arm64" if "arm64" in w.name else "x86_64"))
    else:
        unpack(w, res / "lib" / "common")

# --- app code, assets, icon ----------------------------------------------------
for f in ("main.py", "pdf_toolkit_app.py", "pdf_engine.py", "pdf_cli.py"):
    shutil.copy2(SRC / f, res / "app" / f)
shutil.copytree(SRC / "assets", res / "app" / "assets")
shutil.copy2(BUILD / "icon" / "AppIcon.icns", res / "AppIcon.icns")
launcher = contents / "MacOS" / "PDFToolkit"
shutil.copy2(BUILD / "launcher.sh", launcher)
os.chmod(launcher, 0o755)
(contents / "PkgInfo").write_text("APPL????")

info = {
    "CFBundleDevelopmentRegion": "en",
    "CFBundleName": "PDF Toolkit",
    "CFBundleDisplayName": "PDF Toolkit",
    "CFBundleExecutable": "PDFToolkit",
    "CFBundleIconFile": "AppIcon",
    "CFBundleIdentifier": "com.pdftoolkit.desktop",
    "CFBundleInfoDictionaryVersion": "6.0",
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": VERSION,
    "CFBundleVersion": VERSION + ".0",
    "LSMinimumSystemVersion": "11.0",
    "LSApplicationCategoryType": "public.app-category.productivity",
    "NSHighResolutionCapable": True,
    "NSRequiresAquaSystemAppearance": False,
    "NSHumanReadableCopyright": "PDF Toolkit - merge, split, pages, redact, protect, stamp, compress, PDF to Excel. Runs fully offline.",
    "CFBundleDocumentTypes": [
        {"CFBundleTypeName": "PDF document", "CFBundleTypeRole": "Editor", "LSHandlerRank": "Alternate",
         "LSItemContentTypes": ["com.adobe.pdf"]},
        {"CFBundleTypeName": "Image", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
         "LSItemContentTypes": ["public.jpeg", "public.png", "public.tiff"]},
    ],
}
with open(contents / "Info.plist", "wb") as fh:
    plistlib.dump(info, fh)

# --- tidy ------------------------------------------------------------------------
for p in list(APP.rglob("__pycache__")):
    shutil.rmtree(p)
for p in list(APP.rglob("*.pyc")):
    p.unlink()
for p in APP.rglob("*"):
    if p.is_dir():
        os.chmod(p, 0o755)
    elif p != launcher and p.suffix not in (".so", ".dylib"):
        os.chmod(p, 0o644)

# --- zip (keeps permissions and symlinks) ------------------------------------------
zip_path = OUT / "PDF-Toolkit-for-Mac.zip"
subprocess.run(["zip", "-qry", "-X", str(zip_path), APP.name], cwd=OUT, check=True)
size = sum(p.stat().st_size for p in APP.rglob("*") if p.is_file())
print(f"app: {size / 1e6:.1f} MB unpacked; zip: {zip_path.stat().st_size / 1e6:.1f} MB")
