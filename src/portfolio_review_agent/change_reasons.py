from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


def build_change_reason(
    symbol: str,
    reason: str,
    source_refs: list[str] | None = None,
    reason_type: str = "user_note",
) -> dict[str, Any]:
    return {
        "reason_id": new_id("chg_reason"),
        "created_at": now_utc(),
        "symbol": normalize_symbol(symbol),
        "reason": reason,
        "reason_type": reason_type,
        "source_refs": [str(item) for item in source_refs or []],
    }


def write_change_reason(reason: dict[str, Any], root: str | Path = "runs/change_reasons") -> Path:
    reason_id = str(reason.get("reason_id") or new_id("chg_reason"))
    reason["reason_id"] = reason_id
    path = Path(root) / f"{reason_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(reason), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_change_reasons(root: str | Path = "runs/change_reasons") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for file_path in path.glob("*.json"):
        try:
            rows.append(json.loads(file_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows
