# Plan

## Roadmap (rough, will change as we learn)

1. **Model Builder v1** ✓ done
2. **Stock page** ✓ done: search a ticker, interactive price chart, key stats (52-week high/low, P/E, market cap, ratios). The Model Builder becomes a "Valuation" tab on this page.
3. **Model Builder v1.1** ✓ done: the three financial statements, and working capital in the DCF.
4. **Earnings on the chart, latest news** ✓ done: earnings releases and filings marked on the price chart, and a "Latest news" section.
5. Model Builder v2: sensitivity table, reverse DCF, scenarios, 10-year option, Excel export. ← in progress
6. Analyst ratings and an Earnings Reviewer tab.
7. More asset types: ETFs, then commodities and bonds.
8. Put it online: hosting, a link for my resume, usage limits, a price-data source licensed for public display, and background photos I have the rights to (replace the two Mavericks photos).

---

## Milestone 1: Model Builder v1

**Goal:** type a ticker and get a simple 5-year DCF that teaches me how the number was built.

### What v1 does

- Pulls 5 years of annual financials from SEC EDGAR and the current price (and beta) from FMP.
- Shows a history table: revenue, revenue growth, operating income, operating margin, free cash flow.
- Runs a 5-year DCF with **four editable assumptions**, each with a one-sentence plain-English explanation and the source of its default:
  1. **Revenue growth**: default = historical revenue growth (CAGR), capped between -5% and 25%, fading toward 3% by year 5.
  2. **Operating margin**: default = 3-year average.
  3. **Discount rate (WACC)**: default = cost of equity from CAPM (risk-free rate + beta × equity risk premium), blended with after-tax cost of debt. If beta is missing, use 9% and say so.
  4. **Long-term growth** (after year 5): default 2.5%.
- Tax rate, D&A % of revenue and capex % of revenue come from history (3-year averages). They're shown but not editable in v1.
- Free cash flow in v1 = operating income × (1 − tax rate) + D&A − capex. Working capital changes are left out in v1, and the UI says so.
- Result card: **value per share vs. current price**, and the % difference.
- A **"How we got this number" walkthrough** with five steps, using the company's real numbers:
  1. Forecast free cash flow for 5 years
  2. Discount each year back to today
  3. Add the terminal value (all years after year 5)
  4. Subtract debt, add cash → equity value
  5. Divide by shares → value per share, compare to price

### Steps

- [x] **0. Setup.** Check that Python 3.11+, Node 20+ and Git are installed (help me install anything missing). Create `backend/` (FastAPI with a `/api/health` route) and `frontend/` (Vite + React + Tailwind + Motion). The frontend calls `/api/health` and shows the result. Add `.gitignore`, `.env.example`, a short `README.md`. Initialize git and make the first commit. Explain how the frontend and backend talk to each other.
- [x] **1. EDGAR data.** Ticker → CIK lookup. Download and cache company facts. Extract 5 years of: revenue, operating income, net income, income tax, pre-tax income, D&A, capex, operating cash flow, cash, total debt, diluted shares, plus SIC code. Record which tag each value came from. Tests with AAPL, MSFT, KO and one smaller company. Show me the extracted table for each so I can compare it to the real 10-K.
- [x] **2. Price and beta.** FMP quote and profile for price and beta. If the call fails, return a clear error and let me type a price manually.
- [x] **3. DCF engine.** Pure Python functions, no web code. Unit tests, including a hand-checkable example ($100 a year at 10% → $90.91, $82.64, ...). Explain each function to me.
  - Added: cost-of-debt module (`cost_of_debt.py`): no debt → actual rating (`ratings.csv`) → synthetic rating from interest coverage (Damodaran large/small-cap tables) → fallbacks, with guardrails, a sanity check and flags. ETFs skipped. Interest expense added to the EDGAR extraction.
  - Settings (risk-free rate, equity risk premium, spread tables) live in `dcf_config.toml`, each with its source and date.
- [x] **4. API route.** `POST /api/model` takes a ticker and optional assumption overrides, and returns history, assumptions (with sources), forecast rows, valuation and walkthrough data. Bank/insurer/REIT warning by SIC code. Also returns the config values and cost-of-debt method/flags for the Methodology page.
- [x] **5. Frontend: working version.** Ticker input, history table, assumption inputs with explanations, result card, recalculates when I change an assumption. Plain styling is fine at this step.
- [x] **6. Walkthrough and Methodology page.** The five-step "How we got this number" section. Plus a Methodology page I can come back to: explains every part of the DCF in plain English, lists the data sources, every config value with its source and date, how cost of debt is chosen (and which method/flags applied to this company), known limitations, and the not-investment-advice note.
- [x] **7. Polish.** Apply the Fey-inspired design from `CLAUDE.md`: dark theme, glows, gradient heading, fade/blur transitions, loading states, empty and error states, works on a phone.
- [x] **8. Check the work.** Run 5 tickers end to end. For each, sanity-check the historical numbers against the 10-K, and confirm the DCF math by hand for one company. Update the README with screenshots and how to run it.

