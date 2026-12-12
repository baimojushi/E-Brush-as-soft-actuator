@echo off
setlocal
rem ---------------------------------------------------------------------------
rem Production launcher for the E-Brush workbench (the mode we actually run):
rem   camera : HP60C through the v13 supervisor shared memory (shm)
rem   brush  : ESP32-C3 over BLE (200 Hz, no downsampling)
rem   page   : 数据采集 / acquire
rem
rem START_WORKBENCH.bat stays the foreground/dev launcher with a console.
rem This one is for the desktop shortcut: no console window, output to a log.
rem
rem SAM3_API_KEY only exists in the *User* environment. A shell that started
rem before the variable was set will not have it, which used to leave the
rem stream client failing with WS 1008, so read it explicitly here.
rem ---------------------------------------------------------------------------
set "ROOT=%~dp0"
set "PYW=%ROOT%.venv\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=C:\Program Files\Python312\pythonw.exe"
if not exist "%PYW%" (
  echo [Workbench] No pythonw.exe found. Run SETUP_WORKBENCH.ps1 first.
  pause
  exit /b 1
)

for /f "usebackq delims=" %%k in (`powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('SAM3_API_KEY','User')"`) do set "SAM3_API_KEY=%%k"

if not exist "%ROOT%runtime" mkdir "%ROOT%runtime"
cd /d "%ROOT%"
start "" "%PYW%" -u -m workbench --camera-backend shm --brush-transport ble --page acquire >> "%ROOT%runtime\workbench_console.log" 2>&1
exit /b 0
