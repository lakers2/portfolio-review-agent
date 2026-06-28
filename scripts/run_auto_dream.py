from __future__ import annotations

import argparse
import json

from portfolio_review_agent.auto_dream import run_auto_dream


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Portfolio Review Agent AutoDream reflection.")
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--run-date", default="")
    args = parser.parse_args()

    result = run_auto_dream(args.runs_root, force=args.force, run_date=args.run_date)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
