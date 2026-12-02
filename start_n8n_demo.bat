@echo off
rem Starts n8n for the demo without a global install (needs Node.js; the first start downloads n8n and takes a few minutes).
set N8N_ENABLE_EXECUTE_COMMAND=true
set NODES_EXCLUDE=[]
set GENERIC_TIMEZONE=Asia/Muscat
set N8N_DIAGNOSTICS_ENABLED=false
set N8N_VERSION_NOTIFICATIONS_ENABLED=false
call npx --yes n8n start
