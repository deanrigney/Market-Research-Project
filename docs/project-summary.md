# Market Research site: what's built so far

*A summary for brainstorming what to build next. Screenshots are attached separately.*

## Who I am and what this is

I'm a finance and accounting student, learning to code and learning valuation by building this. It's a stock research website: every company gets its own page with a price chart, key stats, financial statements, news and a DCF valuation, and every number traces back to its source.

It has three purposes:

1. **A portfolio piece** I can put on my resume and explain in an interview.
2. **A tool I actually use** for my own investment decisions.
3. **Something to share** with others later. It isn't public yet.

I'm building it with Claude Code, one milestone at a time. It has been about two weeks of work so far: 39 commits, about 4,700 lines of code and 161 automated tests.

## What it does today

### Search and the stock page
- **Search** by ticker or company name ("coca" finds Coca-Cola), with suggestions as you type. It works for any US-listed company.
- **Each company has its own page** with three tabs: **Overview**, **Financials** and **Valuation**.

### Overview tab
- **Interactive price chart** of about 5 years of daily prices:
  - 1M / 3M / 6M / YTD / 1Y / 5Y ranges, green or red by the change over the range;
  - a crosshair shows each day's price and the change since the range began.
- **Earnings on the chart:**
  - a blue "E" marks every earnings release from the last 5 years, and a dot marks every quarterly or annual report (10-Q, 10-K);
  - hovering a day says what was filed and for which quarter, and clicking a marker opens the SEC filing.
- **Key stats, each with its source:**
  - 52-week range (with dates);
  - market cap;
  - P/E (linked to the 10-K the earnings came from);
  - dividend yield and beta.
- **Latest news:**
  - headlines from the last 30 days, linking out to the publisher;
  - an "About the company / All mentions" switch filters out articles that only mention the company in passing.

### Financials tab
- **The three statements:** income statement, balance sheet and cash flow statement, laid out like a 10-K, 5 years side by side.
- **Every number links to the exact SEC filing** it came from.
- **Calculated lines are footnoted** (e.g. a company that reports no total liabilities line).

### Valuation tab (the "Model Builder")
- **The model:** a 5-year DCF (discounted cash flow) built from the company's own 10-K numbers.
- **Four editable assumptions:** revenue growth, operating margin, discount rate (WACC) and long-term growth.
  - Each one explains itself and says where its default came from (e.g. "3-year average operating margin").
- **Free cash flow formula:** operating income × (1 − tax) + D&A − capex − increase in working capital.
- **Discount rate:** cost of equity comes from CAPM. Cost of debt is chosen by rules: a credit rating, or a synthetic rating from interest coverage using Damodaran's tables.
- **Result:** value per share vs. today's price.
- **"How we got this number":** a five-step walkthrough using the company's real numbers:
  1. forecast cash flow;
  2. discount it;
  3. add the terminal value;
  4. subtract debt and add cash;
  5. divide by shares.
- **Warnings:** banks, insurers and REITs (where a standard DCF doesn't fit), a negative forecast cash flow, and results that depend mostly on the terminal value.

### Methodology page
- Explains every part of the model in plain English.
- Lists every setting with its source and date (risk-free rate, equity risk premium, rating tables).

## How it's built

- **Frontend:** React (JavaScript), Vite, Tailwind CSS, Motion for animation, TradingView Lightweight Charts.
- **Backend:** Python with FastAPI. Tests with pytest.
- **Design:** dark "frosted glass" cards in a Dallas Mavericks palette (royal blue, navy, silver), inspired by the Fey app's style. Content fades in and out, and it works on a phone.
- **Code:** on GitHub in a private repo, committed after every step.

### Data sources (all free)

| Data | Source | Notes |
|---|---|---|
| Financial statements, earnings dates | **SEC EDGAR** | Official and free; fine to show publicly |
| Current price, beta, market cap | **Financial Modeling Prep** | Free plan, **personal use only** |
| Daily price history | **Tiingo** | Free plan, **personal use only** |
| News headlines | **Finnhub** | Free plan, **personal use only**; about 1 year of history |

The personal-use data sources must be replaced (or licensed) before the site goes public.

## How I checked it's right

- **Statements vs. 10-Ks:** every financial statement line for Apple, Microsoft, Coca-Cola, Shake Shack and Nike matches their 10-K filings.
- **DCF by hand:** I recomputed Coca-Cola's valuation independently. It gives the same $52.02 per share as the app, against a price of about $93.
- **52-week ranges** match another provider's to the cent.
- **Earnings dates** match the companies' actual announcements.

## What I've learned along the way

- Why a DCF value is so often below the market price: conservative default assumptions, and how much of the value sits in the terminal value. For Coca-Cola, 83% of it does.
- How messy real financial data is: companies use different labels for the same line item, so the code tries a list of labels and records which one it used.
- Working capital, WACC, CAPM, synthetic credit ratings, and why banks need different valuation methods.

## Roadmap

**Done:**
1. Model Builder v1 (the DCF).
2. Stock page (chart, stats, search).
3. Financial statements, and working capital in the DCF.
4. Earnings on the chart, and a latest news section.

**Starting now: Model Builder v2.**
1. **Sensitivity table:** value per share across discount rates × long-term growth rates.
2. **Reverse DCF:** "what revenue growth does today's price assume?"
3. **Bull / base / bear scenarios,** with optional probabilities.
4. **10-year forecast option.**
5. **Excel export** of the model with live formulas.

**Later ideas (not decided):**
- Analyst ratings, and an "Earnings Reviewer" tab.
- More asset types: ETFs, then commodities and bonds.
- Peer comparison (P/E, EV/EBITDA vs. similar companies).
- Separate valuation methods for banks, insurers and REITs.
- AI-generated risk analysis.
- A command palette (press a key, type a ticker) and a navigation dock.
- Putting it online: hosting, licensed data, usage limits.

## Constraints to keep in mind when brainstorming

- **Beginner:** I want to understand and explain every piece, so simple beats clever.
- **Free data first:** each new data source needs a decision about cost and licensing, and only SEC EDGAR is fine to show publicly.
- **Honesty rules:** never invent or silently estimate data, label every assumption's source, and show that it's not investment advice.
- **Small steps:** one milestone at a time, each one working before it's polished.

## Questions I'd like to brainstorm

1. Which features would make this most useful for my own investing decisions?
2. Which features would impress most in a finance interview (investment banking, equity research, corporate finance)?
3. What's missing for a first public version, and what's the cheapest way to get licensed data?
4. Are there analysis tools (ratios, charts, comparisons) a finance student should have on a page like this?
