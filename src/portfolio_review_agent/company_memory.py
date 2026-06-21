from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import CompanySummaryVersion, new_id, normalize_symbol, now_utc, to_jsonable


def update_company_summary_from_analysis(
    analysis: dict[str, Any],
    root: str | Path = "runs/company_memory",
) -> CompanySummaryVersion | None:
    symbol = primary_symbol_from_analysis(analysis)
    if not symbol:
        return None
    previous = load_latest_company_summary(symbol, root)
    summary = build_next_company_summary(analysis, previous)
    write_company_summary(summary, root)
    return summary


def build_next_company_summary(
    analysis: dict[str, Any],
    previous: CompanySummaryVersion | None = None,
) -> CompanySummaryVersion:
    symbol = primary_symbol_from_analysis(analysis)
    direction = str(analysis.get("impact_direction", "neutral"))
    confidence = str(analysis.get("confidence", "unknown"))
    analysis_id = str(analysis.get("analysis_id", ""))
    source_ref = str(analysis.get("source_ref", ""))
    classification = analysis.get("impact_classification") or {}
    evidence = analysis_summary(analysis)
    version = previous.version + 1 if previous else 1
    bull_points = list(previous.key_bull_points if previous else [])
    bear_points = list(previous.key_bear_points if previous else [])
    key_variables = list(previous.key_variables if previous else [])
    valuation_notes = list(previous.valuation_notes if previous else [])
    latest_information = list(previous.latest_information if previous else [])
    open_questions = list(previous.open_questions if previous else [])
    source_analysis_ids = list(previous.source_analysis_ids if previous else [])
    evidence_refs = list(previous.evidence_refs if previous else [])
    if analysis_id and analysis_id not in source_analysis_ids:
        source_analysis_ids.append(analysis_id)
    if source_ref and source_ref not in evidence_refs:
        evidence_refs.append(source_ref)
    append_unique(latest_information, evidence)
    for variable in key_variables_from_analysis(analysis):
        append_unique(key_variables, variable)
    for note in valuation_notes_from_analysis(analysis, evidence):
        append_unique(valuation_notes, note)
    if direction == "supports_thesis":
        append_unique(bull_points, evidence)
        stance = "constructive"
        change_log = "New evidence supports the company thesis."
    elif direction == "weakens_thesis":
        append_unique(bear_points, evidence)
        stance = "cautious"
        change_log = "New evidence weakens the company thesis and should be reviewed."
    elif direction == "contradicts_thesis":
        append_unique(bear_points, evidence)
        stance = "at_risk"
        change_log = "New evidence may contradict or invalidate the company thesis."
    else:
        append_unique(open_questions, evidence)
        stance = previous.stance if previous else "neutral"
        change_log = "New neutral information was added to the company file."
    change_explanation = explain_company_change(previous, stance, confidence, direction, evidence)
    summary_delta = {
        "stance_before": previous.stance if previous else "",
        "stance_after": stance,
        "confidence_before": previous.confidence if previous else "",
        "confidence_after": confidence,
        "direction": direction,
        "evidence_added": evidence,
        "source_ref": source_ref,
        "analysis_id": analysis_id,
        "classification_tags": list(classification.get("tags", [])),
        "contradiction": bool(classification.get("contradiction", False)),
    }
    return CompanySummaryVersion(
        summary_id=new_id("csum"),
        symbol=symbol,
        version=version,
        created_at=now_utc(),
        previous_summary_id=previous.summary_id if previous else "",
        stance=stance,
        confidence=confidence,
        business_summary=previous.business_summary if previous else "",
        fundamental_view=next_fundamental_view(direction, evidence, previous),
        thesis_view=next_thesis_view(direction, evidence, previous),
        key_bull_points=bull_points,
        key_bear_points=bear_points,
        key_variables=key_variables,
        valuation_notes=valuation_notes,
        latest_information=latest_information[-10:],
        open_questions=open_questions,
        source_analysis_ids=source_analysis_ids,
        evidence_refs=evidence_refs,
        change_log=change_log,
        change_explanation=change_explanation,
        summary_delta=summary_delta,
    )


def write_company_summary(summary: CompanySummaryVersion, root: str | Path = "runs/company_memory") -> dict[str, Path]:
    symbol_dir = Path(root) / summary.symbol.replace(".", "_")
    versions_dir = symbol_dir / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    version_path = versions_dir / f"{summary.version:04d}_{summary.summary_id}.json"
    latest_path = symbol_dir / "latest.json"
    payload = json.dumps(to_jsonable(summary), indent=2, sort_keys=True)
    version_path.write_text(payload, encoding="utf-8")
    latest_path.write_text(payload, encoding="utf-8")
    return {"version": version_path, "latest": latest_path}


