"""A simple 5-year discounted cash flow (DCF) model.

Pure functions: numbers in, numbers out, no internet. Every assumption
comes back with a plain-English note on where its value came from.

The idea in one line: a company is worth the cash it will produce in the
future, with each future dollar shrunk ("discounted") because a dollar
later is worth less than a dollar today.
"""

import tomllib
from pathlib import Path

from cost_of_debt import estimate_cost_of_debt, load_ratings

CONFIG_PATH = Path(__file__).parent / "dcf_config.toml"

EDITABLE = ("revenue_growth", "operating_margin", "discount_rate", "long_term_growth")

NOTES = [
    "Working capital is non-cash working capital: current assets minus cash and short-term investments, "
    "minus current liabilities other than short-term debt. One-off items (such as assets held for sale or a "
    "large accrued payment) can swing it; the 3-year average only partly smooths that.",
    "Cash is cash and cash equivalents only; marketable securities are not added.",
    "Debt is borrowings only; lease liabilities are not included.",
    "Shares are the latest year's weighted-average diluted shares.",
]


class DCFError(Exception):
    """The model can't be run, with a message safe to show the user."""


def load_config(path=CONFIG_PATH):
    return tomllib.loads(Path(path).read_text())


def _fy(year):
    return f"FY{year['fiscal_year_end'][:4]}"


# ---------------------------------------------------------------------------
# 1. Default assumptions from history
# ---------------------------------------------------------------------------


def revenue_cagr(history):
    """Compound annual growth rate of revenue from the first to the last year.

    Example: 100 -> 121 over 2 years is 10% a year, because 100 x 1.1 x 1.1 = 121.
    """
    with_revenue = [y for y in history if y.get("revenue")]
    if len(with_revenue) < 2:
        return None, None, None
    first, last = with_revenue[0], with_revenue[-1]
    if first["revenue"] <= 0:
        return None, None, None
    periods = len(with_revenue) - 1
    return (last["revenue"] / first["revenue"]) ** (1 / periods) - 1, first, last


def _average_ratio(years, numerator, denominator="revenue"):
    """Average of numerator / denominator over the years that report both."""
    ratios = [y[numerator] / y[denominator] for y in years
              if y.get(numerator) is not None and y.get(denominator)]
    return (sum(ratios) / len(ratios), len(ratios)) if ratios else (None, 0)


def working_capital(year):
    """Non-cash working capital: the cash tied up in running the business day to day.

    (current assets - cash - short-term investments) - (current liabilities - short-term debt).
    Cash and investments are left out because the DCF adds cash separately; short-term debt is
    left out because it's already counted as debt.
    Example: 500 current assets, 100 cash, 50 investments, 300 current liabilities, 40 short-term debt
    -> (500 - 100 - 50) - (300 - 40) = 350 - 260 = 90.
    Returns None if the company doesn't report current assets and current liabilities (e.g. banks).
    """
    if year.get("current_assets") is None or year.get("current_liabilities") is None:
        return None
    operating_assets = year["current_assets"] - (year.get("cash") or 0) - (year.get("short_term_investments") or 0)
    operating_liabilities = year["current_liabilities"] - (year.get("short_term_debt") or 0)
    return operating_assets - operating_liabilities


