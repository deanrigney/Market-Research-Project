"""Pull annual financial statement numbers from SEC EDGAR.

Every number keeps a record of where it came from (XBRL tag + filing),
so it can be traced back to the company's 10-K.

Try it from the backend folder:  python edgar.py AAPL
"""

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).parent
load_dotenv(BACKEND_DIR.parent / ".env")

CACHE_DIR = BACKEND_DIR / "cache"
CACHE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60  # re-download after a week, to pick up new filings
SECONDS_BETWEEN_REQUESTS = 0.2  # at most 5 requests per second; the SEC limit is 10

YEARS_TO_KEEP = 5
ANNUAL_FORMS = ("10-K", "10-K/A")

# Companies use different tags for the same line item, so each item has a list
# of tags to try, in order of preference.
#
# "Flow" items cover a period (e.g. revenue for the year Oct 2023 – Sep 2024).
FLOW_TAGS = {
    "revenue": [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
    ],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],
    "income_tax": ["IncomeTaxExpenseBenefit"],
    "pretax_income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    ],
    "depreciation_amortization": [
        "DepreciationDepletionAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
        "DepreciationAndAmortization",
        "DepreciationAmortizationAndOther",
    ],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "operating_cash_flow": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "diluted_shares": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
    # Gross interest expense only; "interest expense, net" tags are left out on purpose
    # because interest income would hide part of the true cost.
    "interest_expense": [
        "InterestExpense",
        "InterestExpenseNonoperating",
        "InterestExpenseDebt",
        "InterestAndDebtExpense",
    ],
    # Diluted earnings per share, as printed on the income statement (dollars per share).
    "eps_diluted": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
    # Income statement lines for the Financials tab (not used by the DCF).
    "cost_of_revenue": [
        "CostOfRevenue",
        "CostOfGoodsAndServicesSold",
        "CostOfGoodsSold",
        "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",
    ],
    "gross_profit": ["GrossProfit"],
    "research_development": [
        "ResearchAndDevelopmentExpense",
        "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
    ],
    # Cash flow statement: cash paid to shareholders.
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "dividends_paid": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
}

