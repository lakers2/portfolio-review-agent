from __future__ import annotations

import argparse
import json

from portfolio_review_agent.deep_research_inbox import process_deep_research_results_inbox


def main() -> int:
    parser = argparse.ArgumentParser(description="Process Deep Research result JSON files from an inbox.")
    parser.add_argument("--inbox-root", default="runs/deep_research_results_inbox")
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--thesis-registry", default="data/thesis_registry.json")
    args = parser.parse_args()
    result = process_deep_research_results_inbox(
        inbox_root=args.inbox_root,
        runs_root=args.runs_root,
        thesis_registry_path=args.thesis_registry,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["failed_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