def historical_defaults(history, config):
    """Starting assumptions taken from the company's own history.

    Returns {name: {"value": number or None, "source": text}}.
    """
    forecast_config = config["forecast"]
    last_3 = history[-3:]
    defaults = {}

    cagr, first, last = revenue_cagr(history)
    if cagr is None:
        defaults["revenue_growth"] = {"value": None, "source": "Not enough revenue history to measure growth"}
    else:
        capped = min(max(cagr, forecast_config["growth_floor"]), forecast_config["growth_cap"])
        source = f"Revenue CAGR {_fy(first)}-{_fy(last)} of {cagr:.1%}"
        if capped != cagr:
            source += (f", capped to the {forecast_config['growth_floor']:.0%} to "
                       f"{forecast_config['growth_cap']:.0%} range")
        source += f"; fades to {forecast_config['growth_end']:.0%} by year {forecast_config['years']}"
        defaults["revenue_growth"] = {"value": capped, "source": source}

    for name, item, label in [
        ("operating_margin", "operating_income", "operating margin"),
        ("da_pct_revenue", "depreciation_amortization", "D&A as % of revenue"),
        ("capex_pct_revenue", "capex", "capex as % of revenue"),
    ]:
        value, count = _average_ratio(last_3, item)
        source = f"{count}-year average {label}" if count else f"Not reported, so no {label} available"
        defaults[name] = {"value": value, "source": source}

    # Working capital as % of revenue. Missing (e.g. a bank) means working capital changes are
    # left out, and the source says so; it never stops the model.
    ratios = [working_capital(y) / y["revenue"] for y in last_3 if working_capital(y) is not None and y.get("revenue")]
    if ratios:
        defaults["working_capital_pct_revenue"] = {
            "value": sum(ratios) / len(ratios),
            "source": f"{len(ratios)}-year average non-cash working capital as % of revenue",
        }
    else:
        defaults["working_capital_pct_revenue"] = {
            "value": None,
            "source": "Not reported (no current assets and liabilities), so working capital changes are left out",
        }

    # Tax: total tax / total pre-tax income over 3 years. Adding the years up first
    # stops one odd year (e.g. a tax refund) from swinging the average.
    taxed = [y for y in last_3 if y.get("income_tax") is not None and y.get("pretax_income") is not None]
    total_pretax = sum(y["pretax_income"] for y in taxed)
    rate = sum(y["income_tax"] for y in taxed) / total_pretax if total_pretax > 0 else None
    if rate is not None and 0 <= rate <= 0.5:
        defaults["tax_rate"] = {"value": rate, "source": f"{len(taxed)}-year effective tax rate (total tax / total pre-tax income)"}
    else:
        defaults["tax_rate"] = {
            "value": forecast_config["statutory_tax_rate"],
            "source": f"US federal statutory rate of {forecast_config['statutory_tax_rate']:.0%}, "
                      "because the company's own tax rate wasn't meaningful (losses or unusual taxes)",
        }

    defaults["long_term_growth"] = {
        "value": forecast_config["long_term_growth"],
        "source": forecast_config["long_term_growth_source"],
    }
    return defaults


# ---------------------------------------------------------------------------
# 2. Discount rate
# ---------------------------------------------------------------------------


def cost_of_equity(risk_free_rate, beta, equity_risk_premium):
    """CAPM: the return shareholders expect.

    Example: 5% risk-free + 1.2 beta x 5% premium = 11%.
    """
    return risk_free_rate + beta * equity_risk_premium


def wacc(cost_of_equity_rate, after_tax_cost_of_debt, equity_value, debt):
    """Weighted average cost of capital: each cost weighted by its share of total funding.

    Example: $80 equity at 10% and $20 debt at 4% -> 0.8 x 10% + 0.2 x 4% = 8.8%.
    """
    total = equity_value + debt
    return (equity_value / total) * cost_of_equity_rate + (debt / total) * after_tax_cost_of_debt


# ---------------------------------------------------------------------------
# 3. Forecast
# ---------------------------------------------------------------------------


def revenue_growth_path(start_growth, end_growth, years):
    """Growth for each forecast year, sliding in equal steps from start to end.

    Example: 10% to 3% over 5 years -> 10%, 8.25%, 6.5%, 4.75%, 3%.
    """
    if years == 1:
        return [start_growth]
    step = (end_growth - start_growth) / (years - 1)
    return [start_growth + step * i for i in range(years)]


def forecast(base_revenue, growth_path, operating_margin, tax_rate, da_pct, capex_pct, wc_pct=0):
    """Free cash flow for each forecast year.

    Free cash flow = operating income x (1 - tax rate) + D&A - capex - increase in working capital.
    D&A is added back because it's an expense on paper, not cash going out.
    Working capital stays the same % of revenue, so it grows by wc_pct x the increase in revenue.
    Example: working capital 10% of revenue, revenue up $50 -> $5 more cash tied up, so FCF is $5 lower.
    If working capital is negative (suppliers fund the business), growth releases cash instead.
    """
    rows = []
    revenue = base_revenue
    for year, growth in enumerate(growth_path, start=1):
        previous_revenue = revenue
        revenue = revenue * (1 + growth)
        change_in_wc = wc_pct * (revenue - previous_revenue)
        operating_income = revenue * operating_margin
        taxes = operating_income * tax_rate
        da = revenue * da_pct
        capex = revenue * capex_pct
        rows.append({
            "year": year,
            "growth": growth,
            "revenue": revenue,
            "operating_income": operating_income,
            "taxes": taxes,
            "after_tax_operating_income": operating_income - taxes,
            "depreciation_amortization": da,
            "capex": capex,
            "change_in_working_capital": change_in_wc,
            "free_cash_flow": operating_income - taxes + da - capex - change_in_wc,
        })
    return rows


# ---------------------------------------------------------------------------
# 4. Discounting and terminal value
# ---------------------------------------------------------------------------


def present_value(cash_flow, rate, year):
    """What a future cash flow is worth today.

    Example: $100 in 1 year at 10% -> 100 / 1.10 = $90.91; in 2 years -> 100 / 1.10^2 = $82.64.
    """
    return cash_flow / (1 + rate) ** year


