"""Preview-first Slack webhook transport with durable duplicate suppression."""
from __future__ import annotations

import hashlib
from contextlib import closing
import os
from pathlib import Path
import sqlite3

import httpx


class SlackReporter:
    def __init__(self, webhook: str | None = None, ledger: str = "data/private/slack_dispatch.sqlite"):
        self.webhook = webhook or os.environ.get("SLACK_WEBHOOK_URL") or ""
        self.ledger = Path(ledger)

    def preview(self, text: str) -> dict:
        return {"status": "preview_only", "configured": bool(self.webhook), "text": text, "sent": False}

    def send_test(self, text: str, *, idempotency_key: str, approved: bool = False) -> dict:
        if not approved or os.environ.get("SUPADEMO_ALLOW_SLACK_SEND") != "YES":
            raise PermissionError("Explicit Slack test-send approval flags are required")
        if not self.webhook.startswith("https://"):
            raise ValueError("SLACK_WEBHOOK_URL must be configured with HTTPS")
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("Valid idempotency key required")
        message = "[TEST — synthetic portfolio data]\n" + text
        digest = hashlib.sha256((idempotency_key + "\n" + message).encode()).hexdigest()
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.ledger, timeout=20)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS dispatch (key TEXT PRIMARY KEY,status TEXT NOT NULL,content_hash TEXT NOT NULL)")
            try:
                db.execute("INSERT INTO dispatch VALUES (?,?,?)", (idempotency_key, "pending", digest))
                db.commit()
            except sqlite3.IntegrityError:
                row = db.execute("SELECT status,content_hash FROM dispatch WHERE key=?", (idempotency_key,)).fetchone()
                if row[1] != digest:
                    raise ValueError("Idempotency key reused with different content")
                return {"status": "duplicate_suppressed", "prior_status": row[0], "sent": False}
            try:
                response = httpx.post(self.webhook, json={"text": message}, timeout=10)
                response.raise_for_status()
                if response.text.strip().lower() != "ok":
                    raise ValueError("Slack webhook did not confirm delivery")
            except (httpx.HTTPError, ValueError) as exc:
                db.execute("UPDATE dispatch SET status='uncertain' WHERE key=?", (idempotency_key,))
                db.commit()
                raise RuntimeError("Slack test delivery failed or is uncertain; do not retry with the same key") from exc
            db.execute("UPDATE dispatch SET status='sent' WHERE key=?", (idempotency_key,))
            db.commit()
        return {"status": "sent", "sent": True}
