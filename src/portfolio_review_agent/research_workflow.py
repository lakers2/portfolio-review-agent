from __future__ import annotations

from typing import Any


def build_research_memo(
    task: dict[str, Any],
    evidence_items: list[dict[str, Any]],
    company_summary: dict[str, Any] | None = None,
    theme_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    relevant = relevant_evidence(task, evidence_items)
    support = [item for item in relevant if item.get("impact_direction") == "supports_thesis"]
    weaken = [item for item in relevant if item.get("impact_direction") in {"weakens_thesis", "contradicts_thesis"}]
    neutral = [item for item in relevant if item.get("impact_direction") == "neutral"]
    stance = derive_stance(support, weaken, company_summary, theme_summary)
    symbols = task_symbols(task)
    symbol = str(task.get("symbol") or (company_summary or {}).get("symbol") or "")
    theme = str(task.get("sector") or (theme_summary or {}).get("theme") or "")
    evidence_ids = [item.get("evidence_id", "") for item in relevant if item.get("evidence_id")]
    strategy_ideas = strategy_ideas_for_stance(symbol, stance, evidence_ids)
    return {
        "task_id": task.get("task_id"),
        "question": task.get("question"),
        "target_type": task.get("target_type"),
        "symbol": symbol,
        "symbols": symbols,
        "sector": theme,
        "stance": stance,
        "key_findings": [item.get("summary", "") for item in relevant[:8] if item.get("summary")],
        "bull_case": [item.get("summary", "") for item in support[:5] if item.get("summary")],
        "bear_case": [item.get("summary", "") for item in weaken[:5] if item.get("summary")],
        "base_case": base_case_text(stance, support, weaken, neutral, company_summary, theme_summary),
        "hypothesis_check": hypothesis_check(task, support, weaken, neutral, relevant),
        "evidence_quality": evidence_quality(relevant),
        "open_questions": [item.get("summary", "") for item in neutral[:5] if item.get("summary")],
        "citations": citations(relevant),
        "source_evidence_ids": evidence_ids,
        "company_summary_id": (company_summary or {}).get("summary_id", ""),
        "company_view": (company_summary or {}).get("thesis_view", ""),
        "theme_summary_id": (theme_summary or {}).get("summary_id", ""),
        "theme_view": (theme_summary or {}).get("theme_view", ""),
        "portfolio_impact": portfolio_impact_text(symbol or theme, stance),
        "strategy_implications": strategy_implications(strategy_ideas, stance),
        "strategy_ideas": strategy_ideas,
    }


def relevant_evidence(task: dict[str, Any], evidence_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    symbols = set(task_symbols(task))
    sector = str(task.get("sector") or "")
    target_type = str(task.get("target_type") or "")
    if target_type == "portfolio":
        return evidence_items
    rows = []
    for item in evidence_items:
        item_symbols = {str(item.get("symbol") or "")} | {str(symbol) for symbol in item.get("related_symbols", [])}
        if symbols and symbols & item_symbols:
            rows.append(item)
            continue
        if sector and sector in item.get("sector_tags", []):
            rows.append(item)
    return rows


def task_symbols(task: dict[str, Any]) -> list[str]:
    symbols = [str(symbol) for symbol in task.get("symbols", []) if str(symbol)]
    symbol = str(task.get("symbol") or "")
    if symbol and symbol not in symbols:
        symbols.insert(0, symbol)
    return symbols


def derive_stance(
    support: list[dict[str, Any]],
    weaken: list[dict[str, Any]],
    company_summary: dict[str, Any] | None,
    theme_summary: dict[str, Any] | None = None,
) -> str:
    if len(weaken) >= 2 or any(item.get("impact_direction") == "contradicts_thesis" for item in weaken):
        return "at_risk"
    if weaken:
        return "cautious"
    if support:
        return "constructive"
    return str((company_summary or {}).get("stance") or (theme_summary or {}).get("stance") or "neutral")


def base_case_text(
    stance: str,
    support: list[dict[str, Any]],
    weaken: list[dict[str, Any]],
    neutral: list[dict[str, Any]],
    company_summary: dict[str, Any] | None,
    theme_summary: dict[str, Any] | None,
) -> str:
    if stance == "at_risk":
        return "Base case is impaired until the negative evidence is reviewed and either resolved or accepted."
    if stance == "cautious":
        return "Base case remains possible, but new risk evidence argues against increasing exposure now."
    if stance == "constructive":
        return "Base case is supported by current stored evidence, subject to position sizing and risk limits."
    prior_view = str((company_summary or {}).get("thesis_view") or (theme_summary or {}).get("theme_view") or "")
    if prior_view:
        return f"Base case follows the latest stored memory: {prior_view}"
    if neutral and not support and not weaken:
        return "Base case is unchanged; available evidence is mostly neutral and needs follow-up."
    return "Base case is not yet established from stored evidence."


def hypothesis_check(
    task: dict[str, Any],
    support: list[dict[str, Any]],
    weaken: list[dict[str, Any]],
    neutral: list[dict[str, Any]],
    relevant: list[dict[str, Any]],
) -> dict[str, Any]:
    if not relevant:
        assessment = "insufficient_evidence"
    elif support and weaken:
        assessment = "mixed"
    elif weaken:
        assessment = "challenged"
    elif support:
        assessment = "supported"
    else:
        assessment = "unresolved"
    independent = [item for item in relevant if str(item.get("source_type", "")) not in {"manual_note", "user_hypothesis"}]
    return {
        "hypothesis": str(task.get("question", "")),
        "assessment": assessment,
        "supporting_evidence_ids": [item.get("evidence_id", "") for item in support if item.get("evidence_id")],
        "challenging_evidence_ids": [item.get("evidence_id", "") for item in weaken if item.get("evidence_id")],
        "neutral_evidence_ids": [item.get("evidence_id", "") for item in neutral if item.get("evidence_id")],
        "independent_evidence_ids": [item.get("evidence_id", "") for item in independent if item.get("evidence_id")],
        "explanation": hypothesis_explanation(assessment, len(independent)),
    }


def hypothesis_explanation(assessment: str, independent_count: int) -> str:
    source_note = f"{independent_count} independent/non-user source(s) included."
    if assessment == "supported":
        return f"Stored evidence leans supportive. {source_note}"
    if assessment == "challenged":
        return f"Stored evidence leans against the hypothesis or thesis. {source_note}"
    if assessment == "mixed":
        return f"Stored evidence is mixed and should be reconciled before a portfolio decision. {source_note}"
    if assessment == "insufficient_evidence":
        return "No matching stored evidence yet; add sources before relying on this memo."
    return f"Stored evidence is mostly neutral. {source_note}"


def evidence_quality(relevant: list[dict[str, Any]]) -> dict[str, Any]:
    source_types = sorted({str(item.get("source_type", "")) for item in relevant if item.get("source_type")})
    confidence_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    for item in relevant:
        confidence = str(item.get("confidence", "unknown"))
        confidence_counts[confidence] = confidence_counts.get(confidence, 0) + 1
        status = str(item.get("status", "new"))
        status_counts[status] = status_counts.get(status, 0) + 1
    independent_count = len([item for item in relevant if str(item.get("source_type", "")) not in {"manual_note", "user_hypothesis"}])
    return {
        "evidence_count": len(relevant),
        "source_types": source_types,
        "confidence_counts": confidence_counts,
        "status_counts": status_counts,
        "independent_source_count": independent_count,
        "has_high_confidence_challenge": any(
            item.get("confidence") == "high" and item.get("impact_direction") in {"weakens_thesis", "contradicts_thesis"}
            for item in relevant
        ),
    }


def citations(relevant: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in relevant:
        rows.append(
            {
                "evidence_id": item.get("evidence_id", ""),
                "source_ref": item.get("source_ref", ""),
                "source_type": item.get("source_type", ""),
                "summary": item.get("summary", ""),
            }
        )
    return rows


def portfolio_impact_text(symbol: str, stance: str) -> str:
    if stance == "at_risk":
        return f"{symbol or 'Target'} may require thesis and sizing review before adding exposure."
    if stance == "cautious":
        return f"{symbol or 'Target'} should be monitored; avoid increasing exposure until risks are resolved."
    if stance == "constructive":
        return f"{symbol or 'Target'} evidence is supportive; consider whether current sizing fits risk limits."
    return "No strong portfolio action from current evidence."


def strategy_ideas_for_stance(symbol: str, stance: str, evidence_ids: list[str]) -> list[dict[str, Any]]:
    if stance == "at_risk":
        return [
            {
                "symbol": symbol,
                "strategy_type": "trim_stock",
                "thesis": "Negative evidence may invalidate or materially weaken the thesis.",
                "risk_notes": "Review tax, liquidity, and whether risk is temporary before acting.",
                "evidence_ids": evidence_ids,
            },
            {
                "symbol": symbol,
                "strategy_type": "protective_put",
                "thesis": "If retaining exposure, consider defining downside risk.",
                "risk_notes": "Requires options chain, IV, premium, and expiry review.",
                "evidence_ids": evidence_ids,
            },
        ]
    if stance == "cautious":
        return [
            {
                "symbol": symbol,
                "strategy_type": "watch_only",
                "thesis": "Evidence is mixed; monitor before changing exposure.",
                "risk_notes": "Set follow-up research trigger.",
                "evidence_ids": evidence_ids,
            }
        ]
    if stance == "constructive":
        return [
            {
                "symbol": symbol,
                "strategy_type": "hold",
                "thesis": "Evidence supports the existing thesis.",
                "risk_notes": "Confirm concentration and overlap before adding exposure.",
                "evidence_ids": evidence_ids,
            }
        ]
    return []


def strategy_implications(strategy_ideas: list[dict[str, Any]], stance: str) -> list[str]:
    if not strategy_ideas:
        return ["No strategy draft from current evidence."]
    if stance == "at_risk":
        return ["Review trim or hedge ideas before adding exposure.", "Do not treat strategy drafts as executable orders."]
    if stance == "cautious":
        return ["Keep this in watch/research mode until the mixed evidence is resolved."]
    if stance == "constructive":
        return ["Existing exposure can be held if sizing and overlap remain within risk policy."]
    return ["Review the linked strategy drafts manually before any portfolio action."]
