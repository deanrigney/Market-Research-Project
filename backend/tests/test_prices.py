import os

import httpx
import pytest

import prices


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


@pytest.fixture
def fake_fmp(monkeypatch, tmp_path):
    """Swap the real FMP call for a fake one. Returns a function that sets the fake reply."""
    monkeypatch.setattr(prices, "CACHE_DIR", tmp_path)  # don't touch the real cache
    monkeypatch.setenv("FMP_API_KEY", "test-key")

    def set_reply(status_code, body):
        monkeypatch.setattr(prices.httpx, "get", lambda *args, **kwargs: FakeResponse(status_code, body))

    return set_reply


# --- Offline tests: fake FMP replies, no internet needed -------------------


def test_returns_price_and_beta(fake_fmp):
    fake_fmp(200, [{"symbol": "AAPL", "price": 200.5, "beta": 1.2, "currency": "USD"}])
    result = prices.get_price_and_beta("aapl")
    assert result["ticker"] == "AAPL"
    assert result["price"] == 200.5
    assert result["beta"] == 1.2
    assert result["is_etf"] is False
    assert result["fetched_at"]


def test_detects_etf(fake_fmp):
    fake_fmp(200, [{"symbol": "SPY", "price": 600.0, "beta": 1.0, "currency": "USD", "isEtf": True}])
    assert prices.get_price_and_beta("SPY")["is_etf"] is True


def test_missing_beta_is_none_not_guessed(fake_fmp):
    fake_fmp(200, [{"symbol": "XYZ", "price": 10.0, "beta": None, "currency": "USD"}])
    assert prices.get_price_and_beta("XYZ")["beta"] is None


def test_unknown_ticker_gives_clear_error(fake_fmp):
    fake_fmp(200, [])
    with pytest.raises(prices.PriceError, match="no price"):
        prices.get_price_and_beta("NOTREAL")


def test_bad_key_gives_clear_error(fake_fmp):
    fake_fmp(401, {"Error Message": "Invalid API KEY."})
    with pytest.raises(prices.PriceError, match="API key"):
        prices.get_price_and_beta("AAPL")


def test_daily_limit_gives_clear_error(fake_fmp):
    fake_fmp(429, {"Error Message": "Limit Reach"})
    with pytest.raises(prices.PriceError, match="daily limit"):
        prices.get_price_and_beta("AAPL")


def test_network_failure_gives_clear_error(fake_fmp, monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("no internet")

    monkeypatch.setattr(prices.httpx, "get", fail)
    with pytest.raises(prices.PriceError, match="Could not reach"):
        prices.get_price_and_beta("AAPL")


def test_missing_key_gives_clear_error(fake_fmp, monkeypatch):
    monkeypatch.setenv("FMP_API_KEY", "")
    with pytest.raises(prices.PriceError, match="FMP_API_KEY"):
        prices.get_price_and_beta("AAPL")


def test_second_call_uses_cache(fake_fmp):
    fake_fmp(200, [{"symbol": "AAPL", "price": 200.5, "beta": 1.2, "currency": "USD"}])
    prices.get_price_and_beta("AAPL")
    fake_fmp(500, None)  # if the cache weren't used, this would raise an error
    assert prices.get_price_and_beta("AAPL")["price"] == 200.5


# --- Price history -----------------------------------------------------------


def day(date, close):
    return {"symbol": "AAPL", "date": date, "open": close - 1, "high": close + 2, "low": close - 2,
            "close": close, "volume": 1000, "change": 0.5, "vwap": close}


def test_history_is_oldest_first_with_only_ohlcv(fake_fmp):
    # FMP sends newest first; the chart wants oldest first
    fake_fmp(200, [day("2026-10-29", 102), day("2026-10-28", 101), day("2026-10-27", 100)])
    history = prices.get_price_history("aapl")
    assert history["ticker"] == "AAPL"
    assert [d["date"] for d in history["prices"]] == ["2026-10-27", "2026-10-28", "2026-10-29"]
    assert set(history["prices"][0]) == {"date", "open", "high", "low", "close", "volume"}
    assert history["first_date"] == "2026-10-27"
    assert history["last_date"] == "2026-10-29"


def test_history_reused_same_day_refetched_next_day(fake_fmp, monkeypatch):
    monkeypatch.setattr(prices, "_today", lambda: "2026-10-29")
    fake_fmp(200, [day("2026-10-29", 102)])
    prices.get_price_history("AAPL")

    fake_fmp(500, None)  # same day: must use the saved copy, not call FMP
    assert prices.get_price_history("AAPL")["prices"][-1]["close"] == 102

    monkeypatch.setattr(prices, "_today", lambda: "2026-10-30")
    fake_fmp(200, [day("2026-10-30", 105), day("2026-10-29", 102)])  # next day: fresh download
    assert prices.get_price_history("AAPL")["prices"][-1]["close"] == 105


def test_history_unknown_ticker(fake_fmp):
    fake_fmp(200, [])
    with pytest.raises(prices.PriceError, match="no price history"):
        prices.get_price_history("NOTREAL")


def test_history_symbol_not_on_free_plan(fake_fmp):
    # FMP answers 402 "payment required" for symbols the free plan doesn't cover
    fake_fmp(402, {"Error Message": "Premium endpoint"})
    with pytest.raises(prices.PriceError, match="no price history .* on the free plan"):
        prices.get_price_history("NOTREAL")


def test_history_daily_limit(fake_fmp):
    fake_fmp(429, {"Error Message": "Limit Reach"})
    with pytest.raises(prices.PriceError, match="daily limit"):
        prices.get_price_history("AAPL")


def test_history_route(fake_fmp):
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app)
    fake_fmp(200, [day("2026-10-29", 102), day("2026-10-28", 101)])
    body = client.get("/api/stock/AAPL/history").json()
    assert len(body["prices"]) == 2

    fake_fmp(200, [])
    response = client.get("/api/stock/NOTREAL/history")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_ticker"


# --- Live tests: real FMP calls (skipped if .env has no FMP_API_KEY) -------

needs_fmp = pytest.mark.skipif(not os.getenv("FMP_API_KEY"), reason="FMP_API_KEY not set in .env")


@needs_fmp
def test_real_price_for_apple():
    result = prices.get_price_and_beta("AAPL")
    assert result["price"] > 0
    assert result["beta"] is not None


@needs_fmp
def test_real_history_for_apple():
    history = prices.get_price_history("AAPL")
    assert len(history["prices"]) > 1000  # about 5 years of trading days
    assert history["prices"][0]["date"] < history["prices"][-1]["date"]
