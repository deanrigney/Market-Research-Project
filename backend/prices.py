"""Share prices: the current price and beta, and daily price history.

All price data goes through get_price_and_beta() and get_price_history(), so
switching to another provider later (FMP's free plan is personal use only)
only changes this file.

Try it from the backend folder:  python prices.py AAPL
"""

import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).parent
load_dotenv(BACKEND_DIR.parent / ".env")

CACHE_DIR = BACKEND_DIR / "cache"
CACHE_MAX_AGE_SECONDS = 60 * 60  # 1 hour; the free plan only has end-of-day prices anyway

FMP_PROFILE_URL = "https://financialmodelingprep.com/stable/profile"
SOURCE = "Financial Modeling Prep company profile (free plan, end-of-day price)"

# Price history comes from Tiingo: FMP's free plan has no history for many smaller companies.
TIINGO_HISTORY_URL = "https://api.tiingo.com/tiingo/daily/{ticker}/prices"
HISTORY_SOURCE = "Tiingo daily prices (free plan, end-of-day, adjusted for stock splits)"
HISTORY_YEARS = 5


class PriceError(Exception):
    """The price couldn't be fetched. The message is safe to show the user,
    who can then type a price in by hand."""


def _fmp_get(url, ticker, what):
    """Call FMP for one ticker and return its rows, or raise a PriceError a person can read.

    `what` names the data in error messages, e.g. "price" or "price history".
    """
    api_key = os.getenv("FMP_API_KEY", "").strip()
    if not api_key:
        raise PriceError(f"FMP_API_KEY is not set in .env, so the {what} can't be fetched.")

    try:
        response = httpx.get(url, params={"symbol": ticker, "apikey": api_key}, timeout=20)
    except httpx.HTTPError as error:
        raise PriceError(f"Could not reach Financial Modeling Prep: {error}") from error

    if response.status_code == 401:
        raise PriceError("Financial Modeling Prep rejected the API key. Check FMP_API_KEY in .env.")
    if response.status_code == 402:
        # FMP's free plan answers "payment required" for symbols it doesn't cover (or that don't exist).
        raise PriceError(f"Financial Modeling Prep has no {what} for '{ticker}' on the free plan "
                         "(the ticker may not exist, or may need a paid plan).")
    if response.status_code in (403, 429):
        raise PriceError("Financial Modeling Prep refused the request (daily limit of 250 calls may be used up).")
    if response.status_code != 200:
        raise PriceError(f"Financial Modeling Prep returned HTTP {response.status_code}.")

    rows = response.json()
    if not isinstance(rows, list) or not rows:
        raise PriceError(f"Financial Modeling Prep has no {what} for '{ticker}'.")
    return rows


def _fetch_profile(ticker):
    """The FMP profile for one ticker, from a recent disk copy if we have one."""
    cache_file = CACHE_DIR / f"fmp_profile_{ticker}.json"
    if cache_file.exists() and time.time() - cache_file.stat().st_mtime < CACHE_MAX_AGE_SECONDS:
        return json.loads(cache_file.read_text())

    rows = _fmp_get(FMP_PROFILE_URL, ticker, "price")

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


def get_quote(ticker):
    """Price, today's change and company basics for the stock page (one cached profile call)."""
    ticker = ticker.strip().upper()
    profile = _fetch_profile(ticker)
    change_pct = profile.get("changePercentage")
    # FMP's own 52-week range, as text like "67.27-95.37" (used when we can't calculate it from history).
    try:
        low, high = (float(part) for part in str(profile.get("range", "")).split("-"))
        range_52w = {"low": low, "high": high}
    except ValueError:
        range_52w = None
    return {
        "ticker": ticker,
        "name": profile.get("companyName") or ticker,
        "sector": profile.get("sector") or None,
        "industry": profile.get("industry") or None,
        "exchange": profile.get("exchange") or None,
        "currency": profile.get("currency") or "USD",
        "is_etf": bool(profile.get("isEtf")),
        "price": profile.get("price"),
        "change": profile.get("change"),
        "change_pct": change_pct / 100 if change_pct is not None else None,  # FMP sends 1.19 for 1.19%
        "market_cap": profile.get("marketCap"),
        "annual_dividend": profile.get("lastDividend"),  # already a full year's total (checked against KO)
        "beta": profile.get("beta"),
        "range_52w": range_52w,
        "fetched_at": profile["fetched_at"],
        "source": SOURCE,
    }


