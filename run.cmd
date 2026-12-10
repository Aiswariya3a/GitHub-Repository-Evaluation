@echo off
rem Start the web app (after setup.cmd). Host/port come from .env (default :5001).
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
  echo venv\ not found. Run setup.cmd first.
  if "%~1"=="" pause
  exit /b 1
)
venv\Scripts\python.exe app.py %*
