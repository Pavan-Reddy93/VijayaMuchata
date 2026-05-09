#!/usr/bin/env bash
# Start VijayaMuchata backend server
# Prerequisites: Python venv activated, Ollama running

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

# Check if Ollama is running
if ! curl -sf http://localhost:11434/api/tags > /dev/null 2>&1; then
    echo "[WARN] Ollama does not appear to be running at localhost:11434"
    echo "[WARN] Start it with: ollama serve"
fi

# Check for .env file
if [ ! -f ".env" ]; then
    echo "[WARN] No .env file found. Copying from .env.example..."
    cp .env.example .env
fi

echo "[INFO] Starting VijayaMuchata backend..."
./venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
