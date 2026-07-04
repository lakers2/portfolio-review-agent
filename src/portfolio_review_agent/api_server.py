from __future__ import annotations

import json
import shutil
import subprocess
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlparse

from portfolio_review_agent.action_status import load_action_statuses, update_action_status
from portfolio_review_agent.ai_conversation import build_ai_chat_response
from portfolio_review_agent.ask_agent import (
    AskRuntime,
    ask_chat,
    list_ask_audit,
    list_ask_sessions,
    load_ask_session,
)
from portfolio_review_agent.ask_app import render_ask_app
from portfolio_review_agent.auto_dream import latest_auto_dream, run_auto_dream
from portfolio_review_agent.change_reasons import build_change_reason, load_change_reasons, write_change_reason
from portfolio_review_agent.company_memory import (
    list_company_summaries,
    list_company_summary_versions,
    load_latest_company_summary,
    update_company_summary_from_analysis,
)
from portfolio_review_agent.decision_log import list_decision_entries, log_decision
from portfolio_review_agent.daily_performance import build_daily_performance
from portfolio_review_agent.deep_research_automation import (
    build_deep_research_operator_state,
    claim_next_deep_research_operator_package,
    run_deep_research_automation_once,
)
from portfolio_review_agent.deep_research_runs import (
    build_operator_package,
    build_deep_research_run,
    list_deep_research_runs,
    load_deep_research_run,
    update_deep_research_run_status,
    write_operator_package,
    write_deep_research_run,
)
from portfolio_review_agent.dossier import (
    build_company_dossier,
    build_research_task_dossier,
    build_strategy_idea_dossier,
    build_theme_dossier,
)
from portfolio_review_agent.evidence_queue import list_evidence_items, update_evidence_status, upsert_evidence_item
from portfolio_review_agent.information_import import build_information_analysis, write_information_analysis
from portfolio_review_agent.information_inbox import build_account_information_impact
from portfolio_review_agent.investment_suggestions import (
    build_investment_suggestion,
    build_suggestion_review_groups,
    is_thesis_backlog_review_action,
    is_thesis_backlog_suggestion,
    list_investment_suggestions,
    load_investment_suggestion,
    suggestion_from_information_analysis,
    suggestion_from_review_action,
    suggestion_from_strategy_idea,
    update_investment_suggestion_status,
    write_investment_suggestion,
)
from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.market_data import MarketDataAdapter, MoomooMarketDataAdapter, build_market_data_status
from portfolio_review_agent.models import AccountMode, to_jsonable
from portfolio_review_agent.portfolio_review import (
    build_portfolio_review,
    load_information_analyses,
    summarize_reviews,
    write_review_artifacts,
)
from portfolio_review_agent.research_tasks import (
    build_research_task,
    load_research_task,
    list_research_tasks,
    update_research_task,
    write_research_task,
)
from portfolio_review_agent.research_workflow import build_research_memo
from portfolio_review_agent.review_app import render_review_app
from portfolio_review_agent.risk_policy import load_risk_policy
from portfolio_review_agent.risk_analytics import build_latest_risk_analytics
from portfolio_review_agent.snapshot_sync import sync_portfolio_snapshot
from portfolio_review_agent.source_ingestion import (
    build_source_item,
    build_url_source_item,
    list_source_items,
    source_to_information_analysis,
    write_source_item,
)
from portfolio_review_agent.strategy_ideas import (
    build_strategy_idea,
    decision_needed_queue,
    detect_strategy_conflicts,
    ideas_from_research_memo,
    list_strategy_ideas,
    update_strategy_status,
    write_strategy_idea,
)
from portfolio_review_agent.strategy_portfolio_impact import (
    attach_portfolio_impact_to_strategies,
    load_latest_review_payload,
)
from portfolio_review_agent.theme_memory import (
    list_primary_theme_summaries,
    list_theme_summaries,
    list_theme_summary_versions,
    load_latest_theme_summary,
    update_theme_summaries_from_analysis,
)
from portfolio_review_agent.themes import normalize_theme_tags
from portfolio_review_agent.thesis import load_thesis_registry, mark_thesis_reviewed, upsert_thesis
from portfolio_review_agent.trade_journal import (
    build_trade_journal_entry,
    entry_from_investment_suggestion,
    list_trade_journal_entries,
    load_trade_journal_entry,
    update_trade_journal_status,
    write_trade_journal_entry,
)
from portfolio_review_agent.trade_change_queue import (
    list_trade_change_backlog,
    mark_trade_change_journaled,
    upsert_trade_change_backlog,
)
from portfolio_review_agent.trends import build_review_trends
from portfolio_review_agent.user_memory import build_memory_entry, load_user_memory, upsert_memory_entries
from portfolio_review_agent.x_blogger_tracking import build_x_blogger_tracking


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


