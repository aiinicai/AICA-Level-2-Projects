@echo off
rem Starts n8n on the Tally PC with the settings this workflow needs.
rem Run once after installing n8n (npm install -g n8n). Keep this window open, or register it as a startup task.
set N8N_ENABLE_EXECUTE_COMMAND=true
set NODES_EXCLUDE=[]
set GENERIC_TIMEZONE=Asia/Muscat
set TZ=Asia/Muscat
set N8N_DIAGNOSTICS_ENABLED=false
set N8N_VERSION_NOTIFICATIONS_ENABLED=false
n8n start