# "Instant" items are a snapshot on one date (the balance sheet).
INSTANT_TAGS = {
    "cash": [
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        "Cash",
    ],
    # Balance sheet lines for the Financials tab (and working capital later).
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    # Nike's inventory is all finished goods, so it only reports the second tag.
    "inventory": ["InventoryNet", "InventoryFinishedGoodsNetOfReserves"],
    "current_assets": ["AssetsCurrent"],
    "total_assets": ["Assets"],
    # Some companies (Coca-Cola) report payables together with accrued expenses in one line.
    "payables": ["AccountsPayableCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    # Equity belonging to the company's own shareholders (not minority owners of subsidiaries).
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
}

# Total debt has no single standard tag, so we add up its parts.
LONG_TERM_DEBT_TAGS = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"]
CURRENT_DEBT_TAGS = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"]
# One total that already includes the current part. GM reports only the second one.
LONG_TERM_DEBT_TOTAL_TAGS = ["LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"]
SHORT_TERM_DEBT_TOTAL_TAGS = ["ShortTermBorrowings"]  # already includes commercial paper
SHORT_TERM_DEBT_PART_TAGS = [["CommercialPaper"], ["OtherShortTermBorrowings"]]

# Short-term investments are two groups added together: investments (Microsoft, Coca-Cola, Nike)
# and marketable securities (Apple, Coca-Cola). Each group takes the first tag the company uses.
SHORT_TERM_INVESTMENT_PART_TAGS = [
    [
        "ShortTermInvestments",
        "OtherShortTermInvestments",
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
        "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent",
    ],
    # "MarketableSecurities" without "Current" is Coca-Cola's tag for a current-asset line.
    ["MarketableSecuritiesCurrent", "MarketableSecurities"],
]

# If a company reports no single D&A total (Microsoft, for example), add these two up.
DA_PART_TAGS = [["Depreciation"], ["AmortizationOfIntangibleAssets"]]

# If a company reports no operating income line (Nike, for example), build it as
# gross profit - operating expenses. Use the operating-expenses total if there is one,
# otherwise SG&A, minus R&D too if it's reported separately.
GROSS_PROFIT_TAGS = FLOW_TAGS["gross_profit"]
OPERATING_EXPENSES_TOTAL_TAGS = ["OperatingExpenses"]
SGA_TAGS = ["SellingGeneralAndAdministrativeExpense"]
RND_TAGS = FLOW_TAGS["research_development"]

# If a company reports no SG&A total (Microsoft, for example), add selling + general and administrative.
SGA_PART_TAGS = [["SellingAndMarketingExpense", "SellingExpense"], ["GeneralAndAdministrativeExpense"]]

# If a company reports no total liabilities line (Coca-Cola, Nike), calculate it from the
# balance sheet equation: total liabilities = (total liabilities + equity) - total equity.
# Total equity here must include minority owners' share, or it would be counted as a liability.
LIABILITIES_TAGS = ["Liabilities"]
LIABILITIES_AND_EQUITY_TAGS = ["LiabilitiesAndStockholdersEquity"]
TOTAL_EQUITY_TAGS = ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity"]

SHARE_ITEMS = {"diluted_shares"}  # measured in shares, not dollars
PER_SHARE_ITEMS = {"eps_diluted"}  # measured in dollars per share


def _unit(item):
    """The XBRL unit an item is reported in."""
    if item in SHARE_ITEMS:
        return "shares"
    if item in PER_SHARE_ITEMS:
        return "USD/shares"
    return "USD"

# The order items are printed in, grouped by financial statement.
STATEMENTS = {
    "Income statement": [
        "revenue",
        "cost_of_revenue",
        "gross_profit",
        "sga",
        "research_development",
        "operating_income",
        "interest_expense",
        "pretax_income",
        "income_tax",
        "net_income",
        "eps_diluted",
        "diluted_shares",
    ],
    "Balance sheet": [
        "cash",
        "short_term_investments",
        "receivables",
        "inventory",
        "current_assets",
        "total_assets",
        "payables",
        "short_term_debt",
        "current_liabilities",
        "total_debt",
        "total_liabilities",
        "equity",
    ],
    "Cash flow statement": [
        "operating_cash_flow",
        "depreciation_amortization",
        "capex",
        "buybacks",
        "dividends_paid",
    ],
}
ITEM_ORDER = [item for items in STATEMENTS.values() for item in items]


class EdgarError(Exception):
    """A problem getting data from EDGAR, with a message safe to show the user."""


# ---------------------------------------------------------------------------
# Downloading (with a disk cache)
# ---------------------------------------------------------------------------

_last_request_time = 0.0


def fetch_json(url, cache_name, max_age=CACHE_MAX_AGE_SECONDS):
    """Download JSON from the SEC, or reuse a copy saved on disk if it's younger than max_age seconds."""
    global _last_request_time

    cache_file = CACHE_DIR / f"{cache_name}.json"
    if cache_file.exists() and time.time() - cache_file.stat().st_mtime < max_age:
        return json.loads(cache_file.read_text())

    user_agent = os.getenv("SEC_USER_AGENT", "").strip()
    if not user_agent:
        raise EdgarError(
            "SEC_USER_AGENT is not set. Copy .env.example to .env and add your name and email."
        )

    # Pause if the last request was too recent, to respect the SEC rate limit.
    wait = SECONDS_BETWEEN_REQUESTS - (time.time() - _last_request_time)
    if wait > 0:
        time.sleep(wait)

    try:
        response = httpx.get(url, headers={"User-Agent": user_agent}, timeout=30)
    except httpx.HTTPError as error:
        raise EdgarError(f"Could not reach EDGAR: {error}") from error
    finally:
        _last_request_time = time.time()

    if response.status_code == 404:
        raise EdgarError(f"EDGAR has no data at {url}")
    if response.status_code != 200:
        raise EdgarError(f"EDGAR returned HTTP {response.status_code} for {url}")

    data = response.json()
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps(data))
    return data


