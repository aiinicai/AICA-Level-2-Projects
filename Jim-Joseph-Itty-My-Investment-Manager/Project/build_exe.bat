@echo off
rem Builds a smaller exe in a clean environment. The old exe is not touched.
setlocal
set "BUILD=%TEMP%\mim_build"
if exist "%BUILD%" rmdir /s /q "%BUILD%"
python -m venv "%BUILD%\venv" || goto fail
"%BUILD%\venv\Scripts\python.exe" -m pip install openpyxl pymupdf pyinstaller || goto fail
"%BUILD%\venv\Scripts\python.exe" -m PyInstaller --onefile --windowed --name Myinvestmentmanager --distpath "%~dp0small_exe" --workpath "%BUILD%\work" --specpath "%BUILD%" "%~dp0share_tracker.py" || goto fail
echo.
echo Done. The new exe is in the small_exe folder.
pause
exit /b 0
:fail
echo.
echo Build failed. Please take a screenshot of this window.
pause
exit /b 1
