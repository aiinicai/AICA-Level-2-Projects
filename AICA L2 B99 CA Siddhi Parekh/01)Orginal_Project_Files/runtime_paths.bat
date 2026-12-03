@echo off
rem Called by all launch, setup, test and build scripts. Do not use setlocal here.
if not defined LOCALAPPDATA (
 echo LOCALAPPDATA is not available. Use a normal Windows user session.
 exit /b 1
)
set "PL_ROOT=%LOCALAPPDATA%\PL12R1"
set "PL_ENV=%PL_ROOT%\v"
set "PL_PY=%PL_ENV%\Scripts\python.exe"
set "PL_READY=%PL_ROOT%\runtime-ready.txt"
set "PL_TMP=%PL_ROOT%\tmp"
exit /b 0
