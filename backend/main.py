"""Backend for the market research site.

Run it with:  uvicorn main:app --reload
Try the routes at http://localhost:8000/docs
"""

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import edgar
import news
import prices
import stock
from model import ModelError, build_model, methodology

app = FastAPI(title="Market Research API")

# Which HTTP status goes with each error code.
ERROR_STATUS = {
    "bad_request": 400,
    "unknown_ticker": 404,
    "price_unavailable": 503,
    "edgar_error": 502,
    "etf": 422,
    "model_error": 422,
    "no_financials": 404,
    "news_unavailable": 503,
}


class ModelRequest(BaseModel):
    """What the frontend sends to /api/model."""
    # The example the /docs page fills in when you click "Try it out".
    model_config = {"json_schema_extra": {"examples": [{"ticker": "AAPL"}]}}

    ticker: str
    overrides: dict[str, float] = Field(
        default_factory=dict,
        description="Optional edits: revenue_growth, operating_margin, discount_rate, long_term_growth (decimals, 0.05 = 5%)",
    )
    price: float | None = Field(default=None, gt=0, description="Optional share price typed in by hand")


@app.get("/api/health")
def health():
    """A tiny route the frontend calls to check the backend is running."""
    return {"status": "ok"}


@app.get("/api/methodology")
def methodology_route():
    """Every setting the model uses, with sources, for the Methodology page."""
    return methodology()


def error_response(code, message):
    return JSONResponse(status_code=ERROR_STATUS.get(code, 500), content={"error": {"code": code, "message": message}})


@app.get("/api/search")
def search(q: str = ""):
    """Up to 8 companies whose ticker or name matches q, best matches first."""
    try:
        return {"results": edgar.search_companies(q)}
    except edgar.EdgarError as error:
        return error_response("edgar_error", str(error))


@app.get("/api/stock/{ticker}")
def stock_overview(ticker: str):
    """Name, price and key stats (52-week range, market cap, P/E, dividend yield, beta), each with its source."""
    try:
        return stock.get_stock_overview(ticker)
    except stock.StockError as error:
        return error_response(error.code, error.message)


@app.get("/api/stock/{ticker}/financials")
def financial_statements(ticker: str):
    """Income statement, balance sheet and cash flow statement: 5 years from the 10-Ks, each number with its source."""
    try:
        return stock.get_statements(ticker)
    except stock.StockError as error:
        return error_response(error.code, error.message)


@app.get("/api/stock/{ticker}/events")
def filing_events(ticker: str):
    """Earnings releases (8-K Item 2.02), 10-Qs and 10-Ks from the last 5 years, oldest first, each linked to EDGAR."""
    try:
        return stock.get_events(ticker)
    except stock.StockError as error:
        return error_response(error.code, error.message)


@app.get("/api/stock/{ticker}/news")
def company_news(ticker: str):
    """About the last year of headlines (headline, source, date, link), newest first."""
    try:
        return news.get_company_news(ticker)
    except news.NewsError as error:
        return error_response("news_unavailable", str(error))


@app.get("/api/stock/{ticker}/history")
def price_history(ticker: str):
    """About 5 years of daily prices (open, high, low, close, volume), oldest first."""
    try:
        return prices.get_price_history(ticker)
    except prices.PriceError as error:
        # "has no price history" means FMP doesn't know the ticker; anything else is FMP being unavailable.
        code = "unknown_ticker" if "has no price history" in str(error) else "price_unavailable"
        return error_response(code, str(error))


@app.post("/api/model")
def model(request: ModelRequest):
    """Run the DCF for a ticker and return everything the page needs."""
    try:
        return build_model(request.ticker, request.overrides, request.price)
    except ModelError as error:
        return error_response(error.code, error.message)
