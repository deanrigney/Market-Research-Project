import copy

import pytest

import dcf

CONFIG = dcf.load_config()


# --- Small building blocks, each with a calculator-checkable example -------


def test_present_value_hand_example():
    # $100 a year at 10%: 100 / 1.1, 100 / 1.1^2, ...
    values = [round(dcf.present_value(100, 0.10, year), 2) for year in range(1, 6)]
    assert values == [90.91, 82.64, 75.13, 68.30, 62.09]


def test_terminal_value_hand_example():
    # $100 growing 2% forever at 10%: 100 x 1.02 / (0.10 - 0.02) = 1,275
    assert dcf.terminal_value(100, 0.10, 0.02) == pytest.approx(1275)


def test_terminal_value_needs_rate_above_growth():
    with pytest.raises(dcf.DCFError, match="must be higher"):
        dcf.terminal_value(100, 0.02, 0.03)


def test_revenue_growth_path_fades_in_equal_steps():
    path = dcf.revenue_growth_path(0.10, 0.03, 5)
    assert path == pytest.approx([0.10, 0.0825, 0.065, 0.0475, 0.03])


def test_cost_of_equity_capm():
    # 5% + 1.2 x 5% = 11%
    assert dcf.cost_of_equity(0.05, 1.2, 0.05) == pytest.approx(0.11)


def test_wacc_hand_example():
    # $80 equity at 10%, $20 debt at 4% after tax: 0.8 x 10% + 0.2 x 4% = 8.8%
    assert dcf.wacc(0.10, 0.04, 80, 20) == pytest.approx(0.088)


def test_revenue_cagr_hand_example():
    # 100 -> 110 -> 121 is 10% a year
    history = [{"revenue": 100}, {"revenue": 110}, {"revenue": 121}]
    assert dcf.revenue_cagr(history)[0] == pytest.approx(0.10)


def test_forecast_one_year():
    # Revenue 1,000 x 1.1 = 1,100; op income 20% = 220; tax 25% = 55;
    # D&A 5% = 55; capex 6% = 66 -> FCF = 220 - 55 + 55 - 66 = 154
    row = dcf.forecast(1000, [0.10], 0.20, 0.25, 0.05, 0.06)[0]
    assert row["revenue"] == pytest.approx(1100)
    assert row["free_cash_flow"] == pytest.approx(154)


def test_forecast_subtracts_increase_in_working_capital():
    # Same year as above, with working capital at 10% of revenue: revenue rises by 100,
    # so 10 more cash is tied up -> FCF = 154 - 10 = 144
    row = dcf.forecast(1000, [0.10], 0.20, 0.25, 0.05, 0.06, wc_pct=0.10)[0]
    assert row["change_in_working_capital"] == pytest.approx(10)
    assert row["free_cash_flow"] == pytest.approx(144)


def test_negative_working_capital_releases_cash_as_the_company_grows():
    # Working capital at -10% of revenue (suppliers fund the business): growth adds cash -> 154 + 10 = 164
    row = dcf.forecast(1000, [0.10], 0.20, 0.25, 0.05, 0.06, wc_pct=-0.10)[0]
    assert row["free_cash_flow"] == pytest.approx(164)


def test_working_capital_hand_example():
    # (500 - 100 cash - 50 investments) - (300 - 40 short-term debt) = 350 - 260 = 90
    year = {"current_assets": 500, "cash": 100, "short_term_investments": 50,
            "current_liabilities": 300, "short_term_debt": 40}
    assert dcf.working_capital(year) == 90


def test_working_capital_missing_for_a_bank():
    assert dcf.working_capital({"current_assets": None, "current_liabilities": None, "cash": 100}) is None


# --- Defaults from history -------------------------------------------------


def history_year(end, revenue=1000, op=200, tax=40, pretax=200, da=50, capex=50,
                 cash=100, debt=0, shares=10, interest=None):
    return {"fiscal_year_end": end, "revenue": revenue, "operating_income": op,
            "income_tax": tax, "pretax_income": pretax, "depreciation_amortization": da,
            "capex": capex, "cash": cash, "total_debt": debt, "diluted_shares": shares,
            "interest_expense": interest, "net_income": pretax - tax, "operating_cash_flow": None}


