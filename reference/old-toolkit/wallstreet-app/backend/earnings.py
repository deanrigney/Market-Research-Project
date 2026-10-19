"""Tool 3 - Earnings reviewer: break down an earnings call and test an investment thesis against it."""
from __future__ import annotations

import re

from .llm import ANALYST_SYSTEM, LLM

MAX_CHARS = 180_000  # roughly 45k tokens; long calls are trimmed from the end

POSITIVE = {"strong", "record", "growth", "grew", "exceeded", "beat", "ahead", "raised", "raise", "expanded", "expansion",
            "robust", "confident", "accelerate", "accelerating", "improved", "improvement", "momentum", "outperform",
            "healthy", "solid", "upside", "tailwind", "tailwinds", "exceptional", "ramping", "increase", "increased"}
NEGATIVE = {"decline", "declined", "headwind", "headwinds", "weak", "weaker", "weakness", "softened", "soft", "pressure",
            "challenging", "difficult", "uncertain", "uncertainty", "delay", "delays", "lower", "lowered", "cut", "miss",
            "missed", "slowdown", "slowing", "decrease", "decreased", "competition", "competitive", "cautious", "risk"}
HEDGES = {"uncertain", "uncertainty", "cautious", "hard to say", "not going to quantify", "too early", "we'll see",
          "remains to be seen", "we will share more", "at this time", "can't comment", "cannot comment", "visibility"}
GUIDANCE = ("guidance", "outlook", "we expect", "we now expect", "full year", "full-year", "next quarter",
            "forecast", "anticipate", "target")
STOP = set("the a an and or of to in on for with is are was were be been it its this that we our they their as at by from "
           "will would should can could has have had not but if than then so such into over more most less very also about "
           "company business stock shares i my me".split())


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) > 25]


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z][a-z'-]+", s.lower())


def _tone(s: str) -> int:
    w = _words(s)
    return sum(x in POSITIVE for x in w) - sum(x in NEGATIVE for x in w)


def _split_qa(text: str) -> tuple[str, str]:
    m = re.search(r"question[- ]and[- ]answer|q&a session|open the (?:call|line) for questions|first question", text, re.I)
    return (text[:m.start()], text[m.start():]) if m else (text, "")


def review(llm: LLM, transcript: str, thesis: str, meta: dict) -> dict:
    transcript = transcript.strip()
    truncated = len(transcript) > MAX_CHARS
    transcript = transcript[:MAX_CHARS]
    thesis_points = [t.strip(" -*•\t") for t in re.split(r"\n+", thesis or "") if t.strip(" -*•\t")]
    result = _ai_review(llm, transcript, thesis_points, meta) or _rule_review(transcript, thesis_points)
    result.update({"meta": meta, "truncated": truncated, "word_count": len(transcript.split())})
    if result["mode"] == "rules" and llm.available and llm.last_error:
        result["ai_error"] = llm.last_error
    return result


# ---------------------------------------------------------------------- AI path
def _ai_review(llm: LLM, transcript: str, thesis: list[str], meta: dict) -> dict | None:
    if not llm.available:
        return None
    thesis_block = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(thesis)) or "(none provided)"
    prompt = f"""Below is an earnings call transcript for {meta.get('symbol', 'the company')} {meta.get('label', '')}.

Break down what management ACTUALLY said: separate hard numbers and commitments from optimistic framing, notice what they avoided or hedged, and how the Q&A differed from the prepared remarks. Then test the investor's thesis point by point using only evidence from the transcript.

INVESTOR THESIS:
{thesis_block}

TRANSCRIPT:
<transcript>
{transcript}
</transcript>

Return JSON with exactly these keys:
{{
 "summary": "3-4 sentence plain-English summary",
 "tone": {{"score": number from -1 to 1, "label": "Bullish|Constructive|Mixed|Cautious|Bearish", "explanation": str}},
 "key_numbers": [{{"metric": str, "value": str, "context": str}}],
 "guidance": [{{"item": str, "direction": "Raised|Maintained|Lowered|New|Unclear", "detail": str}}],
 "management_claims": [{{"claim": str, "quote": "short verbatim quote under 25 words", "read": "Backed by numbers|Confident but unquantified|Hedged|Evasive"}}],
 "red_flags": [str],
 "qa_highlights": [{{"question": str, "answer": str, "evasive": bool}}],
 "thesis_check": [{{"point": str, "verdict": "Supports|Challenges|Mixed|Not addressed", "evidence": "short quote or paraphrase", "explanation": str}}],
 "thesis_verdict": {{"label": "Strengthened|Intact|Weakened|Broken|No thesis given", "explanation": str}},
 "follow_up_questions": [str]
}}
Include one thesis_check entry per thesis point, in order. If no thesis was given, return an empty thesis_check list."""
    res = llm.json(ANALYST_SYSTEM, prompt, 6000)
    if not res:
        return None
    res["mode"] = "ai"
    for k in ("key_numbers", "guidance", "management_claims", "red_flags", "qa_highlights", "thesis_check", "follow_up_questions"):
        res[k] = res.get(k) if isinstance(res.get(k), list) else []
    res.setdefault("tone", {"score": 0, "label": "Mixed", "explanation": ""})
    res.setdefault("thesis_verdict", {"label": "No thesis given", "explanation": ""})
    res.setdefault("summary", "")
    return res


