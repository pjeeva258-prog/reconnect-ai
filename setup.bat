@echo off
title ReConnect AI - Setup
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher was not found. Install Python 3 from https://www.python.org/downloads/
  echo IMPORTANT: tick "Add python.exe to PATH" during installation.
  pause
  exit /b 1
)
py -3 -m venv .venv
if errorlevel 1 goto failed
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 goto failed
echo.
echo Setup complete. Double-click run.bat to start ReConnect AI.
pause
exit /b 0
:failed
echo Setup failed. Read the error above, then check README.txt.
pause
exit /b 1
