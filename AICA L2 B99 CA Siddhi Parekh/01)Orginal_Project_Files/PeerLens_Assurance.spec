# -*- mode: python ; coding: utf-8 -*-
# Build on Windows x64 only. Default one-folder; set PEERLENS_ONEFILE=1 for experimental single-file.
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files
root=Path(SPECPATH).resolve()
onefile=os.environ.get('PEERLENS_ONEFILE')=='1'
datas=[(str(root/'resources'),'resources')]+collect_data_files('reportlab')
a=Analysis([str(root/'main.py')],pathex=[str(root)],binaries=[],datas=datas,hiddenimports=['xlrd','argon2','_argon2_cffi_bindings','cryptography.hazmat.bindings._rust','reportlab.pdfbase._fontdata','xlsxwriter','openpyxl'],hookspath=[],hooksconfig={},runtime_hooks=[],excludes=['PyQt5','PyQt6','PySide2','PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets'],noarchive=False)
pyz=PYZ(a.pure)
opts=dict(name='PeerLens_Assurance',debug=False,strip=False,upx=False,console=False,icon=str(root/'resources/PeerLens.ico'),version=str(root/'windows_version.txt'))
if onefile:
    exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],**opts)
else:
    exe=EXE(pyz,a.scripts,[],exclude_binaries=True,**opts)
    coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='PeerLens_Assurance')
