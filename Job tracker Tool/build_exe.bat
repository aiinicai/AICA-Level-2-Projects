@echo off
rem Rebuilds JobTracker.exe from the Python files. Needs Python 3.12 from python.org.
cd /d "%~dp0"
py -3.12 -m venv "%TEMP%\jobtracker_venv" || goto :fail
call "%TEMP%\jobtracker_venv\Scripts\activate.bat"
python -m pip install -r requirements.txt || goto :fail
python -m PyInstaller --noconfirm --onefile --windowed --name JobTracker --collect-all jobspy --collect-all curl_cffi --collect-data docx --exclude-module pandas --exclude-module numpy --exclude-module tzdata --exclude-module lxml.objectify --exclude-module lxml.html --exclude-module lxml.isoschematron --exclude-module lxml.sax --exclude-module pydoc_data --optimize 2 --distpath . --workpath "%TEMP%\jobtracker_build" --specpath "%TEMP%\jobtracker_build" job_tracker.py || goto :fail
echo.
echo Built JobTracker.exe in this folder.
pause
exit /b 0
:fail
echo.
echo Build failed. Read the message above.
pause
exit /b 1