class PortfolioReviewApi:
    def __init__(
        self,
        runs_root: str = "runs",
        thesis_registry_path: str = "data/thesis_registry.json",
        risk_policy_path: str = "data/risk_policy.json",
        market_data_adapter: MarketDataAdapter | None = None,
    ) -> None:
        self.runs_root = runs_root
        self.thesis_registry_path = thesis_registry_path
        self.risk_policy_path = risk_policy_path
        self.market_data_adapter = market_data_adapter or MoomooMarketDataAdapter()

    def get(self, path: str) -> tuple[int, dict]:
        if path == "/v1/portfolio-review/health":
            return ok({"status": "ok", "mode": "real_account_readonly", "live_trading": "forbidden"})
        if path == "/v1/portfolio-review/ask/sessions":
            return ok({"sessions": list_ask_sessions(self.runs_root), "live_trading": "forbidden"})
        if path.startswith("/v1/portfolio-review/ask/sessions/"):
            session_id = path.rsplit("/", 1)[-1]
            return ok({"session_id": session_id, "events": load_ask_session(self.runs_root, session_id)})
        if path == "/v1/portfolio-review/ask/audit":
            return ok({"audit": list_ask_audit(self.runs_root), "live_trading": "forbidden"})
        if path == "/v1/portfolio-review/reviews/summary":
            return ok(summarize_reviews(Path(self.runs_root) / "portfolio_reviews"))
        if path.startswith("/v1/portfolio-review/reviews/"):
            review_id = path.rsplit("/", 1)[-1]
            review_path = Path(self.runs_root) / "portfolio_reviews" / review_id / "review.json"
            if not review_path.exists():
                return error(HTTPStatus.NOT_FOUND, "REVIEW_NOT_FOUND", review_id)
            return ok(json.loads(review_path.read_text(encoding="utf-8")))
        if path == "/v1/portfolio-review/thesis":
            theses = load_thesis_registry(self.thesis_registry_path)
            return ok({"theses": [to_jsonable(item) for item in theses.values()]})
        if path == "/v1/portfolio-review/information":
            analyses = load_information_analyses(Path(self.runs_root) / "information_analyses")
            return ok({"analyses": analyses})
        if path == "/v1/portfolio-review/change-reasons":
            return ok({"change_reasons": load_change_reasons(Path(self.runs_root) / "change_reasons")})
        if path == "/v1/portfolio-review/evidence":
            return ok({"evidence": list_evidence_items(Path(self.runs_root) / "evidence_queue")})
        if path == "/v1/portfolio-review/action-statuses":
            return ok({"action_statuses": load_action_statuses(Path(self.runs_root) / "action_statuses")})
        if path == "/v1/portfolio-review/research-tasks":
            return ok({"research_tasks": list_research_tasks(Path(self.runs_root) / "research_tasks")})
        if path == "/v1/portfolio-review/deep-research-runs":
            return ok({"deep_research_runs": list_deep_research_runs(Path(self.runs_root) / "deep_research_runs")})
        if path == "/v1/portfolio-review/deep-research-automation/operator-state":
            return ok({"deep_research_operator_state": build_deep_research_operator_state(self.runs_root)})
        if path.startswith("/v1/portfolio-review/deep-research-runs/"):
            run_id = path.rsplit("/", 1)[-1]
            run = load_deep_research_run(run_id, Path(self.runs_root) / "deep_research_runs")
            if not run:
                return error(HTTPStatus.NOT_FOUND, "DEEP_RESEARCH_RUN_NOT_FOUND", run_id)
            return ok({"deep_research_run": run, "operator_package": build_operator_package(run)})
        if path == "/v1/portfolio-review/strategy-ideas":
            ideas = list_strategy_ideas(Path(self.runs_root) / "strategy_ideas")
            review = load_latest_review_payload(self.runs_root)
            ideas_with_impact = attach_portfolio_impact_to_strategies(ideas, review)
            return ok(
                {
                    "strategy_ideas": ideas_with_impact,
                    "conflicts": detect_strategy_conflicts(ideas_with_impact),
                    "decision_needed": decision_needed_queue(ideas_with_impact),
                }
            )
        if path == "/v1/portfolio-review/investment-suggestions":
            suggestions = [
                suggestion
                for suggestion in list_investment_suggestions(Path(self.runs_root) / "investment_suggestions")
                if not is_thesis_backlog_suggestion(suggestion)
            ]
            review = load_latest_review_payload(self.runs_root)
            return ok(
                {
                    "investment_suggestions": suggestions,
                    "suggestion_groups": build_suggestion_review_groups(suggestions, review.get("positions", [])),
                }
            )
        if path.startswith("/v1/portfolio-review/investment-suggestions/"):
            suggestion_id = path.rsplit("/", 1)[-1]
            suggestion = load_investment_suggestion(
                suggestion_id,
                Path(self.runs_root) / "investment_suggestions",
            )
            if not suggestion:
                return error(HTTPStatus.NOT_FOUND, "SUGGESTION_NOT_FOUND", suggestion_id)
            return ok(
                {
                    "investment_suggestion": suggestion,
                    "trace": build_investment_suggestion_trace(suggestion, self.runs_root),
                }
            )
        if path == "/v1/portfolio-review/trade-journal":
            return ok({"trade_journal": list_trade_journal_entries(Path(self.runs_root) / "trade_journal")})
        if path == "/v1/portfolio-review/trade-change-backlog":
            return ok({"trade_change_backlog": list_trade_change_backlog(Path(self.runs_root) / "trade_change_queue")})
        if path.startswith("/v1/portfolio-review/trade-journal/"):
            journal_id = path.rsplit("/", 1)[-1]
            entry = load_trade_journal_entry(journal_id, Path(self.runs_root) / "trade_journal")
            if not entry:
                return error(HTTPStatus.NOT_FOUND, "TRADE_JOURNAL_NOT_FOUND", journal_id)
            return ok({"trade_journal_entry": entry})
        if path == "/v1/portfolio-review/strategy-conflicts":
            ideas = list_strategy_ideas(Path(self.runs_root) / "strategy_ideas")
            return ok({"conflicts": detect_strategy_conflicts(ideas)})
        if path == "/v1/portfolio-review/decision-needed":
            ideas = list_strategy_ideas(Path(self.runs_root) / "strategy_ideas")
            review = load_latest_review_payload(self.runs_root)
            return ok({"decision_needed": decision_needed_queue(attach_portfolio_impact_to_strategies(ideas, review))})
        if path == "/v1/portfolio-review/decision-log":
            return ok({"decision_log": list_decision_entries(Path(self.runs_root) / "decision_log")})
        if path == "/v1/portfolio-review/review-completions":
            completions = [
                item
                for item in list_decision_entries(Path(self.runs_root) / "decision_log")
                if item.get("entity_type") == "portfolio_review" and item.get("decision") == "completed"
            ]
            return ok({"review_completions": completions})
        if path == "/v1/portfolio-review/trends":
            return ok({"trends": build_review_trends(Path(self.runs_root) / "portfolio_reviews")})
        if path == "/v1/portfolio-review/daily-performance":
            return ok({"daily_performance": build_daily_performance(self.runs_root)})
        if path == "/v1/portfolio-review/risk-analytics":
            return ok({"risk_analytics": build_latest_risk_analytics(Path(self.runs_root) / "portfolio_reviews")})
        if path == "/v1/portfolio-review/user-memory":
            return ok({"user_memory": load_user_memory(Path(self.runs_root) / "user_memory")})
        if path == "/v1/portfolio-review/auto-dream":
            return ok({"auto_dream": latest_auto_dream(Path(self.runs_root) / "auto_dream")})
        if path == "/v1/portfolio-review/market-data/status":
            return ok({"market_data": build_market_data_status(self.market_data_adapter)})
        if path == "/v1/portfolio-review/sources":
            return ok({"sources": list_source_items(Path(self.runs_root) / "sources")})
        if path == "/v1/portfolio-review/x-bloggers":
            return ok({"x_blogger_tracking": build_x_blogger_tracking(self.runs_root)})
        if path == "/v1/portfolio-review/company-summaries":
            return ok({"company_summaries": list_company_summaries(Path(self.runs_root) / "company_memory")})
        if path.startswith("/v1/portfolio-review/dossiers/company/"):
            symbol = path.rsplit("/", 1)[-1]
            dossier = build_company_dossier(symbol, self.runs_root)
            if not dossier.get("latest"):
                return error(HTTPStatus.NOT_FOUND, "COMPANY_DOSSIER_NOT_FOUND", symbol)
            return ok({"dossier": dossier})
        if path.startswith("/v1/portfolio-review/dossiers/theme/"):
            theme = unquote(path.rsplit("/", 1)[-1])
            dossier = build_theme_dossier(theme, self.runs_root)
            if not dossier.get("latest"):
                return error(HTTPStatus.NOT_FOUND, "THEME_DOSSIER_NOT_FOUND", theme)
            return ok({"dossier": dossier})
        if path.startswith("/v1/portfolio-review/dossiers/research-task/"):
            task_id = path.rsplit("/", 1)[-1]
            dossier = build_research_task_dossier(task_id, self.runs_root)
            if not dossier:
                return error(HTTPStatus.NOT_FOUND, "RESEARCH_TASK_DOSSIER_NOT_FOUND", task_id)
            return ok({"dossier": dossier})
        if path.startswith("/v1/portfolio-review/dossiers/strategy-idea/"):
            strategy_id = path.rsplit("/", 1)[-1]
            dossier = build_strategy_idea_dossier(strategy_id, self.runs_root)
            if not dossier:
                return error(HTTPStatus.NOT_FOUND, "STRATEGY_IDEA_DOSSIER_NOT_FOUND", strategy_id)
            return ok({"dossier": dossier})
        if path == "/v1/portfolio-review/themes":
            theme_root = Path(self.runs_root) / "theme_memory"
            primary_themes = list_primary_theme_summaries(theme_root)
            return ok(
                {
                    "theme_summaries": list_theme_summaries(theme_root),
                    "primary_theme_summaries": filter_primary_industry_themes(primary_themes, Path(self.runs_root)),
                }
            )
        if path.startswith("/v1/portfolio-review/themes/"):
            theme = unquote(path.rsplit("/", 1)[-1])
            latest = load_latest_theme_summary(theme, Path(self.runs_root) / "theme_memory")
            if not latest:
                return error(HTTPStatus.NOT_FOUND, "THEME_SUMMARY_NOT_FOUND", theme)
            return ok(
                {
                    "latest": latest,
                    "versions": list_theme_summary_versions(theme, Path(self.runs_root) / "theme_memory"),
                }
            )
        if path.startswith("/v1/portfolio-review/company-summaries/"):
            symbol = path.rsplit("/", 1)[-1]
            latest = load_latest_company_summary(symbol, Path(self.runs_root) / "company_memory")
            if not latest:
                return error(HTTPStatus.NOT_FOUND, "COMPANY_SUMMARY_NOT_FOUND", symbol)
            return ok(
                {
                    "latest": to_jsonable(latest),
                    "versions": list_company_summary_versions(symbol, Path(self.runs_root) / "company_memory"),
                }
            )
        if path.startswith("/v1/portfolio-review/thesis/"):
            symbol = path.rsplit("/", 1)[-1].upper()
            normalized = symbol if symbol.startswith("US.") else f"US.{symbol}"
            record = load_thesis_registry(self.thesis_registry_path).get(normalized)
            if not record:
                return error(HTTPStatus.NOT_FOUND, "THESIS_NOT_FOUND", normalized)
            return ok(to_jsonable(record))
        return error(HTTPStatus.NOT_FOUND, "NOT_FOUND", path)

    def post(self, path: str, payload: dict) -> tuple[int, dict]:
        if path == "/v1/portfolio-review/ask/chat":
            message = str(payload.get("message", "")).strip()
            if not message:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_ASK_MESSAGE", "message is required")
            runtime = AskRuntime(
                runs_root=self.runs_root,
                thesis_registry_path=self.thesis_registry_path,
                risk_policy_path=self.risk_policy_path,
            )
            return ok(
                ask_chat(
                    message,
                    runtime=runtime,
                    mode=str(payload.get("mode", "qa")),
                    permission_mode=str(payload.get("permission_mode", "yolo")),
                    session_id=str(payload.get("session_id") or "") or None,
                    company=str(payload.get("company", "")),
                )
            )
        if path == "/v1/portfolio-review/discussion/open-chrome":
            prompt = str(payload.get("prompt", ""))
            if not prompt.strip():
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DISCUSSION_PROMPT", "prompt is required")
            return ok(
                {
                    "discussion": open_discussion_context_in_chrome(
                        prompt,
                        url=str(payload.get("url", "https://chatgpt.com/")),
                    )
                }
            )
        if path == "/v1/portfolio-review/reviews/run":
            account_mode = AccountMode(str(payload.get("account_mode", AccountMode.REAL_READONLY_MOOMOO.value)))
            sync = sync_portfolio_snapshot(
                broker=str(payload.get("broker", "moomoo")),
                account_mode=account_mode,
                host=str(payload.get("host", "127.0.0.1")),
                port=int(payload.get("port", 11111)),
                security_firm=str(payload.get("security_firm", "NONE")),
                account_id=str(payload.get("account_id", "")),
                write_ledger=True,
                runs_root=self.runs_root,
            )
            information_root = payload.get("information_root")
            analyses = (
                load_information_analyses(information_root or Path(self.runs_root) / "information_analyses")
                if payload.get("include_information_trades", False)
                else []
            )
            review = build_portfolio_review(
                sync["snapshot"],
                review_type=str(payload.get("review_type", "daily")),
                thesis_registry=load_thesis_registry(payload.get("thesis_registry", self.thesis_registry_path)),
                information_analyses=analyses,
                previous_review=load_latest_review(Path(self.runs_root) / "portfolio_reviews"),
                change_reasons=load_change_reasons(Path(self.runs_root) / "change_reasons"),
                risk_policy=load_risk_policy(payload.get("risk_policy_path", self.risk_policy_path)),
            )
            artifacts = write_review_artifacts(review, Path(self.runs_root) / "portfolio_reviews")
            JsonStore(self.runs_root).write_json("portfolio_reviews/latest.json", review)
            trade_change_backlog = upsert_trade_change_backlog(
                review.position_changes,
                review.review_id,
                Path(self.runs_root) / "trade_change_queue",
            )
            investment_suggestion_paths = []
            for action in review.suggested_actions:
                if is_thesis_backlog_review_action(action):
                    continue
                suggestion = suggestion_from_review_action(action, review_id=review.review_id)
                investment_suggestion_paths.append(
                    str(write_investment_suggestion(suggestion, Path(self.runs_root) / "investment_suggestions"))
                )
            return ok(
                {
                    "review": to_jsonable(review),
                    "artifacts": artifacts,
                    "trade_change_backlog": trade_change_backlog,
                    "investment_suggestion_paths": investment_suggestion_paths,
                }
            )
        if path == "/v1/portfolio-review/user-memory":
            try:
                entry = build_memory_entry(
                    category=str(payload.get("category", "focus_area")),
                    text=str(payload.get("text", "")),
                    source_type=str(payload.get("source_type", "manual")),
                    source_ref=str(payload.get("source_ref", "")),
                    evidence=str(payload.get("evidence", "")),
                    confidence=str(payload.get("confidence", "medium")),
                    strength=float(payload.get("strength", 1.0)),
                    tags=payload_list(payload.get("tags") or payload.get("tag")) or [],
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_USER_MEMORY", str(exc))
            memory = upsert_memory_entries([entry], Path(self.runs_root) / "user_memory")
            return ok({"user_memory": memory})
        if path == "/v1/portfolio-review/auto-dream/run":
            return ok(
                {
                    "auto_dream": run_auto_dream(
                        self.runs_root,
                        force=payload_bool(payload, "force", False),
                        run_date=str(payload.get("run_date", "")),
                    )
                }
            )
        if path == "/v1/portfolio-review/information/inbox":
            if not (payload.get("content") or payload.get("title") or payload.get("url")):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_INFORMATION_INBOX", "content/title/url is required")
            source_type = str(payload.get("source_type", "incoming_information"))
            tags = payload_list(payload.get("tags") or payload.get("tag")) or []
            if payload.get("fetch_url", bool(payload.get("url") and not payload.get("content"))) and payload.get("url"):
                source = build_url_source_item(
                    url=str(payload["url"]),
                    source_type=source_type,
                    title=str(payload.get("title", "")),
                    author=str(payload.get("author", "")),
                    published_at=str(payload.get("published_at", "")),
                    tags=tags,
                )
                if payload.get("content"):
                    source["manual_note"] = str(payload.get("content", ""))
            else:
                source = build_source_item(
                    source_type=source_type,
                    title=str(payload.get("title", "")),
                    url=str(payload.get("url", "")),
                    content=str(payload.get("content", "")),
                    author=str(payload.get("author", "")),
                    published_at=str(payload.get("published_at", "")),
                    tags=tags,
                )
            source_path = write_source_item(source, Path(self.runs_root) / "sources")
            latest_review = load_latest_review_payload(self.runs_root)
            account_impact = build_account_information_impact(source, latest_review)
            sector_tags = normalize_theme_tags(payload_list(payload.get("sector_tags") or payload.get("sector_tag")) or [])
            for theme in normalize_theme_tags(list(account_impact.get("matched_themes", []))):
                if theme not in sector_tags:
                    sector_tags.append(theme)
            primary_symbol = str(payload.get("primary_symbol") or account_impact.get("primary_symbol") or "")
            related_symbols = payload_list(payload.get("related_symbols") or payload.get("related_symbol"))
            if related_symbols is None:
                related_symbols = list(account_impact.get("related_symbols", []))
            promote_to_memory = payload_bool(payload, "promote_to_memory", False)
            promote_to_company_memory = payload_bool(payload, "promote_to_company_memory", promote_to_memory)
            promote_to_theme_memory = payload_bool(payload, "promote_to_theme_memory", promote_to_memory)
            analysis = source_to_information_analysis(
                source,
                primary_symbol=primary_symbol,
                related_symbols=related_symbols,
                sector_tags=sector_tags or normalize_theme_tags(tags),
                impact_direction=str(payload.get("impact_direction", "neutral")),
                confidence=str(payload.get("confidence", "unknown")),
            )
            analysis["account_impact"] = account_impact
            analysis["memory_policy"] = {
                "source_layer": "external_information_inbox",
                "memory_status": "promoted" if promote_to_company_memory or promote_to_theme_memory else "not_promoted",
                "promote_to_company_memory": promote_to_company_memory,
                "promote_to_theme_memory": promote_to_theme_memory,
            }
            analysis_path = write_information_analysis(analysis, Path(self.runs_root) / "information_analyses")
            evidence = upsert_evidence_item(analysis, Path(self.runs_root) / "evidence_queue")
            company_summary = None
            theme_summaries = []
            if promote_to_company_memory:
                company_summary = update_company_summary_from_analysis(analysis, Path(self.runs_root) / "company_memory")
            if promote_to_theme_memory:
                theme_summaries = update_theme_summaries_from_analysis(analysis, Path(self.runs_root) / "theme_memory")
            investment_suggestion = suggestion_from_information_analysis(
                analysis,
                evidence=evidence,
                company_summary=to_jsonable(company_summary) if company_summary else None,
                theme_summaries=theme_summaries,
            )
            if account_impact.get("summary"):
                investment_suggestion["account_impact"] = account_impact
                investment_suggestion["rationale"] = (
                    f"{investment_suggestion.get('rationale', '')}\n\nAccount impact: {account_impact['summary']}"
                ).strip()
            suggestion_path = write_investment_suggestion(
                investment_suggestion,
                Path(self.runs_root) / "investment_suggestions",
            )
            return ok(
                {
                    "source": source,
                    "source_path": str(source_path),
                    "analysis": analysis,
                    "analysis_path": str(analysis_path),
                    "account_impact": account_impact,
                    "evidence": evidence,
                    "company_summary": to_jsonable(company_summary) if company_summary else None,
                    "theme_summaries": theme_summaries,
                    "investment_suggestion": investment_suggestion,
                    "investment_suggestion_path": str(suggestion_path),
                }
            )
        if path == "/v1/portfolio-review/reviews/complete":
            if not payload.get("review_id"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_REVIEW_COMPLETION", "review_id is required")
            review_id = str(payload["review_id"])
            review_path = Path(self.runs_root) / "portfolio_reviews" / review_id / "review.json"
            if not review_path.exists():
                return error(HTTPStatus.NOT_FOUND, "REVIEW_NOT_FOUND", review_id)
            review = json.loads(review_path.read_text(encoding="utf-8"))
            refs = payload_list(payload.get("acknowledged_refs") or payload.get("acknowledged_ref")) or []
            if not refs:
                refs = [item.get("action_id", "") for item in review.get("suggested_actions", []) if item.get("action_id")]
                refs.extend(item.get("name", "") for item in review.get("risk_checks", []) if item.get("status") in {"WARN", "FAIL"})
            completion = log_decision(
                Path(self.runs_root) / "decision_log",
                "portfolio_review",
                review_id,
                "completed",
                note=str(payload.get("note", "")),
                refs=refs,
            )
            return ok({"review_completion": completion})
        if path == "/v1/portfolio-review/ai-chat":
            if not payload.get("question"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_AI_CHAT", "question is required")
            try:
                return ok({"ai_chat": build_ai_chat_response(str(payload["question"]), self.runs_root)})
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_AI_CHAT", str(exc))
        if path == "/v1/portfolio-review/market-data/quote":
            if not payload.get("symbol"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_MARKET_DATA_REQUEST", "symbol is required")
            return ok({"quote": self.market_data_adapter.get_quote(str(payload["symbol"]))})
        if path == "/v1/portfolio-review/market-data/options":
            if not payload.get("symbol"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_MARKET_DATA_REQUEST", "symbol is required")
            return ok(
                {
                    "option_chain": self.market_data_adapter.get_option_chain(
                        str(payload["symbol"]),
                        expiry=str(payload.get("expiry", "")),
                        option_type=str(payload.get("option_type", "ALL")),
                    )
                }
            )
        if path == "/v1/portfolio-review/thesis":
            if not payload.get("symbol") or not payload.get("why_hold"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_THESIS", "symbol and why_hold are required")
            record = upsert_thesis(
                str(payload["symbol"]),
                why_hold=str(payload["why_hold"]),
                path=self.thesis_registry_path,
                role=str(payload.get("role", "unspecified")),
                time_horizon=str(payload.get("time_horizon", "")),
                business_story=str(payload.get("business_story", "")),
                status=str(payload.get("status", "active")),
                base_case=payload_list(payload.get("base_case")),
                bear_case=payload_list(payload.get("bear_case")),
                invalidation=payload_list(payload.get("invalidation")),
                review_frequency=str(payload.get("review_frequency", "")),
                source_refs=payload_list(payload.get("source_refs") or payload.get("source_ref")),
            )
            return ok(to_jsonable(record))
        if path == "/v1/portfolio-review/information":
            if not payload.get("summary"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_INFORMATION", "summary is required")
            analysis = build_information_analysis(
                summary=str(payload["summary"]),
                primary_symbol=str(payload.get("primary_symbol", "")),
                related_symbols=payload_list(payload.get("related_symbols") or payload.get("related_symbol")),
                sector_tags=payload_list(payload.get("sector_tags") or payload.get("sector_tag")),
                impact_direction=str(payload.get("impact_direction", "neutral")),
                confidence=str(payload.get("confidence", "unknown")),
                source_type=str(payload.get("source_type", "manual_note")),
                source_ref=str(payload.get("source_ref", "")),
            )
            path = write_information_analysis(analysis, Path(self.runs_root) / "information_analyses")
            evidence = upsert_evidence_item(analysis, Path(self.runs_root) / "evidence_queue")
            company_summary = update_company_summary_from_analysis(analysis, Path(self.runs_root) / "company_memory")
            theme_summaries = update_theme_summaries_from_analysis(analysis, Path(self.runs_root) / "theme_memory")
            investment_suggestion = suggestion_from_information_analysis(
                analysis,
                evidence=evidence,
                company_summary=to_jsonable(company_summary) if company_summary else None,
                theme_summaries=theme_summaries,
            )
            suggestion_path = write_investment_suggestion(
                investment_suggestion,
                Path(self.runs_root) / "investment_suggestions",
            )
            return ok(
                {
                    "analysis": analysis,
                    "path": str(path),
                    "evidence": evidence,
                    "company_summary": to_jsonable(company_summary) if company_summary else None,
                    "theme_summaries": theme_summaries,
                    "investment_suggestion": investment_suggestion,
                    "investment_suggestion_path": str(suggestion_path),
                }
            )
        if path == "/v1/portfolio-review/sources":
            if not payload.get("source_type") or not (payload.get("content") or payload.get("title") or payload.get("url")):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_SOURCE", "source_type and content/title/url are required")
            if payload.get("fetch_url", False) and payload.get("url"):
                source = build_url_source_item(
                    url=str(payload["url"]),
                    source_type=str(payload["source_type"]),
                    title=str(payload.get("title", "")),
                    author=str(payload.get("author", "")),
                    published_at=str(payload.get("published_at", "")),
                    tags=payload_list(payload.get("tags") or payload.get("tag")),
                )
                if payload.get("content"):
                    source["manual_note"] = str(payload.get("content", ""))
            else:
                source = build_source_item(
                    source_type=str(payload["source_type"]),
                    title=str(payload.get("title", "")),
                    url=str(payload.get("url", "")),
                    content=str(payload.get("content", "")),
                    author=str(payload.get("author", "")),
                    published_at=str(payload.get("published_at", "")),
                    tags=payload_list(payload.get("tags") or payload.get("tag")),
                )
            source_path = write_source_item(source, Path(self.runs_root) / "sources")
            analysis_payload = None
            if payload.get("create_information", False) and (source.get("content") or source.get("title")):
                analysis = source_to_information_analysis(
                    source,
                    primary_symbol=str(payload.get("primary_symbol", "")),
                    related_symbols=payload_list(payload.get("related_symbols") or payload.get("related_symbol")),
                    sector_tags=payload_list(
                        payload.get("sector_tags") or payload.get("sector_tag") or payload.get("tags") or payload.get("tag")
                    ),
                    impact_direction=str(payload.get("impact_direction", "neutral")),
                    confidence=str(payload.get("confidence", "unknown")),
                )
                analysis_path = write_information_analysis(analysis, Path(self.runs_root) / "information_analyses")
                evidence = upsert_evidence_item(analysis, Path(self.runs_root) / "evidence_queue")
                company_summary = update_company_summary_from_analysis(analysis, Path(self.runs_root) / "company_memory")
                theme_summaries = update_theme_summaries_from_analysis(analysis, Path(self.runs_root) / "theme_memory")
                investment_suggestion = suggestion_from_information_analysis(
                    analysis,
                    evidence=evidence,
                    company_summary=to_jsonable(company_summary) if company_summary else None,
                    theme_summaries=theme_summaries,
                )
                suggestion_path = write_investment_suggestion(
                    investment_suggestion,
                    Path(self.runs_root) / "investment_suggestions",
                )
                analysis_payload = {
                    "analysis": analysis,
                    "path": str(analysis_path),
                    "evidence": evidence,
                    "company_summary": to_jsonable(company_summary) if company_summary else None,
                    "theme_summaries": theme_summaries,
                    "investment_suggestion": investment_suggestion,
                    "investment_suggestion_path": str(suggestion_path),
                }
            return ok({"source": source, "path": str(source_path), "information": analysis_payload})
        if path == "/v1/portfolio-review/evidence/status":
            if not payload.get("evidence_id") or not payload.get("status"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_EVIDENCE_STATUS", "evidence_id and status are required")
            try:
                item = update_evidence_status(
                    str(payload["evidence_id"]),
                    str(payload["status"]),
                    note=str(payload.get("note", "")),
                    root=Path(self.runs_root) / "evidence_queue",
                )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_EVIDENCE_STATUS", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "evidence",
                str(payload["evidence_id"]),
                str(payload["status"]),
                symbol=str(item.get("symbol", "")),
                note=str(payload.get("note", "")),
            )
            return ok({"evidence": item})
        if path == "/v1/portfolio-review/evidence/promote":
            evidence_id = str(payload.get("evidence_id") or payload.get("analysis_id") or "")
            if not evidence_id:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_EVIDENCE_PROMOTION", "evidence_id is required")
            analysis_path = Path(self.runs_root) / "information_analyses" / evidence_id / "analysis.json"
            if not analysis_path.exists():
                return error(HTTPStatus.NOT_FOUND, "INFORMATION_ANALYSIS_NOT_FOUND", evidence_id)
            try:
                analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_INFORMATION_ANALYSIS", str(exc))

            promote_company = payload_bool(payload, "promote_company", True)
            promote_theme = payload_bool(payload, "promote_theme", True)
            company_summary = None
            theme_summaries = []
            if promote_company:
                company_summary = update_company_summary_from_analysis(analysis, Path(self.runs_root) / "company_memory")
            if promote_theme:
                theme_summaries = update_theme_summaries_from_analysis(analysis, Path(self.runs_root) / "theme_memory")
            analysis["memory_policy"] = {
                **dict(analysis.get("memory_policy") or {}),
                "memory_status": "promoted" if promote_company or promote_theme else "not_promoted",
                "promote_to_company_memory": promote_company,
                "promote_to_theme_memory": promote_theme,
            }
            write_information_analysis(analysis, Path(self.runs_root) / "information_analyses")
            note = str(payload.get("note", "Promoted to memory."))
            try:
                evidence = update_evidence_status(
                    evidence_id,
                    "accepted",
                    note=note,
                    root=Path(self.runs_root) / "evidence_queue",
                )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_EVIDENCE_PROMOTION", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "evidence",
                evidence_id,
                "promoted_to_memory",
                symbol=str(evidence.get("symbol", "")),
                note=note,
            )
            return ok(
                {
                    "analysis": analysis,
                    "evidence": evidence,
                    "company_summary": to_jsonable(company_summary) if company_summary else None,
                    "theme_summaries": theme_summaries,
                }
            )
        if path == "/v1/portfolio-review/action-statuses":
            if not payload.get("action_id") or not payload.get("status"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_ACTION_STATUS", "action_id and status are required")
            try:
                item = update_action_status(
                    str(payload["action_id"]),
                    str(payload["status"]),
                    symbol=str(payload.get("symbol", "")),
                    note=str(payload.get("note", "")),
                    root=Path(self.runs_root) / "action_statuses",
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_ACTION_STATUS", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "action",
                str(payload["action_id"]),
                str(payload["status"]),
                symbol=str(payload.get("symbol", "")),
                note=str(payload.get("note", "")),
            )
            return ok({"action_status": item})
        if path == "/v1/portfolio-review/research-tasks":
            if not payload.get("question"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK", "question is required")
            try:
                task = build_research_task(
                    question=str(payload["question"]),
                    target_type=str(payload.get("target_type", "company")),
                    symbol=str(payload.get("symbol", "")),
                    sector=str(payload.get("sector", "")),
                    priority=str(payload.get("priority", "medium")),
                    related_symbols=payload_list(payload.get("related_symbols") or payload.get("related_symbol")),
                    research_mode=str(payload.get("research_mode", "local")),
                    deep_research_brief=str(payload.get("deep_research_brief", "")),
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK", str(exc))
            task_path = write_research_task(task, Path(self.runs_root) / "research_tasks")
            return ok({"research_task": task, "path": str(task_path)})
        if path == "/v1/portfolio-review/deep-research-automation/run-once":
            cycle = run_deep_research_automation_once(
                runs_root=self.runs_root,
                thesis_registry_path=self.thesis_registry_path,
                api_base=str(payload.get("api_base", "http://127.0.0.1:8090")),
                create_missing_runs=not bool(payload.get("no_create_runs", False)),
                process_inbox=not bool(payload.get("no_process_inbox", False)),
            )
            return ok({"deep_research_automation": cycle})
        if path == "/v1/portfolio-review/deep-research-automation/claim-next":
            claimed = claim_next_deep_research_operator_package(
                runs_root=self.runs_root,
                api_base=str(payload.get("api_base", "http://127.0.0.1:8090")),
                create_missing_runs=not bool(payload.get("no_create_runs", False)),
            )
            return ok({"deep_research_operator_claim": claimed})
        if path == "/v1/portfolio-review/research-tasks/deep-research-runs":
            if not payload.get("task_id"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RUN", "task_id is required")
            task = load_research_task(str(payload["task_id"]), Path(self.runs_root) / "research_tasks")
            if not task:
                return error(HTTPStatus.NOT_FOUND, "RESEARCH_TASK_NOT_FOUND", str(payload["task_id"]))
            try:
                run = build_deep_research_run(
                    task,
                    operator=str(payload.get("operator", "computer_use_gpt_deep_research")),
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RUN", str(exc))
            run_path = write_deep_research_run(run, Path(self.runs_root) / "deep_research_runs")
            package_paths = write_operator_package(
                run,
                Path(self.runs_root) / "deep_research_operator_packages",
            )
            log_decision(
                Path(self.runs_root) / "decision_log",
                "deep_research_run",
                str(run["run_id"]),
                "instructions_ready",
                symbol=str(task.get("symbol", "")),
                note=f"Deep Research run created for task {task['task_id']}.",
                refs=[str(task["task_id"])],
            )
            return ok({"deep_research_run": run, "path": str(run_path), "operator_package_paths": package_paths})
        if path == "/v1/portfolio-review/deep-research-runs/export-package":
            if not payload.get("run_id"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RUN", "run_id is required")
            run = load_deep_research_run(str(payload["run_id"]), Path(self.runs_root) / "deep_research_runs")
            if not run:
                return error(HTTPStatus.NOT_FOUND, "DEEP_RESEARCH_RUN_NOT_FOUND", str(payload["run_id"]))
            package_paths = write_operator_package(
                run,
                Path(self.runs_root) / "deep_research_operator_packages",
                api_base=str(payload.get("api_base", "http://127.0.0.1:8090")),
            )
            return ok({"deep_research_run": run, "operator_package_paths": package_paths})
        if path == "/v1/portfolio-review/deep-research-runs/status":
            if not payload.get("run_id") or not payload.get("status"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RUN", "run_id and status are required")
            try:
                web_submission = None
                if str(payload.get("status", "")) == "web_submitted":
                    web_submission = {
                        "conversation_url": str(payload.get("conversation_url", "")),
                        "submitted_at": str(payload.get("submitted_at", "")),
                        "browser_operator": str(payload.get("browser_operator", "web_gpt_deep_research")),
                        "prompt_sha256": str(payload.get("prompt_sha256", "")),
                    }
                run = update_deep_research_run_status(
                    str(payload["run_id"]),
                    str(payload["status"]),
                    note=str(payload.get("note", "")),
                    root=Path(self.runs_root) / "deep_research_runs",
                    web_submission=web_submission,
                )
                task_status = {
                    "external_running": "in_progress",
                    "web_submitted": "in_progress",
                    "results_ingested": "completed",
                    "failed": "deferred",
                    "cancelled": "cancelled",
                }.get(str(payload["status"]))
                if task_status and str(run.get("task_id", "")):
                    update_research_task(
                        str(run["task_id"]),
                        task_status,
                        root=Path(self.runs_root) / "research_tasks",
                    )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RUN", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "deep_research_run",
                str(payload["run_id"]),
                str(payload["status"]),
                note=str(payload.get("note", "")),
                refs=[str(run.get("task_id", ""))],
            )
            return ok({"deep_research_run": run})
        if path == "/v1/portfolio-review/research-tasks/status":
            if not payload.get("task_id") or not payload.get("status"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK", "task_id and status are required")
            try:
                task = update_research_task(
                    str(payload["task_id"]),
                    str(payload["status"]),
                    memo=payload.get("memo"),
                    root=Path(self.runs_root) / "research_tasks",
                )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK", str(exc))
            strategy_paths = []
            for idea in ideas_from_research_memo(task):
                strategy_paths.append(str(write_strategy_idea(idea, Path(self.runs_root) / "strategy_ideas")))
                write_investment_suggestion(
                    suggestion_from_strategy_idea(idea, source="research_memo"),
                    Path(self.runs_root) / "investment_suggestions",
                )
            log_decision(
                Path(self.runs_root) / "decision_log",
                "research_task",
                str(payload["task_id"]),
                str(payload["status"]),
                symbol=str(task.get("symbol", "")),
                note="Research task status updated.",
            )
            return ok({"research_task": task, "strategy_paths": strategy_paths})
        if path == "/v1/portfolio-review/research-tasks/deep-research-results":
            if not payload.get("task_id"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RESULT", "task_id is required")
            task = load_research_task(str(payload["task_id"]), Path(self.runs_root) / "research_tasks")
            if not task:
                return error(HTTPStatus.NOT_FOUND, "RESEARCH_TASK_NOT_FOUND", str(payload["task_id"]))
            if str(task.get("research_mode", "local")) != "deep_research":
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DEEP_RESEARCH_RESULT", "task is not a deep_research task")
            run = {}
            if payload.get("run_id"):
                run = load_deep_research_run(str(payload["run_id"]), Path(self.runs_root) / "deep_research_runs")
                if not run:
                    return error(HTTPStatus.NOT_FOUND, "DEEP_RESEARCH_RUN_NOT_FOUND", str(payload["run_id"]))
                if str(run.get("task_id", "")) != str(task["task_id"]):
                    return error(
                        HTTPStatus.BAD_REQUEST,
                        "INVALID_DEEP_RESEARCH_RESULT",
                        "run_id does not belong to task_id",
                    )
            source_payloads = deep_research_result_sources(task, payload)
            if not source_payloads:
                return error(
                    HTTPStatus.BAD_REQUEST,
                    "INVALID_DEEP_RESEARCH_RESULT",
                    "summary, conclusion, or sources are required",
                )
            status, result = self.post(
                "/v1/portfolio-review/research-tasks/add-sources",
                {
                    "task_id": str(task["task_id"]),
                    "sources": source_payloads,
                    "impact_direction": str(payload.get("impact_direction", "neutral")),
                    "confidence": str(payload.get("confidence", "unknown")),
                },
            )
            if status != 200:
                return status, result
            updated_task = result["research_task"]
            package = dict(updated_task.get("deep_research_package") or {})
            package["status"] = "results_ingested"
            package["ingested_at"] = str(updated_task.get("updated_at", ""))
            package["result_source_count"] = len(result.get("source_results", []))
            package["external_result_status"] = str(payload.get("status", "completed"))
            updated_task["deep_research_package"] = package
            write_research_task(updated_task, Path(self.runs_root) / "research_tasks")
            result["research_task"] = updated_task
            if run:
                source_results = result.get("source_results", [])
                result_refs = []
                for item in source_results:
                    evidence = item.get("evidence") or {}
                    suggestion = item.get("investment_suggestion") or {}
                    if evidence.get("evidence_id"):
                        result_refs.append(str(evidence["evidence_id"]))
                    if suggestion.get("suggestion_id"):
                        result_refs.append(str(suggestion["suggestion_id"]))
                result["deep_research_run"] = update_deep_research_run_status(
                    str(run["run_id"]),
                    "results_ingested",
                    note=f"{len(source_results)} deep research result source(s) ingested.",
                    root=Path(self.runs_root) / "deep_research_runs",
                    result_source_count=len(source_results),
                    result_suggestion_count=len(
                        [item for item in source_results if item.get("investment_suggestion")]
                    ),
                    result_refs=result_refs,
                )
            log_decision(
                Path(self.runs_root) / "decision_log",
                "research_task",
                str(task["task_id"]),
                "deep_research_results_ingested",
                symbol=str(task.get("symbol", "")),
                note=f"{len(result.get('source_results', []))} deep research result source(s) ingested.",
            )
            return ok(result)
        if path == "/v1/portfolio-review/research-tasks/add-sources":
            if not payload.get("task_id"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK_SOURCE", "task_id is required")
            task = load_research_task(str(payload["task_id"]), Path(self.runs_root) / "research_tasks")
            if not task:
                return error(HTTPStatus.NOT_FOUND, "RESEARCH_TASK_NOT_FOUND", str(payload["task_id"]))
            source_payloads = payload.get("sources")
            if source_payloads is None:
                source_payloads = [payload]
            if not isinstance(source_payloads, list) or not source_payloads:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK_SOURCE", "sources must be a non-empty list")

            source_results = []
            for raw_source_payload in source_payloads:
                if not isinstance(raw_source_payload, dict):
                    return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK_SOURCE", "each source must be an object")
                source_payload = {**payload, **raw_source_payload}
                source_type = str(source_payload.get("source_type") or "research_source")
                content = str(source_payload.get("content", ""))
                title = str(source_payload.get("title", ""))
                url = str(source_payload.get("url", ""))
                if not (content or title or url):
                    return error(
                        HTTPStatus.BAD_REQUEST,
                        "INVALID_RESEARCH_TASK_SOURCE",
                        "each source requires content, title, or url",
                    )
                tags = payload_list(source_payload.get("tags") or source_payload.get("tag")) or []
                sector = str(task.get("sector") or "")
                if sector and sector not in tags:
                    tags.append(sector)
                fetch_url = bool(source_payload.get("fetch_url", bool(url and not content)))
                if fetch_url and url:
                    source = build_url_source_item(
                        url=url,
                        source_type=source_type,
                        title=title,
                        author=str(source_payload.get("author", "")),
                        published_at=str(source_payload.get("published_at", "")),
                        tags=tags,
                    )
                    if content:
                        source["manual_note"] = content
                else:
                    source = build_source_item(
                        source_type=source_type,
                        title=title,
                        url=url,
                        content=content,
                        author=str(source_payload.get("author", "")),
                        published_at=str(source_payload.get("published_at", "")),
                        tags=tags,
                    )
                if isinstance(source_payload.get("structured_analysis"), dict):
                    source["structured_analysis"] = source_payload["structured_analysis"]
                source["research_task_id"] = str(task["task_id"])
                source["linked_research_task_ids"] = [str(task["task_id"])]
                source_path = write_source_item(source, Path(self.runs_root) / "sources")

                symbols = [str(symbol) for symbol in task.get("symbols", []) if str(symbol)]
                primary_symbol = str(source_payload.get("primary_symbol") or task.get("symbol") or (symbols[0] if symbols else ""))
                related_symbols = payload_list(source_payload.get("related_symbols") or source_payload.get("related_symbol"))
                if related_symbols is None:
                    related_symbols = [symbol for symbol in symbols if symbol != primary_symbol]
                analysis = source_to_information_analysis(
                    source,
                    primary_symbol=primary_symbol,
                    related_symbols=related_symbols,
                    sector_tags=tags,
                    impact_direction=str(source_payload.get("impact_direction") or payload.get("impact_direction") or "neutral"),
                    confidence=str(source_payload.get("confidence") or payload.get("confidence") or "unknown"),
                )
                analysis["research_task_id"] = str(task["task_id"])
                analysis["target_type"] = str(task.get("target_type", ""))
                if isinstance(source_payload.get("structured_analysis"), dict):
                    analysis["structured_analysis"] = source_payload["structured_analysis"]
                analysis_path = write_information_analysis(analysis, Path(self.runs_root) / "information_analyses")
                evidence = upsert_evidence_item(analysis, Path(self.runs_root) / "evidence_queue")
                company_summary = None
                if str(task.get("target_type", "")) not in {"sector", "industry", "theme", "etf"}:
                    company_summary = update_company_summary_from_analysis(analysis, Path(self.runs_root) / "company_memory")
                theme_summaries = update_theme_summaries_from_analysis(analysis, Path(self.runs_root) / "theme_memory")
                create_suggestion = bool(
                    source_payload.get(
                        "create_investment_suggestion",
                        source_type
                        not in {
                            "deep_research_report",
                            "deep_research_attachment",
                            "deep_research_source",
                            "deep_research_full_report",
                            "deep_research_report_markdown",
                        },
                    )
                )
                investment_suggestion = {}
                suggestion_path = ""
                if create_suggestion:
                    investment_suggestion = suggestion_from_information_analysis(
                        analysis,
                        evidence=evidence,
                        company_summary=to_jsonable(company_summary) if company_summary else None,
                        theme_summaries=theme_summaries,
                    )
                    suggestion_path = str(
                        write_investment_suggestion(
                            investment_suggestion,
                            Path(self.runs_root) / "investment_suggestions",
                        )
                    )
                source_results.append(
                    {
                        "source": source,
                        "source_path": str(source_path),
                        "analysis": analysis,
                        "analysis_path": str(analysis_path),
                        "evidence": evidence,
                        "company_summary": to_jsonable(company_summary) if company_summary else None,
                        "theme_summaries": theme_summaries,
                        "investment_suggestion": investment_suggestion,
                        "investment_suggestion_path": suggestion_path,
                    }
                )

            task, strategy_paths = self.run_local_research_task(str(task["task_id"]))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "research_task",
                str(task["task_id"]),
                "sources_added",
                symbol=str(task.get("symbol", "")),
                note=f"{len(source_results)} source(s) added and local memo regenerated.",
                refs=[item["evidence"]["evidence_id"] for item in source_results if item.get("evidence")],
            )
            return ok({"research_task": task, "source_results": source_results, "strategy_paths": strategy_paths})
        if path == "/v1/portfolio-review/research-tasks/run-local":
            if not payload.get("task_id"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_RESEARCH_TASK", "task_id is required")
            task = load_research_task(str(payload["task_id"]), Path(self.runs_root) / "research_tasks")
            if not task:
                return error(HTTPStatus.NOT_FOUND, "RESEARCH_TASK_NOT_FOUND", str(payload["task_id"]))
            task, strategy_paths = self.run_local_research_task(str(payload["task_id"]))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "research_task",
                str(payload["task_id"]),
                "completed",
                symbol=str(task.get("symbol", "")),
                note="Local research memo generated from stored evidence.",
            )
            return ok({"research_task": task, "strategy_paths": strategy_paths})
        if path == "/v1/portfolio-review/strategy-ideas":
            if not payload.get("strategy_type") or not payload.get("thesis"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_STRATEGY_IDEA", "strategy_type and thesis are required")
            try:
                idea = build_strategy_idea(
                    symbol=str(payload.get("symbol", "")),
                    strategy_type=str(payload["strategy_type"]),
                    thesis=str(payload["thesis"]),
                    expected_outcome=str(payload.get("expected_outcome", "")),
                    risk_notes=str(payload.get("risk_notes", "")),
                    source_task_id=str(payload.get("source_task_id", "")),
                    evidence_ids=payload_list(payload.get("evidence_ids") or payload.get("evidence_id")),
                    checklist=payload.get("checklist"),
                    expires_at=str(payload.get("expires_at", "")),
                    target_date=str(payload.get("target_date", "")),
                    target_weight=float(payload["target_weight"]) if payload.get("target_weight") not in {None, ""} else None,
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_STRATEGY_IDEA", str(exc))
            path_written = write_strategy_idea(idea, Path(self.runs_root) / "strategy_ideas")
            suggestion = suggestion_from_strategy_idea(idea, source="strategy_idea")
            suggestion_path = write_investment_suggestion(
                suggestion,
                Path(self.runs_root) / "investment_suggestions",
            )
            return ok(
                {
                    "strategy_idea": idea,
                    "path": str(path_written),
                    "investment_suggestion": suggestion,
                    "suggestion_path": str(suggestion_path),
                }
            )
        if path == "/v1/portfolio-review/strategy-ideas/status":
            if not payload.get("strategy_id") or not payload.get("status"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_STRATEGY_STATUS", "strategy_id and status are required")
            try:
                idea = update_strategy_status(
                    str(payload["strategy_id"]),
                    str(payload["status"]),
                    note=str(payload.get("note", "")),
                    root=Path(self.runs_root) / "strategy_ideas",
                )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_STRATEGY_STATUS", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "strategy_idea",
                str(payload["strategy_id"]),
                str(payload["status"]),
                symbol=str(idea.get("symbol", "")),
                note=str(payload.get("note", "")),
            )
            return ok({"strategy_idea": idea})
        if path == "/v1/portfolio-review/decision-log":
            if not payload.get("entity_type") or not payload.get("entity_id") or not payload.get("decision"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_DECISION", "entity_type, entity_id, and decision are required")
            entry = log_decision(
                Path(self.runs_root) / "decision_log",
                str(payload["entity_type"]),
                str(payload["entity_id"]),
                str(payload["decision"]),
                symbol=str(payload.get("symbol", "")),
                note=str(payload.get("note", "")),
                refs=payload_list(payload.get("refs") or payload.get("ref")),
            )
            return ok({"decision": entry})
        if path == "/v1/portfolio-review/investment-suggestions":
            if not payload.get("suggestion_type") or not payload.get("recommendation"):
                return error(
                    HTTPStatus.BAD_REQUEST,
                    "INVALID_INVESTMENT_SUGGESTION",
                    "suggestion_type and recommendation are required",
                )
            try:
                suggestion = build_investment_suggestion(
                    suggestion_type=str(payload["suggestion_type"]),
                    recommendation=str(payload["recommendation"]),
                    rationale=str(payload.get("rationale", "")),
                    risk=str(payload.get("risk", "")),
                    affected_symbols=payload_list(payload.get("affected_symbols") or payload.get("symbol")) or [],
                    affected_themes=payload_list(payload.get("affected_themes") or payload.get("theme")) or [],
                    source_refs=payload_list(payload.get("source_refs") or payload.get("source_ref")) or [],
                    evidence_ids=payload_list(payload.get("evidence_ids") or payload.get("evidence_id")) or [],
                    linked_company_summary_ids=payload_list(payload.get("linked_company_summary_ids")) or [],
                    linked_theme_summary_ids=payload_list(payload.get("linked_theme_summary_ids")) or [],
                    strategy_idea_ids=payload_list(payload.get("strategy_idea_ids") or payload.get("strategy_idea_id")) or [],
                    research_task_ids=payload_list(payload.get("research_task_ids") or payload.get("research_task_id")) or [],
                    account_scope=str(payload.get("account_scope", "portfolio")),
                    priority=str(payload.get("priority", "medium")),
                    status=str(payload.get("status", "pending_review")),
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_INVESTMENT_SUGGESTION", str(exc))
            suggestion_path = write_investment_suggestion(suggestion, Path(self.runs_root) / "investment_suggestions")
            return ok({"investment_suggestion": suggestion, "path": str(suggestion_path)})
        if path == "/v1/portfolio-review/investment-suggestions/status":
            if not payload.get("suggestion_id") or not payload.get("status"):
                return error(
                    HTTPStatus.BAD_REQUEST,
                    "INVALID_INVESTMENT_SUGGESTION_STATUS",
                    "suggestion_id and status are required",
                )
            try:
                suggestion = update_investment_suggestion_status(
                    str(payload["suggestion_id"]),
                    str(payload["status"]),
                    note=str(payload.get("note", "")),
                    root=Path(self.runs_root) / "investment_suggestions",
                )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_INVESTMENT_SUGGESTION_STATUS", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "investment_suggestion",
                str(payload["suggestion_id"]),
                str(payload["status"]),
                symbol=str((suggestion.get("affected_symbols") or [""])[0]),
                note=str(payload.get("note", "")),
            )
            return ok({"investment_suggestion": suggestion})
        if path == "/v1/portfolio-review/investment-suggestions/convert-to-trade-journal":
            if not payload.get("suggestion_id"):
                return error(
                    HTTPStatus.BAD_REQUEST,
                    "INVALID_SUGGESTION_CONVERSION",
                    "suggestion_id is required",
                )
            suggestion = load_investment_suggestion(
                str(payload["suggestion_id"]),
                Path(self.runs_root) / "investment_suggestions",
            )
            if not suggestion:
                return error(HTTPStatus.NOT_FOUND, "SUGGESTION_NOT_FOUND", str(payload["suggestion_id"]))
            entry = entry_from_investment_suggestion(suggestion)
            if payload.get("user_rationale"):
                entry["user_rationale"] = str(payload["user_rationale"])
            if payload.get("review_date"):
                entry["review_date"] = str(payload["review_date"])
            entry_path = write_trade_journal_entry(entry, Path(self.runs_root) / "trade_journal")
            suggestion = update_investment_suggestion_status(
                str(payload["suggestion_id"]),
                "converted_to_trade_journal",
                note=str(payload.get("note", "")),
                converted_trade_journal_id=str(entry["journal_id"]),
                root=Path(self.runs_root) / "investment_suggestions",
            )
            log_decision(
                Path(self.runs_root) / "decision_log",
                "investment_suggestion",
                str(payload["suggestion_id"]),
                "converted_to_trade_journal",
                symbol=str((suggestion.get("affected_symbols") or [""])[0]),
                note=str(payload.get("note", "")),
                refs=[str(entry["journal_id"])],
            )
            return ok({"investment_suggestion": suggestion, "trade_journal_entry": entry, "path": str(entry_path)})
        if path == "/v1/portfolio-review/trade-journal":
            if not payload.get("action") or not payload.get("user_rationale"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_TRADE_JOURNAL", "action and user_rationale are required")
            try:
                entry = build_trade_journal_entry(
                    symbol=str(payload.get("symbol", "")),
                    action=str(payload["action"]),
                    user_rationale=str(payload["user_rationale"]),
                    trade_date=str(payload.get("trade_date", "")),
                    price=float(payload["price"]) if payload.get("price") not in {None, ""} else None,
                    quantity=float(payload["quantity"]) if payload.get("quantity") not in {None, ""} else None,
                    position_impact=str(payload.get("position_impact", "")),
                    linked_company_view=str(payload.get("linked_company_view", "")),
                    linked_industry_view=str(payload.get("linked_industry_view", "")),
                    expected_outcome=str(payload.get("expected_outcome", "")),
                    risk=str(payload.get("risk", "")),
                    invalidation=str(payload.get("invalidation", "")),
                    review_date=str(payload.get("review_date", "")),
                    post_trade_review=str(payload.get("post_trade_review", "")),
                    source_suggestion_id=str(payload.get("source_suggestion_id", "")),
                    source_refs=payload_list(payload.get("source_refs") or payload.get("source_ref")) or [],
                    status=str(payload.get("status", "draft")),
                )
            except ValueError as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_TRADE_JOURNAL", str(exc))
            entry_path = write_trade_journal_entry(entry, Path(self.runs_root) / "trade_journal")
            mark_journaled_trade_changes(entry, self.runs_root)
            return ok({"trade_journal_entry": entry, "path": str(entry_path)})
        if path == "/v1/portfolio-review/trade-journal/status":
            if not payload.get("journal_id") or not payload.get("status"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_TRADE_JOURNAL_STATUS", "journal_id and status are required")
            try:
                entry = update_trade_journal_status(
                    str(payload["journal_id"]),
                    str(payload["status"]),
                    post_trade_review=str(payload.get("post_trade_review", "")),
                    root=Path(self.runs_root) / "trade_journal",
                )
            except (KeyError, ValueError) as exc:
                return error(HTTPStatus.BAD_REQUEST, "INVALID_TRADE_JOURNAL_STATUS", str(exc))
            log_decision(
                Path(self.runs_root) / "decision_log",
                "trade_journal",
                str(payload["journal_id"]),
                str(payload["status"]),
                symbol=str(entry.get("symbol", "")),
                note=str(payload.get("post_trade_review", "")),
            )
            return ok({"trade_journal_entry": entry})
        if path == "/v1/portfolio-review/change-reasons":
            if not payload.get("symbol") or not payload.get("reason"):
                return error(HTTPStatus.BAD_REQUEST, "INVALID_CHANGE_REASON", "symbol and reason are required")
            reason = build_change_reason(
                symbol=str(payload["symbol"]),
                reason=str(payload["reason"]),
                source_refs=payload_list(payload.get("source_refs") or payload.get("source_ref")),
                reason_type=str(payload.get("reason_type", "user_note")),
            )
            reason_path = write_change_reason(reason, Path(self.runs_root) / "change_reasons")
            return ok({"change_reason": reason, "path": str(reason_path)})
        if path.startswith("/v1/portfolio-review/thesis/") and path.endswith("/review"):
            symbol = path.split("/")[-2]
            try:
                record = mark_thesis_reviewed(symbol, self.thesis_registry_path)
            except KeyError:
                return error(HTTPStatus.NOT_FOUND, "THESIS_NOT_FOUND", symbol)
            return ok(to_jsonable(record))
        return error(HTTPStatus.NOT_FOUND, "NOT_FOUND", path)

    def run_local_research_task(self, task_id: str) -> tuple[dict, list[str]]:
        task = load_research_task(task_id, Path(self.runs_root) / "research_tasks")
        company_summary = None
        if task.get("symbol"):
            latest = load_latest_company_summary(str(task["symbol"]), Path(self.runs_root) / "company_memory")
            company_summary = to_jsonable(latest) if latest else None
        theme_summary = None
        if task.get("sector"):
            theme_summary = load_latest_theme_summary(str(task["sector"]), Path(self.runs_root) / "theme_memory")
        memo = build_research_memo(
            task,
            list_evidence_items(Path(self.runs_root) / "evidence_queue"),
            company_summary=company_summary,
            theme_summary=theme_summary,
        )
        task = update_research_task(
            task_id,
            "completed",
            memo=memo,
            root=Path(self.runs_root) / "research_tasks",
        )
        strategy_paths = []
        for idea in ideas_from_research_memo(task):
            strategy_paths.append(str(write_strategy_idea(idea, Path(self.runs_root) / "strategy_ideas")))
            write_investment_suggestion(
                suggestion_from_strategy_idea(idea, source="research_memo"),
                Path(self.runs_root) / "investment_suggestions",
            )
        return task, strategy_paths


class Handler(BaseHTTPRequestHandler):
    api = PortfolioReviewApi()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/review", "/review/"}:
            self.respond_html(HTTPStatus.OK, render_review_app())
            return
        if parsed.path in {"/ask", "/ask/"}:
            self.respond_html(HTTPStatus.OK, render_ask_app())
            return
        status, payload = self.api.get(parsed.path)
        self.respond_json(status, payload)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            self.respond_json(HTTPStatus.BAD_REQUEST, {"error": {"code": "INVALID_JSON", "message": body}})
            return
        status, response = self.api.post(parsed.path, payload)
        self.respond_json(status, response)

    def respond_json(self, status: int, payload: dict) -> None:
        body = json.dumps(to_jsonable(payload), indent=2, sort_keys=True).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def respond_html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


def ok(payload: dict) -> tuple[int, dict]:
    return int(HTTPStatus.OK), payload


def error(status: HTTPStatus, code: str, message: str) -> tuple[int, dict]:
    return int(status), {"error": {"code": code, "message": message}}


def open_discussion_context_in_chrome(
    prompt: str,
    url: str = "https://chatgpt.com/",
    run_command: Callable[..., Any] = subprocess.run,
) -> dict:
    safe_url = normalize_discussion_url(url)
    result = {
        "copied_to_clipboard": False,
        "opened_in_chrome": False,
        "url": safe_url,
        "prompt_chars": len(prompt),
        "copy_error": "",
        "open_error": "",
        "live_trading": "forbidden",
    }
    try:
        run_command(
            ["pbcopy"],
            input=prompt.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        result["copied_to_clipboard"] = True
    except Exception as exc:  # pragma: no cover - depends on host clipboard availability.
        result["copy_error"] = str(exc)
    try:
        if sys.platform == "darwin":
            run_command(["open", "-a", "Google Chrome", safe_url], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        else:
            chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
            if not chrome:
                raise RuntimeError("Chrome executable not found")
            run_command([chrome, "--new-window", safe_url], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        result["opened_in_chrome"] = True
    except Exception as exc:  # pragma: no cover - depends on host Chrome availability.
        result["open_error"] = str(exc)
    return result


def normalize_discussion_url(url: str) -> str:
    fallback = "https://chatgpt.com/"
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme == "https" and parsed.netloc in {"chatgpt.com", "chat.openai.com"}:
        return parsed.geturl()
    return fallback


def deep_research_result_sources(task: dict, payload: dict) -> list[dict]:
    rows = []
    summary = str(payload.get("summary") or payload.get("conclusion") or payload.get("content") or "").strip()
    report_markdown = str(
        payload.get("report_markdown")
        or payload.get("raw_markdown")
        or payload.get("final_report_markdown")
        or payload.get("markdown")
        or ""
    ).strip()
    if summary:
        rows.append(
            {
                "source_type": "deep_research_summary",
                "title": str(payload.get("title") or f"Deep research result: {task.get('question', '')}").strip(),
                "content": summary,
                "url": str(payload.get("url", "")),
                "tags": payload_list(payload.get("tags") or payload.get("tag")) or [],
                "impact_direction": str(payload.get("impact_direction", "neutral")),
                "confidence": str(payload.get("confidence", "unknown")),
            }
        )
        if isinstance(payload.get("structured_analysis"), dict):
            rows[-1]["structured_analysis"] = payload["structured_analysis"]
    if report_markdown:
        rows.append(
            {
                "source_type": "deep_research_full_report",
                "title": str(payload.get("title") or f"Deep research result: {task.get('question', '')}").strip()
                + " Markdown 原文",
                "content": report_markdown,
                "url": str(payload.get("url", "")),
                "tags": payload_list(payload.get("tags") or payload.get("tag")) or [],
                "impact_direction": str(payload.get("impact_direction", "neutral")),
                "confidence": str(payload.get("confidence", "unknown")),
                "create_investment_suggestion": False,
            }
        )
        if isinstance(payload.get("structured_analysis"), dict):
            rows[-1]["structured_analysis"] = payload["structured_analysis"]
    raw_sources = payload.get("sources") or []
    if not isinstance(raw_sources, list):
        raw_sources = []
    for item in raw_sources:
        if not isinstance(item, dict):
            continue
        source = {
            "source_type": str(item.get("source_type") or "deep_research_source"),
            "title": str(item.get("title", "")),
            "url": str(item.get("url", "")),
            "content": str(item.get("content") or item.get("summary") or ""),
            "author": str(item.get("author", "")),
            "published_at": str(item.get("published_at", "")),
            "tags": payload_list(item.get("tags") or item.get("tag")) or payload_list(payload.get("tags") or payload.get("tag")) or [],
            "impact_direction": str(item.get("impact_direction") or payload.get("impact_direction", "neutral")),
            "confidence": str(item.get("confidence") or payload.get("confidence", "unknown")),
            "fetch_url": bool(item.get("fetch_url", bool(item.get("url") and not (item.get("content") or item.get("summary"))))),
        }
        if source["title"] or source["url"] or source["content"]:
            rows.append(source)
    return rows


INDUSTRY_THEME_TARGET_TYPES = {"sector", "industry", "theme", "etf", "peer_group"}


def filter_primary_industry_themes(summaries: list[dict], runs_root: str | Path) -> list[dict]:
    root = Path(runs_root)
    rows = []
    for summary in summaries:
        target_types = theme_source_target_types(summary, root)
        if target_types and not (target_types & INDUSTRY_THEME_TARGET_TYPES):
            continue
        rows.append(summary)
    return rows


def theme_source_target_types(summary: dict, runs_root: Path) -> set[str]:
    target_types = set()
    for analysis_id in summary.get("source_analysis_ids", []):
        analysis_path = runs_root / "information_analyses" / str(analysis_id) / "analysis.json"
        if not analysis_path.exists():
            continue
        try:
            analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        target_type = str(analysis.get("target_type", "")).strip()
        if target_type:
            target_types.add(target_type)
            continue
        task_id = str(analysis.get("research_task_id", "")).strip()
        if not task_id:
            continue
        task = load_research_task(task_id, runs_root / "research_tasks")
        if not task:
            continue
        target_type = str(task.get("target_type", "")).strip()
        if target_type:
            target_types.add(target_type)
    return target_types


def build_investment_suggestion_trace(suggestion: dict, runs_root: str | Path) -> dict:
    root = Path(runs_root)
    suggestion_id = str(suggestion.get("suggestion_id", ""))
    evidence_ids = set(str(item) for item in suggestion.get("evidence_ids", []) if str(item))
    source_refs = set(str(item) for item in suggestion.get("source_refs", []) if str(item))
    research_task_ids = set(str(item) for item in suggestion.get("research_task_ids", []) if str(item))
    strategy_idea_ids = set(str(item) for item in suggestion.get("strategy_idea_ids", []) if str(item))
    company_summary_ids = set(str(item) for item in suggestion.get("linked_company_summary_ids", []) if str(item))
    theme_summary_ids = set(str(item) for item in suggestion.get("linked_theme_summary_ids", []) if str(item))

    evidence = [
        item
        for item in list_evidence_items(root / "evidence_queue")
        if str(item.get("evidence_id", "")) in evidence_ids or str(item.get("analysis_id", "")) in evidence_ids
    ]
    analysis_ids = set(evidence_ids)
    for item in evidence:
        if item.get("analysis_id"):
            analysis_ids.add(str(item["analysis_id"]))
        if item.get("source_ref"):
            source_refs.add(str(item["source_ref"]))

    analyses = []
    for item in load_information_analyses(root / "information_analyses"):
        if str(item.get("analysis_id", "")) in analysis_ids or str(item.get("source_ref", "")) in source_refs:
            analyses.append(item)
            if item.get("source_ref"):
                source_refs.add(str(item["source_ref"]))

    sources = [
        item
        for item in list_source_items(root / "sources")
        if str(item.get("source_id", "")) in source_refs
        or str(item.get("url", "")) in source_refs
        or str(item.get("title", "")) in source_refs
    ]
    research_tasks = [
        item for item in list_research_tasks(root / "research_tasks") if str(item.get("task_id", "")) in research_task_ids
    ]
    strategy_ideas = [
        item for item in list_strategy_ideas(root / "strategy_ideas") if str(item.get("strategy_id", "")) in strategy_idea_ids
    ]
    company_summaries = [
        item
        for item in list_company_summaries(root / "company_memory")
        if str(item.get("summary_id", "")) in company_summary_ids
    ]
    theme_summaries = [
        item for item in list_theme_summaries(root / "theme_memory") if str(item.get("summary_id", "")) in theme_summary_ids
    ]
    converted_journal_id = str(suggestion.get("converted_trade_journal_id", ""))
    trade_journal = [
        item
        for item in list_trade_journal_entries(root / "trade_journal")
        if str(item.get("source_suggestion_id", "")) == suggestion_id
        or (converted_journal_id and str(item.get("journal_id", "")) == converted_journal_id)
    ]

    return {
        "route_steps": suggestion_route_steps(
            suggestion,
            sources=sources,
            analyses=analyses,
            evidence=evidence,
            company_summaries=company_summaries,
            theme_summaries=theme_summaries,
            research_tasks=research_tasks,
            strategy_ideas=strategy_ideas,
            trade_journal=trade_journal,
        ),
        "sources": sources,
        "analyses": analyses,
        "evidence": evidence,
        "company_summaries": company_summaries,
        "theme_summaries": theme_summaries,
        "research_tasks": research_tasks,
        "strategy_ideas": strategy_ideas,
        "trade_journal": trade_journal,
        "live_trading": "forbidden",
    }


def suggestion_route_steps(
    suggestion: dict,
    sources: list[dict],
    analyses: list[dict],
    evidence: list[dict],
    company_summaries: list[dict],
    theme_summaries: list[dict],
    research_tasks: list[dict],
    strategy_ideas: list[dict],
    trade_journal: list[dict],
) -> list[dict]:
    return [
        {
            "step": "original_information",
            "status": "found" if sources or analyses else "not_linked",
            "summary": first_value(
                [str((item.get("research_brief") or {}).get("summary", "")) for item in analyses]
                + [str(item.get("title") or item.get("url") or item.get("source_id", "")) for item in sources]
            ),
        },
        {
            "step": "analysis_evidence",
            "status": "found" if evidence else "not_linked",
            "summary": first_value([str(item.get("summary", "")) for item in evidence]),
        },
        {
            "step": "company_or_industry_narrative",
            "status": "updated" if company_summaries or theme_summaries else "not_linked",
            "summary": first_value(
                [str(item.get("thesis_view", "")) for item in company_summaries]
                + [str(item.get("theme_view", "")) for item in theme_summaries]
            ),
        },
        {
            "step": "research_or_strategy_context",
            "status": "linked" if research_tasks or strategy_ideas else "not_linked",
            "summary": first_value(
                [str(item.get("question", "")) for item in research_tasks]
                + [str(item.get("thesis", "")) for item in strategy_ideas]
            ),
        },
        {
            "step": "ai_suggestion",
            "status": str(suggestion.get("status", "")),
            "summary": str(suggestion.get("recommendation", "")),
        },
        {
            "step": "user_decision",
            "status": str(suggestion.get("status", "")),
            "summary": str(suggestion.get("decision_note", "")),
        },
        {
            "step": "trade_journal",
            "status": "recorded" if trade_journal else "not_recorded",
            "summary": first_value([str(item.get("user_rationale", "")) for item in trade_journal]),
        },
    ]


def first_value(values: list[str]) -> str:
    for value in values:
        text = str(value).strip()
        if text:
            return text
    return ""


def mark_journaled_trade_changes(entry: dict[str, Any], runs_root: str | Path) -> None:
    journal_id = str(entry.get("journal_id", ""))
    for ref in entry.get("source_refs", []) or []:
        ref_text = str(ref)
        if ref_text.startswith("tchg_"):
            mark_trade_change_journaled(ref_text, journal_id, Path(runs_root) / "trade_change_queue")


def payload_list(value) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def payload_bool(payload: dict, key: str, default: bool = False) -> bool:
    value = payload.get(key, default)
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def load_latest_review(out_root: Path) -> dict | None:
    latest_path = out_root / "latest.json"
    if latest_path.exists():
        try:
            return json.loads(latest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    summary = summarize_reviews(out_root, limit=1)
    latest = summary.get("latest")
    if not latest:
        return None
    path = latest.get("path")
    if not path:
        return None
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run(host: str = "127.0.0.1", port: int = 8090) -> None:
    server = ReusableThreadingHTTPServer((host, port), Handler)
    print(f"serving=http://{host}:{port}/review")
    server.serve_forever()
