"""Key stats for the stock page: price, 52-week range, market cap, P/E, dividend yield, beta.

Every stat carries a "source" line. Nothing is estimated silently: if a stat
can't be worked out, its value is None and a "note" says why.

It reuses the cached FMP profile and price history and the cached EDGAR facts,
so it costs no extra FMP calls beyond what the page already needs.
"""

from datetime import date, timedelta

import dcf
import edgar
import prices
from model import industry_kind


class StockError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def week52_range(days, last_date):
    """Highest daily high and lowest daily low over the 52 weeks up to last_date, with their dates."""
    start = (date.fromisoformat(last_date) - timedelta(days=364)).isoformat()
    window = [d for d in days if d["date"] >= start and d["high"] is not None and d["low"] is not None]
    if not window:
        return None
    high = max(window, key=lambda d: d["high"])
    low = min(window, key=lambda d: d["low"])
    return {"high": high["high"], "high_date": high["date"], "low": low["low"], "low_date": low["date"],
            "from_date": window[0]["date"], "to_date": last_date}


def pe_ratio(price, eps_record):
    """Price ÷ diluted EPS from the latest 10-K. Not meaningful when earnings are zero or negative."""
    if eps_record is None:
        return None, "The latest 10-K has no diluted EPS."
    if eps_record["value"] <= 0:
        return None, f"Not meaningful: diluted EPS was ${eps_record['value']:.2f} (a loss)."
    return price / eps_record["value"], None


def get_stock_overview(ticker):
    ticker = ticker.strip().upper()

    # Is it a real ticker? (The SEC list is cached and free, so a typo costs no FMP calls.)
    try:
        cik = edgar.get_cik(ticker)
    except edgar.EdgarError as error:
        code = "unknown_ticker" if "not found" in str(error) else "edgar_error"
        raise StockError(code, str(error)) from error

    try:
        quote = prices.get_quote(ticker)
    except prices.PriceError as error:
        raise StockError("price_unavailable", str(error)) from error

    # The free FMP plan doesn't include price history for every symbol (e.g. many smaller
    # companies), so the page must still work without it.
    try:
        history = prices.get_price_history(ticker)
        history_note = None
    except prices.PriceError as error:
        history, history_note = None, str(error)

    price = quote["price"]
    stats = {}

    w52 = week52_range(history["prices"], history["last_date"]) if history else None
    if w52:
        stats["week52"] = {**w52, "note": None,
                           "source": "Calculated from daily highs and lows over the last 52 weeks (Tiingo prices, adjusted for splits)"}
    elif quote["range_52w"]:
        stats["week52"] = {**quote["range_52w"], "high_date": None, "low_date": None,
                           "source": "Financial Modeling Prep's 52-week range (dates not provided)",
                           "note": "Daily price history isn't available for this ticker, so the range can't be checked or dated."}
    else:
        stats["week52"] = {"high": None, "low": None, "high_date": None, "low_date": None,
                           "source": "Financial Modeling Prep", "note": "Not available."}

    stats["market_cap"] = {
        "value": quote["market_cap"],
        "source": "Financial Modeling Prep (price × shares outstanding)",
        "note": None,
    }

    # P/E uses the latest 10-K. EDGAR may have no financials (e.g. for an ETF): then P/E is just unavailable.
    eps_record, eps_note = None, None
    try:
        years = edgar.get_financials(ticker)["years"]
        eps_record = years[-1]["items"].get("eps_diluted")
        fiscal_year_end = years[-1]["fiscal_year_end"]
    except edgar.EdgarError:
        fiscal_year_end = None
        eps_note = ("A fund has no earnings of its own, so it has no P/E." if quote["is_etf"]
                    else "No 10-K financials were found on SEC EDGAR, so P/E can't be calculated.")
    pe, pe_note = pe_ratio(price, eps_record) if eps_note is None else (None, eps_note)
    stats["pe"] = {
        "value": pe,
        "eps": eps_record["value"] if eps_record else None,
        "eps_fiscal_year_end": fiscal_year_end,
        "eps_filing": {k: eps_record[k] for k in ("tag", "form", "filed", "accn")} if eps_record else None,
        "source": "Price ÷ diluted EPS from the latest 10-K (annual, not trailing 12 months)",
        "note": pe_note,
    }

    dividend = quote["annual_dividend"]
    stats["dividend_yield"] = {
        "value": dividend / price if dividend is not None and price else None,
        "dividend": dividend,
        "source": "Annual dividend per share (Financial Modeling Prep) ÷ price",
        "note": "No dividend." if dividend == 0 else None,
    }

    stats["beta"] = {
        "value": quote["beta"],
        "source": "Financial Modeling Prep",
        "note": None if quote["beta"] is not None else "Not available.",
    }

    return {
        "ticker": ticker,
        "cik": cik,
        **{key: quote[key] for key in ("name", "sector", "industry", "exchange", "currency", "is_etf")},
        "price": {key: quote[key] for key in ("price", "change", "change_pct", "source", "fetched_at")},
        "has_history": history is not None,
        "history_note": history_note,  # why there's no chart, if there isn't one
        "stats": stats,
    }


