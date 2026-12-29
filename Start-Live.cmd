@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -NonInteractive -Command "try { if ((Invoke-RestMethod -Uri 'http://127.0.0.1:8787/state' -TimeoutSec 2).mode -eq 'live') { exit 0 } } catch {} exit 1"
if not errorlevel 1 (
    start "" "http://127.0.0.1:8787/"
    exit /b 0
)
set "PYTHON=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
if not exist "data\vendor\pillow_heif" "%PYTHON%" -m pip install --upgrade --target data/vendor segno==1.6.6 gmg-local==0.3.1 pillow-heif==1.9.0
"%PYTHON%" home.py
if errorlevel 1 pause
