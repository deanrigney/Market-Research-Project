"""Company news headlines from Finnhub, for the stock page.

Finnhub's free plan: about 1 year of history, at most 250 articles per request,
60 requests a minute, personal use only. We keep only each article's headline,
source, date and link (never its text), so the page links out to the publisher.

All news goes through get_company_news(), so switching to another provider later
only changes this file.

Try it from the backend folder:  python news.py KO
"""

import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR.parent / ".env")

CACHE_DIR = BACKEND_DIR / "cache"
PAST_MONTH_MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # finished months barely change; re-check weekly
NEWS_DAYS = 365  # how far back the free plan goes
MAX_PER_REQUEST = 250  # Finnhub never returns more than this in one reply
SECONDS_BETWEEN_REQUESTS = 0.25  # well inside the free plan's limits
MARKET_TIME_ZONE = ZoneInfo("America/New_York")  # an article's date is the US market's date
NEWS_SOURCE = "Finnhub company news (free plan: about 1 year back, personal use only)"


class NewsError(Exception):
    """A problem getting news, with a message safe to show the user."""


_last_request_time = 0.0


def _today():
    return date.today()


def _finnhub_get(ticker, start, end):
    """One request: every article Finnhub has about `ticker` from `start` to `end` (dates, inclusive), up to 250."""
    global _last_request_time

    key = os.getenv("FINNHUB_API_KEY", "").strip()
    if not key:
        raise NewsError("FINNHUB_API_KEY is not set, so news is turned off. Add a key to .env to see headlines.")

    wait = SECONDS_BETWEEN_REQUESTS - (time.time() - _last_request_time)
    if wait > 0:
        time.sleep(wait)
    try:
        response = httpx.get(
            "https://finnhub.io/api/v1/company-news",
            params={"symbol": ticker, "from": start.isoformat(), "to": end.isoformat()},
            headers={"X-Finnhub-Token": key},  # in a header, not the URL, so it never shows up in logs
            timeout=20,
        )
    except httpx.HTTPError as error:
        raise NewsError(f"Could not reach Finnhub: {error}") from error
    finally:
        _last_request_time = time.time()

    if response.status_code == 429:
        raise NewsError("Finnhub's limit of 60 requests a minute was reached. Try again in a minute.")
    if response.status_code in (401, 403):
        raise NewsError("Finnhub rejected the API key. Check FINNHUB_API_KEY in .env.")
    if response.status_code != 200:
        raise NewsError(f"Finnhub returned HTTP {response.status_code}.")
    return response.json()


def _fetch_window(ticker, start, end):
    """Every article from `start` to `end`. A full reply (250) may be cut off, so split the window in half and ask again."""
    articles = _finnhub_get(ticker, start, end)
    if len(articles) >= MAX_PER_REQUEST and start < end:
        middle = start + (end - start) // 2
        return _fetch_window(ticker, start, middle) + _fetch_window(ticker, middle + timedelta(days=1), end)
    return articles


def _clean(article):
    """Keep only what we show: headline, source, date and link (no article text or images)."""
    published = datetime.fromtimestamp(article["datetime"], tz=timezone.utc).astimezone(MARKET_TIME_ZONE)
    return {
        "id": article["id"],
        "headline": article["headline"].strip(),
        "source": article["source"],
        "url": article["url"],
        "date": published.date().isoformat(),
        "published_at": published.isoformat(timespec="minutes"),
    }


def _month_articles(ticker, first_day, today):
    """One calendar month of cleaned articles, from the disk cache when it's fresh enough.

    The current month is downloaded again each new day; finished months are kept for a week.
    """
    cache_file = CACHE_DIR / f"finnhub_news_{ticker}_{first_day:%Y-%m}.json"
    is_current_month = (first_day.year, first_day.month) == (today.year, today.month)
    if cache_file.exists():
        cached = json.loads(cache_file.read_text())
        age = time.time() - cache_file.stat().st_mtime
        if (is_current_month and cached["fetched_date"] == today.isoformat()) or (
            not is_current_month and age < PAST_MONTH_MAX_AGE_SECONDS
        ):
            return cached["articles"]

    next_month = (first_day + timedelta(days=32)).replace(day=1)
    last_day = min(next_month - timedelta(days=1), today)
    articles = [_clean(a) for a in _fetch_window(ticker, first_day, last_day) if a.get("headline") and a.get("url")]
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps({"fetched_date": today.isoformat(), "articles": articles}))
    return articles


def remove_duplicates(articles):
    """Drop repeats: the same article id or link, or the same headline on the same day (one story, many feeds)."""
    seen, unique = set(), []
    for article in articles:
        keys = {("id", article["id"]), ("url", article["url"]),
                ("headline", article["date"], article["headline"].lower())}
        if keys & seen:
            continue
        seen |= keys
        unique.append(article)
    return unique


def get_company_news(ticker):
    """About the last year of headlines for a ticker, newest first."""
    ticker = ticker.strip().upper()
    today = _today()
    since = today - timedelta(days=NEWS_DAYS)

    articles = []
    month = since.replace(day=1)
    while month <= today:
        articles += _month_articles(ticker, month, today)
        month = (month + timedelta(days=32)).replace(day=1)

    articles = [a for a in articles if a["date"] >= since.isoformat()]
    articles.sort(key=lambda a: a["published_at"], reverse=True)
    articles = remove_duplicates(articles)
    return {
        "ticker": ticker,
        "since": since.isoformat(),
        "first_date": articles[-1]["date"] if articles else None,
        "articles": articles,
        "source": NEWS_SOURCE,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python news.py TICKER")
    try:
        news = get_company_news(sys.argv[1])
    except NewsError as error:
        sys.exit(f"Error: {error}")
    print(f"{len(news['articles'])} headlines since {news['since']} (oldest found: {news['first_date']})")
    for article in news["articles"][:10]:
        print(f"{article['date']}  {article['source']:<14}  {article['headline'][:90]}")
