# Builds the website if needed, starts the backend and opens the site.
#   -NoBrowser   do not open the browser
param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'backend\start_common.ps1')

Update-Build (Join-Path $PSScriptRoot 'frontend') 'dist\index.html'
$backend = Start-Backend

$url = 'http://127.0.0.1:8000/app/'
try { $null = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 5 }
catch { throw 'A backend from before the website was built is still running. Close its window, then run this again.' }

if (-not $NoBrowser) { Start-Process $url }
Write-Host ''
Write-Host "Ready: $url"
if ($backend) {
    Write-Host 'Keep this window open while you use the site. Press Ctrl+C to stop.'
    Wait-Process -Id $backend.Id
}
