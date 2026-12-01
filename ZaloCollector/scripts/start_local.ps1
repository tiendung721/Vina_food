$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot 'setup_local.ps1')
Push-Location $projectRoot
try {
    & docker compose config --quiet
    if($LASTEXITCODE -ne 0){throw 'Compose configuration failed'}
    & docker compose up -d --build
    if($LASTEXITCODE -ne 0){throw 'Docker startup failed'}
    Write-Output 'Dashboard: http://127.0.0.1:8080'
    Write-Output 'PAD and Windows Agent are started separately; see README.md.'
} finally {Pop-Location}
