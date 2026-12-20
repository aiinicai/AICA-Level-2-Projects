# RC1 Windows test candidate — synthetic data only

Linux Python 3.13.5: `python -m pytest -q -rs`: 91 passed, 3 skipped (pikepdf unavailable). Python 3.11 grammar check passed; runtime not verified on 3.11. PDF plugin unchanged from v0.9.

## Windows acceptance
1. Extract to a local folder on a Windows 10/11 development computer. Install Python 3.11 and validated dependencies on that computer only. Use `requirements.txt` and `requirements-pdf-test.txt`. The supplied PDF requirements may need version resolution; do not silently downgrade.
2. Run check_windows.bat. Record output; require all tests including pikepdf to run. Install Tesseract separately with English language data and put it on PATH. Install PyInstaller on build computer.
3. Run `py -3.11 app.py`. Use synthetic fixtures only. Exercise batch, vault save/restore, visual masking, approval and changed-output rejection. Inspect every page. Confirm Office reconstruction omissions and Excel 2019 opening.
4. Resolve PyMuPDF licensing before applicable distribution. Run build_windows.bat; copy the entire dist/CA-Anonymisation directory to a test node without Python. Run the EXE offline. Verify OCR separately (Tesseract is not bundled).
5. Record failures and return only synthetic diagnostics. No production approval until official tax schemas, financial confidentiality, access controls and security acceptance are resolved.

Visual masking now stages a separate review session with the same hash-based approval mechanism; it does not share reversible identity mapping or join mixed batches. Approval is a local record, not authenticated authorisation. OCR is not a confidentiality guarantee. The standalone Office reconstruction route still exists. Fixed factor 2 is synthetic-only. No actual Windows build, GUI interaction, official schema validation or licensing clearance was performed.
