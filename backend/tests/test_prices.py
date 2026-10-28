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


# --- Live test: real FMP call (skipped if .env has no FMP_API_KEY) ---------


@pytest.mark.skipif(not os.getenv("FMP_API_KEY"), reason="FMP_API_KEY not set in .env")
def test_real_price_for_apple():
    result = prices.get_price_and_beta("AAPL")
    assert result["price"] > 0
    assert result["beta"] is not None
