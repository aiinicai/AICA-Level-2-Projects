@echo off
REM Download every package the Studio needs into .\wheelhouse so it can be
REM installed on a computer with no internet (run.bat uses it automatically).
REM
REM Run this on a computer WITH internet, using the same Python version
REM (for example 3.12) that the offline computer will use:
REM   make_wheelhouse.bat 3.12
REM Without an argument the newest Python found by the "py" launcher is used.
setlocal EnableExtensions
cd /d "%~dp0"

set "VER=%~1"
if "%VER%"=="" (
  set "PYCMD=py -3"
) else (
  set "PYCMD=py -%VER%"
)
%PYCMD% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || (
  echo Python 3.11 or newer was not found for "%PYCMD%".
  exit /b 1
)

if exist wheelhouse rmdir /s /q wheelhouse
mkdir wheelhouse
%PYCMD% -m pip download --disable-pip-version-check --only-binary=:all: -d wheelhouse -r requirements.lock.txt
if errorlevel 1 (
  echo.
  echo Download failed. Pinned versions may not have wheels for this Python version;
  echo try another version, e.g. make_wheelhouse.bat 3.13
  exit /b 1
)
%PYCMD% -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}', end='')" > wheelhouse\PYTHON_VERSION.txt
echo.
echo Wheelhouse ready for Python:
type wheelhouse\PYTHON_VERSION.txt
echo.
echo Copy the whole folder (including "wheelhouse") to the offline computer and run run.bat.
