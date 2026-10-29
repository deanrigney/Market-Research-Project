"""Cost of debt: the interest rate a company would pay to borrow today.

Pre-tax cost of debt = risk-free rate + default spread.
The spread depends on how risky the company's debt looks, chosen in this order:

  1. no_debt              Company has no debt, so the rate barely matters (its weight is zero).
  2. actual_rating        You entered a real credit rating in ratings.csv.
  3. synthetic            Interest coverage (operating income / interest) -> rating -> spread.
  4. cash_rich_fallback   Coverage can't be measured, but cash > debt: moderate spread.
     distressed_fallback  Operating income <= 0 and cash < debt: lowest rating bucket, flagged.
     interest_missing_fallback  Profitable, but no interest expense in the last few years: moderate spread, flagged.

ETFs are skipped (method "etf_skipped").
"""

import csv
from pathlib import Path

BACKEND_DIR = Path(__file__).parent


class CostOfDebtError(Exception):
    """A problem with the cost-of-debt inputs, with a message safe to show the user."""


def load_ratings(path):
    """Read ratings.csv into {ticker: rating}. A missing file means no ratings."""
    path = Path(path)
    if not path.is_absolute():
        path = BACKEND_DIR / path
    if not path.exists():
        return {}
    with path.open(newline="") as file:
        return {
            row["ticker"].strip().upper(): row["rating"].strip()
            for row in csv.DictReader(file)
            if row.get("ticker") and row.get("rating")
        }


def choose_table(market_cap, config):
    """Large companies get the large-cap table; smaller ones the small-cap table."""
    if market_cap is not None and market_cap >= config["large_cap_threshold"]:
        return "large_cap", config["large_cap_table"]
    return "small_cap", config["small_cap_table"]


def rating_from_coverage(coverage, table):
    """The first (best) row whose minimum coverage this company meets."""
    for row in table:
        if coverage >= row["min_coverage"]:
            return row
    return table[-1]


def _find_rating(wanted, table):
    for row in table:
        full = row["rating"].upper()
        if wanted in (full, *full.split("/")):
            return row
    return None


def rating_row(rating, table):
    """The table row for an actual rating, written either 'AA' or 'Aa2/AA'.

    The table skips some +/- steps (AA+, BBB-, ...). Those are priced at the
    base grade (AA, BBB). Returns (row, note), where note says if that happened.
    """
    wanted = rating.strip().upper()
    row = _find_rating(wanted, table)
    if row is not None:
        return row, None
    base = wanted.rstrip("+-")
    row = _find_rating(base, table) if base != wanted else None
    if row is not None:
        return row, f"rating_rounded: {wanted} entered, priced as {base} (closest grade in the spread table)"
    allowed = ", ".join(row["rating"].split("/")[1] for row in table)
    raise CostOfDebtError(f"Rating '{rating}' isn't in the spread table. Use one of: {allowed} (+ or - is fine too).")


def _latest_interest(history, max_age_years):
    """(interest expense, index of its year) for the latest year that reports it.

    Years more than max_age_years before the latest year are too old to use.
    """
    oldest_allowed = len(history) - 1 - max_age_years
    for index in range(len(history) - 1, -1, -1):
        interest = history[index].get("interest_expense")
        if interest is not None:
            return (interest, index) if index >= oldest_allowed else (None, index)
    return None, None


