# CA Data Anonymisation Utility — RC7 Capstone test candidate
Developed by CA Kamlesh Amlani | ICAI AICA Level 2, December 2026

An offline Python desktop prototype for reducing exposure of confidential data before AI-assisted work. Developed with AI assistance from ChatGPT and Claude. Synthetic demonstration only; not production-approved.

## Run
Use Python 3.11 with Tkinter and the dependencies in requirements-rc2-runtime.txt installed in an approved local environment. Run `python app.py` from this folder. For automated tests install pytest and PDF test dependencies, then run `python -m pytest -q -rs`. A Windows portable executable has been built and functionally tested; see below.

## Demonstration
Select fixtures/synthetic.csv, process to a local review folder, inspect output_001.csv, save the encrypted private vault outside the output folder, and restore a copied alias using the Restore AI reply tool. Use a fictional password. Never upload the vault. PDF and office fixtures are provided for additional synthetic review. Manual masking and OCR preview are separate workflows; OCR requires local Tesseract and language data.

## Limitations
Human review is mandatory. Observed whole-word prefixes of labelled personal names in PDFs are mapped to distinct compact reversible aliases. Other short names, unlabelled names and identifiers may escape detection; common words matching a name may be masked. PDF replacements may be small; remaining detected overflow blocks batch publication. Office and Excel outputs are reconstructed, not layout-preserving. Multiple/hidden sheets and formulas are blocked. Official 26AS/AIS/TIS schemas have not been validated. Financial scaling is not a privacy guarantee. No production security certification. Review PyMuPDF AGPL/commercial licensing and other dependency terms before public distribution. No real client data or private vaults should be included in a submission.

## Tests
See docs/RC7_TEST_RESULTS.txt for current results. Older docs describe historical versions, not current guarantees.

## Standalone acceptance — 20 December 2026
The participant built a Windows x64 onedir executable using Python 3.15.2 and PyInstaller 6.22.3. Initial launch failed because cryptography's _rust.pyd required python3t.dll. Copying the matching compatibility DLL from Python315/abi3t-compat into dist/CA-Anonymisation/_internal resolved startup. The participant demonstrated synthetic PDF processing and identity restoration on the build laptop and a second Windows laptop in airplane mode. On the second laptop, python --version failed, py was not recognized, and where python returned only the WindowsApps alias. This supports operation without a separately accessible Python installation. Vault password entry and restoration were reported tested; this is functional acceptance, not independent security certification.
