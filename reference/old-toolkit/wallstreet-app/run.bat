@echo off
REM Start the app on http://localhost:8000 (Windows)
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
  .venv\Scripts\pip install -q -r requirements.txt
)
if not exist .env copy .env.example .env
echo Open http://localhost:8000
.venv\Scripts\uvicorn backend.main:app --port 8000 --reload
