"""Market-data providers.

Every provider returns the same normalized shapes, so the rest of the app never
cares where the data came from. To add another source (Polygon, Finnhub, Alpha
Vantage, S&P Capital IQ...), subclass `Provider` and register it in `get_provider`.

All money values are raw units of the reporting currency (not millions).
Financials are annual and sorted oldest -> newest.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import random
import time
from typing import Any

import httpx

from . import config


class ProviderError(Exception):
    """A data source failed or doesn't have what we asked for."""


def _num(x: Any, default: float = 0.0) -> float:
    try:
        return float(x) if x is not None and x != "" else default
    except (TypeError, ValueError):
        return default


class _Cache:
    def __init__(self, ttl: int):
        self.ttl = ttl
        self._d: dict = {}

    def get(self, key):
        hit = self._d.get(key)
        if hit and time.time() - hit[0] < self.ttl:
            return hit[1]
        return None

    def set(self, key, value):
        self._d[key] = (time.time(), value)


class Provider:
    name = "base"
    is_demo = False

    def profile(self, symbol: str) -> dict: ...
    def news(self, symbol: str, limit: int = 12) -> list[dict]: ...
    def press_releases(self, symbol: str, limit: int = 10) -> list[dict]: ...
    def analyst(self, symbol: str) -> dict: ...
    def financials(self, symbol: str, years: int = 5) -> list[dict]: ...
    def transcript_list(self, symbol: str) -> list[dict]: ...
    def transcript(self, symbol: str, year: int, quarter: int) -> dict: ...


