"""Manual AI-search observations only; no consumer-interface automation."""
from __future__ import annotations

import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit


def _list(value) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        if value.strip().startswith("["):
            return _list(json.loads(value))
        return [x.strip() for x in value.split("|") if x.strip()]
    return []


def normalize_observation(row: dict) -> dict:
    required = ("question", "platform", "model", "observed_at", "method", "provenance")
    if any(not str(row.get(k, "")).strip() for k in required):
        raise ValueError("Observation requires question, platform, model, date, method and provenance")
    if row["provenance"] not in ("observed", "synthetic"):
        raise ValueError("Invalid observation provenance")
    if row["provenance"] == "observed" and ("simulat" in row["method"].lower() or "synthetic" in row["method"].lower()):
        raise ValueError("Simulation cannot be labeled observed")
    datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
    mentions = _list(row.get("brand_mentions"))
    competitors = _list(row.get("competitor_mentions"))
    recommendations = _list(row.get("recommendations"))
    citations = _list(row.get("citation_urls"))
    if any(urlsplit(url).scheme not in ("http", "https") or not urlsplit(url).netloc for url in citations):
        raise ValueError("Citation URLs must be http(s)")
    result = {k: str(row[k]).strip() for k in required}
    result.update({"brand_mentions": mentions, "competitor_mentions": competitors, "recommendations": recommendations,
                   "citation_urls": citations, "recommendation_context": str(row.get("recommendation_context") or ""),
                   "evidence_limitations": str(row.get("evidence_limitations") or ""),
                   "intent": str(row.get("intent") or "unclassified"), "use_case": str(row.get("use_case") or "unclassified")})
    result["id"] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()[:32]
    return result


def import_observations(path: str | Path) -> tuple[list[dict], list[str]]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            records = list(csv.DictReader(handle))
    elif path.suffix.lower() == ".json":
        records = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(records, dict):
            records = records.get("observations", [])
    else:
        raise ValueError("Observation import must be CSV or JSON")
    if not isinstance(records, list):
        raise ValueError("Observation import must contain a list")
    valid, errors = {}, []
    for index, row in enumerate(records, 1):
        try:
            item = normalize_observation(row)
            valid[item["id"]] = item
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            errors.append(f"row {index}: {exc}")
    return list(valid.values()), errors


def query_theme(question: str, use_case: str = "") -> str | None:
    """Explicit lexical theme mapping; not a claim of exact or model semantic match."""
    text = (question + " " + use_case).casefold()
    if any(x in text for x in ("alternative", "compare", "comparison", "competitor")):
        return "comparisons and alternatives"
    if "onboarding" in text or "activation" in text:
        return "onboarding"
    if any(x in text for x in ("self-service", "website visitor", "distribut", "embed")):
        return "demo distribution"
    if any(x in text for x in ("repetitive", "product demo", "demo tool", "demo creation")):
        return "demo creation"
    if "pricing" in text or "cost" in text:
        return "pricing and procurement"
    return None


def metrics(rows: list[dict], *, brand: str = "Supademo", expected_queries: list[str] | None = None,
            expected_topics: list[str] | None = None) -> dict:
    n = len(rows)
    if not n:
        return {"sample_size": 0, "brand_mention_rate": None, "recommendation_rate": None,
                "competitor_share_of_mentions": None, "citation_frequency": None,
                "query_coverage": None, "topic_coverage": None, "by_intent": {}, "by_use_case": {}, "observation_dates": []}
    brand_count = sum(any(x.casefold() == brand.casefold() for x in r["brand_mentions"]) for r in rows)
    recommendation_count = sum(any(brand.casefold() in x.casefold() for x in r["recommendations"]) for r in rows)
    competitor_mentions = sum(len(r["competitor_mentions"]) for r in rows)
    brand_mentions = sum(len(r["brand_mentions"]) for r in rows)
    cited = sum(bool(r["citation_urls"]) for r in rows)
    observed_queries = {r["question"].casefold() for r in rows}
    expected = {q.casefold() for q in expected_queries} if expected_queries is not None else observed_queries
    topics = {t.casefold() for t in expected_topics} if expected_topics is not None else set()
    observation_themes = {theme for r in rows if (theme := query_theme(r["question"], r.get("use_case", "")))}
    def breakdown(key):
        names = sorted({r[key] for r in rows})
        return {name: {"sample_size": sum(r[key] == name for r in rows),
                       "brand_mention_rate": sum(r[key] == name and any(x.casefold() == brand.casefold() for x in r["brand_mentions"]) for r in rows) / sum(r[key] == name for r in rows)} for name in names}
    return {"sample_size": n, "brand_mention_rate": brand_count / n, "recommendation_rate": recommendation_count / n,
            "competitor_share_of_mentions": competitor_mentions / (brand_mentions + competitor_mentions) if brand_mentions + competitor_mentions else None,
            "citation_frequency": cited / n, "query_coverage": len(observed_queries & expected) / len(expected) if expected else None,
            "topic_coverage": len(observation_themes & topics) / len(topics) if topics else None,
            "topic_coverage_method": "explicit lexical theme mapping; separate from exact question coverage",
            "by_intent": breakdown("intent"), "by_use_case": breakdown("use_case"),
            "observation_dates": sorted({r["observed_at"] for r in rows}),
            "citation_url_counts": {url: sum(url in r["citation_urls"] for r in rows) for url in sorted({u for r in rows for u in r["citation_urls"]})}}
