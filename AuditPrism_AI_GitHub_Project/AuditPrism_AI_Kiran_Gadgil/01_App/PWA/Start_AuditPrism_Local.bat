@echo off
rem Starts AuditPrism AI on this computer at http://localhost:8765 (Windows built-in PowerShell, nothing installed)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0serve_local.ps1"
