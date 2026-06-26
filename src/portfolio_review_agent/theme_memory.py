from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable
from portfolio_review_agent.themes import THEME_RULES, normalize_theme_tags, tag_symbol


def update_theme_summaries_from_analysis(
    analysis: dict[str, Any],
    root: str | Path = "runs/theme_memory",
) -> list[dict[str, Any]]:
    summaries = []
    for theme in themes_from_analysis(analysis):
        previous = load_latest_theme_summary(theme, root)
        summary = build_next_theme_summary(theme, analysis, previous)
        write_theme_summary(summary, root)
        summaries.append(summary)
    return summaries


def build_next_theme_summary(
    theme: str,
    analysis: dict[str, Any],
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    direction = str(analysis.get("impact_direction", "neutral"))
    confidence = str(analysis.get("confidence", "unknown"))
    evidence = analysis_summary(analysis)
    analysis_id = str(analysis.get("analysis_id", ""))
    source_ref = str(analysis.get("source_ref", ""))
    classification = analysis.get("impact_classification") or {}
    version = int((previous or {}).get("version", 0)) + 1
    supporting_points = list((previous or {}).get("supporting_points", []))
    risk_points = list((previous or {}).get("risk_points", []))
    key_variables = list((previous or {}).get("key_variables", []))
    latest_information = list((previous or {}).get("latest_information", []))
    open_questions = list((previous or {}).get("open_questions", []))
    related_symbols = list((previous or {}).get("related_symbols", []))
    source_analysis_ids = list((previous or {}).get("source_analysis_ids", []))
    evidence_refs = list((previous or {}).get("evidence_refs", []))

    for symbol in symbols_from_analysis(analysis):
        append_unique(related_symbols, symbol)
    if analysis_id:
        append_unique(source_analysis_ids, analysis_id)
    if source_ref:
        append_unique(evidence_refs, source_ref)
    append_unique(latest_information, evidence)
    for variable in key_variables_from_analysis(theme, analysis):
        append_unique(key_variables, variable)

    if direction == "supports_thesis":
        append_unique(supporting_points, evidence)
        stance = "constructive"
        change_log = "New evidence supports this theme."
    elif direction == "weakens_thesis":
        append_unique(risk_points, evidence)
        stance = "cautious"
        change_log = "New evidence weakens this theme and should be monitored."
    elif direction == "contradicts_thesis":
        append_unique(risk_points, evidence)
        stance = "at_risk"
        change_log = "New evidence may invalidate part of this theme."
    else:
        append_unique(open_questions, evidence)
        stance = str((previous or {}).get("stance", "neutral"))
        change_log = "New neutral information was added to the theme file."

    change_explanation = explain_theme_change(previous, stance, confidence, direction, evidence)
    return {
        "summary_id": new_id("tsum"),
        "theme": theme,
        "version": version,
        "created_at": now_utc(),
        "previous_summary_id": str((previous or {}).get("summary_id", "")),
        "stance": stance,
        "confidence": confidence,
        "theme_view": next_theme_view(theme, direction, evidence, previous),
        "supporting_points": supporting_points,
        "risk_points": risk_points,
        "key_variables": key_variables,
        "latest_information": latest_information[-10:],
        "open_questions": open_questions,
        "related_symbols": related_symbols,
        "source_analysis_ids": source_analysis_ids,
        "evidence_refs": evidence_refs,
        "change_log": change_log,
        "change_explanation": change_explanation,
        "summary_delta": {
            "stance_before": str((previous or {}).get("stance", "")),
            "stance_after": stance,
            "confidence_before": str((previous or {}).get("confidence", "")),
            "confidence_after": confidence,
            "direction": direction,
            "evidence_added": evidence,
            "source_ref": source_ref,
            "analysis_id": analysis_id,
            "classification_tags": list(classification.get("tags", [])),
            "contradiction": bool(classification.get("contradiction", False)),
        },
    }


def write_theme_summary(summary: dict[str, Any], root: str | Path = "runs/theme_memory") -> dict[str, Path]:
    theme_dir = Path(root) / safe_theme_name(str(summary.get("theme", "")))
    versions_dir = theme_dir / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    version_path = versions_dir / f"{int(summary.get('version', 0)):04d}_{summary.get('summary_id', '')}.json"
    latest_path = theme_dir / "latest.json"
    payload = json.dumps(to_jsonable(summary), indent=2, sort_keys=True)
    version_path.write_text(payload, encoding="utf-8")
    latest_path.write_text(payload, encoding="utf-8")
    return {"version": version_path, "latest": latest_path}


def load_latest_theme_summary(theme: str, root: str | Path = "runs/theme_memory") -> dict[str, Any] | None:
    path = Path(root) / safe_theme_name(theme) / "latest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def list_theme_summaries(root: str | Path = "runs/theme_memory") -> list[dict[str, Any]]:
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


def list_primary_theme_summaries(root: str | Path = "runs/theme_memory") -> list[dict[str, Any]]:
    """Return industry-level themes suitable for the first-level research view."""
    return primary_theme_summaries(list_theme_summaries(root))


def primary_theme_summaries(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, ...], list[dict[str, Any]]] = {}
    for summary in summaries:
        source_ids = tuple(sorted(str(item) for item in summary.get("source_analysis_ids", []) if str(item)))
        key = source_ids or (str(summary.get("summary_id", "")),)
        groups.setdefault(key, []).append(summary)

    explicit_theme_keys = {
        key
        for key, group in groups.items()
        if any(_is_explicit_research_theme(str(item.get("theme", ""))) for item in group)
    }
    rows = []
    for summary in summaries:
        theme = str(summary.get("theme", ""))
        source_ids = tuple(sorted(str(item) for item in summary.get("source_analysis_ids", []) if str(item)))
        key = source_ids or (str(summary.get("summary_id", "")),)
        has_explicit_peer = key in explicit_theme_keys
        if _is_generic_theme(theme) or _is_ticker_theme(theme):
            continue
        if has_explicit_peer and (_is_rule_derived_theme(theme) or _looks_like_company_label(theme)):
            continue
        rows.append(summary)
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    rows.sort(key=lambda item: _primary_theme_rank(str(item.get("theme", ""))))
    return rows


