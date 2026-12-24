"""Loopback-only JSON API for the React Growth Studio."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.acquisition.calculator import calculate
from src.acquisition.economics import allocate, scenarios
from src.acquisition.experiments import assign
from src.acquisition.studio import Studio
from src.acquisition.offers import RESOURCES


class Handler(BaseHTTPRequestHandler):
    db = "data/module_03.sqlite"
    evidence_db = "data/observed/market_intelligence.db"

    def _send(self, data, status=200, content_type="application/json"):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8") if content_type == "application/json" else data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type + ("; charset=utf-8" if content_type.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _input(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > 200_000:
            raise ValueError("Request body too large")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def _handle(self, method):
        parsed = urlsplit(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        studio = Studio(self.db, self.evidence_db)
        try:
            if method == "GET":
                if path == "/api/health":
                    return self._send({"ok": True, "local_only": True})
                if path == "/api/bootstrap":
                    return self._send(studio.bootstrap())
                if path == "/api/resources":
                    return self._send(RESOURCES)
                if path == "/api/growth-report":
                    return self._send(studio.growth_report(query.get("provenance", ["synthetic_lifecycle"])[0], query.get("campaign", [None])[0]))
                if path == "/api/recommendations":
                    return self._send(studio.recommendations())
                if path == "/api/evidence":
                    return self._send(studio.evidence_for(query.get("id", [])))
                if path.startswith("/api/assets/") and path.endswith("/export"):
                    asset_id = path.split("/")[3]
                    asset = studio.one("assets", asset_id)
                    if not asset:
                        return self._send({"error": "Asset not found"}, 404)
                    text = f"# {asset['title']}\n\nOrigin: {asset['origin']}\nApproval: {asset['status']}\nEvidence: {', '.join(asset['source_urls'])}\n\n{asset['body']}\n"
                    return self._send(text, content_type="text/plain")
                if path == "/api/experiment":
                    return self._send(studio.experiment(query.get("provenance", ["actual_local"])[0]))
                return self._send({"error": "Route not found"}, 404)
            data = self._input()
            routes = {
                "/api/campaigns": lambda: studio.create_campaign(data),
                "/api/campaigns/update": lambda: studio.update_campaign(data),
                "/api/seed": studio.seed_campaigns,
                "/api/assets": lambda: studio.save_asset(data),
                "/api/asset/approve": lambda: studio.approve_asset(data.get("asset_id", ""), data.get("reviewer", "")),
                "/api/events": lambda: studio.event(data),
                "/api/calculator": lambda: calculate(data),
                "/api/leads": lambda: studio.capture_lead(data),
                "/api/crm/stage": lambda: studio.stage_crm(data.get("lead_id", "")),
                "/api/product-events": lambda: studio.product_event(data),
                "/api/nurture/enroll": lambda: studio.enroll(data.get("lead_id", ""), data.get("sequence_id", "")),
                "/api/nurture/sequences": lambda: studio.save_sequence(data),
                "/api/nurture/advance": lambda: studio.advance(data.get("at")),
                "/api/paid-plans": lambda: studio.save_paid_plan(data),
                "/api/paid/scenarios": lambda: scenarios(data),
                "/api/paid/allocation": lambda: allocate(data.get("total_budget"), data.get("plans", [])),
                "/api/experiment/assign": lambda: {"variant": assign(data.get("visitor_id", ""), variant_share=studio.experiment_config()["variant_share"])},
                "/api/experiment/config": lambda: studio.save_experiment(data),
                "/api/tracked-link": lambda: {"url": studio.tracked_link(data.get("campaign_id", ""), data.get("asset_id", ""))},
                "/api/opportunities": lambda: studio.record_opportunity(data),
                "/api/experiment/backlog": lambda: studio.save_backlog(data),
                "/api/workflows/market": lambda: studio.run_workflow("market", str(data.get("idempotency_key") or "")),
                "/api/workflows/inbound": lambda: studio.run_workflow("inbound", str(data.get("idempotency_key") or "")),
                "/api/workflows/activation": lambda: studio.run_workflow("activation", str(data.get("idempotency_key") or "")),
                "/api/workflows/growth": lambda: studio.run_workflow("growth", str(data.get("idempotency_key") or "")),
            }
            if path not in routes:
                return self._send({"error": "Route not found"}, 404)
            return self._send(routes[path]())
        except (ValueError, KeyError, TypeError, PermissionError) as exc:
            return self._send({"error": str(exc)}, 400)
        finally:
            studio.close()

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/module_03.sqlite")
    parser.add_argument("--evidence-db", default="data/observed/market_intelligence.db")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    Handler.db, Handler.evidence_db = args.db, args.evidence_db
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Growth Studio API at http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
