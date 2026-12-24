"""Fictional-only, project-isolated Salesforce preview and guarded synchronization."""
from __future__ import annotations

from collections import OrderedDict
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess


EXTERNAL_ID = "Supademo_Engine_ID__c"
STAGES = {"open": "Prospecting", "closed_won": "Closed Won", "closed_lost": "Closed Lost"}
REQUIRED_FIELDS = {
    "Account": {EXTERNAL_ID, "Name"},
    "Contact": {EXTERNAL_ID, "LastName", "Email", "AccountId", "Supademo_Consent__c", "Supademo_PQL_Status__c",
                "Supademo_Fit_Score__c", "Supademo_Intent_Score__c", "Supademo_Qualification__c",
                "Supademo_Next_Action__c", "Supademo_Acquisition_Source__c", "Supademo_Source_Reference__c"},
    "Campaign": {EXTERNAL_ID, "Name", "IsActive"},
    "CampaignMember": {"CampaignId", "ContactId", "Status"},
    "Opportunity": {EXTERNAL_ID, "Name", "AccountId", "StageName", "CloseDate", "Amount"},
}


def _fixture_rows(db: sqlite3.Connection, table: str) -> list[dict]:
    return [json.loads(row[0]) for row in db.execute(f"SELECT payload FROM {table} ORDER BY id")]


def _validate_fictional(lead: dict) -> None:
    if lead.get("provenance") != "synthetic_lifecycle" or not re.fullmatch(r"[^\s@]+@example\.com", lead.get("email", ""), re.I):
        raise ValueError("Only fictional example.com lifecycle contacts are eligible")
    if not str(lead.get("company", "")).startswith("Example Company "):
        raise ValueError("Only fictional example companies are eligible")


def stage_preview(lead: dict, campaign: dict | None = None, *, pql: bool = False) -> dict:
    _validate_fictional(lead)
    campaign = campaign or {}
    qualification = lead.get("qualification") or {}
    name_parts = (lead.get("name") or "Fictional Person").strip().split()
    first, last = (" ".join(name_parts[:-1]), name_parts[-1]) if len(name_parts) > 1 else ("", name_parts[0])
    references = "\n".join(campaign.get("source_urls", [])[:3])[:1000]
    return {"Account": {EXTERNAL_ID: lead["company_id"], "Name": lead["company"],
                        "Description": "Fictional Supademo Growth Engine portfolio account. No outreach."},
            "Contact": {EXTERNAL_ID: lead["id"], "account_external_id": lead["company_id"], "FirstName": first, "LastName": last, "Email": lead["email"],
                        "HasOptedOutOfEmail": True, "Supademo_Consent__c": bool(lead.get("marketing_consent")),
                        "Supademo_PQL_Status__c": bool(pql), "Supademo_Fit_Score__c": qualification.get("fit_score"),
                        "Supademo_Intent_Score__c": qualification.get("intent_score"),
                        "Supademo_Qualification__c": "; ".join(qualification.get("reasoning", []))[:1000],
                        "Supademo_Next_Action__c": str(qualification.get("recommended_next_action") or "Review locally")[:255],
                        "Supademo_Acquisition_Source__c": str(lead.get("source") or "unknown")[:255],
                        "Supademo_Source_Reference__c": references},
            "Campaign": {EXTERNAL_ID: campaign.get("id"), "Name": campaign.get("name"), "IsActive": False,
                         "Description": ("Fictional portfolio campaign. Public source references:\n" + references)[:32000]},
            "CampaignMember": {"contact_external_id": lead["id"], "campaign_external_id": campaign.get("id"),
                               "Status": "Responded"},
            "provenance": "synthetic_lifecycle", "write_performed": False}


