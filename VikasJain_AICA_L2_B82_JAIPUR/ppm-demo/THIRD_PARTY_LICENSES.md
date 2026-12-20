# Third-party components

The PPM app (`PPM-Windows-v0.3.1-demo.zip`) bundles the open-source components below. Each one stays under its own licence. The full licence texts are in the [licenses](licenses/) folder; the same folder ships inside the app zip.

| Component | Version | Licence | Text |
|---|---|---|---|
| Python | 3.11.15 | PSF-2.0 (includes notices for OpenSSL, libffi, SQLite, bzip2, xz, expat, zlib) | [licenses/Python](licenses/Python/) |
| Qt for Python (PySide6, Shiboken6) and the Qt 6 libraries | 6.12.1 | LGPL-3.0-only | [licenses/Qt-PySide6](licenses/Qt-PySide6/) |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | [licenses/cryptography](licenses/cryptography/) |
| argon2-cffi | 25.1.0 | MIT | [licenses/argon2-cffi](licenses/argon2-cffi/) |
| argon2-cffi-bindings | 26.2.0 | MIT | [licenses/argon2-cffi-bindings](licenses/argon2-cffi-bindings/) |
| cffi | 2.1.1 | MIT-0 | [licenses/cffi](licenses/cffi/) |
| pdfplumber | 0.11.11 | MIT | [licenses/pdfplumber](licenses/pdfplumber/) |
| pdfminer.six | 20260107 | MIT | [licenses/pdfminer.six](licenses/pdfminer.six/) |
| pypdfium2 and PDFium | 5.15.2 | Apache-2.0 / BSD-3-Clause, plus PDFium's dependency licences | [licenses/pypdfium2](licenses/pypdfium2/) |
| Pillow | 13.0.0 | MIT-CMU | [licenses/Pillow](licenses/Pillow/) |
| charset-normalizer | 3.5.3 | MIT | [licenses/charset-normalizer](licenses/charset-normalizer/) |
| openpyxl | 3.1.5 | MIT | [licenses/openpyxl](licenses/openpyxl/) |
| et-xmlfile | 2.0.0 | MIT | [licenses/et-xmlfile](licenses/et-xmlfile/) |
| ReportLab | 5.1.3 | BSD | [licenses/reportlab](licenses/reportlab/) |
| tabulate | 0.10.0 | MIT | [licenses/tabulate](licenses/tabulate/) |
| python-docx | 1.2.0 | MIT | [licenses/python-docx](licenses/python-docx/) |
| lxml | 6.2.1 | BSD-3-Clause (includes notices for libxml2, libxslt) | [licenses/lxml](licenses/lxml/) |
| Microsoft Visual C++ runtime (`VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`) | 14.x | Microsoft Visual C++ redistributable licence terms | shipped with Python under Microsoft's redistribution terms |

## Qt and LGPL-3.0

PPM uses Qt for Python (PySide6) and the Qt 6 libraries under the GNU Lesser General Public License v3. They are linked dynamically: the Qt and PySide6 library files are separate files in the app's `ppm\_internal\PySide6` and `ppm\_internal\shiboken6` folders, and you may replace them with your own compatible builds. The source code of Qt and Qt for Python 6.12.1 is published by The Qt Company at https://download.qt.io/ and https://code.qt.io/. On request, the distributor of this app will also provide a copy of that source code for the exact version used.

## Not bundled

Development and test tools (pytest, mypy, ruff, black, PyInstaller, pikepdf, hypothesis and others) are used only to build and test the app and are not part of the download. PyInstaller's bootloader is used under its GPL-2.0 bootloader exception, which allows distributing the built program under any terms.