# ---------------------------------------------------------------------- rule-based path
def _rule_review(transcript: str, thesis: list[str]) -> dict:
    prepared, qa = _split_qa(transcript)
    sents = _sentences(transcript)
    scores = [_tone(s) for s in sents]
    pos, neg = sum(1 for s in scores if s > 0), sum(1 for s in scores if s < 0)
    score = (pos - neg) / max(1, pos + neg)
    qa_scores = [_tone(s) for s in _sentences(qa)] if qa else []
    pr_scores = [_tone(s) for s in _sentences(prepared)]
    label = ("Bullish" if score > 0.5 else "Constructive" if score > 0.15 else "Mixed" if score > -0.15
             else "Cautious" if score > -0.5 else "Bearish")
    expl = f"{pos} positive vs {neg} negative sentences."
    if qa_scores and pr_scores:
        pr_avg, qa_avg = sum(pr_scores) / len(pr_scores), sum(qa_scores) / len(qa_scores)
        if qa_avg < pr_avg - 0.3:
            expl += " The Q&A was noticeably less upbeat than the prepared remarks."

    numeric = [s for s in sents if re.search(r"\$\s?\d|\d+(\.\d+)?\s?%|\d+\s?(basis points|bps|billion|million)", s, re.I)]
    key_numbers = [{"metric": "", "value": "", "context": s} for s in numeric[:8]]
    guidance = []
    for s in sents:
        low = s.lower()
        if any(g in low for g in GUIDANCE):
            direction = ("Raised" if re.search(r"rais|increas|up from", low) else "Lowered" if re.search(r"lower|reduc|cut", low)
                         else "Maintained" if "reaffirm" in low or "maintain" in low else "Unclear")
            guidance.append({"item": "", "direction": direction, "detail": s})
    hedged = [s for s in sents if any(h in s.lower() for h in HEDGES)]
    red_flags = [s for s in sents if _tone(s) <= -1][:6]

    qa_highlights = []
    if qa:
        blocks = re.split(r"\n\s*\n", qa)
        for i, b in enumerate(blocks):
            if "?" in b and i + 1 < len(blocks):
                ans = blocks[i + 1].strip()
                qa_highlights.append({"question": b.strip()[:400], "answer": ans[:500],
                                      "evasive": any(h in ans.lower() for h in HEDGES)})
        qa_highlights = qa_highlights[:6]

    checks = []
    for point in thesis:
        kws = {w for w in _words(point) if w not in STOP and len(w) > 3}
        ranked = sorted(((len(kws & set(_words(s))), s) for s in sents), key=lambda x: -x[0])
        hits = [s for n, s in ranked if n >= 1][:2]
        if not hits:
            checks.append({"point": point, "verdict": "Not addressed", "evidence": "",
                           "explanation": "No sentences in the call matched this point's key terms."})
            continue
        t = sum(_tone(s) for s in hits)
        neg_point = _tone(point) < 0  # e.g. "margins will compress" is supported by negative evidence
        supports = (t > 0) != neg_point if t != 0 else None
        verdict = "Mixed" if supports is None else ("Supports" if supports else "Challenges")
        checks.append({"point": point, "verdict": verdict, "evidence": " … ".join(hits),
                       "explanation": "Keyword match with tone scoring; read the evidence yourself."})
    tally = {v: sum(c["verdict"] == v for c in checks) for v in ("Supports", "Challenges", "Mixed", "Not addressed")}
    if not checks:
        verdict = {"label": "No thesis given", "explanation": "Add your thesis points to test them against the call."}
    elif tally["Challenges"] > tally["Supports"]:
        verdict = {"label": "Weakened", "explanation": f"{tally['Challenges']} of {len(checks)} points were challenged by the call."}
    else:
        verdict = {"label": "Intact", "explanation": f"{tally['Supports']} supported, {tally['Challenges']} challenged, "
                                                     f"{tally['Not addressed']} not addressed."}

    return {
        "mode": "rules",
        "summary": ("Basic keyword analysis. Add an ANTHROPIC_API_KEY for a full read of what management said, "
                    "what they avoided, and a reasoned thesis check."),
        "tone": {"score": round(score, 2), "label": label, "explanation": expl},
        "key_numbers": key_numbers,
        "guidance": guidance[:8],
        "management_claims": [{"claim": s, "quote": "", "read": "Hedged"} for s in hedged[:6]],
        "red_flags": red_flags,
        "qa_highlights": qa_highlights,
        "thesis_check": checks,
        "thesis_verdict": verdict,
        "follow_up_questions": [f"Management hedged here, worth pressing on: “{s[:160]}”" for s in hedged[:3]],
    }
