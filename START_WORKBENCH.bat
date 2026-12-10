@echo off
setlocal
rem Unified workbench: home + E-Brush acquisition + RC training. Extra options pass through,
rem e.g. START_WORKBENCH.bat --brush-transport serial --port COM7 --page acquire
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [Workbench] Python environment not found. Run SETUP_WORKBENCH.ps1 first.
  exit /b 1
)
cd /d "%~dp0"
"%PY%" -u -m workbench --camera-backend shm --brush-transport ble %*
exit /b %ERRORLEVEL%
