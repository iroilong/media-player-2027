$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $appRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Missing .venv. Create it and install requirements.txt first.'
}
& $python (Join-Path $appRoot 'main.py') @args
exit $LASTEXITCODE
