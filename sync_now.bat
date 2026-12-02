@echo off
REM Template for the scheduled sync. Edit the two paths, then point Windows Task Scheduler at this file.
cd /d "%~dp0"
python tally_cashflow_sync.py --workbook "C:\Finance\Cashflow\Consolidated_Cashflow.xlsx" --source tally --backup-dir "C:\Finance\Cashflow\backups" >> "C:\Finance\Cashflow\sync_log.txt" 2>&1
