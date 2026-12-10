# One-time setup of the unified workbench. Reuses the E-Brush .venv when present.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) {
    & py -3.12 -m venv (Join-Path $Root '.venv')
    if ($LASTEXITCODE -ne 0) { & py -3 -m venv (Join-Path $Root '.venv') }
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create .venv: install Python 3.12 (recommended) or 3.11.' }
}
& $Python -m pip install -r (Join-Path $Root 'workbench\requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $Python -m pip install -e (Join-Path $Root 'rcstudio')
if ($LASTEXITCODE -ne 0) { throw 'RC Studio install failed.' }
Write-Host 'Workbench ready. START_WORKBENCH.bat for hardware, START_WORKBENCH_PREVIEW.ps1 without devices.'
