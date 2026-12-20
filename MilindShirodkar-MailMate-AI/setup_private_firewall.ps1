# Narrowly scoped Windows Firewall configuration for MailMate AI Reminder API (Phase 7)
# Run in an Administrator PowerShell prompt:
#   powershell -ExecutionPolicy Bypass -File .\setup_private_firewall.ps1

$ErrorActionPreference = "Stop"
$RuleName = "MailMate AI Reminder API (Private LAN)"
$Port = 8000

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    Write-Host "ERROR: Please run this script in an Administrator PowerShell window!" -ForegroundColor Red
    Write-Host "Right-click Start -> Terminal (Admin) / PowerShell (Admin), then re-run." -ForegroundColor Yellow
    exit 1
}

Write-Host "1. Checking current Wi-Fi network profile..." -ForegroundColor Cyan
$wifiProfiles = Get-NetConnectionProfile | Where-Object { $_.InterfaceAlias -like "*Wi-Fi*" }
foreach ($prof in $wifiProfiles) {
    if ($prof.NetworkCategory -ne "Private") {
        Write-Host "   Setting '$($prof.Name)' ($($prof.InterfaceAlias)) to Private..." -ForegroundColor Yellow
        Set-NetConnectionProfile -InterfaceIndex $prof.InterfaceIndex -NetworkCategory Private
    } else {
        Write-Host "   '$($prof.Name)' is already Private." -ForegroundColor Green
    }
}

Write-Host "2. Configuring narrowly scoped Windows Firewall rule (TCP $Port, Private, LocalSubnet only)..." -ForegroundColor Cyan
$existing = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
if ($existing) {
    Remove-NetFirewallRule -DisplayName $RuleName
}

New-NetFirewallRule `
    -DisplayName $RuleName `
    -Direction Inbound `
    -Protocol TCP `
    -LocalPort $Port `
    -RemoteAddress LocalSubnet `
    -Profile Private `
    -Action Allow `
    -Description "Allows Tasker on the same private Wi-Fi subnet to poll MailMate AI Reminder API on port 8000." | Out-Null

Write-Host "Done! Firewall rule '$RuleName' is active for Private LAN only." -ForegroundColor Green
