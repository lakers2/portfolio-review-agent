from __future__ import annotations

import argparse
import json
from pathlib import Path

from portfolio_review_agent.change_reasons import load_change_reasons
from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.models import AccountMode, to_jsonable
from portfolio_review_agent.portfolio_review import (
    build_portfolio_review,
    load_information_analyses,
    summarize_reviews,
    write_review_artifacts,
)
from portfolio_review_agent.risk_policy import load_risk_policy
from portfolio_review_agent.snapshot_sync import sync_portfolio_snapshot
from portfolio_review_agent.thesis import load_thesis_registry
from portfolio_review_agent.trade_change_queue import upsert_trade_change_backlog


def load_latest_review(out_root: Path) -> dict | None:
    latest_path = out_root / "latest.json"
    if latest_path.exists():
        try:
            return json.loads(latest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    latest = summarize_reviews(out_root, limit=1).get("latest")
    if not latest or not latest.get("path"):
        return None
    try:
        return json.loads(Path(latest["path"]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run real-account read-only portfolio review.")
    parser.add_argument("--account-mode", default=AccountMode.REAL_READONLY_MOOMOO.value, choices=[mode.value for mode in AccountMode])
    parser.add_argument("--review-type", default="daily", choices=["daily", "weekly"])
    parser.add_argument("--broker", default="moomoo", choices=["moomoo"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=11111)
    parser.add_argument("--security-firm", default="NONE")
    parser.add_argument("--account-id", default="")
    parser.add_argument("--snapshot-json", default="")
    parser.add_argument("--thesis-registry", default="data/thesis_registry.json")
    parser.add_argument("--include-information-trades", action="store_true")
    parser.add_argument("--information-root", default="runs/information_analyses")
    parser.add_argument("--runs-root", default="runs")
    parser.add_argument("--risk-policy", default="data/risk_policy.json")
    args = parser.parse_args()

    if args.snapshot_json:
        snapshot_payload = json.loads(Path(args.snapshot_json).read_text(encoding="utf-8"))
        from portfolio_review_agent.test_helpers import snapshot_from_payload

        snapshot = snapshot_from_payload(snapshot_payload)
    else:
        snapshot = sync_portfolio_snapshot(
            broker=args.broker,
            account_mode=AccountMode(args.account_mode),
            host=args.host,
            port=args.port,
            security_firm=args.security_firm,
            account_id=args.account_id,
            write_ledger=True,
            runs_root=args.runs_root,
        )["snapshot"]

    analyses = load_information_analyses(args.information_root) if args.include_information_trades else []
    review = build_portfolio_review(
        snapshot,
        review_type=args.review_type,
        thesis_registry=load_thesis_registry(args.thesis_registry),
        information_analyses=analyses,
        previous_review=load_latest_review(Path(args.runs_root) / "portfolio_reviews"),
        change_reasons=load_change_reasons(Path(args.runs_root) / "change_reasons"),
        risk_policy=load_risk_policy(args.risk_policy),
    )
    artifacts = write_review_artifacts(review, Path(args.runs_root) / "portfolio_reviews")
    JsonStore(args.runs_root).write_json("portfolio_reviews/latest.json", review)
    trade_change_backlog = upsert_trade_change_backlog(
        review.position_changes,
        review.review_id,
        Path(args.runs_root) / "trade_change_queue",
    )
    print(json.dumps({"review": to_jsonable(review), "artifacts": artifacts, "trade_change_backlog": trade_change_backlog}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