def load_latest_company_summary(symbol: str, root: str | Path = "runs/company_memory") -> CompanySummaryVersion | None:
    path = Path(root) / normalize_symbol(symbol).replace(".", "_") / "latest.json"
    if not path.exists():
        return None
    try:
        return company_summary_from_payload(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        return None


def list_company_summaries(root: str | Path = "runs/company_memory") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    summaries = []
    for latest_path in path.glob("*/latest.json"):
        try:
            summaries.append(json.loads(latest_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    summaries.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return summaries


def list_company_summary_versions(symbol: str, root: str | Path = "runs/company_memory") -> list[dict[str, Any]]:
    versions_dir = Path(root) / normalize_symbol(symbol).replace(".", "_") / "versions"
    if not versions_dir.exists():
        return []
    versions = []
    for version_path in versions_dir.glob("*.json"):
        try:
            versions.append(json.loads(version_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    versions.sort(key=lambda item: int(item.get("version", 0)), reverse=True)
    return versions


def company_summary_from_payload(payload: dict[str, Any]) -> CompanySummaryVersion:
    return CompanySummaryVersion(
        summary_id=str(payload.get("summary_id", "")),
        symbol=normalize_symbol(str(payload.get("symbol", ""))),
        version=int(payload.get("version", 1)),
        created_at=str(payload.get("created_at", "")),
        previous_summary_id=str(payload.get("previous_summary_id", "")),
        stance=str(payload.get("stance", "neutral")),
        confidence=str(payload.get("confidence", "unknown")),
        business_summary=str(payload.get("business_summary", "")),
        fundamental_view=str(payload.get("fundamental_view", "")),
        thesis_view=str(payload.get("thesis_view", "")),
        key_bull_points=[str(item) for item in payload.get("key_bull_points", [])],
        key_bear_points=[str(item) for item in payload.get("key_bear_points", [])],
        key_variables=[str(item) for item in payload.get("key_variables", [])],
        valuation_notes=[str(item) for item in payload.get("valuation_notes", [])],
        latest_information=[str(item) for item in payload.get("latest_information", [])],
        open_questions=[str(item) for item in payload.get("open_questions", [])],
        source_analysis_ids=[str(item) for item in payload.get("source_analysis_ids", [])],
        evidence_refs=[str(item) for item in payload.get("evidence_refs", [])],
        change_log=str(payload.get("change_log", "")),
        change_explanation=str(payload.get("change_explanation", "")),
        summary_delta=dict(payload.get("summary_delta", {})),
    )


def primary_symbol_from_analysis(analysis: dict[str, Any]) -> str:
    scope = analysis.get("instrument_scope") or {}
    symbol = str(scope.get("primary_symbol") or "")
    if not symbol:
        return ""
    return normalize_symbol(symbol)


def analysis_summary(analysis: dict[str, Any]) -> str:
    return str((analysis.get("research_brief") or {}).get("summary", "") or analysis.get("summary", "")).strip()


def next_fundamental_view(direction: str, evidence: str, previous: CompanySummaryVersion | None) -> str:
    if direction in {"weakens_thesis", "contradicts_thesis"}:
        return f"Needs review after negative evidence: {evidence}"
    if direction == "supports_thesis":
        return f"Latest evidence is supportive: {evidence}"
    return previous.fundamental_view if previous else "No durable fundamental view yet."


def next_thesis_view(direction: str, evidence: str, previous: CompanySummaryVersion | None) -> str:
    if direction == "contradicts_thesis":
        return f"Thesis may be invalidated; review immediately: {evidence}"
    if direction == "weakens_thesis":
        return f"Thesis weakened; review sizing and bear case: {evidence}"
    if direction == "supports_thesis":
        return f"Thesis supported by new evidence: {evidence}"
    return previous.thesis_view if previous else "No durable thesis view yet."


def key_variables_from_analysis(analysis: dict[str, Any]) -> list[str]:
    classification = analysis.get("impact_classification") or {}
    labels = {
        "valuation_risk": "Valuation and multiple sensitivity",
        "cash_flow": "Cash flow durability",
        "growth": "Demand and revenue growth",
        "margin_risk": "Margin trend",
        "regulatory_risk": "Regulatory and policy risk",
        "earnings_event": "Earnings and guidance",
        "competitive_risk": "Competitive position",
        "option_or_hedge": "Option hedge or income setup",
        "thesis_support": "Thesis support evidence",
        "thesis_warning": "Thesis warning evidence",
        "thesis_contradiction": "Thesis invalidation risk",
    }
    variables = [labels[tag] for tag in classification.get("tags", []) if tag in labels]
    scope = analysis.get("instrument_scope") or {}
    for tag in scope.get("sector_tags", []):
        append_unique(variables, f"Theme exposure: {tag}")
    return variables


def valuation_notes_from_analysis(analysis: dict[str, Any], evidence: str) -> list[str]:
    classification = analysis.get("impact_classification") or {}
    tags = set(str(tag) for tag in classification.get("tags", []))
    text = evidence.lower()
    valuation_tags = {"valuation_risk", "cash_flow", "margin_risk"}
    valuation_keywords = ["valuation", "multiple", "pe ", "p/e", "expensive", "cash flow", "free cash", "fcf", "margin"]
    if tags & valuation_tags or any(keyword in text for keyword in valuation_keywords):
        return [evidence]
    return []


def explain_company_change(
    previous: CompanySummaryVersion | None,
    stance: str,
    confidence: str,
    direction: str,
    evidence: str,
) -> str:
    before = previous.stance if previous else "new"
    if previous and previous.stance == stance:
        stance_change = f"stance remains {stance}"
    else:
        stance_change = f"stance changed from {before} to {stance}"
    return (
        f"{stance_change}; confidence is {confidence}; incoming evidence is classified as "
        f"{direction}: {evidence}"
    )


def append_unique(values: list[str], value: str) -> None:
    if value and value not in values:
        values.append(value)
