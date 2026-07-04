from __future__ import annotations

import argparse
import json
from pathlib import Path

from portfolio_review_agent.launchd import (
    build_api_server_launchd_plan,
    build_auto_dream_launchd_plan,
    build_jiuge_observation_launchd_plan,
    build_launchd_plan,
    build_x_blogger_monitor_launchd_plan,
    write_launchd_plist,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan Portfolio Review Agent launchd daily cycle.")
    parser.add_argument("--plan-json", action="store_true")
    parser.add_argument("--write-plist", action="store_true")
    parser.add_argument("--output", default="")
    parser.add_argument("--hour", type=int, default=7)
    parser.add_argument("--minute", type=int, default=30)
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument(
        "--job",
        choices=["daily-cycle", "auto-dream", "jiuge-observation", "x-blogger-monitor", "api-server"],
        default="daily-cycle",
    )
    parser.add_argument("--blogger", default="https://x.com/aleabitoreddit")
    parser.add_argument("--twitter-command", default="twitter")
    parser.add_argument("--x-backend", choices=["x-mcp", "twitter-cli", "auto"], default="x-mcp")
    parser.add_argument("--xurl-command", default="xurl")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()

    if args.job == "auto-dream":
        hour = args.hour if args.hour != 7 else 3
        minute = args.minute if args.minute != 30 else 0
        plan = build_auto_dream_launchd_plan(args.project_root, hour=hour, minute=minute)
    elif args.job == "jiuge-observation":
        plan = build_jiuge_observation_launchd_plan(args.project_root)
    elif args.job == "x-blogger-monitor":
        minute = args.minute if args.minute != 30 else 0
        plan = build_x_blogger_monitor_launchd_plan(
            args.project_root,
            hour=args.hour,
            minute=minute,
            blogger=args.blogger,
            twitter_command=args.twitter_command,
            x_backend=args.x_backend,
            xurl_command=args.xurl_command,
        )
    elif args.job == "api-server":
        plan = build_api_server_launchd_plan(args.project_root, host=args.host, port=args.port)
    else:
        plan = build_launchd_plan(args.project_root, hour=args.hour, minute=args.minute)
    if args.write_plist:
        path = write_launchd_plist(plan, args.output or None)
        plan["plist_path"] = str(path)
        plan["note"] = "Plist written for review. It has not been loaded into launchd."
    print(json.dumps(plan, indent=2, sort_keys=True) if args.plan_json else plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
