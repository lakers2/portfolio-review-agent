from __future__ import annotations

import argparse
import json

from portfolio_review_agent.models import AccountMode, to_jsonable
from portfolio_review_agent.snapshot_sync import sync_portfolio_snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync a real-account read-only portfolio snapshot.")
    parser.add_argument("--broker", default="moomoo", choices=["moomoo"])
    parser.add_argument("--account-mode", default=AccountMode.REAL_READONLY_MOOMOO.value, choices=[mode.value for mode in AccountMode])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=11111)
    parser.add_argument("--security-firm", default="NONE")
    parser.add_argument("--account-id", default="")
    parser.add_argument("--write-ledger", action="store_true")
    parser.add_argument("--runs-root", default="runs")
    args = parser.parse_args()

    result = sync_portfolio_snapshot(
        broker=args.broker,
        account_mode=AccountMode(args.account_mode),
        host=args.host,
        port=args.port,
        security_firm=args.security_firm,
        account_id=args.account_id,
        write_ledger=args.write_ledger,
        runs_root=args.runs_root,
    )
    print(json.dumps(to_jsonable(result), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

