"""Non-destructive source review and distinct-source recurrence."""
from __future__ import annotations

from collections import defaultdict
from urllib.parse import urlsplit, urlunsplit

VENDOR_DOMAINS = {"navattic.com", "storylane.io", "howdygo.com", "supademo.com", "arcade.so", "walnut.io", "loom.com", "scribehow.com"}
REVIEW_DOMAINS = {"g2.com", "capterra.com", "trustpilot.com", "getapp.com"}
COMMUNITY_DOMAINS = {"reddit.com", "news.ycombinator.com", "quora.com", "community.hubspot.com"}


def host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def domain_is(hostname: str, domain: str) -> bool:
    return hostname == domain or hostname.endswith("." + domain)


def discussion_key(url: str) -> str:
    """Collapse Reddit comments and tracking/query variants to one source discussion."""
    parts = urlsplit(url)
    hostname = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path.rstrip("/").lower()
    if domain_is(hostname, "reddit.com"):
        pieces = path.split("/")
        if "comments" in pieces:
            index = pieces.index("comments")
            path = "/".join(pieces[:index + 2])
    return urlunsplit((parts.scheme.lower(), hostname, path, "", ""))


def review(evidence: dict) -> dict:
    hostname = host(evidence.get("source_url", ""))
    title = (evidence.get("title") or "").lower()
    excerpt = (evidence.get("excerpt") or "").lower()
    method = evidence.get("collection_method") or ""
    if any(domain_is(hostname, d) for d in COMMUNITY_DOMAINS):
        kind, basis = "community_discussion", "community domain"
    elif any(domain_is(hostname, d) for d in REVIEW_DOMAINS):
        path = urlsplit(evidence.get("source_url", "")).path.lower()
        if "/reviews" in path or "customer review" in title:
            kind, basis = "customer_review_platform", "review page on review platform"
        elif any(token in title + " " + path for token in ("best ", "alternatives", "compare", " vs ")):
            kind, basis = "editorial_comparison", "comparison page on review platform"
        else:
            kind, basis = "unverified_web", "review platform page without direct review indicator"
    elif any(domain_is(hostname, d) for d in VENDOR_DOMAINS):
        kind, basis = "vendor_claim", "vendor owned domain"
    elif any(token in title for token in ("best ", "alternatives", "compared", "comparison", " vs ")):
        kind, basis = "editorial_comparison", "comparison title on nonvendor domain"
    elif evidence.get("source_type") == "documentation" or "/docs" in urlsplit(evidence.get("source_url", "")).path:
        kind, basis = "documentation", "documentation indicator"
    else:
        kind, basis = "unverified_web", "no reliable independent-source indicator"
    quality = 0.8 if kind == "community_discussion" else 0.65 if kind in ("customer_review_platform", "documentation") else 0.45 if kind in ("vendor_claim", "editorial_comparison") else 0.25
    if method == "exa_highlights":
        quality = min(quality, 0.45)  # snippets are incomplete evidence
    if method == "manual_reddit_search_paraphrase":
        quality = min(quality, 0.5)  # paraphrase is not a direct quote
    if evidence.get("provenance") == "synthetic":
        quality = min(quality, 0.2)
    relevance_terms = ("interactive demo", "product demo", "demo software", "guided demo", "demo platform")
    relevance = 1.0 if any(term in title + " " + excerpt for term in relevance_terms) else 0.35 if "demo" in title + " " + excerpt else 0.0
    needs_review = kind in ("unverified_web", "editorial_comparison", "vendor_claim") or method in ("exa_highlights", "manual_reddit_search_paraphrase")
    return {"kind": kind, "basis": basis, "quality_proxy": quality, "relevance_proxy": relevance,
            "needs_human_review": needs_review, "original_source_type": evidence.get("source_type"),
            "suggested_source_type": {"community_discussion": "community", "customer_review_platform": "review",
                                      "vendor_claim": "competitor_site", "documentation": "documentation"}.get(kind, "other"),
            "discussion_key": discussion_key(evidence.get("source_url", ""))}


def recurrence_by_distinct_source(rows: list[dict]) -> dict[str, int]:
    """Counts each independent URL/discussion once per vocabulary topic."""
    groups: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        evidence = row["evidence"]
        key = discussion_key(evidence["source_url"])
        for term in ("interactive demo", "product demo", "demo software", "guided demo", "sales demo"):
            if term in (evidence["title"] + " " + evidence["excerpt"]).lower():
                groups[term].add(key)
    result = {}
    for row in rows:
        evidence = row["evidence"]
        text = (evidence["title"] + " " + evidence["excerpt"]).lower()
        result[evidence["id"]] = max((len(groups[term]) for term in groups if term in text), default=1)
    return result
