@echo off
rem Starts MyBusiness on this PC (http://localhost:47615) and opens it in your browser.
rem The first time, click "Install app" at the top to install MyBusiness as an app.
setlocal
set PORT=47615
cd /d "%~dp0"
powershell -NoProfile -Command "try{Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://localhost:%PORT%/manifest.webmanifest | Out-Null; exit 0}catch{exit 1}"
if errorlevel 1 (
  start "MyBusiness server" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0MyBusiness-Server.ps1" -Port %PORT%
  timeout /t 2 /nobreak >nul
)
start "" "http://localhost:%PORT%/index.html"
endlocal
