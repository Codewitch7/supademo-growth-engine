"""Local Module 2 tables alongside Module 1 evidence, without rewriting evidence."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3


class ModuleTwoStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"Evidence database does not exist: {path}")
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS m2_evidence_review (evidence_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS m2_search_opportunity (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS m2_ai_observation (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS m2_seo_audit (page_url TEXT PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS m2_aeo_audit (page_url TEXT PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS m2_content_brief (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS m2_editorial_queue (brief_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
        """)

    def close(self):
        self.db.close()

    def evidence_rows(self) -> list[dict]:
        rows = self.db.execute("SELECT e.payload AS evidence, a.payload AS analysis FROM evidence e LEFT JOIN analysis a ON a.evidence_id=e.id").fetchall()
        return [{"evidence": json.loads(r["evidence"]), "analysis": json.loads(r["analysis"]) if r["analysis"] else None} for r in rows]

    def save(self, table: str, key: str, payload: dict, *, preserve_existing: bool = False) -> None:
        columns = {"m2_evidence_review": "evidence_id", "m2_search_opportunity": "id", "m2_ai_observation": "id",
                   "m2_seo_audit": "page_url", "m2_aeo_audit": "page_url", "m2_content_brief": "id", "m2_editorial_queue": "brief_id"}
        if table not in columns:
            raise ValueError("Unknown Module 2 table")
        col = columns[table]
        suffix = "DO NOTHING" if preserve_existing else "DO UPDATE SET payload=excluded.payload"
        self.db.execute(f"INSERT INTO {table} ({col}, payload) VALUES (?, ?) ON CONFLICT({col}) {suffix}",
                        (key, json.dumps(payload, ensure_ascii=False, sort_keys=True)))
        self.db.commit()

    def all(self, table: str) -> list[dict]:
        if table not in ("m2_evidence_review", "m2_search_opportunity", "m2_ai_observation", "m2_seo_audit", "m2_aeo_audit", "m2_content_brief", "m2_editorial_queue"):
            raise ValueError("Unknown Module 2 table")
        return [json.loads(r[0]) for r in self.db.execute(f"SELECT payload FROM {table}")]

    def reconcile_generated(self, table: str, active_ids: set[str]) -> None:
        """Remove only obsolete generated Module 2 rows, never source evidence or observations."""
        column = {"m2_search_opportunity": "id", "m2_content_brief": "id", "m2_editorial_queue": "brief_id"}.get(table)
        if not column:
            raise ValueError("Only generated search/content tables can be reconciled")
        for (value,) in self.db.execute(f"SELECT {column} FROM {table}").fetchall():
            if value not in active_ids:
                self.db.execute(f"DELETE FROM {table} WHERE {column}=?", (value,))
        self.db.commit()
