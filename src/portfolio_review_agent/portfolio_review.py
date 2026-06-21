from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.models import (
    AccountMode,
    AssetClass,
    InformationImpact,
    PositionChange,
    PortfolioReview,
    PortfolioRiskCheck,
    PortfolioSnapshot,
    PositionReview,
    RiskPolicy,
    RiskStatus,
    SuggestedAction,
    SuggestedActionType,
    ThesisRecord,
    new_id,
    normalize_symbol,
    now_utc,
    to_jsonable,
)
from portfolio_review_agent.themes import tag_symbol
from portfolio_review_agent.themes import parse_option_symbol
from portfolio_review_agent.thesis import thesis_for_symbol


def build_portfolio_review(
    snapshot: PortfolioSnapshot,
    review_type: str = "daily",
    thesis_registry: dict[str, ThesisRecord] | None = None,
    information_analyses: list[dict[str, Any]] | None = None,
    previous_review: PortfolioReview | dict[str, Any] | None = None,
    change_reasons: list[dict[str, Any]] | None = None,
    risk_policy: RiskPolicy | None = None,
) -> PortfolioReview:
    thesis_registry = thesis_registry or {}
    information_analyses = information_analyses or []
    risk_policy = risk_policy or RiskPolicy()
    account = snapshot.account
    position_reviews = [
        review_position(position, account.total_assets, thesis_registry, risk_policy)
        for position in snapshot.positions
    ]
    risk_checks = build_risk_checks(snapshot, position_reviews, thesis_registry, risk_policy)
    information_impacts = match_information_impacts(position_reviews, information_analyses)
    position_changes = build_position_changes(previous_review, position_reviews, change_reasons or [])
    current_account_summary = account_summary(snapshot)
    current_exposure_summary = exposure_summary(position_reviews, account)
    actions = suggest_actions(position_reviews, risk_checks, information_impacts)
    no_action = [
        item.symbol
        for item in position_reviews
        if item.symbol not in {action.symbol for action in actions if action.symbol}
    ]
    return PortfolioReview(
        review_id=new_id("prv"),
        created_at=now_utc(),
        review_type=review_type,
        account_mode=account.account_mode,
        account_snapshot_id=account.snapshot_id,
        positions=position_reviews,
        risk_checks=risk_checks,
        suggested_actions=actions,
        no_action_symbols=no_action,
        position_changes=position_changes,
        information_impacts=information_impacts,
        account_summary=current_account_summary,
        exposure_summary=current_exposure_summary,
        thesis_summary=thesis_summary(position_reviews),
        change_summary=position_change_summary(previous_review, position_changes),
        review_diff=build_review_diff(
            previous_review,
            current_account_summary,
            current_exposure_summary,
            position_reviews,
            position_changes,
            risk_policy,
        ),
        status="no_data" if snapshot.status != "ok" else "completed",
        live_trading="forbidden",
    )


def build_position_changes(
    previous_review: PortfolioReview | dict[str, Any] | None,
    current_positions: list[PositionReview],
    change_reasons: list[dict[str, Any]],
) -> list[PositionChange]:
    if not previous_review:
        return []
    previous_positions = {
        str(position_field(position, "symbol")): position
        for position in position_field(previous_review, "positions", []) or []
    }
    current_by_symbol = {position.symbol: position for position in current_positions}
    reason_by_symbol = latest_reason_by_symbol(change_reasons)
    changes: list[PositionChange] = []
    for symbol in sorted(set(previous_positions) | set(current_by_symbol)):
        previous = previous_positions.get(symbol)
        current = current_by_symbol.get(symbol)
        if previous is None and current is not None:
            change_type = "added"
        elif previous is not None and current is None:
            change_type = "removed"
        else:
            quantity_delta = round(float(position_field(current, "quantity", 0.0)) - float(position_field(previous, "quantity", 0.0)), 6)
            weight_delta = round(float(position_field(current, "weight", 0.0)) - float(position_field(previous, "weight", 0.0)), 6)
            if abs(quantity_delta) > 0.000001:
                change_type = "increased" if quantity_delta > 0 else "decreased"
            elif abs(weight_delta) >= 0.01:
                change_type = "weight_changed"
            else:
                continue
        changes.append(build_position_change(symbol, change_type, previous, current, reason_by_symbol.get(symbol)))
    return changes


