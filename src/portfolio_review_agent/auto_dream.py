from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from portfolio_review_agent.company_memory import list_company_summaries
from portfolio_review_agent.evidence_queue import list_evidence_items
from portfolio_review_agent.investment_suggestions import list_investment_suggestions
from portfolio_review_agent.models import new_id, now_utc, to_jsonable
from portfolio_review_agent.portfolio_review import summarize_reviews
from portfolio_review_agent.source_ingestion import list_source_items
from portfolio_review_agent.theme_memory import list_theme_summaries
from portfolio_review_agent.trade_change_queue import list_trade_change_backlog
from portfolio_review_agent.trade_journal import list_trade_journal_entries
from portfolio_review_agent.user_memory import load_user_memory, refresh_user_memory_from_system


def run_auto_dream(
    runs_root: str | Path = "runs",
    force: bool = False,
    run_date: str = "",
) -> dict[str, Any]:
    root = Path(runs_root)
    run_date = run_date or local_run_date()
    latest = latest_auto_dream(root / "auto_dream")
    if not force and latest.get("run_date") == run_date and latest.get("status") == "completed":
        return {
            "dream_id": latest.get("dream_id", ""),
            "created_at": now_utc(),
            "run_date": run_date,
            "status": "skipped",
            "reason": "already_ran_today",
            "latest_path": latest.get("path", ""),
            "live_trading": "forbidden",
        }
    before = load_user_memory(root / "user_memory")
    after = refresh_user_memory_from_system(root)
    report = build_auto_dream_report(root, before, after, run_date=run_date)
    write_auto_dream_report(report, root / "auto_dream")
    return report


def latest_auto_dream(root: str | Path = "runs/auto_dream") -> dict[str, Any]:
    path = Path(root) / "latest.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def write_auto_dream_report(report: dict[str, Any], root: str | Path = "runs/auto_dream") -> dict[str, Path]:
    root_path = Path(root)
    run_date = str(report.get("run_date", ""))
    root_path.mkdir(parents=True, exist_ok=True)
    report_path = root_path / f"{run_date or report['dream_id']}.json"
    latest_path = root_path / "latest.json"
    report["path"] = str(report_path)
    payload = json.dumps(to_jsonable(report), indent=2, sort_keys=True)
    report_path.write_text(payload, encoding="utf-8")
    latest_path.write_text(payload, encoding="utf-8")
    return {"report": report_path, "latest": latest_path}


