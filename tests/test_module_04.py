import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import shutil
import sqlite3

from src.attribution.engine import attribution, resolve_journeys
from src.acquisition.offers import offer_for
from src.acquisition.studio import Studio
from src.integrations.slack_preview import format_report
from src.integrations.postgres import PostgresAdapter
from src.integrations.portfolio_sync import build_manifest, summarize
from src.integrations.salesforce import SalesforceAdapter, build_crm_plan, plan_summary
from src.integrations.slack import SlackReporter


class ModuleFourTests(unittest.TestCase):
    def test_models_reconcile_and_identity_stays_separate(self):
        events = [
            {"event_id": "a", "timestamp": "2026-01-01T00:00:00Z", "visitor_id": "v1", "event_type": "landing_viewed", "campaign_id": "c1", "utm": {}, "provenance": "synthetic_lifecycle"},
            {"event_id": "b", "timestamp": "2026-01-02T00:00:00Z", "visitor_id": "v1", "lead_id": "l1", "event_type": "cta_clicked", "campaign_id": "c2", "utm": {}, "provenance": "synthetic_lifecycle"},
            {"event_id": "c", "timestamp": "2026-01-02T00:00:00Z", "visitor_id": "v2", "lead_id": "l2", "event_type": "landing_viewed", "campaign_id": "c3", "utm": {}, "provenance": "synthetic_lifecycle"},
        ]
        self.assertEqual(len(resolve_journeys(events)), 2)
        opportunities = [{"id": "o1", "lead_id": "l1", "amount": 100, "stage": "closed_won", "provenance": "synthetic_lifecycle"},
                         {"id": "o2", "lead_id": "unmatched", "amount": 50, "stage": "open", "provenance": "synthetic_lifecycle"}]
        result = attribution(events, opportunities, "synthetic_lifecycle")
        self.assertEqual(result["attributed_amount"], 100)
        self.assertEqual(result["unattributed_amount"], 50)
        self.assertEqual(result["models"]["first_touch"], {"c1": 100})
        self.assertEqual(result["models"]["last_touch"], {"c2": 100})
        self.assertEqual(sum(result["models"]["linear"].values()), 100)

    def test_offer_alignment(self):
        self.assertEqual(offer_for("How to create a polished demo")["slug"], "demo-guide")
        self.assertEqual(offer_for("Reduce repetitive live demos")["slug"], "calculator")
        self.assertEqual(offer_for("Compare competitor alternatives")["slug"], "comparison-guide")
        self.assertEqual(offer_for("Customer onboarding")["slug"], "onboarding-guide")

    def test_event_replay_and_private_commercial_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            studio = Studio(str(Path(directory) / "local.sqlite"), str(Path(directory) / "missing.sqlite"))
            event = {"event_id": "same", "event_type": "landing_viewed", "visitor_id": "v", "session_id": "s"}
            self.assertEqual(studio.event(event), studio.event(event))
            self.assertEqual(len(studio.all("events")), 1)
            lead = studio.capture_lead({"email": "someone@example.com", "company": "Example", "visitor_id": "v", "session_id": "s"})
            with self.assertRaises(ValueError):
                studio.record_opportunity({"lead_id": lead["id"], "amount": 100, "stage": "closed_won"})
            first = studio.run_workflow("inbound", "same-run")
            self.assertEqual(first, studio.run_workflow("inbound", "same-run"))
            self.assertEqual(len(studio.all("integration_audit")), 1)
            studio.close()

    def test_slack_preview_and_workflows_are_local(self):
        report = {"provenance": "synthetic_lifecycle", "counts": {k: 0 for k in ("landing_viewed", "calculator_completed", "qualified_lead", "signup", "first_demo_published")},
                  "leads": 0, "opportunities": 0, "pipeline": 0, "revenue": 0, "attribution": {"coverage": None}}
        self.assertIn("synthetic", format_report(report, [], "weekly").lower())
        files = list(Path("workflows").glob("module_04_*.json"))
        self.assertEqual(len(files), 4)
        for path in files:
            workflow = json.loads(path.read_text(encoding="utf-8"))
            self.assertFalse(workflow["active"])
            self.assertTrue(all("127.0.0.1" in n["parameters"]["url"] for n in workflow["nodes"] if n["type"] == "n8n-nodes-base.httpRequest"))

    def test_postgres_adapter_defaults_to_dry_run(self):
        adapter = PostgresAdapter("postgresql://unused:unused@localhost/unused")
        record = {"id": "fictional-campaign", "opportunity_id": "op-1", "motion": "creation",
                  "objective": "education", "status": "draft", "payload": {"provenance": "synthetic_lifecycle"}}
        preview = adapter.upsert("campaigns", [record])
        self.assertEqual(preview["status"], "dry_run")
        self.assertFalse(preview["write_enabled"])
        with self.assertRaises(ValueError):
            adapter.upsert("convert_engine.leads", [record])
        with self.assertRaises(PermissionError):
            adapter.sync({})

    def test_portfolio_manifest_reconciles_and_rejects_private_contact(self):
        manifest = build_manifest("data/observed/market_intelligence.db", "data/module_04_portfolio_final.sqlite")
        summary = summarize(manifest)
        self.assertEqual(summary["observed_evidence"], 73)
        self.assertEqual(summary["tables"]["growth_events"], 937)
        self.assertEqual(summary["opportunity_amount"], summary["attributed_amount_by_model"]["linear"])
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "fictional.sqlite"
            shutil.copyfile("data/module_04_portfolio_final.sqlite", destination)
            db = sqlite3.connect(destination)
            row = db.execute("SELECT id,payload FROM leads LIMIT 1").fetchone()
            item = json.loads(row[1]); item["email"] = "personal@outside.test"
            db.execute("UPDATE leads SET payload=? WHERE id=?", (json.dumps(item), row[0]))
            db.commit(); db.close()
            with self.assertRaises(ValueError):
                build_manifest("data/observed/market_intelligence.db", destination)

    def test_salesforce_plan_is_fictional_and_outreach_disabled(self):
        plan = build_crm_plan("data/module_04_portfolio_final.sqlite", limit=2)
        summary = plan_summary(plan)
        self.assertEqual(summary["counts"], {"Account": 2, "Campaign": 2, "Contact": 2, "CampaignMember": 2, "Opportunity": 2})
        self.assertEqual(summary["fictional_opportunity_amount"], 12500)
        self.assertEqual(sum(row["Supademo_PQL_Status__c"] for row in plan["objects"]["Contact"]), 1)
        self.assertEqual(sum(row["Supademo_Consent__c"] for row in plan["objects"]["Contact"]), 1)
        self.assertTrue(all(row["HasOptedOutOfEmail"] for row in plan["objects"]["Contact"]))
        self.assertTrue(all(not row["IsActive"] for row in plan["objects"]["Campaign"]))

    def test_slack_test_dispatch_suppresses_replay(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {"SUPADEMO_ALLOW_SLACK_SEND": "YES"}):
            reporter = SlackReporter("https://example.com/webhook", str(Path(directory) / "ledger.sqlite"))
            response = Mock(text="ok")
            response.raise_for_status.return_value = None
            with patch("src.integrations.slack.httpx.post", return_value=response) as send:
                self.assertTrue(reporter.send_test("synthetic report", idempotency_key="once", approved=True)["sent"])
                self.assertEqual(reporter.send_test("synthetic report", idempotency_key="once", approved=True)["status"], "duplicate_suppressed")
                send.assert_called_once()

    def test_salesforce_permission_gap_blocks_all_record_writes(self):
        plan = build_crm_plan("data/module_04_portfolio_final.sqlite", limit=1)
        adapter = SalesforceAdapter.__new__(SalesforceAdapter)
        adapter.allow_write = True
        adapter.preflight = lambda _: {"metadata_deployed": True, "object_permissions": {"Campaign": {"createable": False, "updateable": False}}}
        with patch.dict("os.environ", {"SUPADEMO_ALLOW_SALESFORCE_WRITE": "YES"}):
            with self.assertRaises(PermissionError):
                adapter.sync(plan)

    def test_slack_timeout_marks_delivery_uncertain(self):
        import httpx
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {"SUPADEMO_ALLOW_SLACK_SEND": "YES"}):
            reporter = SlackReporter("https://example.com/webhook", str(Path(directory) / "ledger.sqlite"))
            with patch("src.integrations.slack.httpx.post", side_effect=httpx.TimeoutException("timeout")) as send:
                with self.assertRaises(RuntimeError):
                    reporter.send_test("synthetic", idempotency_key="uncertain", approved=True)
                self.assertEqual(reporter.send_test("synthetic", idempotency_key="uncertain", approved=True)["prior_status"], "uncertain")
                send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
