@echo off
setlocal

echo Starting SecondLife AI (Backend + Frontend)...

set "ROOT=%~dp0"

if exist "%ROOT%backend\.venv\Scripts\python.exe" (
    set "PY_CMD=%ROOT%backend\.venv\Scripts\python.exe"
) else (
    set "PY_CMD=python"
)

start "SecondLife Backend (8000)" cmd /k "cd /d "%ROOT%backend" && "%PY_CMD%" -m uvicorn app.main:app --reload --port 8000"
start "SecondLife Frontend (5173)" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

echo.
echo Backend API:  http://localhost:8000/docs
echo Frontend App: http://localhost:5173
echo Close the opened terminal windows to stop the servers.
