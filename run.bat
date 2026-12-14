@echo off
title AegisAI - Repository Intelligence
echo =======================================================
echo     Starting AegisAI Repository Intelligence...
echo =======================================================
echo.

echo [1/2] Starting FastAPI Backend Server in the background...
start "AegisAI Backend Server" cmd /k "cd backend && .\venv\Scripts\activate && python main.py"

echo [2/2] Starting React Frontend Server...
start "AegisAI Frontend Server" cmd /k "cd frontend && npm run dev"

echo.
echo Success! The system is now starting up.
echo - Backend API: http://127.0.0.1:8000
echo - React Frontend: http://localhost:5173 (Check the new terminal window)
echo.
pause
