@echo off
rem Everyday tasks (after setup.cmd): doctor, backup, restore, test.
rem   manage.cmd doctor ^| backup ^| restore FILE ^| test [--e2e]      Help: manage.cmd --help
setlocal
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
  echo venv\ not found. Run setup.cmd first.
  if "%~1"=="" pause
  exit /b 1
)
if "%~1"=="" (
  venv\Scripts\python.exe scripts\manage.py doctor
  pause
  exit /b
)
venv\Scripts\python.exe scripts\manage.py %*
