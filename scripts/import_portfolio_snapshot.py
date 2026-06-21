from __future__ import annotations

import argparse
import json

from portfolio_review_agent.manual_import import import_manual_snapshot
from portfolio_review_agent.models import to_jsonable


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a manual portfolio snapshot from JSON or CSV.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--no-write-ledger", action="store_true")
    args = parser.parse_args()

    result = import_manual_snapshot(args.input, write_ledger=not args.no_write_ledger, runs_root=args.runs_root)
    print(json.dumps(to_jsonable(result), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

