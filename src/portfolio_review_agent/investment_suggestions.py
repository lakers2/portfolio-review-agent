from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


VALID_SUGGESTION_STATUS = {
    "pending_review",
    "accepted",
    "rejected",
    "deferred",
    "converted_to_trade_journal",
    "archived",
}

VALID_SUGGESTION_TYPES = {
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
    "update_thesis",
    "research_more",
    "no_action",
}

STRATEGY_TO_SUGGESTION_TYPE = {
    "buy_stock": "buy",
    "trim_stock": "trim",
    "hold": "hold",
    "watch_only": "watch",
    "protective_put": "protective_put",
    "covered_call": "covered_call",
    "cash_secured_put": "cash_secured_put",
    "hedge": "hedge",
}

REVIEW_ACTION_TO_SUGGESTION_TYPE = {
    "hold": "hold",
    "no_action": "no_action",
    "review": "research_more",
    "reduce": "trim",
    "add": "add",
    "hedge": "hedge",
    "watchlist": "watch",
    "update_thesis": "update_thesis",
    "action_draft": "research_more",
}


def build_investment_suggestion(
    suggestion_type: str,
    recommendation: str,
    rationale: str,
    risk: str = "",
    affected_symbols: list[str] | None = None,
    affected_themes: list[str] | None = None,
    source_refs: list[str] | None = None,
    evidence_ids: list[str] | None = None,
    linked_company_summary_ids: list[str] | None = None,
    linked_theme_summary_ids: list[str] | None = None,
    strategy_idea_ids: list[str] | None = None,
    research_task_ids: list[str] | None = None,
    account_scope: str = "portfolio",
    priority: str = "medium",
    status: str = "pending_review",
    source_origin: str = "",
) -> dict[str, Any]:
    if suggestion_type not in VALID_SUGGESTION_TYPES:
        raise ValueError(f"invalid suggestion type: {suggestion_type}")
    if status not in VALID_SUGGESTION_STATUS:
        raise ValueError(f"invalid suggestion status: {status}")
    if not recommendation:
        raise ValueError("recommendation is required")
    return {
        "suggestion_id": new_id("sugg"),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "suggestion_type": suggestion_type,
        "status": status,
        "priority": priority,
        "account_scope": account_scope,
        "source_origin": source_origin,
        "affected_symbols": normalize_symbols(affected_symbols or []),
        "affected_themes": [str(item) for item in affected_themes or [] if str(item)],
        "recommendation": recommendation,
        "rationale": rationale,
        "risk": risk,
        "source_refs": [str(item) for item in source_refs or [] if str(item)],
        "evidence_ids": [str(item) for item in evidence_ids or [] if str(item)],
        "linked_company_summary_ids": [str(item) for item in linked_company_summary_ids or [] if str(item)],
        "linked_theme_summary_ids": [str(item) for item in linked_theme_summary_ids or [] if str(item)],
        "strategy_idea_ids": [str(item) for item in strategy_idea_ids or [] if str(item)],
        "research_task_ids": [str(item) for item in research_task_ids or [] if str(item)],
        "decision_note": "",
        "converted_trade_journal_id": "",
        "live_trading": "forbidden",
    }


def suggestion_from_strategy_idea(idea: dict[str, Any], source: str = "strategy_idea") -> dict[str, Any]:
    strategy_type = str(idea.get("strategy_type", "watch_only"))
    suggestion_type = STRATEGY_TO_SUGGESTION_TYPE.get(strategy_type, "watch")
    symbol = str(idea.get("symbol", ""))
    recommendation = f"{strategy_type}: {symbol}".strip(": ")
    rationale = str(idea.get("thesis") or idea.get("expected_outcome") or "Review strategy idea.")
    return build_investment_suggestion(
        suggestion_type=suggestion_type,
        recommendation=recommendation,
        rationale=rationale,
        risk=str(idea.get("risk_notes", "")),
        affected_symbols=[symbol] if symbol else [],
        source_refs=[source],
        evidence_ids=[str(item) for item in idea.get("evidence_ids", [])],
        strategy_idea_ids=[str(idea.get("strategy_id", ""))] if idea.get("strategy_id") else [],
        research_task_ids=[str(idea.get("source_task_id", ""))] if idea.get("source_task_id") else [],
        priority=priority_from_strategy(idea),
        source_origin="strategy_idea",
    )