def build_crm_plan(portfolio_path: str | Path, *, limit: int = 2) -> dict:
    path = Path(portfolio_path)
    if path.name == "module_03.sqlite" or not path.is_file() or not 1 <= limit <= 10:
        raise ValueError("A valid isolated portfolio fixture and limit 1-10 are required")
    db = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)
    try:
        leads = {x["id"]: x for x in _fixture_rows(db, "leads")}
        campaigns = {x["id"]: x for x in _fixture_rows(db, "campaigns")}
        events = _fixture_rows(db, "events")
        pql_leads = {e.get("lead_id") for e in events if e.get("event_type") == "pql_milestone"}
        pool = sorted(_fixture_rows(db, "opportunities"), key=lambda x: x["id"])
        highlights = [next((item for item in pool if item["lead_id"] in pql_leads), None),
                      next((item for item in pool if item["lead_id"] not in pql_leads and not leads[item["lead_id"]]["marketing_consent"]), None)]
        opportunities = [item for item in highlights if item is not None]
        opportunities += [item for item in pool if item not in opportunities]
        opportunities = opportunities[:limit]
        if len(opportunities) < limit:
            raise ValueError("Not enough fictional opportunities")
        plan: dict[str, list[dict]] = OrderedDict((name, []) for name in ("Account", "Campaign", "Contact", "CampaignMember", "Opportunity"))
        seen = {name: set() for name in plan}
        for opportunity in opportunities:
            lead = leads[opportunity["lead_id"]]
            _validate_fictional(lead)
            campaign = campaigns[opportunity["campaign_id"]]
            preview = stage_preview(lead, campaign, pql=lead["id"] in pql_leads)
            for name, key in (("Account", lead["company_id"]), ("Campaign", campaign["id"]),
                              ("Contact", lead["id"]), ("CampaignMember", (campaign["id"], lead["id"]))):
                if key not in seen[name]:
                    plan[name].append(preview[name]); seen[name].add(key)
            if opportunity["provenance"] != "synthetic_lifecycle":
                raise ValueError("Only fictional opportunities are eligible")
            stage = STAGES[opportunity["stage"]]
            created = date.fromisoformat(opportunity["created_at"][:10])
            plan["Opportunity"].append({EXTERNAL_ID: opportunity["id"],
                "Name": f"Fictional portfolio opportunity {len(plan['Opportunity']) + 1}",
                "account_external_id": lead["company_id"], "StageName": stage,
                "CloseDate": (created if opportunity["stage"] != "open" else created + timedelta(days=30)).isoformat(),
                "Amount": opportunity["amount"], "Description": "Synthetic portfolio pipeline; not Supademo revenue."})
        return {"objects": plan, "provenance": "synthetic_lifecycle", "outreach_disabled": True}
    finally:
        db.close()


def plan_summary(plan: dict) -> dict:
    objects = plan["objects"]
    return {"counts": {name: len(rows) for name, rows in objects.items()},
            "fictional_opportunity_amount": sum(row["Amount"] for row in objects["Opportunity"]),
            "outreach_disabled": plan["outreach_disabled"], "contact_example_domains_only": all(
                row["Email"].lower().endswith("@example.com") for row in objects["Contact"])}


