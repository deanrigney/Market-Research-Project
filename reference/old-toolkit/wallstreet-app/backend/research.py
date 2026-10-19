"""Tool 1 - Market research: news, analyst ratings and company announcements for any ticker."""
from __future__ import annotations

import datetime as dt
import json

from .llm import ANALYST_SYSTEM, LLM
from .providers import Provider, ProviderError


def _days_ago(date_str: str) -> int | None:
    try:
        return (dt.date.today() - dt.date.fromisoformat(date_str[:10])).days
    except ValueError:
        return None


def build_research(provider: Provider, llm: LLM, symbol: str) -> dict:
    symbol = symbol.strip().upper()
    out: dict = {"symbol": symbol, "source": provider.name, "is_demo": provider.is_demo, "errors": {}}

    def section(name, fn):
        try:
            out[name] = fn()
        except ProviderError as e:
            out[name] = None
            out["errors"][name] = str(e)

    section("profile", lambda: provider.profile(symbol))
    if out["profile"] is None:
        raise ProviderError(out["errors"].get("profile", f"Couldn't find '{symbol}'"))
    section("analyst", lambda: provider.analyst(symbol))
    section("news", lambda: provider.news(symbol, 12))
    section("announcements", lambda: provider.press_releases(symbol, 10))

    out["derived"] = _derive(out)
    out["brief"] = _ai_brief(llm, out) or _rule_brief(out)
    return out


def _derive(r: dict) -> dict:
    d: dict = {}
    price = (r.get("profile") or {}).get("price") or 0
    an = r.get("analyst") or {}
    pt = an.get("price_target") or {}
    if price and pt.get("consensus"):
        d["upside_to_consensus"] = pt["consensus"] / price - 1
    c = an.get("consensus") or {}
    total = sum(c.get(k, 0) for k in ("strong_buy", "buy", "hold", "sell", "strong_sell"))
    if total:
        d["ratings_total"] = total
        d["pct_buy"] = (c.get("strong_buy", 0) + c.get("buy", 0)) / total
        d["pct_sell"] = (c.get("sell", 0) + c.get("strong_sell", 0)) / total
    recent = [a for a in an.get("recent_actions") or [] if (_days_ago(a["date"]) or 999) <= 90]
    d["upgrades_90d"] = sum(1 for a in recent if "up" in a["action"])
    d["downgrades_90d"] = sum(1 for a in recent if "down" in a["action"])
    d["news_7d"] = sum(1 for n in r.get("news") or [] if (_days_ago(n["date"]) or 999) <= 7)
    return d


def _rule_brief(r: dict) -> dict:
    d, p = r["derived"], r["profile"]
    pts = []
    if "pct_buy" in d:
        lean = "Buy" if d["pct_buy"] >= 0.5 else ("Sell" if d["pct_sell"] >= 0.3 else "Hold")
        pts.append(f"Analysts lean {lean}: {d['pct_buy']:.0%} of {d['ratings_total']} rate it Buy or Strong Buy, "
                   f"{d['pct_sell']:.0%} Sell.")
    if "upside_to_consensus" in d:
        pts.append(f"The consensus price target of ${r['analyst']['price_target']['consensus']:,.2f} implies "
                   f"{d['upside_to_consensus']:+.1%} from ${p['price']:,.2f}.")
    if d["upgrades_90d"] or d["downgrades_90d"]:
        pts.append(f"Rating changes in the last 90 days: {d['upgrades_90d']} upgrade(s), {d['downgrades_90d']} downgrade(s).")
    if r.get("news"):
        pts.append(f"{d['news_7d']} news item(s) in the past week. Latest: “{r['news'][0]['title']}”.")
    if r.get("announcements"):
        pts.append(f"Latest company announcement: “{r['announcements'][0]['title']}” ({r['announcements'][0]['date'][:10]}).")
    return {"mode": "rules", "headline": f"{p['name']} at a glance", "takeaways": pts,
            "bull_points": [], "bear_points": [], "watch_list": []}


def _ai_brief(llm: LLM, r: dict) -> dict | None:
    if not llm.available:
        return None
    payload = {
        "company": {k: r["profile"].get(k) for k in ("name", "symbol", "sector", "industry", "price", "market_cap")},
        "analyst": r.get("analyst"),
        "derived": r.get("derived"),
        "news": [{k: n[k] for k in ("date", "title", "summary", "source")} for n in r.get("news") or []],
        "announcements": [{k: a[k] for k in ("date", "title", "summary")} for a in r.get("announcements") or []],
    }
    prompt = (
        "Here is the latest market data for a stock. Write a research brief.\n\n"
        f"{json.dumps(payload, default=str)}\n\n"
        'Return JSON: {"headline": str (one line), "takeaways": [3-5 str, most important first], '
        '"bull_points": [2-4 str], "bear_points": [2-4 str], "watch_list": [2-4 str: upcoming catalysts or open questions]}'
    )
    res = llm.json(ANALYST_SYSTEM, prompt, 2000)
    if not res:
        return None
    res["mode"] = "ai"
    for k in ("takeaways", "bull_points", "bear_points", "watch_list"):
        res[k] = [str(x) for x in res.get(k) or []]
    res["headline"] = str(res.get("headline") or "")
    return res
