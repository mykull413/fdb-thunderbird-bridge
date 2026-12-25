@echo off
rem Double-click to install or update the bridge. Options are in helper\install.py.
setlocal
if not exist "%~dp0helper\install.py" (
  echo Unzip the whole download first. Then run install.bat from the unzipped folder.
  echo.
  pause
  exit /b 1
)
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 8))" >nul 2>nul
if errorlevel 1 (
  echo Python 3.8 or later is needed. Get it from https://www.python.org/downloads/ and run this again.
) else (
  %PY% "%~dp0helper\install.py" %*
)
echo.
pause
