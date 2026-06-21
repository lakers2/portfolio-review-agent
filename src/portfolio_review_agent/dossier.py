from __future__ import annotations

from pathlib import Path
from typing import Any

from portfolio_review_agent.company_memory import list_company_summary_versions, load_latest_company_summary
from portfolio_review_agent.decision_log import list_decision_entries
from portfolio_review_agent.evidence_queue import list_evidence_items
from portfolio_review_agent.models import normalize_symbol, to_jsonable
from portfolio_review_agent.research_tasks import list_research_tasks
from portfolio_review_agent.source_ingestion import list_source_items
from portfolio_review_agent.strategy_ideas import list_strategy_ideas
from portfolio_review_agent.strategy_portfolio_impact import load_latest_review_payload, with_portfolio_impact
from portfolio_review_agent.theme_memory import list_theme_summary_versions, load_latest_theme_summary


def build_company_dossier(
    symbol: str,
    runs_root: str | Path = "runs",
) -> dict[str, Any]:
    root = Path(runs_root)
    normalized = normalize_symbol(symbol)
    latest = load_latest_company_summary(normalized, root / "company_memory")
    evidence = [item for item in list_evidence_items(root / "evidence_queue") if evidence_matches_symbol(item, normalized)]
    source_refs = {str(item.get("source_ref", "")) for item in evidence if item.get("source_ref")}
    source_refs.update(str(ref) for item in evidence for ref in item.get("evidence_refs", []) if ref)
    research_tasks = [item for item in list_research_tasks(root / "research_tasks") if item.get("symbol") == normalized]
    strategy_ideas = [
        item
        for item in list_strategy_ideas(root / "strategy_ideas")
        if item.get("symbol") == normalized or intersects(item.get("evidence_ids", []), [e.get("evidence_id", "") for e in evidence])
    ]
    latest_review = load_latest_review_payload(root)
    strategy_ideas = [with_portfolio_impact(item, latest_review) for item in strategy_ideas]
    entity_ids = collect_entity_ids(evidence, research_tasks, strategy_ideas)
    decisions = [
        item
        for item in list_decision_entries(root / "decision_log")
        if item.get("symbol") == normalized or item.get("entity_id") in entity_ids or intersects(item.get("refs", []), entity_ids)
    ]
    versions = list_company_summary_versions(normalized, root / "company_memory")
    sources = [item for item in list_source_items(root / "sources") if item.get("source_id") in source_refs]
    return {
        "dossier_type": "company",
        "symbol": normalized,
        "latest": to_jsonable(latest) if latest else None,
        "versions": versions,
        "change_timeline": build_change_timeline(versions, entity_type="company", sources=sources),
        "evidence": evidence,
        "sources": sources,
        "research_tasks": research_tasks,
        "strategy_ideas": strategy_ideas,
        "decisions": decisions,
        "counts": counts(evidence, sources, research_tasks, strategy_ideas, decisions),
        "live_trading": "forbidden",
    }


def build_theme_dossier(
    theme: str,
    runs_root: str | Path = "runs",
) -> dict[str, Any]:
    root = Path(runs_root)
    theme_name = str(theme or "")
    latest = load_latest_theme_summary(theme_name, root / "theme_memory")
    evidence = [item for item in list_evidence_items(root / "evidence_queue") if theme_name in item.get("sector_tags", [])]
    source_refs = {str(item.get("source_ref", "")) for item in evidence if item.get("source_ref")}
    research_tasks = [
        item
        for item in list_research_tasks(root / "research_tasks")
        if item.get("sector") == theme_name or item.get("target_type") == "portfolio"
    ]
    evidence_ids = [item.get("evidence_id", "") for item in evidence]
    related_symbols = set((latest or {}).get("related_symbols", []))
    strategy_ideas = [
        item
        for item in list_strategy_ideas(root / "strategy_ideas")
        if item.get("symbol") in related_symbols or intersects(item.get("evidence_ids", []), evidence_ids)
    ]
    latest_review = load_latest_review_payload(root)
    strategy_ideas = [with_portfolio_impact(item, latest_review) for item in strategy_ideas]
    entity_ids = collect_entity_ids(evidence, research_tasks, strategy_ideas)
    decisions = [
        item
        for item in list_decision_entries(root / "decision_log")
        if item.get("entity_id") in entity_ids or intersects(item.get("refs", []), entity_ids)
    ]
    versions = list_theme_summary_versions(theme_name, root / "theme_memory")
    sources = [item for item in list_source_items(root / "sources") if item.get("source_id") in source_refs]
    return {
        "dossier_type": "theme",
        "theme": theme_name,
        "latest": latest,
        "versions": versions,
        "change_timeline": build_change_timeline(versions, entity_type="theme", sources=sources),
        "evidence": evidence,
        "sources": sources,
        "research_tasks": research_tasks,
        "strategy_ideas": strategy_ideas,
        "decisions": decisions,
        "counts": counts(evidence, sources, research_tasks, strategy_ideas, decisions),
        "live_trading": "forbidden",
    }


