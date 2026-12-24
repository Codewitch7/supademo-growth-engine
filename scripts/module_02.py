"""Local-first SEO, AI visibility and content intelligence pipeline."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import sys
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.content.planning import brief, content_opportunities, editorial_calendar
from src.intelligence.evidence_review import review
from src.seo.ai_visibility import import_observations, metrics
from src.seo.audit import aeo_readiness, audit_html, audit_url, flag_duplicate_metadata
from src.seo.search_demand import opportunity_rows
from src.shared.module_02_store import ModuleTwoStore


def run(db: str, *, observations: list[str] | None = None, html_files: list[str] | None = None,
        urls: list[str] | None = None, authorize_url_audit: bool = False,
        start_date: str = "2026-12-22") -> dict:
    store = ModuleTwoStore(db)
    errors = []
    try:
        rows = store.evidence_rows()
        reviews = {r["evidence"]["id"]: review(r["evidence"]) for r in rows}
        for evidence_id, payload in reviews.items():
            store.save("m2_evidence_review", evidence_id, payload)
        for path in observations or []:
            try:
                imported, issues = import_observations(path)
                errors.extend(f"{path}: {issue}" for issue in issues)
                for obs in imported:
                    store.save("m2_ai_observation", obs["id"], obs)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                errors.append(f"{path}: {exc}")
        for path in html_files or []:
            try:
                html = Path(path).read_text(encoding="utf-8")
                page_url = "https://fixture.example/" + Path(path).name
                seo = audit_html(html, page_url, local_root=Path(path).parent)
                aeo = aeo_readiness(html, page_url)
                seo["provenance"] = aeo["provenance"] = "synthetic_fixture"
                store.save("m2_seo_audit", page_url, seo)
                store.save("m2_aeo_audit", page_url, aeo)
            except (OSError, ValueError) as exc:
                errors.append(f"{path}: {exc}")
        for url in urls or []:
            try:
                if not authorize_url_audit:
                    raise PermissionError("Use --authorize-url-audit for public URLs")
                seo = audit_url(url, authorized=True)
                aeo = seo.pop("answer_readiness")
                seo["provenance"] = "observed_public_url"
                aeo["provenance"] = "observed_public_url"
                store.save("m2_seo_audit", url, seo)
                store.save("m2_aeo_audit", url, aeo)
            except (PermissionError, OSError, ValueError, httpx.HTTPError) as exc:
                errors.append(f"{url}: {exc}")
        for audited in flag_duplicate_metadata(store.all("m2_seo_audit")):
            store.save("m2_seo_audit", audited["page_url"], audited)
        search = opportunity_rows(rows, reviews)
        for op in search:
            store.save("m2_search_opportunity", op["id"], op)
        store.reconcile_generated("m2_search_opportunity", {op["id"] for op in search})
        obs = store.all("m2_ai_observation")
        content = content_opportunities(search, obs)
        briefs = [brief(op) for op in content]
        for item in briefs:
            store.save("m2_content_brief", item["id"], item)
        store.reconcile_generated("m2_content_brief", {item["id"] for item in briefs})
        for item in editorial_calendar(briefs, date.fromisoformat(start_date)):
            store.save("m2_editorial_queue", item["brief_id"], item, preserve_existing=True)
        store.reconcile_generated("m2_editorial_queue", {item["id"] for item in briefs})
        return {"evidence_records": len(rows), "reviewed_sources": len(reviews),
                "search_opportunities": len(search), "content_briefs": len(briefs),
                "ai_observations": {"observed": sum(r["provenance"] == "observed" for r in obs),
                                    "synthetic": sum(r["provenance"] == "synthetic" for r in obs)},
                "ai_visibility": {label: metrics([r for r in obs if r["provenance"] == label], expected_queries=[op["question"] for op in search], expected_topics=[op["topic"] for op in search])
                                  for label in ("observed", "synthetic")},
                "seo_audits": len(store.all("m2_seo_audit")), "aeo_audits": len(store.all("m2_aeo_audit")),
                "top_search": [{"question": op["question"], "score_proxy": op["score_proxy"], "evidence_count": op["evidence_count"]} for op in search[:5]],
                "errors": errors}
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Module 2 content intelligence")
    parser.add_argument("--db", default="data/observed/market_intelligence.db")
    parser.add_argument("--observations", action="append", default=[])
    parser.add_argument("--html", action="append", default=[])
    parser.add_argument("--url", action="append", default=[])
    parser.add_argument("--authorize-url-audit", action="store_true")
    parser.add_argument("--start-date", default="2026-12-22")
    parser.add_argument("--report", default="data/module_02_report.json")
    args = parser.parse_args()
    result = run(args.db, observations=args.observations, html_files=args.html, urls=args.url,
                 authorize_url_audit=args.authorize_url_audit, start_date=args.start_date)
    path = Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
