@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv
if errorlevel 1 exit /b 1
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
set "PATH=%CD%\.venv\Scripts;%PATH%"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
if errorlevel 1 exit /b 1
pause