def build_research_task_dossier(
    task_id: str,
    runs_root: str | Path = "runs",
) -> dict[str, Any]:
    root = Path(runs_root)
    task = next((item for item in list_research_tasks(root / "research_tasks") if item.get("task_id") == task_id), {})
    if not task:
        return {}
    memo = task.get("memo") or {}
    evidence_ids = [str(item) for item in memo.get("source_evidence_ids", [])]
    evidence = [item for item in list_evidence_items(root / "evidence_queue") if item.get("evidence_id") in evidence_ids]
    if not evidence and task.get("symbol"):
        evidence = [item for item in list_evidence_items(root / "evidence_queue") if evidence_matches_symbol(item, str(task["symbol"]))]
    if not evidence and task.get("sector"):
        evidence = [item for item in list_evidence_items(root / "evidence_queue") if task.get("sector") in item.get("sector_tags", [])]
    source_refs = {str(item.get("source_ref", "")) for item in evidence if item.get("source_ref")}
    sources = [item for item in list_source_items(root / "sources") if item.get("source_id") in source_refs]
    strategy_ideas = [item for item in list_strategy_ideas(root / "strategy_ideas") if item.get("source_task_id") == task_id]
    latest_review = load_latest_review_payload(root)
    strategy_ideas = [with_portfolio_impact(item, latest_review) for item in strategy_ideas]
    entity_ids = collect_entity_ids(evidence, [task], strategy_ideas)
    decisions = [
        item
        for item in list_decision_entries(root / "decision_log")
        if item.get("entity_id") in entity_ids or intersects(item.get("refs", []), entity_ids)
    ]
    company_summary = None
    if task.get("symbol"):
        company_summary = load_latest_company_summary(str(task["symbol"]), root / "company_memory")
    theme_summary = None
    if task.get("sector"):
        theme_summary = load_latest_theme_summary(str(task["sector"]), root / "theme_memory")
    return {
        "dossier_type": "research_task",
        "research_task": task,
        "company_summary": to_jsonable(company_summary) if company_summary else None,
        "theme_summary": theme_summary,
        "evidence": evidence,
        "sources": sources,
        "strategy_ideas": strategy_ideas,
        "decisions": decisions,
        "counts": {
            "evidence": len(evidence),
            "sources": len(sources),
            "strategy_ideas": len(strategy_ideas),
            "decisions": len(decisions),
        },
        "live_trading": "forbidden",
    }