def estimate_cost_of_debt(ticker, history, market_cap, tax_rate, risk_free_rate, config,
                          ratings=None, is_etf=False):
    """Pick a method, then return pre- and after-tax cost of debt with every input and flag.

    history: list of years (oldest first) with plain numbers for operating_income,
             interest_expense, total_debt and cash (None if not reported).
    """
    ticker = ticker.upper()
    result = {
        "ticker": ticker,
        "method_used": None,
        "rating": None,
        "spread": None,
        "pre_tax_kd": None,
        "after_tax_kd": None,
        "coverage_ratio": None,
        "spread_table": None,
        "interest_year": None,
        "sanity_check_rate": None,
        "flags": [],
    }

    if is_etf:
        result["method_used"] = "etf_skipped"
        result["flags"].append("etf_skipped: a fund has no cost of debt of its own")
        return result

    latest = history[-1]
    ebit = latest.get("operating_income")
    debt = latest.get("total_debt")
    cash = latest.get("cash") or 0
    interest, interest_index = _latest_interest(history, config["max_interest_age_years"])
    if interest is None and interest_index is not None:
        result["flags"].append(
            f"interest_too_old: latest interest expense reported is for FY ending "
            f"{history[interest_index]['fiscal_year_end']}, more than "
            f"{config['max_interest_age_years']} years old, so it isn't used"
        )
        interest_index = None
    if interest_index is not None:
        result["interest_year"] = history[interest_index]["fiscal_year_end"]
        if interest_index != len(history) - 1:
            result["flags"].append(
                f"interest_from_older_year: latest interest expense reported is for "
                f"FY ending {result['interest_year']}"
            )

    table_name, table = choose_table(market_cap, config)
    result["spread_table"] = table_name
    ratings = ratings or {}

    if not debt:
        result["method_used"] = "no_debt"
        spread = config["moderate_spread"]
        result["flags"].append("no_debt: debt weight is zero, so this rate doesn't affect the value")
    elif ticker in ratings:
        result["method_used"] = "actual_rating"
        row, note = rating_row(ratings[ticker], table)
        if note:
            result["flags"].append(note)
        result["rating"] = row["rating"]
        spread = row["spread"]
    elif ebit is not None and ebit > 0 and interest is not None and interest > 0:
        result["method_used"] = "synthetic"
        result["coverage_ratio"] = ebit / interest
        row = rating_from_coverage(result["coverage_ratio"], table)
        result["rating"] = row["rating"]
        spread = row["spread"]
    elif cash > debt:
        result["method_used"] = "cash_rich_fallback"
        spread = config["moderate_spread"]
    elif ebit is None or ebit <= 0:
        result["method_used"] = "distressed_fallback"
        if ebit is not None and interest:
            result["coverage_ratio"] = ebit / interest
            row = rating_from_coverage(result["coverage_ratio"], table)
        else:
            row = table[-1]
        result["rating"] = row["rating"]
        spread = row["spread"]
        result["flags"].append("review: operating income is zero or negative and debt exceeds cash")
    else:
        result["method_used"] = "interest_missing_fallback"
        spread = config["moderate_spread"]
        result["flags"].append("review: company has debt but no recent gross interest expense is reported")

    # Guardrails: never below the risk-free rate, never more than risk-free + the cap.
    spread = max(spread, 0.0)
    if spread > config["max_spread_above_risk_free"]:
        result["flags"].append(
            f"capped: spread of {spread:.2%} cut to the {config['max_spread_above_risk_free']:.0%} maximum"
        )
        spread = config["max_spread_above_risk_free"]

    result["spread"] = spread
    result["pre_tax_kd"] = risk_free_rate + spread
    result["after_tax_kd"] = result["pre_tax_kd"] * (1 - tax_rate)

    # Sanity check: what the company actually paid, interest / average debt, in the interest year.
    if interest and interest_index is not None and interest_index > 0:
        start_debt = history[interest_index - 1].get("total_debt")
        end_debt = history[interest_index].get("total_debt")
        if start_debt and end_debt:
            result["sanity_check_rate"] = interest / ((start_debt + end_debt) / 2)
            gap = abs(result["sanity_check_rate"] - result["pre_tax_kd"])
            if gap > config["sanity_check_tolerance"]:
                result["flags"].append(
                    f"sanity_check_gap: interest / average debt is {result['sanity_check_rate']:.2%}, "
                    f"{gap:.1%} away from the {result['pre_tax_kd']:.2%} used"
                )

    return result
