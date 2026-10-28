"""Current share price and beta.

All price data goes through get_price_and_beta(), so switching to another
provider later (FMP's free plan is personal use only) only changes this file.

Try it from the backend folder:  python prices.py AAPL
"""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).parent
load_dotenv(BACKEND_DIR.parent / ".env")

CACHE_DIR = BACKEND_DIR / "cache"
CACHE_MAX_AGE_SECONDS = 60 * 60  # 1 hour; the free plan only has end-of-day prices anyway

FMP_PROFILE_URL = "https://financialmodelingprep.com/stable/profile"
SOURCE = "Financial Modeling Prep company profile (free plan, end-of-day price)"


class PriceError(Exception):
    """The price couldn't be fetched. The message is safe to show the user,
    who can then type a price in by hand."""


def _fetch_profile(ticker):
    """The FMP profile for one ticker, from a recent disk copy if we have one."""
    cache_file = CACHE_DIR / f"fmp_profile_{ticker}.json"
    if cache_file.exists() and time.time() - cache_file.stat().st_mtime < CACHE_MAX_AGE_SECONDS:
        return json.loads(cache_file.read_text())

    api_key = os.getenv("FMP_API_KEY", "").strip()
    if not api_key:
        raise PriceError("FMP_API_KEY is not set in .env, so the price can't be fetched.")

    try:
        response = httpx.get(FMP_PROFILE_URL, params={"symbol": ticker, "apikey": api_key}, timeout=20)
    except httpx.HTTPError as error:
        raise PriceError(f"Could not reach Financial Modeling Prep: {error}") from error

    if response.status_code == 401:
        raise PriceError("Financial Modeling Prep rejected the API key. Check FMP_API_KEY in .env.")
    if response.status_code in (403, 429):
        raise PriceError("Financial Modeling Prep refused the request (daily limit of 250 calls may be used up).")
    if response.status_code != 200:
        raise PriceError(f"Financial Modeling Prep returned HTTP {response.status_code}.")

    rows = response.json()
    if not rows:
        raise PriceError(f"Financial Modeling Prep has no price for '{ticker}'.")

    profile = rows[0]
    profile["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps(profile))
    return profile


def get_price_and_beta(ticker):
    """Current price and beta for a ticker.

    Beta is None if the provider doesn't have one; we never guess it here.
    """
    ticker = ticker.strip().upper()
    profile = _fetch_profile(ticker)

    price = profile.get("price")
    if not price or price <= 0:
        raise PriceError(f"Financial Modeling Prep returned no usable price for {ticker}.")

    return {
        "ticker": ticker,
        "price": price,
        "currency": profile.get("currency"),
        "beta": profile.get("beta"),  # may be None
        "is_etf": bool(profile.get("isEtf")),
        "fetched_at": profile["fetched_at"],
        "source": SOURCE,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python prices.py TICKER")
    try:
        result = get_price_and_beta(sys.argv[1])
    except PriceError as error:
        sys.exit(f"Error: {error}")
    beta = "not available" if result["beta"] is None else f"{result['beta']:.2f}"
    print(f"{result['ticker']}: {result['price']:,.2f} {result['currency']}, beta {beta}")
    print(f"Fetched {result['fetched_at']} from {result['source']}")
