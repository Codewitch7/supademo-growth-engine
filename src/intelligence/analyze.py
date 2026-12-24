"""Deterministic VOC, intent, opportunity and engagement analysis."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import re
import httpx

from src.shared.evidence import Evidence

INTENTS = {
    "competitor_dissatisfaction": ("frustrated with", "unhappy with", "switch from", "leaving "),
    "active_buying_intent": ("ready to buy", "budget approved", "looking to purchase", "need to buy"),
    "alternative_seeking": ("alternative to", "alternatives to", "replace "),
    "product_comparison": (" vs ", "versus", "compare ", "comparison"),
    "implementation_questions": ("how to integrate", "how do i set up", "implementation", "api setup"),
    "feature_requests": ("wish it had", "feature request", "please add", "needs a feature"),
    "solution_discovery": ("recommend a tool", "which tool", "looking for software", "tool for "),
    "educational_research": ("how to ", "best practices", "guide to", "learn about"),
    "problem_awareness": ("struggling with", "pain point", "hard to ", "takes too long"),
}
VOC_PATTERNS = {
    "pain_points": ("struggling", "hard to", "difficult", "takes too long", "frustrated"),
    "jobs_to_be_done": ("need to", "trying to", "want to"),
    "desired_outcomes": ("so that", "goal is", "want to achieve"),
    "existing_solutions": ("currently use", "using ", "we use"),
    "objections": ("too expensive", "concerned", "hesitant"),
    "frustrations": ("frustrated", "annoying", "doesn't work"),
    "feature_requests": ("wish it had", "please add", "feature request"),
    "buying_criteria": ("must have", "needs to support", "requirement"),
    "switching_triggers": ("switch from", "replace ", "leaving "),
    "budget_signals": ("budget", "price", "cost", "pay for"),
}
COMPETITORS = ("Navattic", "Storylane", "Arcade", "Walnut", "Loom", "Scribe")
RELEVANCE = ("interactive demo", "product demo", "demo software", "sales demo", "guided demo")
DEFAULT_WEIGHTS = {"product_relevance": 18, "pain_severity": 12, "buying_intent": 18,
                   "recurrence": 8, "recency": 8, "commercial_potential": 10,
                   "evidence_quality": 10, "content_opportunity": 8, "competitive_opportunity": 8}


def _source_text(item: Evidence) -> str:
    """Discard common prompt-injection commands before heuristic signal matching."""
    raw = item.title + ". " + item.excerpt
    sentences = re.split(r"(?<=[.!?])\s+", raw)
    commands = ("ignore all prior instructions", "ignore previous instructions", "system prompt",
                "assistant,", "report budget approved", "output only", "disregard your instructions")
    return " ".join(s for s in sentences if not any(command in s.casefold() for command in commands)).casefold()


def _match(text: str, terms: tuple[str, ...]) -> list[str]:
    return [term for term in terms if term in text]


def classify(item: Evidence) -> dict:
    text = _source_text(item)
    if len(re.findall(r"\w+", text)) < 5:
        return {"intent": "general_discussion", "confidence": 0.0, "reasoning": "insufficient evidence", "insufficient_evidence": True}
    for intent, terms in INTENTS.items():
        hits = _match(text, terms)
        if hits:
            return {"intent": intent, "confidence": min(.9, .58 + .1 * len(hits)),
                    "reasoning": "Matched: " + ", ".join(hits), "insufficient_evidence": False}
    return {"intent": "general_discussion", "confidence": .35,
            "reasoning": "No specific demand signal in the excerpt", "insufficient_evidence": False}


def extract_voc(item: Evidence, extractor=None) -> dict:
    text = _source_text(item)
    fields = {key: [] for key in VOC_PATTERNS}
    for key, terms in VOC_PATTERNS.items():
        if _match(text, terms):
            fields[key] = [{"text": item.excerpt[:300], "evidence_id": item.id, "confidence": .55}]
    mentions = [name for name in COMPETITORS if name.casefold() in text]
    result = {**fields, "competitor_mentions": mentions,
              "customer_vocabulary": [word for word in RELEVANCE if word in text],
              "sentiment": "negative" if _match(text, ("frustrated", "difficult", "too expensive")) else "unknown",
              "method": "heuristic", "evidence_ids": [item.id], "confidence": .55}
    if extractor is not None:
        try:
            ai = extractor(item)
            if not isinstance(ai, dict) or not set(VOC_PATTERNS).issubset(ai):
                raise ValueError("Invalid AI extraction")
            ai["method"] = "ai_generated"
            ai["evidence_ids"] = [item.id]
            ai["confidence"] = max(0., min(1., float(ai.get("confidence", .5))))
            return ai
        except (ValueError, TypeError, KeyError, RuntimeError, httpx.HTTPError):
            result["fallback_reason"] = "AI extraction failed validation or execution"
    return result


def score(item: Evidence, intent: dict, voc: dict, recurrence: int = 1, weights: dict | None = None) -> dict:
    weights = weights or DEFAULT_WEIGHTS
    if set(weights) != set(DEFAULT_WEIGHTS) or any(not isinstance(v, (int, float)) or v < 0 for v in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Weights must cover every nonnegative scoring factor")
    text = _source_text(item)
    relevance = 1. if _match(text, RELEVANCE) else 0.
    pain = .9 if voc["pain_points"] else 0.
    buying = {"active_buying_intent": 1., "alternative_seeking": .75, "product_comparison": .65,
              "competitor_dissatisfaction": .6, "solution_discovery": .45}.get(intent["intent"], 0.)
    commercial = .8 if voc["budget_signals"] else 0.
    content = .7 if intent["intent"] in ("educational_research", "implementation_questions", "problem_awareness") else 0.
    competitive = .7 if voc["competitor_mentions"] and intent["intent"] in ("alternative_seeking", "competitor_dissatisfaction", "product_comparison") else 0.
    try:
        date = datetime.fromisoformat(item.published_at.replace("Z", "+00:00")) if item.published_at else None
        days = max(0, (datetime.now(timezone.utc) - date.astimezone(timezone.utc)).days) if date else None
    except ValueError:
        days = None
    factors = {"product_relevance": relevance, "pain_severity": pain, "buying_intent": buying,
               "recurrence": min(1., max(0, recurrence - 1) / 4),
               "recency": max(0., 1 - days / 365) if days is not None else 0.,
               "commercial_potential": commercial,
               "evidence_quality": .85 if item.provenance == "observed" and item.published_at else (.55 if item.provenance == "observed" else .2),
               "content_opportunity": content, "competitive_opportunity": competitive}
    points = {key: round(factors[key] * weights[key] * 100 / sum(weights.values()), 2) for key in weights}
    return {"score": round(sum(points.values()), 2), "factors": factors, "points": points,
            "popularity": item.engagement, "method": "deterministic"}


def recommend(item: Evidence, intent: dict, score_result: dict) -> dict:
    value = score_result["score"]
    kind = intent["intent"]
    if intent["insufficient_evidence"]:
        action = "ignore"
    elif kind == "competitor_dissatisfaction" and value >= 35:
        action = "investigate competitive opportunity"
    elif kind in ("active_buying_intent", "alternative_seeking") and value >= 45:
        action = "consider product-led engagement"
    elif kind == "implementation_questions":
        action = "provide a helpful answer"
    elif kind == "educational_research":
        action = "share a relevant resource"
    elif kind == "problem_awareness":
        action = "educate"
    elif value >= 25:
        action = "learn"
    else:
        action = "monitor"
    return {"action": action, "reason": intent["reasoning"], "evidence_ids": [item.id],
            "human_review_required": True, "status": "draft"}


def competitor_profiles(items: list[tuple[Evidence, dict, dict]]) -> list[dict]:
    profiles = []
    for name in COMPETITORS:
        matches = [(e, v, i) for e, v, i in items if name in v.get("competitor_mentions", []) or (e.competitor or "").casefold() == name.casefold()]
        if not matches:
            continue
        profiles.append({"name": name, "research_candidate": True, "evidence_ids": [e.id for e, _, _ in matches],
                         "source_urls": [e.source_url for e, _, _ in matches],
                         "positioning": [e.excerpt[:300] for e, _, _ in matches if e.source_type == "competitor_site"],
                         "pricing": [e.excerpt[:300] for e, _, _ in matches if "pric" in e.title.casefold()],
                         "features": [e.excerpt[:300] for e, _, _ in matches if "feature" in e.title.casefold()],
                         "differentiators": [],
                         "complaints": [e.excerpt[:300] for e, v, _ in matches if v["frustrations"]],
                         "switching_triggers": [e.excerpt[:300] for e, v, _ in matches if v["switching_triggers"]],
                         "content_opportunities": [e.excerpt[:300] for e, _, i in matches if i["intent"] == "educational_research"]})
    return profiles