def test_defaults_use_last_three_years():
    history = [
        history_year("2020-12-31", op=0),  # older than 3 years: ignored for margin
        history_year("2021-12-31", op=0),
        history_year("2022-12-31", op=100),  # 10%
        history_year("2023-12-31", op=200),  # 20%
        history_year("2024-12-31", op=300),  # 30%
    ]
    defaults = dcf.historical_defaults(history, CONFIG)
    assert defaults["operating_margin"]["value"] == pytest.approx(0.20)
    assert defaults["tax_rate"]["value"] == pytest.approx(0.20)  # 120 tax / 600 pre-tax
    assert "3-year" in defaults["operating_margin"]["source"]


def test_growth_is_capped():
    history = [history_year("2023-12-31", revenue=100), history_year("2024-12-31", revenue=200)]
    growth = dcf.historical_defaults(history, CONFIG)["revenue_growth"]
    assert growth["value"] == 0.25  # 100% growth capped at 25%
    assert "capped" in growth["source"]


def test_tax_rate_falls_back_when_company_lost_money():
    history = [history_year(f"{y}-12-31", tax=-5, pretax=-50) for y in (2022, 2023, 2024)]
    tax = dcf.historical_defaults(history, CONFIG)["tax_rate"]
    assert tax["value"] == 0.21
    assert "statutory" in tax["source"]


# --- The full model, checked by hand ---------------------------------------


def flat_company():
    """Revenue 1,000 that never grows, 20% margin, 20% tax, D&A = capex.

    FCF every year = 1,000 x 20% x (1 - 20%) + 50 - 50 = 160.
    """
    history = [history_year(f"{y}-12-31") for y in (2022, 2023, 2024)]
    return {"ticker": "FLAT", "price": 100, "beta": 1.0, "is_etf": False, "history": history}


def test_full_dcf_hand_example():
    config = copy.deepcopy(CONFIG)
    config["forecast"]["growth_end"] = 0.0  # no growth at all, to keep the math simple
    result = dcf.run_dcf(
        flat_company(),
        overrides={"revenue_growth": 0.0, "discount_rate": 0.10, "long_term_growth": 0.0},
        config=config,
        ratings={},
    )
    rows = result["forecast"]
    assert [round(r["free_cash_flow"], 2) for r in rows] == [160] * 5
    # 160 / 1.1, 160 / 1.1^2, ...
    assert [round(r["present_value"], 2) for r in rows] == [145.45, 132.23, 120.21, 109.28, 99.35]

    valuation = result["valuation"]
    assert valuation["sum_pv_cash_flows"] == pytest.approx(606.53, abs=0.01)
    # Terminal value = 160 / 0.10 = 1,600, worth 1,600 / 1.1^5 = 993.47 today
    assert result["terminal"]["value"] == pytest.approx(1600)
    assert valuation["pv_terminal_value"] == pytest.approx(993.47, abs=0.01)
    # 160 forever at 10% is worth 1,600 in total, which is the check: 606.53 + 993.47
    assert valuation["enterprise_value"] == pytest.approx(1600)
    # + 100 cash - 0 debt = 1,700, over 10 shares = 170, vs price 100 = +70%
    assert valuation["equity_value"] == pytest.approx(1700)
    assert valuation["value_per_share"] == pytest.approx(170)
    assert valuation["upside"] == pytest.approx(0.70)
    assert result["assumptions"]["discount_rate"]["source"] == "Your input"


def test_full_dcf_hand_example_has_no_warnings():
    # 993.47 / 1,600 = 62% from the terminal value: under the 75% line, so no warnings at all
    config = copy.deepcopy(CONFIG)
    config["forecast"]["growth_end"] = 0.0
    result = dcf.run_dcf(flat_company(), overrides={"revenue_growth": 0.0, "discount_rate": 0.10,
                                                    "long_term_growth": 0.0}, config=config, ratings={})
    assert result["warnings"] == []


def test_warnings_for_negative_cash_flow_and_value():
    rows = [{"year": 1, "free_cash_flow": 10}, {"year": 2, "free_cash_flow": -5}]
    valuation = {"value_per_share": -3.0, "terminal_share_of_value": 0.5}
    warnings = dcf.valuation_warnings(rows, valuation, 0.75)
    assert len(warnings) == 2
    assert "zero or negative" in warnings[0]
    assert "year(s) 2" in warnings[1]


def test_warning_when_terminal_value_dominates():
    rows = [{"year": 1, "free_cash_flow": 10}]
    valuation = {"value_per_share": 50.0, "terminal_share_of_value": 0.83}
    warnings = dcf.valuation_warnings(rows, valuation, 0.75)
    assert warnings == [warnings[0]]
    assert warnings[0].startswith("83% of this value")


