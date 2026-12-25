# Starts the Excel add-in: registers it, starts the backend and opens Excel.
#   -Unregister   remove the add-in from Excel
#   -NoExcel      do not open Excel
param([switch]$Unregister, [switch]$NoExcel)
$ErrorActionPreference = 'Stop'

$addin = Join-Path $PSScriptRoot 'excel_addin_project'
$manifest = Join-Path $addin 'manifest.xml'
$id = ([xml](Get-Content $manifest -Raw)).OfficeApp.Id
# Excel loads add-ins listed here for the current user only
$key = 'HKCU:\SOFTWARE\Microsoft\Office\16.0\WEF\Developer'

if ($Unregister) {
    Remove-ItemProperty -Path $key -Name $id -ErrorAction SilentlyContinue
    Write-Host 'The add-in is no longer registered in Excel.'
    exit 0
}

if (-not (Test-Path (Join-Path $addin 'dist\bundle.js'))) {
    Write-Host 'Building the add-in (first run only)...'
    Push-Location $addin
    try {
        if (-not (Test-Path 'node_modules')) { npm.cmd ci; if ($LASTEXITCODE) { throw 'npm ci failed' } }
        npm.cmd run build; if ($LASTEXITCODE) { throw 'The build failed' }
    } finally { Pop-Location }
}

if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
New-ItemProperty -Path $key -Name $id -Value $manifest -PropertyType String -Force | Out-Null
Write-Host 'Add-in registered in Excel.'

function Test-Backend {
    try { (Invoke-RestMethod 'http://127.0.0.1:8000/' -TimeoutSec 2).message -like 'Multi-Agent*' } catch { $false }
}

$backend = $null
if (-not (Test-Backend)) {
    Write-Host 'Starting the backend...'
    $backend = Start-Process python -ArgumentList 'backend\api.py' -WorkingDirectory $PSScriptRoot -NoNewWindow -PassThru
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-Backend)) {
        if ($backend.HasExited) { throw 'The backend stopped. Is port 8000 in use, or is a Python package missing (pip install -r requirements.txt)?' }
        if ((Get-Date) -gt $deadline) { Stop-Process -Id $backend.Id; throw 'The backend did not start in time.' }
        Start-Sleep -Milliseconds 500
    }
}

if (-not $NoExcel) { Start-Process excel.exe }
Write-Host ''
Write-Host 'Ready. In Excel: open a workbook, then Home (or Insert) > Add-ins >'
Write-Host 'More Add-ins / My Add-ins > Developer Add-ins > Multi-Agent Data Analyst.'
if ($backend) {
    Write-Host 'Keep this window open while you use the add-in. Press Ctrl+C to stop.'
    Wait-Process -Id $backend.Id
}