def get_cik(ticker):
    """Turn a ticker like 'AAPL' into the SEC's 10-digit company ID (CIK)."""
    # The SEC writes class shares with a dash (BRK-B), while many sites use a dot (BRK.B).
    wanted = ticker.strip().upper().replace(".", "-")
    companies = fetch_json("https://www.sec.gov/files/company_tickers.json", "company_tickers")
    for company in companies.values():
        if company["ticker"] == wanted:
            return str(company["cik_str"]).zfill(10)
    raise EdgarError(f"Ticker '{ticker}' was not found in the SEC's list of companies.")


def search_companies(query, limit=8):
    """Companies whose ticker or name matches what you typed, best matches first.

    Order: exact ticker, then tickers starting with the text (shorter first), then names
    with a word starting with the text, then names containing it anywhere. Ties go to the
    bigger company: the SEC lists companies roughly from largest to smallest, so a
    company's position in the list is a rough size ranking.
    Uses the SEC's ticker list, which is cached, so searching costs no API calls.
    """
    text = query.strip().upper()
    if not text:
        return []
    ticker_text = text.replace(".", "-")  # BRK.B -> BRK-B, the way the SEC writes it

    companies = fetch_json("https://www.sec.gov/files/company_tickers.json", "company_tickers")
    scored = []
    for size_rank, company in enumerate(companies.values()):
        ticker, name = company["ticker"], company["title"]
        upper_name = name.upper()
        if ticker == ticker_text:
            rank = (0, 0, size_rank)
        elif ticker.startswith(ticker_text):
            rank = (1, len(ticker), size_rank)
        elif any(word.startswith(text) for word in upper_name.replace(",", " ").replace("-", " ").split()):
            rank = (2, 0, size_rank)
        elif text in upper_name:
            rank = (3, 0, size_rank)
        else:
            continue
        scored.append((rank, {"ticker": ticker, "name": name, "cik": str(company["cik_str"]).zfill(10)}))

    scored.sort(key=lambda item: item[0])
    return [match for _, match in scored[:limit]]


def get_company_info(cik):
    """Company name and SIC industry code (used later to spot banks, insurers and REITs)."""
    data = fetch_json(f"https://data.sec.gov/submissions/CIK{cik}.json", f"submissions_{cik}")
    return {
        "name": data.get("name"),
        "sic": data.get("sic") or None,
        "sic_description": data.get("sicDescription") or None,
    }


def get_company_facts(cik):
    """Every XBRL-tagged number the company has filed with the SEC."""
    return fetch_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", f"companyfacts_{cik}")


# ---------------------------------------------------------------------------
# Filing dates: earnings releases and quarterly/annual reports (for the price chart)
# ---------------------------------------------------------------------------

ONE_DAY_SECONDS = 24 * 60 * 60
REPORT_TYPES = {"10-Q": "quarterly_report", "10-K": "annual_report"}


def _filing_rows(columns):
    """EDGAR lists filings as columns ({"form": [...], "filingDate": [...], ...}); turn them into one dict per filing."""
    return [dict(zip(columns, values)) for values in zip(*columns.values())]


def get_filings(cik, since):
    """Every filing the company made on or after `since` (an ISO date), newest first.

    The main file holds the latest ~1,000 filings. Companies that file a lot have older
    filings in extra files, which we download only if we need to go back further.
    Re-checked daily, so a new earnings release shows up the next day at the latest.
    """
    data = fetch_json(f"https://data.sec.gov/submissions/CIK{cik}.json", f"submissions_{cik}", max_age=ONE_DAY_SECONDS)
    rows = _filing_rows(data["filings"]["recent"])
    for extra in data["filings"].get("files", []):  # listed newest first
        if (rows and rows[-1]["filingDate"] <= since) or extra["filingTo"] < since:
            break
        name = extra["name"].removesuffix(".json")
        rows += _filing_rows(fetch_json(f"https://data.sec.gov/submissions/{extra['name']}", name))
    return [row for row in rows if row["filingDate"] >= since]


def _document_url(cik, row, index_page=False):
    folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{row['accessionNumber'].replace('-', '')}/"
    return folder if index_page else folder + row["primaryDocument"]