def terminal_value(last_cash_flow, rate, long_term_growth):
    """Value at the end of the forecast of every year after it (growing forever).

    Gordon growth formula: next year's cash flow / (discount rate - growth).
    Example: $100 growing 2% at 10% -> 100 x 1.02 / 0.08 = $1,275.
    """
    if rate <= long_term_growth:
        raise DCFError(
            f"The discount rate ({rate:.2%}) must be higher than long-term growth "
            f"({long_term_growth:.2%}), otherwise the value would be infinite."
        )
    return last_cash_flow * (1 + long_term_growth) / (rate - long_term_growth)


# ---------------------------------------------------------------------------
# 4b. Sensitivity: the value at other discount rates and long-term growth rates
# ---------------------------------------------------------------------------

# How far each row and column of the table moves from the model's own rate: -1% ... +1%.
SENSITIVITY_STEPS = [-0.01, -0.005, 0.0, 0.005, 0.01]


def value_per_share(rows, rate, long_term_growth, debt, cash, shares):
    """Value per share for the same forecast cash flows at a different discount rate and long-term growth.

    The forecast itself (revenue, margins, cash flow) doesn't depend on either one; they only
    change how the cash flows are discounted and the terminal value. None when the rate isn't
    above growth (the terminal value formula breaks down).
    """
    if rate <= long_term_growth:
        return None
    sum_pv = sum(present_value(row["free_cash_flow"], rate, row["year"]) for row in rows)
    tv = terminal_value(rows[-1]["free_cash_flow"], rate, long_term_growth)
    return (sum_pv + present_value(tv, rate, len(rows)) - debt + cash) / shares


def sensitivity_table(rows, rate, long_term_growth, debt, cash, shares, steps=SENSITIVITY_STEPS):
    """A grid of values per share: one row per discount rate, one column per long-term growth rate.

    The middle cell is the model's own answer.
    """
    rates = [rate + step for step in steps]
    growths = [long_term_growth + step for step in steps]
    return {
        "discount_rates": rates,
        "long_term_growths": growths,
        "values": [[value_per_share(rows, r, g, debt, cash, shares) for g in growths] for r in rates],
    }


# ---------------------------------------------------------------------------
# 5. Warnings: when the number needs a caveat
# ---------------------------------------------------------------------------


def valuation_warnings(rows, valuation, terminal_share_limit):
    """Plain-English caveats about the result. They never change the math."""
    warnings = []
    if valuation["value_per_share"] <= 0:
        warnings.append(
            "The value per share is zero or negative because the forecast cash flows don't cover "
            "the company's debt. A simple DCF doesn't suit companies that are only just becoming profitable."
        )
    negative_years = [str(row["year"]) for row in rows if row["free_cash_flow"] < 0]
    if negative_years:
        warnings.append(
            f"Free cash flow is negative in forecast year(s) {', '.join(negative_years)}: capex and the increase "
            "in working capital are higher than after-tax operating income plus D&A. Check the operating margin "
            "assumption."
        )
    # A share of a negative total doesn't mean anything, so only check when the value is positive.
    share = valuation["terminal_share_of_value"]
    if valuation["value_per_share"] > 0 and share is not None and share > terminal_share_limit:
        warnings.append(
            f"{share:.0%} of this value comes from years after year 5 (the terminal value), so it is "
            "very sensitive to the long-term growth and discount rate assumptions."
        )
    return warnings


# ---------------------------------------------------------------------------
# 6. Put it all together
# ---------------------------------------------------------------------------


