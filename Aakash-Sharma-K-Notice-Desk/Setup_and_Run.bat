@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto fail
%PY% gst_notice_desk.py --selftest
if errorlevel 1 goto fail
%PY% income_tax.py --selftest
if errorlevel 1 goto fail
%PY% closure.py --selftest
if errorlevel 1 goto fail
echo.
echo Setup complete. Opening GST Notice Desk...
%PY% gst_notice_desk.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo.
echo Something failed. Please send a photo of this window.
pause