def list_theme_summary_versions(theme: str, root: str | Path = "runs/theme_memory") -> list[dict[str, Any]]:
    versions_dir = Path(root) / safe_theme_name(theme) / "versions"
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


def themes_from_analysis(analysis: dict[str, Any]) -> list[str]:
    scope = analysis.get("instrument_scope") or {}
    themes = normalize_theme_tags([str(tag).strip() for tag in scope.get("sector_tags", []) if str(tag).strip()])
    if themes:
        return themes
    for symbol in symbols_from_analysis(analysis):
        for tag in tag_symbol(symbol):
            append_unique(themes, tag)
    return themes


def symbols_from_analysis(analysis: dict[str, Any]) -> list[str]:
    scope = analysis.get("instrument_scope") or {}
    symbols = []
    primary = str(scope.get("primary_symbol") or "")
    if primary:
        append_unique(symbols, normalize_symbol(primary))
    for symbol in scope.get("related_symbols", []):
        append_unique(symbols, normalize_symbol(str(symbol)))
    return symbols


def next_theme_view(theme: str, direction: str, evidence: str, previous: dict[str, Any] | None) -> str:
    if direction == "contradicts_thesis":
        return f"{theme} may be under pressure; review exposure and assumptions: {evidence}"
    if direction == "weakens_thesis":
        return f"{theme} needs caution after negative evidence: {evidence}"
    if direction == "supports_thesis":
        return f"{theme} remains supported by new evidence: {evidence}"
    return str((previous or {}).get("theme_view") or f"No durable view for {theme} yet.")


def key_variables_from_analysis(theme: str, analysis: dict[str, Any]) -> list[str]:
    classification = analysis.get("impact_classification") or {}
    labels = {
        "valuation_risk": "Valuation pressure across the theme",
        "cash_flow": "Cash flow quality across related companies",
        "growth": "Theme demand and revenue growth",
        "margin_risk": "Margin trend across the theme",
        "regulatory_risk": "Regulatory and policy risk",
        "earnings_event": "Upcoming earnings and guidance",
        "competitive_risk": "Competitive intensity",
        "option_or_hedge": "Hedge or income opportunity",
        "thesis_support": "Theme support evidence",
        "thesis_warning": "Theme warning evidence",
        "thesis_contradiction": "Theme invalidation risk",
    }
    variables = [labels[tag] for tag in classification.get("tags", []) if tag in labels]
    for symbol in symbols_from_analysis(analysis):
        append_unique(variables, f"Related company: {symbol}")
    if not variables:
        variables.append(f"Evidence flow for {theme}")
    return variables


def explain_theme_change(
    previous: dict[str, Any] | None,
    stance: str,
    confidence: str,
    direction: str,
    evidence: str,
) -> str:
    before = str((previous or {}).get("stance", "new"))
    if previous and before == stance:
        stance_change = f"stance remains {stance}"
    else:
        stance_change = f"stance changed from {before} to {stance}"
    return (
        f"{stance_change}; confidence is {confidence}; incoming evidence is classified as "
        f"{direction}: {evidence}"
    )


def analysis_summary(analysis: dict[str, Any]) -> str:
    return str((analysis.get("research_brief") or {}).get("summary", "") or analysis.get("summary", "")).strip()


def safe_theme_name(theme: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in str(theme or "unknown"))


def append_unique(values: list[str], value: str) -> None:
    if value and value not in values:
        values.append(value)


def _is_explicit_research_theme(theme: str) -> bool:
    return not (
        _is_generic_theme(theme)
        or _is_ticker_theme(theme)
        or _is_rule_derived_theme(theme)
        or _looks_like_company_label(theme)
    )


def _is_generic_theme(theme: str) -> bool:
    normalized = " ".join(str(theme or "").replace("_", " ").split()).lower()
    return normalized in {"industry", "company", "deep research", "research", "manual information"}


def _is_ticker_theme(theme: str) -> bool:
    return str(theme or "").upper().startswith("US.")


def _is_rule_derived_theme(theme: str) -> bool:
    return str(theme or "") in THEME_RULES


def _looks_like_company_label(theme: str) -> bool:
    text = str(theme or "").strip()
    if not text or any(separator in text for separator in {" ", "/", "_"}):
        return False
    return text[:1].isupper() and any(ch.islower() for ch in text)


def _primary_theme_rank(theme: str) -> tuple[int, str]:
    text = str(theme or "")
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return (0, text)
    if "/" in text or " " in text:
        return (1, text)
    if _is_rule_derived_theme(text):
        return (3, text)
    return (2, text)
