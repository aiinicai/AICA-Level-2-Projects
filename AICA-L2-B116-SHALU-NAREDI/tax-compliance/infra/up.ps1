# Start the stack with Docker Compose.
param(
    [switch]$DepsOnly,
    [switch]$Build
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. (Join-Path $PSScriptRoot "lib.ps1")

$file = if ($DepsOnly) { "infra/compose.deps.yml" } else { "infra/compose.yml" }
$composeArgs = @("-f", $file, "up", "-d")
if ($Build -and -not $DepsOnly) { $composeArgs += "--build" }

Invoke-DockerCompose -ComposeArgs $composeArgs
Write-Host "Done. See infra/docker.md for URLs."