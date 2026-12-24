"""Preview or explicitly execute the isolated Supademo portfolio sync."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.integrations.portfolio_sync import build_manifest, summarize
from src.integrations.postgres import PostgresAdapter


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--research-db", default="data/observed/market_intelligence.db")
    parser.add_argument("--portfolio-db", default="data/module_04_portfolio_final.sqlite")
    parser.add_argument("--hosted-check", action="store_true", help="SSL-verified, read-only hosted schema/count preview")
    parser.add_argument("--execute", action="store_true", help="Requires separate approval and write guard")
    parser.add_argument("--approved-project", default="", help="Must equal supademo_engine when executing")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if Path(args.research_db).resolve() != (root / "data/observed/market_intelligence.db").resolve() or Path(args.portfolio_db).resolve() != (root / "data/module_04_portfolio_final.sqlite").resolve():
        raise SystemExit("Only the approved observed research and sanitized portfolio databases may be synchronized")
    if args.execute and (args.approved_project != "supademo_engine" or not args.hosted_check):
        raise SystemExit("Execution requires --hosted-check --approved-project supademo_engine")
    manifest = build_manifest(args.research_db, args.portfolio_db)
    output = {"local": summarize(manifest), "source_databases": [Path(args.research_db).name, Path(args.portfolio_db).name]}
    if args.hosted_check:
        load_dotenv(".env")
        adapter = PostgresAdapter(allow_write=args.execute)
        output["hosted"] = adapter.preview_hosted(manifest)
        if args.execute:
            output["execution"] = adapter.sync(manifest)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
