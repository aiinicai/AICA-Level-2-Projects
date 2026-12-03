# Third-party components – review before redistribution

Runtime pins are in requirements.txt. Build pin is in requirements-build.txt. Build script collects installed package notices, including transitive dependencies, into Third_Party_Notices. Inventory is not a complete legal review. No font files are redistributed; native system fonts and ReportLab built-in PDF fonts are used.

- Python: PSF License (https://www.python.org/about/legal/).
- Qt/PySide6 Essentials and Shiboken: LGPLv3/GPLv3/commercial options; Qt modules may have different terms. See https://doc.qt.io/qtforpython-6/licenses.html and https://www.qt.io/licensing/open-source-lgpl-obligations. Use dynamic one-folder deployment, preserve notices, allow replacement of LGPL libraries and reverse engineering for debugging modifications as required; arrange corresponding source and installation information where applicable, or obtain commercial licensing. One-file is experimental and not recommended for distribution without a licensing review.
- openpyxl: MIT; xlrd: BSD-style; XlsxWriter: BSD-2-Clause; ReportLab: BSD-style; cryptography: Apache-2.0 OR BSD-3-Clause; argon2-cffi: MIT; verify actual installed wheel notices including bundled native libraries.
- PyInstaller: GPL with bootloader exception; see https://pyinstaller.org/en/stable/license.html.
- Original ICAI criteria are supplied reference material, not part of executable resources. No ICAI endorsement claimed. Do not redistribute ICAI publications or confidential records without appropriate authority.

Before sharing beyond your own capstone environment, review collected notices, Qt LGPL obligations, dependency versions and source obligations. This build is unsigned and not a commercial redistribution clearance.
