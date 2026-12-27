@echo off
setlocal EnableExtensions
title QueryGuard AI Launcher

set "ROOT=%~dp0"
cd /d "%ROOT%"

echo ========================================================
echo   QueryGuard AI - Autonomous Data Incident Triage Agent
echo ========================================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment .venv ...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Failed to create .venv. Ensure Python 3.10+ is installed.
        pause
        exit /b 1
    )
    echo [2/4] Installing backend dependencies into .venv ...
    .venv\Scripts\python.exe -m pip install -r backend\requirements.txt
) else (
    echo [1/4] Found .venv environment.
)

if not exist "queryguard.db" (
    echo [3/4] Seeding local SQLite database queryguard.db ...
    .venv\Scripts\python.exe -m backend.seed
) else (
    echo [3/4] Found queryguard.db.
)

echo [4/4] Starting FastAPI backend on http://127.0.0.1:8000 ...
start "QueryGuard Backend (FastAPI)" cmd /k "cd /d ""%ROOT%"" && .venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000"

where npm >nul 2>nul
if errorlevel 1 (
    echo.
    echo WARNING: Node.js / npm was not found on PATH.
    echo Install Node.js LTS from https://nodejs.org or run:
    echo   winget install OpenJS.NodeJS.LTS
    echo Then run:
    echo   cd frontend ^&^& npm install ^&^& npm run dev
    echo.
    pause
    exit /b 0
)

if not exist "frontend\node_modules" (
    echo Installing frontend dependencies...
    pushd frontend
    call npm install
    popd
)

echo Starting Vite frontend on http://localhost:5173 ...
start "QueryGuard Frontend (Vite)" cmd /k "cd /d ""%ROOT%frontend"" && npm run dev"

echo.
echo QueryGuard AI is launching:
echo   Backend API : http://127.0.0.1:8000/docs
echo   Command UI  : http://localhost:5173
echo.
endlocal
