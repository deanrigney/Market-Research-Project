# Market Research

A stock research site built from public filings. Search any US-listed company to get its own page: an interactive price chart, key stats with their sources, and a **DCF valuation built from the company's SEC 10-K filings** that shows exactly how every number was built.

It's being built one piece at a time; the roadmap (more valuation tools, more asset types, and more) is in [`PLAN.md`](PLAN.md).

> This is a learning and research tool, not investment advice.

![Stock page: Coca-Cola](docs/screenshots/stock.png)

## The stock page

- **Search by ticker or company name** ("coca" finds KO), with suggestions as you type and full keyboard support. It searches the SEC's own list of companies, so it costs no API calls.
- **Header:** name, exchange, sector and industry, price and today's change.
- **Interactive price chart** (TradingView Lightweight Charts): 1W / 1M / 3M / 6M / YTD / 1Y / 5Y, green or red by the change over the chosen range, and a crosshair showing each day's close and the change since the range began. Prices are adjusted for stock splits.
- **Earnings on the chart:** a blue "E" on every earnings release from the last 5 years (8-Ks with Item 2.02 in EDGAR) and a dot on every 10-Q and 10-K. Hover a day to see what was filed and for which quarter; click a marker to open the filing.
- **Latest news:** headlines from the last 30 days (Finnhub), newest first, with source and time, linking to the publisher. "About KO" (the default) keeps headlines that name the company; "All mentions" includes articles that only mention it in passing.
- **Key stats, each with its source:** 52-week range (calculated from daily highs and lows, with dates), market cap, P/E (price ÷ diluted EPS from the latest 10-K, linked to the filing), dividend yield and beta. Missing values show "—" with a plain-English reason, such as "A fund has no earnings of its own, so it has no P/E."
- **Financials tab:** the income statement, balance sheet and cash flow statement laid out like a 10-K, 5 fiscal years side by side. Every number links to the filing it came from (hover for the XBRL tag), totals are bold, and lines we had to calculate (e.g. Coca-Cola's total liabilities = total liabilities and equity − total equity) carry a numbered footnote.
- **Overview | Financials | Valuation tabs** with real addresses (`#/stock/KO`, `#/stock/KO/financials`, `#/stock/KO/valuation`), so back, refresh and bookmarks work.

| Latest news (Coca-Cola) | Financials tab (Coca-Cola's balance sheet) |
|---|---|
| ![Latest news](docs/screenshots/news.png) | ![Financials tab](docs/screenshots/financials.png) |

## The Valuation tab (Model Builder)

A 5-year DCF for the company, with four assumptions you can edit and watch the value per share update.

![Valuation tab: Apple](docs/screenshots/model.png)

- **Real, traceable data.** Five years of annual financials come straight from SEC EDGAR. Every historical number links to the 10-K it came from and shows the XBRL tag used. Missing values show as "—" and are never estimated.
- **A 5-year DCF with four editable assumptions**: revenue growth, operating margin, discount rate (WACC) and long-term growth. Each one explains itself in a sentence and says where its default came from (e.g. "3-year average operating margin").
- **Free cash flow includes working capital**: operating income × (1 − tax) + D&A − capex − increase in non-cash working capital, with working capital as a 3-year-average % of revenue.
- **"How we got this number"**: a five-step walkthrough using the company's own numbers: forecast free cash flow → discount each year → terminal value → subtract debt, add cash → divide by shares.
- **Cost of debt by rule**: no debt → actual credit rating (optional) → synthetic rating from interest coverage (Damodaran's large- and small-company tables) → flagged fallbacks, with guardrails and a sanity check against interest actually paid.
- **Honest warnings**: negative values, negative forecast cash flow, results that depend mostly on the terminal value, and banks, insurers and REITs (detected by SIC code), where a standard DCF doesn't fit.
- **A Methodology page** that explains every part of the model and lists every setting with its source and date, read live from the config file.

| Walkthrough (Coca-Cola) | Methodology | Phone (Nike) |
|---|---|---|
| ![Walkthrough](docs/screenshots/walkthrough.png) | ![Methodology](docs/screenshots/methodology.png) | ![Phone](docs/screenshots/phone.png) |

## How it works

```
Browser (React)  ──/api──▶  Vite dev proxy  ──▶  FastAPI (Python)
                                                   ├─ edgar.py         SEC EDGAR: company search, ticker → CIK, 10-K facts, earnings dates (cached)
                                                   ├─ prices.py        Price, beta (Financial Modeling Prep); daily history (Tiingo)
                                                   ├─ news.py          Company headlines (Finnhub)
                                                   ├─ stock.py         Key stats for the stock page (GET /api/stock/{ticker})
                                                   ├─ cost_of_debt.py  Rating / spread decision rules
                                                   ├─ dcf.py           The DCF: pure functions, no web code
                                                   └─ model.py         Joins it all for POST /api/model
```

- **EDGAR extraction.** Companies label the same line item with different XBRL tags, so each item tries a list of tags in order and records which one it used. Only full-year 10-K values are kept, one per fiscal year, and restatements win. Where a company reports no single total, the model adds up parts and labels them (e.g. total debt; Microsoft's D&A; Nike's operating income as gross profit − SG&A).
- **Settings in one file.** The risk-free rate, equity risk premium, spread tables and warning thresholds live in [`backend/dcf_config.toml`](backend/dcf_config.toml), each with its source and date, so they can change without touching code.

- **Routing by hand.** The part of the address after `#` picks the page (`#/stock/KO/valuation`); a small function in `App.jsx` reads it, so no routing library is needed.

**Tech:** Python 3.11+ · FastAPI · httpx · pytest · React · Vite · Tailwind CSS · Motion · Lightweight Charts

## Run it locally

You need **Python 3.11+** and **Node 20+**.

**1. Secrets.** Copy `.env.example` to `.env` and fill in:
- `SEC_USER_AGENT`: your name and email (the SEC requires it on every request), e.g. `Jane Doe jane@example.com`
- `FMP_API_KEY`: a free key from [Financial Modeling Prep](https://site.financialmodelingprep.com/developer/docs)
- `TIINGO_API_KEY`: a free token from [Tiingo](https://www.tiingo.com) (daily price history)
- `FINNHUB_API_KEY`: a free key from [Finnhub](https://finnhub.io) (company news; optional, the page works without it)

**2. Backend** (terminal 1)

```bash
cd backend
python3 -m venv .venv            # first time only
source .venv/bin/activate
pip install -r requirements.txt  # first time only
uvicorn main:app --reload
```

The API runs at http://localhost:8000 (interactive docs at http://localhost:8000/docs).

**3. Frontend** (terminal 2)

```bash
cd frontend
npm install                      # first time only
npm run dev
```

Open http://localhost:5173 and search for a company, such as `AAPL`, `Coca-Cola` or `NKE`.

**Tests**

```bash
cd backend && source .venv/bin/activate && pytest
```

Offline tests use small hand-made data and fake API replies; live tests against EDGAR, FMP and Finnhub run only when `.env` has keys.

If you change `.env`, restart the backend (Ctrl+C, then `uvicorn main:app --reload`): it reads the keys only when it starts.

## Checking the work

**History vs. the 10-Ks.** For AAPL, MSFT, KO, SHAK and NKE, revenue, operating income, pre-tax income, net income, capex and operating cash flow for the latest three years were compared with the statements as rendered in each company's latest 10-K: all 30 line items match. Two expected differences: Shake Shack's 10-K "net income" includes non-controlling interests (the model uses income attributable to Shake Shack, $45.7M for 2025), and Nike has no operating income line, so it's built as gross profit − selling and administrative expense ($19,911M − $16,114M = $3,797M for FY2026).

**One DCF by hand: Coca-Cola (FY2025 base year).** Recomputed independently from the raw 10-K numbers, with a price of $92.82 and beta of 0.32:

| Step | Calculation | Result |
|---|---|---|
| Revenue growth | ($47,941M ÷ $38,655M)^(1/4) − 1, fading to 3% by year 5 | 5.53% → 3.00% |
| Margin, tax, D&A, capex | 3-year averages | 24.89%, 17.95%, 2.31%, 4.28% |
| Cost of equity | 4.99% + 0.32 × 5% | 6.58% |
| Cost of debt | coverage $13,762M ÷ $1,654M = 8.3× → AA, 4.99% + 0.55%, after tax | 4.55% |
| WACC | 89.8% × 6.58% + 10.2% × 4.55% | 6.37% |
| Working capital | (current assets − cash − short-term investments) − (current liabilities − short-term debt), as % of revenue: −8.71%, −24.81%, −5.57% | −13.03% |
| Years 1–5 FCF, discounted | $9,681M … $11,123M (year 1 includes +$345M released from working capital) | $43,404M |
| Terminal value, discounted | $11,123M × 1.025 ÷ (6.37% − 2.5%), ÷ 1.0637^5 | $216,175M |
| Enterprise → equity value | $259,580M − $45,492M debt + $10,270M cash | $224,358M |
| **Value per share** | $224,358M ÷ 4,313M shares | **$52.02** (vs. $92.82, −44%) |

Every figure matches the app exactly. Note that 83% of the value comes from the terminal value, which the app flags. Coca-Cola's working capital is negative (customers pay it before it pays suppliers), so growth frees up cash; the 2024 dip comes from a large accrued payment in "accounts payable and accrued expenses", which the 3-year average only partly smooths.

**Financial statements vs. the 10-Ks.** For AAPL, MSFT, KO, SHAK and NKE, every statement line added for the Financials tab (cost of revenue, gross profit, SG&A, R&D, receivables, inventory, current assets, total assets, payables, current liabilities, total liabilities, equity, buybacks, dividends, short-term investments, short-term debt) matches the latest 10-K's statements. Lines a company doesn't report (Shake Shack's gross profit, Coca-Cola's R&D) are blank, not zero.

**Earnings dates.** Coca-Cola's markers match its announcements: the Oct 27, 2026 marker is the same SEC filing as its Q3 2026 results release, and each release is paired with the right quarter (Feb 10, 2026 → fiscal year ended Dec 31, 2025, from the 10-K). JPMorgan (thousands of filings, spread over several EDGAR files) and SPY (a fund: no earnings) work too.

**Stock page numbers.** Our 52-week high and low (calculated from Tiingo's daily prices) match Financial Modeling Prep's own 52-week range to the cent for AAPL, KO, NKE, SHAK and NVDA. KO's 1-year chart change was recomputed by hand: $92.82 − $68.35 = +$24.47 (+35.80%), as shown. Nvidia's June 2024 10-for-1 split shows as a smooth line, not a 90% drop.

## Data sources and limits

- **SEC EDGAR**: free and official. Requests carry a User-Agent, stay well under 10 per second, and are cached on disk for 7 days.
- **Financial Modeling Prep**: free plan, current end-of-day price, beta, market cap and dividend, **personal use only**.
- **Tiingo**: free plan, about 5 years of daily prices for all US stocks (split-adjusted), **personal use only**. Each user supplies their own key.
- **SEC EDGAR filing index** for earnings dates: 8-Ks with Item 2.02, plus 10-Q and 10-K filing days, re-checked daily.
- **Finnhub**: free plan, company news headlines, **personal use only**. Only headline, source, date and link are kept (never article text). A month that returns Finnhub's maximum of 250 articles is split in half and asked again, so busy months aren't cut off. Without a key, the news section says so and the rest of the page works.
- **TradingView Lightweight Charts** (Apache 2.0) draws the chart; its logo on the chart is the attribution its license asks for.
- All price data sits behind `prices.py`, so the providers can be swapped for a source licensed for public display before the site goes public.
- **Damodaran's rating tables** (January 2026) and the 10-year Treasury yield are copied into the config by hand, with dates.
- Chart prices are adjusted for stock splits but not dividends, so chart changes are price changes, not total return.
- **Simplifications** (also shown in the app): cash excludes marketable securities; debt excludes leases; shares are weighted-average diluted shares; one-off items (assets held for sale, a large accrued payment) can swing working capital.
- The app can show a photo background on your own machine; the photos aren't included in this repo, so a fresh clone uses the plain background.

## Project layout

```
backend/     FastAPI app: data sources, valuation logic, API routes, tests
frontend/    React app (Vite)
docs/        README screenshots
reference/   old code and design references (not used by the app)
PLAN.md      roadmap and milestones
```