def test_default_discount_rate_is_wacc():
    # No debt, so WACC = cost of equity = 4.99% + 1.0 x 5% = 9.99%
    result = dcf.run_dcf(flat_company(), config=CONFIG, ratings={})
    assert result["discount_rate"]["wacc"] == pytest.approx(CONFIG["market"]["risk_free_rate"] + 0.05)
    assert result["cost_of_debt"]["method_used"] == "no_debt"


def test_missing_beta_uses_fallback_rate():
    company = flat_company()
    company["beta"] = None
    result = dcf.run_dcf(company, config=CONFIG, ratings={})
    assert result["assumptions"]["discount_rate"]["value"] == 0.09
    assert "missing beta" in result["assumptions"]["discount_rate"]["source"]


def test_etf_is_refused():
    company = flat_company()
    company["is_etf"] = True
    with pytest.raises(dcf.DCFError, match="ETF"):
        dcf.run_dcf(company, config=CONFIG, ratings={})


def test_only_four_assumptions_are_editable():
    with pytest.raises(dcf.DCFError, match="can't be edited"):
        dcf.run_dcf(flat_company(), overrides={"tax_rate": 0.1}, config=CONFIG, ratings={})


def test_working_capital_default_is_three_year_average():
    history = [history_year(f"{y}-12-31") for y in (2021, 2022, 2023, 2024, 2025)]
    for year, (ca, cl) in zip(history[-3:], [(300, 200), (350, 200), (400, 200)]):
        year.update(current_assets=ca, current_liabilities=cl, cash=100)
    # Working capital 0, 50, 100 on revenue of 1,000 -> 0%, 5%, 10% -> average 5%
    wc = dcf.historical_defaults(history, CONFIG)["working_capital_pct_revenue"]
    assert wc["value"] == pytest.approx(0.05)
    assert wc["source"] == "3-year average non-cash working capital as % of revenue"


def test_missing_working_capital_is_left_out_and_said_so():
    history = [history_year(f"{y}-12-31") for y in (2023, 2024, 2025)]
    wc = dcf.historical_defaults(history, CONFIG)["working_capital_pct_revenue"]
    assert wc["value"] is None
    assert "left out" in wc["source"]


# --- Sensitivity table ------------------------------------------------------


def test_sensitivity_hand_example():
    # The flat company: 160 a year forever, 100 cash, no debt, 10 shares.
    config = copy.deepcopy(CONFIG)
    config["forecast"]["growth_end"] = 0.0
    result = dcf.run_dcf(flat_company(), overrides={"revenue_growth": 0.0, "discount_rate": 0.10,
                                                    "long_term_growth": 0.0}, config=config, ratings={})
    table = result["sensitivity"]
    assert table["discount_rates"] == pytest.approx([0.09, 0.095, 0.10, 0.105, 0.11])
    assert table["long_term_growths"] == pytest.approx([-0.01, -0.005, 0.0, 0.005, 0.01])
    values = table["values"]
    # The middle cell is the model's own answer.
    assert values[2][2] == pytest.approx(result["valuation"]["value_per_share"])
    # With no growth, 160 forever at 9% is worth 160 / 0.09 = 1,777.78; + 100 cash, / 10 shares = 187.78.
    assert values[0][2] == pytest.approx(187.78, abs=0.01)
    # 10% and 1% growth: terminal value 160 x 1.01 / 0.09 = 1,795.56, worth 1,114.91 today;
    # + 606.53 for years 1-5 + 100 cash = 1,821.44, / 10 = 182.14.
    assert values[2][4] == pytest.approx(182.14, abs=0.01)


def test_sensitivity_higher_rate_means_lower_value_and_higher_growth_higher_value():
    config = copy.deepcopy(CONFIG)
    config["forecast"]["growth_end"] = 0.0
    values = dcf.run_dcf(flat_company(), overrides={"revenue_growth": 0.0, "discount_rate": 0.10},
                         config=config, ratings={})["sensitivity"]["values"]
    for row in values:
        assert row == sorted(row)  # left to right: more growth, more value
    for column in zip(*values):
        assert list(column) == sorted(column, reverse=True)  # top to bottom: higher rate, less value


def test_sensitivity_cell_is_none_when_rate_is_not_above_growth():
    rows = [{"year": 1, "free_cash_flow": 100}]
    assert dcf.value_per_share(rows, 0.03, 0.03, debt=0, cash=0, shares=1) is None
    table = dcf.sensitivity_table(rows, rate=0.04, long_term_growth=0.03, debt=0, cash=0, shares=1)
    assert table["values"][0][-1] is None  # 3% rate vs. 4% growth
    assert table["values"][2][2] is not None
