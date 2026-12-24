"""Isolated, SSL-verified PostgreSQL sync primitives. Writes require explicit opt-in."""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb


TABLES = OrderedDict({
    "evidence": ("id", "source_url", "title", "excerpt", "source_type", "collection_method", "provenance", "published_at", "collected_at", "engagement", "competitor"),
    "analysis": ("evidence_id", "intent", "voc", "opportunity", "recommendation", "analyzed_at"),
    "collection_cache": ("url", "checked_at", "status"),
    "pipeline_runs": ("id", "started_at", "imported", "errors"),
    "evidence_reviews": ("evidence_id", "payload"),
    "search_opportunities": ("id", "payload"),
    "ai_visibility_observations": ("id", "provenance", "observed_at", "payload"),
    "seo_audits": ("page_url", "provenance", "payload"),
    "aeo_audits": ("page_url", "provenance", "payload"),
    "content_briefs": ("id", "status", "payload"),
    "editorial_queue": ("brief_id", "target_date", "status", "payload"),
    "campaigns": ("id", "opportunity_id", "motion", "objective", "status", "payload"),
    "assets": ("id", "campaign_id", "asset_type", "approval_status", "payload"),
    "companies": ("id", "name_normalized", "display_name"),
    "leads": ("id", "email_normalized", "company_id", "marketing_consent", "consent_at", "payload"),
    "growth_events": ("event_id", "occurred_at", "anonymous_visitor_id", "session_id", "lead_id", "account_id", "campaign_id", "asset_id", "event_type", "consent_state", "provenance", "utm", "payload"),
    "product_milestones": ("event_id", "account_id", "event_type", "occurred_at", "provenance", "payload"),
    "crm_staging": ("lead_id", "status", "payload"),
    "nurture_sequences": ("id", "segment", "trigger_event", "payload"),
    "nurture_enrollments": ("id", "lead_id", "sequence_id", "step_index", "next_due"),
    "nurture_outbox": ("id", "enrollment_id", "step_index", "status", "payload"),
    "paid_plans": ("id", "campaign_id", "status", "payload"),
    "revenue_opportunities": ("id", "lead_id", "account_id", "campaign_id", "amount", "stage", "provenance", "created_at", "payload"),
    "attribution_allocations": ("opportunity_id", "model", "campaign_key", "amount", "provenance", "calculated_at"),
    "experiment_backlog": ("id", "status", "ice_score", "payload"),
    "integration_audit": ("id", "system", "status", "occurred_at", "payload"),
})
KEYS = {table: columns[:1] for table, columns in TABLES.items()}
KEYS["attribution_allocations"] = ("opportunity_id", "model", "campaign_key")


def _json_value(value):
    return Jsonb(value) if isinstance(value, (dict, list)) else value


