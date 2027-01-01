# Recipe for the Windows app. Run build_app.ps1.
import re
import shutil
from pathlib import Path

import pyarrow.parquet as pq
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

here = Path(SPECPATH)


def packed(name):
    """A copy of one starter data folder with stronger compression. Every table is read back and compared."""
    source, target = here / "data" / name, Path(workpath) / "starter" / name
    shutil.rmtree(target, ignore_errors=True)
    for f in (f for f in source.rglob("*") if f.is_file()):
        to = target / f.relative_to(source)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, to)
        if f.suffix == ".parquet":
            table = pq.read_table(f)
            pq.write_table(table, to, compression="zstd", compression_level=19)
            if not pq.read_table(to).to_pandas().equals(table.to_pandas()):
                raise SystemExit(f"{f} did not survive compression")
    return str(target)


# Library parts the app never uses. Test every page after changing this list.
UNUSED = re.compile(r"^pyarrow/(arrow_flight|arrow_s3|arrow_substrait|arrow_python_flight|_flight|_s3fs|_substrait|_gcsfs|_azurefs|_hdfs|_orc|"
                    r"include/|includes/|src/|tests/)|^pyarrow/.*[.](lib|pxi|pxd|pyx|h|cc)$|^PIL/_avif|"
                    r"^plotly/package_data/(widgetbundle|plotly[.]min|datasets/)")
keep = lambda items: [t for t in items if not UNUSED.search(t[0].replace("\\", "/"))]
starter = [(packed(n), "starter_data/" + n) for n in ("members", "actions", "market_cap", "meetings", "pe", "index", "eod")]
starter += [("data/" + n, "starter_data") for n in ("no_report_days.json", "lists_not_found.txt")]
a = Analysis(
    ["launcher.py"], pathex=[str(here)],
    datas=[("app.py", "."), (".streamlit/config.toml", ".streamlit"), *starter,
           *collect_data_files("streamlit"), *copy_metadata("streamlit")],
    hiddenimports=["analysis", "data_folder", "fundamentals", "indicators", "indices", "nse_data", "ui", "update_data", "views",
                   "pyarrow.parquet", *collect_submodules("streamlit", filter=lambda n: ".testing" not in n and ".external" not in n)],
    excludes=["altair", "sqlite3", "_sqlite3", "setuptools", "pkg_resources", "numpy.f2py", "matplotlib", "tkinter", "PyQt5", "IPython", "scipy", "pytest", "fitz", "pymupdf", "lxml", "docx", "pptx", "reportlab",
              "openpyxl", "xlrd", "xlsxwriter", "flask", "waitress", "streamlit.testing"],
)
a.binaries, a.datas = keep(a.binaries), keep(a.datas)
icon = here / "app.ico"
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="NSE Market Analysis", console=True, upx=False, icon=str(icon))
