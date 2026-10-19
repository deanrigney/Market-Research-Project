#!/usr/bin/env bash
# Start the app on http://localhost:8000 (macOS / Linux)
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
[ -f .env ] || cp .env.example .env
echo "Open http://localhost:8000"
.venv/bin/uvicorn backend.main:app --port 8000 --reload
