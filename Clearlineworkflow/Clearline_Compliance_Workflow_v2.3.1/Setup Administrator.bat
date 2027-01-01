@echo off
cd /d "%~dp0"
title Clearline - Setup Administrator
python server.py --setup-admin
pause
