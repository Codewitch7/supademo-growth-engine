"""Local growth operations store. No external sends, ad spend or CRM writes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlencode
from uuid import uuid4

from src.acquisition.activation import pql
from src.acquisition.calculator import calculate
from src.acquisition.economics import paid_scenario, scenarios
from src.acquisition.experiments import assign, report as experiment_report
from src.acquisition.qualification import qualify


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:64]


ASSET_TYPES = ("seo_article", "comparison", "linkedin", "community_response", "newsletter", "paid_ad", "landing_page")
MOTIONS = {"creation": ("education", "awareness", "activation"), "capture": ("lead_capture", "trial_signup", "demo_request")}
CHANNELS = ("organic_search", "commercial_seo", "geo_aeo", "linkedin", "reddit", "newsletter", "product_website", "google_search", "retargeting")
EVENT_TYPES = {"content_viewed", "campaign_clicked", "cta_clicked", "landing_viewed", "calculator_started", "calculator_completed", "form_submitted", "pql_milestone", "opportunity_created", "closed_won", "closed_lost",
               "signup", "qualified_lead", "crm_staged", "newsletter_previewed", "newsletter_test_clicked", "account_created",
               "first_demo_created", "first_demo_published", "demo_embedded_or_shared", "external_demo_engagement", "team_member_invited"}


class Studio:
    def __init__(self, path: str = "data/module_03.sqlite", evidence_db: str = "data/observed/market_intelligence.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.evidence_db = Path(evidence_db)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS campaigns(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,payload TEXT NOT NULL,
            FOREIGN KEY(campaign_id) REFERENCES campaigns(id));
          CREATE TABLE IF NOT EXISTS companies(id TEXT PRIMARY KEY,name_norm TEXT UNIQUE NOT NULL,display_name TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS leads(id TEXT PRIMARY KEY,email_norm TEXT UNIQUE NOT NULL,company_id TEXT,
            payload TEXT NOT NULL, FOREIGN KEY(company_id) REFERENCES companies(id));
          CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,timestamp TEXT NOT NULL,visitor_id TEXT NOT NULL,
            lead_id TEXT,campaign_id TEXT,event_type TEXT NOT NULL,provenance TEXT NOT NULL,payload TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS events_visitor_idx ON events(visitor_id,timestamp);
          CREATE INDEX IF NOT EXISTS events_lead_idx ON events(lead_id,timestamp);
          CREATE TABLE IF NOT EXISTS product_events(id TEXT PRIMARY KEY,account_id TEXT NOT NULL,event_type TEXT NOT NULL,
            timestamp TEXT NOT NULL,payload TEXT NOT NULL,UNIQUE(account_id,event_type));
          CREATE TABLE IF NOT EXISTS crm_stage(lead_id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS sequences(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS enrollments(id TEXT PRIMARY KEY,lead_id TEXT NOT NULL,sequence_id TEXT NOT NULL,
            step_index INTEGER NOT NULL,next_due TEXT NOT NULL,UNIQUE(lead_id,sequence_id));
          CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,enrollment_id TEXT NOT NULL,step_index INTEGER NOT NULL,
            payload TEXT NOT NULL,UNIQUE(enrollment_id,step_index));
          CREATE TABLE IF NOT EXISTS paid_plans(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS experiments(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS opportunities(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS experiment_backlog(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS integration_audit(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        """)
        self._seed_sequences()
        self._seed_experiment()

    def close(self):
        self.db.close()

    def _put(self, table: str, key: str, payload: dict, extra: tuple = ()) -> None:
        if table == "campaigns":
            self.db.execute("INSERT INTO campaigns VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (key,json.dumps(payload)))
        elif table == "assets":
            self.db.execute("INSERT INTO assets VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (key,payload["campaign_id"],json.dumps(payload)))
        elif table == "paid_plans":
            self.db.execute("INSERT INTO paid_plans VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (key,json.dumps(payload)))
        else:
            raise ValueError("Unsupported table")
        self.db.commit()

    def all(self, table: str) -> list[dict]:
        if table not in ("campaigns","assets","leads","events","product_events","crm_stage","sequences","outbox","paid_plans","opportunities","experiment_backlog","integration_audit"):
            raise ValueError("Unsupported table")
        return [json.loads(r[0]) for r in self.db.execute(f"SELECT payload FROM {table}")]

    def one(self, table: str, key: str) -> dict | None:
        if table not in ("campaigns","assets","leads","crm_stage","paid_plans"):
            raise ValueError("Unsupported table")
        row = self.db.execute(f"SELECT payload FROM {table} WHERE id=?" if table != "crm_stage" else "SELECT payload FROM crm_stage WHERE lead_id=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def opportunities(self) -> list[dict]:
        if not self.evidence_db.exists():
            return []
        connection = sqlite3.connect(f"file:{self.evidence_db.resolve().as_posix()}?mode=ro", uri=True)
        try:
            return [json.loads(r[0]) for r in connection.execute("SELECT payload FROM m2_search_opportunity")]
        except sqlite3.OperationalError:
            return []
        finally:
            connection.close()

    def evidence_for(self, ids: list[str]) -> list[dict]:
        if not ids or not self.evidence_db.exists():
            return []
        connection = sqlite3.connect(f"file:{self.evidence_db.resolve().as_posix()}?mode=ro", uri=True)
        try:
            marks = ",".join("?" for _ in ids)
            return [json.loads(r[0]) for r in connection.execute(f"SELECT payload FROM evidence WHERE id IN ({marks})", ids)]
        finally:
            connection.close()

    def create_campaign(self, data: dict) -> dict:
        op = next((x for x in self.opportunities() if x["id"] == data.get("opportunity_id")), None)
        if not op:
            raise ValueError("Select an existing content opportunity")
        objective = data.get("objective", "education")
        if objective not in MOTIONS["creation"] + MOTIONS["capture"]:
            raise ValueError("Invalid campaign objective")
        motion = "creation" if objective in MOTIONS["creation"] else "capture"
        channels = data.get("channels") or (["organic_search", "linkedin"] if motion == "creation" else ["organic_search", "google_search"])
        if not isinstance(channels, list) or any(c not in CHANNELS for c in channels):
            raise ValueError("Invalid channel")
        key = data.get("idempotency_key") or str(uuid4())
        campaign_id = "camp-" + hashlib.sha256(key.encode()).hexdigest()[:16]
        existing = self.one("campaigns", campaign_id)
        if existing:
            return existing
        from src.acquisition.offers import offer_for
        recommended = offer_for(op["question"], op.get("topic", ""))
        campaign = {"id": campaign_id, "name": (data.get("name") or op["question"])[:120],
                    "opportunity_id": op["id"], "problem": op["question"], "audience": data.get("audience") or "B2B SaaS growth and sales teams",
                    "positioning": data.get("positioning") or "Explore self-service product education options with evidence-backed context.",
                    "offer": data.get("offer") or recommended["offer"], "cta": data.get("cta") or recommended["cta"], "resource_slug": recommended["slug"],
                    "objective": objective, "motion": motion, "secondary_motion": data.get("secondary_motion") if data.get("secondary_motion") in ("creation","capture") else None,
                    "channels": channels, "buying_stage": op["stage"], "evidence_ids": op["evidence_ids"], "source_urls": op["source_urls"],
                    "status": "draft_human_review", "hypothesis": True, "created_at": now(),
                    "kpis": ["qualified engagement", "content reach"] if motion == "creation" else ["qualified leads", "calculator completion"],
                    "measurement_limits": "Creation effects may precede conversion and cannot be judged by last-click leads alone." if motion == "creation" else "Local leads are not actual revenue."}
        campaign["secondary_kpis"] = (["qualified engagement", "content reach"] if campaign["secondary_motion"] == "creation" else ["qualified leads", "calculator completion"] if campaign["secondary_motion"] == "capture" else [])
        self._put("campaigns", campaign_id, campaign)
        return campaign

    def seed_campaigns(self) -> list[dict]:
        candidates = self.opportunities()
        seeds = [
            ("Cost of repetitive product demos", "demo creation", "education", ["organic_search","linkedin","newsletter"]),
            ("Self-service buyer education", "demo distribution", "education", ["organic_search","product_website"]),
            ("Affordable interactive demo alternatives", "comparisons and alternatives", "lead_capture", ["organic_search","google_search"]),
            ("Product onboarding and activation", "onboarding", "activation", ["newsletter","product_website"]),
        ]
        created = []
        for name, topic, objective, channels in seeds:
            match = next((x for x in candidates if x["topic"] == topic), None)
            if match:
                created.append(self.create_campaign({"name": name, "opportunity_id": match["id"], "objective": objective,
                                                     "channels": channels, "idempotency_key": "seed:" + slug(name)}))
        return created

    def update_campaign(self, data: dict) -> dict:
        campaign = self.one("campaigns", data.get("id", ""))
        if not campaign:
            raise ValueError("Campaign not found")
        for field in ("name", "audience", "positioning", "offer", "cta"):
            if field in data:
                if not isinstance(data[field], str) or not data[field].strip() or len(data[field]) > 500:
                    raise ValueError(f"Invalid {field}")
                campaign[field] = data[field].strip()
        if "secondary_motion" in data:
            if data["secondary_motion"] not in (None, "", "creation", "capture"):
                raise ValueError("Invalid secondary motion")
            campaign["secondary_motion"] = data["secondary_motion"] or None
            campaign["secondary_kpis"] = (["qualified engagement", "content reach"] if campaign["secondary_motion"] == "creation" else ["qualified leads", "calculator completion"] if campaign["secondary_motion"] == "capture" else [])
        if "channels" in data:
            if not isinstance(data["channels"], list) or any(c not in CHANNELS for c in data["channels"]):
                raise ValueError("Invalid channels")
            campaign["channels"] = data["channels"]
        campaign["updated_at"] = now()
        self._put("campaigns", campaign["id"], campaign)
        return campaign

    def asset_template(self, campaign_id: str, asset_type: str) -> dict:
        campaign = self.one("campaigns", campaign_id)
        if not campaign or asset_type not in ASSET_TYPES:
            raise ValueError("Campaign or asset type not found")
        problem = campaign["problem"]
        base = {"seo_article": f"# {problem}\n\nA practical guide for {campaign['audience']}.\n\n## The problem\n{problem}\n\n## Options to evaluate\nUse the cited sources to compare approaches. Verify product claims before publication.\n\n## Next step\n{campaign['cta']}",
                "comparison": f"# Comparing ways to solve: {problem}\n\nCompare workflows, fit, pricing and limitations using cited sources. Do not assume any vendor claim is independent testimony.\n\n{campaign['cta']}",
                "linkedin": f"How much time does your team spend repeating product demos?\n\n{problem}\n\nA useful starting point: map which questions buyers could answer through self-service education.\n\n{campaign['cta']}",
                "community_response": f"One approach to {problem.lower()} is to map the buyer's questions first, then test a self-service walkthrough. Compare tools against your workflow and budget. This draft requires community-rule and factual review.",
                "newsletter": f"Hi,\n\n{problem}\n\nThis week's practical idea: identify the most repeated demo questions and make one clear self-service resource.\n\n{campaign['cta']}\n\n— Growth Studio",
                "paid_ad": f"Headline: Reduce repetitive demo work\nDescription: Explore a practical calculator for product-demo capacity. {campaign['cta']}",
                "landing_page": f"Headline: Explore the cost of repetitive demos\nSubhead: Estimate potential team capacity you could recover.\nCTA: {campaign['cta']}"}[asset_type]
        from src.acquisition.offers import RESOURCES
        resource = RESOURCES.get(campaign.get("resource_slug"), RESOURCES["demo-guide"])
        checklist = "\n".join(f"{i}. {step}" for i, step in enumerate(resource["steps"], 1))
        citations = "\n".join(f"- {url}" for url in campaign.get("source_urls", [])[:2])
        if asset_type == "newsletter":
            base = (f"# FIELD NOTES / {campaign['name']}\n\nHi,\n\nStart with one buyer task when approaching {problem.lower()}. "
                    "Choose a question the audience asks repeatedly. Make its answer visible in a short walkthrough.\n\n"
                    f"## Try this this week\n{checklist}\n\n## Measure what matters\n"
                    "Ask someone unfamiliar to complete the task without coaching. Note where they hesitate and whether they can name a useful next step.\n\n"
                    f"## Source reading\n{citations}\n\n{campaign['cta']}: {campaign['offer']}\n\n— Growth Studio")
        elif asset_type in ("seo_article", "comparison", "linkedin", "paid_ad", "landing_page"):
            intro = f"{resource['title']}. For {problem.lower()}, begin with a buyer task and test it with a new viewer."
            if asset_type == "paid_ad":
                base = f"Headline: {resource['title']}\nDescription: A practical worksheet for {campaign['audience']}.\nCTA: {campaign['cta']}"
            elif asset_type == "linkedin":
                base = f"{intro}\n\nHere is a practical sequence:\n{checklist}\n\nWhich step causes the most friction in your workflow?"
            else:
                base = f"# {resource['title']}\n\n{intro}\n\n## Practical steps\n{checklist}\n\n## Check the result\nAsk a new viewer to complete the task without help. Record hesitation, understanding and next action.\n\n## Source references\n{citations}\n\n{campaign['cta']}"
        asset_id = "asset-" + hashlib.sha256((campaign_id + ":" + asset_type).encode()).hexdigest()[:16]
        return {"id": asset_id, "campaign_id": campaign_id, "asset_type": asset_type, "title": campaign["name"],
                "subject": f"A practical way to tackle {campaign['name'].lower()}" if asset_type == "newsletter" else "",
                "preview_text": f"A focused checklist and source links for {campaign['offer'].lower()}." if asset_type == "newsletter" else "",
                "body": base, "audience": campaign["audience"], "segment": "prospect", "problem": problem,
                "positioning": campaign["positioning"], "offer": campaign["offer"], "cta": campaign["cta"],
                "channel": asset_type, "buying_stage": campaign["buying_stage"], "evidence_ids": campaign["evidence_ids"],
                "source_urls": campaign["source_urls"], "status": "draft_human_review", "origin": "deterministic_template",
                "approved_at": None, "updated_at": now()}

    def save_asset(self, data: dict) -> dict:
        campaign_id = data.get("campaign_id")
        asset_type = data.get("asset_type")
        existing = self.one("assets", data.get("id", "")) if data.get("id") else None
        asset = existing or self.asset_template(campaign_id, asset_type)
        for field in ("title","subject","preview_text","body","audience","segment","positioning","offer","cta"):
            if field in data:
                if not isinstance(data[field], str) or len(data[field]) > (20000 if field == "body" else 500):
                    raise ValueError(f"Invalid {field}")
                asset[field] = data[field]
        if asset.get("segment") not in ("prospect","trial_user","customer"):
            raise ValueError("Invalid audience segment")
        asset["status"] = "draft_human_review"
        asset["approved_at"] = None
        asset["updated_at"] = now()
        self._put("assets", asset["id"], asset)
        return asset

    def approve_asset(self, asset_id: str, reviewer: str) -> dict:
        asset = self.one("assets", asset_id)
        if not asset or not reviewer.strip():
            raise ValueError("Asset and human reviewer are required")
        asset["status"] = "approved_local_only"
        asset["approved_at"] = now()
        asset["approved_by"] = reviewer.strip()[:100]
        self._put("assets", asset_id, asset)
        return asset

    def tracked_link(self, campaign_id: str, asset_id: str = "", base: str = "http://127.0.0.1:5173/landing") -> str:
        if not self.one("campaigns", campaign_id):
            raise ValueError("Campaign not found")
        campaign = self.one("campaigns", campaign_id)
        base = base if campaign.get("resource_slug") == "calculator" else "http://127.0.0.1:5173/resource/" + campaign.get("resource_slug", "demo-guide")
        query = urlencode({"campaign": campaign_id, "asset": asset_id, "utm_source": "growth_studio",
                           "utm_medium": "portfolio_demo", "utm_campaign": campaign_id})
        return base + "?" + query

    def event(self, data: dict) -> dict:
        kind = data.get("event_type")
        if kind not in EVENT_TYPES:
            raise ValueError("Unknown event type")
        visitor = str(data.get("visitor_id") or "").strip()
        session = str(data.get("session_id") or "").strip()
        if not visitor or not session or len(visitor) > 128 or len(session) > 128:
            raise ValueError("Visitor and session IDs are required")
        if not isinstance(data.get("utm") or {}, dict):
            raise ValueError("UTM parameters must be an object")
        if data.get("consent_state", "unknown") not in ("unknown","granted","not_granted"):
            raise ValueError("Invalid consent state")
        provenance = data.get("provenance", "actual_local")
        if provenance not in ("actual_local","simulated_product_activity","synthetic_experiment","synthetic_demo","synthetic_lifecycle"):
            raise ValueError("Invalid event provenance")
        event_id = str(data.get("event_id") or uuid4())
        if len(event_id) > 128:
            raise ValueError("Event ID is too long")
        payload = {"event_id": event_id, "timestamp": data.get("timestamp") or now(), "visitor_id": visitor,
                   "session_id": session, "lead_id": data.get("lead_id"), "account_id": data.get("account_id"),
                   "campaign_id": data.get("campaign_id"), "asset_id": data.get("asset_id"),
                   "opportunity_id": data.get("opportunity_id"),
                   "utm": {k: str((data.get("utm") or {}).get(k, ""))[:200] for k in ("source","medium","campaign","term","content")},
                   "event_type": kind, "consent_state": data.get("consent_state", "unknown"), "provenance": provenance,
                   "variant": data.get("variant"), "experiment_id": data.get("experiment_id")}
        datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))
        self.db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?)",
                        (event_id,payload["timestamp"],visitor,payload["lead_id"],payload["campaign_id"],kind,provenance,json.dumps(payload)))
        self.db.commit()
        row = self.db.execute("SELECT payload FROM events WHERE id=?",(event_id,)).fetchone()
        return json.loads(row[0])

    def visitor_events(self, visitor_id: str) -> list[dict]:
        return [json.loads(r[0]) for r in self.db.execute("SELECT payload FROM events WHERE visitor_id=? ORDER BY timestamp,id",(visitor_id,))]

    def capture_lead(self, data: dict) -> dict:
        email = str(data.get("email") or "").strip().lower()
        if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("Valid email required")
        company = str(data.get("company") or "").strip()[:200]
        if not company:
            raise ValueError("Company required")
        if data.get("campaign_id") and not self.one("campaigns", data["campaign_id"]):
            raise ValueError("Campaign not found")
        if data.get("asset_id"):
            asset = self.one("assets", data["asset_id"])
            if not asset or asset["campaign_id"] != data.get("campaign_id"):
                raise ValueError("Asset does not belong to campaign")
        visitor = str(data.get("visitor_id") or "").strip()
        session = str(data.get("session_id") or "").strip()
        if not visitor or not session:
            raise ValueError("Visitor and session IDs are required")
        company_norm = re.sub(r"\s+", " ", company.casefold())
        company_id = "co-" + hashlib.sha256(company_norm.encode()).hexdigest()[:16]
        self.db.execute("INSERT OR IGNORE INTO companies VALUES (?,?,?)",(company_id,company_norm,company))
        existing = self.db.execute("SELECT payload FROM leads WHERE email_norm=?",(email,)).fetchone()
        prior = json.loads(existing[0]) if existing else None
        lead_id = prior["id"] if prior else "lead-" + hashlib.sha256(email.encode()).hexdigest()[:16]
        consent = data.get("marketing_consent") is True
        touch = self.visitor_events(visitor)
        first_touch = prior["first_touch"] if prior else (touch[0] if touch else None)
        self_reported = str(data.get("self_reported_source") or (prior or {}).get("self_reported_source") or "unknown").strip().lower()
        if self_reported not in ("ai_recommendation", "reddit_community", "word_of_mouth", "linkedin", "search_engine", "newsletter", "other", "unknown"):
            raise ValueError("Invalid self-reported discovery source")
        lead = {"id": lead_id, "email": email, "name": str(data.get("name") or (prior or {}).get("name") or "")[:120],
                "company": company, "company_id": company_id, "role": data.get("role") or (prior or {}).get("role"),
                "company_size": data.get("company_size") or (prior or {}).get("company_size"),
                "problem": data.get("problem") or (prior or {}).get("problem"),
                "provenance": data.get("provenance") or (prior or {}).get("provenance") or "actual_local",
                "campaign_id": (prior or {}).get("campaign_id") or data.get("campaign_id"),
                "source": (prior or {}).get("source") or data.get("source") or "direct",
                "self_reported_source": self_reported,
                "first_touch": first_touch, "last_touch": touch[-1] if touch else (prior or {}).get("last_touch"),
                "touch_history": list({e["event_id"]: e for e in ((prior or {}).get("touch_history") or []) + touch}.values()),
                "marketing_consent": consent, "consent_at": now() if consent and not (prior or {}).get("marketing_consent") else (prior or {}).get("consent_at") if consent else None,
                "consent_revoked_at": now() if prior and prior.get("marketing_consent") and not consent else (prior or {}).get("consent_revoked_at"),
                "business_email": not email.endswith(("@gmail.com","@yahoo.com","@outlook.com","@hotmail.com")),
                "created_at": (prior or {}).get("created_at") or now(), "updated_at": now()}
        self.db.execute("INSERT INTO leads VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET company_id=excluded.company_id,payload=excluded.payload",
                        (lead_id,email,company_id,json.dumps(lead)))
        self.db.commit()
        self.event({"event_id": data.get("event_id") or "form:" + lead_id + ":" + session,
                    "event_type": "form_submitted", "visitor_id": visitor, "session_id": session,
                    "lead_id": lead_id, "campaign_id": data.get("campaign_id"), "asset_id": data.get("asset_id"),
                    "utm": data.get("utm"), "consent_state": "granted" if consent else "not_granted",
                    "variant": data.get("variant"), "experiment_id": data.get("experiment_id"),
                    "provenance": lead["provenance"]})
        qualification = qualify(lead, self.visitor_events(visitor))
        lead["qualification"] = qualification
        self.db.execute("UPDATE leads SET payload=? WHERE id=?",(json.dumps(lead),lead_id))
        self.db.commit()
        if qualification["status"] == "qualified":
            self.event({"event_id": "qualified:" + lead_id, "event_type": "qualified_lead", "visitor_id": visitor,
                        "session_id": session, "lead_id": lead_id, "campaign_id": lead["campaign_id"],
                        "consent_state": "granted" if consent else "not_granted", "provenance": lead["provenance"]})
        if consent:
            self.auto_enroll(lead_id, "form_submitted", "prospect")
            if qualification["status"] == "qualified":
                self.auto_enroll(lead_id, "qualified_lead", "prospect")
        return lead

    def stage_crm(self, lead_id: str) -> dict:
        lead = self.one("leads", lead_id)
        if not lead:
            raise ValueError("Lead not found")
        campaign = self.one("campaigns", lead.get("campaign_id") or "")
        accounts = sorted({event["account_id"] for event in self.all("events")
                           if event.get("lead_id") == lead_id and event.get("account_id")})
        payload = {"lead_id": lead_id, "object": "Lead", "email": lead["email"], "company": lead["company"],
                   "campaign_id": lead.get("campaign_id"), "source": lead["source"], "self_reported_source": lead.get("self_reported_source"), "first_touch": lead["first_touch"],
                   "last_touch": lead["last_touch"], "customer_problem": lead.get("problem") or (campaign or {}).get("problem"),
                   "evidence_ids": (campaign or {}).get("evidence_ids", []), "source_urls": (campaign or {}).get("source_urls", []),
                   "qualification": lead.get("qualification"), "recommended_next_action": (lead.get("qualification") or {}).get("recommended_next_action"),
                   "marketing_consent": lead["marketing_consent"], "status": "staged_local_only", "staged_at": now(),
                   "provenance": lead.get("provenance", "actual_local")}
        payload["simulated_product_pql"] = [self.pql_for(account) for account in accounts]
        self.db.execute("INSERT INTO crm_stage VALUES (?,?) ON CONFLICT(lead_id) DO UPDATE SET payload=excluded.payload",(lead_id,json.dumps(payload)))
        self.db.commit()
        self.event({"event_id": "crm:" + lead_id, "event_type": "crm_staged", "visitor_id": (lead.get("first_touch") or {}).get("visitor_id") or lead_id,
                    "session_id": (lead.get("last_touch") or {}).get("session_id") or "local_staging", "lead_id": lead_id,
                    "campaign_id": lead.get("campaign_id"), "consent_state": "granted" if lead["marketing_consent"] else "not_granted",
                    "provenance": lead.get("provenance", "actual_local")})
        return payload

    def product_event(self, data: dict) -> dict:
        account_id = str(data.get("account_id") or "").strip()
        kind = data.get("event_type")
        from src.acquisition.activation import DEFAULT_POINTS
        if not account_id or kind not in DEFAULT_POINTS:
            raise ValueError("Valid account and product milestone required")
        event_id = "product-" + hashlib.sha256((account_id + ":" + kind).encode()).hexdigest()[:20]
        provenance = data.get("provenance", "simulated_product_activity")
        if provenance not in ("simulated_product_activity", "synthetic_lifecycle", "synthetic_demo"):
            raise ValueError("Invalid product event provenance")
        payload = {"event_id": event_id, "account_id": account_id, "event_type": kind,
                   "timestamp": now(), "provenance": provenance}
        self.db.execute("INSERT OR IGNORE INTO product_events VALUES (?,?,?,?,?)",
                        (event_id,account_id,kind,payload["timestamp"],json.dumps(payload)))
        self.db.commit()
        self.event({"event_id": event_id, "event_type": kind, "visitor_id": data.get("visitor_id") or account_id,
                    "session_id": data.get("session_id") or "product_simulator", "lead_id": data.get("lead_id"),
                    "account_id": account_id, "campaign_id": data.get("campaign_id"), "provenance": provenance})
        if kind == "account_created":
            self.event({"event_id": "signup:" + account_id, "event_type": "signup",
                        "visitor_id": data.get("visitor_id") or account_id,
                        "session_id": data.get("session_id") or "product_simulator", "lead_id": data.get("lead_id"),
                        "account_id": account_id, "campaign_id": data.get("campaign_id"),
                        "provenance": provenance})
        if data.get("lead_id"):
            lead = self.one("leads", data["lead_id"])
            if lead and lead["marketing_consent"]:
                self.auto_enroll(lead["id"], kind, "trial_user")
        state = self.pql_for(account_id)
        if state["is_pql"]:
            self.event({"event_id": "pql:" + account_id, "event_type": "pql_milestone",
                        "visitor_id": data.get("visitor_id") or account_id,
                        "session_id": data.get("session_id") or "product_simulator", "lead_id": data.get("lead_id"),
                        "account_id": account_id, "campaign_id": data.get("campaign_id"), "provenance": provenance})
        return state

    def pql_for(self, account_id: str) -> dict:
        records = [json.loads(r[0]) for r in self.db.execute("SELECT payload FROM product_events WHERE account_id=?",(account_id,))]
        return {"account_id": account_id, **pql(records)}

    def _seed_sequences(self):
        definitions = [
            {"id":"educational", "segment":"prospect", "trigger":"form_submitted", "steps":[{"delay_days":0,"subject":"A practical demo planning guide"},{"delay_days":3,"subject":"Questions buyers can answer themselves"}]},
            {"id":"activation", "segment":"trial_user", "trigger":"account_created", "steps":[{"delay_days":0,"subject":"Create your first demo"},{"delay_days":2,"subject":"Publish and share your first demo"}]},
            {"id":"conversion", "segment":"prospect", "trigger":"qualified_lead", "steps":[{"delay_days":1,"subject":"Evaluate your demo workflow"},{"delay_days":4,"subject":"Compare your options"}]},
        ]
        for item in definitions:
            self.db.execute("INSERT OR IGNORE INTO sequences VALUES (?,?)",(item["id"],json.dumps(item)))
        self.db.commit()

    def save_sequence(self, data: dict) -> dict:
        sequence_id = slug(str(data.get("id") or ""))
        if not sequence_id or data.get("segment") not in ("prospect","trial_user","customer"):
            raise ValueError("Valid sequence ID and segment required")
        if data.get("trigger") not in EVENT_TYPES:
            raise ValueError("Valid event trigger required")
        steps = data.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 10:
            raise ValueError("Sequence needs 1 to 10 steps")
        clean = []
        for step in steps:
            if not isinstance(step, dict) or not str(step.get("subject") or "").strip():
                raise ValueError("Every step needs a subject")
            delay = int(step.get("delay_days", 0))
            if delay < 0 or delay > 365:
                raise ValueError("Delay must be 0 to 365 days")
            clean.append({"delay_days": delay, "subject": str(step["subject"]).strip()[:200]})
        payload = {"id": sequence_id, "segment": data["segment"], "trigger": data["trigger"], "steps": clean,
                   "status": "local_only"}
        self.db.execute("INSERT INTO sequences VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                        (sequence_id,json.dumps(payload)))
        self.db.commit()
        return payload

    def enroll(self, lead_id: str, sequence_id: str) -> dict:
        lead = self.one("leads", lead_id)
        sequence = next((x for x in self.all("sequences") if x["id"] == sequence_id), None)
        if not lead or not sequence:
            raise ValueError("Lead or sequence not found")
        if not lead["marketing_consent"]:
            raise ValueError("Marketing consent required for nurture enrollment")
        enrollment_id = "enroll-" + hashlib.sha256((lead_id + ":" + sequence_id).encode()).hexdigest()[:20]
        due = datetime.now(timezone.utc) + timedelta(days=sequence["steps"][0]["delay_days"])
        self.db.execute("INSERT OR IGNORE INTO enrollments VALUES (?,?,?,?,?)",(enrollment_id,lead_id,sequence_id,0,due.isoformat()))
        self.db.commit()
        return {"id": enrollment_id, "lead_id": lead_id, "sequence_id": sequence_id, "status": "enrolled_local_only"}

    def auto_enroll(self, lead_id: str, trigger: str, segment: str) -> list[dict]:
        return [self.enroll(lead_id, sequence["id"]) for sequence in self.all("sequences")
                if sequence["trigger"] == trigger and sequence["segment"] == segment]

    def advance(self, at: str | None = None) -> list[dict]:
        current = datetime.fromisoformat((at or now()).replace("Z", "+00:00"))
        queued = []
        for enrollment in self.db.execute("SELECT * FROM enrollments").fetchall():
            if datetime.fromisoformat(enrollment["next_due"]) > current:
                continue
            lead = self.one("leads", enrollment["lead_id"])
            sequence = next(x for x in self.all("sequences") if x["id"] == enrollment["sequence_id"])
            index = enrollment["step_index"]
            if not lead["marketing_consent"] or index >= len(sequence["steps"]):
                continue
            step = sequence["steps"][index]
            item = {"id": enrollment["id"] + ":" + str(index), "lead_id": lead["id"], "sequence_id": sequence["id"],
                    "step_index": index, "subject": step["subject"], "status": "queued_local_preview_only", "queued_at": now(),
                    "recipient_segment": sequence["segment"], "sent_at": None}
            self.db.execute("INSERT OR IGNORE INTO outbox VALUES (?,?,?,?)",(item["id"],enrollment["id"],index,json.dumps(item)))
            queued.append(item)
            next_index = index + 1
            next_due = (current + timedelta(days=sequence["steps"][next_index]["delay_days"])).isoformat() if next_index < len(sequence["steps"]) else "9999-12-31T00:00:00+00:00"
            self.db.execute("UPDATE enrollments SET step_index=?,next_due=? WHERE id=?",(next_index,next_due,enrollment["id"]))
        self.db.commit()
        return queued

    def save_paid_plan(self, data: dict) -> dict:
        if data.get("channel") not in ("google_search","linkedin","retargeting"):
            raise ValueError("Unsupported paid channel")
        if not self.one("campaigns", data.get("campaign_id") or ""):
            raise ValueError("Campaign not found")
        plan_id = data.get("id") or "plan-" + hashlib.sha256((data["campaign_id"] + ":" + data["channel"]).encode()).hexdigest()[:16]
        config = data.get("assumptions") or {}
        projections = scenarios(config)
        previous = self.one("paid_plans", plan_id)
        payload = {"id": plan_id, "campaign_id": data["campaign_id"], "channel": data["channel"],
                   "objective": data.get("objective") or "lead_capture", "audience": data.get("audience") or "B2B SaaS buyers",
                   "buying_intent": data.get("buying_intent") or "solution-aware", "keywords": data.get("keywords") or [],
                   "negative_keywords": data.get("negative_keywords") or [], "creative": data.get("creative") or "",
                   "offer": data.get("offer") or self.one("campaigns", data["campaign_id"])["offer"],
                   "landing_page": data.get("landing_page") or self.tracked_link(data["campaign_id"]),
                   "measurement_plan": data.get("measurement_plan") or "Track impressions, clicks, calculator completions and qualified leads.",
                   "assumptions": config, "scenarios": projections, "status": "draft_plan_no_spend", "version": (previous or {}).get("version", 0) + 1, "updated_at": now()}
        if previous and {k: v for k, v in previous.items() if k not in ("version", "updated_at")} == {k: v for k, v in payload.items() if k not in ("version", "updated_at")}:
            return previous
        self._put("paid_plans", plan_id, payload)
        return payload

    def _seed_experiment(self):
        config = {"id":"calculator_soft_gate", "hypothesis":"A soft gate may improve lead capture without harming calculator completion.",
                  "audience":"local calculator visitors", "primary_metric":"form submissions per landing visitor",
                  "guardrails":["calculator completion rate","consent rate"],
                  "control_definition":"Ungated results with optional contact form",
                  "variant_definition":"Ungated results followed by a more prominent optional soft gate",
                  "variant_share":.5, "status":"local_test"}
        self.db.execute("INSERT OR IGNORE INTO experiments VALUES (?,?)",(config["id"],json.dumps(config)))
        self.db.commit()

    def experiment_config(self) -> dict:
        row = self.db.execute("SELECT payload FROM experiments WHERE id='calculator_soft_gate'").fetchone()
        return json.loads(row[0])

    def save_experiment(self, data: dict) -> dict:
        current = self.experiment_config()
        for key in ("hypothesis","audience","primary_metric","control_definition","variant_definition"):
            if key in data:
                if not isinstance(data[key],str) or not data[key].strip() or len(data[key])>500:
                    raise ValueError(f"Invalid {key}")
                current[key]=data[key].strip()
        if "guardrails" in data:
            if not isinstance(data["guardrails"],list) or any(not isinstance(v,str) for v in data["guardrails"]):
                raise ValueError("Guardrails must be a list of strings")
            current["guardrails"]=[x.strip()[:200] for x in data["guardrails"] if x.strip()]
        if "variant_share" in data:
            from src.acquisition.economics import ratio
            current["variant_share"]=ratio(data["variant_share"],"variant_share")
        self.db.execute("UPDATE experiments SET payload=? WHERE id=?",(json.dumps(current),current["id"]))
        self.db.commit()
        return current

    def experiment(self, provenance: str = "actual_local") -> dict:
        return {**experiment_report(self.all("events"), provenance=provenance), **self.experiment_config()}

    def record_opportunity(self, data: dict) -> dict:
        lead = self.one("leads", str(data.get("lead_id") or ""))
        if not lead:
            raise ValueError("Existing lead required")
        if lead.get("provenance") not in ("synthetic_demo", "synthetic_lifecycle"):
            raise ValueError("Commercial outcomes are restricted to synthetic leads")
        stage = data.get("stage")
        if stage not in ("open", "closed_won", "closed_lost"):
            raise ValueError("Invalid opportunity stage")
        amount = float(data.get("amount", 0))
        if not 0 <= amount <= 1_000_000_000:
            raise ValueError("Invalid opportunity amount")
        key = str(data.get("id") or "opp-" + hashlib.sha256((lead["id"] + ":" + str(data.get("external_key") or "default")).encode()).hexdigest()[:20])
        prior = self.db.execute("SELECT payload FROM opportunities WHERE id=?", (key,)).fetchone()
        item = {"id": key, "lead_id": lead["id"], "account_id": data.get("account_id"), "campaign_id": lead.get("campaign_id"),
                "amount": amount, "stage": stage, "provenance": lead["provenance"],
                "created_at": json.loads(prior[0])["created_at"] if prior else data.get("created_at") or now(), "updated_at": now()}
        self.db.execute("INSERT INTO opportunities VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (key, json.dumps(item)))
        self.db.commit()
        return item

    def growth_report(self, provenance: str = "synthetic_lifecycle", campaign_id: str | None = None) -> dict:
        from src.attribution.engine import attribution
        events = [e for e in self.all("events") if e["provenance"] == provenance and (not campaign_id or e.get("campaign_id") == campaign_id)]
        leads = [l for l in self.all("leads") if l.get("provenance") == provenance and (not campaign_id or l.get("campaign_id") == campaign_id)]
        opportunities = [o for o in self.all("opportunities") if o.get("provenance") == provenance and (not campaign_id or o.get("campaign_id") == campaign_id)]
        attr = attribution(events, opportunities, provenance)
        kinds = {k: len({e["visitor_id"] for e in events if e["event_type"] == k}) for k in ("landing_viewed", "calculator_completed", "form_submitted", "qualified_lead", "signup", "first_demo_published")}
        won = sum(o["amount"] for o in opportunities if o["stage"] == "closed_won")
        pipeline = sum(o["amount"] for o in opportunities if o["stage"] in ("open", "closed_won"))
        accounts = {e.get("account_id") for e in events if e.get("account_id")}
        pql_count = sum(1 for account in accounts if self.pql_for(account)["is_pql"])
        discrepancies = [{"lead_id": l["id"], "tracked": l.get("source", "unknown"), "self_reported": l.get("self_reported_source", "unknown")}
                         for l in leads if l.get("self_reported_source", "unknown") != "unknown" and l.get("self_reported_source") != l.get("source")]
        return {"provenance": provenance, "campaign_id": campaign_id, "counts": kinds, "leads": len(leads), "pqls": pql_count,
                "opportunities": len(opportunities), "pipeline": pipeline, "revenue": won,
                "lead_rate": kinds["form_submitted"] / kinds["landing_viewed"] if kinds["landing_viewed"] else None,
                "activation_rate": kinds["first_demo_published"] / kinds["signup"] if kinds["signup"] else None,
                "attribution": attr, "dark_funnel_discrepancies": discrepancies,
                "limitations": "Synthetic commercial results are demonstration data. No actual Supademo revenue or real ROAS."}

    def recommendations(self) -> list[dict]:
        report = self.growth_report()
        proposals = []
        if report["counts"]["landing_viewed"] == 0:
            proposals.append({"type": "collect_evidence", "title": "Collect journey evidence", "evidence": "No synthetic lifecycle visits loaded", "reasoning": "Conversion rates need a denominator", "action": "Run the isolated demo data command", "measurement": "Nonzero visits with event IDs", "limitations": "This will validate the demo only"})
        if report["attribution"]["coverage"] is not None and report["attribution"]["coverage"] < .8:
            proposals.append({"type": "investigate", "title": "Investigate attribution gaps", "evidence": f"{report['attribution']['coverage']:.1%} of synthetic opportunity value has tracked touches", "reasoning": "Missing campaign context limits allocation", "action": "Inspect unattributed journeys and UTMs", "measurement": "Coverage and number of unmatched opportunities", "limitations": "Tracked coverage is not causal impact"})
        if report["activation_rate"] is not None and report["activation_rate"] < .5:
            proposals.append({"type": "test", "title": "Improve first-demo activation", "evidence": f"{report['activation_rate']:.1%} synthetic signup-to-publish rate", "reasoning": "The first published demo is a useful product milestone", "action": "Test the first-demo checklist against current guidance", "measurement": "Published demos per signup and time to first publish", "limitations": "Synthetic rate cannot justify rollout"})
        proposals.append({"type": "collect_evidence", "title": "Validate campaign economics before scaling", "evidence": "Paid plans are modeled; no actual spend or closed revenue is connected", "reasoning": "A projection cannot establish CAC or ROAS", "action": "Collect consented, real campaign costs and outcomes after authorization", "measurement": "Observed ad-only CAC and eligible revenue", "limitations": "No scale recommendation from synthetic performance"})
        return proposals

    def save_backlog(self, data: dict) -> dict:
        identifier = slug(str(data.get("id") or data.get("hypothesis") or ""))
        if not identifier or not str(data.get("hypothesis") or "").strip():
            raise ValueError("Experiment ID and hypothesis required")
        scores = {key: float(data.get(key, 0)) for key in ("impact", "confidence", "ease")}
        if any(not 0 <= v <= 10 for v in scores.values()):
            raise ValueError("ICE inputs must be between 0 and 10")
        item = {"id": identifier, "hypothesis": str(data["hypothesis"])[:500], "owner": str(data.get("owner") or "Unassigned")[:100],
                "status": data.get("status", "idea"), "success_criteria": str(data.get("success_criteria") or "")[:500],
                **scores, "ice_score": round(scores["impact"] * scores["confidence"] * scores["ease"] / 100, 2), "updated_at": now()}
        self.db.execute("INSERT INTO experiment_backlog VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload", (identifier, json.dumps(item)))
        self.db.commit()
        return item

    def run_workflow(self, name: str, idempotency_key: str) -> dict:
        if name not in ("market", "inbound", "activation", "growth"):
            raise ValueError("Unknown local workflow")
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("Idempotency key required")
        identifier = "workflow-" + hashlib.sha256((name + ":" + idempotency_key).encode()).hexdigest()[:20]
        existing = self.db.execute("SELECT payload FROM integration_audit WHERE id=?", (identifier,)).fetchone()
        if existing:
            return json.loads(existing[0])
        if name == "market":
            result = {"opportunities": len(self.opportunities()), "campaigns": len(self.all("campaigns")),
                      "review": "Inspect observed evidence and run the existing local collection pipeline only when source access permits"}
        elif name == "inbound":
            result = {"leads": len(self.all("leads")), "queued_unsent": self.advance(),
                      "review": "Consent checked before each local outbox item; no dispatch"}
        elif name == "activation":
            accounts = sorted({item["account_id"] for item in self.all("product_events")})
            result = {"accounts": len(accounts), "pqls": [self.pql_for(account) for account in accounts if self.pql_for(account)["is_pql"]],
                      "review": "Simulated milestones only; replay-safe by account and type"}
        else:
            from src.integrations.slack_preview import format_report
            report = self.growth_report()
            result = {"report": report, "recommendations": self.recommendations(),
                      "slack_preview": format_report(report, self.recommendations()), "sent": False}
        payload = {"id": identifier, "workflow": name, "status": "local_preview_complete", "occurred_at": now(), "result": result}
        self.db.execute("INSERT INTO integration_audit VALUES (?,?)", (identifier, json.dumps(payload)))
        self.db.commit()
        return payload

    def bootstrap(self) -> dict:
        return {"opportunities": self.opportunities(), "campaigns": self.all("campaigns"), "assets": self.all("assets"),
                "leads": self.all("leads"), "events": self.all("events"), "product_events": self.all("product_events"),
                "crm_stage": self.all("crm_stage"), "sequences": self.all("sequences"), "outbox": self.all("outbox"),
                "paid_plans": self.all("paid_plans"), "experiment": self.experiment(), "opportunity_records": self.all("opportunities"),
                "growth_report": self.growth_report(), "recommendations": self.recommendations(), "experiment_backlog": self.all("experiment_backlog"),
                "disclosure": "Independent portfolio demonstration, not affiliated with Supademo. Product events and commercial projections are simulated."}
