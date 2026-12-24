"""Reproducible local Module 1 pipeline."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.collection.collectors import collect_page, collect_reddit_post, import_file
from src.intelligence.analyze import classify, competitor_profiles, extract_voc, recommend, score
from src.intelligence.evidence_review import recurrence_by_distinct_source
from src.integrations.optional_ai import deepseek_extract, exa_search
from src.shared.evidence import Evidence, normalized_url, utc_now
from src.shared.storage import LocalStore


def run(db: str, imports: list[str], urls: list[str], provenance: str = "observed",
        exa_query: str | None = None, use_deepseek: bool = False,
        allow_paid_api: bool = False) -> dict:
    store = LocalStore(db)
    errors, imported = [], 0
    try:
        if exa_query:
            try:
                for result in exa_search(exa_query, allow_paid_api=allow_paid_api):
                    url = result.get("url")
                    title = result.get("title")
                    highlights = result.get("highlights") or []

                    if not url or not title or not highlights:
                        continue

                    try:
                        item = Evidence(
                            source_url=url,
                            title=title,
                            excerpt=" ".join(highlights)[:1000],
                            source_type="reddit" if "reddit.com" in url.split("/")[2] else "other",
                            collection_method="exa_highlights",
                            provenance="observed",
                            published_at=result.get("publishedDate")
                        )
                        imported += store.upsert_evidence(item)
                    except (ValueError, TypeError) as exc:
                        errors.append(f"Exa evidence: {exc}")
            except (RuntimeError, ValueError, KeyError, OSError) as exc:
                errors.append(f"Exa: {exc}")
        for path in imports:
            try:
                items, file_errors = import_file(path, provenance=provenance)
                errors.extend(f"{path}: {error}" for error in file_errors)
                imported += sum(store.upsert_evidence(item) for item in items)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                errors.append(f"{path}: {exc}")
        for raw_url in urls:
            try:
                url = normalized_url(raw_url)
                cached = store.cache_get(url)
                if cached and (datetime.now(timezone.utc) - datetime.fromisoformat(cached["checked_at"])).total_seconds() < 86400:
                    continue
                item = collect_reddit_post(url) if "reddit.com" in url.split("/")[2] else collect_page(url)
                store.cache_set(url, utc_now(), "collected" if item else "unavailable_or_disallowed")
                if item:
                    imported += store.upsert_evidence(item)
                else:
                    errors.append(f"{url}: unavailable or disallowed by access policy")
            except (ValueError, OSError) as exc:
                errors.append(f"{raw_url}: {exc}")
        records = store.rows()
        distinct_recurrence = recurrence_by_distinct_source(records)
        analyzed = []
        for row in records:
            item = Evidence(**{k: v for k, v in row["evidence"].items() if k != "id"})
            intent = classify(item)
            extractor = (lambda evidence: deepseek_extract(evidence, allow_paid_api=allow_paid_api)) if use_deepseek else None
            voc = extract_voc(item, extractor)
            # Distinct discussions/URLs, not repeated comments or snippets.
            recurrence = distinct_recurrence[item.id]
            scored = score(item, intent, voc, recurrence)
            recommendation = recommend(item, intent, scored)
            analysis = {"intent": intent, "voc": voc, "opportunity": scored, "recommendation": recommendation}
            store.upsert_analysis(item.id, analysis, utc_now())
            analyzed.append((item, voc, intent))
        report = {"evidence_count": store.count(), "new_evidence": imported, "analyzed": len(analyzed),
                  "errors": errors, "competitors": competitor_profiles(analyzed)}
        store.record_run(utc_now(), imported, errors)
        return report
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Module 1 demand intelligence pipeline")
    parser.add_argument("--db", default="data/module_01.sqlite")
    parser.add_argument("--import-file", action="append", default=[])
    parser.add_argument("--url", action="append", default=[])
    parser.add_argument("--synthetic", action="store_true", help="Label all imported rows synthetic")
    parser.add_argument("--exa-query", help="Optional Exa discovery query")
    parser.add_argument("--deepseek", action="store_true", help="Optional AI extraction")
    parser.add_argument("--allow-paid-api", action="store_true", help="Explicitly authorize configured provider calls")
    parser.add_argument("--report", default="data/module_01_report.json")
    args = parser.parse_args()
    result = run(args.db, args.import_file, args.url, "synthetic" if args.synthetic else "observed",
                 args.exa_query, args.deepseek, args.allow_paid_api)
    path = Path(args.report)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "competitors"}, indent=2))


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=".env")
    main()
