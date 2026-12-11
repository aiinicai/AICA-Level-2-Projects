# Install Next.js dependencies (handles corporate npm TLS issues)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .npmrc)) {
    Copy-Item .npmrc.example .npmrc
    Add-Content .npmrc "strict-ssl=false"
}

if (Test-Path node_modules) {
    Write-Host "Removing partial node_modules (stop other npm/node processes if this fails)..."
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    cmd /c "rmdir /s /q node_modules" *> $null
    $ErrorActionPreference = $prevEap
    if (Test-Path node_modules) {
        Remove-Item -Recurse -Force node_modules -ErrorAction SilentlyContinue
    }
}

npm install
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "Web dependencies installed."