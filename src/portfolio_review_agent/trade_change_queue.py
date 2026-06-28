from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import PositionChange, now_utc, to_jsonable
from portfolio_review_agent.trade_journal import trade_action_from_suggestion


TRADE_CHANGE_TYPES = {"added", "removed", "increased", "decreased"}
OPEN_STATUSES = {"pending_journal"}


def upsert_trade_change_backlog(
    changes: list[PositionChange | dict[str, Any]],
    review_id: str,
    root: str | Path = "runs/trade_change_queue",
) -> list[dict[str, Any]]:
    rows = list_trade_change_backlog(root, include_closed=True)
    by_id = {str(item.get("change_id", "")): item for item in rows}
    for change in changes:
        payload = change_to_payload(change, review_id)
        if not payload:
            continue
        existing = by_id.get(payload["change_id"])
        if existing:
            existing["updated_at"] = now_utc()
            existing["latest_review_id"] = review_id
            append_unique(existing.setdefault("review_ids", []), review_id)
            if existing.get("status") not in {"journaled", "archived"}:
                existing["status"] = "pending_journal"
            write_trade_change(existing, root)
        else:
            write_trade_change(payload, root)
            rows.append(payload)
            by_id[payload["change_id"]] = payload
    return list_trade_change_backlog(root)


def list_trade_change_backlog(root: str | Path = "runs/trade_change_queue", include_closed: bool = False) -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for item_path in path.glob("*.json"):
        try:
            item = json.loads(item_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if include_closed or item.get("status") in OPEN_STATUSES:
            rows.append(item)
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows


def mark_trade_change_journaled(
    change_id: str,
    journal_id: str,
    root: str | Path = "runs/trade_change_queue",
) -> dict[str, Any]:
    path = Path(root) / f"{change_id}.json"
    if not path.exists():
        return {}
    try:
        item = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    item["status"] = "journaled"
    item["journal_id"] = journal_id
    item["updated_at"] = now_utc()
    write_trade_change(item, root)
    return item


def change_to_payload(change: PositionChange | dict[str, Any], review_id: str) -> dict[str, Any]:
    change_type = str(change_field(change, "change_type", ""))
    if change_type not in TRADE_CHANGE_TYPES:
        return {}
    symbol = str(change_field(change, "symbol", ""))
    quantity_before = float(change_field(change, "quantity_before", 0.0))
    quantity_after = float(change_field(change, "quantity_after", 0.0))
    weight_before = float(change_field(change, "weight_before", 0.0))
    weight_after = float(change_field(change, "weight_after", 0.0))
    quantity_delta = float(change_field(change, "quantity_delta", quantity_after - quantity_before))
    market_value_before = float(change_field(change, "market_value_before", 0.0))
    market_value_after = float(change_field(change, "market_value_after", 0.0))
    action = action_from_change_type(change_type)
    return {
        "change_id": change_id(symbol, change_type, quantity_before, quantity_after),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "status": "pending_journal",
        "symbol": symbol,
        "action": action,
        "change_type": change_type,
        "quantity_before": quantity_before,
        "quantity_after": quantity_after,
        "quantity_delta": quantity_delta,
        "market_value_before": market_value_before,
        "market_value_after": market_value_after,
        "weight_before": round(weight_before, 6),
        "weight_after": round(weight_after, 6),
        "system_reason": str(change_field(change, "system_reason", "")),
        "user_reason": str(change_field(change, "user_reason", "")),
        "position_impact": f"{change_type}: {weight_before:.2%} -> {weight_after:.2%}",
        "review_ids": [review_id] if review_id else [],
        "latest_review_id": review_id,
        "journal_id": "",
    }


def write_trade_change(item: dict[str, Any], root: str | Path = "runs/trade_change_queue") -> Path:
    change_id_value = str(item.get("change_id", ""))
    if not change_id_value:
        raise ValueError("change_id is required")
    path = Path(root) / f"{change_id_value}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(item), indent=2, sort_keys=True), encoding="utf-8")
    return path


def change_id(symbol: str, change_type: str, quantity_before: float, quantity_after: float) -> str:
    key = f"{symbol}|{change_type}|{quantity_before:.6f}|{quantity_after:.6f}"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return f"tchg_{digest}"


def action_from_change_type(change_type: str) -> str:
    mapping = {
        "added": "buy",
        "removed": "sell",
        "increased": "add",
        "decreased": "trim",
    }
    return trade_action_from_suggestion(mapping.get(change_type, "watch"))


def change_field(change: PositionChange | dict[str, Any], field_name: str, default: Any = None) -> Any:
    if isinstance(change, dict):
        return change.get(field_name, default)
    return getattr(change, field_name, default)


def append_unique(values: list[str], value: str) -> None:
    if value and value not in values:
        values.append(value)
