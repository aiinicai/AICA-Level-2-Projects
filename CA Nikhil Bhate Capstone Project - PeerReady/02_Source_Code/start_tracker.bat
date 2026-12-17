@echo off
REM Serves the PeerReady Tracker PWA locally at http://localhost:8600 (for demos/video)
cd /d "%~dp0pwa_tracker"
start "" http://localhost:8600
python -m http.server 8600
