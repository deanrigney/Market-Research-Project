import os
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

import news
from main import app

client = TestClient(app)


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


def article(id, day, headline=None, url=None, hour=14):
    """One article the way Finnhub sends it (datetime is seconds since 1970, in UTC)."""
    moment = datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00")
    return {"id": id, "datetime": int(moment.timestamp()), "headline": headline or f"Headline {id}",
            "source": "Reuters", "url": url or f"https://example.com/{id}", "summary": "Article text we must not keep.",
            "image": "https://example.com/pic.jpg", "category": "company", "related": "KO"}


@pytest.fixture
def fake_finnhub(monkeypatch, tmp_path):
    """Fake Finnhub replies. `calls` records each (from, to) asked for; set reply(start, end) to choose the answer."""
    monkeypatch.setattr(news, "CACHE_DIR", tmp_path)  # don't touch the real cache
    monkeypatch.setattr(news, "SECONDS_BETWEEN_REQUESTS", 0)
    monkeypatch.setattr(news, "_today", lambda: date(2026, 10, 30))
    monkeypatch.setenv("FINNHUB_API_KEY", "test-key")
    state = {"calls": [], "status": 200, "reply": lambda start, end: []}

    def get(url, params, headers, timeout):
        state["calls"].append((params["from"], params["to"]))
        if state["status"] != 200:
            return FakeResponse(state["status"], {"error": "nope"})
        return FakeResponse(200, state["reply"](params["from"], params["to"]))

    monkeypatch.setattr(news.httpx, "get", get)
    return state


def test_keeps_only_headline_source_date_and_link(fake_finnhub):
    fake_finnhub["reply"] = lambda start, end: [article(1, "2026-10-27")] if start == "2026-10-01" else []
    result = news.get_company_news("ko")
    assert result["ticker"] == "KO"
    assert result["articles"] == [{
        "id": 1, "headline": "Headline 1", "source": "Reuters", "url": "https://example.com/1",
        "date": "2026-10-27", "published_at": "2026-10-27T10:00-04:00",
    }]


def test_asks_for_one_year_in_monthly_windows(fake_finnhub):
    news.get_company_news("KO")
    calls = fake_finnhub["calls"]
    assert calls[0] == ("2025-10-01", "2025-10-31")
    assert calls[-1] == ("2026-10-01", "2026-10-30")  # the current month stops at today
    assert len(calls) == 13


def test_a_full_reply_is_split_in_half_so_nothing_is_cut_off(fake_finnhub):
    def reply(start, end):
        if (start, end) == ("2026-10-01", "2026-10-30"):
            return [article(i, "2026-10-20") for i in range(250)]  # full: probably cut off
        if (start, end) == ("2026-10-01", "2026-10-15"):
            return [article(1000, "2026-10-05")]
        if (start, end) == ("2026-10-16", "2026-10-30"):
            return [article(i, "2026-10-20") for i in range(240)]
        return []
    fake_finnhub["reply"] = reply
    result = news.get_company_news("KO")
    assert ("2026-10-01", "2026-10-15") in fake_finnhub["calls"]
    assert len(result["articles"]) == 241


def test_newest_first_and_older_than_a_year_left_out(fake_finnhub):
    def reply(start, end):
        if start == "2025-10-01":
            return [article(1, "2025-10-15")]  # more than a year before Oct 30, 2026
        if start == "2026-10-01":
            return [article(2, "2026-10-02"), article(3, "2026-10-28")]
        return []
    fake_finnhub["reply"] = reply
    dates = [a["date"] for a in news.get_company_news("KO")["articles"]]
    assert dates == ["2026-10-28", "2026-10-02"]


def test_duplicates_are_removed():
    articles = [
        {"id": 1, "url": "https://a.com/1", "date": "2026-10-27", "headline": "Coke beats estimates"},
        {"id": 1, "url": "https://a.com/1", "date": "2026-10-27", "headline": "Coke beats estimates"},  # same id
        {"id": 2, "url": "https://b.com/2", "date": "2026-10-27", "headline": "COKE BEATS ESTIMATES"},  # same story
        {"id": 3, "url": "https://a.com/1", "date": "2026-10-28", "headline": "Different"},  # same link
        {"id": 4, "url": "https://c.com/4", "date": "2026-10-28", "headline": "Coke beats estimates"},  # new day: keep
    ]
    assert [a["id"] for a in news.remove_duplicates(articles)] == [1, 4]


def test_cached_months_are_not_downloaded_again(fake_finnhub):
    news.get_company_news("KO")
    first = len(fake_finnhub["calls"])
    news.get_company_news("KO")
    assert len(fake_finnhub["calls"]) == first


def test_missing_key_gives_a_clear_error(fake_finnhub, monkeypatch):
    monkeypatch.setenv("FINNHUB_API_KEY", "")
    with pytest.raises(news.NewsError, match="FINNHUB_API_KEY is not set"):
        news.get_company_news("KO")


def test_rate_limit_gives_a_clear_error(fake_finnhub):
    fake_finnhub["status"] = 429
    with pytest.raises(news.NewsError, match="60 requests a minute"):
        news.get_company_news("KO")


def test_news_route_returns_503_when_news_is_unavailable(fake_finnhub):
    fake_finnhub["status"] = 401
    response = client.get("/api/stock/KO/news")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "news_unavailable"
    assert "rejected the API key" in response.json()["error"]["message"]


def test_news_route_returns_articles(fake_finnhub):
    fake_finnhub["reply"] = lambda start, end: [article(7, "2026-10-29")] if start == "2026-10-01" else []
    body = client.get("/api/stock/KO/news").json()
    assert body["articles"][0]["headline"] == "Headline 7"
    assert body["source"].startswith("Finnhub")


@pytest.mark.skipif(not os.getenv("FINNHUB_API_KEY"), reason="FINNHUB_API_KEY not set")
def test_live_coca_cola_news():
    result = news.get_company_news("KO")
    assert len(result["articles"]) > 500
    assert all(set(a) == {"id", "headline", "source", "url", "date", "published_at"} for a in result["articles"])
