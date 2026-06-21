from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.deep_research_inbox import process_deep_research_results_inbox
from portfolio_review_agent.deep_research_runs import (
    build_operator_package,
    build_deep_research_run,
    list_deep_research_runs,
    update_deep_research_run_status,
    write_deep_research_run,
    write_operator_package,
)
from portfolio_review_agent.decision_log import log_decision
from portfolio_review_agent.models import new_id, now_utc, to_jsonable
from portfolio_review_agent.research_tasks import list_research_tasks


def run_deep_research_automation_once(
    runs_root: str | Path = "runs",
    thesis_registry_path: str = "data/thesis_registry.json",
    api_base: str = "http://127.0.0.1:8090",
    create_missing_runs: bool = True,
    process_inbox: bool = True,
) -> dict[str, Any]:
    root = Path(runs_root)
    created_runs = create_runs_for_pending_deep_research_tasks(root, api_base) if create_missing_runs else []
    inbox_result = (
        process_deep_research_results_inbox(
            inbox_root=root / "deep_research_results_inbox",
            runs_root=root,
            thesis_registry_path=thesis_registry_path,
        )
        if process_inbox
        else {"processed_count": 0, "failed_count": 0, "processed": [], "failed": [], "live_trading": "forbidden"}
    )
    cycle = {
        "cycle_id": new_id("drbridge"),
        "created_at": now_utc(),
        "created_run_count": len(created_runs),
        "created_runs": created_runs,
        "inbox": inbox_result,
        "live_trading": "forbidden",
    }
    cycle_path = write_automation_cycle(cycle, root / "deep_research_automation_cycles")
    cycle["path"] = str(cycle_path)
    return cycle


def create_runs_for_pending_deep_research_tasks(root: Path, api_base: str) -> list[dict[str, Any]]:
    tasks = list_research_tasks(root / "research_tasks")
    runs = list_deep_research_runs(root / "deep_research_runs")
    covered_task_ids = {
        str(run.get("task_id", ""))
        for run in runs
        if str(run.get("status", "")) not in {"failed", "cancelled"}
    }
    created = []
    for task in tasks:
        task_id = str(task.get("task_id", ""))
        if str(task.get("research_mode", "local")) != "deep_research":
            continue
        if task_id in covered_task_ids:
            continue
        run = build_deep_research_run(task)
        run_path = write_deep_research_run(run, root / "deep_research_runs")
        package_paths = write_operator_package(run, root / "deep_research_operator_packages", api_base=api_base)
        created.append({"deep_research_run": run, "path": str(run_path), "operator_package_paths": package_paths})
        log_decision(
            root / "decision_log",
            "deep_research_run",
            str(run["run_id"]),
            "instructions_ready",
            symbol=str(task.get("symbol", "")),
            note=f"Deep Research automation bridge created a run for task {task_id}.",
            refs=[task_id],
        )
    return created


def claim_next_deep_research_operator_package(
    runs_root: str | Path = "runs",
    api_base: str = "http://127.0.0.1:8090",
    create_missing_runs: bool = True,
) -> dict[str, Any]:
    root = Path(runs_root)
    created_runs = create_runs_for_pending_deep_research_tasks(root, api_base) if create_missing_runs else []
    runs = list_deep_research_runs(root / "deep_research_runs")
    ready = [run for run in runs if str(run.get("status", "")) == "instructions_ready"]
    if not ready:
        return {
            "claimed": False,
            "created_run_count": len(created_runs),
            "created_runs": created_runs,
            "message": "No instructions_ready Deep Research run is available.",
            "live_trading": "forbidden",
        }
    run = ready[-1]
    updated = update_deep_research_run_status(
        str(run["run_id"]),
        "external_running",
        note="Operator package claimed by automation bridge.",
        root=root / "deep_research_runs",
    )
    package_paths = write_operator_package(updated, root / "deep_research_operator_packages", api_base=api_base)
    package = build_operator_package(updated, api_base=api_base)
    log_decision(
        root / "decision_log",
        "deep_research_run",
        str(updated["run_id"]),
        "external_running",
        note="Deep Research operator package claimed.",
        refs=[str(updated.get("task_id", ""))],
    )
    return {
        "claimed": True,
        "created_run_count": len(created_runs),
        "created_runs": created_runs,
        "deep_research_run": updated,
        "operator_package": package,
        "operator_package_paths": package_paths,
        "live_trading": "forbidden",
    }


def build_deep_research_operator_state(runs_root: str | Path = "runs") -> dict[str, Any]:
    root = Path(runs_root)
    runs = list_deep_research_runs(root / "deep_research_runs")
    status_counts: dict[str, int] = {}
    for run in runs:
        status = str(run.get("status", "unknown")) or "unknown"
        status_counts[status] = status_counts.get(status, 0) + 1

    inbox = root / "deep_research_results_inbox"
    pending_inbox = sorted(str(path) for path in inbox.glob("*.json")) if inbox.exists() else []
    processed_inbox = sorted(str(path) for path in (inbox / "processed").glob("*.json")) if (inbox / "processed").exists() else []
    failed_inbox = sorted(str(path) for path in (inbox / "failed").glob("*.json")) if (inbox / "failed").exists() else []
    package_root = root / "deep_research_operator_packages"
    package_dirs = sorted(str(path) for path in package_root.iterdir() if path.is_dir()) if package_root.exists() else []
    next_ready = next((run for run in runs if str(run.get("status", "")) == "instructions_ready"), {})
    active_runs = [
        run
        for run in runs
        if str(run.get("status", "")) in {"instructions_ready", "external_running", "web_submitted"}
    ]
    return {
        "status": "ready" if next_ready else ("running" if (status_counts.get("external_running") or status_counts.get("web_submitted")) else "idle"),
        "status_counts": status_counts,
        "ready_count": status_counts.get("instructions_ready", 0),
        "running_count": status_counts.get("external_running", 0),
        "web_submitted_count": status_counts.get("web_submitted", 0),
        "ingested_count": status_counts.get("results_ingested", 0),
        "failed_count": status_counts.get("failed", 0),
        "cancelled_count": status_counts.get("cancelled", 0),
        "package_count": len(package_dirs),
        "package_dirs": package_dirs,
        "inbox_pending_count": len(pending_inbox),
        "inbox_processed_count": len(processed_inbox),
        "inbox_failed_count": len(failed_inbox),
        "inbox_pending_files": pending_inbox,
        "next_ready_run": next_ready,
        "active_runs": active_runs[:10],
        "operator_contract": "claim-next -> ChatGPT Deep Research web submit -> result inbox/API -> Investment Suggestions",
        "safety": "real-account read-only; live trading forbidden",
        "live_trading": "forbidden",
    }


def write_automation_cycle(cycle: dict[str, Any], root: str | Path = "runs/deep_research_automation_cycles") -> Path:
    cycle_id = str(cycle.get("cycle_id", ""))
    if not cycle_id:
        raise ValueError("cycle_id is required")
    path = Path(root) / f"{cycle_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(cycle), indent=2, sort_keys=True), encoding="utf-8")
    return path