def filing_events(rows, cik):
    """Earnings releases, 10-Qs and 10-Ks as dated events, oldest first.

    - Earnings release: an 8-K that lists Item 2.02 ("Results of Operations and Financial
      Condition"), which is the item companies use to announce quarterly results. Its date is
      the 8-K's "date of report", the day the results came out.
    - 10-Q / 10-K: dated the day it was filed.
    An earnings release doesn't say which quarter it covers, so we pair it with the next 10-Q
    or 10-K filed within 60 days and take that report's period end. If that report isn't filed
    yet, period_end is None (we don't guess).
    """
    reports = sorted((r for r in rows if r["form"] in REPORT_TYPES), key=lambda r: r["filingDate"])
    events = []
    for row in rows:
        if row["form"] == "8-K" and "2.02" in row.get("items", "").split(","):
            day = row["reportDate"] or row["filingDate"]
            last_day = (date.fromisoformat(day) + timedelta(days=60)).isoformat()
            # The report for the quarter the release covers: filed on or after the release,
            # within 60 days, for a period that ended before the release.
            report = next((r for r in reports
                           if day <= r["filingDate"] <= last_day and r["reportDate"] < day), None)
            events.append({
                "date": day,
                "type": "earnings",
                "form": "8-K",
                "filed": row["filingDate"],
                "period_end": report["reportDate"] if report else None,
                "period_form": report["form"] if report else None,
                # The 8-K's folder: the press release is the attached exhibit (usually 99.1).
                "url": _document_url(cik, row, index_page=True),
            })
        elif row["form"] in REPORT_TYPES:
            events.append({
                "date": row["filingDate"],
                "type": REPORT_TYPES[row["form"]],
                "form": row["form"],
                "filed": row["filingDate"],
                "period_end": row["reportDate"] or None,
                "period_form": row["form"],
                "url": _document_url(cik, row),
            })
    return sorted(events, key=lambda e: (e["date"], e["type"]))


# ---------------------------------------------------------------------------
# Picking out clean annual numbers
# ---------------------------------------------------------------------------


