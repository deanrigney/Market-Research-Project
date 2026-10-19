# Market Research

A market research website I'm building while learning to code and learning valuation. Each asset will get its own page with a price chart, news, key stats and analysis tools. The first piece is the **Model Builder**, a DCF valuation tool that uses SEC EDGAR filings and shows how every number was built. See `PLAN.md` for the roadmap.

> This is a learning and research tool, not investment advice.

## Tech

- **Backend:** Python + FastAPI (`backend/`)
- **Frontend:** React + Vite + Tailwind CSS + Motion (`frontend/`)

## Run it locally

You need Python 3.11+ and Node 20+. Run the backend and frontend in two separate terminals.

**1. Backend** (first time only: create the virtual environment and install packages)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Then, every time:

```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload
```

The API runs at http://localhost:8000. Check it at http://localhost:8000/api/health.

**2. Frontend** (first time only: `npm install`)

```bash
cd frontend
npm run dev
```

Open http://localhost:5173. You should see "Backend: ok".

**3. Secrets.** Copy `.env.example` to `.env` and fill in your values. `.env` is never committed.
