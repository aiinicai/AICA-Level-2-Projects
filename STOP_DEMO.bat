@echo off
rem Stops the mock Tally (9201), the engine bridge (9300) and n8n (5678).
for %%q in (9201 9300 5678) do for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":%%q " ^| findstr LISTENING') do taskkill /f /pid %%p >nul 2>&1
echo Demo stopped.
pause
