@echo off
rem Builds PayrollTool.exe (one file, no console window) and copies it to your Desktop.
rem Needs Python installed and an internet connection. Run once; takes a few minutes.
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py
echo Installing build tools...
%PY% -m pip install --upgrade pip
%PY% -m pip install pyinstaller openpyxl xlrd reportlab
if errorlevel 1 goto failed
echo Building PayrollTool.exe ...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name PayrollTool --add-data "payroll_tool\rates_2026_27.json;payroll_tool" payroll_app.py
if not exist "dist\PayrollTool.exe" goto failed
copy /y "dist\PayrollTool.exe" "%USERPROFILE%\Desktop\PayrollTool.exe" >nul
echo.
echo DONE. PayrollTool.exe is on your Desktop. Double-click it to start.
pause
exit /b 0
:failed
echo.
echo The build did not finish. Take a screenshot of this window and send it to Claude.
pause
exit /b 1
