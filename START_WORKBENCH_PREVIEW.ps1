# Workbench without devices: no camera, brush receiver idle (use 扫描设备 to start it).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) { throw 'Please run SETUP_WORKBENCH.ps1 first.' }
Push-Location $Root
try { & $Python -u -m workbench --camera-backend none --no-brush @args }
finally { Pop-Location }