# --------------------------------------------------------------------------------------
# Financial Modeling Prep  (https://site.financialmodelingprep.com/developer/docs)
# --------------------------------------------------------------------------------------
class FMPProvider(Provider):
    name = "Financial Modeling Prep"
    BASE = "https://financialmodelingprep.com/stable"

    def __init__(self, api_key: str):
        if not api_key:
            raise ProviderError("FMP_API_KEY is not set")
        self.key = api_key
        self.cache = _Cache(config.CACHE_TTL_SECONDS)

    def _get(self, path: str, **params):
        ck = (path, tuple(sorted(params.items())))
        cached = self.cache.get(ck)
        if cached is not None:
            return cached
        try:
            r = httpx.get(f"{self.BASE}/{path}", params={**params, "apikey": self.key}, timeout=25)
        except httpx.HTTPError as e:
            raise ProviderError(f"Network error calling FMP /{path}: {e}") from e
        if r.status_code in (401, 403):
            raise ProviderError(f"FMP refused /{path} (HTTP {r.status_code}). Check the key, or your plan may not include this endpoint.")
        if r.status_code == 402:
            raise ProviderError(f"/{path} requires a paid FMP plan.")
        if r.status_code >= 400:
            raise ProviderError(f"FMP /{path} returned HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        if isinstance(data, dict) and (data.get("Error Message") or data.get("error")):
            raise ProviderError(f"FMP /{path}: {data.get('Error Message') or data.get('error')}")
        self.cache.set(ck, data)
        return data

    def profile(self, symbol):
        data = self._get("profile", symbol=symbol)
        if not data:
            raise ProviderError(f"No company found for '{symbol}'")
        p = data[0]
        price = _num(p.get("price"))
        mcap = _num(p.get("marketCap") or p.get("mktCap"))
        return {
            "symbol": p.get("symbol", symbol),
            "name": p.get("companyName") or symbol,
            "exchange": p.get("exchange") or p.get("exchangeShortName") or "",
            "sector": p.get("sector") or "",
            "industry": p.get("industry") or "",
            "description": p.get("description") or "",
            "website": p.get("website") or "",
            "ceo": p.get("ceo") or "",
            "employees": p.get("fullTimeEmployees") or "",
            "currency": p.get("currency") or "USD",
            "price": price,
            "change_pct": _num(p.get("changePercentage") or p.get("changesPercentage")),
            "market_cap": mcap,
            "beta": _num(p.get("beta"), 1.0),
            "shares_outstanding": mcap / price if price else 0.0,
        }

    @staticmethod
    def _article(a):
        return {
            "title": a.get("title") or "",
            "date": (a.get("publishedDate") or a.get("date") or "")[:16],
            "source": a.get("publisher") or a.get("site") or "",
            "url": a.get("url") or "",
            "summary": (a.get("text") or "")[:400],
        }

    def news(self, symbol, limit=12):
        return [self._article(a) for a in self._get("news/stock", symbols=symbol, limit=limit)[:limit]]

    def press_releases(self, symbol, limit=10):
        return [self._article(a) for a in self._get("news/press-releases", symbols=symbol, limit=limit)[:limit]]

    def analyst(self, symbol):
        out: dict = {"consensus": None, "price_target": None, "recent_actions": []}
        errors = []
        try:
            c = self._get("grades-consensus", symbol=symbol)
            c = c[0] if isinstance(c, list) and c else c
            if c:
                out["consensus"] = {
                    "strong_buy": int(_num(c.get("strongBuy"))),
                    "buy": int(_num(c.get("buy"))),
                    "hold": int(_num(c.get("hold"))),
                    "sell": int(_num(c.get("sell"))),
                    "strong_sell": int(_num(c.get("strongSell"))),
                    "label": c.get("consensus") or "",
                }
        except ProviderError as e:
            errors.append(str(e))
        try:
            t = self._get("price-target-consensus", symbol=symbol)
            t = t[0] if isinstance(t, list) and t else t
            if t:
                out["price_target"] = {
                    "high": _num(t.get("targetHigh")),
                    "low": _num(t.get("targetLow")),
                    "consensus": _num(t.get("targetConsensus")),
                    "median": _num(t.get("targetMedian")),
                }
        except ProviderError as e:
            errors.append(str(e))
        try:
            for g in (self._get("grades", symbol=symbol) or [])[:15]:
                out["recent_actions"].append({
                    "date": (g.get("date") or "")[:10],
                    "firm": g.get("gradingCompany") or "",
                    "action": (g.get("action") or "").lower(),
                    "from": g.get("previousGrade") or "",
                    "to": g.get("newGrade") or "",
                })
        except ProviderError as e:
            errors.append(str(e))
        if errors and not (out["consensus"] or out["price_target"] or out["recent_actions"]):
            raise ProviderError("; ".join(errors))
        return out

    def financials(self, symbol, years=5):
        inc = self._get("income-statement", symbol=symbol, limit=years)
        cf = self._get("cash-flow-statement", symbol=symbol, limit=years)
        bs = self._get("balance-sheet-statement", symbol=symbol, limit=years)
        if not inc:
            raise ProviderError(f"No financial statements for '{symbol}'")

        def key(row):
            return str(row.get("fiscalYear") or row.get("calendarYear") or (row.get("date") or "")[:4])

        cf_by, bs_by = {key(r): r for r in cf or []}, {key(r): r for r in bs or []}
        rows = []
        for i in inc:
            y = key(i)
            c, b = cf_by.get(y, {}), bs_by.get(y, {})
            da = _num(c.get("depreciationAndAmortization") or i.get("depreciationAndAmortization"))
            capex = abs(_num(c.get("capitalExpenditure")))
            ocf = _num(c.get("operatingCashFlow"))
            rows.append({
                "year": y,
                "revenue": _num(i.get("revenue")),
                "gross_profit": _num(i.get("grossProfit")),
                "operating_income": _num(i.get("operatingIncome")),
                "net_income": _num(i.get("netIncome")),
                "ebitda": _num(i.get("ebitda")) or _num(i.get("operatingIncome")) + da,
                "da": da,
                "interest_expense": abs(_num(i.get("interestExpense"))),
                "income_tax": _num(i.get("incomeTaxExpense")),
                "pretax_income": _num(i.get("incomeBeforeTax")),
                "capex": capex,
                "operating_cash_flow": ocf,
                "fcf": _num(c.get("freeCashFlow"), ocf - capex),
                "cash": _num(b.get("cashAndShortTermInvestments") or b.get("cashAndCashEquivalents")),
                "total_debt": _num(b.get("totalDebt")),
                "total_equity": _num(b.get("totalStockholdersEquity")),
                "shares_diluted": _num(i.get("weightedAverageShsOutDil")),
            })
        rows.sort(key=lambda r: r["year"])
        return rows

    def transcript_list(self, symbol):
        data = self._get("earning-call-transcript-dates", symbol=symbol) or []
        out = []
        for d in data[:12]:
            q, y = d.get("quarter") or d.get("period"), d.get("fiscalYear") or d.get("year")
            if q and y:
                out.append({"year": int(y), "quarter": int(str(q).strip("Qq")), "date": (d.get("date") or "")[:10]})
        return out

    def transcript(self, symbol, year, quarter):
        data = self._get("earning-call-transcript", symbol=symbol, year=year, quarter=quarter)
        if not data:
            raise ProviderError(f"No transcript for {symbol} Q{quarter} {year}")
        t = data[0]
        return {"symbol": symbol, "year": year, "quarter": quarter,
                "date": (t.get("date") or "")[:10], "content": t.get("content") or ""}


# --------------------------------------------------------------------------------------
# Demo provider: deterministic synthetic data so the whole app works with no API keys.
# --------------------------------------------------------------------------------------
class DemoProvider(Provider):
    name = "Demo data (synthetic)"
    is_demo = True

    FIRMS = ["Northbridge Capital", "Halcyon Securities", "Meridian Partners", "Carver & Lyle",
             "Bluewater Research", "Ashgrove Markets", "Kestrel Equity", "Tidewell Group"]

    def _rng(self, symbol, salt=""):
        return random.Random(int(hashlib.md5((symbol.upper() + salt).encode()).hexdigest(), 16))

    def _base(self, symbol):
        r = self._rng(symbol)
        return {
            "rev0": r.uniform(4_000, 60_000) * 1e6,
            "growth": r.uniform(0.03, 0.16),
            "gm": r.uniform(0.35, 0.65),
            "om": r.uniform(0.12, 0.30),
            "da": r.uniform(0.03, 0.06),
            "capex": r.uniform(0.04, 0.08),
            "tax": r.uniform(0.18, 0.23),
            "shares": r.uniform(200, 2_000) * 1e6,
            "pe": r.uniform(17, 32),
            "beta": round(r.uniform(0.8, 1.5), 2),
            "debt_x": r.uniform(0.3, 2.2),
            "cash_x": r.uniform(0.05, 0.25),
            "sector": r.choice(["Technology", "Industrials", "Consumer Cyclical", "Healthcare"]),
        }

    def financials(self, symbol, years=5):
        b, r = self._base(symbol), self._rng(symbol, "fin")
        this_year = dt.date.today().year
        rows, rev = [], b["rev0"]
        for k in range(years):
            if k:
                rev *= 1 + b["growth"] + r.uniform(-0.03, 0.03)
            om = b["om"] + r.uniform(-0.02, 0.02)
            ebit = rev * om
            da = rev * b["da"]
            interest = ebit * 0.06 * b["debt_x"] / 2
            pretax = ebit - interest
            tax = pretax * b["tax"]
            capex = rev * (b["capex"] + r.uniform(-0.005, 0.005))
            ocf = (pretax - tax) + da - rev * 0.01
            rows.append({
                "year": str(this_year - years + k), "revenue": rev, "gross_profit": rev * b["gm"],
                "operating_income": ebit, "net_income": pretax - tax, "ebitda": ebit + da, "da": da,
                "interest_expense": interest, "income_tax": tax, "pretax_income": pretax,
                "capex": capex, "operating_cash_flow": ocf, "fcf": ocf - capex,
                "cash": rev * b["cash_x"], "total_debt": (ebit + da) * b["debt_x"],
                "total_equity": rev * 0.5, "shares_diluted": b["shares"] * (1 + 0.005 * k),
            })
        return rows

    def profile(self, symbol):
        b = self._base(symbol)
        last = self.financials(symbol)[-1]
        price = round(last["net_income"] * b["pe"] / last["shares_diluted"], 2)
        return {
            "symbol": symbol.upper(), "name": f"{symbol.upper()} Holdings (demo)", "exchange": "DEMO",
            "sector": b["sector"], "industry": "Diversified", "website": "", "ceo": "Jordan Avery",
            "employees": int(last["revenue"] / 450_000),
            "description": (f"{symbol.upper()} Holdings is a synthetic company generated for demo purposes. "
                            "Every number on this page is made up. Add an FMP_API_KEY to load real data."),
            "currency": "USD", "price": price, "change_pct": round(self._rng(symbol, "chg").uniform(-2.5, 2.5), 2),
            "market_cap": price * last["shares_diluted"], "beta": b["beta"],
            "shares_outstanding": last["shares_diluted"],
        }

    def news(self, symbol, limit=12):
        r, s = self._rng(symbol, "news"), symbol.upper()
        heads = [
            f"{s} beats quarterly estimates as margins expand", f"Analysts weigh {s}'s guidance after earnings call",
            f"{s} announces $2B share repurchase program", f"Supply-chain costs pressure {s} outlook",
            f"{s} expands partnership to accelerate AI product roadmap", f"Short interest in {s} climbs to six-month high",
            f"{s} CFO to present at upcoming industry conference", f"Regulators open inquiry into {s} pricing practices",
            f"{s} unveils new product line aimed at enterprise customers", f"Is {s} stock a buy after the recent pullback?",
            f"{s} completes acquisition of smaller rival", f"{s} raises full-year revenue forecast",
        ]
        today = dt.date.today()
        return [{"title": h, "date": str(today - dt.timedelta(days=i * 3 + r.randint(0, 2))),
                 "source": "Demo Wire", "url": "", "summary": "Synthetic headline for demo mode."}
                for i, h in enumerate(heads[:limit])]

    def press_releases(self, symbol, limit=10):
        s, today = symbol.upper(), dt.date.today()
        items = [f"{s} Reports Second Quarter Results", f"{s} Declares Quarterly Dividend",
                 f"{s} Announces Date of Upcoming Earnings Call", f"{s} Appoints New Chief Technology Officer",
                 f"{s} Announces Share Repurchase Authorization"]
        return [{"title": t, "date": str(today - dt.timedelta(days=7 + i * 11)), "source": s,
                 "url": "", "summary": "Synthetic announcement for demo mode."} for i, t in enumerate(items[:limit])]

    def analyst(self, symbol):
        r, price = self._rng(symbol, "an"), self.profile(symbol)["price"]
        today = dt.date.today()
        grades = ["Buy", "Outperform", "Overweight", "Hold", "Neutral", "Underperform"]
        actions = []
        for i in range(8):
            frm, to = r.choice(grades), r.choice(grades)
            act = "maintain" if frm == to else ("upgrade" if grades.index(to) < grades.index(frm) else "downgrade")
            actions.append({"date": str(today - dt.timedelta(days=i * 9 + 2)), "firm": self.FIRMS[i],
                            "action": act, "from": frm, "to": to})
        sb, b, h, s, ss = r.randint(3, 12), r.randint(5, 18), r.randint(3, 12), r.randint(0, 4), r.randint(0, 2)
        return {
            "consensus": {"strong_buy": sb, "buy": b, "hold": h, "sell": s, "strong_sell": ss,
                          "label": "Buy" if sb + b > h + s + ss else "Hold"},
            "price_target": {"high": round(price * r.uniform(1.3, 1.6), 2), "low": round(price * r.uniform(0.7, 0.9), 2),
                             "consensus": round(price * r.uniform(1.0, 1.25), 2), "median": round(price * r.uniform(1.0, 1.22), 2)},
            "recent_actions": actions,
        }

    def transcript_list(self, symbol):
        today = dt.date.today()
        q, y = (today.month - 1) // 3, today.year
        out = []
        for _ in range(4):
            if q == 0:
                q, y = 4, y - 1
            out.append({"year": y, "quarter": q, "date": ""})
            q -= 1
        return out

    def transcript(self, symbol, year, quarter):
        s, fin = symbol.upper(), self.financials(symbol)[-1]
        rev_q = fin["revenue"] / 4 / 1e9
        text = f"""Operator: Good afternoon and welcome to the {s} Holdings Q{quarter} {year} earnings conference call. (Synthetic demo transcript.)

Jordan Avery, CEO: Thank you all for joining. We delivered a strong quarter. Revenue was ${rev_q:.2f} billion, up 11% year over year, and ahead of the high end of our guidance. Demand from enterprise customers remained robust, and our new AI product line is ramping faster than we expected. We signed a record number of multi-year contracts this quarter.

Jordan Avery, CEO: Gross margin expanded 120 basis points to 54%, driven by pricing discipline and a favorable mix shift toward software. We continue to invest in the business while staying disciplined on costs.

Priya Shah, CFO: Operating margin was 24%, up from 22% a year ago. Free cash flow was strong at $1.1 billion, and we returned $600 million to shareholders through buybacks and dividends. We ended the quarter with $4.2 billion in cash.

Priya Shah, CFO: Turning to guidance. For the full year we now expect revenue growth of 9% to 11%, raised from 8% to 10% previously. We expect operating margin of approximately 23% to 24%. We do expect some headwinds from foreign exchange and elevated freight costs in the next quarter, and we remain cautious about consumer demand in Europe, which softened late in the quarter.

Priya Shah, CFO: Capital expenditures will be somewhat higher next year as we build out data center capacity to support AI demand.

Operator: We will now begin the question-and-answer session.

Analyst, Northbridge Capital: Thanks. Can you talk about the durability of the AI demand and whether you are seeing any pull-forward?

Jordan Avery, CEO: Great question. We are not seeing pull-forward. Pipeline coverage is at an all-time high and customers are expanding deployments. We feel very confident in the trajectory.

Analyst, Halcyon Securities: On Europe, how much of a headwind should we model, and is pricing holding up?

Priya Shah, CFO: It is hard to say precisely. The environment is uncertain, and we have seen some customers delay purchase decisions. We are not going to quantify it today, but it is reflected in our guidance range. Pricing has generally held, though competition has intensified in the mid-market.

Analyst, Meridian Partners: Can you give us a sense of how the margin expansion splits between pricing and mix?

Jordan Avery, CEO: We will share more detail at our investor day. Broadly, both contributed, and we expect continued operating leverage over time.

Operator: That concludes today's call. Thank you for participating."""
        return {"symbol": s, "year": year, "quarter": quarter, "date": "", "content": text}


def get_provider() -> Provider:
    choice = config.DATA_PROVIDER
    if choice == "demo" or (choice == "auto" and not config.FMP_API_KEY):
        return DemoProvider()
    return FMPProvider(config.FMP_API_KEY)
