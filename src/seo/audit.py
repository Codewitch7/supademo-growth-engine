"""Focused single-page SEO and answer-readiness audit."""
from __future__ import annotations

from collections import Counter
import ipaddress
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
import httpx

from src.collection.collectors import USER_AGENT, robots_allowed


def _finding(code: str, priority: str, explanation: str, recommendation: str) -> dict:
    return {"code": code, "priority": priority, "explanation": explanation, "recommendation": recommendation}


def audit_html(html: str, page_url: str, *, robots_text: str | None = None, local_root: str | Path | None = None) -> dict:
    soup = BeautifulSoup(html[:500_000], "html.parser")
    title_tags = soup.find_all("title")
    titles = [t.get_text(" ", strip=True) for t in title_tags]
    descriptions = [m.get("content", "").strip() for m in soup.find_all("meta", attrs={"name": lambda v: isinstance(v, str) and v.lower() == "description"})]
    canonical = [l.get("href", "") for l in soup.find_all("link", rel=lambda v: v and "canonical" in v)]
    robots = [m.get("content", "").lower() for m in soup.find_all("meta", attrs={"name": lambda v: isinstance(v, str) and v.lower() == "robots"})]
    headings = [(int(t.name[1]), t.get_text(" ", strip=True)) for t in soup.find_all([f"h{i}" for i in range(1, 7)])]
    links = [urljoin(page_url, a.get("href", "")) for a in soup.find_all("a", href=True)]
    internal = [u for u in links if urlsplit(u).netloc == urlsplit(page_url).netloc]
    ids = {tag.get("id") for tag in soup.find_all(id=True)}
    broken_anchors = [u for u in internal if urlsplit(u).fragment and urlsplit(u).path == urlsplit(page_url).path and urlsplit(u).fragment not in ids]
    local_broken = []
    if local_root:
        root = Path(local_root).resolve()
        for u in internal:
            path = urlsplit(u).path.lstrip("/")
            if not path or path.endswith("/"):
                continue
            target = (root / path).resolve()
            if target.is_relative_to(root) and not target.exists():
                local_broken.append(u)
    schema_types = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or script.get_text())
            blocks = data if isinstance(data, list) else [data]
            schema_types.extend(str(v.get("@type")) for v in blocks if isinstance(v, dict) and v.get("@type"))
        except json.JSONDecodeError:
            schema_types.append("invalid_json_ld")
    findings = []
    if len(titles) != 1 or not titles[0]:
        findings.append(_finding("title", "high", "Missing or duplicate page title", "Use one specific page title."))
    if len(descriptions) != 1 or not descriptions[0]:
        findings.append(_finding("meta_description", "medium", "Missing or duplicate meta description", "Write one accurate summary of the page."))
    if len(canonical) != 1:
        findings.append(_finding("canonical", "medium", "Missing or duplicate canonical link", "Declare one canonical URL if this page can be duplicated."))
    if "noindex" in ",".join(robots):
        findings.append(_finding("noindex", "high", "Page declares noindex", "Confirm whether excluding this page is intentional."))
    if len([h for h in headings if h[0] == 1]) != 1:
        findings.append(_finding("h1", "medium", "Page lacks exactly one H1", "Use one descriptive H1."))
    if any(b[0] > a[0] + 1 for a, b in zip(headings, headings[1:])):
        findings.append(_finding("heading_order", "low", "Heading levels skip a level", "Use a logical heading hierarchy."))
    if not schema_types:
        findings.append(_finding("structured_data", "low", "No JSON-LD detected", "Add relevant structured data when supported by visible content."))
    if broken_anchors or local_broken:
        findings.append(_finding("broken_local_links", "medium", f"{len(broken_anchors) + len(local_broken)} local links appear broken", "Repair missing targets or anchors."))
    missing_alt = sum(not img.get("alt") for img in soup.find_all("img"))
    if missing_alt:
        findings.append(_finding("image_alt", "medium", f"{missing_alt} images lack alt text", "Add meaningful alt text or empty alt for decorative images."))
    if not (soup.html and soup.html.get("lang")):
        findings.append(_finding("html_lang", "low", "HTML language is missing", "Set the page language."))
    sitemap_urls = [line.split(":", 1)[1].strip() for line in (robots_text or "").splitlines() if line.lower().startswith("sitemap:")]
    return {"page_url": page_url, "title": titles, "meta_descriptions": descriptions, "canonical": canonical,
            "robots_directives": robots, "indexable_by_meta": "noindex" not in ",".join(robots),
            "sitemaps_declared": sitemap_urls, "heading_hierarchy": headings, "internal_link_count": len(internal),
            "broken_local_links": sorted(set(broken_anchors + local_broken)), "structured_data_types": schema_types,
            "images_missing_alt": missing_alt, "findings": findings,
            "limitations": "External broken links and search-engine index status were not checked."}


