# Market Research

A stock research site built from public filings. Search any US-listed company to get its own page: an interactive price chart, key stats with their sources, and a **DCF valuation built from the company's SEC 10-K filings** that shows exactly how every number was built.

It's being built one piece at a time; the roadmap (news on the chart, more asset types, and more) is in [`PLAN.md`](PLAN.md).

> This is a learning and research tool, not investment advice.

![Stock page: Coca-Cola](docs/screenshots/stock.png)

## The stock page

- **Search by ticker or company name** ("coca" finds KO), with suggestions as you type and full keyboard support. It searches the SEC's own list of companies, so it costs no API calls.
- **Header:** name, exchange, sector and industry, price and today's change.
- **Interactive price chart** (TradingView Lightweight Charts): 1M / 3M / 6M / YTD / 1Y / 5Y, green or red by the change over the chosen range, and a crosshair showing each day's close and the change since the range began. Prices are adjusted for stock splits.
- **Key stats, each with its source:** 52-week range (calculated from daily highs and lows, with dates), market cap, P/E (price ÷ diluted EPS from the latest 10-K, linked to the filing), dividend yield and beta. Missing values show "—" with a plain-English reason, such as "A fund has no earnings of its own, so it has no P/E."
- **Overview | Valuation tabs** with real addresses (`#/stock/KO`, `#/stock/KO/valuation`), so back, refresh and bookmarks work.

## The Valuation tab (Model Builder)

A 5-year DCF for the company, with four assumptions you can edit and watch the value per share update.

![Valuation tab: Apple](docs/screenshots/model.png)

- **Real, traceable data.** Five years of annual financials come straight from SEC EDGAR. Every historical number links to the 10-K it came from and shows the XBRL tag used. Missing values show as "—" and are never estimated.
- **A 5-year DCF with four editable assumptions**: revenue growth, operating margin, discount rate (WACC) and long-term growth. Each one explains itself in a sentence and says where its default came from (e.g. "3-year average operating margin").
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
                                                   ├─ edgar.py         SEC EDGAR: company search, ticker → CIK, 10-K facts (cached)
                                                   ├─ prices.py        Price, beta (Financial Modeling Prep); daily history (Tiingo)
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

Offline tests use small hand-made data and fake API replies; live tests against EDGAR and FMP run only when `.env` has keys.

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
| Years 1–5 FCF, discounted | $9,335M … $10,898M | $42,180M |
| Terminal value, discounted | $10,898M × 1.025 ÷ (6.37% − 2.5%), ÷ 1.0637^5 | $211,819M |
| Enterprise → equity value | $253,999M − $45,492M debt + $10,270M cash | $218,777M |
| **Value per share** | $218,777M ÷ 4,313M shares | **$50.72** (vs. $92.82, −45%) |

Every figure matches the app exactly. Note that 83% of the value comes from the terminal value, which the app flags.

**Stock page numbers.** Our 52-week high and low (calculated from Tiingo's daily prices) match Financial Modeling Prep's own 52-week range to the cent for AAPL, KO, NKE, SHAK and NVDA. KO's 1-year chart change was recomputed by hand: $92.82 − $68.35 = +$24.47 (+35.80%), as shown. Nvidia's June 2024 10-for-1 split shows as a smooth line, not a 90% drop.

## Data sources and limits

- **SEC EDGAR**: free and official. Requests carry a User-Agent, stay well under 10 per second, and are cached on disk for 7 days.
- **Financial Modeling Prep**: free plan, current end-of-day price, beta, market cap and dividend, **personal use only**.
- **Tiingo**: free plan, about 5 years of daily prices for all US stocks (split-adjusted), **personal use only**. Each user supplies their own key.
- **TradingView Lightweight Charts** (Apache 2.0) draws the chart; its logo on the chart is the attribution its license asks for.
- All price data sits behind `prices.py`, so the providers can be swapped for a source licensed for public display before the site goes public.
- **Damodaran's rating tables** (January 2026) and the 10-year Treasury yield are copied into the config by hand, with dates.
- Chart prices are adjusted for stock splits but not dividends, so chart changes are price changes, not total return.
- **v1 simplifications** (also shown in the app): free cash flow leaves out working capital changes; cash excludes marketable securities; debt excludes leases; shares are weighted-average diluted shares.
- The app can show a photo background on your own machine; the photos aren't included in this repo, so a fresh clone uses the plain background.

## Project layout

```
backend/     FastAPI app: data sources, valuation logic, API routes, tests
frontend/    React app (Vite)
docs/        README screenshots
reference/   old code and design references (not used by the app)
PLAN.md      roadmap and milestones
```
