# RC7 verification report — 19 December 2026

| Environment | Passed | Failed | Skipped | Time |
|---|---:|---:|---:|---:|
| Windows 10, Python 3.15.2, pytest 9.2.0 (participant screenshot) |104|0|3|7.67 s|
| Linux, fresh rerun of re-uploaded RC7 |104|0|3|5.39 s|

Windows skips: tests/test_pdf_engine.py:252 (symlinks not permitted); tests/test_rc2.py:18 (symlink permission unavailable); tests/test_v07.py:26 (Tesseract unavailable). One PyMuPDF ByteString deprecation warning. Linux skips: three pikepdf-dependent checks (library unavailable). These are distinct coverage gaps; neither run alone establishes all 107 tests passed.

Windows practical test: synthetic_basic.pdf, two pages, financial mode off. Full and short name, first name, PAN, TAN, company and bank account replaced; repeated aliases consistent; salary 1,23,456.00 and interest 7,89,000.50 preserved. review.json: review_required, residual_candidates=0, verified_amounts=0. Independent comparison of amounts is not application certification.

No production security claim. No permission changes recommended. OCR and symbolic-link coverage remain outstanding on Windows.

## Standalone acceptance — 20 December 2026
The participant built a Windows x64 onedir executable using Python 3.15.2 and PyInstaller 6.22.3. Initial launch failed because cryptography's _rust.pyd required python3t.dll. Copying the matching compatibility DLL from Python315/abi3t-compat into dist/CA-Anonymisation/_internal resolved startup. The participant demonstrated synthetic PDF processing and identity restoration on the build laptop and a second Windows laptop in airplane mode. On the second laptop, python --version failed, py was not recognized, and where python returned only the WindowsApps alias. This supports operation without a separately accessible Python installation. Vault password entry and restoration were reported tested; this is functional acceptance, not independent security certification.
