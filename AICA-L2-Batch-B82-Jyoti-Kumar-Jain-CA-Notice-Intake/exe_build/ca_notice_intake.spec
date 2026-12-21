# PyInstaller recipe for the portable demo .exe. Used by build_exe.bat:
#     pyinstaller --noconfirm --clean exe_build\ca_notice_intake.spec
# Result: dist\CA_Notice_Intake\CA_Notice_Intake.exe  (one folder; zip the whole folder to share it)
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, ROOT)                     # so the project packages can be found below
os.environ["PYTHONPATH"] = ROOT + os.pathsep + os.environ.get("PYTHONPATH", "")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ca_notice.settings")
os.environ.setdefault("CA_DEBUG", "1")       # build time only: lets settings load without a secret key
os.environ.setdefault("CA_DB_ENGINE", "sqlite")

hiddenimports = (
    collect_submodules("apps")              # every app, including migrations and template tags
    + collect_submodules("ca_notice")
    + collect_submodules("django", filter=lambda n: not n.startswith(("django.contrib.gis", "django.contrib.postgres")))
    + collect_submodules("waitress")
    + ["argon2", "argon2.low_level", "openpyxl", "xlrd", "pymupdf", "fitz", "pdfplumber",
       "pytesseract", "PIL", "cryptography.fernet"]
)

datas = (
    [(os.path.join(ROOT, "templates"), "templates"),
     (os.path.join(ROOT, "static"), "static"),
     (os.path.join(ROOT, "sample_data"), "sample_data")]
    + collect_data_files("django")          # admin/auth templates, locale formats, etc.
    + collect_data_files("apps", include_py_files=False)
    + collect_data_files("pdfplumber")
    + collect_data_files("pdfminer")
)

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "pytest_django", "tkinter", "psycopg", "psycopg_binary", "django.contrib.gis"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CA_Notice_Intake",
    console=True,           # keep the black window: it shows the address and the demo login
    icon=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="CA_Notice_Intake")
