from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from portfolio_review_agent.company_memory import update_company_summary_from_analysis
from portfolio_review_agent.deep_research_runs import (
    build_deep_research_run,
    write_deep_research_run,
    write_operator_package,
)
from portfolio_review_agent.deep_research_web_operator import run_web_gpt_deep_research_operator
from portfolio_review_agent.evidence_queue import upsert_evidence_item
from portfolio_review_agent.information_import import write_information_analysis
from portfolio_review_agent.models import normalize_symbol
from portfolio_review_agent.research_tasks import build_research_task, write_research_task
from portfolio_review_agent.source_ingestion import (
    build_url_source_item,
    source_to_information_analysis,
    write_source_item,
)
from portfolio_review_agent.theme_memory import update_theme_summaries_from_analysis
from portfolio_review_agent.thesis import upsert_thesis


URL_RE = re.compile(r"https?://[^\s<>'\"，。；、]+")
WRITE_MEMORY_TERMS = ("写入", "保存", "记住", "纳入", "入库", "save", "record")
DEEP_RESEARCH_TERMS = ("deep research", "深度研究", "深入调研", "computer use", "chatgpt")


def prepare_ai_chat_actions(
    question: str,
    request: dict[str, Any] | None,
    runs_root: str | Path,
    thesis_registry_path: str | Path = "data/thesis_registry.json",
) -> dict[str, Any]:
    payload = request or {}
    root = Path(runs_root)
    actions: list[dict[str, Any]] = []
    action_sources: list[dict[str, Any]] = []
    urls = dedupe_strings(payload_values(payload.get("urls") or payload.get("url")) + extract_urls(question))
    primary_symbol = primary_symbol_from_request(payload)
    related_symbols = payload_values(payload.get("related_symbols") or payload.get("related_symbol"))
    sector_tags = payload_values(payload.get("sector_tags") or payload.get("sector_tag") or payload.get("tags") or payload.get("tag"))

    for url in urls[:3]:
        source = build_url_source_item(
            url=url,
            source_type=str(payload.get("source_type") or "news_link"),
            title=str(payload.get("title", "")),
            tags=sector_tags,
        )
        source_path = write_source_item(source, root / "sources")
        action_sources.append(source)
        actions.append(
            {
                "type": "source_fetched",
                "status": "ok" if not (source.get("fetch_metadata") or {}).get("fetch_error") else "degraded",
                "source_id": source.get("source_id", ""),
                "title": source.get("title", ""),
                "url": source.get("url", ""),
                "path": str(source_path),
                "fetch_error": (source.get("fetch_metadata") or {}).get("fetch_error", ""),
            }
        )

        if should_write_memory(question, payload):
            analysis = source_to_information_analysis(
                source,
                primary_symbol=primary_symbol,
                related_symbols=related_symbols,
                sector_tags=sector_tags,
                impact_direction=str(payload.get("impact_direction", "neutral")),
                confidence=str(payload.get("confidence", "unknown")),
            )
            brief = source_brief(source)
            analysis["research_brief"] = {"summary": brief}
            analysis_path = write_information_analysis(analysis, root / "information_analyses")
            evidence = upsert_evidence_item(analysis, root / "evidence_queue")
            company_summary = update_company_summary_from_analysis(analysis, root / "company_memory")
            theme_summaries = update_theme_summaries_from_analysis(analysis, root / "theme_memory")
            actions.append(
                {
                    "type": "information_written",
                    "status": "ok",
                    "analysis_id": analysis.get("analysis_id", ""),
                    "evidence_id": evidence.get("evidence_id", ""),
                    "source_id": source.get("source_id", ""),
                    "path": str(analysis_path),
                    "company_summary_id": getattr(company_summary, "summary_id", "") if company_summary else "",
                    "theme_summary_ids": [str(item.get("summary_id", "")) for item in theme_summaries],
                }
            )
            if should_write_thesis(question, payload) and primary_symbol:
                thesis = upsert_thesis(
                    primary_symbol,
                    why_hold=brief[:1200],
                    path=thesis_registry_path,
                    source_refs=[str(source.get("source_id", "")), str(evidence.get("evidence_id", ""))],
                )
                actions.append(
                    {
                        "type": "thesis_updated",
                        "status": "ok",
                        "symbol": thesis.symbol,
                        "thesis_id": thesis.thesis_id,
                    }
                )

    if should_create_deep_research(question, payload):
        task = build_research_task(
            question=deep_research_question(question, action_sources),
            target_type=str(payload.get("target_type") or ("company" if primary_symbol else "portfolio")),
            symbol=primary_symbol,
            sector=str(payload.get("sector") or (sector_tags[0] if sector_tags else "")),
            priority=str(payload.get("priority") or "high"),
            related_symbols=related_symbols,
            research_mode="deep_research",
            deep_research_brief=deep_research_brief(question, action_sources),
        )
        task_path = write_research_task(task, root / "research_tasks")
        run = build_deep_research_run(task, operator=str(payload.get("operator") or "computer_use_gpt_deep_research"))
        run_path = write_deep_research_run(run, root / "deep_research_runs")
        package_paths = write_operator_package(
            run,
            root / "deep_research_operator_packages",
            api_base=str(payload.get("api_base") or "http://127.0.0.1:8090"),
        )
        actions.append(
            {
                "type": "deep_research_run_created",
                "status": "instructions_ready",
                "task_id": task.get("task_id", ""),
                "run_id": run.get("run_id", ""),
                "task_path": str(task_path),
                "run_path": str(run_path),
                "operator_package_paths": package_paths,
                "operator": run.get("operator", ""),
            }
        )
        if should_submit_deep_research(question, payload):
            operator_result = run_web_gpt_deep_research_operator(
                api_base=str(payload.get("api_base") or "http://127.0.0.1:8090"),
                dry_run=payload_bool(payload.get("deep_research_dry_run")),
                wait_for_result=payload_bool(payload.get("deep_research_wait")),
                timeout_seconds=int(payload.get("deep_research_timeout_seconds") or 180),
                chrome_plugin_root=str(payload.get("chrome_plugin_root") or ""),
            )
            actions.append(
                {
                    "type": "deep_research_web_operator_submitted"
                    if operator_result.get("submitted")
                    else "deep_research_web_operator_failed",
                    "status": str(operator_result.get("status") or "unknown"),
                    "run_id": run.get("run_id", ""),
                    "task_id": task.get("task_id", ""),
                    "operator_result": operator_result,
                }
            )

    return {"actions": actions, "sources": action_sources}


