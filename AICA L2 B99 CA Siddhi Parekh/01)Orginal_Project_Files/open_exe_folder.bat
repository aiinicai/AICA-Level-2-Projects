@echo off
setlocal DisableDelayedExpansion
call "%~dp0runtime_paths.bat"
if errorlevel 1 exit /b 1
if not exist "%PL_ROOT%\dist\PeerLens_Assurance\PeerLens_Assurance.exe" (
 echo No one-folder executable found. Run build_exe.bat first.
 pause
 exit /b 1
)
explorer "%PL_ROOT%\dist\PeerLens_Assurance"
exit /b 0
