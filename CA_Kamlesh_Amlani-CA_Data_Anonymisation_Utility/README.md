# CA Data Anonymisation Utility — RC7 ICAI Open-Source Edition — release candidate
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

## Academic contribution and licensing — 21 December 2026
Copyright 2026 CA Kamlesh Amlani, to the extent of rights held. Original application code is offered under GNU AGPL version 3 (see LICENSE.txt); third-party components retain their own licences. Submitted in good faith to ICAI for academic evaluation and professional education. Developed with ChatGPT and Claude assistance. Written clarification received from AI in ICAI on 21 December 2026 confirms that the ownership declaration extends only to the participant's original contributions and intellectual property rights that the participant is legally entitled to transfer. Third-party components remain subject to their respective licensing conditions. ICAI permits projects incorporating open-source libraries, including GNU AGPL v3 libraries, for academic evaluation, subject to compliance with applicable licensing, attribution, source code disclosure and redistribution requirements. Any subsequent publication or usage by ICAI remains subject to the applicable licensing conditions. Recipients may use, modify and redistribute under applicable open-source terms. Anyone seeking proprietary distribution outside those permissions must independently obtain necessary licences and permissions; the developer does not undertake to finance them. No warranty or continuing support commitment. All demonstration data is synthetic, as confirmed by the participant.

The academic candidate changes PDF producer metadata to a fixed library attribution, excluding client metadata. Linux regression results: 104 passed, 3 skipped (pikepdf unavailable). Academic Windows regression: 104 passed, 3 skipped, 1 warning (13.73 seconds; exit 0). Rebuilt EXE launched after copying the matching Python compatibility DLL. Synthetic PDF output verified on both pages, with producer attribution present and other standard descriptive metadata empty. Exact vendor attribution confirmation and binary dependency/source audit remain pending. The corrected binary is not included in this source submission package. Historical documentation in docs/ and submission_docs/ predates this change and is retained as evidence, not current clearance.

Demo: https://youtu.be/oq1gVVX7VSs

## Build environment note
The historical requirements files are not a verified lock for the actual Windows build. See docs/ACADEMIC_WINDOWS_ACCEPTANCE.md.


## Third-party libraries, licensing and copyright disclosures

In accordance with the written clarification received from AI in ICAI on 21 December 2026, the following preliminary licensing schedule identifies the principal third-party components used or referenced in the academic project.

| Component | Licence identification | Purpose |
|---|---|---|
| PyMuPDF / MuPDF | GNU AGPL v3 or commercial licence | PDF processing |
| pdfminer.six | MIT | PDF text extraction |
| openpyxl | MIT | Excel processing |
| cryptography | Apache-2.0 or BSD-3-Clause | Encryption and private vault |
| Pillow | HPND / MIT-CMU, subject to version | Image processing |
| python-docx | MIT | Word document processing |
| python-pptx | MIT | PowerPoint processing |
| pytest | MIT | Automated testing |
| pypdf | BSD-3-Clause | PDF testing and processing |
| ReportLab | BSD | PDF generation |
| pikepdf | MPL-2.0 | PDF validation and testing |
| Python | Python Software Foundation licence and applicable component notices | Application runtime |
| PyInstaller | GPL with applicable bootloader exception | Windows executable packaging |
| Tesseract OCR | Apache-2.0 | Optional local OCR |

### Copyright and attribution

All third-party libraries, components and associated intellectual property remain the property of their respective copyright holders. No ownership of third-party intellectual property is claimed by the participant.

The original application code is offered under GNU AGPL v3, to the extent of rights legally held.

Project licence and supporting notices:

- [GNU AGPL v3 licence](LICENSE.txt)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

### Applicable licensing and redistribution conditions

- Preserve applicable copyright, attribution and licence notices.
- Comply with the corresponding source code disclosure requirements of GNU AGPL v3 wherever applicable.
- Comply with the individual licensing conditions of third-party components, including bundled and transitive dependencies.
- Obtain separate commercial licences where the intended distribution or usage falls outside the permissions granted by the applicable open-source licences.
- Academic or non-commercial use does not automatically exempt recipients from applicable licensing obligations.
- Any subsequent publication, modification or redistribution by ICAI or other recipients remains subject to the applicable licensing conditions.

### Official licensing references

- GNU AGPL v3: https://www.gnu.org/licenses/agpl-3.0.en.html
- PyMuPDF: https://pymupdf.io/licensing
- Python: https://docs.python.org/3/license.html
- PyInstaller: https://pyinstaller.org/en/stable/license.html

### Compliance status

This schedule is a preliminary project-level disclosure and is not a certified inventory of every direct or transitive dependency. Exact version-specific copyright notices and licence texts must be verified against the respective upstream distributions.

The academic submission comprises application source code, documentation, synthetic demonstration files and test evidence. The compiled portable Windows executable remains unpublished pending completion of the binary redistribution compliance review.

The participant acknowledges ICAI's clarification regarding ownership of original contributions and the continuing applicability of third-party licensing conditions.
