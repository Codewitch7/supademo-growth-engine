"""Preview daily/weekly Slack reports; guarded test send only after approval."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.acquisition.studio import Studio
from src.integrations.slack import SlackReporter
from src.integrations.slack_preview import format_report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cadence", choices=("daily", "weekly"), default="daily")
    parser.add_argument("--db", default="data/module_04_portfolio_final.sqlite")
    parser.add_argument("--test-send", action="store_true")
    parser.add_argument("--idempotency-key", default="")
    args = parser.parse_args()
    if args.test_send and Path(args.db).resolve() != (Path(__file__).resolve().parents[1] / "data/module_04_portfolio_final.sqlite").resolve():
        raise SystemExit("Test sends may use only the sanitized portfolio database")
    load_dotenv(".env")
    studio = Studio(args.db)
    try:
        failures = [item["status"] for item in studio.all("integration_audit") if item.get("status") != "local_preview_complete"]
        report = format_report(studio.growth_report(), studio.recommendations(), args.cadence,
                               market_opportunities=studio.opportunities(), integration_failures=failures)
    finally:
        studio.close()
    reporter = SlackReporter()
    if args.test_send:
        print(json.dumps(reporter.send_test(report, idempotency_key=args.idempotency_key, approved=True)))
    else:
        print(report)
        print("\n[preview only; webhook configured: " + ("yes" if reporter.webhook else "no") + "]")


if __name__ == "__main__":
    main()
