@echo off
REM Windows offline launcher for the Cosmos Bionics Exoskeleton Digital Twin.
REM Starts the primary Physiotherapist Web Cockpit (FastAPI) without requiring Git Bash or WSL.

setlocal
cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
set "DB_PATH=%~dp0data\exo_digital_twin.db"
if "%WEB_PORT%"=="" set "WEB_PORT=8080"

if not exist "%PYTHON%" (
  echo [ERROR] Virtual environment not found at "%PYTHON%"
  echo         Create it with: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
  exit /b 1
)

if not exist "%DB_PATH%" (
  echo [ERROR] Database not found at "%DB_PATH%"
  exit /b 1
)

echo ================================================================
echo  Cosmos Bionics Exoskeleton Digital Twin - Web Cockpit
echo  URL: http://127.0.0.1:%WEB_PORT%
echo  Press Ctrl+C to stop.
echo ================================================================

"%PYTHON%" -m uvicorn src.web.app:app --host 127.0.0.1 --port %WEB_PORT%
