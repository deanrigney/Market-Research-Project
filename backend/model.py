"""Join the pieces: EDGAR history + price and beta + the DCF.

build_model() is what the API route calls. It returns everything the
page needs in one dictionary, or raises ModelError with a code the
frontend can act on (e.g. "price_unavailable" -> show a price box).
"""

import math

import dcf
import edgar
import prices
from cost_of_debt import CostOfDebtError

DISCLAIMER = (
    "This is a learning and research tool, not investment advice. "
    "Numbers come from public filings and simple assumptions and may be wrong."
)


class ModelError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def plain_history(years):
    """Turn step 1's source records into plain numbers (None if not reported)."""
    return [
        {"fiscal_year_end": year["fiscal_year_end"],
         **{item: (record["value"] if record else None) for item, record in year["items"].items()}}
        for year in years
    ]


def history_table(years, plain, tax_rate, use_working_capital=True):
    """Each year's values with their sources, plus growth, margin, working capital and free cash flow.

    Free cash flow uses the same formula as the forecast so the two line up:
    operating income x (1 - tax rate) + D&A - capex - increase in working capital.
    The first year has no year before it to measure the increase against, so its FCF is None.
    """
    rows = []
    for index, (year, values) in enumerate(zip(years, plain)):
        revenue = values["revenue"]
        previous = plain[index - 1] if index > 0 else None
        op = values["operating_income"]
        da = values["depreciation_amortization"]
        capex = values["capex"]
        wc = dcf.working_capital(values)
        previous_wc = dcf.working_capital(previous) if previous else None
        change_in_wc = wc - previous_wc if None not in (wc, previous_wc) else None
        if not use_working_capital:
            change_in_wc = 0  # the company reports no working capital, so the forecast leaves it out too
        rows.append({
            "fiscal_year_end": year["fiscal_year_end"],
            "items": year["items"],
            "revenue_growth": revenue / previous["revenue"] - 1 if revenue and previous and previous["revenue"] else None,
            "operating_margin": op / revenue if op is not None and revenue else None,
            "working_capital": wc,
            "change_in_working_capital": change_in_wc,
            "free_cash_flow": op * (1 - tax_rate) + da - capex - change_in_wc
            if None not in (op, da, capex, change_in_wc) else None,
        })
    return rows


def industry_kind(sic, config):
    """The industry entry from the config ("bank", "insurer", "REIT") if the SIC code is one, else None."""
    if not sic:
        return None
    code = int(sic)
    for kind in config["industry_warnings"]["kinds"]:
        if any(low <= code <= high for low, high in kind["sic_ranges"]):
            return kind
    return None


def industry_warning(sic, config):
    """A warning if the company is a bank, insurer or REIT, judged by SIC code."""
    kind = industry_kind(sic, config)
    if kind is None:
        return None
    return (f"This company looks like a {kind['name']} (SIC {int(sic)}). {kind['why']} "
            "Treat this DCF result with extra caution.")


def _json_safe(value):
    """JSON can't hold infinity, so send it as None ("no limit")."""
    if isinstance(value, float) and math.isinf(value):
        return None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def methodology():
    """Settings and notes for the Methodology page, straight from dcf_config.toml."""
    return _json_safe({"config": dcf.load_config(), "notes": dcf.NOTES, "disclaimer": DISCLAIMER})


def build_model(ticker, overrides=None, manual_price=None):
    ticker = ticker.strip().upper()
    if not ticker:
        raise ModelError("bad_request", "Please enter a ticker.")
    config = dcf.load_config()

    # 0. Is it a real ticker? (Checked first so a typo doesn't use up an FMP call.)
    try:
        edgar.get_cik(ticker)
    except edgar.EdgarError as error:
        code = "unknown_ticker" if "not found" in str(error) else "edgar_error"
        raise ModelError(code, str(error)) from error

    # 1. Price and beta (before the financials, so a fund gets a clear message)
    if manual_price is not None:
        price = {"ticker": ticker, "price": manual_price, "currency": "USD", "beta": None,
                 "is_etf": False, "fetched_at": None, "source": "Entered by you"}
        try:
            # Still try for beta; if FMP is down we just go without it.
            fetched = prices.get_price_and_beta(ticker)
            price["beta"], price["is_etf"] = fetched["beta"], fetched["is_etf"]
        except prices.PriceError:
            pass
    else:
        try:
            price = prices.get_price_and_beta(ticker)
        except prices.PriceError as error:
            raise ModelError("price_unavailable", f"{error} You can type the price in by hand.") from error
    if price["is_etf"]:
        raise ModelError("etf", f"{ticker} is an ETF (a fund). A DCF values a single company, so it doesn't apply.")

    # 2. EDGAR history
    try:
        financials = edgar.get_financials(ticker)
    except edgar.EdgarError as error:
        raise ModelError("edgar_error", str(error)) from error
    plain = plain_history(financials["years"])
    warning = industry_warning(financials["sic"], config)

    # 3. The DCF
    company = {"ticker": ticker, "price": price["price"], "beta": price["beta"],
               "is_etf": price["is_etf"], "history": plain}
    try:
        result = dcf.run_dcf(company, overrides=overrides, config=config)
    except (dcf.DCFError, CostOfDebtError) as error:
        # Banks and REITs often fail here (no operating income line), so explain why.
        message = f"{warning} {error}" if warning else str(error)
        raise ModelError("model_error", message) from error

    return _json_safe({
        "company": {key: financials[key] for key in ("ticker", "cik", "name", "sic", "sic_description")},
        "price": price,
        "industry_warning": warning,
        "history": history_table(financials["years"], plain, result["assumptions"]["tax_rate"]["value"],
                                 result["assumptions"]["working_capital_pct_revenue"]["value"] is not None),
        "history_fcf_note": "Free cash flow here uses the forecast formula: operating income x "
                            "(1 - model tax rate) + D&A - capex - increase in working capital. The first year "
                            "has no year before it to measure the increase, so it shows \"—\".",
        **result,
        "disclaimer": DISCLAIMER,
    })
