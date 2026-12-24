"""Replay-safe, isolated fictional lifecycle dataset. Never opens the private DB."""
from __future__ import annotations

import argparse
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.acquisition.studio import Studio


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/module_04_portfolio_final.sqlite")
    parser.add_argument("--evidence-db", default="data/observed/market_intelligence.db")
    args = parser.parse_args()
    target = Path(args.db).resolve()
    private = Path("data/module_03.sqlite").resolve()
    if target == private or target.suffix != ".sqlite":
        raise SystemExit("Choose a separate .sqlite portfolio dataset")
    studio = Studio(str(target), args.evidence_db)
    try:
        campaigns = studio.seed_campaigns()
        if not campaigns:
            raise SystemExit("Observed opportunity database required")
        anchor = datetime(2026, 12, 1, tzinfo=timezone.utc)
        for index in range(160):
            visitor = f"fictional-visitor-{index:04d}"
            session = f"fictional-session-{index:04d}"
            campaign = campaigns[index % len(campaigns)]
            source = ("organic_search", "linkedin", "newsletter", "google_search", "direct")[index % 5]
            base = anchor + timedelta(hours=index * 2)
            common = {"visitor_id": visitor, "session_id": session, "campaign_id": campaign["id"],
                      "utm": {"source": source, "medium": "portfolio_fixture", "campaign": campaign["id"]},
                      "provenance": "synthetic_lifecycle"}
            for offset, kind in enumerate(("campaign_clicked", "landing_viewed", "content_viewed")):
                studio.event({**common, "event_id": f"fixture:{index}:{kind}", "event_type": kind,
                              "timestamp": (base + timedelta(minutes=offset)).isoformat()})
            if index % 4 != 0:
                for offset, kind in enumerate(("calculator_started", "calculator_completed"), 3):
                    studio.event({**common, "event_id": f"fixture:{index}:{kind}", "event_type": kind,
                                  "timestamp": (base + timedelta(minutes=offset)).isoformat()})
            if index % 3 == 0:
                discovery = ("ai_recommendation", "reddit_community", "word_of_mouth", "search_engine")[index % 4]
                email = f"fictional.person{index:04d}@example.com"
                existing = studio.one("leads", "lead-" + hashlib.sha256(email.encode()).hexdigest()[:16])
                lead = existing or studio.capture_lead({**common, "email": email,
                    "name": f"Fictional Person {index:04d}", "company": f"Example Company {index:04d}",
                    "role": "Growth", "company_size": "11-50", "problem": campaign["problem"],
                    "source": source, "self_reported_source": discovery, "marketing_consent": index % 2 == 0,
                    "event_id": f"fixture:{index}:form"})
                if index % 6 == 0:
                    account = f"fictional-account-{index:04d}"
                    for kind in ("account_created", "first_demo_created", "first_demo_published", "demo_embedded_or_shared")[:2 + 2 * int(index % 12 == 0)]:
                        studio.product_event({**common, "lead_id": lead["id"], "account_id": account, "event_type": kind})
                if index % 9 == 0:
                    studio.record_opportunity({"lead_id": lead["id"], "external_key": "portfolio",
                        "amount": 6000 + 500 * (index % 4), "stage": "closed_won" if index % 18 == 0 else "open"})
        report = studio.growth_report()
        print(f"Synthetic events: {len([e for e in studio.all('events') if e['provenance'] == 'synthetic_lifecycle'])}")
        print(f"Fictional leads: {report['leads']}; opportunities: {report['opportunities']}; attribution coverage: {report['attribution']['coverage']}")
        print(f"Dataset: {target}")
    finally:
        studio.close()


if __name__ == "__main__":
    main()
