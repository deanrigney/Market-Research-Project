"""Backend for the market research site.

Run it with:  uvicorn main:app --reload
"""

from fastapi import FastAPI

app = FastAPI(title="Market Research API")


@app.get("/api/health")
def health():
    """A tiny route the frontend calls to check the backend is running."""
    return {"status": "ok"}
