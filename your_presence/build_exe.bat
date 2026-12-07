@echo off
rem Rebuilds download\YourPresence.exe after code changes. Needs Python + PyInstaller.
cd /d "%~dp0"
python -m pip install --quiet pyinstaller flask waitress pillow
python -c "from PIL import Image; Image.open('static/icon-512.png').save('build_icon.ico', sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
python -m PyInstaller --noconfirm --clean --onefile --console --name YourPresence --icon build_icon.ico ^
  --add-data "templates;templates" --add-data "static;static" ^
  --hidden-import waitress --hidden-import seed --hidden-import planner ^
  --distpath download --workpath "%TEMP%\yp_build" --specpath "%TEMP%\yp_build" run_app.py
del build_icon.ico
echo.
echo Done: download\YourPresence.exe
pause
