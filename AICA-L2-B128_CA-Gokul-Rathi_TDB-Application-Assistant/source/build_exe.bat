@echo off
REM Builds TDB_Application_Assistant.exe on Windows (needs Python 3.10+ from python.org).
python -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :err
python test_core.py || goto :err
python test_store.py || goto :err
python test_fin.py || goto :err
pyinstaller --noconfirm --onefile --windowed --name TDB_Application_Assistant app.py || goto :err
echo.
echo Done. The program is in the dist folder: dist\TDB_Application_Assistant.exe
pause
exit /b 0
:err
echo Build failed. Please send the messages above.
pause
exit /b 1
