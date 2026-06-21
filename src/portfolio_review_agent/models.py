from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4


class AccountMode(StrEnum):
    REAL_READONLY_MOOMOO = "real_readonly_moomoo"
    MANUAL_SNAPSHOT = "manual_snapshot"
    PAPER_MOOMOO = "paper_moomoo"


class AssetClass(StrEnum):
    EQUITY = "EQUITY"
    ETF = "ETF"
    OPTION = "OPTION"
    CASH = "CASH"
    UNKNOWN = "UNKNOWN"


class RiskStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    INFO = "INFO"


class SuggestedActionType(StrEnum):
    HOLD = "hold"
    NO_ACTION = "no_action"
    REVIEW = "review"
    REDUCE = "reduce"
    ADD = "add"
    HEDGE = "hedge"
    WATCHLIST = "watchlist"
    UPDATE_THESIS = "update_thesis"
    ACTION_DRAFT = "action_draft"


@dataclass(frozen=True)
class RiskPolicy:
    max_single_position_weight_warn: float = 0.20
    max_theme_weight_warn: float = 0.45
    max_option_premium_exposure_warn: float = 0.03
    min_cash_weight_warn: float = 0.05
    stale_thesis_days_warn: int = 30
    option_expiration_days_warn: int = 14
    missing_thesis_warn: bool = True


@dataclass(frozen=True)
class AccountSnapshot:
    snapshot_id: str
    broker: str
    account_id: str
    account_mode: AccountMode
    currency: str
    cash: float
    buying_power: float
    total_assets: float
    market_value: float
    captured_at: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Position:
    symbol: str
    asset_class: AssetClass
    quantity: float
    average_price: float
    market_price: float
    market_value: float
    unrealized_pnl: float = 0.0
    position_side: str = "LONG"
    captured_at: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PortfolioSnapshot:
    account: AccountSnapshot
    positions: list[Position]
    open_orders: list[dict[str, Any]] = field(default_factory=list)
    recent_fills: list[dict[str, Any]] = field(default_factory=list)
    status: str = "ok"
    error: str = ""


@dataclass(frozen=True)
class ThesisRecord:
    thesis_id: str
    symbol: str
    role: str = "unspecified"
    status: str = "active"
    time_horizon: str = ""
    why_hold: str = ""
    business_story: str = ""
    base_case: list[str] = field(default_factory=list)
    bear_case: list[str] = field(default_factory=list)
    invalidation: list[str] = field(default_factory=list)
    review_frequency: str = "weekly"
    last_reviewed_at: str = ""
    source_refs: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PortfolioRiskCheck:
    name: str
    status: RiskStatus
    severity: str
    reason: str
    affected_symbol: str = ""
    affected_theme: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PositionReview:
    symbol: str
    asset_class: AssetClass
    quantity: float
    average_price: float
    market_price: float
    market_value: float
    unrealized_pnl: float
    weight: float
    theme_tags: list[str]
    thesis_id: str = ""
    thesis_status: str = "missing"
    risk_flags: list[str] = field(default_factory=list)
    option: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class InformationImpact:
    analysis_id: str
    match_type: str
    affected_symbols: list[str]
    primary_symbol: str = ""
    scope_type: str = ""
    summary: str = ""
    impact_direction: str = "neutral"
    confidence: str = "unknown"
    suggested_follow_up: str = ""
    suggested_thesis_update: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SuggestedAction:
    action_id: str
    symbol: str
    action_type: SuggestedActionType
    priority: str
    reason: str
    evidence_refs: list[str] = field(default_factory=list)
    risk_checks: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    requires_user_review: bool = True
    order_plan: None = None


@dataclass(frozen=True)
class PositionChange:
    symbol: str
    change_type: str
    asset_class_before: str = ""
    asset_class_after: str = ""
    quantity_before: float = 0.0
    quantity_after: float = 0.0
    market_value_before: float = 0.0
    market_value_after: float = 0.0
    weight_before: float = 0.0
    weight_after: float = 0.0
    quantity_delta: float = 0.0
    market_value_delta: float = 0.0
    weight_delta: float = 0.0
    system_reason: str = ""
    user_reason: str = ""
    reason_refs: list[str] = field(default_factory=list)
    needs_reason: bool = False


@dataclass(frozen=True)
class CompanySummaryVersion:
    summary_id: str
    symbol: str
    version: int
    created_at: str
    previous_summary_id: str = ""
    stance: str = "neutral"
    confidence: str = "unknown"
    business_summary: str = ""
    fundamental_view: str = ""
    thesis_view: str = ""
    key_bull_points: list[str] = field(default_factory=list)
    key_bear_points: list[str] = field(default_factory=list)
    key_variables: list[str] = field(default_factory=list)
    valuation_notes: list[str] = field(default_factory=list)
    latest_information: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    source_analysis_ids: list[str] = field(default_factory=list)
    evidence_refs: list[str] = field(default_factory=list)
    change_log: str = ""
    change_explanation: str = ""
    summary_delta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PortfolioReview:
    review_id: str
    created_at: str
    review_type: str
    account_mode: AccountMode
    account_snapshot_id: str
    positions: list[PositionReview]
    risk_checks: list[PortfolioRiskCheck]
    suggested_actions: list[SuggestedAction]
    no_action_symbols: list[str]
    position_changes: list[PositionChange] = field(default_factory=list)
    information_impacts: list[InformationImpact] = field(default_factory=list)
    account_summary: dict[str, Any] = field(default_factory=dict)
    exposure_summary: dict[str, Any] = field(default_factory=dict)
    thesis_summary: dict[str, Any] = field(default_factory=dict)
    change_summary: dict[str, Any] = field(default_factory=dict)
    review_diff: dict[str, Any] = field(default_factory=dict)
    status: str = "completed"
    live_trading: str = "forbidden"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return to_jsonable(asdict(value))
    if isinstance(value, StrEnum):
        return str(value.value)
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_jsonable(item) for item in value]
    return value


def mask_account_id(account_id: str) -> str:
    text = str(account_id or "")
    if len(text) <= 4:
        return "***"
    return f"{text[:2]}***{text[-2:]}"


def normalize_symbol(symbol: str) -> str:
    text = str(symbol or "").strip().upper()
    if not text:
        return "UNKNOWN"
    if "." in text:
        return text
    return f"US.{text}"
