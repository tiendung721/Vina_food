$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    & py -3.12 -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python venv setup failed' }
    & $pythonPath -m pip install -r (Join-Path $projectRoot 'requirements-dev.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
}
& $pythonPath (Join-Path $PSScriptRoot 'setup_local.py')
if ($LASTEXITCODE -ne 0) { throw 'Local setup failed' }
$secretPath = Join-Path $projectRoot '.env'
if ($env:OS -eq 'Windows_NT') {
    $currentIdentity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    & icacls $secretPath /inheritance:r /grant:r "$($currentIdentity):(R,W)" 'SYSTEM:(F)' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Cannot restrict .env permissions' }
    $runtimePath=Join-Path $projectRoot 'data'
    & icacls $runtimePath /inheritance:r /grant:r "$($currentIdentity):(OI)(CI)(F)" 'SYSTEM:(OI)(CI)(F)' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Cannot restrict runtime data permissions' }
}
Write-Output 'Secrets are stored locally in .env; do not share this file.'
