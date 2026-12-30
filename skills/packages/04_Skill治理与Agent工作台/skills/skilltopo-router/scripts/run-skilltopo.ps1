$ErrorActionPreference = 'Stop'

$cmd = Get-Command skilltopo -ErrorAction SilentlyContinue
if ($cmd) {
    & $cmd.Source @args
    exit $LASTEXITCODE
}

$candidateRoots = @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\Scripts'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\Scripts'),
    (Join-Path $env:APPDATA 'Python\Python312\Scripts'),
    (Join-Path $env:APPDATA 'Python\Python311\Scripts')
)

foreach ($root in $candidateRoots) {
    $exe = Join-Path $root 'skilltopo.exe'
    if (Test-Path -LiteralPath $exe) {
        & $exe @args
        exit $LASTEXITCODE
    }
}

Write-Error "skilltopo CLI was not found. Install it from source with the Python used by Codex, or add Python's Scripts directory to PATH."
exit 127
