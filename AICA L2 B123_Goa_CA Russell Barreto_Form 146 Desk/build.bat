@echo off
REM Builds Form146Desk.exe (single file) on a Windows PC with Python 3.11+ installed.
python -m venv .venv
call .venv\Scripts\activate
pip install -r requirements.txt pyinstaller
REM portal_fields.json and rbi_subcodes.json must travel inside the .exe (read at start-up)
pyinstaller --noconfirm --onefile --windowed --name Form146Desk --add-data "f146\portal_fields.json;f146" --add-data "f146\rbi_subcodes.json;f146" run.py
echo.
echo Built: dist\Form146Desk.exe
pause
