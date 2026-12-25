# PyInstaller recipe. Build with:  pyinstaller TDS_Lens.spec
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

datas = [("app.py", "."), ("data", "data"), ("tdslens", "tdslens")]
datas += collect_data_files("streamlit") + collect_data_files("docx") + collect_data_files("plotly")
for pkg in ("streamlit", "pandas", "numpy", "plotly", "pyarrow", "altair"):
    datas += copy_metadata(pkg)
hidden = collect_submodules("streamlit", filter=lambda n: ".testing" not in n and ".hello" not in n) + collect_submodules("tdslens") + \
    ["plotly.graph_objects", "plotly.io", "openpyxl", "xlsxwriter", "docx", "requests", "pandas.io.formats.style", "jinja2"]
a = Analysis(["launcher.py"], pathex=["."], datas=datas, hiddenimports=hidden,
             excludes=["tkinter", "matplotlib", "scipy", "sklearn", "IPython", "pytest", "pydeck", "notebook", "PyInstaller", "pip"])
a.datas = [d for d in a.datas if not d[0].replace("\\", "/").startswith(("pyarrow/include", "pyarrow/tests", "pandas/tests"))]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="TDS_Lens", console=True, icon="assets/tdslens.ico", upx=False)
