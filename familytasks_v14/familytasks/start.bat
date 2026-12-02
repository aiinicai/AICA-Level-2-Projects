@echo off
REM Family Tasks - double-click to start. Keep this window open (minimise it).
cd /d "%~dp0"
set TZ=Asia/Kolkata
if not exist data mkdir data
set FAMILYTASKS_DB=%~dp0data\familytasks.db
set FAMILYTASKS_BACKUP_DIR=%~dp0data\backups
python -m pip install -q -r requirements.txt
echo Open http://localhost:8000 on this computer, or http://THIS-PC-IP:8000 on phones (same Wi-Fi).
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
