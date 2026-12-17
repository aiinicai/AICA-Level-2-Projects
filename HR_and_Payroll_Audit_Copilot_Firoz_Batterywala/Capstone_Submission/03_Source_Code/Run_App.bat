@echo off
cd /d "%~dp0"
python hr_payroll_audit_copilot.py
if errorlevel 1 pause
