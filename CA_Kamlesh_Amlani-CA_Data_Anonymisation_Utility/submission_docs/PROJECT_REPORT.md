# CA Data Anonymisation Utility
**Developed by CA Kamlesh Amlani | ICAI AICA Level 2 | December 2026**

## Problem and objective
Chartered accountants handle sensitive tax, audit and financial records. Sending unreviewed documents to external AI services may expose confidential information. This offline desktop prototype reduces exposure by replacing detected identifiers with reversible aliases and requiring local human review before sharing.

## Methodology
Professional requirements and classroom learning informed iterative AI-assisted development using ChatGPT and Claude. The Python/Tkinter interface coordinates local file processing, mapping, review and restoration. The PDF engine reconstructs documents and checks for known residual strings. The optional private vault uses Scrypt key derivation and AES-GCM encryption with a nonempty password. Keep mappings and original documents private. Reversible pseudonymisation is not irreversible anonymisation.

## Demonstrated results
The RC7 synthetic two-page Form 26AS test replaced full, abbreviated and first names, PAN, TAN, company name and bank account, retained repeated aliases and preserved salary and interest amounts. The report required review and showed zero residual candidates, not proof of anonymity. Windows automated results: 104 passed, zero failed, three skipped (two symbolic-link permission tests and one unavailable Tesseract test). Linux rerun: 104 passed, three skipped (pikepdf unavailable). No administrator privileges were requested for normal Windows testing.

## Scope and limitations
Synthetic data only; not certified for production use. Unknown identifiers can escape detection; common name words may be overmasked. PDF tokens may be smaller than source text. Office reconstruction is not layout-preserving; multiple/hidden sheets and formulas are blocked. Official tax-file schemas and multilingual OCR are not validated. Financial scaling is experimental. Windows standalone executable has been functionally tested on two laptops. Human review remains mandatory.

## Future work
Portable OCR, multilingual tests, improved document layout and broader schema validation. Separate office automation projects are outside this submission.

## Publication gate
RC7 is a frozen functional candidate, not cleared for public distribution. Resolve the PyMuPDF producer-notice issue and agree on an AGPL-compatible licensing and ownership approach before upload. Third-party rights remain with their owners.

## Standalone acceptance — 20 December 2026
The participant built a Windows x64 onedir executable using Python 3.15.2 and PyInstaller 6.22.3. Initial launch failed because cryptography's _rust.pyd required python3t.dll. Copying the matching compatibility DLL from Python315/abi3t-compat into dist/CA-Anonymisation/_internal resolved startup. The participant demonstrated synthetic PDF processing and identity restoration on the build laptop and a second Windows laptop in airplane mode. On the second laptop, python --version failed, py was not recognized, and where python returned only the WindowsApps alias. This supports operation without a separately accessible Python installation. Vault password entry and restoration were reported tested; this is functional acceptance, not independent security certification.
