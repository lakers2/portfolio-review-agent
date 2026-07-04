from __future__ import annotations

import argparse
import json

from portfolio_review_agent.x_blogger_monitor import DEFAULT_BLOGGER, DEFAULT_LIMIT, run_x_blogger_monitor


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch tracked X blogger posts and route them into portfolio review.")
    parser.add_argument("--blogger", action="append", default=[], help="X handle or URL. May be passed more than once.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--twitter-command", default="twitter")
    parser.add_argument("--x-backend", choices=["x-mcp", "twitter-cli", "auto"], default="x-mcp")
    parser.add_argument("--xurl-command", default="xurl")
    parser.add_argument("--no-research-task", action="store_true")
    args = parser.parse_args()

    result = run_x_blogger_monitor(
        bloggers=args.blogger or [DEFAULT_BLOGGER],
        limit=args.limit,
        runs_root=args.runs_root,
        command=args.twitter_command,
        x_backend=args.x_backend,
        xurl_command=args.xurl_command,
        create_research_task=not args.no_research_task,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
