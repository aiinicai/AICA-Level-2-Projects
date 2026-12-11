param([switch]$Volumes)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. (Join-Path $PSScriptRoot "lib.ps1")

$args = @("-f", "infra/compose.yml", "down")
if ($Volumes) { $args += "-v" }
Invoke-DockerCompose -ComposeArgs $args