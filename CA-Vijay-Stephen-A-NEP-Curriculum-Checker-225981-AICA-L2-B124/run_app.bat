@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto :error
python -m streamlit run app.py --server.address localhost
goto :eof
:error
echo Installation failed. Check that Python is installed and you are online.
pause
