param(
    [Parameter(Mandatory=$true)]
    [string[]]$Path
)
$ErrorActionPreference = 'Stop'
$padInstallRoot = (Get-AppxPackage Microsoft.PowerAutomateDesktop | Select-Object -First 1).InstallLocation
if (-not $padInstallRoot) { throw 'Power Automate Desktop package not found' }
$padLanguageAssembly = [System.Reflection.Assembly]::LoadFrom(
    (Join-Path $padInstallRoot 'Microsoft.Flow.RPA.Desktop.Robin.Language.dll'))
$hasFailure = $false
foreach ($flowFile in $Path) {
    $resolvedFlow = (Resolve-Path -LiteralPath $flowFile).Path
    $parser = New-Object Microsoft.Flow.RPA.Desktop.Robin.Language.Parsing.LangParser -ArgumentList $false
    try {
        $statements = $parser.GetStatements([string](Get-Content -Raw -Encoding UTF8 -LiteralPath $resolvedFlow), $false)
        if ($parser.Errors.Count -ne 0) { throw 'PAD_PARSE_ERRORS' }
        [pscustomobject]@{File=$resolvedFlow;Syntax='PASS';Statements=$statements.Count;Errors=0}
    } catch {
        $hasFailure = $true
        [pscustomobject]@{File=$resolvedFlow;Syntax='FAIL';Statements=0;Errors=$parser.Errors.Count;Reason='PAD_SYNTAX_ERROR'}
    }
}
if ($hasFailure) { exit 1 }
