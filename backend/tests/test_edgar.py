import os

import pytest

import edgar


def fact(val, end, start=None, form="10-K", fp="FY", filed="2024-11-01", accn="0000000000-24-000001"):
    """Build one fact the way EDGAR's companyfacts JSON shows it."""
    record = {"val": val, "end": end, "form": form, "fp": fp, "filed": filed, "accn": accn}
    if start:
        record["start"] = start
    return record


def make_facts(tags, unit="USD"):
    """Wrap {tag: [facts]} in the companyfacts structure."""
    return {"facts": {"us-gaap": {tag: {"units": {unit: rows}} for tag, rows in tags.items()}}}


# --- Offline tests: small hand-made data, no internet needed ---------------


def test_quarterly_and_10q_values_are_ignored():
    facts = make_facts({
        "Revenues": [
            fact(1000, "2024-12-31", start="2024-01-01"),  # full year in a 10-K: keep
            fact(250, "2024-12-31", start="2024-10-01"),  # one quarter: skip
            fact(900, "2024-06-30", start="2023-07-01", form="10-Q", fp="Q2"),  # 10-Q: skip
        ]
    })
    values = edgar.annual_values_for_tag(facts, "Revenues", is_flow=True)
    assert list(values) == ["2024-12-31"]
    assert values["2024-12-31"]["value"] == 1000


def test_repeated_year_keeps_most_recent_filing():
    facts = make_facts({
        "Revenues": [
            fact(1000, "2023-12-31", start="2023-01-01", filed="2024-02-01"),
            fact(1050, "2023-12-31", start="2023-01-01", filed="2025-02-01"),  # restated a year later
        ]
    })
    record = edgar.annual_values_for_tag(facts, "Revenues", is_flow=True)["2023-12-31"]
    assert record["value"] == 1050
    assert record["filed"] == "2025-02-01"


def test_falls_back_to_next_tag_when_company_switched_tags():
    facts = make_facts({
        "SalesRevenueNet": [fact(800, "2017-12-31", start="2017-01-01")],
        "RevenueFromContractWithCustomerExcludingAssessedTax": [fact(900, "2018-12-31", start="2018-01-01")],
    })
    years = edgar.extract_financials(facts)
    revenue = [y["items"]["revenue"] for y in years]
    assert [r["value"] for r in revenue] == [800, 900]
    assert [r["tag"] for r in revenue] == [
        "SalesRevenueNet",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
    ]


def test_missing_item_is_none_not_guessed():
    facts = make_facts({"Revenues": [fact(1000, "2024-12-31", start="2024-01-01")]})
    items = edgar.extract_financials(facts)[0]["items"]
    assert items["operating_income"] is None
    assert items["cash"] is None
    assert items["total_debt"] is None


def test_keeps_only_last_five_years():
    facts = make_facts({
        "Revenues": [fact(100 + y, f"{y}-12-31", start=f"{y}-01-01") for y in range(2015, 2025)]
    })
    years = edgar.extract_financials(facts)
    assert [y["fiscal_year_end"] for y in years] == [f"{y}-12-31" for y in range(2020, 2025)]


def test_total_debt_adds_its_parts():
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "LongTermDebtNoncurrent": [fact(500, "2024-12-31")],
        "LongTermDebtCurrent": [fact(50, "2024-12-31")],
        "CommercialPaper": [fact(20, "2024-12-31")],
    })
    debt = edgar.extract_financials(facts)[0]["items"]["total_debt"]
    assert debt["value"] == 570
    assert len(debt["components"]) == 3


def test_total_debt_does_not_double_count_current_part():
    # LongTermDebt already includes the current part, so LongTermDebtCurrent must not be added.
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "LongTermDebt": [fact(550, "2024-12-31")],
        "LongTermDebtCurrent": [fact(50, "2024-12-31")],
    })
    debt = edgar.extract_financials(facts)[0]["items"]["total_debt"]
    assert debt["value"] == 550


def test_total_debt_adds_both_short_term_parts():
    # Coca-Cola reports commercial paper and other short-term borrowings separately.
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "LongTermDebtNoncurrent": [fact(500, "2024-12-31")],
        "CommercialPaper": [fact(20, "2024-12-31")],
        "OtherShortTermBorrowings": [fact(5, "2024-12-31")],
    })
    assert edgar.extract_financials(facts)[0]["items"]["total_debt"]["value"] == 525


def test_total_debt_from_total_including_leases_and_current_part():
    # GM reports one total that already includes the current part and finance leases.
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities": [fact(1300, "2024-12-31")],
        "LongTermDebtCurrent": [fact(50, "2024-12-31")],
    })
    debt = edgar.extract_financials(facts)[0]["items"]["total_debt"]
    assert debt["value"] == 1300  # the current part is not added again
    assert "Includes finance leases" in debt["note"]


