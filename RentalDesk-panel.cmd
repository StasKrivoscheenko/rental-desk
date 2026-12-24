@echo off
rem RentalDesk server panel. Runs from this folder, no installation required.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Preparing RentalDesk, this takes about a minute...
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
)
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.11 or newer is required: https://www.python.org/downloads/
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import flask, waitress" 2>nul || ".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" server_manager.py