# ---------------------------------------------------------------------------
# Financial statements (the Financials tab)
# ---------------------------------------------------------------------------

# Plain-English names for each line, in the words a 10-K uses.
LINE_LABELS = {
    "revenue": "Revenue",
    "cost_of_revenue": "Cost of revenue",
    "gross_profit": "Gross profit",
    "sga": "Selling, general & administrative",
    "research_development": "Research & development",
    "operating_income": "Operating income",
    "interest_expense": "Interest expense",
    "pretax_income": "Income before taxes",
    "income_tax": "Income tax",
    "net_income": "Net income",
    "eps_diluted": "Diluted EPS",
    "diluted_shares": "Diluted shares",
    "cash": "Cash & equivalents",
    "short_term_investments": "Short-term investments",
    "receivables": "Accounts receivable",
    "inventory": "Inventory",
    "current_assets": "Total current assets",
    "total_assets": "Total assets",
    "payables": "Accounts payable",
    "short_term_debt": "Short-term debt",
    "current_liabilities": "Total current liabilities",
    "total_debt": "Total debt",
    "total_liabilities": "Total liabilities",
    "equity": "Shareholders' equity",
    "operating_cash_flow": "Cash from operations",
    "depreciation_amortization": "Depreciation & amortization",
    "capex": "Capital expenditures",
    "buybacks": "Share buybacks",
    "dividends_paid": "Dividends paid",
}

# Subtotals and totals, shown in bold like on a real statement.
TOTAL_LINES = {"gross_profit", "operating_income", "net_income", "current_assets", "total_assets",
               "current_liabilities", "total_liabilities", "equity", "operating_cash_flow"}


def _line_unit(item):
    """How the frontend should format a line: dollars, dollars per share, or a share count."""
    if item in edgar.PER_SHARE_ITEMS:
        return "per_share"
    if item in edgar.SHARE_ITEMS:
        return "shares"
    return "usd"


def _label(item, values):
    """The line's name, adjusted when the company's tag covers more than the usual line."""
    tags = {record["tag"] for record in values if record}
    if item == "payables" and "AccountsPayableAndAccruedLiabilitiesCurrent" in tags:
        return "Accounts payable & accrued expenses"  # Coca-Cola reports the two together
    return LINE_LABELS[item]


def get_statements(ticker):
    """The three financial statements, 5 fiscal years each, every number with its source.

    Lines are in edgar.STATEMENTS order. Each value is EDGAR's source record
    ({value, tag, form, filed, accn}, plus a note when we calculated it) or None if not reported.
    """
    ticker = ticker.strip().upper()
    try:
        edgar.get_cik(ticker)
    except edgar.EdgarError as error:
        code = "unknown_ticker" if "not found" in str(error) else "edgar_error"
        raise StockError(code, str(error)) from error
    try:
        financials = edgar.get_financials(ticker)
    except edgar.EdgarError as error:
        raise StockError(
            "no_financials",
            f"SEC EDGAR has no 10-K financial statements for {ticker}. Funds (ETFs) and some foreign "
            "companies don't file them.",
        ) from error

    years = financials["years"]
    statements = [
        {
            "name": name,
            "lines": [
                {
                    "item": item,
                    "label": _label(item, [year["items"].get(item) for year in years]),
                    "total": item in TOTAL_LINES,
                    "unit": _line_unit(item),
                    "values": [year["items"].get(item) for year in years],
                }
                for item in items
            ],
        }
        for name, items in edgar.STATEMENTS.items()
    ]

    # Banks, insurers and REITs organize their statements differently, so many lines will be blank.
    kind = industry_kind(financials["sic"], dcf.load_config())
    warning = None
    if kind:
        warning = (f"This company looks like a {kind['name']} (SIC {int(financials['sic'])}). Its statements are "
                   "organized differently from a typical company's (a bank has no gross profit or inventory, for "
                   "example), so some lines here are blank or don't mean quite the same thing.")

    return {
        "ticker": ticker,
        "cik": financials["cik"],
        "name": financials["name"],
        "fiscal_year_ends": [year["fiscal_year_end"] for year in years],
        "statements": statements,
        "industry_warning": warning,
        "source": "SEC EDGAR, annual 10-K filings (XBRL company facts)",
    }


def get_events(ticker):
    """Earnings releases, 10-Qs and 10-Ks from the last 5 years, for the price chart's markers."""
    ticker = ticker.strip().upper()
    try:
        cik = edgar.get_cik(ticker)
    except edgar.EdgarError as error:
        code = "unknown_ticker" if "not found" in str(error) else "edgar_error"
        raise StockError(code, str(error)) from error

    # A little over 5 years, so the 5Y chart's first days are covered too.
    since = (date.today() - timedelta(days=5 * 366 + 7)).isoformat()
    try:
        events = edgar.filing_events(edgar.get_filings(cik, since), cik)
    except edgar.EdgarError as error:
        raise StockError("edgar_error", str(error)) from error
    return {
        "ticker": ticker,
        "cik": cik,
        "since": since,
        "events": events,
        "source": "SEC EDGAR filing index (earnings releases are 8-Ks with Item 2.02)",
    }
