"""Dry-run fictional CRM plan; live writes require separate approval and flags."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.integrations.salesforce import SalesforceAdapter, build_crm_plan, plan_summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--portfolio-db", default="data/module_04_portfolio_final.sqlite")
    parser.add_argument("--limit", type=int, default=2)
    parser.add_argument("--org-check", action="store_true", help="Read-only field/permission preflight")
    parser.add_argument("--execute", action="store_true", help="Guarded fictional record upsert")
    parser.add_argument("--approved-org", default="")
    args = parser.parse_args()
    if Path(args.portfolio_db).resolve() != (Path(__file__).resolve().parents[1] / "data/module_04_portfolio_final.sqlite").resolve():
        raise SystemExit("Only the approved sanitized portfolio database may be synchronized")
    if args.execute and (not args.org_check or args.approved_org != "sps-dev"):
        raise SystemExit("Execution requires --org-check --approved-org sps-dev")
    plan = build_crm_plan(args.portfolio_db, limit=args.limit)
    output = {"local": plan_summary(plan), "source": Path(args.portfolio_db).name}
    if args.org_check:
        load_dotenv(".env")
        adapter = SalesforceAdapter(allow_write=args.execute)
        try:
            output["org"] = adapter.preflight(plan)
            if args.execute:
                output["execution"] = adapter.sync(plan)
        finally:
            adapter.close()
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
