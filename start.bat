@echo off
REM Start VijayaMuchata backend server
REM Prerequisites: Python venv activated, Ollama running

cd /d "%~dp0"

REM Check if Ollama is running
curl -s http://localhost:11434/api/tags >nul 2>&1
if errorlevel 1 (
    echo [WARN] Ollama does not appear to be running at localhost:11434
    echo [WARN] Start it with: ollama serve
)

REM Check for .env file
if not exist ".env" (
    echo [WARN] No .env file found. Copying from .env.example...
    copy .env.example .env >nul
)

REM Start the FastAPI server
echo [INFO] Starting VijayaMuchata backend...
.\venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