def build_auto_dream_report(root: Path, before: dict[str, Any], after: dict[str, Any], run_date: str = "") -> dict[str, Any]:
    reviews = summarize_reviews(root / "portfolio_reviews", limit=5)
    companies = list_company_summaries(root / "company_memory")
    themes = list_theme_summaries(root / "theme_memory")
    evidence = list_evidence_items(root / "evidence_queue")
    suggestions = list_investment_suggestions(root / "investment_suggestions")
    sources = list_source_items(root / "sources")
    trade_journal = list_trade_journal_entries(root / "trade_journal")
    trade_change_backlog = list_trade_change_backlog(root / "trade_change_queue")
    active_before = count_active_memory(before)
    active_after = count_active_memory(after)
    maintenance = after.get("maintenance") or {}
    clutter = detect_context_clutter(companies, themes, evidence, suggestions, sources)
    proposed_cleanups = build_proposed_cleanups(companies, themes, evidence, suggestions, sources)
    next_actions = build_next_actions(after, clutter, suggestions, trade_change_backlog)
    return {
        "dream_id": new_id("dream"),
        "created_at": now_utc(),
        "run_date": run_date or local_run_date(),
        "status": "completed",
        "mode": "local_reflection",
        "live_trading": "forbidden",
        "best_practice_basis": [
            {
                "source": "Twitter/X search, 2026-06-26",
                "summary": "Agent memory should be treated as a data system with storage, retrieval, update, consolidation, and lifecycle governance.",
            },
            {
                "source": "Twitter/X search, 2026-06-26",
                "summary": "The biggest memory failure mode is noisy or stale memories being promoted into long-term rules.",
            },
            {
                "source": "Twitter/X search, 2026-06-26",
                "summary": "Reflection should convert raw traces into readable knowledge while keeping source evidence and human correction paths.",
            },
        ],
        "context_digest": {
            "reviews": reviews.get("reviews", 0),
            "latest_review_id": (reviews.get("latest") or {}).get("review_id", ""),
            "company_memories": len(companies),
            "theme_memories": len(themes),
            "evidence_items": len(evidence),
            "sources": len(sources),
            "investment_suggestions": len(suggestions),
            "trade_journal_entries": len(trade_journal),
            "trade_change_backlog": len(trade_change_backlog),
            "user_memory_entries_before": active_before,
            "user_memory_entries_after": active_after,
        },
        "memory_maintenance": {
            "added": maintenance.get("added", 0),
            "reinforced": maintenance.get("reinforced", 0),
            "needs_review": maintenance.get("needs_review", 0),
            "archived": maintenance.get("archived", 0),
            "profile_confidence": (after.get("profile") or {}).get("profile_confidence", "low"),
            "summary": (after.get("profile") or {}).get("summary", ""),
        },
        "system_hygiene": build_system_hygiene(clutter, proposed_cleanups),
        "clutter_warnings": clutter,
        "proposed_cleanups": proposed_cleanups,
        "next_day_worklist": next_actions,
        "next_actions": next_actions,
        "user_profile": after.get("profile") or {},
        "execution_log": [
            {"step": "load_context", "status": "completed"},
            {"step": "refresh_user_memory", "status": "completed"},
            {"step": "detect_context_clutter", "status": "completed"},
            {"step": "build_worklist", "status": "completed"},
        ],
        "policy": {
            "schedule": "run once per day at 03:00 local time; manual/API runs require force to rerun the same date",
            "mutation_scope": "updates user_memory only; company/theme memories and theme aliases are proposed but not rewritten",
            "retention": "soft-archive weak memories instead of deleting them",
            "decision_boundary": "AutoDream is a system organizer, not an automatic investment decision maker.",
        },
    }


