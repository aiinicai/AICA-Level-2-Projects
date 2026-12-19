@echo off
rem Shares the app with computers on the same office Wi-Fi or LAN.
rem If Windows Firewall asks, allow Python on PRIVATE networks only.
call "%~dp0Start_Local.bat" --network