def run_dcf(company, overrides=None, config=None, ratings=None):
    """Run the full model.

    company: {"ticker", "price", "beta", "is_etf", "history": [years, oldest first]}
             where each year has plain numbers (or None) for the step 1 items
             plus interest_expense.
    overrides: optional {assumption name: value} for the four editable assumptions.
    """
    config = config or load_config()
    overrides = overrides or {}
    unknown = set(overrides) - set(EDITABLE)
    if unknown:
        raise DCFError(f"These assumptions can't be edited: {', '.join(sorted(unknown))}")

    ticker = company["ticker"].upper()
    if company.get("is_etf"):
        raise DCFError(f"{ticker} is an ETF (a fund). A DCF values a single company, so it doesn't apply.")

    history = company["history"]
    latest = history[-1]
    price = company.get("price")
    beta = company.get("beta")
    shares = latest.get("diluted_shares")
    cash = latest.get("cash") or 0
    debt = latest.get("total_debt") or 0
    market = config["market"]

    if not latest.get("revenue"):
        raise DCFError(f"{ticker} has no revenue reported for its latest year, so there's nothing to forecast.")
    if not shares:
        raise DCFError(f"{ticker} has no diluted share count for its latest year.")

    assumptions = historical_defaults(history, config)
    for name in ("revenue_growth", "operating_margin", "da_pct_revenue", "capex_pct_revenue"):
        if assumptions[name]["value"] is None and name not in overrides:
            raise DCFError(f"Can't run the model: {assumptions[name]['source']}.")

    # Cost of debt and discount rate
    market_cap = price * shares if price else None
    cost_of_debt = estimate_cost_of_debt(
        ticker, history, market_cap, assumptions["tax_rate"]["value"],
        market["risk_free_rate"], config["cost_of_debt"],
        ratings=load_ratings(config["cost_of_debt"]["ratings_file"]) if ratings is None else ratings,
    )
    discount = {
        "risk_free_rate": market["risk_free_rate"],
        "risk_free_source": market["risk_free_source"],
        "equity_risk_premium": market["equity_risk_premium"],
        "equity_risk_premium_source": market["equity_risk_premium_source"],
        "beta": beta,
        "cost_of_equity": None,
        "after_tax_cost_of_debt": cost_of_debt["after_tax_kd"],
        "market_cap": market_cap,
        "debt": debt,
        "equity_weight": None,
        "debt_weight": None,
        "wacc": None,
    }
    if beta is not None and market_cap:
        discount["cost_of_equity"] = cost_of_equity(market["risk_free_rate"], beta, market["equity_risk_premium"])
        discount["equity_weight"] = market_cap / (market_cap + debt)
        discount["debt_weight"] = debt / (market_cap + debt)
        discount["wacc"] = wacc(discount["cost_of_equity"], cost_of_debt["after_tax_kd"], market_cap, debt)
        assumptions["discount_rate"] = {
            "value": discount["wacc"],
            "source": "WACC: CAPM cost of equity blended with after-tax cost of debt "
                      f"({cost_of_debt['method_used']} method), weighted by market cap and debt",
        }
    else:
        missing = "beta" if beta is None else "share price"
        assumptions["discount_rate"] = {
            "value": market["fallback_discount_rate"],
            "source": f"{market['fallback_discount_rate_source']} (missing {missing})",
        }

    # Your edits replace the defaults; the default is kept so the UI can show both.
    for name, value in overrides.items():
        assumptions[name]["default"] = assumptions[name]["value"]
        assumptions[name]["default_source"] = assumptions[name]["source"]
        assumptions[name]["value"] = value
        assumptions[name]["source"] = "Your input"
    for name, assumption in assumptions.items():
        assumption["editable"] = name in EDITABLE

    value = {name: a["value"] for name, a in assumptions.items()}
    years = config["forecast"]["years"]
    rate = value["discount_rate"]

    # Forecast and discount each year
    growth_path = revenue_growth_path(value["revenue_growth"], config["forecast"]["growth_end"], years)
    rows = forecast(latest["revenue"], growth_path, value["operating_margin"], value["tax_rate"],
                    value["da_pct_revenue"], value["capex_pct_revenue"], value["working_capital_pct_revenue"] or 0)
    for row in rows:
        row["discount_factor"] = 1 / (1 + rate) ** row["year"]
        row["present_value"] = present_value(row["free_cash_flow"], rate, row["year"])

    # Terminal value
    tv = terminal_value(rows[-1]["free_cash_flow"], rate, value["long_term_growth"])
    terminal = {
        "next_year_cash_flow": rows[-1]["free_cash_flow"] * (1 + value["long_term_growth"]),
        "value": tv,
        "present_value": present_value(tv, rate, years),
    }

    # Enterprise value -> equity value -> per share
    sum_pv = sum(row["present_value"] for row in rows)
    enterprise_value = sum_pv + terminal["present_value"]
    equity_value = enterprise_value - debt + cash
    per_share = equity_value / shares
    valuation = {
        "sum_pv_cash_flows": sum_pv,
        "pv_terminal_value": terminal["present_value"],
        "terminal_share_of_value": terminal["present_value"] / enterprise_value if enterprise_value else None,
        "enterprise_value": enterprise_value,
        "debt": debt,
        "cash": cash,
        "equity_value": equity_value,
        "diluted_shares": shares,
        "value_per_share": per_share,
        "price": price,
        "upside": per_share / price - 1 if price else None,
    }

    return {
        "ticker": ticker,
        "base_year": latest["fiscal_year_end"],
        "assumptions": assumptions,
        "discount_rate": discount,
        "cost_of_debt": cost_of_debt,
        "forecast": rows,
        "terminal": terminal,
        "valuation": valuation,
        "sensitivity": sensitivity_table(rows, rate, value["long_term_growth"], debt, cash, shares),
        "warnings": valuation_warnings(rows, valuation, config["warnings"]["terminal_share"]),
        "notes": NOTES,
    }
