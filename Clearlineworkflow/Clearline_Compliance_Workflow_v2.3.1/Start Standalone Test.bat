@echo off
cd /d "%~dp0"
title Clearline Standalone Test
python server.py --pilot --open --port 0
pause
