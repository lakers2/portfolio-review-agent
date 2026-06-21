from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


VALID_STRATEGY_STATUS = {"draft", "reviewing", "accepted", "rejected", "deferred", "archived"}
VALID_STRATEGY_TYPES = {
    "buy_stock",
    "trim_stock",
    "hold",
    "watch_only",
    "protective_put",
    "covered_call",
    "cash_secured_put",
    "pair_trade",
    "hedge",
}

CONFLICTING_STRATEGY_PAIRS = {
    frozenset({"buy_stock", "trim_stock"}): "buy_more_vs_trim",
    frozenset({"buy_stock", "hedge"}): "add_exposure_vs_hedge",
    frozenset({"buy_stock", "protective_put"}): "add_exposure_vs_downside_protection",
    frozenset({"hold", "trim_stock"}): "hold_vs_trim",
    frozenset({"covered_call", "buy_stock"}): "income_overlay_vs_add_exposure",
}


def build_strategy_idea(
    symbol: str,
    strategy_type: str,
    thesis: str,
    expected_outcome: str = "",
    risk_notes: str = "",
    source_task_id: str = "",
    evidence_ids: list[str] | None = None,
    checklist: dict[str, Any] | None = None,
    priority: int | None = None,
    expires_at: str = "",
    target_date: str = "",
    target_weight: float | None = None,
) -> dict[str, Any]:
    if strategy_type not in VALID_STRATEGY_TYPES:
        raise ValueError(f"invalid strategy type: {strategy_type}")
    return {
        "strategy_id": new_id("strat"),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "symbol": normalize_symbol(symbol) if symbol else "",
        "strategy_type": strategy_type,
        "status": "draft",
        "thesis": thesis,
        "expected_outcome": expected_outcome,
        "risk_notes": risk_notes,
        "source_task_id": source_task_id,
        "evidence_ids": [str(item) for item in evidence_ids or []],
        "expires_at": expires_at,
        "target_date": target_date,
        "target_weight": target_weight,
        "priority": priority if priority is not None else default_priority(strategy_type),
        "checklist": checklist or default_checklist(strategy_type),
        "lifecycle": {
            "state": "active",
            "reason": "New strategy idea is awaiting review.",
            "age_days": 0,
            "review_required": True,
        },
        "live_trading": "forbidden",
    }


def default_checklist(strategy_type: str) -> dict[str, Any]:
    option_strategy = strategy_type in {"protective_put", "covered_call", "cash_secured_put"}
    checklist = {
        "fits_thesis": None,
        "position_size_reviewed": None,
        "max_loss_understood": None,
        "overlap_checked": None,
        "options_risk_required": option_strategy,
        "options_risk_reviewed": None if option_strategy else "not_applicable",
    }
    type_specific = {
        "buy_stock": {
            "valuation_reviewed": None,
            "target_weight_defined": None,
            "add_trigger_defined": None,
        },
        "trim_stock": {
            "trim_reason_documented": None,
            "tax_and_liquidity_reviewed": None,
            "remaining_position_plan_defined": None,
        },
        "protective_put": {
            "expiry_strike_premium_reviewed": None,
            "iv_reviewed": None,
            "hedge_ratio_defined": None,
        },
        "covered_call": {
            "assignment_risk_understood": None,
            "upside_cap_reviewed": None,
            "ex_dividend_risk_reviewed": None,
        },
        "cash_secured_put": {
            "cash_reserved": None,
            "assignment_plan_defined": None,
            "break_even_reviewed": None,
        },
        "hedge": {
            "hedge_ratio_defined": None,
            "basis_risk_reviewed": None,
            "unwind_trigger_defined": None,
        },
        "hold": {
            "next_review_trigger_defined": None,
            "invalidation_points_current": None,
        },
        "watch_only": {
            "follow_up_trigger_defined": None,
            "data_needed_defined": None,
        },
    }
    checklist.update(type_specific.get(strategy_type, {}))
    return checklist


def default_priority(strategy_type: str) -> int:
    priorities = {
        "trim_stock": 10,
        "buy_stock": 10,
        "hold": 20,
        "hedge": 25,
        "protective_put": 30,
        "covered_call": 30,
        "cash_secured_put": 30,
        "watch_only": 40,
        "pair_trade": 50,
    }
    return priorities.get(strategy_type, 100)


