from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from portfolio_review_agent.deep_research_automation import (
    build_deep_research_operator_state,
    claim_next_deep_research_operator_package,
)
from portfolio_review_agent.deep_research_inbox import process_deep_research_results_inbox
from portfolio_review_agent.models import to_jsonable


def main() -> int:
    parser = argparse.ArgumentParser(description="Claim Deep Research operator work and process returned results.")
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--thesis-registry", default="data/thesis_registry.json")
    parser.add_argument("--api-base", default="http://127.0.0.1:8090")
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--interval-seconds", type=float, default=30.0)
    parser.add_argument("--no-claim", action="store_true")
    parser.add_argument("--no-process-inbox", action="store_true")
    args = parser.parse_args()

    while True:
        payload = run_once(
            runs_root=args.runs_root,
            thesis_registry_path=args.thesis_registry,
            api_base=args.api_base,
            claim=not args.no_claim,
            process_inbox=not args.no_process_inbox,
        )
        print(json.dumps(to_jsonable(payload), indent=2, sort_keys=True))
        if not args.watch:
            return 1 if payload.get("inbox", {}).get("failed_count") else 0
        time.sleep(max(args.interval_seconds, 1.0))


def run_once(
    runs_root: str | Path = "runs",
    thesis_registry_path: str = "data/thesis_registry.json",
    api_base: str = "http://127.0.0.1:8090",
    claim: bool = True,
    process_inbox: bool = True,
) -> dict:
    root = Path(runs_root)
    claim_payload = (
        claim_next_deep_research_operator_package(runs_root=root, api_base=api_base)
        if claim
        else {"claimed": False, "message": "Claim disabled.", "live_trading": "forbidden"}
    )
    inbox = (
        process_deep_research_results_inbox(
            inbox_root=root / "deep_research_results_inbox",
            runs_root=root,
            thesis_registry_path=thesis_registry_path,
        )
        if process_inbox
        else {"processed_count": 0, "failed_count": 0, "processed": [], "failed": [], "live_trading": "forbidden"}
    )
    state = build_deep_research_operator_state(root)
    return {
        "operator_claim": claim_payload,
        "inbox": inbox,
        "operator_state": state,
        "next_step": next_step(claim_payload, state),
        "live_trading": "forbidden",
    }


def next_step(claim_payload: dict, state: dict) -> str:
    if claim_payload.get("claimed"):
        paths = claim_payload.get("operator_package_paths") or {}
        handoff = paths.get("computer_use_handoff") or paths.get("prompt") or paths.get("directory") or ""
        return f"External operator should run the package and return JSON. Handoff: {handoff}"
    if state.get("running_count"):
        return "Waiting for an external Deep Research result JSON in the inbox or API."
    if state.get("inbox_pending_count"):
        return "Process pending result JSON files from the inbox."
    return "No ready Deep Research work is queued."


if __name__ == "__main__":
    raise SystemExit(main())
