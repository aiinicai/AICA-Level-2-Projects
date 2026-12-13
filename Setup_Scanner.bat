@echo off
setlocal
set "installDir=%LOCALAPPDATA%\Journal Entry Risk Scanner"
set "appName=Journal_Entry_Risk_Scanner_Compact.exe"
set "sampleName=Manufacturing_Journal_Dump_v2.xlsx"

if not exist "%~dp0%appName%" goto missing
if not exist "%~dp0%sampleName%" goto missing
if not exist "%installDir%\" mkdir "%installDir%" || goto failed
copy /Y "%~dp0%appName%" "%installDir%\%appName%" >nul || goto failed
if not exist "%installDir%\%sampleName%" (
    copy /Y "%~dp0%sampleName%" "%installDir%\%sampleName%" >nul || goto failed
)
echo Installed in "%installDir%".
start "" "%installDir%\%appName%"
exit /b 0

:missing
echo Extract the entire ZIP and run Setup_Scanner.bat from the extracted folder.
pause
exit /b 1

:failed
echo Setup could not copy the files. Close any running copy of the scanner and try again.
pause
exit /b 1
