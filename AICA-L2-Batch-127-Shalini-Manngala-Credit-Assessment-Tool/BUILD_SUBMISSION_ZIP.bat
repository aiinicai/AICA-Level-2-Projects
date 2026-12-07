@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo  ICAT capstone - build the single ZIP
echo ============================================
if not exist "04_Executable_Files\InnovativeCreditAssessmentTool.exe" (
  echo.
  echo  The EXE is not in 04_Executable_Files yet.
  echo  Copy C:\ICAT\dist\InnovativeCreditAssessmentTool.exe into the folder 04_Executable_Files and run this again.
  pause
  exit /b 1
)
set ZIPNAME=AICA-L2-Batch-127-Shalini-Manngala-Credit-Assessment-Tool.zip
if exist "..\%ZIPNAME%" del "..\%ZIPNAME%"
powershell -NoProfile -Command "Compress-Archive -Path '%~dp0*' -DestinationPath '%~dp0..\%ZIPNAME%' -Force"
if errorlevel 1 ( echo Could not create the ZIP. & pause & exit /b 1 )
echo.
echo  Done. The ZIP is here:  %~dp0..\%ZIPNAME%
for %%F in ("%~dp0..\%ZIPNAME%") do echo  Size: %%~zF bytes
echo  Upload this one file in the Google Form.
pause
