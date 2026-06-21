from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import RiskPolicy


def load_risk_policy(path: str | Path = "") -> RiskPolicy:
    if not path:
        return RiskPolicy()
    policy_path = Path(path)
    if not policy_path.exists():
        return RiskPolicy()
    payload = json.loads(policy_path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "risk_policy" in payload:
        payload = payload["risk_policy"]
    if not isinstance(payload, dict):
        raise ValueError("risk policy file must contain a JSON object")
    return risk_policy_from_mapping(payload)


def risk_policy_from_mapping(payload: dict[str, Any]) -> RiskPolicy:
    defaults = RiskPolicy()
    allowed = {field.name for field in fields(RiskPolicy)}
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ValueError(f"unknown risk policy field(s): {', '.join(unknown)}")
    values = {}
    for field in fields(RiskPolicy):
        if field.name not in payload:
            continue
        default = getattr(defaults, field.name)
        values[field.name] = coerce_policy_value(field.name, payload[field.name], default)
    return RiskPolicy(**values)


def coerce_policy_value(name: str, value: Any, default: Any) -> Any:
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {"true", "false"}:
            return value.lower() == "true"
        raise ValueError(f"{name} must be boolean")
    if isinstance(default, int):
        try:
            coerced = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be an integer") from exc
        if coerced < 0:
            raise ValueError(f"{name} must be non-negative")
        return coerced
    if isinstance(default, float):
        try:
            coerced = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a number") from exc
        if coerced < 0:
            raise ValueError(f"{name} must be non-negative")
        return coerced
    return value
