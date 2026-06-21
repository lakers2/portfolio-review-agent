from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.change_reasons import load_change_reasons
from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.models import AccountMode, new_id, now_utc, to_jsonable
from portfolio_review_agent.portfolio_review import (
    build_portfolio_review,
    load_information_analyses,
    summarize_reviews,
    write_review_artifacts,
)
from portfolio_review_agent.risk_policy import load_risk_policy
from portfolio_review_agent.snapshot_sync import sync_portfolio_snapshot
from portfolio_review_agent.thesis import load_thesis_registry


def run_daily_cycle(
    broker: str = "moomoo",
    account_mode: AccountMode = AccountMode.REAL_READONLY_MOOMOO,
    include_information_trades: bool = True,
    information_root: str = "runs/information_analyses",
    thesis_registry_path: str = "data/thesis_registry.json",
    runs_root: str = "runs",
    host: str = "127.0.0.1",
    port: int = 11111,
    security_firm: str = "NONE",
    risk_policy_path: str = "data/risk_policy.json",
) -> dict[str, Any]:
    cycle = {
        "cycle_id": new_id("cycle"),
        "created_at": now_utc(),
        "account_mode": account_mode,
        "live_trading": "forbidden",
        "steps": [],
        "status": "completed",
    }
    try:
        sync = sync_portfolio_snapshot(
            broker=broker,
            account_mode=account_mode,
            host=host,
            port=port,
            security_firm=security_firm,
            write_ledger=True,
            runs_root=runs_root,
        )
        cycle["steps"].append({"name": "sync_portfolio_snapshot", "ok": True, "status": sync["snapshot"].status, "paths": sync["paths"]})
        analyses = load_information_analyses(information_root) if include_information_trades else []
        review = build_portfolio_review(
            sync["snapshot"],
            review_type="daily",
            thesis_registry=load_thesis_registry(thesis_registry_path),
            information_analyses=analyses,
            previous_review=_load_latest_review(Path(runs_root) / "portfolio_reviews"),
            change_reasons=load_change_reasons(Path(runs_root) / "change_reasons"),
            risk_policy=load_risk_policy(risk_policy_path),
        )
        artifacts = write_review_artifacts(review, Path(runs_root) / "portfolio_reviews")
        JsonStore(runs_root).write_json("portfolio_reviews/latest.json", review)
        cycle["steps"].append({"name": "portfolio_review", "ok": True, "review_id": review.review_id, "artifacts": artifacts})
        cycle["review_id"] = review.review_id
        if review.status == "no_data":
            cycle["status"] = "degraded"
    except Exception as exc:
        cycle["status"] = "failed"
        cycle["steps"].append({"name": "daily_cycle", "ok": False, "error": str(exc)})
    path = JsonStore(runs_root).write_json(f"daily_cycles/{cycle['cycle_id']}.json", cycle)
    cycle["path"] = str(path)
    return to_jsonable(cycle)


def _load_latest_review(out_root: Path) -> dict | None:
    latest = summarize_reviews(out_root, limit=1).get("latest")
    if not latest or not latest.get("path"):
        return None
    try:
        return json.loads(Path(latest["path"]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
