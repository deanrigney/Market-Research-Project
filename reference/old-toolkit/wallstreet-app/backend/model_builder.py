"""Tool 2 - Model builder: 5-year DCF, valuation, scenarios, sensitivity and risk breakdown,
exported as a live-formula Excel workbook."""
from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import uuid
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import config
from .llm import ANALYST_SYSTEM, LLM
from .providers import Provider, ProviderError

YEARS = 5
OVERRIDABLE = {"growth", "ebit_margin", "tax_rate", "da_pct", "capex_pct", "nwc_pct", "risk_free",
               "beta", "erp", "cost_of_debt", "terminal_growth", "wacc_override"}


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _avg(vals, default):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else default


# ---------------------------------------------------------------------- assumptions
def default_assumptions(fin: list[dict], profile: dict) -> dict:
    hist = fin[-5:]
    last, last3 = hist[-1], hist[-3:]
    revs = [h["revenue"] for h in hist if h["revenue"] > 0]
    cagr = (revs[-1] / revs[0]) ** (1 / (len(revs) - 1)) - 1 if len(revs) >= 2 else 0.05
    cagr = _clip(cagr, -0.05, 0.30)
    fade_to = 0.04 if cagr > 0.04 else cagr
    growth = [cagr + (fade_to - cagr) * i / (YEARS - 1) for i in range(YEARS)]

    def ratio(field):
        return _avg([h[field] / h["revenue"] for h in last3 if h["revenue"]], None)

    taxes = [h["income_tax"] / h["pretax_income"] for h in last3 if h["pretax_income"] > 0]
    price = profile.get("price") or 0
    shares = last["shares_diluted"] or profile.get("shares_outstanding") or 0
    debt = last["total_debt"]
    return {
        "growth": [round(g, 4) for g in growth],
        "ebit_margin": round(_clip(ratio("operating_income") or 0.15, -0.5, 0.8), 4),
        "tax_rate": round(_clip(_avg(taxes, 0.21), 0.0, 0.35), 4),
        "da_pct": round(_clip(ratio("da") or 0.04, 0, 0.5), 4),
        "capex_pct": round(_clip(ratio("capex") or 0.05, 0, 0.5), 4),
        "nwc_pct": 0.05,
        "risk_free": config.RISK_FREE_RATE,
        "beta": round(_clip(profile.get("beta") or 1.0, 0.3, 3.0), 2),
        "erp": config.EQUITY_RISK_PREMIUM,
        "cost_of_debt": round(_clip(last["interest_expense"] / debt, 0.03, 0.12) if debt else 0.055, 4),
        "terminal_growth": config.TERMINAL_GROWTH,
        "wacc_override": None,
        # balance-sheet inputs (not user-overridable; they come from the filings)
        "price": price,
        "shares_mm": shares / 1e6,
        "debt_mm": debt / 1e6,
        "cash_mm": last["cash"] / 1e6,
        "base_revenue_mm": last["revenue"] / 1e6,
    }


def apply_overrides(a: dict, overrides: dict | None) -> dict:
    a = dict(a)
    for k, v in (overrides or {}).items():
        if k not in OVERRIDABLE or v is None or v == "":
            continue
        if k == "growth":
            g = [float(x) for x in v][:YEARS]
            a["growth"] = g + [g[-1]] * (YEARS - len(g)) if g else a["growth"]
        else:
            a[k] = float(v)
    return a


def wacc_of(a: dict) -> float:
    if a.get("wacc_override"):
        return a["wacc_override"]
    ke = a["risk_free"] + a["beta"] * a["erp"]
    eq, debt = a["price"] * a["shares_mm"], a["debt_mm"]
    we = eq / (eq + debt) if eq + debt else 1.0
    return we * ke + (1 - we) * a["cost_of_debt"] * (1 - a["tax_rate"])


