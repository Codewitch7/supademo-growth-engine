"""Generate four import-ready, local-only n8n workflow files."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "workflows"
SPECS = [
    ("market_intelligence_refresh", "Market intelligence and opportunity review", ["/api/health", "/api/bootstrap"],
     "Review observed evidence and opportunities in the returned bootstrap. Refresh collection only through the existing approved local Module 1 pipeline."),
    ("inbound_qualification", "Inbound qualification and nurture staging", ["/api/health", "/api/bootstrap"],
     "Lead capture, consent verification, qualification and automatic local enrollment occur in the API. Review leads and unsent outbox before manually calling nurture/advance."),
    ("activation_pql", "Product activation and PQL review", ["/api/health", "/api/bootstrap"],
     "Review simulated product milestones and PQL state. The local API enforces replay safety."),
    ("attribution_growth_slack", "Attribution, growth recommendations and Slack preview", ["/api/growth-report", "/api/recommendations"],
     "Review synthetic attribution and recommendations. Slack sending is disabled; use the Python preview adapter locally."),
]


def workflow(slug: str, title: str, paths: list[str], note: str) -> dict:
    nodes = [{"id": "manual", "name": "Manual trigger", "type": "n8n-nodes-base.manualTrigger", "typeVersion": 1,
              "position": [240, 300], "parameters": {}},
             {"id": "health", "name": "Local API health", "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
              "position": [460, 300], "parameters": {"method": "GET", "url": "http://127.0.0.1:8765/api/health", "options": {"timeout": 10000}}}]
    connections = {"Manual trigger": {"main": [[{"node": "Local API health", "type": "main", "index": 0}]]}}
    previous = "Local API health"
    for index, path in enumerate(paths):
        name = f"Read local data {index + 1}"
        nodes.append({"id": f"read-{index}", "name": name, "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
                      "position": [680 + index * 220, 300], "parameters": {"method": "GET", "url": "http://127.0.0.1:8765" + path,
                      "options": {"timeout": 20000}}})
        connections[previous] = {"main": [[{"node": name, "type": "main", "index": 0}]]}
        previous = name
    action = "Run local workflow"
    nodes.append({"id": "action", "name": action, "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2,
                  "retryOnFail": True, "maxTries": 3, "waitBetweenTries": 1000,
                  "position": [680 + len(paths) * 220, 300],
                  "parameters": {"method": "POST", "url": "http://127.0.0.1:8765/api/workflows/" +
                                 {"market_intelligence_refresh": "market", "inbound_qualification": "inbound",
                                  "activation_pql": "activation", "attribution_growth_slack": "growth"}[slug],
                                 "sendBody": True, "specifyBody": "json",
                                 "jsonBody": "={{ JSON.stringify({idempotency_key: $execution.id}) }}",
                                 "options": {"timeout": 30000}}})
    connections[previous] = {"main": [[{"node": action, "type": "main", "index": 0}]]}
    previous = action
    nodes.append({"id": "review", "name": "Local review note", "type": "n8n-nodes-base.set", "typeVersion": 3.4,
                  "position": [900 + len(paths) * 220, 300], "parameters": {"assignments": {"assignments": [
                      {"id": "status", "name": "execution_status", "value": "local_preview_only", "type": "string"},
                      {"id": "note", "name": "review_note", "value": note, "type": "string"}]}, "options": {}}})
    connections[previous] = {"main": [[{"node": "Local review note", "type": "main", "index": 0}]]}
    return {"name": title, "nodes": nodes, "connections": connections, "settings": {"executionOrder": "v1", "saveExecutionProgress": True},
            "active": False, "pinData": {}, "tags": []}


def main() -> None:
    ROOT.mkdir(exist_ok=True)
    for spec in SPECS:
        path = ROOT / f"module_04_{spec[0]}.json"
        path.write_text(json.dumps(workflow(*spec), indent=2), encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
