$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    $env:PYTHONUTF8='1'
    & docker compose config --quiet
    if($LASTEXITCODE -ne 0){throw 'Compose config failed'}
    $health=Invoke-RestMethod 'http://127.0.0.1:8080/health/ready'
    if($health.status -ne 'ready'){throw 'Backend not ready'}
    $env:VINAFOOD_RUN_INTEGRATION='1'
    & '.\.venv\Scripts\python.exe' -m pytest -q
    if($LASTEXITCODE -ne 0){throw 'Python tests failed'}
    Push-Location frontend
    try {
        & npm.cmd test
        if($LASTEXITCODE -ne 0){throw 'DOM tests failed'}
        & npm.cmd run build
        if($LASTEXITCODE -ne 0){throw 'Frontend build failed'}
        & npm.cmd run test:e2e
        if($LASTEXITCODE -ne 0){throw 'Browser tests failed'}
    } finally {Pop-Location}
} finally {
    Remove-Item Env:VINAFOOD_RUN_INTEGRATION -ErrorAction SilentlyContinue
    Pop-Location
}