class SalesforceAdapter:
    def __init__(self, *, alias: str = "sps-dev", allow_write: bool = False):
        if alias != "sps-dev":
            raise ValueError("Only the preflighted sps-dev alias is supported")
        self.alias, self.allow_write = alias, allow_write

    def close(self) -> None:
        pass

    def _cli(self, *args: str) -> dict:
        result = subprocess.run(["sf.cmd", *args, "--target-org", self.alias, "--json"],
                                capture_output=True, text=True, timeout=90)
        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise ValueError("Salesforce CLI returned no structured result") from exc
        if result.returncode or data.get("status") != 0:
            raise ValueError("Salesforce CLI operation failed: " + str(data.get("name") or data.get("message") or "unknown"))
        return data.get("result") or {}

    def _query(self, soql: str, *, tooling: bool = False) -> list[dict]:
        args = ("data", "query", "--query", soql) + (("--use-tooling-api",) if tooling else ())
        result = self._cli(*args)
        return result.get("records", [])

    def preflight(self, plan: dict) -> dict:
        fields = {}
        missing = {}
        permissions = {}
        for name, needed in REQUIRED_FIELDS.items():
            described = self._cli("sobject", "describe", "--sobject", name)
            available = {field["name"] for field in described["fields"]}
            fields[name] = len(available)
            missing[name] = sorted(needed - available)
            permissions[name] = {"createable": bool(described.get("createable")), "updateable": bool(described.get("updateable"))}
        collision_counts = {}
        for name, field, values in (
            ("Account", "Name", [row["Name"] for row in plan["objects"]["Account"]]),
            ("Contact", "Email", [row["Email"] for row in plan["objects"]["Contact"]]),
            ("Campaign", "Name", [row["Name"] for row in plan["objects"]["Campaign"]]),
        ):
            if any("'" in value for value in values):
                raise ValueError("Unsafe fictional lookup value")
            quoted = ",".join(f"'{value}'" for value in values)
            collision_counts[name] = len(self._query(f"SELECT Id FROM {name} WHERE {field} IN ({quoted})"))
        automation_counts = {
            "active_flow_definitions": len(self._query("SELECT Id FROM FlowDefinition WHERE ActiveVersionId != null", tooling=True)),
            "target_object_apex_triggers": len(self._query("SELECT Id FROM ApexTrigger WHERE TableEnumOrId IN ('Account','Contact','Campaign','CampaignMember','Opportunity')", tooling=True)),
        }
        # Before metadata deployment, duplicate rules may still reject new fictional records.
        return {"status": "read_only", "field_counts": fields, "missing_fields": missing, "object_permissions": permissions,
                "collision_counts": collision_counts, "automation_counts": automation_counts,
                "records": plan_summary(plan), "metadata_deployed": not any(missing.values())}

    @staticmethod
    def _safe(value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9:\-]+", str(value)):
            raise ValueError("Unsafe external identifier")
        return str(value)

    def _external_lookup(self, obj: str, value: str) -> str | None:
        value = self._safe(value)
        records = self._query(f"SELECT Id FROM {obj} WHERE {EXTERNAL_ID} = '{value}' LIMIT 2")
        if len(records) > 1:
            raise ValueError("Duplicate external identifiers")
        return records[0]["Id"] if records else None

    def _upsert(self, obj: str, row: dict) -> str:
        key = self._safe(row[EXTERNAL_ID])
        found = self._external_lookup(obj, key)
        values = self._values(row)
        if found:
            args = ("data", "update", "record", "--sobject", obj, "--record-id", found, "--values", values)
        else:
            args = ("data", "create", "record", "--sobject", obj, "--values", values)
        self._cli(*(args + (("--skip-assignment-rules",) if obj == "Account" else ())))
        found = self._external_lookup(obj, key)
        if not found:
            raise ValueError("Salesforce upsert reconciliation failed")
        return found

    @staticmethod
    def _values(row: dict) -> str:
        parts = []
        for key, value in row.items():
            if value is None:
                continue
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", key):
                raise ValueError("Unsafe Salesforce field")
            if isinstance(value, bool):
                text = "true" if value else "false"
            else:
                text = str(value).replace("'", " ").replace("\r", " ").replace("\n", " | ")
            parts.append(f"{key}='{text}'")
        return " ".join(parts)

    def sync(self, plan: dict) -> dict:
        if not self.allow_write or os.environ.get("SUPADEMO_ALLOW_SALESFORCE_WRITE") != "YES":
            raise PermissionError("Explicit Salesforce write flags are required")
        preflight = self.preflight(plan)
        if not preflight["metadata_deployed"]:
            raise ValueError("Isolated metadata package must be deployed first")
        if any(not permission["createable"] or not permission["updateable"] for permission in preflight["object_permissions"].values()):
            raise PermissionError("Salesforce object create/update permission is missing; no records written")
        if any(preflight["automation_counts"].values()):
            raise PermissionError("Active Salesforce automation detected; no records written")
        # Preflight all potential collisions before the first write. Never attach to an unrelated record.
        for row in plan["objects"]["Account"]:
            if not self._external_lookup("Account", row[EXTERNAL_ID]):
                name = row["Name"].replace("'", "\\'")
                if self._query(f"SELECT Id FROM Account WHERE Name = '{name}' LIMIT 1"):
                    raise ValueError("Existing Account name collision")
        for row in plan["objects"]["Contact"]:
            if not self._external_lookup("Contact", row[EXTERNAL_ID]):
                email = row["Email"]
                if self._query(f"SELECT Id FROM Contact WHERE Email = '{email}' LIMIT 1"):
                    raise ValueError("Existing Contact email collision")
        for row in plan["objects"]["Campaign"]:
            if not self._external_lookup("Campaign", row[EXTERNAL_ID]):
                name = row["Name"].replace("'", "\\'")
                if self._query(f"SELECT Id FROM Campaign WHERE Name = '{name}' LIMIT 1"):
                    raise ValueError("Existing Campaign name collision")
        account_ids = {row[EXTERNAL_ID]: self._upsert("Account", row) for row in plan["objects"]["Account"]}
        campaign_ids = {row[EXTERNAL_ID]: self._upsert("Campaign", row) for row in plan["objects"]["Campaign"]}
        contact_ids = {}
        for row in plan["objects"]["Contact"]:
            account_key = row["account_external_id"]
            contact_ids[row[EXTERNAL_ID]] = self._upsert("Contact", {k: v for k, v in row.items() if k != "account_external_id"} | {"AccountId": account_ids[account_key]})
        for row in plan["objects"]["CampaignMember"]:
            campaign_id = campaign_ids[row["campaign_external_id"]]
            contact_id = contact_ids[row["contact_external_id"]]
            existing = self._query(f"SELECT Id FROM CampaignMember WHERE CampaignId = '{campaign_id}' AND ContactId = '{contact_id}' LIMIT 2")
            if not existing:
                self._cli("data", "create", "record", "--sobject", "CampaignMember", "--values",
                          self._values({"CampaignId": campaign_id, "ContactId": contact_id, "Status": row["Status"]}))
        for row in plan["objects"]["Opportunity"]:
            account_key = row["account_external_id"]
            self._upsert("Opportunity", {k: v for k, v in row.items() if k != "account_external_id"} | {"AccountId": account_ids[account_key]})
        reconciled = {name: len(rows) for name, rows in plan["objects"].items()}
        return {"status": "committed", "reconciled_counts": reconciled, "fictional_opportunity_amount": plan_summary(plan)["fictional_opportunity_amount"]}
