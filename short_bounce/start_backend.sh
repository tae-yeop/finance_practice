#!/bin/bash

# Start Backend Server
echo "Starting FastAPI Backend Server..."

# Change to the project root directory (where backend folder is located)
cd "$(dirname "$0")"

# Prefer python3 if python not available
PY=python
command -v python >/dev/null 2>&1 || PY=python3

# Start uvicorn from the project root, targeting the backend module
$PY -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