# ---------------------------------------------------------------------- valuation
def run_dcf(a: dict, wacc: float | None = None, g_term: float | None = None,
            growth_shift=0.0, margin_shift=0.0) -> dict:
    w = wacc_of(a) if wacc is None else wacc
    g = a["terminal_growth"] if g_term is None else g_term
    m = a["ebit_margin"] + margin_shift
    rows, prev = [], a["base_revenue_mm"]
    for t in range(1, YEARS + 1):
        rev = prev * (1 + a["growth"][t - 1] + growth_shift)
        ebit = rev * m
        nopat = ebit * (1 - a["tax_rate"])
        da, capex, dnwc = rev * a["da_pct"], rev * a["capex_pct"], (rev - prev) * a["nwc_pct"]
        fcf = nopat + da - capex - dnwc
        rows.append({"t": t, "revenue": rev, "ebit": ebit, "nopat": nopat, "da": da, "capex": capex,
                     "dnwc": dnwc, "fcf": fcf, "pv": fcf / (1 + w) ** t})
        prev = rev
    sum_pv = sum(r["pv"] for r in rows)
    tv = rows[-1]["fcf"] * (1 + g) / (w - g) if w > g else 0.0
    pv_tv = tv / (1 + w) ** YEARS
    ev = sum_pv + pv_tv
    equity = ev - a["debt_mm"] + a["cash_mm"]
    price = equity / a["shares_mm"] if a["shares_mm"] else 0.0
    return {"wacc": w, "terminal_growth": g, "rows": rows, "sum_pv": sum_pv, "tv": tv, "pv_tv": pv_tv,
            "ev": ev, "equity": equity, "implied_price": price,
            "upside": price / a["price"] - 1 if a["price"] else 0.0,
            "tv_share": pv_tv / ev if ev else 0.0}


