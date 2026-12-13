@echo off
title CA ORBIT - first-time setup
cd /d "%~dp0"

echo ============================================
echo   CA ORBIT - first-time setup
echo   Needs: Node.js LTS and PostgreSQL installed,
echo   an empty database named ca_orbit, and a
echo   .env.local file (copy .env.example and edit it).
echo ============================================
echo.

if not exist ".env.local" (
  echo .env.local not found. Copy .env.example to .env.local, put in your
  echo PostgreSQL password, then run this file again.
  pause
  exit /b 1
)

call npm install || goto :fail
call npx prisma generate || goto :fail
call npx prisma migrate deploy || goto :fail
call npx tsx prisma/seed.ts || goto :fail

echo.
echo Setup complete. Double-click start-ca-orbit.bat to open CA ORBIT.
pause
exit /b 0

:fail
echo.
echo Setup stopped because a step failed. Read the message above.
pause
exit /b 1
