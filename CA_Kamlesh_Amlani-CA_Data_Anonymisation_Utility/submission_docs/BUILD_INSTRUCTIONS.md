# Windows portable build — RC7
Keep the existing successful dist folder intact. The original source ZIP is unchanged. The original build_windows.bat targets Python 3.11; do not use it unchanged on the tested 3.15 environment.

Tested environment: Windows x64, Python 3.15.2, PyInstaller 6.22.3, cryptography 51.0.1. Capture `python -m pip freeze` from the build laptop before any rebuild. Existing manifests contain conflicting bounds; a clean reproducible dependency lock is pending.

From the extracted source folder, the following is a proposed rebuild command based on the original batch and the packaging diagnosis, not an independently replayed exact build:

```bat
python -m PyInstaller --noconfirm --onedir --windowed --name CA-Anonymisation --hidden-import plugins.pdf_engine --collect-all pymupdf --collect-all pdfminer --collect-all cryptography app.py
copy "%LOCALAPPDATA%\Programs\Python\Python315\abi3t-compat\python3t.dll" "dist\CA-Anonymisation\_internal\"
```

The copy command was successfully executed on the participant laptop. Use only the DLL matching the installed runtime; never download arbitrary DLLs. Verify python3.dll, python3t.dll and python315.dll are present. Copy the entire CA-Anonymisation folder, not just the EXE. Launch and repeat synthetic processing, vault save and restoration on an offline second system. Do not distribute publicly pending licensing clearance.
