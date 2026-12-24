"""Local SQLite adapter; no hosted database connection is made."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from src.shared.evidence import Evidence


class LocalStore:
    def __init__(self, path: str | Path = "data/module_01.sqlite"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS evidence (
              id TEXT PRIMARY KEY, source_url TEXT NOT NULL, source_type TEXT NOT NULL,
              provenance TEXT NOT NULL, collected_at TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS evidence_source_idx ON evidence(source_type, provenance);
            CREATE TABLE IF NOT EXISTS analysis (
              evidence_id TEXT PRIMARY KEY REFERENCES evidence(id) ON DELETE CASCADE,
              payload TEXT NOT NULL, analyzed_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS collection_cache (
              url TEXT PRIMARY KEY, checked_at TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pipeline_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL,
              imported INTEGER NOT NULL, errors TEXT NOT NULL);
        """)

    def close(self) -> None:
        self.db.close()

    def upsert_evidence(self, item: Evidence) -> bool:
        cursor = self.db.execute("""INSERT OR IGNORE INTO evidence
            (id, source_url, source_type, provenance, collected_at, payload) VALUES (?, ?, ?, ?, ?, ?)""",
            (item.id, item.source_url, item.source_type, item.provenance, item.collected_at,
             json.dumps(item.to_dict(), ensure_ascii=False)))
        self.db.commit()
        return cursor.rowcount > 0

    def upsert_analysis(self, evidence_id: str, payload: dict, at: str) -> None:
        self.db.execute("""INSERT INTO analysis (evidence_id, payload, analyzed_at) VALUES (?, ?, ?)
            ON CONFLICT(evidence_id) DO UPDATE SET payload=excluded.payload, analyzed_at=excluded.analyzed_at""",
            (evidence_id, json.dumps(payload, ensure_ascii=False), at))
        self.db.commit()

    def rows(self) -> list[dict]:
        records = self.db.execute("""SELECT e.payload AS evidence, a.payload AS analysis
            FROM evidence e LEFT JOIN analysis a ON e.id=a.evidence_id ORDER BY e.collected_at DESC""").fetchall()
        return [{"evidence": json.loads(r["evidence"]), "analysis": json.loads(r["analysis"]) if r["analysis"] else None} for r in records]

    def count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]

    def cache_get(self, url: str) -> dict | None:
        row = self.db.execute("SELECT checked_at, status FROM collection_cache WHERE url=?", (url,)).fetchone()
        return dict(row) if row else None

    def cache_set(self, url: str, at: str, status: str) -> None:
        self.db.execute("""INSERT INTO collection_cache VALUES (?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET checked_at=excluded.checked_at, status=excluded.status""", (url, at, status))
        self.db.commit()

    def record_run(self, at: str, imported: int, errors: list[str]) -> None:
        self.db.execute("INSERT INTO pipeline_runs(started_at, imported, errors) VALUES (?, ?, ?)",
                        (at, imported, json.dumps(errors)))
        self.db.commit()

    def health(self) -> dict:
        row = self.db.execute("SELECT started_at, imported, errors FROM pipeline_runs ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else {}
