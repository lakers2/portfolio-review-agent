from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import RiskPolicy, normalize_symbol
from portfolio_review_agent.risk_analytics import QQQ_PROXY_SYMBOLS, latest_review_path


def load_latest_review_payload(runs_root: str | Path = "runs") -> dict[str, Any]:
    path = latest_review_path(Path(runs_root) / "portfolio_reviews")
    if not path:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def attach_portfolio_impact_to_strategies(
    ideas: list[dict[str, Any]],
    review: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    return [with_portfolio_impact(idea, review or {}) for idea in ideas]


def with_portfolio_impact(idea: dict[str, Any], review: dict[str, Any]) -> dict[str, Any]:
    item = dict(idea)
    item["portfolio_impact"] = build_strategy_portfolio_impact(item, review)
    return item


def build_strategy_portfolio_impact(idea: dict[str, Any], review: dict[str, Any]) -> dict[str, Any]:
    symbol = normalize_symbol(str(idea.get("symbol", ""))) if idea.get("symbol") else ""
    positions = review.get("positions") or []
    position = find_position(symbol, positions)
    theme_tags = list((position or {}).get("theme_tags", []) or [])
    risk_checks = matching_risk_checks(symbol, theme_tags, review.get("risk_checks") or [])
    effect = projected_effect(str(idea.get("strategy_type", "")), bool(position))
    exposure_summary = review.get("exposure_summary") or {}
    theme_weights = exposure_summary.get("theme_weights") or {}
    notes = impact_notes(idea, position, risk_checks, theme_tags, theme_weights)
    simulation = simulate_strategy_risk(idea, review, position, theme_tags, theme_weights)
    return {
        "review_id": review.get("review_id", ""),
        "review_created_at": review.get("created_at", ""),
        "symbol": symbol,
        "position_found": bool(position),
        "position": {
            "symbol": (position or {}).get("symbol", ""),
            "asset_class": (position or {}).get("asset_class", ""),
            "quantity": (position or {}).get("quantity", 0.0),
            "market_value": (position or {}).get("market_value", 0.0),
            "weight": (position or {}).get("weight", 0.0),
            "risk_flags": (position or {}).get("risk_flags", []),
            "theme_tags": theme_tags,
        },
        "theme_weights": {theme: theme_weights.get(theme, 0.0) for theme in theme_tags},
        "qqq_proxy": symbol in QQQ_PROXY_SYMBOLS,
        "risk_checks": risk_checks,
        "projected_effect": effect,
        "sizing_context": sizing_context(position),
        "simulation": simulation,
        "notes": notes,
        "live_trading": "forbidden",
    }


def simulate_strategy_risk(
    idea: dict[str, Any],
    review: dict[str, Any],
    position: dict[str, Any],
    theme_tags: list[str],
    theme_weights: dict[str, Any],
    risk_policy: RiskPolicy | None = None,
) -> dict[str, Any]:
    risk_policy = risk_policy or RiskPolicy()
    current_weight = abs(float((position or {}).get("weight") or 0.0))
    target_weight = target_weight_for_strategy(idea, current_weight)
    delta = round(target_weight - current_weight, 6)
    simulated_theme_weights = {}
    for theme in theme_tags:
        simulated_theme_weights[theme] = round(float(theme_weights.get(theme, 0.0) or 0.0) + delta, 6)
    qqq_proxy_weight = current_qqq_proxy_weight(review)
    symbol = normalize_symbol(str(idea.get("symbol", ""))) if idea.get("symbol") else ""
    simulated_qqq_proxy_weight = round(qqq_proxy_weight + delta, 6) if symbol in QQQ_PROXY_SYMBOLS else qqq_proxy_weight
    breaches = []
    if target_weight > risk_policy.max_single_position_weight_warn:
        breaches.append(
            {
                "name": "single_position_concentration",
                "projected": target_weight,
                "threshold": risk_policy.max_single_position_weight_warn,
                "severity": "medium",
            }
        )
    for theme, weight in simulated_theme_weights.items():
        if weight > risk_policy.max_theme_weight_warn:
            breaches.append(
                {
                    "name": "theme_concentration",
                    "theme": theme,
                    "projected": weight,
                    "threshold": risk_policy.max_theme_weight_warn,
                    "severity": "medium",
                }
            )
    if simulated_qqq_proxy_weight >= 0.35:
        breaches.append(
            {
                "name": "qqq_proxy_exposure",
                "projected": simulated_qqq_proxy_weight,
                "threshold": 0.35,
                "severity": "medium",
            }
        )
    if str(idea.get("strategy_type", "")) in {"protective_put", "covered_call", "cash_secured_put"}:
        breaches.append(
            {
                "name": "options_review_required",
                "projected": None,
                "threshold": None,
                "severity": "medium",
            }
        )
    return {
        "current_weight": current_weight,
        "target_weight": target_weight,
        "delta_weight": delta,
        "target_source": "user" if idea.get("target_weight") is not None else "default_by_strategy_type",
        "simulated_theme_weights": simulated_theme_weights,
        "current_qqq_proxy_weight": qqq_proxy_weight,
        "simulated_qqq_proxy_weight": simulated_qqq_proxy_weight,
        "breaches": breaches,
        "passes": not breaches,
        "live_trading": "forbidden",
    }


def target_weight_for_strategy(idea: dict[str, Any], current_weight: float) -> float:
    if idea.get("target_weight") is not None:
        return max(0.0, round(float(idea.get("target_weight") or 0.0), 6))
    strategy_type = str(idea.get("strategy_type", ""))
    if strategy_type == "buy_stock":
        return round(current_weight + 0.05, 6)
    if strategy_type == "trim_stock":
        return round(max(0.0, current_weight - 0.05), 6)
    if strategy_type == "cash_secured_put":
        return round(current_weight + 0.05, 6)
    return round(current_weight, 6)


def current_qqq_proxy_weight(review: dict[str, Any]) -> float:
    return round(
        sum(float(item.get("weight") or 0.0) for item in review.get("positions", []) if item.get("symbol") in QQQ_PROXY_SYMBOLS),
        6,
    )


def find_position(symbol: str, positions: list[dict[str, Any]]) -> dict[str, Any]:
    if not symbol:
        return {}
    for position in positions:
        if position.get("symbol") == symbol:
            return position
        option = position.get("option") or {}
        if option.get("underlying") == symbol:
            return position
    return {}


def matching_risk_checks(symbol: str, theme_tags: list[str], risk_checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    matches = []
    for check in risk_checks:
        if check.get("affected_symbol") == symbol or check.get("affected_theme") in theme_tags:
            matches.append(
                {
                    "name": check.get("name", ""),
                    "status": check.get("status", ""),
                    "severity": check.get("severity", ""),
                    "reason": check.get("reason", ""),
                }
            )
    return matches


def projected_effect(strategy_type: str, has_position: bool) -> str:
    if strategy_type == "buy_stock":
        return "increase_existing_exposure" if has_position else "open_new_exposure"
    if strategy_type == "trim_stock":
        return "reduce_existing_exposure" if has_position else "no_current_position_to_trim"
    if strategy_type == "protective_put":
        return "define_downside_for_existing_exposure" if has_position else "requires_stock_or_etf_exposure"
    if strategy_type == "covered_call":
        return "generate_income_and_cap_upside" if has_position else "requires_existing_shares"
    if strategy_type == "cash_secured_put":
        return "create_potential_future_exposure"
    if strategy_type == "hedge":
        return "reduce_portfolio_or_theme_risk"
    if strategy_type == "hold":
        return "maintain_exposure"
    if strategy_type == "watch_only":
        return "no_portfolio_change"
    return "review_required"


def sizing_context(position: dict[str, Any]) -> str:
    if not position:
        return "no_current_position"
    weight = abs(float(position.get("weight") or 0.0))
    if weight >= 0.20:
        return "concentrated_position"
    if weight >= 0.10:
        return "meaningful_position"
    return "small_position"


def impact_notes(
    idea: dict[str, Any],
    position: dict[str, Any],
    risk_checks: list[dict[str, Any]],
    theme_tags: list[str],
    theme_weights: dict[str, Any],
) -> list[str]:
    notes = []
    strategy_type = str(idea.get("strategy_type", ""))
    if not position and strategy_type in {"trim_stock", "protective_put", "covered_call"}:
        notes.append("Strategy references exposure that is not currently visible in the latest review.")
    if position and abs(float(position.get("weight") or 0.0)) >= 0.20:
        notes.append("Current position is already concentrated before this strategy is considered.")
    if risk_checks:
        notes.append("Latest review has matching risk checks for this symbol or theme.")
    if any(float(theme_weights.get(theme, 0.0) or 0.0) >= 0.30 for theme in theme_tags):
        notes.append("Related theme exposure is already elevated in the latest review.")
    if strategy_type in {"protective_put", "covered_call", "cash_secured_put"}:
        notes.append("Options strategy requires premium, expiry, IV, and max-loss review before any action.")
    return notes