def extract_urls(text: str) -> list[str]:
    return [match.rstrip(").]") for match in URL_RE.findall(str(text or ""))]


def should_write_memory(question: str, payload: dict[str, Any]) -> bool:
    lower = str(question or "").lower()
    if payload_bool(payload.get("write_to_thesis")):
        return True
    if "save_to_memory" in payload:
        return payload_bool(payload.get("save_to_memory")) or has_write_intent(lower)
    return has_write_intent(lower)


def should_write_thesis(question: str, payload: dict[str, Any]) -> bool:
    lower = str(question or "").lower()
    if "write_to_thesis" in payload:
        return payload_bool(payload.get("write_to_thesis")) or (
            has_write_intent(lower) and ("thesis" in lower or "投资逻辑" in lower)
        )
    return has_write_intent(lower) and ("thesis" in lower or "投资逻辑" in lower)


def should_create_deep_research(question: str, payload: dict[str, Any]) -> bool:
    lower = str(question or "").lower()
    if "create_deep_research" in payload:
        return payload_bool(payload.get("create_deep_research")) or any(term in lower for term in DEEP_RESEARCH_TERMS)
    return any(term in lower for term in DEEP_RESEARCH_TERMS)


def should_submit_deep_research(question: str, payload: dict[str, Any]) -> bool:
    lower = str(question or "").lower()
    if "submit_deep_research" in payload:
        return payload_bool(payload.get("submit_deep_research"))
    return "提交到 chatgpt" in lower or "submit to chatgpt" in lower


def has_write_intent(lower_question: str) -> bool:
    return any(term in lower_question for term in WRITE_MEMORY_TERMS)


def primary_symbol_from_request(payload: dict[str, Any]) -> str:
    symbol = str(payload.get("primary_symbol") or payload.get("symbol") or "").strip()
    return normalize_symbol(symbol) if symbol else ""


def source_brief(source: dict[str, Any], limit: int = 1800) -> str:
    text = " ".join(
        str(item or "").strip()
        for item in [source.get("title", ""), source.get("content", "") or source.get("raw_content", "")]
        if str(item or "").strip()
    )
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


def deep_research_question(question: str, sources: list[dict[str, Any]]) -> str:
    urls = [str(source.get("url", "")) for source in sources if source.get("url")]
    if urls:
        return f"{question.strip()} 基于这些来源继续做 Deep Research：{', '.join(urls[:3])}"
    return question.strip() or "请对当前组合做进一步 Deep Research。"


def deep_research_brief(question: str, sources: list[dict[str, Any]]) -> str:
    rows = [f"用户问题：{question.strip()}"]
    for source in sources[:3]:
        rows.append(f"来源：{source.get('title') or source.get('url')}\n{source_brief(source, 1200)}")
    return "\n\n".join(rows).strip()


def payload_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in str(value).split(",") if part.strip()]


def payload_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def dedupe_strings(values: list[str]) -> list[str]:
    rows = []
    for value in values:
        text = str(value).strip()
        if text and text not in rows:
            rows.append(text)
    return rows
