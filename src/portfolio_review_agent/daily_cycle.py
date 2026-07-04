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
from portfolio_review_agent.trade_change_queue import upsert_trade_change_backlog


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
    include_auto_dream: bool = False,
    include_x_blogger_monitor: bool = False,
    x_bloggers: list[str] | None = None,
    x_blogger_limit: int = 20,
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
        backlog = upsert_trade_change_backlog(review.position_changes, review.review_id, Path(runs_root) / "trade_change_queue")
        cycle["steps"].append({"name": "trade_change_backlog", "ok": True, "pending": len(backlog)})
        cycle["review_id"] = review.review_id
        if review.status == "no_data":
            cycle["status"] = "degraded"
        if include_x_blogger_monitor:
            from portfolio_review_agent.x_blogger_monitor import run_x_blogger_monitor

            try:
                monitor = run_x_blogger_monitor(
                    bloggers=x_bloggers,
                    limit=x_blogger_limit,
                    runs_root=runs_root,
                )
                cycle["steps"].append(
                    {
                        "name": "x_blogger_monitor",
                        "ok": monitor["status"] in {"completed", "degraded"},
                        "status": monitor["status"],
                        "run_id": monitor["run_id"],
                    }
                )
                if monitor["status"] != "completed" and cycle["status"] == "completed":
                    cycle["status"] = "degraded"
            except Exception as exc:
                cycle["steps"].append({"name": "x_blogger_monitor", "ok": False, "error": str(exc)})
                if cycle["status"] == "completed":
                    cycle["status"] = "degraded"
        if include_auto_dream:
            from portfolio_review_agent.auto_dream import run_auto_dream

            try:
                dream = run_auto_dream(runs_root)
                cycle["steps"].append({"name": "auto_dream", "ok": True, "dream_id": dream["dream_id"]})
            except Exception as exc:
                cycle["steps"].append({"name": "auto_dream", "ok": False, "error": str(exc)})
                if cycle["status"] == "completed":
                    cycle["status"] = "degraded"
    except Exception as exc:
        cycle["status"] = "failed"
        cycle["steps"].append({"name": "daily_cycle", "ok": False, "error": str(exc)})
    path = JsonStore(runs_root).write_json(f"daily_cycles/{cycle['cycle_id']}.json", cycle)
    cycle["path"] = str(path)
    return to_jsonable(cycle)


def _load_latest_review(out_root: Path) -> dict | None:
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
