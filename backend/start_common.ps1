# Shared by start_web.ps1 and start_excel_addin.ps1

# Installs packages and builds a web project if its output is missing or out of date
function Update-Build([string]$Folder, [string]$Output) {
    $target = Join-Path $Folder $Output
    $sources = Get-ChildItem $Folder -File | Where-Object Extension -in '.json', '.html', '.js', '.ts'
    $sources = @($sources) + @(Get-ChildItem (Join-Path $Folder 'src') -File -Recurse)
    $newest = ($sources | Measure-Object LastWriteTimeUtc -Maximum).Maximum
    if ((Test-Path $target) -and (Get-Item $target).LastWriteTimeUtc -ge $newest) { return }

    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Node.js is needed for the build. Install it from https://nodejs.org' }
    Write-Host "Building $(Split-Path $Folder -Leaf)..."
    Push-Location $Folder
    try {
        $installed = Get-Item 'node_modules\.package-lock.json' -ErrorAction SilentlyContinue
        if (-not $installed -or $installed.LastWriteTimeUtc -lt (Get-Item 'package-lock.json').LastWriteTimeUtc) {
            npm.cmd ci; if ($LASTEXITCODE) { throw 'npm ci failed' }
        }
        npm.cmd run build; if ($LASTEXITCODE) { throw 'The build failed' }
        (Get-Item $target).LastWriteTimeUtc = [DateTime]::UtcNow   # an unchanged file keeps its old date
    } finally { Pop-Location }
}

function Test-Backend {
    try { (Invoke-RestMethod 'http://127.0.0.1:8000/' -TimeoutSec 2).message -like 'Multi-Agent*' } catch { $false }
}

# Starts the backend unless it is running already. Returns the process it started, if any
function Start-Backend {
    if (Test-Backend) { return }
    Write-Host 'Starting the backend...'
    $root = Split-Path $PSScriptRoot
    $backend = Start-Process python -ArgumentList 'backend\api.py' -WorkingDirectory $root -NoNewWindow -PassThru
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-Backend)) {
        if ($backend.HasExited) { throw 'The backend stopped. Is port 8000 in use, or is a Python package missing (pip install -r requirements.txt)?' }
        if ((Get-Date) -gt $deadline) { Stop-Process -Id $backend.Id; throw 'The backend did not start in time.' }
        Start-Sleep -Milliseconds 500
    }
    $backend
}
