param([string]$TaskName = "Cashflow Weekly Tally Sync")
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Host "Removed '$TaskName'."
