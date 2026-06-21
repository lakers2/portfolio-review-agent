from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


VALID_TRADE_JOURNAL_STATUS = {"draft", "recorded", "reviewed", "archived"}
VALID_TRADE_ACTIONS = {
    "buy",
    "sell",
    "add",
    "trim",
    "hold",
    "watch",
    "protective_put",
    "covered_call",
    "cash_secured_put",
    "hedge",
    "no_action",
}


def build_trade_journal_entry(
    symbol: str,
    action: str,
    user_rationale: str,
    trade_date: str = "",
    price: float | None = None,
    quantity: float | None = None,
    position_impact: str = "",
    linked_company_view: str = "",
    linked_industry_view: str = "",
    expected_outcome: str = "",
    risk: str = "",
    invalidation: str = "",
    review_date: str = "",
    post_trade_review: str = "",
    source_suggestion_id: str = "",
    source_refs: list[str] | None = None,
    status: str = "draft",
) -> dict[str, Any]:
    if action not in VALID_TRADE_ACTIONS:
        raise ValueError(f"invalid trade journal action: {action}")
    if status not in VALID_TRADE_JOURNAL_STATUS:
        raise ValueError(f"invalid trade journal status: {status}")
    if not user_rationale:
        raise ValueError("user_rationale is required")
    return {
        "journal_id": new_id("tj"),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "symbol": normalize_symbol(symbol) if symbol else "",
        "action": action,
        "status": status,
        "trade_date": trade_date,
        "price": price,
        "quantity": quantity,
        "position_impact": position_impact,
        "user_rationale": user_rationale,
        "linked_company_view": linked_company_view,
        "linked_industry_view": linked_industry_view,
        "expected_outcome": expected_outcome,
        "risk": risk,
        "invalidation": invalidation,
        "review_date": review_date,
        "post_trade_review": post_trade_review,
        "source_suggestion_id": source_suggestion_id,
        "source_refs": [str(item) for item in source_refs or [] if str(item)],
        "live_trading": "forbidden",
    }


def entry_from_investment_suggestion(suggestion: dict[str, Any]) -> dict[str, Any]:
    symbols = suggestion.get("affected_symbols") or []
    symbol = str(symbols[0]) if symbols else ""
    return build_trade_journal_entry(
        symbol=symbol,
        action=trade_action_from_suggestion(str(suggestion.get("suggestion_type", "watch"))),
        user_rationale=str(suggestion.get("rationale") or suggestion.get("recommendation") or "Converted AI suggestion."),
        expected_outcome=str(suggestion.get("recommendation", "")),
        risk=str(suggestion.get("risk", "")),
        source_suggestion_id=str(suggestion.get("suggestion_id", "")),
        source_refs=[str(item) for item in suggestion.get("source_refs", [])],
        status="draft",
    )


def trade_action_from_suggestion(suggestion_type: str) -> str:
    mapping = {
        "buy": "buy",
        "sell": "sell",
        "add": "add",
        "trim": "trim",
        "hold": "hold",
        "watch": "watch",
        "protective_put": "protective_put",
        "covered_call": "covered_call",
        "cash_secured_put": "cash_secured_put",
        "hedge": "hedge",
        "no_action": "no_action",
        "update_thesis": "watch",
        "research_more": "watch",
    }
    return mapping.get(suggestion_type, "watch")


def write_trade_journal_entry(entry: dict[str, Any], root: str | Path = "runs/trade_journal") -> Path:
    journal_id = str(entry.get("journal_id", ""))
    if not journal_id:
        raise ValueError("journal_id is required")
    path = Path(root) / f"{journal_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(entry), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_trade_journal_entry(journal_id: str, root: str | Path = "runs/trade_journal") -> dict[str, Any]:
    path = Path(root) / f"{journal_id}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def list_trade_journal_entries(root: str | Path = "runs/trade_journal") -> list[dict[str, Any]]:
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


def update_trade_journal_status(
    journal_id: str,
    status: str,
    post_trade_review: str = "",
    root: str | Path = "runs/trade_journal",
) -> dict[str, Any]:
    if status not in VALID_TRADE_JOURNAL_STATUS:
        raise ValueError(f"invalid trade journal status: {status}")
    entry = load_trade_journal_entry(journal_id, root)
    if not entry:
        raise KeyError(f"trade journal entry not found: {journal_id}")
    entry["status"] = status
    if post_trade_review:
        entry["post_trade_review"] = post_trade_review
    entry["updated_at"] = now_utc()
    write_trade_journal_entry(entry, root)
    return entry
