# Starts the Excel add-in: registers it, starts the backend and opens Excel.
#   -Unregister   remove the add-in from Excel
#   -NoExcel      do not open Excel
param([switch]$Unregister, [switch]$NoExcel)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'backend\start_common.ps1')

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

Update-Build $addin 'dist\bundle.js'

if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
New-ItemProperty -Path $key -Name $id -Value $manifest -PropertyType String -Force | Out-Null
Write-Host 'Add-in registered in Excel.'

$backend = Start-Backend

if (-not $NoExcel) { Start-Process excel.exe }
Write-Host ''
Write-Host 'Ready. In Excel: open a workbook, then Home (or Insert) > Add-ins >'
Write-Host 'More Add-ins / My Add-ins > Developer Add-ins > Multi-Agent Data Analyst.'
if ($backend) {
    Write-Host 'Keep this window open while you use the add-in. Press Ctrl+C to stop.'
    Wait-Process -Id $backend.Id
}
