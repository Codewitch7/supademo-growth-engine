"""Reproducible connected journey using observed evidence and local simulated operations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.acquisition.calculator import calculate
from src.acquisition.studio import Studio


def run(db: str = "data/module_03_connected.sqlite", evidence_db: str = "data/observed/market_intelligence.db") -> dict:
    studio = Studio(db, evidence_db)
    try:
        opportunities = studio.opportunities()
        if not opportunities:
            raise ValueError("Run Module 2 before the connected demo")
        selected = next((op for op in opportunities if op["topic"] == "demo creation"), opportunities[0])
        campaign = studio.create_campaign({"opportunity_id": selected["id"], "name": "Repetitive demo capacity hypothesis",
                                          "objective": "education", "secondary_motion": "capture",
                                          "channels": ["organic_search", "newsletter", "linkedin"],
                                          "idempotency_key": "module3-connected-demo"})
        asset = studio.save_asset({"campaign_id": campaign["id"], "asset_type": "newsletter"})
        plan = studio.save_paid_plan({"id": "plan-connected-demo", "campaign_id": campaign["id"], "channel": "google_search",
                                      "keywords": ["interactive demo software"], "negative_keywords": ["jobs"],
                                      "creative": "Capacity calculator planning hypothesis", "assumptions": {
                                          "model": "cpc", "budget": 1000, "cpc": 5, "lead_rate": .05,
                                          "qualification_rate": .5, "opportunity_rate": .2, "close_rate": .1,
                                          "revenue_per_customer": 4000, "gross_margin": .75}})
        visitor, session = "demo-visitor-001", "demo-session-001"
        utm = {"source": "newsletter", "medium": "portfolio_demo", "campaign": campaign["id"]}
        for event_id, kind in (("demo-landing", "landing_viewed"), ("demo-calc-start", "calculator_started")):
            studio.event({"event_id": event_id, "event_type": kind, "visitor_id": visitor, "session_id": session,
                          "campaign_id": campaign["id"], "asset_id": asset["id"], "utm": utm,
                          "experiment_id": "calculator_soft_gate", "variant": "control", "provenance": "synthetic_demo"})
        result = calculate({"monthly_visitors": 5000, "monthly_live_demos": 80, "average_demo_minutes": 30,
                            "hourly_team_cost": 75, "replaceable_share": .35})
        studio.event({"event_id": "demo-calc-complete", "event_type": "calculator_completed", "visitor_id": visitor,
                      "session_id": session, "campaign_id": campaign["id"], "asset_id": asset["id"], "utm": utm,
                      "experiment_id": "calculator_soft_gate", "variant": "control", "provenance": "synthetic_demo"})
        lead = studio.capture_lead({"event_id": "demo-form", "email": "portfolio-demo@example.org", "name": "Portfolio Demo",
                                    "company": "Example B2B", "role": "Marketing", "company_size": "11-50",
                                    "problem": selected["question"], "marketing_consent": True, "visitor_id": visitor,
                                    "session_id": session, "campaign_id": campaign["id"], "asset_id": asset["id"],
                                    "source": "newsletter", "utm": utm, "experiment_id": "calculator_soft_gate", "variant": "control",
                                    "provenance": "synthetic_demo"})
        handoff = studio.stage_crm(lead["id"])
        studio.enroll(lead["id"], "educational")
        studio.advance()
        account = "demo-account-001"
        for kind in ("account_created", "first_demo_created", "first_demo_published", "demo_embedded_or_shared"):
            pql_result = studio.product_event({"account_id": account, "event_type": kind, "visitor_id": visitor,
                                               "session_id": session, "lead_id": lead["id"], "campaign_id": campaign["id"]})
        studio.advance()
        handoff = studio.stage_crm(lead["id"])
        return {"evidence_count": len(selected["evidence_ids"]), "opportunity_id": selected["id"],
                "campaign_id": campaign["id"], "asset_id": asset["id"], "tracked_link": studio.tracked_link(campaign["id"], asset["id"]),
                "calculator_capacity_value": result["annual_capacity_value"], "lead_id": lead["id"],
                "qualification": lead["qualification"], "crm_status": handoff["status"],
                "pql": pql_result, "outbox_count": len(studio.all("outbox")),
                "paid_expected_customers_fractional": plan["scenarios"]["base"]["expected_customers_fractional"],
                "counts": {key: len(studio.all(key)) for key in ("campaigns", "assets", "leads", "events", "product_events", "crm_stage", "outbox", "paid_plans")},
                "provenance": "observed market evidence → local actions → simulated product milestones; no external commercial outcomes"}
    finally:
        studio.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/module_03_connected.sqlite")
    parser.add_argument("--evidence-db", default="data/observed/market_intelligence.db")
    args = parser.parse_args()
    print(json.dumps(run(args.db, args.evidence_db), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