### Done means

I can type a ticker, see real numbers I can trace to a filing, change the four assumptions and watch the value update, and explain every step of the walkthrough in my own words.

---

## Milestone 2: Stock page

**Goal:** search a company by ticker or name and land on its page: an interactive price chart, key stats with sources, and the Model Builder as a "Valuation" tab.

### Decisions

- **Price history:** Tiingo free plan (about 5 years of daily open/high/low/close/volume in one call, split-adjusted), cached until the next day. Switched from FMP because FMP's free plan has no history for many smaller companies. Still personal use only; it sits behind the same swappable price module.
- **Chart library:** TradingView Lightweight Charts: built for financial price charts, handles years of daily data, crosshair built in, and supports markers for Milestone 3. Free (Apache 2.0); show its attribution link on the chart.
- **P/E:** price ÷ diluted EPS from the latest 10-K, labeled as annual (not trailing 12 months).

### Steps

- [x] **1. Price history.** `get_price_history(ticker)` in `prices.py` (daily OHLCV, cached for the day) and `GET /api/stock/{ticker}/history`. Tests with fake replies plus one live test.
- [x] **2. Key stats.** `GET /api/stock/{ticker}`: name, sector, industry, price and day change, 52-week high/low (calculated from the history), market cap, P/E (latest 10-K diluted EPS; add the EPS tag to the EDGAR extraction), dividend yield, beta. Each stat says where it came from; missing ones show "—".
- [x] **3. Search.** `GET /api/search?q=` over the SEC ticker list (cached, no FMP calls), matching ticker or company name. Search box with suggestions as you type, keyboard friendly.
- [x] **4. Stock page layout.** Header (name, ticker, price, change pill), stats grid, and Overview | Valuation tabs; the Model Builder moves into Valuation. Addresses like `#/stock/AAPL` and `#/stock/AAPL/valuation` so back and bookmarks work.
- [x] **5. Interactive chart.** Lightweight Charts with 1M / 3M / 6M / YTD / 1Y / 5Y ranges (1W added later; 1D needs intraday prices, which Tiingo's free key has from the IEX exchange: not added yet), a crosshair showing date and price, green/red by the change over the chosen range, Mavericks colors, works on a phone.
- [x] **6. Polish and check.** Loading, empty and error states; phone layout. Check our 52-week high/low against FMP's own range for 5 tickers. Update the README and screenshots.

### Done means

I can search for a company, open its page, see its price history and key stats with sources, switch chart ranges, and open the Valuation tab to run the DCF.

---

## Milestone 3: Model Builder v1.1 (a tweak to Milestone 1, after Milestone 2)

**Goal:** see the full financial statements behind the model, and make free cash flow include working capital.

### Steps (rough, to plan in detail when we get here)

- [x] **1. More statement lines from EDGAR.** Add the lines the DCF doesn't use yet: gross profit, SG&A, R&D, total assets, total liabilities, equity, receivables, inventory, payables, buybacks and dividends paid. Same rules: tag lists, 10-K only, source for every number, missing shows "—".
  - Also added cost of revenue, current assets and current liabilities (for the statements and working capital).
  - Fallbacks, each labeled: SG&A = selling + G&A when there's no total (Microsoft); total liabilities = total liabilities and equity − total equity when there's no total line (Coca-Cola, Nike).
  - Checked against the 10-Ks for AAPL, MSFT, KO, SHAK and NKE: every new line matches.
- [x] **2. Financials tab.** A "Financials" tab on the stock page with the income statement, balance sheet and cash flow statement laid out like a 10-K, 5 years side by side, each number linked to its filing and tag.
- [x] **3. Working capital in the DCF.** Free cash flow = EBIT × (1 − tax) + D&A − capex − increase in working capital, with a working-capital-to-revenue default from history (labeled with its source). Update the walkthrough, Methodology page and tests, and re-check the Coca-Cola example by hand.
  - Working capital = (current assets − cash − short-term investments) − (current liabilities − short-term debt); short-term investments and short-term debt added to the EDGAR extraction and checked against the 10-Ks.
  - Coca-Cola re-checked by hand: $52.02 a share (was $50.72 without working capital).

---

## Milestone 4: Earnings on the chart, latest news

**Goal:** see on the chart when a company reported earnings, and read the company's latest news.

### Decisions

- **Earnings dates: SEC EDGAR** filing index. An earnings release is an 8-K that lists Item 2.02 ("Results of Operations"); 10-Qs and 10-Ks are dated by filing day. Free and fine to show publicly.
- **News: Finnhub free plan** (key in `FINNHUB_API_KEY`). About 1 year of history, at most 250 articles per call, 60 calls a minute, **personal use only**. Show headline, source, date and link only, never article text.
- **Earnings as markers on the chart; news in its own "Latest news" section** (last 30 days), not on the chart: big companies get hundreds of articles a month, too many to mark. The news section will keep evolving.

### Steps

- [x] **1. Earnings markers on the chart.** `GET /api/stock/{ticker}/events`: earnings releases (8-K Item 2.02), 10-Qs and 10-Ks from the last 5 years, each paired with its quarter and linked to EDGAR. Blue "E" markers and silver report dots on the chart; hovering a day says what was filed, clicking a marker opens the filing.
  - Checked against Coca-Cola: the Oct 27, 2026 release is the same filing as its Q3 2026 announcement. JPM (lots of filings) and SPY (a fund, no events) work too.
- [x] **2. News from Finnhub.** `news.py`: one call per month (originally for the last year, now 30 days), cached (past months for a week, the current month for an hour), duplicates removed. `GET /api/stock/{ticker}/news`. If the key is missing or Finnhub is down, the page still works and says so.
  - A month that comes back full (250 articles) is split in half and asked again, so busy months aren't cut off: Coca-Cola has about 2,900 headlines a year.
- [x] **3. Latest news section.** A "Latest news" card on the Overview tab: the last 30 days of headlines, newest first, with source, time and a link to the publisher; 10 at a time with "Show more". Headlines that name the company or its ticker are marked, and an "About {ticker}" / "All mentions" toggle (about the company by default) hides the loosely related ones.
- [x] **4. Polish and check.** Phone layout, no-key state, README, Methodology data sources and CLAUDE.md updated with Finnhub.
  - This month's news is re-checked every hour (not once a day), so new stories show up; a month saved before it ended is refreshed too.

### Done means

I can see on the chart when a company reported earnings, open the filing from the marker, and read the company's latest headlines on its page.

---

## Milestone 5: Model Builder v2

**Goal:** stop treating the DCF as one number: show how much the answer depends on the assumptions, and what the market price itself implies.

### Decisions

- Every "what if" reuses the same model and data: no new data sources and no extra API calls.
- Excel export adds one library, `openpyxl` (writes .xlsx files with real formulas); the old toolkit already uses it.
- Scenario probabilities are included but optional.

### Steps

- [x] **1. Sensitivity table.** A 5×5 grid on the Valuation tab: value per share at the model's discount rate −1% to +1% (rows) and long-term growth −1% to +1% (columns), in 0.5% steps. Green above today's price, red below; the model's own answer outlined in the middle. Updates when an assumption changes.
  - Only the discounting and terminal value change between cells, so each cell reuses the model's 5 forecast cash flows (`dcf.value_per_share`). Hand-checked: $160 a year at 10% and 1% growth, $100 cash, 10 shares → $182.14.
  - Coca-Cola: $51.98 in the middle; only the most optimistic corner (5.37%, 3.5%) is above the $94 price.
- [ ] **2. Reverse DCF.** "What is the price assuming?": the revenue growth that makes the DCF equal today's price, found by narrowing in (bisection), compared with the company's historical growth.
- [ ] **3. Bull / base / bear scenarios.** Three sets of assumptions side by side, bull and bear defaults from the company's own history (each labeled), all editable, with optional probabilities for a weighted value.
- [ ] **4. 10-year forecast option.** A 5 / 10-year toggle; the walkthrough and tables adapt.
- [ ] **5. Excel export.** "Download Excel": the whole model as a spreadsheet with live formulas (`openpyxl`).
- [ ] **6. Check and polish.** Hand-check a sensitivity cell and the reverse DCF for Coca-Cola, phone layout, README, Methodology and screenshots.

---

## Later (not in v1)

- Separate methods for banks, insurers and REITs
- Peer comparison (P/E, EV/EBITDA vs. similar companies)
- AI-generated risk analysis
