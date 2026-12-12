@echo off
rem Builds installer\output\RepoEval-Setup-<version>.exe (run setup.cmd once first).
cd /d "%~dp0.."
if not exist "venv\Scripts\python.exe" (
  echo venv\ not found. Run setup.cmd first.
  if "%~1"=="" pause
  exit /b 1
)
venv\Scripts\python.exe installer\build.py %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RC%
