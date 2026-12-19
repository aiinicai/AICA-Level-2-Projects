@echo off
cd /d "%~dp0"
echo Building single-click GSTR1_Tally_Pipeline.exe ...
python -m PyInstaller --noconfirm --onefile --windowed ^
    --name "GSTR1_Tally_Pipeline" ^
    --icon "%~dp002_Source_Code\assets\app_icon.ico" ^
    --distpath "%~dp0." ^
    --workpath "%TEMP%\gstr1_pyinstaller_build" ^
    --specpath "%TEMP%\gstr1_pyinstaller_build" ^
    --paths "%~dp002_Source_Code" ^
    --add-data "%~dp002_Source_Code\database\schema.sql;database" ^
    --add-data "%~dp001_Prompts;01_Prompts" ^
    --add-data "%~dp002_Source_Code\assets;assets" ^
    --hidden-import "PyQt6" ^
    --hidden-import "pymupdf" ^
    --hidden-import "openpyxl" ^
    --hidden-import "bootstrap" ^
    --hidden-import "ui_theme" ^
    --hidden-import "ui_dialogs" ^
    "%~dp002_Source_Code\main_app.py"
if %errorlevel% neq 0 (
    echo Build failed!
    pause
    exit /b 1
)
echo Build complete: GSTR1_Tally_Pipeline.exe
