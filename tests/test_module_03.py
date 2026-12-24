import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
import httpx

from scripts.module_03_demo import run as demo_run
from scripts.module_03_api import Handler
from src.acquisition.activation import pql
from src.acquisition.calculator import calculate
from src.acquisition.economics import allocate, paid_scenario, scenarios
from src.acquisition.experiments import assign, report
from src.acquisition.qualification import qualify
from src.acquisition.studio import Studio
from src.shared.evidence import Evidence
from src.shared.module_02_store import ModuleTwoStore
from src.shared.storage import LocalStore


ASSUMPTIONS = {"model":"cpc","budget":1000,"cpc":5,"lead_rate":.1,"qualification_rate":.5,
               "opportunity_rate":.2,"close_rate":.1,"revenue_per_customer":4000,"gross_margin":.75}


def local_studio(temp):
    evidence_db = str(Path(temp) / "evidence.sqlite")
    source = LocalStore(evidence_db)
    item = Evidence("https://example.org/research", "How can teams create product demos?",
                    "Teams want to create interactive product demos.", "community", "manual_import")
    source.upsert_evidence(item)
    source.close()
    module2 = ModuleTwoStore(evidence_db)
    module2.save("m2_search_opportunity", "op-1", {"id":"op-1","question":"How can teams create product demos?",
                "topic":"demo creation","stage":"problem-aware","search_intent":"informational",
                "evidence_ids":[item.id],"source_urls":[item.source_url],"score_proxy":60})
    module2.close()
    return Studio(str(Path(temp)/"studio.sqlite"), evidence_db), item