def test_da_falls_back_to_depreciation_plus_amortization():
    # Microsoft reports no D&A total, only the two parts.
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "Depreciation": [fact(80, "2024-12-31", start="2024-01-01")],
        "AmortizationOfIntangibleAssets": [fact(15, "2024-12-31", start="2024-01-01")],
    })
    da = edgar.extract_financials(facts)[0]["items"]["depreciation_amortization"]
    assert da["value"] == 95
    assert da["tag"] == "Depreciation + AmortizationOfIntangibleAssets"


def test_operating_income_from_gross_profit_minus_sga():
    # Nike reports no operating income line: 22,887 gross profit - 16,576 SG&A = 6,311
    facts = make_facts({
        "Revenues": [fact(51362, "2024-05-31", start="2023-06-01")],
        "GrossProfit": [fact(22887, "2024-05-31", start="2023-06-01")],
        "SellingGeneralAndAdministrativeExpense": [fact(16576, "2024-05-31", start="2023-06-01")],
    })
    op = edgar.extract_financials(facts)[0]["items"]["operating_income"]
    assert op["value"] == 6311
    assert op["tag"] == "GrossProfit − SellingGeneralAndAdministrativeExpense"


def test_operating_income_fallback_also_subtracts_rnd():
    # A company reporting SG&A and R&D separately: 500 - 200 - 100 = 200
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "GrossProfit": [fact(500, "2024-12-31", start="2024-01-01")],
        "SellingGeneralAndAdministrativeExpense": [fact(200, "2024-12-31", start="2024-01-01")],
        "ResearchAndDevelopmentExpense": [fact(100, "2024-12-31", start="2024-01-01")],
    })
    assert edgar.extract_financials(facts)[0]["items"]["operating_income"]["value"] == 200


def test_operating_income_fallback_prefers_expense_total():
    # OperatingExpenses already includes SG&A and R&D, so only it is subtracted: 500 - 320 = 180
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "GrossProfit": [fact(500, "2024-12-31", start="2024-01-01")],
        "OperatingExpenses": [fact(320, "2024-12-31", start="2024-01-01")],
        "SellingGeneralAndAdministrativeExpense": [fact(200, "2024-12-31", start="2024-01-01")],
    })
    assert edgar.extract_financials(facts)[0]["items"]["operating_income"]["value"] == 180


def test_reported_operating_income_wins_over_fallback():
    facts = make_facts({
        "Revenues": [fact(1000, "2024-12-31", start="2024-01-01")],
        "OperatingIncomeLoss": [fact(150, "2024-12-31", start="2024-01-01")],
        "GrossProfit": [fact(500, "2024-12-31", start="2024-01-01")],
        "SellingGeneralAndAdministrativeExpense": [fact(200, "2024-12-31", start="2024-01-01")],
    })
    op = edgar.extract_financials(facts)[0]["items"]["operating_income"]
    assert op["value"] == 150
    assert op["tag"] == "OperatingIncomeLoss"


def test_sga_falls_back_to_selling_plus_general_and_administrative():
    # Microsoft reports no SG&A total: 26,710 sales and marketing + 7,956 G&A = 34,666
    facts = make_facts({
        "Revenues": [fact(1000, "2026-06-30", start="2025-07-01")],
        "SellingAndMarketingExpense": [fact(26710, "2026-06-30", start="2025-07-01")],
        "GeneralAndAdministrativeExpense": [fact(7956, "2026-06-30", start="2025-07-01")],
    })
    sga = edgar.extract_financials(facts)[0]["items"]["sga"]
    assert sga["value"] == 34666
    assert sga["tag"] == "SellingAndMarketingExpense + GeneralAndAdministrativeExpense"


def test_sga_with_only_one_part_stays_missing():
    # Adding up only half of SG&A would understate it, so it's left blank instead.
    facts = make_facts({
        "Revenues": [fact(1000, "2026-06-30", start="2025-07-01")],
        "GeneralAndAdministrativeExpense": [fact(7956, "2026-06-30", start="2025-07-01")],
    })
    assert edgar.extract_financials(facts)[0]["items"]["sga"] is None


