from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


def build_decision_entry(
    entity_type: str,
    entity_id: str,
    decision: str,
    symbol: str = "",
    note: str = "",
    refs: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "decision_id": new_id("dec"),
        "created_at": now_utc(),
        "entity_type": entity_type,
        "entity_id": entity_id,
        "symbol": normalize_symbol(symbol) if symbol else "",
        "decision": decision,
        "note": note,
        "refs": [str(item) for item in refs or []],
        "live_trading": "forbidden",
    }


def write_decision_entry(entry: dict[str, Any], root: str | Path = "runs/decision_log") -> Path:
    decision_id = str(entry.get("decision_id", ""))
    if not decision_id:
        raise ValueError("decision_id is required")
    path = Path(root) / f"{decision_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(entry), indent=2, sort_keys=True), encoding="utf-8")
    return path


def list_decision_entries(root: str | Path = "runs/decision_log") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for item_path in path.glob("*.json"):
        try:
            rows.append(json.loads(item_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows


def log_decision(
    root: str | Path,
    entity_type: str,
    entity_id: str,
    decision: str,
    symbol: str = "",
    note: str = "",
    refs: list[str] | None = None,
) -> dict[str, Any]:
    entry = build_decision_entry(entity_type, entity_id, decision, symbol=symbol, note=note, refs=refs)
    write_decision_entry(entry, root)
    return entry
