"""Map only approved research and fictional portfolio SQLite rows to hosted tables."""
from __future__ import annotations

from collections import OrderedDict
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import sqlite3

from src.attribution.engine import attribution
from src.integrations.postgres import TABLES

EMAIL = re.compile(r"[A-Z0-9._%+\-]+@([A-Z0-9.\-]+)", re.I)
EXAMPLE_DOMAINS = {"example.com", "example.org", "example.net"}


def _open(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise ValueError(f"Required SQLite source missing: {path.name}")
    db = sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def _rows(db: sqlite3.Connection, table: str) -> list[dict]:
    return [dict(row) for row in db.execute(f'SELECT * FROM "{table}" ORDER BY 1')]


def _payload(row: dict) -> dict:
    value = json.loads(row["payload"])
    if not isinstance(value, dict):
        raise ValueError("Expected object payload")
    return value


def _check_contact_data(value) -> None:
    # This scans embedded touch histories, not just the lead's top-level email.
    serialized = json.dumps(value, ensure_ascii=False, default=str)
    for match in EMAIL.finditer(serialized):
        if match.group(1).lower() not in EXAMPLE_DOMAINS:
            raise ValueError("Unexpected personal contact information in portfolio fixture")


def _money(value) -> Decimal:
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if amount < 0:
        raise ValueError("Negative opportunity amount")
    return amount


def build_manifest(research_path: str | Path, portfolio_path: str | Path) -> dict[str, list[dict]]:
    research_path, portfolio_path = Path(research_path), Path(portfolio_path)
    if research_path.resolve() == portfolio_path.resolve() or portfolio_path.name == "module_03.sqlite":
        raise ValueError("Private or overlapping SQLite source rejected")
    manifest: dict[str, list[dict]] = OrderedDict((table, []) for table in TABLES)
    with closing(_open(research_path)) as research, closing(_open(portfolio_path)) as portfolio:
        for row in _rows(research, "evidence"):
            item = _payload(row)
            if item.get("provenance") != "observed":
                raise ValueError("Research evidence must be observed")
            manifest["evidence"].append({key: item.get(key) for key in TABLES["evidence"]})
        for row in _rows(research, "analysis"):
            item = _payload(row)
            manifest["analysis"].append({"evidence_id": row["evidence_id"], "intent": item["intent"], "voc": item["voc"],
                "opportunity": item["opportunity"], "recommendation": item["recommendation"], "analyzed_at": row["analyzed_at"]})
        manifest["collection_cache"] = _rows(research, "collection_cache")
        manifest["pipeline_runs"] = [{**row, "errors": json.loads(row["errors"])} for row in _rows(research, "pipeline_runs")]
        for source, target, key in (("m2_evidence_review", "evidence_reviews", "evidence_id"),
                                    ("m2_search_opportunity", "search_opportunities", "id"),
                                    ("m2_content_brief", "content_briefs", "id"),
                                    ("m2_editorial_queue", "editorial_queue", "brief_id")):
            for row in _rows(research, source):
                item = _payload(row)
                mapped = {key: row[key], "payload": item}
                if target in ("content_briefs", "editorial_queue"):
                    mapped["status"] = item.get("status") or "draft_human_review"
                if target == "editorial_queue":
                    mapped["target_date"] = item["target_date"]
                manifest[target].append(mapped)
        for row in _rows(research, "m2_ai_observation"):
            item = _payload(row)
            if item.get("provenance") not in ("observed", "synthetic"):
                raise ValueError("Unknown AI observation provenance")
            manifest["ai_visibility_observations"].append({"id": row["id"], "provenance": item["provenance"],
                "observed_at": item["observed_at"], "payload": item})
        for source, target in (("m2_seo_audit", "seo_audits"), ("m2_aeo_audit", "aeo_audits")):
            for row in _rows(research, source):
                item = _payload(row)
                manifest[target].append({"page_url": row["page_url"], "provenance": item["provenance"], "payload": item})

        for row in _rows(portfolio, "campaigns"):
            item = _payload(row)
            manifest["campaigns"].append({"id": row["id"], "opportunity_id": item.get("opportunity_id"),
                "motion": item["motion"], "objective": item["objective"], "status": item["status"], "payload": item})
        for row in _rows(portfolio, "assets"):
            item = _payload(row)
            manifest["assets"].append({"id": row["id"], "campaign_id": row["campaign_id"],
                "asset_type": item["asset_type"], "approval_status": item["status"], "payload": item})
        manifest["companies"] = [{"id": r["id"], "name_normalized": r["name_norm"], "display_name": r["display_name"]}
                                 for r in _rows(portfolio, "companies")]
        for row in _rows(portfolio, "leads"):
            item = _payload(row)
            _check_contact_data(item)
            if item.get("provenance") != "synthetic_lifecycle" or not row["email_norm"].lower().endswith("@example.com"):
                raise ValueError("Only fictional example.com lifecycle contacts are allowed")
            manifest["leads"].append({"id": row["id"], "email_normalized": row["email_norm"],
                "company_id": row["company_id"], "marketing_consent": bool(item["marketing_consent"]),
                "consent_at": item.get("consent_at"), "payload": item})
        for row in _rows(portfolio, "events"):
            item = _payload(row)
            _check_contact_data(item)
            if row["provenance"] != "synthetic_lifecycle":
                raise ValueError("Only synthetic lifecycle events are allowed")
            manifest["growth_events"].append({"event_id": row["id"], "occurred_at": row["timestamp"],
                "anonymous_visitor_id": row["visitor_id"], "session_id": item["session_id"],
                "lead_id": row["lead_id"], "account_id": item.get("account_id"), "campaign_id": row["campaign_id"],
                "asset_id": item.get("asset_id"), "event_type": row["event_type"], "consent_state": item["consent_state"],
                "provenance": row["provenance"], "utm": item.get("utm") or {}, "payload": item})
        for row in _rows(portfolio, "product_events"):
            item = _payload(row)
            if item.get("provenance") != "synthetic_lifecycle":
                raise ValueError("Only fictional product milestones are allowed")
            manifest["product_milestones"].append({"event_id": row["id"], "account_id": row["account_id"],
                "event_type": row["event_type"], "occurred_at": row["timestamp"], "provenance": item["provenance"], "payload": item})
        for row in _rows(portfolio, "crm_stage"):
            item = _payload(row)
            _check_contact_data(item)
            if item.get("provenance") != "synthetic_lifecycle":
                raise ValueError("Only fictional CRM staging is allowed")
            manifest["crm_staging"].append({"lead_id": row["lead_id"], "status": item["status"], "payload": item})
        for row in _rows(portfolio, "sequences"):
            item = _payload(row)
            manifest["nurture_sequences"].append({"id": row["id"], "segment": item["segment"],
                "trigger_event": item["trigger"], "payload": item})
        manifest["nurture_enrollments"] = _rows(portfolio, "enrollments")
        for row in _rows(portfolio, "outbox"):
            item = _payload(row)
            manifest["nurture_outbox"].append({"id": row["id"], "enrollment_id": row["enrollment_id"],
                "step_index": row["step_index"], "status": item["status"], "payload": item})
        for row in _rows(portfolio, "paid_plans"):
            item = _payload(row)
            manifest["paid_plans"].append({"id": row["id"], "campaign_id": item["campaign_id"],
                "status": item["status"], "payload": item})
        for row in _rows(portfolio, "opportunities"):
            item = _payload(row)
            if item.get("provenance") != "synthetic_lifecycle":
                raise ValueError("Only fictional opportunities are allowed")
            manifest["revenue_opportunities"].append({"id": row["id"], "lead_id": item["lead_id"],
                "account_id": item.get("account_id"), "campaign_id": item.get("campaign_id"),
                "amount": _money(item["amount"]), "stage": item["stage"], "provenance": item["provenance"],
                "created_at": item["created_at"], "payload": item})
        for row in _rows(portfolio, "experiment_backlog"):
            item = _payload(row)
            manifest["experiment_backlog"].append({"id": row["id"], "status": item["status"],
                "ice_score": item["ice_score"], "payload": item})
        backlog_ids = {row["id"] for row in manifest["experiment_backlog"]}
        for row in _rows(portfolio, "experiments"):
            if row["id"] in backlog_ids:
                continue
            item = _payload(row)
            # Hosted schema requires a numeric score; zero is an explicit unscored placeholder.
            manifest["experiment_backlog"].append({"id": row["id"], "status": item.get("status", "local_test"),
                "ice_score": Decimal(0), "payload": {**item, "score_status": "not_scored",
                                                     "score_storage_note": "Zero is a required database placeholder, not an ICE result"}})
        for row in _rows(portfolio, "integration_audit"):
            item = _payload(row)
            manifest["integration_audit"].append({"id": row["id"], "system": item["workflow"],
                "status": item["status"], "occurred_at": item["occurred_at"], "payload": item})

    event_payloads = [row["payload"] for row in manifest["growth_events"]]
    opportunities = [row["payload"] for row in manifest["revenue_opportunities"]]
    attributed = attribution(event_payloads, opportunities, "synthetic_lifecycle")
    for opportunity in attributed["opportunities"]:
        for model, allocation in opportunity["allocations"].items():
            keys = sorted(allocation)
            amount = _money(opportunity["amount"])
            remaining = amount
            for index, campaign_key in enumerate(keys):
                share = remaining if index == len(keys) - 1 else _money(allocation[campaign_key])
                remaining -= share
                manifest["attribution_allocations"].append({"opportunity_id": opportunity["id"], "model": model,
                    "campaign_key": campaign_key, "amount": share, "provenance": "synthetic_lifecycle",
                    "calculated_at": next(row["created_at"] for row in manifest["revenue_opportunities"] if row["id"] == opportunity["id"])})
    for table, rows in manifest.items():
        for row in rows:
            if not set(TABLES[table]).issubset(row):
                raise ValueError(f"Incomplete {table} transformation")
            _check_contact_data(row)
    return manifest


def summarize(manifest: dict[str, list[dict]]) -> dict:
    totals = {table: len(rows) for table, rows in manifest.items()}
    amount = sum((row["amount"] for row in manifest["revenue_opportunities"]), Decimal(0))
    models = {model: sum((row["amount"] for row in manifest["attribution_allocations"] if row["model"] == model), Decimal(0))
              for model in ("first_touch", "last_touch", "linear")}
    if len(set(models.values())) != 1 or any(value > amount for value in models.values()):
        raise ValueError("Attribution financial totals do not reconcile")
    return {"tables": totals, "total_rows": sum(totals.values()), "opportunity_amount": str(amount),
            "attributed_amount_by_model": {k: str(v) for k, v in models.items()},
            "unattributed_amount": str(amount - models["linear"]),
            "observed_evidence": sum(row["provenance"] == "observed" for row in manifest["evidence"]),
            "observed_ai_observations": sum(row["provenance"] == "observed" for row in manifest["ai_visibility_observations"]),
            "synthetic_ai_observations": sum(row["provenance"] == "synthetic" for row in manifest["ai_visibility_observations"])}
