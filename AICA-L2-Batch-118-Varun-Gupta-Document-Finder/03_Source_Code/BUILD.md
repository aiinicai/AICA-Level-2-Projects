# Source and Windows build

Use 64-bit Python 3.12 on Windows. Create a virtual environment, activate it and install the dependency list:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe Case_Law_Finder.py
```

Build the windowed standalone binary:

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name "Document Finder" Case_Law_Finder.py
```

The EXE appears in `dist`. A bundled runtime requires no separate Python installation. Legacy DOC access still requires desktop Microsoft Word. The original source, launcher and installation scripts were copied without modification.
