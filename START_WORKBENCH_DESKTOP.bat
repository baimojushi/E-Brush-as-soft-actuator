@echo off
rem Desktop launch for the unified E-Brush workbench (hardware-free preview).
rem Uses the repo-local venv when present, else the sibling E-Brush-Workbench venv.
setlocal
set "ROOT=%~dp0"
cd /d "%ROOT%"
if exist "%ROOT%.venv\Scripts\pythonw.exe" (
  start "" "%ROOT%.venv\Scripts\pythonw.exe" -m workbench --camera-backend none
  exit /b 0
)
if exist "D:\项目\交互艺术\书法微更新\E-Brush-Workbench\.venv\Scripts\pythonw.exe" (
  start "" "D:\项目\交互艺术\书法微更新\E-Brush-Workbench\.venv\Scripts\pythonw.exe" -m workbench --camera-backend none
  exit /b 0
)
echo [Workbench] No Python environment found. Run SETUP_WORKBENCH.ps1 first.
pause
