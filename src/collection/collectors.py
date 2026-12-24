"""Public collection with robots checks, bounded excerpts and graceful failures."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from src.shared.evidence import Evidence, evidence_from_dict, normalized_url, utc_now

USER_AGENT = "SupademoGrowthEngine/0.1 (public evidence research)"


def import_file(path: str | Path, *, provenance: str = "observed") -> tuple[list[Evidence], list[str]]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
    elif path.suffix.lower() == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(rows, dict):
            rows = rows.get("evidence", [])
    else:
        raise ValueError("Import must be CSV or JSON")
    if not isinstance(rows, list):
        raise ValueError("Import must contain a list of evidence")
    evidence, errors, seen = [], [], set()
    for index, row in enumerate(rows, 1):
        try:
            if provenance == "synthetic":
                row = {**row, "provenance": "synthetic"}
            item = evidence_from_dict(row, default_provenance=provenance)
            if item.id not in seen:
                evidence.append(item)
                seen.add(item.id)
        except (TypeError, ValueError, KeyError, json.JSONDecodeError) as exc:
            errors.append(f"row {index}: {exc}")
    return evidence, errors


def robots_allowed(url: str, client: httpx.Client) -> bool:
    parts = urlsplit(normalized_url(url))
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        response = client.get(robots_url)
        if response.status_code != 200:
            return False  # uncertain access is treated as denied
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return parser.can_fetch(USER_AGENT, url)
    except httpx.HTTPError:
        return False


def collect_page(url: str, source_type: str = "community") -> Evidence | None:
    """Collect only publicly permitted HTML; no login, paywall or bypass support."""
    url = normalized_url(url)
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=10, follow_redirects=False) as client:
        if not robots_allowed(url, client):
            return None
        try:
            response = client.get(url)
            response.raise_for_status()
            if "text/html" not in response.headers.get("content-type", ""):
                return None
            soup = BeautifulSoup(response.text[:200_000], "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            title = (soup.title.get_text(" ", strip=True) if soup.title else url)[:300]
            body = soup.find("main") or soup.find("article") or soup.body
            excerpt = body.get_text(" ", strip=True)[:3000] if body else ""
            if not excerpt:
                return None
            return Evidence(url, title, excerpt, source_type, "public_html_robots_checked", collected_at=utc_now())
        except (httpx.HTTPError, ValueError):
            return None


def collect_reddit_post(url: str) -> Evidence | None:
    """Reddit is supported through permitted manual imports or public HTML where allowed."""
    parts = urlsplit(normalized_url(url))
    if not parts.hostname or not (parts.hostname == "reddit.com" or parts.hostname.endswith(".reddit.com")):
        raise ValueError("Expected a Reddit URL")
    return collect_page(url, "reddit")
