from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import normalize_symbol, now_utc, to_jsonable


VALID_ACTION_STATUS = {"open", "accepted", "rejected", "deferred", "converted_to_thesis_update", "converted_to_strategy_idea"}


def build_action_status(
    action_id: str,
    status: str,
    symbol: str = "",
    note: str = "",
) -> dict[str, Any]:
    if status not in VALID_ACTION_STATUS:
        raise ValueError(f"invalid action status: {status}")
    return {
        "action_id": action_id,
        "symbol": normalize_symbol(symbol) if symbol else "",
        "status": status,
        "note": note,
        "updated_at": now_utc(),
    }


def write_action_status(item: dict[str, Any], root: str | Path = "runs/action_statuses") -> Path:
    action_id = str(item.get("action_id", ""))
    if not action_id:
        raise ValueError("action_id is required")
    path = Path(root) / f"{action_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(item), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_action_statuses(root: str | Path = "runs/action_statuses") -> dict[str, dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return {}
    rows = {}
    for item_path in path.glob("*.json"):
        try:
            item = json.loads(item_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        action_id = str(item.get("action_id", ""))
        if action_id:
            rows[action_id] = item
    return rows


def update_action_status(
    action_id: str,
    status: str,
    symbol: str = "",
    note: str = "",
    root: str | Path = "runs/action_statuses",
) -> dict[str, Any]:
    item = build_action_status(action_id, status, symbol=symbol, note=note)
    write_action_status(item, root)
    return item
