# Closes the Messaj Construction Cloudflare Quick Tunnel.
$compose = Join-Path $PSScriptRoot 'docker-compose.yml'
docker compose -f $compose down --remove-orphans
Remove-Item (Join-Path $PSScriptRoot '.public-url.txt') -ErrorAction SilentlyContinue
Write-Host 'Messaj Construction tunnel stopped.'
