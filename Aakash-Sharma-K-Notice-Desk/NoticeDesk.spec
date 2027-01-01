# Builds NoticeDesk as one file. Use Build_EXE.bat on Windows.
import os, sys
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas = [("fonts", "fonts")] + collect_data_files("docx")
binaries, hidden = [], ["income_tax", "closure", "fetch", "replies", "ui", "gst_notice_desk"]
for package in ("customtkinter", "playwright"):
    d, b, h = collect_all(package)
    datas, binaries, hidden = datas + d, binaries + b, hidden + h

# Python 3.15: cryptography needs python3t.dll, which PyInstaller misses.
# Load cryptography here, then ask Windows where each DLL was actually loaded from.
if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    from cryptography.hazmat.bindings import _rust  # noqa: F401
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    for name in ("python3.dll", "python3t.dll"):
        handle = kernel32.GetModuleHandleW(name)
        if handle:
            path = ctypes.create_unicode_buffer(1024)
            kernel32.GetModuleFileNameW(handle, path, 1024)
            binaries.append((path.value, "."))
            print("NOTICE DESK: adding", path.value)
        else:
            print("NOTICE DESK: not needed on this PC:", name)
# Large libraries on this PC that the app does not use.
unused = ["numpy", "pandas", "pyarrow", "matplotlib", "scipy", "PyQt5", "PyQt6", "PySide2", "PySide6", "shiboken6", "PIL", "fontTools", "IPython"]
a = Analysis(["gst_notice_desk.py"], pathex=["."], binaries=binaries, datas=datas, hiddenimports=hidden, excludes=unused)
# Google ships a description file for every one of its services; only Gmail's is needed.
a.datas = [d for d in a.datas if "discovery_cache" not in d[0] or d[0].endswith("gmail.v1.json")]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="NoticeDesk", console=False, upx=False)
