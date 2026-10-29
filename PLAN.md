# Plan

## Roadmap (rough, will change as we learn)

1. **Model Builder v1** ✓ done
2. **Stock page** ← next: search a ticker, interactive price chart, key stats (52-week high/low, P/E, market cap, ratios). The Model Builder becomes a "Valuation" tab on this page.
3. News and earnings reports as markers on the price chart.
4. Model Builder v2 (see "Later" below).
5. Analyst ratings and an Earnings Reviewer tab.
6. More asset types: ETFs, then commodities and bonds.
7. Put it online: hosting, a link for my resume, usage limits, a price-data source licensed for public display, and background photos I have the rights to (replace the two Mavericks photos).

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

## Later (not in v1)

- Sensitivity table (discount rate × long-term growth)
- Bull / base / bear scenarios
- Excel export with live formulas (there's a working version in `reference/old-toolkit/backend/model_builder.py`)
- Working capital in free cash flow
- Separate methods for banks, insurers and REITs
- Peer comparison (P/E, EV/EBITDA vs. similar companies)
- AI-generated risk analysis
- 10-year forecast option
