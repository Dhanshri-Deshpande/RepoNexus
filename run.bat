@echo off
setlocal
cd /d "%~dp0"
title RepoNexus - AI Codebase Digital Twin

echo =======================================================
echo     Starting RepoNexus Platform...
echo =======================================================
echo.

if not exist "backend\venv\Scripts\python.exe" (
    echo [Setup] Creating backend virtual environment...
    set "PY_CMD="
    where py >nul 2>nul && (
        py -3.12 -c "import sys" >nul 2>nul && set "PY_CMD=py -3.12"
    )
    if not defined PY_CMD (
        where py >nul 2>nul && (
            py -3 -c "import sys" >nul 2>nul && set "PY_CMD=py -3"
        )
    )
    if not defined PY_CMD (
        python -c "import sys" >nul 2>nul && set "PY_CMD=python"
    )
    if not defined PY_CMD if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PY_CMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    )
    if not defined PY_CMD (
        echo [Error] Python 3.12+ was not found. Please install Python 3.12+ and re-run.
        pause
        exit /b 1
    )
    %PY_CMD% -m venv backend\venv
    if errorlevel 1 (
        echo [Error] Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo [Setup] Installing backend dependencies...
    backend\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    if errorlevel 1 (
        echo [Error] Failed to install backend dependencies.
        pause
        exit /b 1
    )
)

if not exist "frontend\node_modules" (
    echo [Setup] Installing frontend dependencies...
    pushd frontend
    call npm install
    if errorlevel 1 (
        popd
        echo [Error] Failed to install frontend dependencies.
        pause
        exit /b 1
    )
    popd
)

echo [1/3] Ensuring Local LLM (Ollama) is running...
pushd backend
.\venv\Scripts\python.exe -m ai.agent --ensure
popd

echo [2/3] Starting FastAPI Backend Server...
start "RepoNexus Backend Server" cmd /k "cd /d ""%~dp0backend"" && .\venv\Scripts\python.exe create_db.py && .\venv\Scripts\python.exe main.py"

echo [3/3] Starting React Frontend Server...
start "RepoNexus Frontend Server" cmd /k "cd /d ""%~dp0frontend"" && npm run dev"

echo.
echo RepoNexus servers are starting in separate windows:
echo - Backend API:    http://127.0.0.1:8000
echo - React Frontend: http://localhost:5173
echo - Local LLM:      Auto-started & warming up via Ollama
echo.
pause
