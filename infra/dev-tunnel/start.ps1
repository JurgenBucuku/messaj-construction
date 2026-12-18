# Opens the local Messaj Construction stack on a temporary Cloudflare Quick Tunnel URL (https://*.trycloudflare.com).
# Requires: `docker compose up -d` (web container on :3002). Stop with stop.ps1.
$compose = Join-Path $PSScriptRoot 'docker-compose.yml'
$urlFile = Join-Path $PSScriptRoot '.public-url.txt'

$running = docker compose -f $compose ps --status running --services
if ($running -contains 'tunnel' -and (Test-Path $urlFile)) {
    Write-Host ('Tunnel already running: ' + (Get-Content $urlFile -Raw).Trim())
    return
}
try {
    Invoke-WebRequest 'http://localhost:3002/' -UseBasicParsing -TimeoutSec 20 | Out-Null
} catch { throw 'Start Messaj Construction first: docker compose up -d (web on http://localhost:3002).' }

docker compose -f $compose up -d --force-recreate tunnel
$url = $null
for ($i = 0; $i -lt 30 -and -not $url; $i++) {
    $log = (docker compose -f $compose logs --no-color tunnel 2>&1 | Out-String)
    if ($log -match 'https://[a-z0-9-]+\.trycloudflare\.com') { $url = $Matches[0] } else { Start-Sleep 2 }
}
if (-not $url) { docker compose -f $compose down; throw 'Quick Tunnel did not return a URL.' }

Set-Content -Path $urlFile -Value $url -Encoding ascii
Write-Host "`nMessaj Construction public URL: $url" -ForegroundColor Yellow
Write-Host 'Still works locally at http://localhost:3002. Stop with: .\infra\dev-tunnel\stop.ps1'
