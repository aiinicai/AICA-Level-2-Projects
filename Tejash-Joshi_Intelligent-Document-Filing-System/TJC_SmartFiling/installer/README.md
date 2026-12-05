# Building and deploying TJC SmartFiling

| Deliverable | Command | Status |
|---|---|---|
| Portable app (`dist\TJC_SmartFiling\TJC_SmartFiling.exe`) | `installer\build_installer.ps1` | Script written; see PROGRESS.md for whether it has been built |
| `TJC_SmartFiling_Setup.exe` | same script, needs Inno Setup 6 installed | **Not built yet**: Inno Setup is not installed on the development PC |
| Offline package (`offline_package\TJC_SmartFiling_Offline.zip`) | `installer\build_offline_package.ps1` | Script written, not run yet |
| Developer launcher | double-click `Start_TJC_SmartFiling.bat` | Tested (bootstrap console mode + app start) |

## Adding the OCR engine (Tesseract)

Tesseract is not downloaded automatically, because the software never fetches executables without a verified hash.
Do this once on the build PC:

1. Download the Windows installer from the official UB Mannheim Tesseract page (github.com/UB-Mannheim/tesseract/wiki).
2. Either:
   * **Bundle a portable copy (recommended for Setup.exe):** install it, then copy `C:\Program Files\Tesseract-OCR\*` to
     `vendor\tesseract\` (so `vendor\tesseract\tesseract.exe` exists). The PyInstaller build then includes it.
   * **Ship the installer for the bat launcher:** put it in `vendor\` named like `tesseract-ocr-w64-setup-5.x.exe` and
     create `vendor\tesseract-ocr-w64-setup-5.x.sha256` containing its SHA-256 (`Get-FileHash file -Algorithm SHA256`).
     `bootstrap.py` installs it silently for the current user only if the hash matches.
3. Optional Hindi/Gujarati: copy `hin.traineddata` and `guj.traineddata` (from github.com/tesseract-ocr/tessdata_best) into
   `vendor\tessdata\` (bat launcher) or `vendor\tesseract\tessdata\` (bundled build).

## Licences to review before distributing outside the firm

* **PyMuPDF is AGPL-3.0.** Internal use inside the firm is fine. Distributing the software to other firms would require
  either releasing the source under AGPL or buying a commercial PyMuPDF licence (or swapping to `pypdf` + `pypdfium2`).
* PySide6 is LGPL-3.0 (dynamically linked in the one-folder build, which satisfies LGPL).
* Tesseract and OpenCV are Apache-2.0; the others are MIT/BSD.
