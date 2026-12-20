@echo off
rem Builds dist\ProjectReportAI.exe. Run inside the virtual environment (see BUILD_EXE.md).
pyinstaller --noconfirm --onefile --name ProjectReportAI --collect-all streamlit --copy-metadata streamlit --collect-all docx --hidden-import platformdirs --collect-submodules pkg_resources --add-data "ProjectReportAI.py;." launcher.py
echo.
echo Done. The program is in dist\ProjectReportAI.exe
pause
