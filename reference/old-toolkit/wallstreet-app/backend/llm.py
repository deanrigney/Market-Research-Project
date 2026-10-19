"""Optional AI layer (Anthropic Claude API). Every caller has a rule-based fallback,
so the app keeps working when no ANTHROPIC_API_KEY is set or a call fails."""
from __future__ import annotations

import json
import re

from . import config


class LLM:
    def __init__(self):
        self.client = None
        self.last_error: str | None = None
        if config.ANTHROPIC_API_KEY:
            import anthropic
            self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)

    @property
    def available(self) -> bool:
        return self.client is not None

    def json(self, system: str, prompt: str, max_tokens: int = 4000) -> dict | None:
        """Ask the model for a JSON object. Returns None if unavailable or the reply can't be parsed."""
        if not self.client:
            return None
        try:
            msg = self.client.messages.create(
                model=config.ANTHROPIC_MODEL,
                max_tokens=max_tokens,
                system=system + "\n\nRespond with a single valid JSON object and nothing else.",
                messages=[{"role": "user", "content": prompt}],
            )
        except Exception as e:  # network, auth, rate limit...
            self.last_error = f"{type(e).__name__}: {e}"
            return None
        text = "".join(getattr(b, "text", "") for b in msg.content)
        parsed = _extract_json(text)
        if parsed is None:
            self.last_error = "The AI reply was not valid JSON."
        return parsed


def _extract_json(text: str) -> dict | None:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None


ANALYST_SYSTEM = (
    "You are a buy-side equity research analyst. Be specific, skeptical and concise. "
    "Use only the data you are given; never invent figures, quotes, dates or events. "
    "If the data does not support a conclusion, say so."
)