def build_position_change(symbol: str, change_type: str, previous, current, reason: dict[str, Any] | None) -> PositionChange:
    quantity_before = float(position_field(previous, "quantity", 0.0))
    quantity_after = float(position_field(current, "quantity", 0.0))
    value_before = float(position_field(previous, "market_value", 0.0))
    value_after = float(position_field(current, "market_value", 0.0))
    weight_before = float(position_field(previous, "weight", 0.0))
    weight_after = float(position_field(current, "weight", 0.0))
    reason = reason or {}
    user_reason = str(reason.get("reason", ""))
    reason_refs = [str(item) for item in reason.get("source_refs", [])]
    return PositionChange(
        symbol=symbol,
        change_type=change_type,
        asset_class_before=str(position_field(previous, "asset_class", "")),
        asset_class_after=str(position_field(current, "asset_class", "")),
        quantity_before=quantity_before,
        quantity_after=quantity_after,
        market_value_before=value_before,
        market_value_after=value_after,
        weight_before=round(weight_before, 6),
        weight_after=round(weight_after, 6),
        quantity_delta=round(quantity_after - quantity_before, 6),
        market_value_delta=round(value_after - value_before, 6),
        weight_delta=round(weight_after - weight_before, 6),
        system_reason=system_change_reason(change_type, symbol, quantity_before, quantity_after, weight_before, weight_after),
        user_reason=user_reason,
        reason_refs=reason_refs,
        needs_reason=change_type in {"added", "removed", "increased", "decreased"} and not user_reason,
    )


def position_field(position, field_name: str, default=None):
    if position is None:
        return default
    if isinstance(position, dict):
        return position.get(field_name, default)
    return getattr(position, field_name, default)


