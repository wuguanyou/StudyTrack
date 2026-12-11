param([string]$Python = "", [switch]$LocalOnly, [switch]$SQLite, [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath '.env')) { throw 'Run python scripts/secrets_setup.py first.' }
foreach ($line in Get-Content -LiteralPath '.env') {
    if ($line -match '^([A-Z_]+)=(.*)$') { [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process') }
}
if ($LocalOnly) {
    $env:APP_MODE = 'backend'
    $env:APP_ENV = 'development'
    $env:PUBLIC_URL = "http://127.0.0.1:$Port"
    $env:REQUIRE_BACKEND_TOKEN = '0'
}
if ($SQLite) { [Environment]::SetEnvironmentVariable('ACCESS_DATABASE_PATH', $null, 'Process') }
$env:HOST = '127.0.0.1'
$env:PORT = [string]$Port
if (-not $Python) {
    $Python = if (Test-Path -LiteralPath '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
}
& $Python app.py
