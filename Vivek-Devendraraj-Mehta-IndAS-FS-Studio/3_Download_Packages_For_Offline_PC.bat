@echo off
REM Run on a Windows PC WITH internet (same Python version as the offline PC).
REM Copy the whole folder (including "wheelhouse") to the offline PC, then run 1_Setup_Windows.bat there.
cd /d "%~dp0"
python -m pip download -r requirements.txt -d wheelhouse
echo Packages saved in the "wheelhouse" folder.
pause
