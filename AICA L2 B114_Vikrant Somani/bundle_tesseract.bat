@echo off
rem Copies your installed Tesseract (UB Mannheim build) into .\Tesseract-OCR so the project runs without a separate install.
set SRC=C:\Program Files\Tesseract-OCR
if not exist "%SRC%\tesseract.exe" set SRC=C:\Program Files (x86)\Tesseract-OCR
if not exist "%SRC%\tesseract.exe" (echo Tesseract not found. Install it first from https://github.com/UB-Mannheim/tesseract/wiki & pause & exit /b 1)
xcopy /Y /Q "%SRC%\*.exe" "%~dp0Tesseract-OCR\" >nul
xcopy /Y /Q "%SRC%\*.dll" "%~dp0Tesseract-OCR\" >nul
xcopy /Y /Q "%SRC%\tessdata\eng.traineddata" "%~dp0Tesseract-OCR\tessdata\" >nul
xcopy /Y /Q "%SRC%\tessdata\osd.traineddata" "%~dp0Tesseract-OCR\tessdata\" >nul
xcopy /E /I /Y /Q "%SRC%\tessdata\configs" "%~dp0Tesseract-OCR\tessdata\configs" >nul
echo Done. Tesseract is now inside this folder.
pause