class PostgresAdapter:
    def __init__(self, dsn: str | None = None, *, ssl_root_cert: str | None = None, allow_write: bool = False):
        self.dsn = dsn or os.environ.get("SUPADEMO_DATABASE_URL")
        self.ssl_root_cert = ssl_root_cert or os.environ.get("SUPADEMO_SSL_ROOT_CERT")
        if not self.dsn:
            raise ValueError("SUPADEMO_DATABASE_URL is required")
        self.allow_write = allow_write

    def connect(self, *, read_only: bool = True):
        if not self.ssl_root_cert or not Path(self.ssl_root_cert).is_file():
            raise ValueError("SUPADEMO_SSL_ROOT_CERT must point to the verified CA certificate")
        return psycopg.connect(self.dsn, sslmode="verify-full", sslrootcert=self.ssl_root_cert,
                               options="-c default_transaction_read_only=on" if read_only else "", connect_timeout=15)

    def preview(self, table: str, records: list[dict]) -> dict:
        if table not in TABLES:
            raise ValueError("Unsupported isolated table")
        columns = TABLES[table]
        ids = []
        for record in records:
            if not set(columns).issubset(record):
                raise ValueError("Missing required columns")
            ids.append(tuple(record[k] for k in KEYS[table]))
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate sync keys")
        return {"schema": "supademo_engine", "table": table, "count": len(records),
                "ids": ["/".join(map(str, key)) for key in ids], "write_enabled": self.allow_write}

    def hosted_schema(self, conn) -> dict[str, set[str]]:
        with conn.cursor() as cur:
            cur.execute("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='supademo_engine'")
            columns: dict[str, set[str]] = {}
            for table, column in cur:
                columns.setdefault(table, set()).add(column)
        for table, needed in TABLES.items():
            if not set(needed).issubset(columns.get(table, set())):
                raise ValueError(f"Hosted table {table} is missing or incompatible")
        return columns

    def counts(self, conn) -> dict[str, int]:
        counts = {}
        with conn.cursor() as cur:
            for table in TABLES:
                cur.execute(sql.SQL("SELECT COUNT(*) FROM supademo_engine.{}").format(sql.Identifier(table)))
                counts[table] = cur.fetchone()[0]
        return counts

    def existing_keys(self, conn, table: str) -> set[tuple]:
        if table not in TABLES:
            raise ValueError("Unsupported isolated table")
        with conn.cursor() as cur:
            cur.execute(sql.SQL("SELECT {} FROM supademo_engine.{}").format(
                sql.SQL(",").join(map(sql.Identifier, KEYS[table])), sql.Identifier(table)))
            return set(cur.fetchall())

    def preview_hosted(self, manifest: dict[str, list[dict]]) -> dict:
        with self.connect(read_only=True) as conn:
            self.hosted_schema(conn)
            planned = {}
            for table, rows in manifest.items():
                self.preview(table, rows)
                existing = self.existing_keys(conn, table)
                keys = {tuple(row[k] for k in KEYS[table]) for row in rows}
                planned[table] = {"source": len(rows), "existing": len(existing), "insert": len(keys - existing),
                                  "upsert_existing": len(keys & existing)}
            return {"status": "dry_run_read_only", "tables": planned,
                    "hosted_opportunity_amount": str(self._opportunity_total(conn, manifest))}

    def _opportunity_total(self, conn, manifest: dict[str, list[dict]]) -> Decimal:
        ids = [row["id"] for row in manifest["revenue_opportunities"]]
        if not ids:
            return Decimal(0)
        with conn.cursor() as cur:
            cur.execute("SELECT COALESCE(SUM(amount),0) FROM supademo_engine.revenue_opportunities WHERE id = ANY(%s)", (ids,))
            return cur.fetchone()[0]

    def _upsert_rows(self, conn, table: str, records: list[dict]) -> None:
        self.preview(table, records)
        if not records:
            return
        columns = TABLES[table]
        keys = KEYS[table]
        insert_template = (
            "INSERT INTO supademo_engine.{} ({}) OVERRIDING SYSTEM VALUE VALUES ({}) ON CONFLICT ({}) DO UPDATE SET {}"
            if table == "pipeline_runs"
            else "INSERT INTO supademo_engine.{} ({}) VALUES ({}) ON CONFLICT ({}) DO UPDATE SET {}"
        )
        statement = sql.SQL(insert_template).format(
            sql.Identifier(table), sql.SQL(",").join(map(sql.Identifier, columns)),
            sql.SQL(",").join(sql.Placeholder() for _ in columns),
            sql.SQL(",").join(map(sql.Identifier, keys)),
            sql.SQL(",").join(sql.SQL("{}=EXCLUDED.{}").format(sql.Identifier(c), sql.Identifier(c)) for c in columns if c not in keys))
        with conn.cursor() as cur:
            for record in records:
                cur.execute(statement, tuple(_json_value(record[c]) for c in columns))

    def upsert(self, table: str, records: list[dict]) -> dict:
        result = self.preview(table, records)
        if not self.allow_write:
            return {**result, "status": "dry_run"}
        if os.environ.get("SUPADEMO_ALLOW_HOSTED_WRITE") != "YES":
            raise PermissionError("Explicit hosted-write environment flag is required")
        with self.connect(read_only=False) as conn:
            self.hosted_schema(conn)
            self._upsert_rows(conn, table, records)
        return {**result, "status": "committed"}

    def sync(self, manifest: dict[str, list[dict]]) -> dict:
        if not self.allow_write or os.environ.get("SUPADEMO_ALLOW_HOSTED_WRITE") != "YES":
            raise PermissionError("Explicit hosted-write flags are required")
        if set(manifest) != set(TABLES):
            raise ValueError("Manifest must contain every isolated table")
        with self.connect(read_only=False) as conn:
            self.hosted_schema(conn)
            before = self.counts(conn)
            for table, records in manifest.items():
                self._upsert_rows(conn, table, records)
            after = self.counts(conn)
            for table, records in manifest.items():
                expected_keys = {tuple(row[k] for k in KEYS[table]) for row in records}
                if not expected_keys.issubset(self.existing_keys(conn, table)):
                    raise ValueError(f"Hosted reconciliation failed for {table}")
            expected_amount = sum(Decimal(str(row["amount"])) for row in manifest["revenue_opportunities"])
            hosted_amount = self._opportunity_total(conn, manifest)
            if hosted_amount != expected_amount:
                raise ValueError("Hosted financial reconciliation failed")
            ids = [row["id"] for row in manifest["revenue_opportunities"]]
            expected_models = {model: sum(Decimal(str(row["amount"])) for row in manifest["attribution_allocations"] if row["model"] == model)
                               for model in ("first_touch", "last_touch", "linear")}
            with conn.cursor() as cur:
                cur.execute("SELECT model,COALESCE(SUM(amount),0) FROM supademo_engine.attribution_allocations WHERE opportunity_id = ANY(%s) GROUP BY model", (ids,))
                actual_models = dict(cur.fetchall())
            if any(actual_models.get(model, Decimal(0)) != amount for model, amount in expected_models.items()):
                raise ValueError("Hosted attribution totals do not reconcile")
            return {"status": "committed", "before": before, "after": after,
                    "expected_opportunity_amount": str(expected_amount), "hosted_opportunity_amount": str(hosted_amount)}
