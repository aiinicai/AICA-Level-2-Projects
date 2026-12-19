# Third-Party Notices – DocVault AI

DocVault AI was developed by CA Saurabh Subhash Desai for the ICAI AICA Level 2 capstone. It uses the open-source components listed below. **Each component remains under its own licence.** The full package inventory, with versions, is in
`licences/THIRD_PARTY_LICENSES.md`, and the licence texts shipped by each package are in `licences/texts/`.

*This file is a good-faith compliance record prepared for an educational project. It is not legal advice.*

## 1. Qt and PySide6 – GNU LGPL v3

| Component | Version | Licence used | Upstream source code |
|---|---|---|---|
| Qt 6 libraries (Qt6Core, Qt6Gui, Qt6Widgets, Qt6PrintSupport, Qt6Svg, Qt6OpenGL and platform/style/image plugins) | 6.12.1 | LGPL-3.0-only | https://download.qt.io/official_releases/qt/ (Qt 6.12 source archives) · https://code.qt.io/ |
| PySide6 (Qt for Python) bindings | 6.12.1 | LGPL-3.0-only | https://code.qt.io/cgit/pyside/pyside-setup.git (tag v6.12.1) · source distribution on https://pypi.org/project/PySide6/ |
| Shiboken6 runtime | 6.12.1 | LGPL-3.0-only | same repository as PySide6 |

PySide6 and Qt are offered under a choice of licences (`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`, or a
commercial Qt licence). DocVault AI uses them under the **LGPL-3.0**. It does not hold a commercial Qt licence.
The `LicenseRef-Qt-Commercial.txt` file copied from the PySide6 wheels is only an informational notice about Qt's
commercial option.

**How DocVault AI meets the LGPL-3.0 conditions**

1. **Unmodified.** Qt and PySide6 are used exactly as published on PyPI (PySide6-Essentials 6.12.1). No Qt or
   PySide6 source code has been changed.
2. **Dynamic linking and replaceability.** In the Windows executable build, the Qt libraries (`Qt6*.dll` and
   `plugins\`) and the PySide6/Shiboken6 modules (`*.pyd`, `*.dll`, `*.py`) are separate files in
   `DocVaultAI\_internal\PySide6\` and `DocVaultAI\_internal\shiboken6\`. They are not compiled into the
   application. You may replace them with compatible modified versions built from the source above, for example
   by building PySide6 6.12.x yourself and overwriting those files. When run from source, PySide6 is an ordinary
   pip package that you can replace in the virtual environment.
3. **Notice and licence texts.** This notice ships with the source package and the executable package, and the
   GNU LGPL v3 and GNU GPL v3 texts are included in `licences/lgpl-3.0.txt` and `licences/gpl-3.0.txt`.
4. **Source code.** The complete corresponding source code of these unmodified libraries is publicly available
   from the upstream locations above. On request, Saurabh Subhash Desai will also provide a copy of that source
   code, for the version distributed, at no more than the cost of providing it.
5. **No restriction on debugging.** Recipients retain the rights granted by LGPL-3.0, including modification for their own use and reverse engineering to the extent needed to debug modifications of these libraries.

## 2. Other components bundled in the executable

| Component | Licence | Notes |
|---|---|---|
| Python 3.15 runtime and standard library | PSF-2.0 | `python315.dll`, `python3*.dll`, base library |
| OpenSSL (`libcrypto-3.dll`, `libssl-3.dll`) | Apache-2.0 | shipped with the Python runtime |
| SQLite (`sqlite3.dll`) | Public domain | |
| libffi (`libffi-8.dll`) | MIT | shipped with the Python runtime |
| Microsoft Visual C++ runtime (`VCRUNTIME140*.dll`, `msvcp140*.dll`) | Microsoft redistributable licence | redistributed as permitted for applications |
| NumPy (with OpenBLAS) | BSD-3-Clause and bundled BSD/MIT/Zlib components | |
| SciPy (with `libscipy_openblas`) | BSD-3-Clause, plus the bundled-library terms listed in SciPy's own licence file (OpenBLAS: BSD-3-Clause; GCC/gfortran runtime: GPL-3.0 with the GCC Runtime Library Exception) | the exception permits redistribution within non-GPL software; see `licences/texts/scipy/` |
| scikit-learn, joblib, threadpoolctl | BSD-3-Clause | |
| watchdog | Apache-2.0 | |
| pypdf | BSD-3-Clause | |
| Pillow (image libraries such as libjpeg, libpng, zlib, libtiff, libwebp, libavif and FreeType, statically linked into its modules) | MIT-CMU and the bundled libraries' permissive licences; FreeType is used under the FreeType Licence (FTL) | |
| python-docx | MIT | |
| lxml (with libxml2 and libxslt) | BSD-3-Clause; libxml2 and libxslt are MIT | |
| openpyxl, et_xmlfile | MIT | |
| ReportLab | BSD | |
| cryptography (Rust extension) | Apache-2.0 OR BSD-3-Clause | |
| cffi, pycparser | MIT-0, BSD-3-Clause | |
| charset-normalizer | MIT | |
| packaging | Apache-2.0 OR BSD-2-Clause | |
| pytesseract | Apache-2.0 | wrapper only |
| PyInstaller bootloader | GPL-2.0 with the PyInstaller bootloader exception | the exception permits distributing the built executable under the developer's own terms |

## 3. Components used but not bundled

| Component | Licence | Notes |
|---|---|---|
| Tesseract OCR | Apache-2.0 | optional; installed separately by the user and not redistributed |
| Arial and Segoe MDL2 Assets fonts | Microsoft | already installed with Windows; not redistributed |
| pytest, PyInstaller (build tools) | MIT; GPL-2.0 with exception | development only; not part of the running application |

## 4. Your rights

If any statement in this file conflicts with a third-party licence, the third-party licence prevails for that
component.
