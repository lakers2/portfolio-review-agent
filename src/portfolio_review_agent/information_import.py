from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


def build_information_analysis(
    summary: str,
    primary_symbol: str = "",
    related_symbols: list[str] | None = None,
    sector_tags: list[str] | None = None,
    impact_direction: str = "neutral",
    confidence: str = "unknown",
    source_type: str = "manual_note",
    source_ref: str = "",
) -> dict[str, Any]:
    classification = classify_information_impact(summary, impact_direction, confidence)
    return {
        "analysis_id": new_id("pia"),
        "created_at": now_utc(),
        "source_type": source_type,
        "source_ref": source_ref,
        "impact_direction": impact_direction,
        "confidence": confidence,
        "impact_classification": classification,
        "instrument_scope": {
            "primary_symbol": normalize_symbol(primary_symbol) if primary_symbol else "",
            "related_symbols": [normalize_symbol(symbol) for symbol in related_symbols or []],
            "sector_tags": [str(tag) for tag in sector_tags or []],
            "scope_type": "manual_information",
        },
        "research_brief": {"summary": summary},
    }


def write_information_analysis(analysis: dict[str, Any], root: str | Path = "runs/information_analyses") -> Path:
    analysis_id = str(analysis.get("analysis_id") or new_id("pia"))
    analysis["analysis_id"] = analysis_id
    path = Path(root) / analysis_id / "analysis.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(analysis), indent=2, sort_keys=True), encoding="utf-8")
    return path


def classify_information_impact(summary: str, impact_direction: str, confidence: str) -> dict[str, Any]:
    text = str(summary or "").lower()
    direction = str(impact_direction or "neutral")
    tags = []
    if direction == "supports_thesis":
        tags.append("thesis_support")
    elif direction == "weakens_thesis":
        tags.append("thesis_warning")
    elif direction == "contradicts_thesis":
        tags.extend(["thesis_contradiction", "invalidation_review"])
    else:
        tags.append("watch")
    keyword_tags = {
        "valuation_risk": ["valuation", "multiple", "pe ", "p/e", "expensive"],
        "cash_flow": ["cash flow", "free cash", "fcf"],
        "growth": ["growth", "demand", "revenue", "capex"],
        "margin_risk": ["margin", "gross margin", "profitability"],
        "regulatory_risk": ["regulation", "export restriction", "antitrust", "ban"],
        "earnings_event": ["earnings", "guidance", "quarter"],
        "competitive_risk": ["competition", "competitor", "share loss"],
        "option_or_hedge": ["put", "call", "hedge", "covered call", "cash-secured"],
    }
    for tag, keywords in keyword_tags.items():
        if any(keyword in text for keyword in keywords):
            tags.append(tag)
    contradiction = direction == "contradicts_thesis" or any(
        keyword in text for keyword in ["invalidate", "contradict", "break thesis", "thesis broken"]
    )
    review_priority = "high" if contradiction or confidence == "high" and direction in {"weakens_thesis", "contradicts_thesis"} else "medium"
    if direction == "supports_thesis" and confidence in {"low", "unknown"}:
        review_priority = "low"
    return {
        "direction": direction,
        "confidence": confidence,
        "tags": sorted(set(tags)),
        "contradiction": contradiction,
        "review_priority": review_priority,
    }
