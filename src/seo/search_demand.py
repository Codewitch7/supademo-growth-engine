"""Search-demand proxies derived from recorded market evidence."""
from __future__ import annotations

import hashlib
import re

from src.intelligence.evidence_review import discussion_key, review

TOPICS = {
    "demo creation": ("create", "build", "record", "interactive demo", "product demo"),
    "demo analytics": ("analytics", "tracking", "conversion", "engagement"),
    "demo distribution": ("embed", "share", "website", "email", "distribution"),
    "comparisons and alternatives": ("alternative", " vs ", "compare", "comparison", "competitor"),
    "pricing and procurement": ("pricing", "cost", "budget", "purchase", "buy"),
    "onboarding": ("onboarding", "training", "implementation", "integrate"),
}


def classify_search(text: str) -> tuple[str, str]:
    s = text.lower()
    if any(x in s for x in ("pricing", "price", "buy", "purchase", "sign up")):
        return "transactional", "purchase-ready"
    if any(x in s for x in ("alternative", " vs ", "compare", "comparison", "best ", "software", "platform")):
        return "commercial", "solution-aware"
    if any(x in s for x in ("login", "support", "docs", "official site")):
        return "navigational", "solution-aware"
    return "informational", "problem-aware"


def opportunity_rows(rows: list[dict], reviews: dict[str, dict]) -> list[dict]:
    groups = {}
    for row in rows:
        e = row["evidence"]
        analysis = row.get("analysis") or {}
        rv = reviews[e["id"]]
        text = (e["title"] + " " + e["excerpt"]).lower()
        topic = next((name for name, terms in TOPICS.items() if any(t in text for t in terms)), "other demo questions")
        title = re.sub(r"\s*[|–—-]\s*[^|–—-]+$", "", e["title"]).strip()
        prompts = {"demo creation": "How can teams create product demos?", "demo analytics": "How can teams measure demo engagement?",
                   "demo distribution": "How can teams distribute product demos?", "comparisons and alternatives": "Which interactive demo alternatives should teams compare?",
                   "pricing and procurement": "How should teams evaluate demo software pricing?", "onboarding": "How can teams use demos for onboarding?"}
        question = title if "?" in title else prompts.get(topic, "What should teams know about product demos?")
        search_intent, stage = classify_search(e["title"] + " " + e["excerpt"])
        key = (topic, search_intent, question.lower())
        group = groups.setdefault(key, {"topic": topic, "question": question[:180], "search_intent": search_intent,
                                        "stage": stage, "evidence_ids": [], "source_urls": [], "distinct_sources": set(),
                                        "quality_sum": 0., "relevance_sum": 0., "commercial_signal": 0.,
                                        "customer_vocabulary": set(), "competitor_mentions": set(), "source_kinds": set(),
                                        "provenance": set()})
        group["evidence_ids"].append(e["id"])
        group["source_urls"].append(e["source_url"])
        group["distinct_sources"].add(discussion_key(e["source_url"]))
        group["quality_sum"] += rv["quality_proxy"]
        group["relevance_sum"] += rv["relevance_proxy"]
        group["source_kinds"].add(rv["kind"])
        group["provenance"].add(e["provenance"])
        voc = analysis.get("voc") or {}
        group["customer_vocabulary"].update(voc.get("customer_vocabulary") or [])
        group["competitor_mentions"].update(voc.get("competitor_mentions") or [])
        group["commercial_signal"] = max(group["commercial_signal"], 1. if search_intent == "transactional" else .65 if search_intent == "commercial" else 0.)
    opportunities = []
    for group in groups.values():
        n = len(group["evidence_ids"])
        distinct = len(group["distinct_sources"])
        factors = {"relevance": group["relevance_sum"] / n, "evidence_quality": group["quality_sum"] / n,
                   "intent_proxy": group["commercial_signal"], "corroboration": min(1., max(0, distinct - 1) / 4)}
        weights = {"relevance": 35, "evidence_quality": 30, "intent_proxy": 25, "corroboration": 10}
        score = round(sum(factors[k] * weights[k] for k in weights), 2)
        opportunities.append({"id": hashlib.sha256((group["question"] + group["topic"] + group["search_intent"]).encode()).hexdigest()[:24],
                              "topic": group["topic"], "question": group["question"], "search_intent": group["search_intent"],
                              "stage": group["stage"], "score_proxy": score, "factors": factors,
                              "evidence_count": n, "distinct_source_count": distinct,
                              "evidence_ids": sorted(set(group["evidence_ids"])), "source_urls": sorted(set(group["source_urls"])),
                              "customer_vocabulary": sorted(group["customer_vocabulary"]),
                              "competitor_mentions": sorted(group["competitor_mentions"]),
                              "source_kinds": sorted(group["source_kinds"]), "provenance": sorted(group["provenance"]),
                              "metric_label": "evidence-based opportunity proxy; no volume, difficulty or traffic estimate"})
    # One displayed question may carry several intent interpretations. Keep each
    # variant and its evidence rather than showing duplicate rows with different scores.
    collapsed = {}
    for op in opportunities:
        key = op["question"].casefold()
        variant = {"intent": op["search_intent"], "stage": op["stage"], "score_proxy": op["score_proxy"],
                   "evidence_ids": op["evidence_ids"], "evidence_count": op["evidence_count"]}
        if key not in collapsed:
            merged = {**op, "id": hashlib.sha256(key.encode()).hexdigest()[:24], "intent_variants": [variant]}
            collapsed[key] = merged
        else:
            merged = collapsed[key]
            merged["intent_variants"].append(variant)
            for field in ("evidence_ids", "source_urls", "customer_vocabulary", "competitor_mentions", "source_kinds", "provenance"):
                merged[field] = sorted(set(merged[field]) | set(op[field]))
            merged["evidence_count"] = len(merged["evidence_ids"])
            merged["distinct_source_count"] = len({discussion_key(url) for url in merged["source_urls"]})
            if op["score_proxy"] > merged["score_proxy"]:
                merged.update({field: op[field] for field in ("score_proxy", "search_intent", "stage", "factors", "topic")})
        collapsed[key]["metric_label"] = "maximum intent-variant evidence proxy; no volume, difficulty or traffic estimate"
    return sorted(collapsed.values(), key=lambda x: (-x["score_proxy"], x["question"]))
