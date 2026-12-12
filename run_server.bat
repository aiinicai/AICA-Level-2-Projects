@echo off
REM 360 Audit of the Manpower - start the shared server (run this on the office machine)
cd /d "%~dp0"
if not exist venv ( python -m venv venv )
call venv\Scripts\activate
pip install -r requirements.txt
set AUDIT360_DATA=%~dp0audit360_data
streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.maxUploadSize 100
pause
