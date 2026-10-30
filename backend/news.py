"""Company news headlines from Finnhub, for the stock page.

Finnhub's free plan: about 1 year of history, at most 250 articles per request,
60 requests a minute, personal use only. We keep only each article's headline,
source, date and link (never its text), so the page links out to the publisher.

Finnhub tags an article with every company it mentions, so many are only loosely
related ("3 mega-cap stocks to watch"). Each article gets about_company = True when
its headline names the company or its ticker.

All news goes through get_company_news(), so switching to another provider later
only changes this file.

Try it from the backend folder:  python news.py KO
"""

import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

import edgar

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR.parent / ".env")

CACHE_DIR = BACKEND_DIR / "cache"
PAST_MONTH_MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # finished months barely change; re-check weekly
CURRENT_MONTH_MAX_AGE_SECONDS = 60 * 60  # this month's news: re-check every hour, so new stories show up
NEWS_DAYS = 30  # the "Latest news" section shows the last 30 days (the free plan goes back about a year)
MAX_PER_REQUEST = 250  # Finnhub never returns more than this in one reply
SECONDS_BETWEEN_REQUESTS = 0.25  # well inside the free plan's limits
MARKET_TIME_ZONE = ZoneInfo("America/New_York")  # an article's date is the US market's date
NEWS_SOURCE = "Finnhub company news (free plan, personal use only)"
# Endings dropped from the SEC's company name to get the name headlines use: "COCA COLA CO" -> "coca cola".
NAME_ENDINGS = {"inc", "incorporated", "corp", "corporation", "co", "company", "companies", "holdings",
                "holding", "group", "plc", "ltd", "limited", "llc", "lp", "sa", "nv", "ag", "se", "de", "new", "the"}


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

    The current month is downloaded again every hour; finished months are kept for a week.
    """
    next_month = (first_day + timedelta(days=32)).replace(day=1)
    month_end = next_month - timedelta(days=1)
    last_day = min(month_end, today)

    cache_file = CACHE_DIR / f"finnhub_news_{ticker}_{first_day:%Y-%m}.json"
    if cache_file.exists():
        cached = json.loads(cache_file.read_text())
        age = time.time() - cache_file.stat().st_mtime
        # A copy saved before the month ended is missing its last days, so it only lasts an hour.
        complete = cached["fetched_date"] > month_end.isoformat()
        if age < (PAST_MONTH_MAX_AGE_SECONDS if complete else CURRENT_MONTH_MAX_AGE_SECONDS):
            return cached["articles"]

    articles = [_clean(a) for a in _fetch_window(ticker, first_day, last_day) if a.get("headline") and a.get("url")]
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps({"fetched_date": today.isoformat(), "articles": articles}))
    return articles


def _words(text):
    """Lowercase words with punctuation as spaces, so "Coca-Cola's" -> " coca cola s "."""
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split()) + " "


def short_name(sec_name):
    """The name headlines use: "COCA COLA CO" -> "coca cola", "NIKE, Inc." -> "nike"."""
    words = _words(sec_name).split()
    while len(words) > 1 and words[-1] in NAME_ENDINGS:
        words.pop()
    if len(words) > 1 and words[0] == "the":
        words.pop(0)
    return " ".join(words)


def is_about_company(headline, name, ticker):
    """True if the headline names the company ("Coca-Cola's Q3...") or its ticker written as a ticker ("(KO)", "$KO", "NYSE:KO")."""
    if f" {name} " in _words(headline):
        return True
    return re.search(rf"[($:]\s*{re.escape(ticker)}\b", headline) is not None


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


def _company_name(ticker):
    """The company's short name from the SEC's ticker list (cached, no extra API calls), or None."""
    try:
        match = edgar.search_companies(ticker, limit=1)
    except edgar.EdgarError:
        return None
    if match and match[0]["ticker"] == ticker.replace(".", "-"):
        return short_name(match[0]["name"])
    return None


def get_company_news(ticker, days=NEWS_DAYS):
    """Headlines from the last `days` days, newest first, each marked about_company or not."""
    ticker = ticker.strip().upper()
    today = _today()
    since = today - timedelta(days=days)

    articles = []
    month = since.replace(day=1)
    while month <= today:
        articles += _month_articles(ticker, month, today)
        month = (month + timedelta(days=32)).replace(day=1)

    articles = [a for a in articles if a["date"] >= since.isoformat()]
    articles.sort(key=lambda a: a["published_at"], reverse=True)
    articles = remove_duplicates(articles)
    name = _company_name(ticker)
    for article in articles:
        article["about_company"] = is_about_company(article["headline"], name or ticker.lower(), ticker)
    return {
        "ticker": ticker,
        "company_name": name,
        "days": days,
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
    about = [a for a in news["articles"] if a["about_company"]]
    print(f"{len(news['articles'])} headlines since {news['since']}; {len(about)} name '{news['company_name']}' or {news['ticker']}")
    for article in news["articles"][:10]:
        mark = "*" if article["about_company"] else " "
        print(f"{mark} {article['date']}  {article['source']:<14}  {article['headline'][:90]}")
