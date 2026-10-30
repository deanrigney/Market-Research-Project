# Market Research Site: Project Guide

Read this at the start of every session. `PLAN.md` holds the roadmap and the current milestone.

## About me and this project

I'm a finance and accounting student. I'm learning to code and learning valuation while building this, so treat me as a beginner in both.

The long-term goal is a market research website. Every asset (stocks first, later ETFs, commodities and bonds) gets its own page with an interactive price chart, news and reports marked on the chart, key stats (52-week high/low, ratios) and analysis tools. It's for three things:

1. A **portfolio piece** I can put on my resume and explain in an interview.
2. A **tool I actually use** to make better decisions on my own investments.
3. Something I can **share** with others later.

We build it one piece at a time. The current piece is the **Model Builder**, a DCF valuation tool (see `PLAN.md`).

## How to work with me

- **One milestone at a time.** Only build what the current step in `PLAN.md` asks for. Don't add extra features. If you think something is missing, suggest it and wait.
- **Plan before coding.** For each step, tell me in a few sentences what you'll do and which files you'll touch, then wait for my OK.
- **Teach as you go.** When you use a new coding or finance concept, explain it in plain English in 2–4 sentences, with an example if it helps. I want to understand my own code well enough to explain it.
- **Keep code simple.** Prefer fewer files, fewer dependencies and clear names over clever code. Add a library only when it clearly earns its place, and tell me why.
- **After each step:** tell me exactly how to run it and what I should see, then tick off the step in `PLAN.md` and make a git commit with a clear message.
- **Ask me before** big or hard-to-undo decisions: new major libraries, changing the data source, restructuring folders, or deleting files.

## Tech stack (decided)

- **Frontend:** React with JavaScript (JSX), created with Vite. Styling with Tailwind CSS. Animation with Motion (`motion` package, formerly Framer Motion).
- **Backend:** Python 3.11+ with FastAPI. `httpx` for HTTP calls. `pytest` for tests.
- **Version control:** Git, pushed to GitHub (the repo is part of the portfolio).

Folder layout:

```
backend/     FastAPI app (data sources, valuation logic, API routes, tests)
frontend/    React app (Vite)
reference/   old code and design screenshots, for reference only; never import from here
CLAUDE.md
PLAN.md
README.md
```

## Data sources (decided)

- **Financial statements: SEC EDGAR** (free, official, fine to show publicly).
  - Ticker → CIK: `https://www.sec.gov/files/company_tickers.json`
  - All reported facts: `https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json` (CIK zero-padded to 10 digits)
  - The SEC **requires a descriptive User-Agent header** (name + email) on every request, read from `SEC_USER_AGENT` in `.env`. Stay under 10 requests per second. Cache responses on disk so we don't re-download.
  - Known pitfalls: companies use different tags for the same item (revenue can be `Revenues`, `RevenueFromContractWithCustomerExcludingAssessedTax`, `SalesRevenueNet`, and others), so try a list of tags in order. Use annual 10-K values (`form` = 10-K, `fp` = FY, a period of about one year), and dedupe by period end date because later filings repeat earlier years. Log which tag each number came from.
- **Share price and beta: Financial Modeling Prep (FMP) free plan**, key in `FMP_API_KEY` in `.env`. The free plan is 250 calls/day, end-of-day data, **personal use only**. Before the site goes public we must switch the price source or get a commercial license. Keep the price source behind one small function so it's easy to swap.
- **Daily price history: Tiingo free plan**, token in `TIINGO_API_KEY` in `.env`. About 5 years of end-of-day prices for all US stocks (FMP's free plan lacks history for many smaller companies). Split-adjusted, cached until the next day. 50 requests/hour, 1,000/day, **internal/personal use only**, like FMP. Lives in `prices.py` next to the FMP code.
- **Earnings dates: SEC EDGAR** filing index (`submissions` JSON). An earnings release is an 8-K that lists Item 2.02; 10-Qs and 10-Ks are dated by filing day. Re-checked daily. Lives in `edgar.py`.
- **Company news: Finnhub free plan**, key in `FINNHUB_API_KEY` in `.env`. About 1 year of history, max 250 articles per request (split a full window and ask again), 60 requests/minute, **personal use only**. Show only headline, source, date and link, never article text. Lives in `news.py`; the "Latest news" section shows the last 30 days.
- **Secrets:** API keys and the User-Agent live in `.env`, which is in `.gitignore`. Commit a `.env.example` with blank values instead. Never put keys in frontend code.

## Finance rules

- Never invent or estimate data silently. If a number is missing, say so in the UI, and show which filing and tag each historical number came from.
- Clearly label every assumption and where its default came from (e.g. "3-year average operating margin").
- Standard DCFs give poor answers for **banks, insurers and REITs**. Detect these (by SIC code from EDGAR) and show a clear warning.
- The UI includes a short note that this is a learning and research tool, not investment advice.

## Design direction

Inspired by **Fey** (screenshots in `reference/design/`). Borrow the
*style*, never their branding, logo, text or assets.

- **Colors: Dallas Mavericks palette** (`reference/design/dallas-mavericks.webp`): royal blue `#0064B1`, navy `#162D50`, silver `#BBC4CA`, black, white. All colors and the font are tokens at the top of `frontend/src/index.css`; change them there, nowhere else. Use a lighter tint of the blue for text and links (`#0064B1` is too dark to read on the background).
- Large headings with a soft blue → silver gradient, used sparingly (one per page).
- Smooth transitions: content fades and slightly blurs in and out instead of jumping.
- Clean numbers: tabular figures, green/red only for up/down.
- Later (not now): a command palette (press a key, type a ticker) and a floating dock for navigation.

### Background (swappable)

- One `<Background />` component; the options and the overlay opacity live in
  `frontend/src/backgrounds.js`. Built so far: `image` (two Mavericks photos) and
  `glows` (near-black navy with a soft spotlight glow). A button in the top bar cycles
  them and the browser remembers the choice. `video` and animated options can come later.
- The photos are not ours to publish: originals stay in `reference/design/`, web-sized
  copies in `frontend/public/backgrounds/` (gitignored). Replace them with licensed
  images before the site goes public.
- No other component should depend on which background is active.
- A dark overlay with adjustable opacity sits between the background and the content,
  so text and numbers stay readable on any background.
- Video backgrounds: muted, looping, paused when `prefers-reduced-motion` is on,
  with a still image fallback.

### Cards (frosted glass)

- Style reference: `reference/design/glassy-dashboard.jpg`.
- Semi-transparent dark fill, backdrop blur, thin subtle border, rounded corners.
  Define it once (a `glass-card` class in the global CSS) and reuse it everywhere.
- Stat cards lift slightly on hover (Motion). Green/red and up/down arrows follow
  the sign of the change.
- Keep text on glass high-contrast; key numbers must stay readable.

Rules: make each feature **work first, polish second**. Respect
`prefers-reduced-motion`. The layout must work on a laptop and a phone.