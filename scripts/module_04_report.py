"""Preview synthetic growth and Slack reporting without external credentials."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.acquisition.studio import Studio
from src.integrations.slack_preview import format_report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="data/module_04_portfolio_final.sqlite")
    parser.add_argument("--cadence", choices=("daily", "weekly"), default="daily")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    studio = Studio(args.db)
    try:
        report = studio.growth_report()
        print(json.dumps(report, indent=2) if args.json else format_report(report, studio.recommendations(), args.cadence))
    finally:
        studio.close()


if __name__ == "__main__":
    main()
