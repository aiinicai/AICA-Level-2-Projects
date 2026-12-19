@echo off
cd /d "%~dp0"
echo Installing libraries from the official Python registry...
python -m pip install -r requirements.txt
python make_sample.py "Sample GL.xlsx"
echo Done. Now double-click Run_Vouching_Tool.bat
pause