def test_total_liabilities_from_balance_sheet_equation():
    # Coca-Cola reports no total liabilities line: 104,816 - total equity 34,275 = 70,541.
    # Total equity includes minority owners (34,275), not just Coca-Cola's shareholders (32,169).
    facts = make_facts({
        "Revenues": [fact(1000, "2025-12-31", start="2025-01-01")],
        "LiabilitiesAndStockholdersEquity": [fact(104816, "2025-12-31")],
        "StockholdersEquity": [fact(32169, "2025-12-31")],
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": [fact(34275, "2025-12-31")],
    })
    items = edgar.extract_financials(facts)[0]["items"]
    assert items["total_liabilities"]["value"] == 70541
    assert "minus total equity" in items["total_liabilities"]["note"]
    assert items["equity"]["value"] == 32169  # the equity line itself is the shareholders' part


def test_reported_total_liabilities_wins():
    facts = make_facts({
        "Revenues": [fact(1000, "2025-12-31", start="2025-01-01")],
        "Liabilities": [fact(600, "2025-12-31")],
        "LiabilitiesAndStockholdersEquity": [fact(1000, "2025-12-31")],
        "StockholdersEquity": [fact(350, "2025-12-31")],
    })
    liabilities = edgar.extract_financials(facts)[0]["items"]["total_liabilities"]
    assert liabilities["value"] == 600
    assert liabilities["tag"] == "Liabilities"


def test_inventory_falls_back_to_finished_goods():
    # Nike's inventory is all finished goods, so it only reports this tag.
    facts = make_facts({
        "Revenues": [fact(1000, "2026-05-31", start="2025-06-01")],
        "InventoryFinishedGoodsNetOfReserves": [fact(7501, "2026-05-31")],
    })
    assert edgar.extract_financials(facts)[0]["items"]["inventory"]["value"] == 7501


