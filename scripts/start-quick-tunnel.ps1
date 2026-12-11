param([int]$Port = 8001, [string]$Cloudflared = "")
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
if (-not $Cloudflared) {
    $bundled = Join-Path $projectRoot 'tools/cloudflared.exe'
    if (Test-Path -LiteralPath $bundled) { $Cloudflared = $bundled }
    else { $Cloudflared = (Get-Command cloudflared -ErrorAction Stop).Source }
}
$base = "http://127.0.0.1:$Port"
$health = Invoke-RestMethod -Uri "$base/api/health" -TimeoutSec 5
if ($health.mode -ne 'backend') { throw 'Expected the local backend, not a gateway.' }
$status = 0
try { $status = [int](Invoke-WebRequest -Uri "$base/api/session" -TimeoutSec 5).StatusCode }
catch {
    if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
    else { throw }
}
if ($status -ne 403) { throw 'Refusing to expose an API without Backend Token protection. Start without -LocalOnly.' }
Write-Host 'Temporary tunnel: keep this terminal and the API running. No domain is required.'
Write-Host 'Set only BACKEND_URL on your own Render service to the printed HTTPS URL, then deploy.'
Write-Host 'The URL changes after restarting. Never paste Google secrets or the .env file into public logs.'
& $Cloudflared tunnel --url $base --no-autoupdate
