# PyInstaller recipe for Upasthiti.exe  (used by build_exe.bat — no need to run it by hand)
#
# Builds a folder "Upasthiti" holding Upasthiti.exe and everything it needs. The folder is a
# "one-folder" build: it starts quickly and Windows does not need to unpack anything each time.
# config.ini and the data folder are created NEXT TO Upasthiti.exe on first start and are never
# touched by a rebuild.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

APPS = ["upasthiti", "core", "masters", "leave", "attendance", "standup", "feeds", "reports"]

hidden = []
for app in APPS:
    hidden += collect_submodules(app)          # includes every migration
hidden += collect_submodules("django")
hidden += ["waitress", "whitenoise", "whitenoise.middleware", "psycopg", "psycopg_binary", "rapidfuzz",
           "openpyxl", "docx", "pptx", "PIL", "dateutil", "run_server"]

datas = [("templates", "templates"), ("core/static", "core/static")]
datas += collect_data_files("django")          # Django's own templates and translations
datas += collect_data_files("docx")            # python-docx default template
datas += collect_data_files("pptx")            # python-pptx default template
datas += collect_data_files("openpyxl")

a = Analysis(
    ["desktop.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "pandas.tests", "numpy.tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Upasthiti",
    icon="core/static/core/img/upasthiti.ico",
    console=False,                              # a window app, no black console box
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Upasthiti")
