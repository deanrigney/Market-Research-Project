"""FastAPI server: JSON API under /api, and the frontend served from /."""
from __future__ import annotations

import re

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, earnings, model_builder, research
from .llm import LLM
from .providers import ProviderError, get_provider

app = FastAPI(title="Wall Street Toolkit")
llm = LLM()
_SYMBOL = re.compile(r"^[A-Za-z0-9.\-^]{1,12}$")


def _provider():
    try:
        return get_provider()
    except ProviderError as e:
        raise HTTPException(500, str(e))


def _check(symbol: str) -> str:
    symbol = symbol.strip().upper()
    if not _SYMBOL.match(symbol):
        raise HTTPException(400, "Enter a valid ticker symbol, like AAPL or BRK.B.")
    return symbol


@app.get("/api/status")
def status():
    p = _provider()
    return {"data_source": p.name, "is_demo": p.is_demo, "ai_enabled": llm.available,
            "ai_model": config.ANTHROPIC_MODEL if llm.available else None}


@app.get("/api/research/{symbol}")
def get_research(symbol: str):
    try:
        return research.build_research(_provider(), llm, _check(symbol))
    except ProviderError as e:
        raise HTTPException(404, str(e))


class ModelRequest(BaseModel):
    symbol: str
    overrides: dict | None = None


@app.post("/api/model")
def post_model(req: ModelRequest):
    try:
        return model_builder.build_model(_provider(), llm, _check(req.symbol), req.overrides)
    except ProviderError as e:
        raise HTTPException(404, str(e))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, f"Invalid assumption: {e}")


@app.get("/api/model/download/{filename}")
def download(filename: str):
    if not re.fullmatch(r"[A-Za-z0-9._-]+\.xlsx", filename):
        raise HTTPException(400, "Bad file name")
    path = config.OUTPUT_DIR / filename
    if not path.exists():
        raise HTTPException(404, "File not found. Rebuild the model.")
    return FileResponse(path, filename=filename,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/earnings/transcripts/{symbol}")
def list_transcripts(symbol: str):
    try:
        return {"symbol": _check(symbol), "transcripts": _provider().transcript_list(_check(symbol))}
    except ProviderError as e:
        return {"symbol": symbol.upper(), "transcripts": [], "error": str(e)}


class EarningsRequest(BaseModel):
    symbol: str = ""
    year: int | None = None
    quarter: int | None = Field(None, ge=1, le=4)
    transcript_text: str = ""
    thesis: str = ""


@app.post("/api/earnings/review")
def post_review(req: EarningsRequest):
    text, meta = req.transcript_text.strip(), {"symbol": req.symbol.strip().upper(), "label": "", "source": "Pasted text"}
    if not text:
        if not (req.symbol and req.year and req.quarter):
            raise HTTPException(400, "Pick a ticker and quarter, or paste a transcript.")
        p = _provider()
        try:
            t = p.transcript(_check(req.symbol), req.year, req.quarter)
        except ProviderError as e:
            raise HTTPException(404, str(e))
        text = t["content"]
        meta.update(label=f"Q{req.quarter} {req.year}", date=t.get("date", ""), source=p.name, is_demo=p.is_demo)
    if len(text) < 200:
        raise HTTPException(400, "That transcript is too short to analyze.")
    return earnings.review(llm, text, req.thesis, meta)


@app.get("/")
def index():
    return FileResponse(config.FRONTEND_DIR / "index.html")


app.mount("/", StaticFiles(directory=config.FRONTEND_DIR), name="frontend")
