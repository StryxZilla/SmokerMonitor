@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
if not exist "data\vendor\segno" "%PYTHON%" -m pip install --target data/vendor segno==1.6.6 gmg-local==0.3.1
"%PYTHON%" home.py
if errorlevel 1 pause
