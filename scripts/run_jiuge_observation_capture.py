from __future__ import annotations

import argparse
import json

from portfolio_review_agent.jiuge_observation import DEFAULT_CAPTURE_ROOT, run_jiuge_observation_import


def main() -> int:
    parser = argparse.ArgumentParser(description="Import new Jiuge observation notes from long-screenshot captures.")
    parser.add_argument("--capture-root", default=str(DEFAULT_CAPTURE_ROOT))
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--capture-command", default="")
    args = parser.parse_args()

    result = run_jiuge_observation_import(
        capture_root=args.capture_root,
        runs_root=args.runs_root,
        capture_command=args.capture_command,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
