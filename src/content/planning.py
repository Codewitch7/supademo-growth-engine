"""Evidence-backed content briefs and human-review editorial queue."""
from __future__ import annotations

from datetime import date, timedelta

DEFAULT_WEIGHTS = {"demand_proxy": 55, "visibility_gap": 20, "independent_evidence": 15, "commercial_fit": 10}
CHANNELS = ("Organic search", "LinkedIn", "Reddit", "Newsletter", "Product and website", "Sales enablement", "Customer onboarding")


def format_for(opportunity: dict) -> str:
    topic, stage = opportunity["topic"], opportunity["stage"]
    if topic == "comparisons and alternatives":
        return "alternatives page" if "alternative" in opportunity["question"].lower() else "comparison"
    if topic == "pricing and procurement":
        return "calculator"
    if topic == "onboarding":
        return "onboarding resource"
    if stage == "purchase-ready":
        return "product-led content"
    return "educational article"


def content_opportunities(search_rows: list[dict], observations: list[dict], *, weights: dict | None = None) -> list[dict]:
    weights = weights or DEFAULT_WEIGHTS
    if set(weights) != set(DEFAULT_WEIGHTS) or any(not isinstance(v, (int, float)) or v < 0 for v in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Invalid content weights")
    result = []
    for op in search_rows:
        # Synthetic observations can only inform synthetic briefs.
        obs = [r for r in observations if r["question"].casefold() == op["question"].casefold()
               and r["provenance"] in op["provenance"]]
        gap = 1 - sum(any(m.casefold() == "supademo" for m in r["brand_mentions"]) for r in obs) / len(obs) if obs else 0
        factors = {"demand_proxy": op["score_proxy"] / 100,
                   "visibility_gap": gap,
                   "independent_evidence": min(1., op["distinct_source_count"] / 3) if any(k in op["source_kinds"] for k in ("community_discussion", "customer_review_platform")) else 0,
                   "commercial_fit": 1. if op["search_intent"] == "transactional" else .7 if op["search_intent"] == "commercial" else .2}
        value = round(sum(factors[k] * weights[k] for k in weights) / sum(weights.values()) * 100, 2)
        result.append({**op, "content_score_proxy": value, "content_factors": factors,
                       "observation_sample_size": len(obs), "visibility_gap_status": "observed for matching query" if obs else "insufficient observation evidence",
                       "format": format_for(op)})
    return sorted(result, key=lambda x: (-x["content_score_proxy"], x["question"]))


def brief(op: dict) -> dict:
    form = op["format"]
    question = op["question"]
    stage = op["stage"]
    return {"id": op["id"], "status": "draft_human_review", "content_score_proxy": op["content_score_proxy"],
            "content_factors": op["content_factors"], "visibility_gap_status": op["visibility_gap_status"],
            "observation_sample_size": op["observation_sample_size"],
            "target_audience": "B2B teams evaluating product demo workflows",
            "buying_stage": stage, "customer_problem": question, "primary_search_question": question,
            "suggested_title": question.rstrip("?") + ("?" if question.endswith("?") else ""), "format": form,
            "outline": ["Answer the primary question directly", "Explain options and selection criteria", "Show a practical process", "Discuss limitations and tradeoffs", "Provide cited next steps"],
            "supporting_questions": ["What alternatives should teams consider?", "How can teams evaluate fit?"],
            "customer_vocabulary": op["customer_vocabulary"],
            "differentiation_angle": "Address the evidenced customer question with a practical, source-backed explanation; verify product claims before publication.",
            "evidence_ids": op["evidence_ids"], "source_urls": op["source_urls"], "provenance": op["provenance"],
            "internal_linking_recommendations": ["Link to relevant product demo documentation if verified", "Link to related educational content after editorial review"],
            "relevant_cta": "Explore a product demo" if stage == "purchase-ready" else "Read a related demo guide",
            "distribution_channels": list(CHANNELS),
            "channel_recommendations": {"Organic search": "Publish only after SEO and factual review.",
                "LinkedIn": "Draft a concise lesson with a source link for human review.",
                "Reddit": "Consider a helpful answer only if community rules and relevance permit; human review required.",
                "Newsletter": "Summarize the practical takeaway for subscribers after approval.",
                "Product and website": "Connect the article to relevant product documentation.",
                "Sales enablement": "Use verified points in a reviewed comparison or FAQ.",
                "Customer onboarding": "Adapt practical steps into a reviewed help resource."},
            "success_metrics": ["organic impressions (observed after publication)", "qualified page engagement", "assisted demo requests"],
            "limitations": "Draft based on evidence proxies; verify all claims and links before publication."}


def editorial_calendar(briefs: list[dict], start: date) -> list[dict]:
    return [{"brief_id": item["id"], "target_date": (start + timedelta(days=7 * index)).isoformat(),
             "status": "draft_human_review", "channel": "Organic search", "owner": None,
             "approval_required": True} for index, item in enumerate(briefs)]