def _days_between(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def _is_annual_fact(fact, is_flow):
    """True if this fact is a full-year number from a 10-K."""
    if fact.get("form") not in ANNUAL_FORMS or fact.get("fp") != "FY":
        return False
    if is_flow:
        # A flow number must cover about one year (52/53-week years are 364 or 371 days).
        return "start" in fact and 350 <= _days_between(fact["start"], fact["end"]) <= 380
    # A balance-sheet number is a single date, so it has no start.
    return "start" not in fact


def annual_values_for_tag(facts, tag, is_flow, unit="USD"):
    """All full-year values for one tag, as {period end date: source record}.

    Later 10-Ks repeat earlier years. When a year appears more than once,
    keep the most recently filed number (it includes any restatement).
    """
    tag_data = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not tag_data:
        return {}

    by_end_date = {}
    for fact in tag_data.get("units", {}).get(unit, []):
        if not _is_annual_fact(fact, is_flow):
            continue
        current = by_end_date.get(fact["end"])
        if current is None or fact["filed"] > current["filed"]:
            by_end_date[fact["end"]] = {
                "value": fact["val"],
                "tag": tag,
                "form": fact["form"],
                "filed": fact["filed"],
                "accn": fact["accn"],
            }
    return by_end_date


def _pick(facts, tags, is_flow, end_date, unit="USD"):
    """The value for one year from the first tag (in order) that has it, or None."""
    for tag in tags:
        record = annual_values_for_tag(facts, tag, is_flow, unit).get(end_date)
        if record is not None:
            return record
    return None


def _sum_of_parts(components, note):
    """Add up several source records into one, keeping each part's source."""
    components = [part for part in components if part is not None]
    if not components:
        return None
    return {
        "value": sum(part["value"] for part in components),
        "tag": " + ".join(part["tag"] for part in components),
        "components": components,
        "note": note,
    }


def _total_debt(facts, end_date):
    """Long-term debt + its current part + short-term borrowings, with each part's source."""
    long_term = _pick(facts, LONG_TERM_DEBT_TAGS, False, end_date)
    current = _pick(facts, CURRENT_DEBT_TAGS, False, end_date)
    if long_term is None:
        # Some companies only report one long-term debt total that already includes
        # the current part, so we must not add the current part again.
        long_term = _pick(facts, LONG_TERM_DEBT_TOTAL_TAGS, False, end_date)
        if long_term is not None:
            current = None

    short_term = [_pick(facts, SHORT_TERM_DEBT_TOTAL_TAGS, False, end_date)]
    if short_term[0] is None:
        short_term = [_pick(facts, tags, False, end_date) for tags in SHORT_TERM_DEBT_PART_TAGS]

    parts = [long_term, current, *short_term]
    # Some tags bundle finance ("capital") leases in with debt, so the note must say so.
    if any(part and "CapitalLease" in part["tag"] for part in parts):
        leases = "Includes finance leases, which the company reports together with its debt. Operating leases are not included."
    else:
        leases = "Lease liabilities are not included."
    return _sum_of_parts(parts, f"{leases} Debt parts the company did not report count as zero.")


def _short_term_debt(facts, end_date):
    """Debt due within a year: the current part of long-term debt + short-term borrowings."""
    current = _pick(facts, CURRENT_DEBT_TAGS, False, end_date)
    short_term = [_pick(facts, SHORT_TERM_DEBT_TOTAL_TAGS, False, end_date)]
    if short_term[0] is None:
        short_term = [_pick(facts, tags, False, end_date) for tags in SHORT_TERM_DEBT_PART_TAGS]
    return _sum_of_parts(
        [current, *short_term],
        "Current part of long-term debt + short-term borrowings. Parts the company did not report count as zero.",
    )


def _short_term_investments(facts, end_date):
    """Short-term investments + marketable securities held as current assets."""
    return _sum_of_parts(
        [_pick(facts, tags, False, end_date) for tags in SHORT_TERM_INVESTMENT_PART_TAGS],
        "Short-term investments + current marketable securities. Parts the company did not report count as zero.",
    )


def _depreciation_amortization(facts, end_date):
    """Total D&A, or depreciation + intangible amortization if there is no total."""
    total = _pick(facts, FLOW_TAGS["depreciation_amortization"], True, end_date)
    if total is not None:
        return total
    depreciation, amortization = [_pick(facts, tags, True, end_date) for tags in DA_PART_TAGS]
    if depreciation is None:
        return None
    return _sum_of_parts(
        [depreciation, amortization],
        "No D&A total reported, so this adds depreciation and intangible amortization. "
        "It may be a little lower than the cash flow statement line.",
    )


def _operating_income(facts, end_date):
    """Operating income, or gross profit - operating expenses if there's no operating income line."""
    reported = _pick(facts, FLOW_TAGS["operating_income"], True, end_date)
    if reported is not None:
        return reported

    gross_profit = _pick(facts, GROSS_PROFIT_TAGS, True, end_date)
    expenses = [_pick(facts, OPERATING_EXPENSES_TOTAL_TAGS, True, end_date)]
    if expenses[0] is None:
        expenses = [_pick(facts, SGA_TAGS, True, end_date), _pick(facts, RND_TAGS, True, end_date)]
    expenses = [part for part in expenses if part is not None]
    if gross_profit is None or not expenses:
        return None

    return {
        "value": gross_profit["value"] - sum(part["value"] for part in expenses),
        "tag": " − ".join(part["tag"] for part in [gross_profit, *expenses]),
        "components": [gross_profit, *expenses],
        "note": "No operating income line reported, so this is gross profit minus operating expenses.",
    }


def _sga(facts, end_date):
    """SG&A, or selling + general and administrative expenses if there's no SG&A total."""
    total = _pick(facts, SGA_TAGS, True, end_date)
    if total is not None:
        return total
    parts = [_pick(facts, tags, True, end_date) for tags in SGA_PART_TAGS]
    if None in parts:
        return None  # with only one part we'd understate SG&A, so leave it missing
    return _sum_of_parts(
        parts, "No SG&A total reported, so this adds selling and general and administrative expenses."
    )


def _total_liabilities(facts, end_date):
    """Total liabilities, or (total liabilities + equity) - total equity if there's no total line."""
    reported = _pick(facts, LIABILITIES_TAGS, False, end_date)
    if reported is not None:
        return reported
    both = _pick(facts, LIABILITIES_AND_EQUITY_TAGS, False, end_date)
    equity = _pick(facts, TOTAL_EQUITY_TAGS, False, end_date)
    if both is None or equity is None:
        return None
    return {
        "value": both["value"] - equity["value"],
        "tag": f"{both['tag']} − {equity['tag']}",
        "components": [both, equity],
        "note": "No total liabilities line reported, so this is total liabilities and equity minus total equity. "
        "Any redeemable (temporary) equity is counted as a liability.",
    }


def _fiscal_year_ends(facts):
    """The period end dates of the company's fiscal years, oldest first."""
    end_dates = set()
    for tag in FLOW_TAGS["revenue"] + FLOW_TAGS["net_income"]:
        end_dates.update(annual_values_for_tag(facts, tag, is_flow=True))
    return sorted(end_dates)


def extract_financials(facts):
    """The last 5 fiscal years of the items the DCF needs, plus the other main statement lines.

    Returns a list of years, oldest first. Each item is a source record
    ({value, tag, form, filed, accn}) or None if the company didn't report it.
    """
    years = []
    for end_date in _fiscal_year_ends(facts)[-YEARS_TO_KEEP:]:
        items = {}
        for item, tags in FLOW_TAGS.items():
            items[item] = _pick(facts, tags, True, end_date, _unit(item))
        for item, tags in INSTANT_TAGS.items():
            items[item] = _pick(facts, tags, False, end_date)
        items["operating_income"] = _operating_income(facts, end_date)
        items["depreciation_amortization"] = _depreciation_amortization(facts, end_date)
        items["total_debt"] = _total_debt(facts, end_date)
        items["sga"] = _sga(facts, end_date)
        items["total_liabilities"] = _total_liabilities(facts, end_date)
        items["short_term_debt"] = _short_term_debt(facts, end_date)
        items["short_term_investments"] = _short_term_investments(facts, end_date)
        years.append({"fiscal_year_end": end_date, "items": items})
    return years


def get_financials(ticker):
    """Everything step 1 produces for one ticker."""
    cik = get_cik(ticker)
    info = get_company_info(cik)
    years = extract_financials(get_company_facts(cik))
    if not years:
        raise EdgarError(f"No annual 10-K financial data found for {ticker.upper()}.")
    return {"ticker": ticker.upper(), "cik": cik, **info, "years": years}


# ---------------------------------------------------------------------------
# Command line: print a table to compare against the 10-K
# ---------------------------------------------------------------------------


def print_table(data):
    print(f"\n{data['name']} ({data['ticker']})  CIK {data['cik']}")
    print(f"SIC {data['sic']}: {data['sic_description']}")
    print("Dollars and shares in millions. '—' means not reported.\n")

    years = data["years"]
    header = f"{'':<28}" + "".join(f"{y['fiscal_year_end']:>14}" for y in years)
    print(header)
    for statement, items in STATEMENTS.items():
        print("-" * len(header))
        print(statement.upper())
        for item in items:
            row = f"{item:<28}"
            for year in years:
                record = year["items"][item]
                if record is None:
                    row += f"{'—':>14}"
                elif item in PER_SHARE_ITEMS:
                    row += f"{record['value']:>14,.2f}"  # dollars per share, not millions
                else:
                    row += f"{record['value'] / 1e6:>14,.0f}"
            print(row)

    print("\nSources (tag used, and the filing for the latest year):")
    latest = years[-1]["items"]
    for item in ITEM_ORDER:
        tags = []
        for year in years:
            record = year["items"][item]
            if record is not None and record["tag"] not in tags:
                tags.append(record["tag"])
        filing = latest[item]
        if filing is not None and "components" in filing:
            filing = filing["components"][0]
        where = f"  [{filing['form']} filed {filing['filed']}, accn {filing['accn']}]" if filing else ""
        print(f"  {item:<26} {', '.join(tags) or 'not reported'}{where}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python edgar.py TICKER")
    try:
        print_table(get_financials(sys.argv[1]))
    except EdgarError as error:
        sys.exit(f"Error: {error}")