def build_strategy_idea_dossier(
    strategy_id: str,
    runs_root: str | Path = "runs",
) -> dict[str, Any]:
    root = Path(runs_root)
    strategy = next((item for item in list_strategy_ideas(root / "strategy_ideas") if item.get("strategy_id") == strategy_id), {})
    if not strategy:
        return {}
    latest_review = load_latest_review_payload(root)
    strategy = with_portfolio_impact(strategy, latest_review)
    evidence_ids = [str(item) for item in strategy.get("evidence_ids", [])]
    evidence = [item for item in list_evidence_items(root / "evidence_queue") if item.get("evidence_id") in evidence_ids]
    source_refs = {str(item.get("source_ref", "")) for item in evidence if item.get("source_ref")}
    sources = [item for item in list_source_items(root / "sources") if item.get("source_id") in source_refs]
    research_task = {}
    if strategy.get("source_task_id"):
        research_task = next(
            (item for item in list_research_tasks(root / "research_tasks") if item.get("task_id") == strategy.get("source_task_id")),
            {},
        )
    decisions = [
        item
        for item in list_decision_entries(root / "decision_log")
        if item.get("entity_id") == strategy_id or intersects(item.get("refs", []), [strategy_id])
    ]
    company_summary = None
    if strategy.get("symbol"):
        company_summary = load_latest_company_summary(str(strategy["symbol"]), root / "company_memory")
    return {
        "dossier_type": "strategy_idea",
        "strategy_idea": strategy,
        "research_task": research_task,
        "company_summary": to_jsonable(company_summary) if company_summary else None,
        "evidence": evidence,
        "sources": sources,
        "decisions": decisions,
        "counts": {
            "evidence": len(evidence),
            "sources": len(sources),
            "decisions": len(decisions),
        },
        "live_trading": "forbidden",
    }


def evidence_matches_symbol(item: dict[str, Any], symbol: str) -> bool:
    return item.get("symbol") == symbol or symbol in item.get("related_symbols", [])


def collect_entity_ids(
    evidence: list[dict[str, Any]],
    research_tasks: list[dict[str, Any]],
    strategy_ideas: list[dict[str, Any]],
) -> set[str]:
    entity_ids = {str(item.get("evidence_id", "")) for item in evidence if item.get("evidence_id")}
    entity_ids.update(str(item.get("analysis_id", "")) for item in evidence if item.get("analysis_id"))
    entity_ids.update(str(item.get("task_id", "")) for item in research_tasks if item.get("task_id"))
    entity_ids.update(str(item.get("strategy_id", "")) for item in strategy_ideas if item.get("strategy_id"))
    return entity_ids


def counts(
    evidence: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    research_tasks: list[dict[str, Any]],
    strategy_ideas: list[dict[str, Any]],
    decisions: list[dict[str, Any]],
) -> dict[str, int]:
    return {
        "evidence": len(evidence),
        "sources": len(sources),
        "research_tasks": len(research_tasks),
        "strategy_ideas": len(strategy_ideas),
        "decisions": len(decisions),
    }


def build_change_timeline(
    versions: list[dict[str, Any]],
    entity_type: str,
    sources: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    source_lookup = {str(item.get("source_id", "")): item for item in sources or []}
    rows = []
    for version in sorted(versions, key=lambda item: int(item.get("version", 0))):
        delta = version.get("summary_delta") or {}
        source_ref = str(delta.get("source_ref", ""))
        source = source_lookup.get(source_ref, {})
        rows.append(
            {
                "version": int(version.get("version", 0)),
                "created_at": str(version.get("created_at", "")),
                "stance_before": str(delta.get("stance_before") or ""),
                "stance_after": str(version.get("stance") or delta.get("stance_after") or ""),
                "confidence_after": str(version.get("confidence", "")),
                "direction": str(delta.get("direction", "")),
                "change": str(version.get("change_explanation") or version.get("change_log") or ""),
                "evidence_added": str(delta.get("evidence_added", "")),
                "source_ref": source_ref,
                "source_title": str(source.get("title") or source.get("url") or source_ref),
                "source_url": str(source.get("url", "")),
                "key_variables": list(version.get("key_variables", [])),
                "latest_information": list(version.get("latest_information", []))[-3:],
                "valuation_notes": list(version.get("valuation_notes", []))[-3:] if entity_type == "company" else [],
            }
        )
    rows.reverse()
    return rows


def intersects(left: list[Any], right: list[Any] | set[Any]) -> bool:
    right_set = {str(item) for item in right}
    return any(str(item) in right_set for item in left)