COMPANY_LIST = {str(i): c for i, c in enumerate([
    {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    {"cik_str": 1, "ticker": "APLE", "title": "Apple Hospitality REIT, Inc."},
    {"cik_str": 2, "ticker": "AA", "title": "Alcoa Corp"},
    {"cik_str": 21344, "ticker": "KO", "title": "COCA COLA CO"},
    {"cik_str": 3, "ticker": "KOF", "title": "COCA COLA FEMSA SAB DE CV"},
    {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"},
    {"cik_str": 4, "ticker": "PINE", "title": "Alpine Income Property Trust, Inc."},
])}


@pytest.fixture
def company_list(monkeypatch):
    monkeypatch.setattr(edgar, "fetch_json", lambda url, name: COMPANY_LIST)


def test_search_exact_ticker_comes_first(company_list):
    assert edgar.search_companies("aapl")[0] == {"ticker": "AAPL", "name": "Apple Inc.", "cik": "0000320193"}


def test_search_ticker_prefix_before_names(company_list):
    # "A" starts the tickers AA, AAPL, APLE (shortest first); "Alcoa" and "Apple" names come after
    assert [r["ticker"] for r in edgar.search_companies("a")][:3] == ["AA", "AAPL", "APLE"]


def test_search_by_company_name(company_list):
    assert [r["ticker"] for r in edgar.search_companies("coca")] == ["KO", "KOF"]


def test_search_name_word_start_beats_middle_of_word(company_list):
    # "Apple" starts a word in both Apple names; "alPINE" only contains "pine" mid-word
    results = [r["ticker"] for r in edgar.search_companies("apple")]
    assert results == ["AAPL", "APLE"]
    assert [r["ticker"] for r in edgar.search_companies("pine")] == ["PINE"]  # ticker match


def test_search_accepts_dot_tickers(company_list):
    assert edgar.search_companies("BRK.B")[0]["ticker"] == "BRK-B"


def test_search_empty_and_no_match(company_list):
    assert edgar.search_companies("  ") == []
    assert edgar.search_companies("zzzzzz") == []


def test_search_limit(company_list):
    assert len(edgar.search_companies("a", limit=2)) == 2


# --- Live tests: real EDGAR data (skipped if .env has no SEC_USER_AGENT) ---

needs_sec = pytest.mark.skipif(
    not os.getenv("SEC_USER_AGENT"), reason="SEC_USER_AGENT not set in .env"
)


@needs_sec
@pytest.mark.parametrize("ticker", ["AAPL", "MSFT", "KO", "SHAK"])
def test_real_company_has_five_years_with_sources(ticker):
    data = edgar.get_financials(ticker)
    assert len(data["years"]) == 5
    assert data["sic"]
    for year in data["years"]:
        items = year["items"]
        assert items["revenue"]["value"] > 0
        assert items["diluted_shares"]["value"] > 0
        for record in items.values():
            if record is not None:
                assert record["tag"]


@needs_sec
@pytest.mark.parametrize("ticker", ["AAPL", "MSFT", "KO", "SHAK", "NKE"])
def test_real_company_has_balance_sheet_totals(ticker):
    # Every company has these, even where we calculate total liabilities ourselves.
    for year in edgar.get_financials(ticker)["years"][-2:]:
        items = year["items"]
        for item in ["current_assets", "total_assets", "current_liabilities", "total_liabilities", "equity"]:
            assert items[item] is not None, f"{ticker} {year['fiscal_year_end']} is missing {item}"
        # The balance sheet must balance: assets = liabilities + equity (+ minority owners' share).
        gap = items["total_assets"]["value"] - items["total_liabilities"]["value"] - items["equity"]["value"]
        assert 0 <= gap < 0.05 * items["total_assets"]["value"]


@needs_sec
def test_apple_fy2024_revenue_matches_10k():
    years = edgar.get_financials("AAPL")["years"]
    fy2024 = next(y for y in years if y["fiscal_year_end"] == "2024-09-28")
    assert fy2024["items"]["revenue"]["value"] == 391_035_000_000


def test_unknown_ticker_gives_clear_error(monkeypatch):
    monkeypatch.setattr(edgar, "fetch_json", lambda url, name: {"0": {"cik_str": 1, "ticker": "AAPL"}})
    with pytest.raises(edgar.EdgarError, match="not found"):
        edgar.get_cik("NOTREAL")


# --- Filing events (earnings releases, 10-Qs, 10-Ks) ----------------------


def filing(form, filed, report="", items="", accn="0000000000-26-000001", doc="doc.htm"):
    return {"form": form, "filingDate": filed, "reportDate": report, "items": items,
            "accessionNumber": accn, "primaryDocument": doc}


def test_filing_rows_turns_columns_into_one_dict_per_filing():
    columns = {"form": ["8-K", "10-Q"], "filingDate": ["2026-07-28", "2026-07-29"]}
    assert edgar._filing_rows(columns) == [
        {"form": "8-K", "filingDate": "2026-07-28"},
        {"form": "10-Q", "filingDate": "2026-07-29"},
    ]


def test_only_item_202_8ks_count_as_earnings():
    rows = [
        filing("8-K", "2026-07-28", "2026-07-28", items="2.02,9.01"),
        filing("8-K", "2026-06-25", "2026-06-18", items="5.02,9.01"),  # an executive change: not earnings
        filing("8-K", "2026-05-01", "2026-05-01", items="7.01,12.02"),  # "12.02" must not match "2.02"
        filing("S-8", "2026-05-02"),
    ]
    events = edgar.filing_events(rows, "0000021344")
    assert [(e["type"], e["date"]) for e in events] == [("earnings", "2026-07-28")]


def test_earnings_is_paired_with_the_report_for_its_quarter():
    rows = [
        filing("8-K", "2026-07-28", "2026-07-28", items="2.02,9.01", accn="0000021344-26-000002"),
        filing("10-Q", "2026-07-29", "2026-07-03", doc="ko-20260703.htm", accn="0000021344-26-000003"),
        filing("10-Q", "2026-04-30", "2026-04-03"),  # the quarter before: not this release's report
    ]
    events = edgar.filing_events(rows, "0000021344")
    earnings = next(e for e in events if e["type"] == "earnings")
    assert earnings["period_end"] == "2026-07-03"
    assert earnings["period_form"] == "10-Q"
    assert earnings["url"] == "https://www.sec.gov/Archives/edgar/data/21344/000002134426000002/"
    report = next(e for e in events if e["date"] == "2026-07-29")
    assert report["type"] == "quarterly_report"
    assert report["url"] == "https://www.sec.gov/Archives/edgar/data/21344/000002134426000003/ko-20260703.htm"


def test_earnings_period_is_none_until_the_report_is_filed():
    rows = [filing("8-K", "2026-10-27", "2026-10-27", items="2.02")]
    assert edgar.filing_events(rows, "0000021344")[0]["period_end"] is None


def test_events_are_sorted_oldest_first():
    rows = [filing("10-K", "2026-02-20", "2025-12-31"), filing("10-Q", "2025-10-23", "2025-09-26")]
    assert [e["date"] for e in edgar.filing_events(rows, "1")] == ["2025-10-23", "2026-02-20"]


@needs_sec
def test_live_coca_cola_earnings_dates():
    # Coca-Cola's four most recent results announcements.
    cik = edgar.get_cik("KO")
    events = edgar.filing_events(edgar.get_filings(cik, "2021-10-01"), cik)
    earnings = {e["date"]: e for e in events if e["type"] == "earnings"}
    for day in ("2026-02-10", "2026-04-28", "2026-07-28", "2026-10-27"):
        assert day in earnings
    assert earnings["2026-02-10"]["period_end"] == "2025-12-31"
    assert earnings["2026-02-10"]["period_form"] == "10-K"
    # About 4 a year over 5 years.
    assert 18 <= len(earnings) <= 22
