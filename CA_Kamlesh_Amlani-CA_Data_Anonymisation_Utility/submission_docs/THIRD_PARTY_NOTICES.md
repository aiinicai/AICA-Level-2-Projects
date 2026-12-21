# Publication gate — preliminary dependency review

PyMuPDF/MuPDF: AGPL v3 or commercial. Official terms: https://pymupdf.io/licensing ; https://pymupdf.readthedocs.io/en/latest/about.html ; https://www.gnu.org/licenses/agpl-3.0.html . The vendor asks for relevant producer and copyright notices to be retained. RC7 plugins/pdf_engine.py:788 clears all metadata, and its verifier at lines 911–916 rejects any nonempty metadata except format. Existing tests enforce this behavior. Before publication, establish the required notice for the actual library version, implement a fixed non-client-identifying notice and allow only that notice in verification, then rerun tests. Do not preserve arbitrary source metadata.

Proposed route: AGPL-compatible publication of the covered application source, subject to participant approval and ICAI acceptance of third-party rights and existing licence obligations. No licence granted by this draft. No commercial purchase authorized. Public GitHub visibility alone does not establish compliance. The ICAI declaration cannot convey third-party ownership. Obtain clarification if needed.

## Direct dependency inventory (preliminary, not full transitive audit)
| Library | Licence indicated by installed package metadata or project manifest | Reference |
|---|---|---|
| PyMuPDF | AGPL-3.0 or commercial | https://pymupdf.io/licensing |
| pdfminer.six | MIT | https://pypi.org/project/pdfminer.six/ |
| openpyxl | MIT | https://pypi.org/project/openpyxl/ |
| cryptography | Apache-2.0 OR BSD-3-Clause | https://pypi.org/project/cryptography/ |
| Pillow | MIT-CMU (installed version) | https://pypi.org/project/Pillow/ |
| python-docx | MIT | https://pypi.org/project/python-docx/ |
| python-pptx | MIT | https://pypi.org/project/python-pptx/ |
| pytest | MIT | https://pypi.org/project/pytest/ |
| ReportLab | BSD (installed metadata) | https://pypi.org/project/reportlab/ |
| pypdf | BSD-3-Clause | https://pypi.org/project/pypdf/ |
| pikepdf | MPL-2.0 (RC7 manifest; verify actual distribution) | https://pypi.org/project/pikepdf/ |

Optional Tesseract and build tooling are not bundled. Audit actual dependency versions, transitive components and notices before distributing binaries. RC7 requirements-pdf.txt and requirements-rc2-runtime.txt specify conflicting PDF versions; Pillow 13 on Windows exceeds the older manifest bound. Capture actual Windows versions before preparing reproducible installation instructions.

## Additional build components
Python runtime and compatibility DLL: Python Software Foundation; https://docs.python.org/3/license.html . PyInstaller 6.22.3: GPL with bootloader distribution exception; https://pyinstaller.org/en/stable/license.html . The actual bundled components and their notices must be audited before distribution. This document is a preliminary inventory, not a complete licence bundle or legal clearance. AI assistance: ChatGPT and Claude; participant directed requirements, integration and acceptance testing. ICAI clarification remains awaited as of 20 December.
