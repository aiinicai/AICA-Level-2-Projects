<#
  Registers the weekly Windows scheduled task.
  Run once in PowerShell on the PC/server where TallyPrime runs:

      powershell -ExecutionPolicy Bypass -File .\install_weekly_task.ps1 -DayOfWeek Monday -Time 08:00

  The task runs only while you are logged on (TallyPrime is a desktop application and must be open).
  If the PC was off at the scheduled time, it runs as soon as possible afterwards (StartWhenAvailable).
  NOT TESTED ON WINDOWS in the build environment - run it once manually from Task Scheduler ("Run") and read the log.
#>
param(
  [string]$DayOfWeek = "Monday",
  [string]$Time      = "08:00",
  [string]$Python    = "python",
  [string]$TaskName  = "Cashflow Weekly Tally Sync"
)
$dir    = Split-Path -Parent $MyInvocation.MyCommand.Path
$action = New-ScheduledTaskAction -Execute $Python -Argument "`"$dir\weekly_workflow.py`"" -WorkingDirectory $dir
$trigger  = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DayOfWeek -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
            -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
  -Description "Weekly: read Tally payables, update the cashflow workbook, write the weekly report" -Force | Out-Null
Write-Host "Registered '$TaskName': every $DayOfWeek at $Time. Test now with: Start-ScheduledTask -TaskName '$TaskName'"