def detect_context_clutter(
    companies: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    suggestions: list[dict[str, Any]],
    sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    theme_names = {str(item.get("theme", "")) for item in themes if item.get("theme")}
    generic_themes = [theme for theme in theme_names if theme.lower() in {"ai", "tech", "growth", "unknown"}]
    pending_suggestions = [item for item in suggestions if item.get("status", "pending") == "pending"]
    stale_evidence = [item for item in evidence if item.get("status") in {"new", "pending"}]
    unlinked_sources = [item for item in sources if not item.get("analysis_id") and not item.get("source_analysis_ids")]
    if len(theme_names) > 25:
        warnings.append({"kind": "theme_sprawl", "severity": "medium", "summary": f"{len(theme_names)} theme labels exist; review aliases and canonical themes."})
    if generic_themes:
        warnings.append({"kind": "generic_theme", "severity": "low", "summary": f"Generic theme labels may create overlap: {', '.join(sorted(generic_themes))}."})
    if len(pending_suggestions) > 12:
        warnings.append({"kind": "suggestion_backlog", "severity": "medium", "summary": f"{len(pending_suggestions)} pending suggestions need read/archive decisions."})
    if len(stale_evidence) > 30:
        warnings.append({"kind": "evidence_backlog", "severity": "medium", "summary": f"{len(stale_evidence)} evidence items are still pending/new."})
    if len(unlinked_sources) > 20:
        warnings.append({"kind": "source_backlog", "severity": "low", "summary": f"{len(unlinked_sources)} sources are not linked to analysis artifacts."})
    if not companies and not themes and not evidence:
        warnings.append({"kind": "cold_start", "severity": "low", "summary": "Not enough memory artifacts yet; keep collecting reviewed evidence."})
    return warnings


def build_next_actions(
    user_memory: dict[str, Any],
    clutter: list[dict[str, Any]],
    suggestions: list[dict[str, Any]],
    trade_change_backlog: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    actions: list[dict[str, str]] = []
    profile = user_memory.get("profile") or {}
    if profile.get("profile_confidence") == "low":
        actions.append(
            {
                "priority": "medium",
                "action": "Add or confirm user trading preferences after the next few reviews.",
                "why": "The memory profile does not yet have enough repeated observations.",
            }
        )
    if trade_change_backlog:
        actions.append(
            {
                "priority": "high",
                "action": f"Write investment logic for {len(trade_change_backlog)} pending trade change(s).",
                "why": "Unexplained trades weaken future memory and review quality.",
            }
        )
    for warning in clutter[:4]:
        actions.append({"priority": warning["severity"], "action": warning["summary"], "why": f"AutoDream detected {warning['kind']}."})
    pending = [item for item in suggestions if item.get("status", "pending") == "pending"]
    if pending:
        actions.append(
            {
                "priority": "low",
                "action": f"Review or archive {min(len(pending), 5)} oldest pending investment suggestions.",
                "why": "Unreviewed suggestions increase context noise.",
            }
        )
    return actions


def build_system_hygiene(clutter: list[dict[str, Any]], proposed_cleanups: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "status": "needs_attention" if clutter or proposed_cleanups else "clean",
        "warning_count": len(clutter),
        "cleanup_proposal_count": len(proposed_cleanups),
        "top_warnings": clutter[:5],
        "principle": "Keep raw sources, evidence, company/theme memory, suggestions, and user memory separated; promote only stable conclusions.",
    }


def build_proposed_cleanups(
    companies: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    suggestions: list[dict[str, Any]],
    sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    proposals: list[dict[str, Any]] = []
    pending_suggestions = [item for item in suggestions if item.get("status", "pending") == "pending"]
    stale_evidence = [item for item in evidence if item.get("status") in {"new", "pending"}]
    generic_themes = sorted({str(item.get("theme", "")) for item in themes if str(item.get("theme", "")).lower() in {"ai", "tech", "growth", "unknown"}})
    if generic_themes:
        proposals.append(
            {
                "proposal_type": "theme_taxonomy_review",
                "confidence": "medium",
                "action": f"Review generic theme labels: {', '.join(generic_themes)}.",
                "auto_execute": False,
                "why": "Generic themes tend to overlap and make industry research noisy.",
            }
        )
    if len(pending_suggestions) > 12:
        proposals.append(
            {
                "proposal_type": "suggestion_archive_review",
                "confidence": "medium",
                "action": "Archive or mark read older low-priority pending suggestions after review.",
                "auto_execute": False,
                "why": "Pending suggestion backlog makes the advice inbox harder to trust.",
            }
        )
    if len(stale_evidence) > 30:
        proposals.append(
            {
                "proposal_type": "evidence_triage",
                "confidence": "medium",
                "action": "Triage pending evidence into accepted, needs_research, or archived.",
                "auto_execute": False,
                "why": "Evidence that stays pending cannot cleanly support company or industry memory.",
            }
        )
    long_company_memories = [
        item
        for item in companies
        if len(item.get("latest_information", []) or []) >= 8 or len(item.get("key_variables", []) or []) >= 10
    ]
    if long_company_memories:
        proposals.append(
            {
                "proposal_type": "company_memory_compaction",
                "confidence": "low",
                "action": f"Consider compacting company memory for {', '.join(str(item.get('symbol', '')) for item in long_company_memories[:5])}.",
                "auto_execute": False,
                "why": "Long memory lists should become concise thesis variables, not endless notes.",
            }
        )
    unlinked_sources = [item for item in sources if not item.get("analysis_id") and not item.get("source_analysis_ids")]
    if len(unlinked_sources) > 20:
        proposals.append(
            {
                "proposal_type": "source_linking",
                "confidence": "low",
                "action": "Link important unprocessed sources to information analysis or archive them.",
                "auto_execute": False,
                "why": "Unlinked sources increase storage noise without improving review quality.",
            }
        )
    return proposals


def count_active_memory(memory: dict[str, Any]) -> int:
    return len([entry for entry in memory.get("memory_entries", []) if entry.get("status") in {"active", "needs_review"}])


def local_run_date() -> str:
    return datetime.now().date().isoformat()
