# Glimmer Tavern local launcher. All caches and temp files stay inside this folder.
# Usage: powershell -ExecutionPolicy Bypass -File .\start-local.ps1
# (ASCII only: Windows PowerShell 5.1 misreads UTF-8 files without BOM.)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$cache = Join-Path $PSScriptRoot '.cache'
foreach ($name in 'npm', 'pip', 'tmp', 'appdata', 'localappdata') {
    New-Item -ItemType Directory -Force (Join-Path $cache $name) | Out-Null
}
$env:npm_config_cache = "$cache\npm"
$env:PIP_CACHE_DIR = "$cache\pip"
$env:TEMP = "$cache\tmp"
$env:TMP = "$cache\tmp"
$env:APPDATA = "$cache\appdata"
$env:LOCALAPPDATA = "$cache\localappdata"
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:PYTHONUTF8 = '1'

function Assert-Success($step) { if ($LASTEXITCODE -ne 0) { throw "$step failed (exit $LASTEXITCODE)" } }

if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    Write-Host 'Created .env from .env.example. Fill in your keys, then run this script again to apply them.' -ForegroundColor Yellow
}

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { python -m venv .venv; Assert-Success 'venv' }
& $python -m pip install -q --disable-pip-version-check -r apps\api\requirements-dev.txt; Assert-Success 'pip install'
if (-not (Test-Path 'apps\web\node_modules')) { npm ci --prefix apps\web --no-fund --no-audit; Assert-Success 'npm ci' }
npm run build --prefix apps\web; Assert-Success 'web build'

$api = Start-Process $python -ArgumentList '-m uvicorn app.main:app --app-dir apps\api --host 127.0.0.1 --port 8000' -NoNewWindow -PassThru
try {
    Write-Host 'Open http://localhost:3000  (Ctrl+C to stop)' -ForegroundColor Green
    npm run start --prefix apps\web
}
finally {
    # The venv launcher spawns a child python process, so stop the whole tree.
    taskkill /PID $api.Id /T /F 2>$null | Out-Null
}
