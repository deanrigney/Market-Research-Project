import os

import pytest
from fastapi.testclient import TestClient

import edgar
import prices
import stock
from main import app

client = TestClient(app)


def quote(**changes):
    base = {"ticker": "FAKE", "name": "Fake Co", "sector": "Tech", "industry": "Gadgets", "exchange": "NASDAQ",
            "currency": "USD", "is_etf": False, "price": 50.0, "change": 1.0, "change_pct": 0.02,
            "market_cap": 5_000_000_000, "annual_dividend": 1.0, "beta": 1.2,
            "range_52w": {"low": 44.0, "high": 71.0},
            "fetched_at": "2026-10-29T00:00:00+00:00", "source": "fake"}
    return {**base, **changes}


def history(days):
    return {"ticker": "FAKE", "prices": days, "first_date": days[0]["date"], "last_date": days[-1]["date"]}


def day(date, high, low, close=None):
    return {"date": date, "open": low, "high": high, "low": low, "close": close or (high + low) / 2, "volume": 1}


def financials(eps):
    eps_record = None if eps is None else {"value": eps, "tag": "EarningsPerShareDiluted", "form": "10-K",
                                           "filed": "2026-02-01", "accn": "0000000000-26-000001"}
    return {"years": [{"fiscal_year_end": "2025-12-31", "items": {"eps_diluted": eps_record}}]}


@pytest.fixture
def fake(monkeypatch):
    """Fake EDGAR and FMP. Change settings[...] in a test to change what they return."""
    settings = {"quote": quote(), "eps": 2.5, "edgar_fails": False, "history_fails": False,
                "days": [day("2025-10-01", 40, 30), day("2026-03-02", 70, 45), day("2026-10-29", 55, 50)]}
    monkeypatch.setattr(edgar, "get_cik", lambda ticker: "0000000001")

    def get_financials(ticker):
        if settings["edgar_fails"]:
            raise edgar.EdgarError("No annual 10-K financial data found for FAKE.")
        return financials(settings["eps"])

    monkeypatch.setattr(edgar, "get_financials", get_financials)
    monkeypatch.setattr(prices, "get_quote", lambda ticker: settings["quote"])
    def get_price_history(ticker):
        if settings["history_fails"]:
            raise prices.PriceError("Financial Modeling Prep has no price history for 'FAKE' on the free plan.")
        return history(settings["days"])

    monkeypatch.setattr(prices, "get_price_history", get_price_history)
    return settings


def test_week52_uses_daily_highs_and_lows_in_the_last_year(fake):
    w52 = stock.get_stock_overview("FAKE")["stats"]["week52"]
    # 2025-10-01 is more than 52 weeks before 2026-10-29, so its low of 30 is left out
    assert (w52["high"], w52["high_date"]) == (70, "2026-03-02")
    assert (w52["low"], w52["low_date"]) == (45, "2026-03-02")


def test_page_still_works_without_price_history(fake):
    # The free FMP plan has no history for many smaller companies (e.g. SHAK)
    fake["history_fails"] = True
    overview = stock.get_stock_overview("FAKE")
    assert overview["has_history"] is False
    assert "free plan" in overview["history_note"]
    w52 = overview["stats"]["week52"]
    assert (w52["low"], w52["high"]) == (44.0, 71.0)  # FMP's own range, labeled as such
    assert "dates not provided" in w52["source"]
    assert overview["stats"]["pe"]["value"] == pytest.approx(20)


def test_etf_pe_note_is_plain_english(fake):
    fake["edgar_fails"] = True
    fake["quote"] = quote(is_etf=True)
    assert stock.get_stock_overview("FAKE")["stats"]["pe"]["note"] == "A fund has no earnings of its own, so it has no P/E."


def test_pe_is_price_over_latest_10k_eps(fake):
    pe = stock.get_stock_overview("FAKE")["stats"]["pe"]
    assert pe["value"] == pytest.approx(20)  # 50 / 2.50
    assert pe["eps_fiscal_year_end"] == "2025-12-31"
    assert pe["eps_filing"]["tag"] == "EarningsPerShareDiluted"


def test_pe_not_meaningful_for_a_loss(fake):
    fake["eps"] = -0.54
    pe = stock.get_stock_overview("FAKE")["stats"]["pe"]
    assert pe["value"] is None
    assert "loss" in pe["note"]


def test_pe_unavailable_without_edgar_financials(fake):
    # e.g. an ETF: the page still works, P/E is just unavailable
    fake["edgar_fails"] = True
    overview = stock.get_stock_overview("FAKE")
    assert overview["stats"]["pe"]["value"] is None
    assert "No 10-K financials" in overview["stats"]["pe"]["note"]
    assert overview["stats"]["week52"]["high"] == 70


def test_dividend_yield_is_annual_dividend_over_price(fake):
    assert stock.get_stock_overview("FAKE")["stats"]["dividend_yield"]["value"] == pytest.approx(0.02)  # 1 / 50
    fake["quote"] = quote(annual_dividend=0)
    dy = stock.get_stock_overview("FAKE")["stats"]["dividend_yield"]
    assert dy["value"] == 0
    assert dy["note"] == "No dividend."


def test_every_stat_has_a_source(fake):
    for stat in stock.get_stock_overview("FAKE")["stats"].values():
        assert stat["source"]


def test_route_and_unknown_ticker(fake, monkeypatch):
    assert client.get("/api/stock/FAKE").json()["name"] == "Fake Co"

    def not_found(ticker):
        raise edgar.EdgarError(f"Ticker '{ticker}' was not found in the SEC's list of companies.")

    monkeypatch.setattr(edgar, "get_cik", not_found)
    response = client.get("/api/stock/NOTREAL")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_ticker"


@pytest.mark.skipif(not (os.getenv("SEC_USER_AGENT") and os.getenv("FMP_API_KEY")),
                    reason="needs SEC_USER_AGENT and FMP_API_KEY in .env")
def test_real_coca_cola_overview():
    overview = stock.get_stock_overview("KO")
    assert overview["stats"]["pe"]["value"] > 0
    assert 0 < overview["stats"]["dividend_yield"]["value"] < 0.1
    assert overview["stats"]["week52"]["low"] < overview["stats"]["week52"]["high"]
