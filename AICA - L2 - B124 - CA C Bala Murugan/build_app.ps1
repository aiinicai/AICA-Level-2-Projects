# Builds "dist\NSE Market Analysis.exe". Needs Python with the app's packages and PyInstaller.
Set-Location $PSScriptRoot
python -m PyInstaller --noconfirm --distpath dist --workpath "$env:TEMP\nse_app_build" build_app.spec
