param([ValidateRange(1024,65535)][int]$Port = 8715)
$ErrorActionPreference = 'Stop'
$Project = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Project '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $Python) -or !(Test-Path -LiteralPath (Join-Path $Project 'frontend\dist\index.html'))) {
    throw 'Run python scripts/setup_offline.py once before starting the research edition.'
}
Push-Location -LiteralPath $Project
try {
    Write-Output "SpyGlass research edition   http://127.0.0.1:$Port/"
    & $Python -m uvicorn backend.main:app --host 127.0.0.1 --port $Port --no-proxy-headers --no-access-log
} finally {
    Pop-Location
}
