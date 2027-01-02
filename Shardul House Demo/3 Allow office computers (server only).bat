@echo off
title Shardul House - firewall permission
rem Run once on the SERVER computer only. Lets the other office computers reach
rem the Shardul House server, and nothing else: one port, this network only.
net session >nul 2>nul
if not errorlevel 1 goto allowed
echo Windows will now ask for permission. Please click Yes.
powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
exit /b
:allowed
netsh advfirewall firewall delete rule name="Shardul House Demo Server" >nul 2>nul
netsh advfirewall firewall add rule name="Shardul House Demo Server" dir=in action=allow protocol=TCP localport=47471 remoteip=localsubnet profile=any
if errorlevel 1 goto failed
echo.
echo Done. The other office computers can now connect to this one.
pause
exit /b 0
:failed
echo.
echo The permission could not be added. Please send a photo of this window.
pause
exit /b 1
