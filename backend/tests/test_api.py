import os

import pytest
from fastapi.testclient import TestClient

import edgar
import prices
from main import app

client = TestClient(app)


def record(value, tag="FakeTag"):
    return {"value": value, "tag": tag, "form": "10-K", "filed": "2025-02-01", "accn": "0000000000-25-000001"}


def fake_financials(ticker, sic="2080"):
    years = []
    for y in (2021, 2022, 2023, 2024, 2025):
        items = {
            "revenue": record(1000), "operating_income": record(200), "pretax_income": record(200),
            "income_tax": record(40), "net_income": record(160), "interest_expense": record(10),
            "depreciation_amortization": record(50), "capex": record(50),
            "operating_cash_flow": record(210), "cash": record(100), "total_debt": record(200),
            "diluted_shares": record(10, "WeightedAverageNumberOfDilutedSharesOutstanding"),
        }
        years.append({"fiscal_year_end": f"{y}-12-31", "items": items})
    return {"ticker": ticker, "cik": "0000000001", "name": "Fake Co", "sic": sic,
            "sic_description": "Fake industry", "years": years}


def fake_price(ticker, is_etf=False, beta=1.0):
    return {"ticker": ticker, "price": 100.0, "currency": "USD", "beta": beta, "is_etf": is_etf,
            "fetched_at": "2026-10-29T00:00:00+00:00", "source": "fake"}


@pytest.fixture
def fake_data(monkeypatch):
    """Replace EDGAR and FMP with fake data. Returns a dict you can change per test."""
    settings = {"sic": "2080", "is_etf": False, "price_fails": False}
    monkeypatch.setattr(edgar, "get_cik", lambda ticker: "0000000001")
    monkeypatch.setattr(edgar, "get_financials", lambda ticker: fake_financials(ticker.upper(), settings["sic"]))

    def get_price(ticker):
        if settings["price_fails"]:
            raise prices.PriceError("Financial Modeling Prep refused the request.")
        return fake_price(ticker.upper(), settings["is_etf"])

    monkeypatch.setattr(prices, "get_price_and_beta", get_price)
    return settings


def post(**body):
    return client.post("/api/model", json={"ticker": "FAKE", **body})


# --- Offline tests ---------------------------------------------------------


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_model_returns_every_section(fake_data):
    response = post()
    assert response.status_code == 200
    body = response.json()
    for section in ("company", "price", "history", "assumptions", "cost_of_debt", "forecast",
                    "terminal", "valuation", "warnings", "disclaimer"):
        assert section in body
    assert len(body["history"]) == 5
    assert len(body["forecast"]) == 5
    assert body["industry_warning"] is None


def test_history_has_sources_growth_margin_and_fcf(fake_data):
    year = post().json()["history"][-1]
    assert year["items"]["revenue"]["tag"] == "FakeTag"
    assert year["revenue_growth"] == 0
    assert year["operating_margin"] == pytest.approx(0.20)
    # 200 x (1 - 20% tax) + 50 - 50 = 160
    assert year["free_cash_flow"] == pytest.approx(160)


def test_override_changes_the_value(fake_data):
    default = post().json()["valuation"]["value_per_share"]
    edited = post(overrides={"discount_rate": 0.15}).json()
    assert edited["valuation"]["value_per_share"] < default  # higher discount rate -> lower value
    assert edited["assumptions"]["discount_rate"]["source"] == "Your input"


def test_bank_gets_industry_warning(fake_data):
    fake_data["sic"] = "6022"  # state commercial banks
    warning = post().json()["industry_warning"]
    assert "bank" in warning


def test_reit_gets_industry_warning(fake_data):
    fake_data["sic"] = "6798"
    assert "REIT" in post().json()["industry_warning"]


def test_bank_that_cant_be_modelled_explains_why(fake_data, monkeypatch):
    # Real banks often report no operating income, so the DCF can't run at all
    def bank_financials(ticker):
        data = fake_financials(ticker, sic="6021")
        for year in data["years"]:
            year["items"]["operating_income"] = None
        return data

    monkeypatch.setattr(edgar, "get_financials", bank_financials)
    response = post()
    assert response.status_code == 422
    message = response.json()["error"]["message"]
    assert "looks like a bank" in message
    assert "operating margin" in message


def test_price_failure_asks_for_manual_price(fake_data):
    fake_data["price_fails"] = True
    response = post()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "price_unavailable"


def test_manual_price_works_when_fmp_fails(fake_data):
    fake_data["price_fails"] = True
    body = post(price=50).json()
    assert body["price"]["price"] == 50
    assert body["price"]["source"] == "Entered by you"
    assert "missing beta" in body["assumptions"]["discount_rate"]["source"]


def test_etf_is_refused(fake_data):
    fake_data["is_etf"] = True
    response = post()
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "etf"


def test_unknown_ticker(monkeypatch):
    def not_found(ticker):
        raise edgar.EdgarError(f"Ticker '{ticker}' was not found in the SEC's list of companies.")

    monkeypatch.setattr(edgar, "get_cik", not_found)
    response = post()
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_ticker"


def test_bad_override_name(fake_data):
    response = post(overrides={"tax_rate": 0.1})
    assert response.status_code == 422
    assert "can't be edited" in response.json()["error"]["message"]