def audit_url(url: str, *, authorized: bool = False) -> dict:
    if not authorized:
        raise PermissionError("Public URL audits require explicit --authorize-url-audit")
    parts = urlsplit(url)
    hostname = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not hostname or hostname == "localhost" or hostname.endswith(".local"):
        raise ValueError("Expected a public http(s) URL")
    try:
        if not ipaddress.ip_address(hostname).is_global:
            raise ValueError("Private or local IP addresses are not auditable")
    except ValueError as exc:
        if "not auditable" in str(exc):
            raise
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=10, follow_redirects=False) as client:
        if not robots_allowed(url, client):
            raise PermissionError("Robots rules unavailable or disallow this URL")
        response = client.get(url)
        response.raise_for_status()
        if "text/html" not in response.headers.get("content-type", ""):
            raise ValueError("Expected HTML")
        parts = urlsplit(url)
        try:
            robots_response = client.get(f"{parts.scheme}://{parts.netloc}/robots.txt")
            robots_text = robots_response.text if robots_response.status_code == 200 else None
        except httpx.HTTPError:
            robots_text = None
        result = audit_html(response.text, url, robots_text=robots_text)
        result["answer_readiness"] = aeo_readiness(response.text, url)
        return result


def aeo_readiness(html: str, page_url: str) -> dict:
    soup = BeautifulSoup(html[:500_000], "html.parser")
    text = soup.get_text(" ", strip=True)
    headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])]
    audit = audit_html(html, page_url)
    factors = {
        "direct_answer": int(bool(soup.find("p") and len(soup.find("p").get_text(" ", strip=True).split()) >= 12)),
        "question_headings": int(any("?" in h for h in headings)),
        "definitions": int(" is a " in text.lower() or " refers to " in text.lower()),
        "faq_coverage": int(any("faq" in h.lower() or "frequently asked" in h.lower() for h in headings)),
        "comparison_tables": int(bool(soup.find("table"))),
        "steps": int(bool(soup.find("ol"))),
        "structured_data_suitability": int(bool(audit["structured_data_types"])),
        "evidence_citations": int(any(a.get("href", "").startswith("http") and urlsplit(a.get("href")).netloc != urlsplit(page_url).netloc for a in soup.find_all("a", href=True))),
    }
    suggestions = {"direct_answer": "Add a concise answer near the top.", "question_headings": "Use genuine customer questions as headings.",
                   "definitions": "Define key terms plainly.", "faq_coverage": "Add useful FAQs supported by page content.",
                   "comparison_tables": "Use a comparison table where choices are discussed.", "steps": "Explain the process in ordered steps.",
                   "structured_data_suitability": "Consider valid schema matching visible content.",
                   "evidence_citations": "Cite primary or authoritative sources for factual claims."}
    return {"page_url": page_url, "score_proxy": round(100 * sum(factors.values()) / len(factors), 1),
            "factors": factors, "recommendations": [suggestions[k] for k, v in factors.items() if not v],
            "limitations": "Structural heuristic only; no ranking or AI citation prediction."}


def flag_duplicate_metadata(audits: list[dict]) -> list[dict]:
    """Check duplicate title/description values across the locally audited sample."""
    for field, code in (("title", "duplicate_title_across_pages"), ("meta_descriptions", "duplicate_description_across_pages")):
        counts = Counter(a[field][0].strip().casefold() for a in audits if len(a.get(field, [])) == 1 and a[field][0].strip())
        for audit in audits:
            audit["findings"] = [f for f in audit["findings"] if f["code"] != code]
            values = audit.get(field, [])
            if len(values) == 1 and counts[values[0].strip().casefold()] > 1:
                audit["findings"].append(_finding(code, "medium", "Metadata duplicates another audited page",
                                                   "Write a distinct, accurate value for each page."))
    return audits