def suggestion_from_information_analysis(
    analysis: dict[str, Any],
    evidence: dict[str, Any] | None = None,
    company_summary: dict[str, Any] | None = None,
    theme_summaries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    direction = str(analysis.get("impact_direction", "neutral"))
    confidence = str(analysis.get("confidence", "unknown"))
    scope = analysis.get("instrument_scope") or {}
    primary_symbol = str(scope.get("primary_symbol") or "")
    symbols = [primary_symbol] if primary_symbol else []
    symbols.extend(str(item) for item in scope.get("related_symbols", []))
    themes = [str(item) for item in scope.get("sector_tags", []) if str(item)]
    for summary in theme_summaries or []:
        theme = str(summary.get("theme", ""))
        if theme and theme not in themes:
            themes.append(theme)
    evidence_text = str((analysis.get("research_brief") or {}).get("summary", "") or analysis.get("summary", "")).strip()
    label = primary_symbol or ", ".join(themes) or "portfolio"
    suggestion_type = suggestion_type_from_information_direction(direction, bool(primary_symbol))
    priority = priority_from_information(analysis)
    recommendation = recommendation_from_information(label, suggestion_type, direction)
    risk = risk_from_information(direction, confidence, evidence_text)
    source_ref = str(analysis.get("source_ref") or analysis.get("analysis_id") or "")
    evidence_id = str((evidence or {}).get("evidence_id", ""))
    company_summary_id = str((company_summary or {}).get("summary_id", ""))
    theme_summary_ids = [str(item.get("summary_id", "")) for item in theme_summaries or [] if item.get("summary_id")]
    return build_investment_suggestion(
        suggestion_type=suggestion_type,
        recommendation=recommendation,
        rationale=evidence_text or "Review incoming information and update investment view.",
        risk=risk,
        affected_symbols=symbols,
        affected_themes=themes,
        source_refs=[source_ref],
        evidence_ids=[evidence_id],
        linked_company_summary_ids=[company_summary_id],
        linked_theme_summary_ids=theme_summary_ids,
        priority=priority,
        source_origin="direct_user_information",
    )


def suggestion_from_review_action(action: Any, review_id: str = "") -> dict[str, Any]:
    payload = action if isinstance(action, dict) else {
        "symbol": getattr(action, "symbol", ""),
        "action_type": getattr(action, "action_type", ""),
        "priority": getattr(action, "priority", "medium"),
        "reason": getattr(action, "reason", ""),
        "evidence_refs": getattr(action, "evidence_refs", []),
        "risk_checks": getattr(action, "risk_checks", []),
        "action_id": getattr(action, "action_id", ""),
    }
    action_type = str(payload.get("action_type", "review"))
    if "." in action_type:
        action_type = action_type.rsplit(".", 1)[-1]
    suggestion_type = REVIEW_ACTION_TO_SUGGESTION_TYPE.get(action_type, "research_more")
    symbol = str(payload.get("symbol", ""))
    reason = str(payload.get("reason", "Review account-level action."))
    risk_checks = [str(item) for item in payload.get("risk_checks", []) if str(item)]
    recommendation = recommendation_from_review_action(symbol, suggestion_type, reason)
    return build_investment_suggestion(
        suggestion_type=suggestion_type,
        recommendation=recommendation,
        rationale=reason,
        risk=", ".join(risk_checks),
        affected_symbols=[symbol] if symbol else [],
        source_refs=[review_id],
        evidence_ids=[str(item) for item in payload.get("evidence_refs", [])],
        account_scope="account_review",
        priority=str(payload.get("priority", "medium")),
        source_origin="account_review",
    )


def is_thesis_backlog_review_action(action: Any) -> bool:
    payload = action if isinstance(action, dict) else {
        "action_type": getattr(action, "action_type", ""),
        "reason": getattr(action, "reason", ""),
        "risk_checks": getattr(action, "risk_checks", []),
        "details": getattr(action, "details", {}),
    }
    action_type = str(payload.get("action_type", ""))
    if "." in action_type:
        action_type = action_type.rsplit(".", 1)[-1]
    if action_type != "update_thesis":
        return False
    reason = str(payload.get("reason", "")).lower()
    risk_checks = {str(item) for item in payload.get("risk_checks", []) if str(item)}
    details = payload.get("details") or {}
    detail_keys = set(details.keys()) if isinstance(details, dict) else set()
    return (
        "missing_thesis" in risk_checks
        or "thesis_update_suggestions" in detail_keys
        or "create or approve a thesis record" in reason
    )


def is_thesis_backlog_suggestion(suggestion: dict[str, Any]) -> bool:
    if str(suggestion.get("source_origin", "")) != "account_review":
        return False
    if str(suggestion.get("suggestion_type", "")) != "update_thesis":
        return False
    risk = str(suggestion.get("risk", "")).lower()
    recommendation = str(suggestion.get("recommendation", "")).lower()
    rationale = str(suggestion.get("rationale", "")).lower()
    return (
        "missing_thesis" in risk
        or "update the investment thesis" in recommendation
        or "create or approve a thesis record" in rationale
    )


def recommendation_from_review_action(symbol: str, suggestion_type: str, reason: str) -> str:
    label = symbol or "portfolio"
    if suggestion_type == "update_thesis":
        return f"Update the investment thesis for {label} from account review."
    if suggestion_type == "trim":
        return f"Review whether to trim {label} based on account risk."
    if suggestion_type == "add":
        return f"Review whether to add to {label} after account review."
    if suggestion_type == "hedge":
        return f"Review whether to hedge {label}."
    if suggestion_type == "watch":
        return f"Add {label} to the watch queue."
    if suggestion_type == "hold":
        return f"Keep holding {label}; review rationale."
    if suggestion_type == "no_action":
        return f"No action for {label}; record rationale if needed."
    return f"Research {label} further from account review: {reason}"


def suggestion_type_from_information_direction(direction: str, has_symbol: bool) -> str:
    if direction == "supports_thesis":
        return "add" if has_symbol else "watch"
    if direction == "weakens_thesis":
        return "update_thesis"
    if direction == "contradicts_thesis":
        return "trim" if has_symbol else "update_thesis"
    return "research_more"


def recommendation_from_information(label: str, suggestion_type: str, direction: str) -> str:
    if suggestion_type == "add":
        return f"Review whether to add or keep exposure to {label} after supportive information."
    if suggestion_type == "trim":
        return f"Review whether to trim {label} or reduce risk after contradictory information."
    if suggestion_type == "update_thesis":
        return f"Update the investment thesis for {label} before changing position size."
    if suggestion_type == "watch":
        return f"Watch {label} for a possible future allocation."
    if direction == "neutral":
        return f"Research {label} further; current information is not enough for a trade decision."
    return f"Review {label} after new information."


def risk_from_information(direction: str, confidence: str, evidence: str) -> str:
    if direction == "supports_thesis":
        return f"Supportive information may already be priced in; confidence is {confidence}."
    if direction == "weakens_thesis":
        return f"Thesis may be weakening; confidence is {confidence}. Evidence: {evidence}"
    if direction == "contradicts_thesis":
        return f"Potential thesis invalidation; confidence is {confidence}. Evidence: {evidence}"
    return f"Information is neutral or incomplete; confidence is {confidence}."


def priority_from_information(analysis: dict[str, Any]) -> str:
    classification = analysis.get("impact_classification") or {}
    priority = str(classification.get("review_priority", "medium"))
    return priority if priority in {"high", "medium", "low"} else "medium"


def priority_from_strategy(idea: dict[str, Any]) -> str:
    raw = idea.get("priority")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return "medium"
    if value <= 10:
        return "high"
    if value >= 40:
        return "low"
    return "medium"


def normalize_symbols(symbols: list[str]) -> list[str]:
    rows: list[str] = []
    for symbol in symbols:
        normalized = normalize_symbol(str(symbol))
        if normalized and normalized not in rows:
            rows.append(normalized)
    return rows


def write_investment_suggestion(suggestion: dict[str, Any], root: str | Path = "runs/investment_suggestions") -> Path:
    suggestion_id = str(suggestion.get("suggestion_id", ""))
    if not suggestion_id:
        raise ValueError("suggestion_id is required")
    path = Path(root) / f"{suggestion_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(suggestion), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_investment_suggestion(
    suggestion_id: str,
    root: str | Path = "runs/investment_suggestions",
) -> dict[str, Any]:
    path = Path(root) / f"{suggestion_id}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def list_investment_suggestions(root: str | Path = "runs/investment_suggestions") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for item_path in path.glob("*.json"):
        try:
            rows.append(json.loads(item_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows = rank_and_mark_duplicates(rows)
    rows = annotate_suggestion_review_state(rows)
    rows.sort(key=lambda item: -int(item.get("rank_score", 0)))
    return rows


def rank_and_mark_duplicates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    seen: dict[str, str] = {}
    ranked = []
    for item in rows:
        row = dict(item)
        dedupe_key = suggestion_dedupe_key(row)
        row["dedupe_key"] = dedupe_key
        row["rank_score"] = suggestion_rank_score(row)
        if dedupe_key in seen:
            row["duplicate_of"] = seen[dedupe_key]
            row["is_duplicate"] = True
        else:
            row["duplicate_of"] = ""
            row["is_duplicate"] = False
            seen[dedupe_key] = str(row.get("suggestion_id", ""))
        ranked.append(row)
    return ranked


def suggestion_dedupe_key(suggestion: dict[str, Any]) -> str:
    source_refs = ",".join(sorted(str(item) for item in suggestion.get("source_refs", []) if str(item)))
    if str(suggestion.get("source_origin", "")) == "x_blogger_monitor" and source_refs:
        return "|".join([str(suggestion.get("source_origin", "")), source_refs])
    symbols = ",".join(sorted(str(item) for item in suggestion.get("affected_symbols", []) if str(item)))
    themes = ",".join(sorted(str(item) for item in suggestion.get("affected_themes", []) if str(item)))
    recommendation = " ".join(str(suggestion.get("recommendation", "")).lower().split())
    return "|".join([str(suggestion.get("suggestion_type", "")), symbols, themes, recommendation])


def suggestion_rank_score(suggestion: dict[str, Any]) -> int:
    status_score = {
        "pending_review": 100,
        "accepted": 80,
        "deferred": 60,
        "converted_to_trade_journal": 40,
        "rejected": 20,
        "archived": 0,
    }.get(str(suggestion.get("status", "")), 10)
    priority_score = {"high": 30, "medium": 20, "low": 10}.get(str(suggestion.get("priority", "")), 15)
    duplicate_penalty = -25 if suggestion.get("is_duplicate") else 0
    return status_score + priority_score + duplicate_penalty


def annotate_suggestion_review_state(
    rows: list[dict[str, Any]],
    stale_days: int = 10,
    now: str | None = None,
) -> list[dict[str, Any]]:
    reference = parse_time(now) if now else datetime.now(UTC)
    active = {"pending_review", "accepted", "deferred"}
    group_directions: dict[str, set[str]] = {}
    group_ids: dict[str, list[str]] = {}
    prepared: list[dict[str, Any]] = []
    for item in rows:
        row = dict(item)
        keys = suggestion_group_keys(row)
        row["review_group_keys"] = keys
        direction = suggestion_direction(row)
        row["review_direction"] = direction
        if row.get("status") in active:
            for key in keys:
                group_directions.setdefault(key, set()).add(direction)
                group_ids.setdefault(key, []).append(str(row.get("suggestion_id", "")))
        prepared.append(row)

    annotated: list[dict[str, Any]] = []
    for row in prepared:
        flags = []
        if is_stale_suggestion(row, reference, stale_days):
            flags.append("stale")
        conflict_ids: list[str] = []
        if row.get("status") in active:
            for key in row.get("review_group_keys", []):
                directions = group_directions.get(key, set())
                if "constructive" in directions and "risk_reduction" in directions:
                    append_unique(flags, "conflicting_advice")
                    for suggestion_id in group_ids.get(key, []):
                        if suggestion_id and suggestion_id != row.get("suggestion_id") and suggestion_id not in conflict_ids:
                            conflict_ids.append(suggestion_id)
        if row.get("is_duplicate"):
            flags.append("duplicate")
        row["review_flags"] = flags
        row["is_stale"] = "stale" in flags
        row["conflicts_with"] = conflict_ids
        row["review_bucket"] = review_bucket(row)
        row["rank_score"] = int(row.get("rank_score", 0)) + review_flag_score(flags)
        annotated.append(row)
    return annotated


def build_suggestion_review_groups(
    rows: list[dict[str, Any]],
    positions: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    position_map = {normalize_symbol(str(item.get("symbol", ""))): item for item in positions or []}
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        keys = row.get("review_group_keys") or suggestion_group_keys(row)
        for key in keys:
            group_type, label = split_group_key(key)
            position = position_map.get(normalize_symbol(label)) if group_type == "symbol" else None
            group = groups.setdefault(
                key,
                {
                    "group_key": key,
                    "label": label,
                    "group_type": group_type,
                    "holding_status": "held" if position else "watch",
                    "position_weight": (position or {}).get("weight", ""),
                    "position_market_value": (position or {}).get("market_value", ""),
                    "position_risk_flags": list((position or {}).get("risk_flags", [])),
                    "suggestion_count": 0,
                    "pending_count": 0,
                    "stale_count": 0,
                    "conflict_count": 0,
                    "high_priority_count": 0,
                    "review_flags": [],
                    "top_recommendations": [],
                    "attention_score": 0,
                },
            )
            group["suggestion_count"] += 1
            if row.get("status") == "pending_review":
                group["pending_count"] += 1
            if row.get("is_stale"):
                group["stale_count"] += 1
            if row.get("conflicts_with"):
                group["conflict_count"] += 1
            if row.get("priority") == "high":
                group["high_priority_count"] += 1
            for flag in row.get("review_flags", []):
                append_unique(group["review_flags"], str(flag))
            if row.get("recommendation") and len(group["top_recommendations"]) < 3:
                group["top_recommendations"].append(str(row.get("recommendation")))
            group["attention_score"] += int(row.get("rank_score", 0))
    result = list(groups.values())
    result.sort(key=lambda item: (-int(item.get("attention_score", 0)), str(item.get("label", ""))))
    return result


def split_group_key(key: str) -> tuple[str, str]:
    if ":" not in key:
        return "account", key
    group_type, label = key.split(":", 1)
    return group_type, label


def suggestion_group_keys(suggestion: dict[str, Any]) -> list[str]:
    keys = []
    for symbol in suggestion.get("affected_symbols", []):
        normalized = normalize_symbol(str(symbol))
        if normalized:
            append_unique(keys, f"symbol:{normalized}")
    for theme in suggestion.get("affected_themes", []):
        text = str(theme).strip()
        if text:
            append_unique(keys, f"theme:{text}")
    if not keys:
        keys.append("account:portfolio")
    return keys


def suggestion_direction(suggestion: dict[str, Any]) -> str:
    kind = str(suggestion.get("suggestion_type", ""))
    if kind in {"buy", "add", "hold", "watch", "covered_call", "cash_secured_put"}:
        return "constructive"
    if kind in {"sell", "trim"}:
        return "risk_reduction"
    if kind in {"protective_put", "hedge"}:
        return "risk_management"
    return "research"


def is_stale_suggestion(suggestion: dict[str, Any], reference: datetime, stale_days: int) -> bool:
    if suggestion.get("status") not in {"pending_review", "deferred"}:
        return False
    created = parse_time(str(suggestion.get("created_at", "")))
    if not created:
        return False
    return (reference - created).days > stale_days


def parse_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def review_bucket(suggestion: dict[str, Any]) -> str:
    flags = set(suggestion.get("review_flags", []))
    if "conflicting_advice" in flags:
        return "resolve_conflict"
    if "stale" in flags:
        return "refresh_needed"
    if suggestion.get("status") == "pending_review":
        return "pending_review"
    return str(suggestion.get("status") or "archived")


def review_flag_score(flags: list[str]) -> int:
    score = 0
    if "conflicting_advice" in flags:
        score += 40
    if "stale" in flags:
        score += 20
    if "duplicate" in flags:
        score -= 10
    return score




def update_investment_suggestion_status(
    suggestion_id: str,
    status: str,
    note: str = "",
    converted_trade_journal_id: str = "",
    root: str | Path = "runs/investment_suggestions",
) -> dict[str, Any]:
    if status not in VALID_SUGGESTION_STATUS:
        raise ValueError(f"invalid suggestion status: {status}")
    suggestion = load_investment_suggestion(suggestion_id, root)
    if not suggestion:
        raise KeyError(f"suggestion not found: {suggestion_id}")
    suggestion["status"] = status
    suggestion["decision_note"] = note
    if converted_trade_journal_id:
        suggestion["converted_trade_journal_id"] = converted_trade_journal_id
    suggestion["updated_at"] = now_utc()
    write_investment_suggestion(suggestion, root)
    return suggestion


def append_unique(values: list[str], value: str) -> None:
    if value and value not in values:
        values.append(value)