def latest_reason_by_symbol(change_reasons: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_symbol: dict[str, dict[str, Any]] = {}
    for reason in sorted(change_reasons, key=lambda item: str(item.get("created_at", ""))):
        symbol = normalize_symbol(str(reason.get("symbol", "")))
        by_symbol[symbol] = reason
    return by_symbol


def system_change_reason(
    change_type: str,
    symbol: str,
    quantity_before: float,
    quantity_after: float,
    weight_before: float,
    weight_after: float,
) -> str:
    if change_type == "added":
        return f"{symbol} is new since the previous review."
    if change_type == "removed":
        return f"{symbol} was present in the previous review and is absent now."
    if change_type == "increased":
        return f"{symbol} quantity increased from {quantity_before:g} to {quantity_after:g}."
    if change_type == "decreased":
        return f"{symbol} quantity decreased from {quantity_before:g} to {quantity_after:g}."
    if change_type == "weight_changed":
        return f"{symbol} weight changed from {weight_before:.2%} to {weight_after:.2%} without a quantity change."
    return f"{symbol} changed since the previous review."


def position_change_summary(
    previous_review: PortfolioReview | dict[str, Any] | None,
    changes: list[PositionChange],
) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for change in changes:
        counts[change.change_type] = counts.get(change.change_type, 0) + 1
    return {
        "has_previous_review": previous_review is not None,
        "total_changes": len(changes),
        "changes_by_type": dict(sorted(counts.items())),
        "needs_reason": len([change for change in changes if change.needs_reason]),
    }


def build_review_diff(
    previous_review: PortfolioReview | dict[str, Any] | None,
    current_account: dict[str, Any],
    current_exposure: dict[str, Any],
    current_positions: list[PositionReview],
    position_changes: list[PositionChange],
    risk_policy: RiskPolicy,
) -> dict[str, Any]:
    previous_account = position_field(previous_review, "account_summary", {}) or {}
    previous_exposure = position_field(previous_review, "exposure_summary", {}) or {}
    previous_positions = position_field(previous_review, "positions", []) or []
    changes_by_type: dict[str, list[str]] = {}
    for change in position_changes:
        changes_by_type.setdefault(change.change_type, []).append(change.symbol)
    return {
        "has_previous_review": previous_review is not None,
        "account": {
            "total_assets": metric_delta(previous_account.get("total_assets"), current_account.get("total_assets")),
            "cash": metric_delta(previous_account.get("cash"), current_account.get("cash")),
            "cash_weight": metric_delta(previous_exposure.get("cash_weight"), current_exposure.get("cash_weight")),
            "market_value": metric_delta(previous_account.get("market_value"), current_account.get("market_value")),
            "buying_power": metric_delta(previous_account.get("buying_power"), current_account.get("buying_power")),
        },
        "positions": {
            "total_changes": len(position_changes),
            "changes_by_type": {key: sorted(value) for key, value in sorted(changes_by_type.items())},
            "needs_reason": sorted(change.symbol for change in position_changes if change.needs_reason),
        },
        "options": build_option_diff(previous_positions, current_positions, risk_policy),
    }


def metric_delta(before, after) -> dict[str, Any]:
    before_value = numeric_or_none(before)
    after_value = numeric_or_none(after)
    delta = None if before_value is None or after_value is None else round(after_value - before_value, 6)
    delta_pct = None
    if before_value not in {None, 0} and delta is not None:
        delta_pct = round(delta / before_value, 6)
    return {"before": before_value, "after": after_value, "delta": delta, "delta_pct": delta_pct}


def numeric_or_none(value) -> float | None:
    if value in {None, ""}:
        return None
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def build_option_diff(
    previous_positions: list[Any],
    current_positions: list[PositionReview],
    risk_policy: RiskPolicy,
) -> dict[str, Any]:
    previous_options = [position for position in previous_positions if str(position_field(position, "asset_class", "")) == AssetClass.OPTION.value]
    current_options = [position for position in current_positions if position.asset_class == AssetClass.OPTION]
    previous_symbols = {str(position_field(position, "symbol", "")) for position in previous_options}
    current_symbols = {position.symbol for position in current_options}
    current_expiring = [
        position.symbol
        for position in current_options
        if numeric_or_none((position.option or {}).get("dte")) is not None
        and float((position.option or {}).get("dte")) <= risk_policy.option_expiration_days_warn
    ]
    return {
        "contracts_before": len(previous_options),
        "contracts_after": len(current_options),
        "contract_delta": len(current_options) - len(previous_options),
        "added_symbols": sorted(current_symbols - previous_symbols),
        "removed_symbols": sorted(previous_symbols - current_symbols),
        "underlyings_before": sorted({option_underlying(position) for position in previous_options if option_underlying(position)}),
        "underlyings_after": sorted({option_underlying(position) for position in current_options if option_underlying(position)}),
        "expiring_soon": sorted(current_expiring),
        "expiration_threshold_days": risk_policy.option_expiration_days_warn,
    }


def option_underlying(position) -> str:
    option = position_field(position, "option", {}) or {}
    if isinstance(option, dict) and option.get("underlying"):
        return normalize_symbol(str(option["underlying"]))
    symbol = str(position_field(position, "symbol", ""))
    return normalize_symbol(str(parse_option_symbol(symbol).get("underlying", ""))) if symbol else ""


def review_position(
    position,
    total_assets: float,
    thesis_registry: dict[str, ThesisRecord],
    risk_policy: RiskPolicy,
) -> PositionReview:
    symbol = normalize_symbol(position.symbol)
    thesis = thesis_for_symbol(thesis_registry, symbol)
    weight = round(position.market_value / total_assets, 6) if total_assets > 0 else 0.0
    flags = []
    if weight > risk_policy.max_single_position_weight_warn:
        flags.append("single_position_above_soft_limit")
    if thesis is None and risk_policy.missing_thesis_warn:
        flags.append("missing_thesis")
    elif thesis and thesis_is_stale(thesis, risk_policy):
        flags.append("stale_thesis")
    if position.asset_class == AssetClass.OPTION:
        flags.append("option_position_review_required")
    option = option_review_fields(position)
    if option.get("dte") is not None and option["dte"] <= risk_policy.option_expiration_days_warn:
        flags.append("option_expiration_soon")
    return PositionReview(
        symbol=symbol,
        asset_class=position.asset_class,
        quantity=position.quantity,
        average_price=position.average_price,
        market_price=position.market_price,
        market_value=position.market_value,
        unrealized_pnl=position.unrealized_pnl,
        weight=weight,
        theme_tags=tag_symbol(symbol),
        thesis_id=thesis.thesis_id if thesis else "",
        thesis_status=thesis.status if thesis else "missing",
        risk_flags=flags,
        option=option,
    )


def build_risk_checks(
    snapshot: PortfolioSnapshot,
    positions: list[PositionReview],
    thesis_registry: dict[str, ThesisRecord],
    risk_policy: RiskPolicy,
) -> list[PortfolioRiskCheck]:
    checks: list[PortfolioRiskCheck] = []
    account = snapshot.account
    if snapshot.status != "ok":
        checks.append(
            PortfolioRiskCheck(
                name="account_snapshot_status",
                status=RiskStatus.FAIL,
                severity="high",
                reason="Account snapshot is not available or degraded.",
                details={"status": snapshot.status, "error": snapshot.error},
            )
        )
        return checks
    checks.append(
        PortfolioRiskCheck(
            name="real_account_readonly",
            status=RiskStatus.PASS,
            severity="info",
            reason="Portfolio review is read-only and live trading is forbidden.",
            details={"account_mode": account.account_mode},
        )
    )
    if not positions:
        checks.append(
            PortfolioRiskCheck(
                name="positions_present",
                status=RiskStatus.INFO,
                severity="info",
                reason="No positions are present in the latest snapshot.",
            )
        )
    cash_weight = account.cash / account.total_assets if account.total_assets > 0 else 0.0
    if account.total_assets > 0 and cash_weight < risk_policy.min_cash_weight_warn:
        checks.append(
            PortfolioRiskCheck(
                name="low_cash_weight",
                status=RiskStatus.WARN,
                severity="medium",
                reason="Cash weight is below the configured review threshold.",
                details={"cash_weight": round(cash_weight, 6), "threshold": risk_policy.min_cash_weight_warn},
            )
        )
    option_premium_exposure = sum(abs(position.market_value) for position in positions if position.asset_class == AssetClass.OPTION)
    option_exposure_weight = option_premium_exposure / account.total_assets if account.total_assets > 0 else 0.0
    if option_exposure_weight > risk_policy.max_option_premium_exposure_warn:
        checks.append(
            PortfolioRiskCheck(
                name="option_premium_exposure",
                status=RiskStatus.WARN,
                severity="medium",
                reason="Total option premium exposure is above the configured review threshold.",
                details={
                    "premium_exposure": round(option_premium_exposure, 6),
                    "weight": round(option_exposure_weight, 6),
                    "threshold": risk_policy.max_option_premium_exposure_warn,
                },
            )
        )
    for position in positions:
        if position.weight > risk_policy.max_single_position_weight_warn:
            checks.append(
                PortfolioRiskCheck(
                    name="single_position_concentration",
                    status=RiskStatus.WARN,
                    severity="medium",
                    reason="Position weight is above the configured concentration threshold.",
                    affected_symbol=position.symbol,
                    details={"weight": position.weight, "threshold": risk_policy.max_single_position_weight_warn},
                )
            )
        if "missing_thesis" in position.risk_flags:
            checks.append(
                PortfolioRiskCheck(
                    name="missing_thesis",
                    status=RiskStatus.WARN,
                    severity="medium",
                    reason="Position has no thesis record.",
                    affected_symbol=position.symbol,
                )
            )
        if "stale_thesis" in position.risk_flags:
            checks.append(
                PortfolioRiskCheck(
                    name="stale_thesis",
                    status=RiskStatus.WARN,
                    severity="medium",
                    reason="Position thesis has not been reviewed recently.",
                    affected_symbol=position.symbol,
                )
            )
        if "option_expiration_soon" in position.risk_flags:
            checks.append(
                PortfolioRiskCheck(
                    name="option_expiration_soon",
                    status=RiskStatus.WARN,
                    severity="high",
                    reason="Option position expires within the configured warning window.",
                    affected_symbol=position.symbol,
                    details=position.option,
                )
            )
        if "option_position_review_required" in position.risk_flags:
            checks.append(
                PortfolioRiskCheck(
                    name="option_position_review_required",
                    status=RiskStatus.INFO,
                    severity="medium",
                    reason="Option position should be reviewed for expiry, premium exposure, and thesis fit.",
                    affected_symbol=position.symbol,
                    details=position.option,
                )
            )
    for theme, weight in theme_exposures(positions).items():
        if weight > risk_policy.max_theme_weight_warn:
            checks.append(
                PortfolioRiskCheck(
                    name="theme_concentration",
                    status=RiskStatus.WARN,
                    severity="medium",
                    reason="Theme exposure is above the configured threshold.",
                    affected_theme=theme,
                    details={"weight": weight, "threshold": risk_policy.max_theme_weight_warn},
                )
            )
    return checks


def match_information_impacts(
    positions: list[PositionReview],
    analyses: list[dict[str, Any]],
) -> list[InformationImpact]:
    held = {position.symbol: position for position in positions}
    impacts = []
    for analysis in analyses:
        scope = analysis.get("instrument_scope") or (analysis.get("trade_thesis") or {}).get("market_context", {}).get("instrument_scope") or {}
        primary = normalize_symbol(str(scope.get("primary_symbol") or (analysis.get("request") or {}).get("symbol") or ""))
        related = [normalize_symbol(symbol) for symbol in scope.get("related_symbols", [])]
        affected = []
        match_type = ""
        if primary in held:
            affected.append(primary)
            match_type = "direct_position"
        else:
            overlap = [symbol for symbol in related if symbol in held]
            if overlap:
                affected.extend(overlap)
                match_type = "related_symbol"
        if not affected:
            position_theme_pairs = [(position.symbol, set(position.theme_tags)) for position in positions]
            scope_themes = set(scope.get("sector_tags") or [])
            affected = [symbol for symbol, themes in position_theme_pairs if themes & scope_themes]
            if affected:
                match_type = "theme_overlap"
        if affected:
            direction = infer_information_direction(analysis)
            confidence = infer_information_confidence(analysis)
            summary = str((analysis.get("research_brief") or {}).get("summary", "") or analysis.get("summary", ""))
            impacts.append(
                InformationImpact(
                    analysis_id=str(analysis.get("analysis_id", "")),
                    match_type=match_type,
                    affected_symbols=sorted(set(affected)),
                    primary_symbol=primary,
                    scope_type=str(scope.get("scope_type", "")),
                    summary=summary,
                    impact_direction=direction,
                    confidence=confidence,
                    suggested_follow_up=impact_follow_up(direction),
                    suggested_thesis_update={
                        "direction": direction,
                        "summary": summary,
                        "source_ref": str(analysis.get("analysis_id", "")),
                        "affected_symbols": sorted(set(affected)),
                    },
                )
            )
    return impacts


def suggest_actions(
    positions: list[PositionReview],
    risk_checks: list[PortfolioRiskCheck],
    information_impacts: list[InformationImpact],
) -> list[SuggestedAction]:
    actions = []
    by_symbol: dict[str, list[str]] = {}
    for check in risk_checks:
        if check.affected_symbol:
            by_symbol.setdefault(check.affected_symbol, []).append(check.name)
    for position in positions:
        reasons = by_symbol.get(position.symbol, [])
        symbol_impacts = [impact for impact in information_impacts if position.symbol in impact.affected_symbols]
        impacted = [impact.analysis_id for impact in symbol_impacts]
        weakening = [impact for impact in symbol_impacts if impact.impact_direction in {"weakens_thesis", "contradicts_thesis"}]
        supporting = [impact for impact in symbol_impacts if impact.impact_direction == "supports_thesis"]
        if "missing_thesis" in reasons:
            actions.append(
                SuggestedAction(
                    action_id=new_id("act"),
                    symbol=position.symbol,
                    action_type=SuggestedActionType.UPDATE_THESIS,
                    priority="medium",
                    reason="Create or approve a thesis record for this holding.",
                    risk_checks=reasons,
                    evidence_refs=impacted,
                    details={"thesis_update_suggestions": [impact.suggested_thesis_update for impact in symbol_impacts]},
                )
            )
        elif weakening:
            actions.append(
                SuggestedAction(
                    action_id=new_id("act"),
                    symbol=position.symbol,
                    action_type=SuggestedActionType.UPDATE_THESIS,
                    priority="high" if position.weight > 0.10 else "medium",
                    reason="New information weakens or contradicts the current thesis; review the thesis and sizing.",
                    evidence_refs=impacted,
                    risk_checks=reasons,
                    details={"thesis_update_suggestions": [impact.suggested_thesis_update for impact in weakening]},
                )
            )
        elif "single_position_concentration" in reasons or "theme_concentration" in reasons:
            actions.append(
                SuggestedAction(
                    action_id=new_id("act"),
                    symbol=position.symbol,
                    action_type=SuggestedActionType.REVIEW,
                    priority="medium",
                    reason="Review position size against portfolio concentration risk.",
                    risk_checks=reasons,
                    evidence_refs=impacted,
                    details={"thesis_update_suggestions": [impact.suggested_thesis_update for impact in symbol_impacts]},
                )
            )
        elif "option_expiration_soon" in reasons or "option_position_review_required" in reasons:
            actions.append(
                SuggestedAction(
                    action_id=new_id("act"),
                    symbol=position.symbol,
                    action_type=SuggestedActionType.REVIEW,
                    priority="high" if "option_expiration_soon" in reasons else "medium",
                    reason="Review option position expiry and portfolio role.",
                    risk_checks=reasons,
                    evidence_refs=impacted,
                    details={"thesis_update_suggestions": [impact.suggested_thesis_update for impact in symbol_impacts]},
                )
            )
        elif supporting:
            actions.append(
                SuggestedAction(
                    action_id=new_id("act"),
                    symbol=position.symbol,
                    action_type=SuggestedActionType.UPDATE_THESIS,
                    priority="low",
                    reason="New information supports the current thesis; add it to the thesis evidence trail.",
                    evidence_refs=impacted,
                    details={"thesis_update_suggestions": [impact.suggested_thesis_update for impact in supporting]},
                )
            )
        elif impacted:
            actions.append(
                SuggestedAction(
                    action_id=new_id("act"),
                    symbol=position.symbol,
                    action_type=SuggestedActionType.REVIEW,
                    priority="low",
                    reason="New information touches this holding or related theme.",
                    evidence_refs=impacted,
                    details={"thesis_update_suggestions": [impact.suggested_thesis_update for impact in symbol_impacts]},
                )
            )
    return actions


def infer_information_direction(analysis: dict[str, Any]) -> str:
    explicit = first_text(
        analysis,
        [
            "impact_direction",
            "thesis_impact",
            "stance",
            "sentiment",
            "recommendation",
            "decision",
            "verdict",
        ],
    ).lower()
    if explicit:
        if any(token in explicit for token in ["contradict", "invalid", "exit", "sell"]):
            return "contradicts_thesis"
        if any(token in explicit for token in ["weaken", "bear", "negative", "reduce", "risk"]):
            return "weakens_thesis"
        if any(token in explicit for token in ["support", "bull", "positive", "add", "buy", "hold"]):
            return "supports_thesis"
    text = " ".join(
        [
            explicit,
            str((analysis.get("research_brief") or {}).get("summary", "")),
            str((analysis.get("trade_thesis") or {}).get("decision_summary", "")),
            str(analysis.get("summary", "")),
            str(analysis.get("conclusion", "")),
        ]
    ).lower()
    negative_hits = sum(1 for token in NEGATIVE_DIRECTION_KEYWORDS if token in text)
    positive_hits = sum(1 for token in POSITIVE_DIRECTION_KEYWORDS if token in text)
    if negative_hits >= 2 and negative_hits > positive_hits:
        return "weakens_thesis"
    if negative_hits >= 1 and any(token in text for token in ["invalidate", "contradict", "breaks"]):
        return "contradicts_thesis"
    if positive_hits >= 1 and positive_hits > negative_hits:
        return "supports_thesis"
    return "neutral"


def infer_information_confidence(analysis: dict[str, Any]) -> str:
    explicit = first_text(analysis, ["confidence", "confidence_level", "conviction"]).lower()
    if explicit in {"high", "medium", "low"}:
        return explicit
    score = analysis.get("confidence_score") or analysis.get("score")
    try:
        value = float(score)
    except (TypeError, ValueError):
        return "unknown"
    if value >= 0.75:
        return "high"
    if value >= 0.45:
        return "medium"
    return "low"


def first_text(payload: dict[str, Any], keys: list[str]) -> str:
    for key in keys:
        value = payload.get(key)
        if value is not None:
            return str(value)
    for value in payload.values():
        if isinstance(value, dict):
            nested = first_text(value, keys)
            if nested:
                return nested
    return ""


def impact_follow_up(direction: str) -> str:
    if direction == "contradicts_thesis":
        return "Review whether the thesis invalidation criteria were triggered."
    if direction == "weakens_thesis":
        return "Review bear case, sizing, and risk controls for affected holdings."
    if direction == "supports_thesis":
        return "Add this evidence to the thesis base case or source references."
    return "Review affected thesis and position sizing."


POSITIVE_DIRECTION_KEYWORDS = {
    "accelerating",
    "beat",
    "bullish",
    "demand remains strong",
    "expanding",
    "growth",
    "improves",
    "positive",
    "resilient",
    "strong",
    "support",
    "upside",
}

NEGATIVE_DIRECTION_KEYWORDS = {
    "bearish",
    "breaks",
    "contradict",
    "decline",
    "deteriorat",
    "downside",
    "export restriction",
    "invalidate",
    "margin pressure",
    "miss",
    "negative",
    "risk",
    "slowing",
    "weak",
}


def write_review_artifacts(review: PortfolioReview, out_root: str | Path = "runs/portfolio_reviews") -> dict[str, str]:
    out_dir = Path(out_root) / review.review_id
    out_dir.mkdir(parents=True, exist_ok=True)
    review_path = out_dir / "review.json"
    report_path = out_dir / "report.md"
    review_path.write_text(json.dumps(to_jsonable(review), indent=2, sort_keys=True), encoding="utf-8")
    report_path.write_text(render_review_markdown(review), encoding="utf-8")
    return {"directory": str(out_dir), "review": str(review_path), "report": str(report_path)}


def summarize_reviews(out_root: str | Path = "runs/portfolio_reviews", limit: int = 10) -> dict[str, Any]:
    root = Path(out_root)
    rows = []
    if not root.exists():
        return {
            "reviews": 0,
            "latest": None,
            "recent": [],
            "out_root": str(root),
            "note": "No portfolio reviews have been written yet.",
        }
    for path in root.glob("*/review.json"):
        try:
            review = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        rows.append(
            {
                "review_id": review.get("review_id"),
                "created_at": review.get("created_at"),
                "review_type": review.get("review_type"),
                "account_mode": review.get("account_mode"),
                "account_snapshot_id": review.get("account_snapshot_id"),
                "positions": len(review.get("positions") or []),
                "risk_warnings": len([item for item in review.get("risk_checks", []) if item.get("status") == "WARN"]),
                "risk_failures": len([item for item in review.get("risk_checks", []) if item.get("status") == "FAIL"]),
                "suggested_actions": len(review.get("suggested_actions") or []),
                "no_action_count": len(review.get("no_action_symbols") or []),
                "information_impacts": len(review.get("information_impacts") or []),
                "status": review.get("status"),
                "live_trading": review.get("live_trading"),
                "path": str(path),
                "report": str(path.with_name("report.md")),
            }
        )
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return {
        "reviews": len(rows),
        "latest": rows[0] if rows else None,
        "recent": rows[:limit],
        "out_root": str(root),
        "note": "Portfolio Review Agent is real-account read-only; actions are non-executable drafts.",
    }


def load_information_analyses(root: str | Path) -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for file_path in path.glob("*/analysis.json"):
        try:
            rows.append(json.loads(file_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows


def render_review_markdown(review: PortfolioReview) -> str:
    lines = [
        f"# Portfolio Review: {review.review_id}",
        "",
        "Live trading is forbidden. This report is real-account read-only review.",
        "",
        "## Account",
        f"- account_mode: `{review.account_mode}`",
        f"- account_snapshot_id: `{review.account_snapshot_id}`",
        f"- status: `{review.status}`",
        f"- total_assets: `{review.account_summary.get('total_assets')}`",
        f"- cash: `{review.account_summary.get('cash')}`",
        "",
        "## Review Diff",
    ]
    diff = review.review_diff or {}
    account_diff = diff.get("account") or {}
    lines.append(f"- has_previous_review: `{diff.get('has_previous_review')}`")
    for key in ["total_assets", "cash", "cash_weight", "market_value", "buying_power"]:
        metric = account_diff.get(key) or {}
        lines.append(
            f"- {key}: before=`{metric.get('before')}` after=`{metric.get('after')}` "
            f"delta=`{metric.get('delta')}` delta_pct=`{metric.get('delta_pct')}`"
        )
    position_diff = diff.get("positions") or {}
    option_diff = diff.get("options") or {}
    lines.extend(
        [
            f"- position_changes: `{position_diff.get('total_changes')}`",
            f"- needs_reason: `{', '.join(position_diff.get('needs_reason') or []) or 'none'}`",
            f"- option_contracts: `{option_diff.get('contracts_before')}` -> `{option_diff.get('contracts_after')}`",
            f"- option_expiring_soon: `{', '.join(option_diff.get('expiring_soon') or []) or 'none'}`",
            "",
        "## Risk Checks",
        ]
    )
    for check in review.risk_checks:
        lines.append(f"- {check.status}: {check.name} {check.affected_symbol or check.affected_theme} - {check.reason}")
    lines.extend(["", "## Positions"])
    if not review.positions:
        lines.append("- none")
    for position in review.positions:
        lines.append(
            f"- {position.symbol}: weight={position.weight} value={position.market_value} "
            f"thesis={position.thesis_status} flags={','.join(position.risk_flags)}"
        )
    lines.extend(["", "## Suggested Actions"])
    if not review.suggested_actions:
        lines.append("- no action")
    for action in review.suggested_actions:
        lines.append(f"- {action.priority}: {action.symbol} {action.action_type} - {action.reason}")
    lines.extend(["", "## No-Action List"])
    lines.append(", ".join(review.no_action_symbols) if review.no_action_symbols else "none")
    lines.extend(["", "## Information Impacts"])
    if not review.information_impacts:
        lines.append("- none")
    for impact in review.information_impacts:
        lines.append(f"- {impact.analysis_id}: {impact.match_type} -> {', '.join(impact.affected_symbols)}")
    lines.append("")
    return "\n".join(lines)


def account_summary(snapshot: PortfolioSnapshot) -> dict[str, Any]:
    account = snapshot.account
    return {
        "broker": account.broker,
        "account_mode": account.account_mode,
        "cash": account.cash,
        "buying_power": account.buying_power,
        "total_assets": account.total_assets,
        "market_value": account.market_value,
        "captured_at": account.captured_at,
        "positions": len(snapshot.positions),
    }


def exposure_summary(positions: list[PositionReview], account) -> dict[str, Any]:
    by_asset: dict[str, float] = {}
    for position in positions:
        by_asset[str(position.asset_class.value)] = by_asset.get(str(position.asset_class.value), 0.0) + position.weight
    return {
        "asset_class_weights": {key: round(value, 6) for key, value in sorted(by_asset.items())},
        "theme_weights": theme_exposures(positions),
        "option_premium_exposure": round(sum(abs(position.market_value) for position in positions if position.asset_class == AssetClass.OPTION), 6),
        "cash_weight": round(account.cash / account.total_assets, 6) if account.total_assets > 0 else None,
    }


def thesis_summary(positions: list[PositionReview]) -> dict[str, Any]:
    missing = [position.symbol for position in positions if position.thesis_status == "missing"]
    stale = [position.symbol for position in positions if "stale_thesis" in position.risk_flags]
    return {"missing_thesis": missing, "stale_thesis": stale, "covered_positions": len(positions) - len(missing)}


def theme_exposures(positions: list[PositionReview]) -> dict[str, float]:
    weights: dict[str, float] = {}
    for position in positions:
        for tag in position.theme_tags:
            weights[tag] = weights.get(tag, 0.0) + position.weight
    return {key: round(value, 6) for key, value in sorted(weights.items())}


def option_review_fields(position) -> dict[str, Any]:
    if position.asset_class != AssetClass.OPTION:
        return {}
    meta = parse_option_symbol(position.symbol)
    expiration = meta.get("expiration")
    dte = None
    if expiration:
        try:
            expiry = datetime.fromisoformat(expiration).replace(tzinfo=UTC)
            dte = (expiry - datetime.now(UTC)).days
        except ValueError:
            dte = None
    return {
        "underlying": meta.get("underlying"),
        "option_type": meta.get("option_type"),
        "strike": meta.get("strike"),
        "expiration": expiration,
        "dte": dte,
        "premium_exposure": abs(position.market_value),
        "position_side": position.position_side,
        "quantity": position.quantity,
    }


def thesis_is_stale(thesis: ThesisRecord, risk_policy: RiskPolicy) -> bool:
    if not thesis.last_reviewed_at:
        return True
    try:
        cleaned = thesis.last_reviewed_at.replace("Z", "+00:00")
        reviewed_at = datetime.fromisoformat(cleaned)
        age_days = (datetime.now(UTC) - reviewed_at.astimezone(UTC)).days
        return age_days > risk_policy.stale_thesis_days_warn
    except ValueError:
        return True