def _today():
    """Today's date as text, e.g. "2026-10-29". (A function so tests can pretend it's another day.)"""
    return date.today().isoformat()


def _tiingo_get(ticker, start_date):
    """Daily price rows from Tiingo, or a PriceError a person can read."""
    token = os.getenv("TIINGO_API_KEY", "").strip()
    if not token:
        raise PriceError("TIINGO_API_KEY is not set in .env, so the price history can't be fetched.")

    try:
        response = httpx.get(
            TIINGO_HISTORY_URL.format(ticker=ticker),
            params={"startDate": start_date},
            headers={"Authorization": f"Token {token}"},
            timeout=30,
        )
    except httpx.HTTPError as error:
        raise PriceError(f"Could not reach Tiingo: {error}") from error

    if response.status_code in (401, 403):
        raise PriceError("Tiingo rejected the API key. Check TIINGO_API_KEY in .env.")
    if response.status_code == 404:
        raise PriceError(f"Tiingo has no price history for '{ticker}'.")
    if response.status_code == 429:
        raise PriceError("Tiingo refused the request (the free plan allows 50 requests an hour and 1,000 a day).")
    if response.status_code != 200:
        raise PriceError(f"Tiingo returned HTTP {response.status_code}.")

    rows = response.json()
    if not isinstance(rows, list) or not rows:
        raise PriceError(f"Tiingo has no price history for '{ticker}'.")
    return rows


def split_adjust(rows):
    """Turn Tiingo's raw daily rows into split-adjusted days, oldest first.

    When a company splits its shares (say 10-for-1), the price drops to a tenth overnight
    although nothing happened to its value. Finance charts divide every earlier price by
    the split so the line doesn't show a fake crash. Tiingo marks a split with
    splitFactor (10 on the split day). We don't adjust for dividends, so prices stay the
    real traded prices.
    """
    rows = sorted(rows, key=lambda row: row["date"])
    days = []
    factor = 1.0  # product of all splits after the current day
    for row in reversed(rows):
        days.append({
            "date": row["date"][:10],  # "2026-10-29T00:00:00.000Z" -> "2026-10-29"
            "open": row["open"] / factor,
            "high": row["high"] / factor,
            "low": row["low"] / factor,
            "close": row["close"] / factor,
            "volume": row["volume"] * factor,
        })
        factor *= row.get("splitFactor") or 1.0
    return list(reversed(days))


def get_price_history(ticker):
    """About 5 years of daily prices for a ticker, oldest day first.

    Each day has open, high, low, close (the last price of the day) and volume
    (shares traded), adjusted for stock splits. Prices only change once a day on the
    free plan, so the download is reused until the date changes.
    """
    ticker = ticker.strip().upper()
    cache_file = CACHE_DIR / f"tiingo_history_{ticker}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text())
        if cached.get("fetched_date") == _today():
            return cached

    start = date.fromisoformat(_today()) - timedelta(days=round(365.25 * HISTORY_YEARS))
    rows = [row for row in _tiingo_get(ticker, start.isoformat()) if row.get("close") is not None]
    if not rows:
        raise PriceError(f"Tiingo has no price history for '{ticker}'.")
    days = split_adjust(rows)

    history = {
        "ticker": ticker,
        "prices": days,
        "first_date": days[0]["date"],
        "last_date": days[-1]["date"],
        "source": HISTORY_SOURCE,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fetched_date": _today(),
    }
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps(history))
    return history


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
    try:
        history = get_price_history(sys.argv[1])
    except PriceError as error:
        sys.exit(f"History error: {error}")
    last = history["prices"][-1]
    print(f"History: {len(history['prices'])} days, {history['first_date']} to {history['last_date']}; "
          f"last close {last['close']:,.2f}")
