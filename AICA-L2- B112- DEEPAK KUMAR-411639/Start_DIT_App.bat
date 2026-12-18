@echo off
title D I T ^& Company. - Task Delegation App
cd /d "%~dp0"
echo ============================================================
echo   D I T ^& Company. - Chartered Accountants
echo   Starting Task Delegation App...
echo ============================================================
python -m streamlit run app.py
pause
