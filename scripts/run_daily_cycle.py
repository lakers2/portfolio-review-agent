from __future__ import annotations

import argparse
import json

from portfolio_review_agent.daily_cycle import run_daily_cycle
from portfolio_review_agent.models import AccountMode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Portfolio Review Agent daily cycle.")
    parser.add_argument("--broker", default="moomoo")
    parser.add_argument("--account-mode", default=AccountMode.REAL_READONLY_MOOMOO.value, choices=[mode.value for mode in AccountMode])
    parser.add_argument("--no-information-trades", action="store_true")
    parser.add_argument("--information-root", default="runs/information_analyses")
    parser.add_argument("--thesis-registry", default="data/thesis_registry.json")
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=11111)
    parser.add_argument("--security-firm", default="NONE")
    parser.add_argument("--risk-policy", default="data/risk_policy.json")
    parser.add_argument("--include-auto-dream", action="store_true")
    parser.add_argument("--include-x-blogger-monitor", action="store_true")
    parser.add_argument("--x-blogger", action="append", default=[])
    parser.add_argument("--x-blogger-limit", type=int, default=20)
    args = parser.parse_args()

    result = run_daily_cycle(
        broker=args.broker,
        account_mode=AccountMode(args.account_mode),
        include_information_trades=not args.no_information_trades,
        information_root=args.information_root,
        thesis_registry_path=args.thesis_registry,
        runs_root=args.runs_root,
        host=args.host,
        port=args.port,
        security_firm=args.security_firm,
        risk_policy_path=args.risk_policy,
        include_auto_dream=args.include_auto_dream,
        include_x_blogger_monitor=args.include_x_blogger_monitor,
        x_bloggers=args.x_blogger or None,
        x_blogger_limit=args.x_blogger_limit,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
