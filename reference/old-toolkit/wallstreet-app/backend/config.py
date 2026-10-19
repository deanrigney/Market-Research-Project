"""App configuration, read from environment variables or a .env file in the project root."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Market data: "auto" uses Financial Modeling Prep when FMP_API_KEY is set, otherwise demo data.
DATA_PROVIDER = os.getenv("DATA_PROVIDER", "auto").strip().lower()  # auto | fmp | demo
FMP_API_KEY = os.getenv("FMP_API_KEY", "").strip()

# AI analysis (optional). Without a key the app falls back to rule-based analysis.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5").strip()

# Valuation defaults (editable in the app and in the Excel model)
RISK_FREE_RATE = float(os.getenv("RISK_FREE_RATE", "0.0425"))
EQUITY_RISK_PREMIUM = float(os.getenv("EQUITY_RISK_PREMIUM", "0.055"))
TERMINAL_GROWTH = float(os.getenv("TERMINAL_GROWTH", "0.025"))

CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "600"))

OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
FRONTEND_DIR = ROOT / "frontend"