class ModuleThreeTests(unittest.TestCase):
    def test_acquisition_economics(self):
        r = paid_scenario(ASSUMPTIONS)
        self.assertEqual(r["clicks"], 200)
        self.assertEqual(r["expected_leads"], 20)
        self.assertAlmostEqual(r["expected_customers_fractional"], .2)
        self.assertAlmostEqual(r["expected_revenue"], 800)
        self.assertEqual(r["cpl"], 50)
        self.assertEqual(r["break_even_roas"], 1/.75)
        self.assertEqual(r["estimated_gross_profit_after_ads"], -400)
        self.assertLess(scenarios(ASSUMPTIONS)["conservative"]["expected_customers_fractional"], .2)
        cpm = paid_scenario({**ASSUMPTIONS,"model":"cpm","cpm":20,"ctr":.01})
        self.assertEqual(cpm["impressions"], 50000)
        self.assertEqual(cpm["clicks"], 500)
        self.assertEqual(len(allocate(1000,[{**ASSUMPTIONS,"share":.4,"channel":"google_search"},
                                            {**ASSUMPTIONS,"share":.6,"channel":"linkedin"}])),2)
        self.assertIsNone(paid_scenario({**ASSUMPTIONS,"budget":0})["cpl"])
        with self.assertRaises(ValueError):
            paid_scenario({**ASSUMPTIONS,"lead_rate":1.2})

    def test_calculator_separates_capacity_and_revenue(self):
        result = calculate({"monthly_visitors":5000,"monthly_live_demos":80,"average_demo_minutes":30,
                            "hourly_team_cost":75,"replaceable_share":.35,
                            "conversion_scenario":{"incremental_conversion_rate":.001,"revenue_per_conversion":1000}})
        self.assertEqual(result["potential_hours_recovered_annual"],168)
        self.assertEqual(result["annual_capacity_value"],12600)
        self.assertEqual(result["optional_conversion_scenario"]["incremental_revenue_expected_annual"],60000)
        self.assertNotIn("total_benefit",result)

    def test_campaign_utm_and_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            studio,item=local_studio(temp)
            c=studio.create_campaign({"opportunity_id":"op-1","objective":"education","idempotency_key":"same"})
            self.assertEqual(studio.create_campaign({"opportunity_id":"op-1","objective":"education","idempotency_key":"same"})["id"],c["id"])
            self.assertEqual(c["evidence_ids"],[item.id])
            self.assertEqual(c["motion"],"creation")
            self.assertIn("utm_campaign="+c["id"],studio.tracked_link(c["id"]))
            a=studio.save_asset({"campaign_id":c["id"],"asset_type":"newsletter","body":"Edited local draft"})
            self.assertEqual(studio.approve_asset(a["id"],"Reviewer")["status"],"approved_local_only")
            self.assertEqual(studio.save_asset({"id":a["id"],"campaign_id":c["id"],"asset_type":"newsletter","body":"New edit"})["status"],"draft_human_review")
            studio.close()

    def test_lead_dedup_consent_and_qualification(self):
        with tempfile.TemporaryDirectory() as temp:
            studio,_=local_studio(temp)
            campaign=studio.create_campaign({"opportunity_id":"op-1","objective":"lead_capture"})
            studio.event({"event_id":"visit","event_type":"landing_viewed","visitor_id":"v","session_id":"s","campaign_id":campaign["id"],"utm":{"source":"search"}})
            studio.event({"event_id":"calc","event_type":"calculator_completed","visitor_id":"v","session_id":"s","campaign_id":campaign["id"]})
            payload={"email":"  Person@Example.org ","company":"Example Co","role":"Marketing","company_size":"11-50",
                     "problem":"repetitive demos","visitor_id":"v","session_id":"s","campaign_id":campaign["id"],
                     "marketing_consent":False,"source":"search"}
            lead=studio.capture_lead(payload)
            self.assertEqual(lead["qualification"]["status"],"qualified")
            self.assertEqual(lead["marketing_consent"],False)
            self.assertIsNone(lead["consent_at"])
            self.assertEqual(len(studio.all("leads")),1)
            self.assertEqual(len(studio.db.execute("SELECT * FROM enrollments").fetchall()),0)
            again=studio.capture_lead({**payload,"email":"person@example.org","marketing_consent":True})
            self.assertEqual(again["id"],lead["id"])
            self.assertTrue(again["consent_at"])
            self.assertEqual(again["first_touch"]["event_id"],"visit")
            self.assertEqual(len(studio.all("leads")),1)
            self.assertEqual(len(studio.db.execute("SELECT * FROM companies").fetchall()),1)
            self.assertEqual(len(studio.db.execute("SELECT * FROM enrollments").fetchall()),2)
            handoff=studio.stage_crm(lead["id"])
            self.assertEqual(handoff["source"],"search")
            self.assertEqual(handoff["evidence_ids"],campaign["evidence_ids"])
            studio.close()

    def test_pql_replay_and_nurture(self):
        with tempfile.TemporaryDirectory() as temp:
            studio,_=local_studio(temp)
            campaign=studio.create_campaign({"opportunity_id":"op-1","objective":"education"})
            lead=studio.capture_lead({"email":"demo@example.org","company":"Example Co","visitor_id":"v","session_id":"s",
                                      "campaign_id":campaign["id"],"marketing_consent":True})
            studio.enroll(lead["id"],"educational")
            studio.enroll(lead["id"],"educational")
            studio.save_sequence({"id":"custom_publish","segment":"trial_user","trigger":"first_demo_published",
                                  "steps":[{"delay_days":0,"subject":"Review your published demo"}]})
            queued=studio.advance()
            self.assertTrue(queued)
            self.assertEqual(len(studio.advance()),0)
            for kind in ("account_created","first_demo_created","first_demo_published","demo_embedded_or_shared"):
                current=studio.product_event({"account_id":"acct","event_type":kind,"lead_id":lead["id"]})
            studio.product_event({"account_id":"acct","event_type":"demo_embedded_or_shared","lead_id":lead["id"]})
            self.assertEqual(current["score"],65)
            self.assertTrue(current["is_pql"])
            self.assertEqual(len(studio.all("product_events")),4)
            self.assertEqual(len(studio.db.execute("SELECT * FROM enrollments").fetchall()),3)
            studio.close()

    def test_event_replay_and_experiment(self):
        with tempfile.TemporaryDirectory() as temp:
            studio,_=local_studio(temp)
            e={"event_id":"fixed","event_type":"landing_viewed","visitor_id":"v","session_id":"s","variant":"control","experiment_id":"calculator_soft_gate"}
            studio.event(e);studio.event(e)
            self.assertEqual(len(studio.all("events")),1)
            self.assertEqual(assign("v"),assign("v"))
            self.assertEqual(studio.experiment()["arms"]["control"]["sample_size"],1)
            self.assertEqual(studio.experiment()["statistical_claim"],"insufficient evidence")
            studio.close()

    def test_connected_journey_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            studio,item=local_studio(temp)
            studio.close()
            db=str(Path(temp)/"journey.sqlite")
            evidence_db=str(Path(temp)/"evidence.sqlite")
            first=demo_run(db,evidence_db)
            second=demo_run(db,evidence_db)
            self.assertEqual(first["campaign_id"],second["campaign_id"])
            self.assertEqual(first["counts"],second["counts"])
            self.assertTrue(second["pql"]["is_pql"])
            self.assertEqual(second["crm_status"],"staged_local_only")

    def test_local_http_api_journey(self):
        with tempfile.TemporaryDirectory() as temp:
            studio,_=local_studio(temp)
            db=str(studio.path)
            evidence_db=str(studio.evidence_db)
            studio.close()
            class QuietHandler(Handler):
                def log_message(self,*args):
                    pass
            QuietHandler.db,QuietHandler.evidence_db=db,evidence_db
            server=ThreadingHTTPServer(("127.0.0.1",0),QuietHandler)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}",trust_env=False,timeout=5) as client:
                    self.assertTrue(client.get("/api/health").json()["ok"])
                    self.assertEqual(len(client.get("/api/bootstrap").json()["opportunities"]),1)
                    campaign=client.post("/api/campaigns",json={"opportunity_id":"op-1","objective":"education"}).json()
                    self.assertIn("id",campaign)
                    asset=client.post("/api/assets",json={"campaign_id":campaign["id"],"asset_type":"newsletter"}).json()
                    self.assertEqual(asset["origin"],"deterministic_template")
                    result=client.post("/api/calculator",json={"monthly_visitors":1000,"monthly_live_demos":20,
                        "average_demo_minutes":30,"hourly_team_cost":50,"replaceable_share":.5}).json()
                    self.assertEqual(result["annual_capacity_value"],3000)
                    for kind in ("landing_viewed","calculator_completed"):
                        self.assertEqual(client.post("/api/events",json={"event_type":kind,"visitor_id":"v","session_id":"s",
                            "campaign_id":campaign["id"]}).status_code,200)
                    lead=client.post("/api/leads",json={"email":"api@example.org","company":"Example",
                        "visitor_id":"v","session_id":"s","campaign_id":campaign["id"],"marketing_consent":False}).json()
                    self.assertIn("id",lead)
                    self.assertEqual(len(client.get("/api/bootstrap").json()["leads"]),1)
                    self.assertEqual(client.post("/api/nurture/enroll",json={"lead_id":lead["id"],"sequence_id":"educational"}).status_code,400)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