def write_strategy_idea(idea: dict[str, Any], root: str | Path = "runs/strategy_ideas") -> Path:
    strategy_id = str(idea.get("strategy_id", ""))
    if not strategy_id:
        raise ValueError("strategy_id is required")
    path = Path(root) / f"{strategy_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(idea), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_strategy_idea(strategy_id: str, root: str | Path = "runs/strategy_ideas") -> dict[str, Any]:
    path = Path(root) / f"{strategy_id}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def list_strategy_ideas(root: str | Path = "runs/strategy_ideas") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for item_path in path.glob("*.json"):
        try:
            rows.append(json.loads(item_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows = with_lifecycle(rows)
    rows.sort(key=lambda item: int(item.get("priority", default_priority(str(item.get("strategy_type", ""))))))
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows


def detect_strategy_conflicts(ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    active = [item for item in with_lifecycle(ideas) if strategy_is_open(item)]
    conflicts = []
    for index, left in enumerate(active):
        for right in active[index + 1 :]:
            if not left.get("symbol") or left.get("symbol") != right.get("symbol"):
                continue
            conflict_type = CONFLICTING_STRATEGY_PAIRS.get(
                frozenset({str(left.get("strategy_type", "")), str(right.get("strategy_type", ""))})
            )
            if not conflict_type:
                continue
            conflicts.append(
                {
                    "conflict_id": f"{left.get('strategy_id')}_{right.get('strategy_id')}",
                    "symbol": left.get("symbol", ""),
                    "strategy_ids": [left.get("strategy_id", ""), right.get("strategy_id", "")],
                    "strategy_types": [left.get("strategy_type", ""), right.get("strategy_type", "")],
                    "conflict_type": conflict_type,
                    "severity": "high" if "trim" in conflict_type or "hedge" in conflict_type else "medium",
                    "reason": conflict_reason(conflict_type, str(left.get("symbol", ""))),
                    "live_trading": "forbidden",
                }
            )
    conflicts.sort(key=lambda item: (str(item.get("symbol", "")), str(item.get("conflict_type", ""))))
    return conflicts


def decision_needed_queue(ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in with_lifecycle(ideas):
        lifecycle_state = item.get("lifecycle", {})
        if not strategy_is_open(item):
            continue
        if item.get("status") in {"draft", "reviewing", "deferred"} or lifecycle_state.get("review_required", False):
            rows.append(item)
    rows.sort(key=lambda item: str(item.get("expires_at") or "9999-12-31"))
    rows.sort(key=lambda item: int(item.get("priority", default_priority(str(item.get("strategy_type", ""))))))
    return rows


def strategy_is_open(idea: dict[str, Any]) -> bool:
    if idea.get("status") in {"rejected", "archived"}:
        return False
    lifecycle_state = (idea.get("lifecycle") or {}).get("state")
    return lifecycle_state not in {"closed", "expired", "superseded"}


def conflict_reason(conflict_type: str, symbol: str) -> str:
    reasons = {
        "buy_more_vs_trim": f"{symbol} has both add-exposure and reduce-exposure drafts.",
        "add_exposure_vs_hedge": f"{symbol} has both add-exposure and hedge drafts.",
        "add_exposure_vs_downside_protection": f"{symbol} has both add-exposure and downside-protection drafts.",
        "hold_vs_trim": f"{symbol} has both hold and trim drafts.",
        "income_overlay_vs_add_exposure": f"{symbol} has both covered-call and add-exposure drafts.",
    }
    return reasons.get(conflict_type, f"{symbol} has potentially conflicting strategy drafts.")


def update_strategy_status(
    strategy_id: str,
    status: str,
    note: str = "",
    root: str | Path = "runs/strategy_ideas",
) -> dict[str, Any]:
    if status not in VALID_STRATEGY_STATUS:
        raise ValueError(f"invalid strategy status: {status}")
    idea = load_strategy_idea(strategy_id, root)
    if not idea:
        raise KeyError(f"strategy idea not found: {strategy_id}")
    idea["status"] = status
    idea["decision_note"] = note
    idea["updated_at"] = now_utc()
    idea["lifecycle"] = evaluate_strategy_lifecycle(idea)
    write_strategy_idea(idea, root)
    return idea


def with_lifecycle(ideas: list[dict[str, Any]], stale_days: int = 30) -> list[dict[str, Any]]:
    latest_by_key = latest_ids_by_key(ideas)
    rows = []
    for idea in ideas:
        item = dict(idea)
        item["lifecycle"] = evaluate_strategy_lifecycle(item, latest_by_key=latest_by_key, stale_days=stale_days)
        rows.append(item)
    return rows


def evaluate_strategy_lifecycle(
    idea: dict[str, Any],
    latest_by_key: dict[tuple[str, str], str] | None = None,
    stale_days: int = 30,
    now: str | None = None,
) -> dict[str, Any]:
    status = str(idea.get("status", "draft"))
    created_at = str(idea.get("created_at", ""))
    strategy_id = str(idea.get("strategy_id", ""))
    key = (str(idea.get("symbol", "")), str(idea.get("strategy_type", "")))
    age_days = days_between(created_at, now or now_utc())
    if status in {"rejected", "archived"}:
        return lifecycle("closed", f"Strategy is {status}.", age_days, review_required=False)
    if status == "accepted":
        return lifecycle("accepted", "Strategy was accepted and should be tracked separately from drafts.", age_days)
    if is_expired(str(idea.get("expires_at", "")), now or now_utc()):
        return lifecycle("expired", "Strategy passed its expires_at date.", age_days)
    if latest_by_key and latest_by_key.get(key) and latest_by_key[key] != strategy_id:
        return lifecycle("superseded", "A newer strategy idea exists for the same symbol and strategy type.", age_days)
    if age_days is not None and age_days > stale_days and status in {"draft", "reviewing", "deferred"}:
        return lifecycle("stale", f"Strategy has not been resolved for more than {stale_days} days.", age_days)
    return lifecycle("active", "Strategy is active and awaiting review.", age_days)


def lifecycle(state: str, reason: str, age_days: int | None, review_required: bool = True) -> dict[str, Any]:
    return {
        "state": state,
        "reason": reason,
        "age_days": age_days,
        "review_required": review_required,
    }


def latest_ids_by_key(ideas: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    latest: dict[tuple[str, str], tuple[str, str]] = {}
    for idea in ideas:
        key = (str(idea.get("symbol", "")), str(idea.get("strategy_type", "")))
        created_at = str(idea.get("created_at", ""))
        strategy_id = str(idea.get("strategy_id", ""))
        if not strategy_id:
            continue
        if key not in latest or created_at > latest[key][0]:
            latest[key] = (created_at, strategy_id)
    return {key: value[1] for key, value in latest.items()}


def days_between(start: str, end: str) -> int | None:
    start_dt = parse_utc(start)
    end_dt = parse_utc(end)
    if not start_dt or not end_dt:
        return None
    return max(0, (end_dt - start_dt).days)


def is_expired(expires_at: str, now: str) -> bool:
    expires = parse_utc(expires_at)
    current = parse_utc(now)
    if not expires or not current:
        return False
    return expires < current


def parse_utc(value: str) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError:
        return None


def ideas_from_research_memo(task: dict[str, Any]) -> list[dict[str, Any]]:
    memo = task.get("memo") or {}
    raw_ideas = memo.get("strategy_ideas") or []
    ideas = []
    for index, raw in enumerate(raw_ideas):
        ideas.append(
            build_strategy_idea(
                symbol=str(raw.get("symbol") or task.get("symbol") or ""),
                strategy_type=str(raw.get("strategy_type", "watch_only")),
                thesis=str(raw.get("thesis") or raw.get("reason") or task.get("question") or ""),
                expected_outcome=str(raw.get("expected_outcome", "")),
                risk_notes=str(raw.get("risk_notes", "")),
                source_task_id=str(task.get("task_id", "")),
                evidence_ids=[str(item) for item in raw.get("evidence_ids", [])],
                checklist=raw.get("checklist"),
                priority=int(raw.get("priority", index * 10 + default_priority(str(raw.get("strategy_type", "watch_only"))))),
                expires_at=str(raw.get("expires_at", "")),
                target_weight=float(raw["target_weight"]) if raw.get("target_weight") is not None else None,
            )
        )
    return ideas
