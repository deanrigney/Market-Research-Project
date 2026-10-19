# Wall Street Toolkit

A local web app with three tools:

1. **Market Research**: give it a ticker and it pulls the latest news, analyst ratings (consensus, price targets, recent upgrades/downgrades) and company announcements, plus a short brief.
2. **Model Builder**: give it a ticker and it builds a 5-year DCF model, estimates value per share, runs bull/base/bear scenarios and a WACC × terminal-growth sensitivity grid, breaks down the risks, and exports everything as an Excel workbook with live formulas.
3. **Earnings Reviewer**: pick an earnings call (or paste a transcript) and your thesis. It breaks down what management actually said (numbers vs. hedges, guidance, Q&A dodges) and checks each thesis point against the call.

Backend: Python (FastAPI). Frontend: plain JavaScript, HTML and CSS (no build step).

## Run it

You need Python 3.10 or newer.

- **Mac / Linux:** `./run.sh`
- **Windows:** double-click `run.bat`

Then open http://localhost:8000. The first run creates a virtual environment and installs dependencies.

With no keys it runs in **demo mode** on synthetic data, so you can try every feature right away.

## Add your API keys

Edit `.env` (created from `.env.example` on first run) and restart:

| Key | What it turns on | Where to get it |
|---|---|---|
| `FMP_API_KEY` | Real market data: profiles, financial statements, news, press releases, analyst ratings, price targets, earnings call transcripts | financialmodelingprep.com |
| `ANTHROPIC_API_KEY` | AI research briefs (bull/bear/watch list), qualitative risks in the model, and the full earnings-call breakdown and thesis check | console.anthropic.com |

Without the Anthropic key, the app uses rule-based analysis (keyword tone scoring and matching). It works, but the AI version is much better at telling "confident but unquantified" from "backed by numbers" and at judging the thesis.

Note: on Financial Modeling Prep, analyst grades and earnings-call transcripts need a paid plan. If an endpoint isn't on your plan, that section shows as unavailable and the rest still works. You can always paste a transcript yourself.

## The Excel model

Tabs: **Summary**, **Assumptions**, **Historicals**, **DCF**, **Sensitivity**, **Risks**.

- Blue cells are inputs, black are formulas, green link across sheets, yellow are the key assumptions.
- Change anything on the Assumptions tab and the whole model recalculates in Excel.
- Default assumptions come from the company's history (3-year average margins, revenue CAGR fading to 4%, CAPM cost of equity). Each one has a cell comment saying where it came from.

## Project layout

```
backend/
  main.py           API routes, serves the frontend
  providers.py      Data sources (FMP + demo). Add new APIs here.
  research.py       Tool 1
  model_builder.py  Tool 2 + Excel writer
  earnings.py       Tool 3
  llm.py            Optional Claude API calls
  config.py         Settings from .env
frontend/           index.html, app.js, styles.css
output/             Generated Excel models
```

## Adding another data API

Subclass `Provider` in `backend/providers.py`, implement the methods (`profile`, `news`, `press_releases`, `analyst`, `financials`, `transcript_list`, `transcript`) returning the same dict shapes, and return it from `get_provider()`. Nothing else needs to change.

## Disclaimer

This is a research aid, not investment advice. Models depend entirely on their assumptions; check the inputs and the source data before relying on any output.
