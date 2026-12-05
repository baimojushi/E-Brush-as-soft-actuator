@echo off
setlocal
title E-Brush Studio (repo)
cd /d "%~dp0studio"

rem Python 3.12: bleak 3.0.2 + PySide6 6.8.3. Python 3.14 (bleak 3.1.0) crashes
rem in bleak's WinRT scanner (asyncio "should return None" TypeError).
set "PY=C:\Program Files\Python312\pythonw.exe"
if not exist "%PY%" set "PY=C:\Program Files\Python312\python.exe"
if not exist "%PY%" (
    echo [ERROR] Python 3.12 not found at "%PY%"
    pause
    exit /b 1
)

if not exist "runtime" mkdir "runtime"
set "LOG=%~dp0runtime\studio_console.log"

rem Agent port: default 8765 (RC Studio expects it). Override when another
rem local service already owns 8765, e.g.  set EBRUSH_AGENT_PORT=8766
set "AGENT_PORT=%EBRUSH_AGENT_PORT%"
if "%AGENT_PORT%"=="" set "AGENT_PORT=8765"

rem --camera-backend none: HP60C -82; avoids blocking startup.
rem --brush-transport ble: C3 direct BLE is the production path.
"%PY%" -u main.py --camera-backend none --brush-transport ble ^
    --agent-port %AGENT_PORT% 1>>"%LOG%" 2>&1

if errorlevel 1 (
    echo.
    echo [Studio exited with code %errorlevel%]
    echo See "%LOG%"
    echo.
    pause
)
endlocal