def sensitivity(a: dict, base: dict) -> dict:
    ws = [base["wacc"] + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    gs = [base["terminal_growth"] + d for d in (-0.01, -0.005, 0, 0.005, 0.01)]
    return {"wacc": ws, "growth": gs,
            "grid": [[run_dcf(a, w, g)["implied_price"] for g in gs] for w in ws]}


def scenarios(a: dict) -> list[dict]:
    out = []
    for name, gs, ms, wd in (("Bear", -0.03, -0.02, 0.005), ("Base", 0, 0, 0), ("Bull", 0.03, 0.02, -0.005)):
        r = run_dcf(a, wacc_of(a) + wd, growth_shift=gs, margin_shift=ms)
        out.append({"name": name, "growth_shift": gs, "margin_shift": ms, "wacc": r["wacc"],
                    "implied_price": r["implied_price"], "upside": r["upside"]})
    return out


# ---------------------------------------------------------------------- risks
def quant_risks(fin: list[dict], a: dict, base: dict) -> list[dict]:
    risks, last = [], fin[-1]

    def add(title, cat, sev, detail):
        risks.append({"risk": title, "category": cat, "severity": sev, "detail": detail, "source": "Quantitative"})

    ebitda = last["ebitda"]
    net_debt = last["total_debt"] - last["cash"]
    if ebitda > 0 and net_debt > 0:
        lev = net_debt / ebitda
        if lev > 2:
            add("Leverage", "Balance sheet", "High" if lev > 3.5 else "Medium",
                f"Net debt is {lev:.1f}x EBITDA. Less room to absorb a downturn or fund growth.")
    elif ebitda <= 0:
        add("Negative EBITDA", "Profitability", "High", "The business does not currently generate positive EBITDA.")
    if last["interest_expense"] > 0:
        cov = last["operating_income"] / last["interest_expense"]
        if cov < 6:
            add("Interest coverage", "Balance sheet", "High" if cov < 3 else "Medium",
                f"Operating income covers interest {cov:.1f}x.")
    margins = [h["operating_income"] / h["revenue"] for h in fin if h["revenue"]]
    if len(margins) >= 3 and statistics.pstdev(margins) > 0.04:
        add("Margin volatility", "Profitability", "Medium",
            f"Operating margin ranged {min(margins):.1%} to {max(margins):.1%} over the period. The margin assumption is less reliable.")
    drops = [fin[i]["year"] for i in range(1, len(fin)) if fin[i]["revenue"] < fin[i - 1]["revenue"]]
    if drops:
        add("Revenue declines", "Growth", "High" if len(drops) > 1 else "Medium",
            f"Revenue fell year over year in {', '.join(drops)}.")
    if last["fcf"] < 0:
        add("Negative free cash flow", "Cash flow", "High", "Latest-year free cash flow was negative; the company may need outside funding.")
    if a["growth"][0] > _avg([fin[i]["revenue"] / fin[i - 1]["revenue"] - 1 for i in range(1, len(fin)) if fin[i - 1]["revenue"]], 0) + 0.03:
        add("Aggressive growth assumption", "Model", "Medium", "Year-1 growth is well above the historical average.")
    if base["tv_share"] > 0.75:
        add("Terminal value dependence", "Model", "Medium",
            f"{base['tv_share']:.0%} of enterprise value comes from the terminal value, so the result is very sensitive to WACC and terminal growth.")
    if base["upside"] < -0.2:
        add("Price above base-case value", "Valuation", "Medium",
            f"The market price is {-base['upside']:.0%} above the base-case value. The market is pricing in more than these assumptions.")
    if a["beta"] > 1.4:
        add("High volatility", "Market", "Medium", f"Beta of {a['beta']:.2f}: the stock tends to swing more than the market.")
    if len(fin) >= 2 and fin[0]["shares_diluted"]:
        dil = (fin[-1]["shares_diluted"] / fin[0]["shares_diluted"]) ** (1 / (len(fin) - 1)) - 1
        if dil > 0.02:
            add("Shareholder dilution", "Capital allocation", "Medium", f"Diluted share count grew {dil:.1%} a year.")
    return risks


def ai_risks(llm: LLM, profile: dict, fin: list[dict], base: dict) -> list[dict]:
    if not llm.available:
        return []
    summary = {
        "company": {k: profile.get(k) for k in ("name", "sector", "industry", "description")},
        "financials_mm": [{k: (round(v / 1e6, 1) if isinstance(v, float) else v)
                           for k, v in h.items() if k in ("year", "revenue", "operating_income", "net_income", "fcf", "total_debt", "cash")}
                          for h in fin],
        "dcf": {"implied_price": round(base["implied_price"], 2), "upside": round(base["upside"], 3),
                "wacc": round(base["wacc"], 4), "terminal_value_share": round(base["tv_share"], 3)},
    }
    prompt = ("Identify the main business and investment risks for this company that a quantitative screen would miss "
              "(competition, regulation, concentration, technology, execution, macro).\n\n"
              f"{json.dumps(summary, default=str)}\n\n"
              'Return JSON: {"risks": [4-6 items of {"risk": str, "category": str, "severity": "High"|"Medium"|"Low", "detail": str}]}')
    res = llm.json(ANALYST_SYSTEM, prompt, 1500) or {}
    out = []
    for r in res.get("risks") or []:
        if isinstance(r, dict) and r.get("risk"):
            out.append({"risk": str(r["risk"]), "category": str(r.get("category", "Business")),
                        "severity": r.get("severity") if r.get("severity") in ("High", "Medium", "Low") else "Medium",
                        "detail": str(r.get("detail", "")), "source": "AI"})
    return out


# ---------------------------------------------------------------------- orchestration
def build_model(provider: Provider, llm: LLM, symbol: str, overrides: dict | None = None) -> dict:
    symbol = symbol.strip().upper()
    profile = provider.profile(symbol)
    fin = provider.financials(symbol, 5)
    if len(fin) < 2:
        raise ProviderError("Need at least two years of financial statements to build a model.")
    defaults = default_assumptions(fin, profile)
    a = apply_overrides(defaults, overrides)
    if a["shares_mm"] <= 0:
        raise ProviderError("Share count is unavailable, so a per-share value can't be computed.")
    base = run_dcf(a)
    risks = quant_risks(fin, a, base) + ai_risks(llm, profile, fin, base)
    risks.sort(key=lambda r: {"High": 0, "Medium": 1, "Low": 2}[r["severity"]])
    sens = sensitivity(a, base)
    filename = f"{re.sub(r'[^A-Z0-9.-]', '', symbol)}_model_{dt.date.today():%Y%m%d}_{uuid.uuid4().hex[:6]}.xlsx"
    write_workbook(config.OUTPUT_DIR / filename, profile, fin, a, base, risks, provider.name)
    return {
        "symbol": symbol, "source": provider.name, "is_demo": provider.is_demo, "profile": profile,
        "historicals": fin, "assumptions": a, "defaults": defaults, "valuation": base,
        "scenarios": scenarios(a), "sensitivity": sens, "risks": risks, "file": filename,
        "ai_used": any(r["source"] == "AI" for r in risks),
    }


# ---------------------------------------------------------------------- Excel
FONT = "Arial"
BLUE, GREEN, BLACK = "0000FF", "008000", "000000"
F_IN = Font(name=FONT, color=BLUE)
F_LINK = Font(name=FONT, color=GREEN)
F_CALC = Font(name=FONT, color=BLACK)
F_BOLD = Font(name=FONT, bold=True)
F_TITLE = Font(name=FONT, bold=True, size=14)
F_HDR = Font(name=FONT, bold=True, color="FFFFFF")
FILL_HDR = PatternFill("solid", start_color="1F3A5F")
FILL_KEY = PatternFill("solid", start_color="FFFF00")
FILL_OUT = PatternFill("solid", start_color="E8F0FA")
TOP = Border(top=Side(style="thin"))
USD = '$#,##0;($#,##0);"-"'
USD2 = '$#,##0.00;($#,##0.00);"-"'
PCT = '0.0%;(0.0%);"-"'
MULT = '0.00x'


def _hdr(ws, row, values, start_col=1):
    for i, v in enumerate(values):
        c = ws.cell(row=row, column=start_col + i, value=v)
        c.font, c.fill, c.alignment = F_HDR, FILL_HDR, Alignment(horizontal="center" if i else "left")


def _put(ws, ref, value, font=F_CALC, fmt=None, fill=None, note=None):
    c = ws[ref]
    c.value, c.font = value, font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if note:
        c.comment = Comment(note, "Model")
    return c


def write_workbook(path: Path, profile: dict, fin: list[dict], a: dict, base: dict, risks: list[dict], source: str):
    wb = Workbook()
    src = f"Source: {source}, annual filings, retrieved {dt.date.today():%Y-%m-%d}"

    # ---------------- Assumptions
    A = wb.active
    A.title = "Assumptions"
    A.column_dimensions["A"].width = 38
    A.column_dimensions["B"].width = 14
    for col in "CDEFG":
        A.column_dimensions[col].width = 11
    _put(A, "A1", f"{profile['name']} ({profile['symbol']}) - Key Assumptions", F_TITLE)
    _put(A, "A2", "Blue = input you can change. Black = formula. Yellow = key assumption. $ in millions except per share.",
         Font(name=FONT, italic=True, color="666666"))
    rows = [
        (4, "Current share price ($)", a["price"], USD2, "Market price at time of build. " + src),
        (5, "Diluted shares (mm)", a["shares_mm"], '#,##0.0', "Latest-year weighted average diluted shares. " + src),
        (6, "Total debt ($mm)", a["debt_mm"], USD, "Latest balance sheet. " + src),
        (7, "Cash & short-term investments ($mm)", a["cash_mm"], USD, "Latest balance sheet. " + src),
        (8, "Tax rate", a["tax_rate"], PCT, "Default: 3-yr average effective tax rate, capped 0-35%."),
        (9, "EBIT margin", a["ebit_margin"], PCT, "Default: 3-yr average operating margin."),
        (10, "D&A % of revenue", a["da_pct"], PCT, "Default: 3-yr average."),
        (11, "Capex % of revenue", a["capex_pct"], PCT, "Default: 3-yr average."),
        (12, "Net working capital % of revenue change", a["nwc_pct"], PCT, "Assumption: cash tied up per $ of new revenue."),
        (13, "Risk-free rate", a["risk_free"], PCT, "Assumption: approx. 10-year US Treasury yield. Update to today's rate."),
        (14, "Beta", a["beta"], '0.00', "From market data provider (capped 0.3-3.0)."),
        (15, "Equity risk premium", a["erp"], PCT, "Assumption: long-run US equity risk premium."),
        (17, "Pre-tax cost of debt", a["cost_of_debt"], PCT, "Default: interest expense / total debt, capped 3-12%."),
        (20, "Terminal growth rate", a["terminal_growth"], PCT, "Assumption: long-run nominal growth after year 5."),
    ]
    for r, label, val, fmt, note in rows:
        _put(A, f"A{r}", label)
        key = r in (8, 9, 13, 15, 20)
        _put(A, f"B{r}", val, F_IN, fmt, FILL_KEY if key else None, note)
    _put(A, "A16", "Cost of equity (CAPM)")
    _put(A, "B16", "=B13+B14*B15", fmt=PCT)
    _put(A, "A18", "Equity weight")
    _put(A, "B18", "=IF(B4*B5+B6=0,1,B4*B5/(B4*B5+B6))", fmt=PCT)
    _put(A, "A19", "WACC", F_BOLD)
    if a.get("wacc_override"):
        _put(A, "B19", a["wacc_override"], F_IN, PCT, FILL_KEY, "WACC entered directly in the app, overriding the CAPM build-up above.")
    else:
        _put(A, "B19", "=B18*B16+(1-B18)*B17*(1-B8)", F_BOLD, PCT)
    _put(A, "A22", "Revenue growth by year", F_BOLD)
    last_year = int(fin[-1]["year"]) if str(fin[-1]["year"]).isdigit() else dt.date.today().year - 1
    for i in range(YEARS):
        col = get_column_letter(3 + i)
        _put(A, f"{col}22", f"{last_year + i + 1}E", F_BOLD).alignment = Alignment(horizontal="right")
        _put(A, f"{col}23", a["growth"][i], F_IN, PCT, FILL_KEY,
             "Default: historical revenue CAGR fading toward 4% by year 5." if i == 0 else None)
    _put(A, "A23", "Growth rate")

    # ---------------- Historicals
    H = wb.create_sheet("Historicals")
    H.column_dimensions["A"].width = 30
    _put(H, "A1", f"{profile['name']} - Historical Financials ($mm)", F_TITLE)
    _put(H, "A2", src, Font(name=FONT, italic=True, color="666666"))
    _hdr(H, 4, ["Fiscal year"] + [str(h["year"]) for h in fin])
    hist_rows = [("Revenue", "revenue"), ("Gross profit", "gross_profit"), ("Operating income (EBIT)", "operating_income"),
                 ("D&A", "da"), ("EBITDA", "ebitda"), ("Net income", "net_income"), ("Operating cash flow", "operating_cash_flow"),
                 ("Capital expenditures", "capex"), ("Free cash flow", "fcf"), ("Cash & ST investments", "cash"),
                 ("Total debt", "total_debt"), ("Diluted shares (mm)", "shares_diluted")]
    for i, (label, k) in enumerate(hist_rows):
        r = 5 + i
        _put(H, f"A{r}", label)
        for j, h in enumerate(fin):
            _put(H, f"{get_column_letter(2 + j)}{r}", h[k] / 1e6, F_IN, '#,##0.0' if k == "shares_diluted" else USD)
    n, last_col = len(fin), get_column_letter(1 + len(fin))
    ratio_rows = [("Revenue growth", None), ("Gross margin", 6), ("Operating margin", 7), ("D&A % revenue", 8), ("Capex % revenue", 12)]
    for i, (label, num_row) in enumerate(ratio_rows):
        r = 18 + i
        _put(H, f"A{r}", label, Font(name=FONT, italic=True))
        for j in range(n):
            col = get_column_letter(2 + j)
            if num_row is None:
                if j == 0:
                    continue
                prev = get_column_letter(1 + j)
                f = f"=IF({prev}5=0,0,{col}5/{prev}5-1)"
            else:
                f = f"=IF({col}5=0,0,{col}{num_row}/{col}5)"
            _put(H, f"{col}{r}", f, fmt=PCT)
    for j in range(n):
        H.column_dimensions[get_column_letter(2 + j)].width = 12

    # ---------------- DCF
    D = wb.create_sheet("DCF")
    D.column_dimensions["A"].width = 34
    for col in "BCDEFG":
        D.column_dimensions[col].width = 13
    _put(D, "A1", f"{profile['name']} - Discounted Cash Flow ($mm)", F_TITLE)
    _hdr(D, 4, ["", f"{last_year}A"] + [f"{last_year + i + 1}E" for i in range(YEARS)])
    _put(D, "A5", "Period")
    for i in range(YEARS):
        _put(D, f"{get_column_letter(3 + i)}5", i + 1, F_IN, "0")
    labels = {6: "Revenue", 7: "  Growth", 8: "EBIT", 9: "  Taxes on EBIT", 10: "NOPAT", 11: "  + D&A",
              12: "  - Capex", 13: "  - Increase in NWC", 14: "Unlevered free cash flow", 15: "Discount factor",
              16: "PV of free cash flow"}
    for r, l in labels.items():
        _put(D, f"A{r}", l, F_BOLD if r in (6, 10, 14) else F_CALC)
    _put(D, "B6", f"=Historicals!{last_col}5", F_LINK, USD)
    for i in range(YEARS):
        c, p = get_column_letter(3 + i), get_column_letter(2 + i)
        _put(D, f"{c}6", f"={p}6*(1+Assumptions!{c}23)", fmt=USD)
        _put(D, f"{c}7", f"=Assumptions!{c}23", F_LINK, PCT)
        _put(D, f"{c}8", f"={c}6*Assumptions!$B$9", fmt=USD)
        _put(D, f"{c}9", f"=-{c}8*Assumptions!$B$8", fmt=USD)
        _put(D, f"{c}10", f"={c}8+{c}9", fmt=USD).border = TOP
        _put(D, f"{c}11", f"={c}6*Assumptions!$B$10", fmt=USD)
        _put(D, f"{c}12", f"=-{c}6*Assumptions!$B$11", fmt=USD)
        _put(D, f"{c}13", f"=-({c}6-{p}6)*Assumptions!$B$12", fmt=USD)
        _put(D, f"{c}14", f"=SUM({c}10:{c}13)", F_BOLD, USD).border = TOP
        _put(D, f"{c}15", f"=1/(1+Assumptions!$B$19)^{c}5", fmt='0.000')
        _put(D, f"{c}16", f"={c}14*{c}15", fmt=USD)
    summary = [
        (18, "Sum of PV of free cash flows", "=SUM(C16:G16)", USD),
        (19, "Terminal value (Gordon growth)", "=IF(Assumptions!B19>Assumptions!B20,G14*(1+Assumptions!B20)/(Assumptions!B19-Assumptions!B20),0)", USD),
        (20, "PV of terminal value", "=C19*G15", USD),
        (21, "Enterprise value", "=C18+C20", USD),
        (22, "Less: total debt", "=-Assumptions!B6", USD),
        (23, "Plus: cash", "=Assumptions!B7", USD),
        (24, "Equity value", "=SUM(C21:C23)", USD),
        (25, "Implied value per share ($)", "=IF(Assumptions!B5=0,0,C24/Assumptions!B5)", USD2),
        (26, "Current share price ($)", "=Assumptions!B4", USD2),
        (27, "Upside / (downside)", "=IF(C26=0,0,C25/C26-1)", PCT),
        (28, "Terminal value % of EV", "=IF(C21=0,0,C20/C21)", PCT),
        (29, "Implied EV / last-year EBITDA", f"=IF(Historicals!{last_col}9<=0,0,C21/Historicals!{last_col}9)", MULT),
    ]
    for r, label, f, fmt in summary:
        bold = r in (21, 24, 25, 27)
        _put(D, f"A{r}", label, F_BOLD if bold else F_CALC)
        cross = f.startswith("=Assumptions") or f.startswith("=-Assumptions")
        _put(D, f"C{r}", f, F_LINK if cross else (F_BOLD if bold else F_CALC), fmt, FILL_OUT if r in (25, 27) else None)
    _put(D, "A31", "Terminal value is set to 0 if WACC <= terminal growth (the formula is undefined there).",
         Font(name=FONT, italic=True, color="666666"))

    # ---------------- Sensitivity
    S = wb.create_sheet("Sensitivity")
    S.column_dimensions["A"].width = 16
    _put(S, "A1", "Implied value per share ($): WACC (rows) vs terminal growth (columns)", F_TITLE)
    _put(S, "A3", "WACC \\ g", F_HDR, fill=FILL_HDR)
    deltas = (-0.01, -0.005, 0, 0.005, 0.01)
    for i, d in enumerate(deltas):
        col = get_column_letter(2 + i)
        S.column_dimensions[col].width = 12
        sign = "+" if d >= 0 else "-"
        _put(S, f"{col}3", f"=Assumptions!$B$20{sign}{abs(d)}", F_HDR, PCT, FILL_HDR)
        _put(S, f"A{4 + i}", f"=Assumptions!$B$19{sign}{abs(d)}", F_BOLD, PCT)
    for i in range(5):
        r = 4 + i
        for j in range(5):
            col = get_column_letter(2 + j)
            f = (f"=IF(Assumptions!$B$5=0,0,(SUMPRODUCT(DCF!$C$14:$G$14,1/(1+$A{r})^DCF!$C$5:$G$5)"
                 f"+IF($A{r}>{col}$3,DCF!$G$14*(1+{col}$3)/($A{r}-{col}$3)/(1+$A{r})^DCF!$G$5,0)"
                 f"-Assumptions!$B$6+Assumptions!$B$7)/Assumptions!$B$5)")
            _put(S, f"{col}{r}", f, fmt=USD2)
    S.conditional_formatting.add("B4:F8", ColorScaleRule(start_type="min", start_color="F8696B",
                                                         mid_type="percentile", mid_value=50, mid_color="FFFFFF",
                                                         end_type="max", end_color="63BE7B"))
    _put(S, "A10", "Center cell matches DCF!C25. Free cash flows are held constant; only the discount rate and terminal growth change.",
         Font(name=FONT, italic=True, color="666666"))

    # ---------------- Risks
    R = wb.create_sheet("Risks")
    for col, w in zip("ABCDE", (30, 18, 10, 90, 13)):
        R.column_dimensions[col].width = w
    _put(R, "A1", f"{profile['name']} - Risk Breakdown", F_TITLE)
    _hdr(R, 3, ["Risk", "Category", "Severity", "Detail", "Source"])
    sev_color = {"High": "C00000", "Medium": "C65911", "Low": "548235"}
    for i, rk in enumerate(risks):
        r = 4 + i
        for j, k in enumerate(("risk", "category", "severity", "detail", "source")):
            c = R.cell(row=r, column=1 + j, value=rk[k])
            c.font = Font(name=FONT, bold=(k == "severity"), color=sev_color.get(rk[k], BLACK) if k == "severity" else BLACK)
            c.alignment = Alignment(wrap_text=True, vertical="top")
    if not risks:
        _put(R, "A4", "No quantitative red flags were triggered.")
    _put(R, f"A{6 + len(risks)}", "Quantitative risks are screened from the filings. AI risks are generated from the company "
         "description and financials and should be verified.", Font(name=FONT, italic=True, color="666666"))

    # ---------------- Summary (first tab)
    C = wb.create_sheet("Summary", 0)
    C.column_dimensions["A"].width = 32
    C.column_dimensions["B"].width = 18
    _put(C, "A1", f"{profile['name']} ({profile['symbol']})", F_TITLE)
    _put(C, "A2", f"DCF valuation model, built {dt.date.today():%B %d, %Y}. {src}.", Font(name=FONT, italic=True, color="666666"))
    if "demo" in source.lower():
        _put(C, "A3", "DEMO DATA: every number in this file is synthetic.", Font(name=FONT, bold=True, color="C00000"))
    items = [("Implied value per share", "=DCF!C25", USD2), ("Current share price", "=DCF!C26", USD2),
             ("Upside / (downside)", "=DCF!C27", PCT), ("Enterprise value ($mm)", "=DCF!C21", USD),
             ("Equity value ($mm)", "=DCF!C24", USD), ("WACC", "=Assumptions!B19", PCT),
             ("Terminal growth", "=Assumptions!B20", PCT), ("Terminal value % of EV", "=DCF!C28", PCT)]
    for i, (label, f, fmt) in enumerate(items):
        _put(C, f"A{5 + i}", label, F_BOLD if i < 3 else F_CALC)
        _put(C, f"B{5 + i}", f, F_LINK, fmt, FILL_OUT if i < 3 else None)
    _put(C, "A14", "How to use", F_BOLD)
    for i, line in enumerate(["Change any blue cell on the Assumptions tab; everything else recalculates.",
                              "Yellow cells are the assumptions that move the value most.",
                              "Sensitivity shows value per share across WACC and terminal growth.",
                              "Risks lists red flags from the filings plus qualitative risks."]):
        _put(C, f"A{15 + i}", f"• {line}")

    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
    wb.save(path)
