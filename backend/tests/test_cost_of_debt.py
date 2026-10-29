import pytest

from cost_of_debt import CostOfDebtError, estimate_cost_of_debt, rating_from_coverage
from dcf import load_config

CONFIG = load_config()["cost_of_debt"]
RISK_FREE = 0.05
TAX = 0.25
LARGE = 10_000_000_000  # $10B market cap
SMALL = 1_000_000_000  # $1B market cap


def year(end, ebit=100, interest=10, debt=200, cash=50):
    return {"fiscal_year_end": end, "operating_income": ebit, "interest_expense": interest,
            "total_debt": debt, "cash": cash}


def estimate(history, market_cap=LARGE, ratings=None, is_etf=False):
    return estimate_cost_of_debt("XYZ", history, market_cap, TAX, RISK_FREE, CONFIG,
                                 ratings=ratings, is_etf=is_etf)


def test_synthetic_rating_large_company():
    # coverage = 100 / 10 = 10 -> AAA (8.5 and up) -> 0.40% spread
    result = estimate([year("2023-12-31"), year("2024-12-31")])
    assert result["method_used"] == "synthetic"
    assert result["coverage_ratio"] == 10
    assert result["rating"] == "Aaa/AAA"
    assert result["pre_tax_kd"] == pytest.approx(0.054)           # 5% + 0.40%
    assert result["after_tax_kd"] == pytest.approx(0.054 * 0.75)  # 4.05%


def test_small_company_uses_stricter_table():
    # Same coverage of 10, but small firms need 12.5 for AAA, so it's AA (9.5 to 12.5)
    result = estimate([year("2024-12-31")], market_cap=SMALL)
    assert result["spread_table"] == "small_cap"
    assert result["rating"] == "Aa2/AA"
    assert result["spread"] == 0.0055


def test_coverage_boundaries():
    table = CONFIG["large_cap_table"]
    assert rating_from_coverage(8.5, table)["rating"] == "Aaa/AAA"
    assert rating_from_coverage(8.49, table)["rating"] == "Aa2/AA"
    assert rating_from_coverage(-5, table)["rating"] == "D2/D"


def test_no_debt():
    result = estimate([year("2024-12-31", debt=0)])
    assert result["method_used"] == "no_debt"
    assert result["spread"] == CONFIG["moderate_spread"]
    assert any(flag.startswith("no_debt") for flag in result["flags"])


def test_actual_rating_beats_synthetic():
    result = estimate([year("2024-12-31")], ratings={"XYZ": "BBB"})
    assert result["method_used"] == "actual_rating"
    assert result["rating"] == "Baa2/BBB"
    assert result["spread"] == 0.0111


def test_rating_not_in_table_drops_plus_or_minus():
    # The table has no AA+ or BBB-, so they're priced as AA and BBB, with a flag
    result = estimate([year("2024-12-31")], ratings={"XYZ": "AA+"})
    assert result["rating"] == "Aa2/AA"
    assert any(flag.startswith("rating_rounded: AA+ entered") for flag in result["flags"])
    assert estimate([year("2024-12-31")], ratings={"XYZ": "bbb-"})["rating"] == "Baa2/BBB"


def test_rating_in_table_is_used_exactly():
    # A- is in the table, so it must not be rounded to A
    result = estimate([year("2024-12-31")], ratings={"XYZ": "A-"})
    assert result["rating"] == "A3/A-"
    assert not any(flag.startswith("rating_rounded") for flag in result["flags"])


def test_unknown_rating_gives_clear_error():
    with pytest.raises(CostOfDebtError, match="isn't in the spread table"):
        estimate([year("2024-12-31")], ratings={"XYZ": "ZZZ"})


def test_loss_making_but_cash_rich():
    result = estimate([year("2024-12-31", ebit=-10, cash=500, debt=100)])
    assert result["method_used"] == "cash_rich_fallback"
    assert result["spread"] == 0.03


def test_loss_making_with_more_debt_than_cash_is_flagged_and_capped():
    # coverage = -10 / 5 = -2 -> D rating, 19% spread -> capped at 10%
    result = estimate([year("2024-12-31", ebit=-10, interest=5, cash=10, debt=100)])
    assert result["method_used"] == "distressed_fallback"
    assert result["rating"] == "D2/D"
    assert result["spread"] == 0.10
    assert result["pre_tax_kd"] == pytest.approx(0.15)
    assert any(flag.startswith("review") for flag in result["flags"])
    assert any(flag.startswith("capped") for flag in result["flags"])


def test_uses_older_interest_when_latest_year_missing():
    # Like Apple, which stopped reporting interest expense after FY2023
    result = estimate([year("2023-12-31", interest=10), year("2024-12-31", interest=None)])
    assert result["method_used"] == "synthetic"
    assert result["interest_year"] == "2023-12-31"
    assert any(flag.startswith("interest_from_older_year") for flag in result["flags"])


def test_interest_more_than_two_years_old_is_not_used():
    # Interest last reported in 2021; latest year is 2024, which is 3 years later
    history = [year("2021-12-31", interest=10, cash=10)] + [
        year(f"{y}-12-31", interest=None, cash=10) for y in (2022, 2023, 2024)
    ]
    result = estimate(history)
    assert result["method_used"] == "interest_missing_fallback"
    assert result["interest_year"] is None
    assert any(flag.startswith("interest_too_old") for flag in result["flags"])


def test_interest_exactly_two_years_old_is_used():
    history = [year("2022-12-31", interest=10)] + [
        year(f"{y}-12-31", interest=None) for y in (2023, 2024)
    ]
    assert estimate(history)["method_used"] == "synthetic"


def test_profitable_but_interest_never_reported():
    result = estimate([year("2024-12-31", interest=None, cash=10)])
    assert result["method_used"] == "interest_missing_fallback"
    assert result["spread"] == 0.03


def test_sanity_check_flags_big_gap():
    # Pays 1 on average debt of 100 = 1%, but our rate is 5.4%: 4.4 points apart
    history = [year("2023-12-31", interest=1, debt=100), year("2024-12-31", interest=1, debt=100)]
    result = estimate(history)
    assert result["sanity_check_rate"] == pytest.approx(0.01)
    assert any(flag.startswith("sanity_check_gap") for flag in result["flags"])


def test_sanity_check_quiet_when_close():
    # Pays 10 on average debt of 200 = 5%, our rate is 5.4%: close enough
    result = estimate([year("2023-12-31"), year("2024-12-31")])
    assert result["sanity_check_rate"] == pytest.approx(0.05)
    assert not any(flag.startswith("sanity_check_gap") for flag in result["flags"])


def test_etf_is_skipped():
    result = estimate([year("2024-12-31")], is_etf=True)
    assert result["method_used"] == "etf_skipped"
    assert result["pre_tax_kd"] is None
