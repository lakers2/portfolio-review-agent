from __future__ import annotations

import argparse
import json
import time

from portfolio_review_agent.deep_research_automation import run_deep_research_automation_once


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Deep Research automation bridge.")
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--thesis-registry", default="data/thesis_registry.json")
    parser.add_argument("--api-base", default="http://127.0.0.1:8090")
    parser.add_argument("--no-create-runs", action="store_true")
    parser.add_argument("--no-process-inbox", action="store_true")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--interval-seconds", type=float, default=30.0)
    args = parser.parse_args()

    while True:
        result = run_deep_research_automation_once(
            runs_root=args.runs_root,
            thesis_registry_path=args.thesis_registry,
            api_base=args.api_base,
            create_missing_runs=not args.no_create_runs,
            process_inbox=not args.no_process_inbox,
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        if not args.watch:
            return 1 if result["inbox"]["failed_count"] else 0
        time.sleep(max(args.interval_seconds, 1.0))


if __name__ == "__main__":
    raise SystemExit(main())