def test_methodology_route():
    # Works without running a ticker, and sends the settings straight from the config file
    body = client.get("/api/methodology").json()
    assert body["config"]["market"]["risk_free_source"]
    assert body["notes"] and body["disclaimer"]
    # The bottom row of each spread table is -inf in the config; JSON gets None
    assert body["config"]["cost_of_debt"]["large_cap_table"][-1]["min_coverage"] is None


# --- Live test: real EDGAR + FMP --------------------------------------------


@pytest.mark.skipif(not (os.getenv("SEC_USER_AGENT") and os.getenv("FMP_API_KEY")),
                    reason="needs SEC_USER_AGENT and FMP_API_KEY in .env")
def test_real_apple_model():
    response = client.post("/api/model", json={"ticker": "AAPL"})
    assert response.status_code == 200
    body = response.json()
    assert body["company"]["name"] == "Apple Inc."
    assert body["valuation"]["value_per_share"] > 0


# --- Financials tab ----------------------------------------------------------


def test_financials_has_three_statements_with_sources(fake_data):
    body = client.get("/api/stock/FAKE/financials").json()
    assert [s["name"] for s in body["statements"]] == ["Income statement", "Balance sheet", "Cash flow statement"]
    assert len(body["fiscal_year_ends"]) == 5
    revenue = body["statements"][0]["lines"][0]
    assert revenue["label"] == "Revenue" and revenue["unit"] == "usd"
    assert revenue["values"][-1]["tag"] == "FakeTag"  # every number keeps its source
    assert body["industry_warning"] is None


def test_financials_missing_line_is_none_not_guessed(fake_data):
    # The fake company reports no cost of revenue, so every year is None.
    income = client.get("/api/stock/FAKE/financials").json()["statements"][0]
    cost = next(line for line in income["lines"] if line["item"] == "cost_of_revenue")
    assert cost["values"] == [None] * 5


def test_financials_totals_and_units(fake_data):
    lines = {line["item"]: line for s in client.get("/api/stock/FAKE/financials").json()["statements"]
             for line in s["lines"]}
    assert lines["gross_profit"]["total"] and not lines["revenue"]["total"]
    assert lines["eps_diluted"]["unit"] == "per_share"
    assert lines["diluted_shares"]["unit"] == "shares"


def test_financials_bank_gets_warning(fake_data):
    fake_data["sic"] = "6021"
    warning = client.get("/api/stock/FAKE/financials").json()["industry_warning"]
    assert "bank" in warning


def test_financials_without_10k_explains_why(fake_data, monkeypatch):
    def no_filings(ticker):
        raise edgar.EdgarError("EDGAR has no data at https://...")
    monkeypatch.setattr(edgar, "get_financials", no_filings)
    response = client.get("/api/stock/SPY/financials")
    assert response.status_code == 404
    assert "Funds (ETFs)" in response.json()["error"]["message"]


def test_financials_label_follows_a_wider_tag(fake_data, monkeypatch):
    # Coca-Cola reports payables together with accrued expenses, so the label must say so.
    def with_wide_payables(ticker):
        data = fake_financials(ticker.upper())
        for year in data["years"]:
            year["items"]["payables"] = record(500, "AccountsPayableAndAccruedLiabilitiesCurrent")
        return data
    monkeypatch.setattr(edgar, "get_financials", with_wide_payables)
    balance = client.get("/api/stock/FAKE/financials").json()["statements"][1]
    payables = next(line for line in balance["lines"] if line["item"] == "payables")
    assert payables["label"] == "Accounts payable & accrued expenses"


def test_history_fcf_subtracts_the_change_in_working_capital(fake_data, monkeypatch):
    # Working capital 0 in 2024 and 50 in 2025 (current assets 150 - cash 100 - current liabilities 0):
    # 2025 FCF = 200 x (1 - 20% tax) + 50 - 50 - 50 = 110. 2021 has no year before it, so it's None.
    def with_working_capital(ticker):
        data = fake_financials(ticker.upper())
        for year, current_assets in zip(data["years"], [100, 100, 100, 100, 150]):
            year["items"]["current_assets"] = record(current_assets)
            year["items"]["current_liabilities"] = record(0)
        return data
    monkeypatch.setattr(edgar, "get_financials", with_working_capital)
    history = post().json()["history"]
    assert history[0]["free_cash_flow"] is None
    assert history[-1]["change_in_working_capital"] == 50
    assert history[-1]["free_cash_flow"] == pytest.approx(110)


def test_events_route_returns_dated_events(monkeypatch):
    monkeypatch.setattr(edgar, "get_cik", lambda ticker: "0000000001")
    monkeypatch.setattr(edgar, "get_filings", lambda cik, since: [
        {"form": "8-K", "filingDate": "2026-07-28", "reportDate": "2026-07-28", "items": "2.02",
         "accessionNumber": "0000000001-26-000001", "primaryDocument": "a.htm"},
    ])
    body = client.get("/api/stock/fake/events").json()
    assert body["ticker"] == "FAKE"
    assert body["events"][0]["type"] == "earnings"
    assert body["events"][0]["date"] == "2026-07-28"
    assert body["source"]


def test_events_route_unknown_ticker_is_404(monkeypatch):
    def unknown(ticker):
        raise edgar.EdgarError("Ticker 'ZZZZ' was not found in the SEC's list of companies.")
    monkeypatch.setattr(edgar, "get_cik", unknown)
    response = client.get("/api/stock/ZZZZ/events")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_ticker"
