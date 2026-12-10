@echo off
rem Local setup for Windows (double-click or run from cmd / PowerShell).
rem Finds or installs Python 3.11+, then hands over to scripts\bootstrap.py.
rem Options: setup.cmd --help
setlocal
cd /d "%~dp0"

call :find_python
if defined PY goto :run

echo Python 3.11+ was not found.
where winget >nul 2>&1 || (
  echo Install Python 3.12 from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) and re-run.
  goto :fail
)
choice /m "Install Python 3.12 with winget"
if errorlevel 2 goto :fail
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
rem winget does not refresh PATH for this window; look in the default install location.
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%PATH%"
call :find_python
if not defined PY (
  echo Python was installed but is not visible yet. Open a new terminal and run setup.cmd again.
  goto :fail
)

:run
%PY% scripts\bootstrap.py %*
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RC%

:find_python
set "PY="
rem The py launcher first, then python on PATH (skips the Microsoft Store stub, which fails this check).
for %%C in ("py -3.13" "py -3.12" "py -3.11" "py -3" "python") do (
  if not defined PY (
    %%~C -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set "PY=%%~C"
  )
)
exit /b 0

:fail
if "%~1"=="" pause
exit /b 1
