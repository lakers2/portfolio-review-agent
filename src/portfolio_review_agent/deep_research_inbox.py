from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.deep_research_runs import load_deep_research_run
from portfolio_review_agent.models import now_utc, to_jsonable


def process_deep_research_result_file(
    path: str | Path,
    runs_root: str | Path = "runs",
    thesis_registry_path: str = "data/thesis_registry.json",
) -> dict[str, Any]:
    result_path = Path(path)
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    run_id = str(payload.get("run_id", ""))
    if not run_id:
        raise ValueError("run_id is required")
    run = load_deep_research_run(run_id, Path(runs_root) / "deep_research_runs")
    if not run:
        raise KeyError(f"deep research run not found: {run_id}")
    payload["task_id"] = str(run.get("task_id", ""))
    from portfolio_review_agent.api_server import PortfolioReviewApi

    api = PortfolioReviewApi(runs_root=str(runs_root), thesis_registry_path=thesis_registry_path)
    status, result = api.post("/v1/portfolio-review/research-tasks/deep-research-results", payload)
    if status != 200:
        raise ValueError(json.dumps(to_jsonable(result), sort_keys=True))
    return {"status": status, "result": result, "source_file": str(result_path)}


def process_deep_research_results_inbox(
    inbox_root: str | Path = "runs/deep_research_results_inbox",
    runs_root: str | Path = "runs",
    thesis_registry_path: str = "data/thesis_registry.json",
) -> dict[str, Any]:
    inbox = Path(inbox_root)
    inbox.mkdir(parents=True, exist_ok=True)
    processed_dir = inbox / "processed"
    failed_dir = inbox / "failed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    failed_dir.mkdir(parents=True, exist_ok=True)
    processed = []
    failed = []
    for path in sorted(inbox.glob("*.json")):
        try:
            result = process_deep_research_result_file(path, runs_root, thesis_registry_path)
            destination = move_with_timestamp(path, processed_dir)
            result["archived_to"] = str(destination)
            processed.append(result)
        except Exception as exc:  # noqa: BLE001 - keep inbox processor resilient.
            destination = move_with_timestamp(path, failed_dir)
            failed.append({"source_file": str(path), "archived_to": str(destination), "error": str(exc)})
    return {
        "processed_count": len(processed),
        "failed_count": len(failed),
        "processed": processed,
        "failed": failed,
        "live_trading": "forbidden",
    }


def move_with_timestamp(path: Path, directory: Path) -> Path:
    safe_time = now_utc().replace(":", "").replace("-", "")
    destination = directory / f"{path.stem}.{safe_time}{path.suffix}"
    path.rename(destination)
    return destination
