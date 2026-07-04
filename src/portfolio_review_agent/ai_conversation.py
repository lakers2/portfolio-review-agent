from __future__ import annotations

from pathlib import Path
from typing import Any

from portfolio_review_agent.ai_chat_actions import prepare_ai_chat_actions
from portfolio_review_agent.ai_chat_history import append_ai_chat_turn, recent_ai_chat_messages
from portfolio_review_agent.company_memory import list_company_summaries
from portfolio_review_agent.evidence_queue import list_evidence_items
from portfolio_review_agent.pi_agent_bridge import run_pi_agent_chat
from portfolio_review_agent.source_ingestion import list_source_items
from portfolio_review_agent.strategy_portfolio_impact import load_latest_review_payload
from portfolio_review_agent.theme_memory import list_theme_summaries


def build_ai_chat_response(
    question: str,
    runs_root: str | Path = "runs",
    *,
    use_pi_agent: bool = True,
    request: dict[str, Any] | None = None,
    thesis_registry_path: str | Path = "data/thesis_registry.json",
) -> dict[str, Any]:
    payload = request or {}
    conversation_id = str(payload.get("conversation_id") or "default")
    action_result = prepare_ai_chat_actions(question, payload, runs_root, thesis_registry_path)
    history = recent_ai_chat_messages(Path(runs_root) / "ai_chat", conversation_id)
    context = build_ai_chat_context(
        question,
        runs_root,
        request=payload,
        actions=action_result.get("actions", []),
        action_sources=action_result.get("sources", []),
        history=history,
    )
    pi_result = run_pi_agent_chat(context["question"], context) if use_pi_agent else None
    if pi_result:
        response = {
            "answer": str(pi_result.get("answer", "")),
            "question": context["question"],
            "context": context["context"],
            "agent": {
                "engine": "pi_agent",
                "model": pi_result.get("model", ""),
                "provider": pi_result.get("provider", ""),
                "tool_calls": pi_result.get("tool_calls", []),
            },
            "actions": action_result.get("actions", []),
            "history": {"conversation_id": conversation_id, "message_count": len(history) + 2},
            "live_trading": "forbidden",
        }
        append_if_enabled(response, context["question"], runs_root, conversation_id, payload)
        return response
    fallback = build_fallback_ai_chat_response(context)
    fallback["agent"] = {"engine": "fallback", "reason": "pi_agent_unavailable"}
    fallback["actions"] = action_result.get("actions", [])
    fallback["history"] = {"conversation_id": conversation_id, "message_count": len(history) + 2}
    append_if_enabled(fallback, context["question"], runs_root, conversation_id, payload)
    return fallback


def build_ai_chat_context(
    question: str,
    runs_root: str | Path = "runs",
    *,
    request: dict[str, Any] | None = None,
    actions: list[dict[str, Any]] | None = None,
    action_sources: list[dict[str, Any]] | None = None,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    text = " ".join(str(question or "").split())
    if not text:
        raise ValueError("question is required")

    payload = request or {}
    root = Path(runs_root)
    review = load_latest_review_payload(root)
    positions = list(review.get("positions") or [])
    evidence = list_evidence_items(root / "evidence_queue")
    sources = list_source_items(root / "sources")
    companies = list_company_summaries(root / "company_memory")
    themes = list_theme_summaries(root / "theme_memory")

    matched_symbols = match_symbols(text, positions, companies)
    matched_themes = match_themes(text, positions, themes)
    related_positions = related_position_rows(positions, matched_symbols, matched_themes)
    related_evidence = related_evidence_rows(evidence, matched_symbols, matched_themes)
    related_sources = related_source_rows(sources, matched_symbols, matched_themes)
    related_companies = [item for item in companies if item.get("symbol") in matched_symbols]
    related_themes = [
        item
        for item in themes
        if item.get("theme") in matched_themes or any(symbol in matched_symbols for symbol in item.get("related_symbols", []))
    ]
    options = related_option_rows(positions, matched_symbols)
    trading_profile = trading_profile_from_request(payload)
    action_rows = list(actions or [])
    action_source_rows = list(action_sources or [])

    return {
        "question": text,
        "review": {
            "review_id": review.get("review_id", ""),
            "created_at": review.get("created_at", ""),
            "account_summary": review.get("account_summary") or {},
            "exposure_summary": review.get("exposure_summary") or {},
            "risk_checks": list(review.get("risk_checks") or []),
        },
        "positions": related_positions or positions[:8],
        "options": options,
        "evidence": related_evidence[:10],
        "sources": (action_source_rows + related_sources)[:8],
        "company_summaries": related_companies[:6],
        "theme_summaries": related_themes[:6],
        "trading_profile": trading_profile,
        "actions": action_rows,
        "history": list(history or [])[-8:],
        "context": {
            "review_id": review.get("review_id", ""),
            "review_created_at": review.get("created_at", ""),
            "matched_symbols": sorted(matched_symbols),
            "matched_themes": sorted(matched_themes),
            "positions": (related_positions or positions[:5])[:8],
            "options": options[:8],
            "evidence": related_evidence[:8],
            "sources": (action_source_rows + related_sources)[:6],
            "company_summaries": related_companies[:5],
            "theme_summaries": related_themes[:5],
            "trading_profile": trading_profile,
            "actions": action_rows,
        },
        "live_trading": "forbidden",
    }


def build_fallback_ai_chat_response(payload: dict[str, Any]) -> dict[str, Any]:
    review = payload.get("review") or {}
    positions = list(payload.get("positions") or [])
    evidence = list(payload.get("evidence") or [])
    sources = list(payload.get("sources") or [])
    companies = list(payload.get("company_summaries") or [])
    themes = list(payload.get("theme_summaries") or [])
    options = list(payload.get("options") or [])
    actions = list(payload.get("actions") or [])
    ctx = dict(payload.get("context") or {})
    matched_symbols = set(ctx.get("matched_symbols") or [])
    matched_themes = set(ctx.get("matched_themes") or [])

    answer = "\n".join(
        [
            "我会按只读研究助手来回答，不会给出下单指令或执行交易。",
            "",
            portfolio_summary(review, positions),
            position_summary(positions[:5]),
            option_summary(options, payload.get("trading_profile") or {}),
            recent_information_summary(evidence, sources),
            action_summary(actions),
            memory_summary(companies, themes),
            risk_summary(review, matched_symbols, matched_themes),
            next_questions_summary(matched_symbols, matched_themes),
        ]
    ).strip()

    return {
        "answer": answer,
        "question": payload["question"],
        "context": ctx,
        "live_trading": "forbidden",
    }


def match_symbols(question: str, positions: list[dict[str, Any]], companies: list[dict[str, Any]]) -> set[str]:
    hay = question.upper()
    symbols = {str(item.get("symbol", "")) for item in positions + companies if item.get("symbol")}
    for position in positions:
        option = position.get("option") or {}
        if option.get("underlying"):
            symbols.add(str(option["underlying"]))
    matched = set()
    for symbol in symbols:
        raw = symbol.upper()
        short = raw.replace("US.", "")
        if raw in hay or short in hay:
            matched.add(symbol)
    return matched


def match_themes(question: str, positions: list[dict[str, Any]], themes: list[dict[str, Any]]) -> set[str]:
    hay = question.lower()
    names = {str(item.get("theme", "")) for item in themes if item.get("theme")}
    for position in positions:
        names.update(str(theme) for theme in position.get("theme_tags", []) if theme)
    return {theme for theme in names if theme and theme.lower() in hay}


def related_position_rows(
    positions: list[dict[str, Any]],
    symbols: set[str],
    themes: set[str],
) -> list[dict[str, Any]]:
    if not symbols and not themes:
        return []
    rows = []
    for position in positions:
        position_themes = set(position.get("theme_tags", []) or [])
        option = position.get("option") or {}
        if (
            position.get("symbol") in symbols
            or option.get("underlying") in symbols
            or position_themes.intersection(themes)
        ):
            rows.append(position)
    rows.sort(key=lambda item: abs(float(item.get("weight") or 0.0)), reverse=True)
    return rows


def related_option_rows(positions: list[dict[str, Any]], symbols: set[str]) -> list[dict[str, Any]]:
    rows = []
    for position in positions:
        option = position.get("option") or {}
        if str(position.get("asset_class", "")) != "OPTION" and not option:
            continue
        underlying = str(option.get("underlying", ""))
        if symbols and position.get("symbol") not in symbols and underlying not in symbols:
            continue
        rows.append(position)
    rows.sort(key=lambda item: numeric_sort((item.get("option") or {}).get("dte"), default=999999))
    return rows[:12]


def related_evidence_rows(
    evidence: list[dict[str, Any]],
    symbols: set[str],
    themes: set[str],
) -> list[dict[str, Any]]:
    if not symbols and not themes:
        return evidence[:5]
    rows = []
    for item in evidence:
        item_symbols = {str(item.get("symbol", "")), *[str(symbol) for symbol in item.get("related_symbols", [])]}
        item_themes = {str(theme) for theme in item.get("sector_tags", [])}
        item_tags = {str(tag) for tag in item.get("classification_tags", [])}
        if item_symbols.intersection(symbols) or item_themes.intersection(themes) or item_tags.intersection(themes):
            rows.append(item)
    return rows[:8]


def related_source_rows(
    sources: list[dict[str, Any]],
    symbols: set[str],
    themes: set[str],
) -> list[dict[str, Any]]:
    if not symbols and not themes:
        return sources[:5]
    symbol_terms = {symbol.upper().replace("US.", "") for symbol in symbols}
    rows = []
    for source in sources:
        hay = " ".join(
            [
                str(source.get("title", "")),
                str(source.get("content", "")),
                str(source.get("raw_content", "")),
                " ".join(str(tag) for tag in source.get("tags", [])),
            ]
        )
        upper = hay.upper()
        lower = hay.lower()
        if any(term and term in upper for term in symbol_terms) or any(theme.lower() in lower for theme in themes):
            rows.append(source)
    return rows[:5]


def portfolio_summary(review: dict[str, Any], positions: list[dict[str, Any]]) -> str:
    if not review:
        return "当前还没有可用的组合复盘。请先刷新账户数据或运行一次复盘。"
    account = review.get("account_summary") or {}
    exposure = review.get("exposure_summary") or {}
    return (
        f"当前复盘：{review.get('review_id', 'unknown')}，总资产 {fmt_money(account.get('total_assets'))}，"
        f"现金 {fmt_money(account.get('cash'))}，现金占比 {fmt_percent(exposure.get('cash_weight'))}，"
        f"相关持仓 {len(positions)} 个。"
    )


def position_summary(positions: list[dict[str, Any]]) -> str:
    if not positions:
        return "相关持仓：没有匹配到当前持仓。"
    rows = [
        f"{item.get('symbol')} {item.get('asset_class')} 权重 {fmt_percent(item.get('weight'))}，"
        f"市值 {fmt_money(item.get('market_value'))}，风险标记 {', '.join(item.get('risk_flags', []) or []) or '无'}"
        for item in positions[:5]
    ]
    return "相关持仓：\n" + bullet_rows(rows)


def recent_information_summary(evidence: list[dict[str, Any]], sources: list[dict[str, Any]]) -> str:
    rows = []
    for item in evidence[:4]:
        rows.append(
            f"{item.get('created_at', '')[:10]} {item.get('symbol') or '组合'} "
            f"{item.get('impact_direction', 'neutral')} / {item.get('confidence', 'unknown')}："
            f"{clip(item.get('summary', ''), 180)}"
        )
    for source in sources[:3]:
        rows.append(
            f"{(source.get('published_at') or source.get('created_at') or '')[:10]} "
            f"{source.get('title') or source.get('source_type') or source.get('source_id')}："
            f"{clip(source.get('content') or source.get('raw_content') or '', 160)}"
        )
    if not rows:
        return "最近已入库信息：没有匹配到相关来源或证据。"
    return "最近已入库信息：\n" + bullet_rows(rows[:6])


def option_summary(options: list[dict[str, Any]], trading_profile: dict[str, Any]) -> str:
    profile = str(trading_profile.get("style") or "balanced")
    option_usage = str(trading_profile.get("option_usage") or "hedge_or_defined_risk")
    if not options:
        return f"期权上下文：当前匹配范围内没有期权持仓。交易风格={profile}，期权使用={option_usage}。"
    rows = []
    for item in options[:5]:
        option = item.get("option") or {}
        rows.append(
            f"{item.get('symbol')} underlying={option.get('underlying', '')} "
            f"{option.get('option_type', '')} dte={option.get('dte', 'unknown')}，"
            f"权重 {fmt_percent(item.get('weight'))}，市值 {fmt_money(item.get('market_value'))}"
        )
    return f"期权上下文：交易风格={profile}，期权使用={option_usage}。\n" + bullet_rows(rows)


def action_summary(actions: list[dict[str, Any]]) -> str:
    if not actions:
        return "本轮 agent action：没有写入或创建外部研究任务。"
    rows = []
    for action in actions[:6]:
        if action.get("type") == "deep_research_run_created":
            rows.append(
                f"已创建 Deep Research run {action.get('run_id')}，状态 {action.get('status')}，"
                f"operator={action.get('operator')}"
            )
        elif action.get("type") == "information_written":
            rows.append(f"已写入 evidence {action.get('evidence_id')} 并更新相关 memory。")
        elif action.get("type") == "thesis_updated":
            rows.append(f"已更新 {action.get('symbol')} thesis {action.get('thesis_id')}。")
        elif action.get("type") == "source_fetched":
            rows.append(f"已读取来源 {action.get('title') or action.get('url')}，状态 {action.get('status')}。")
    return "本轮 agent action：\n" + bullet_rows(rows)


def memory_summary(companies: list[dict[str, Any]], themes: list[dict[str, Any]]) -> str:
    rows = []
    for company in companies[:3]:
        rows.append(
            f"{company.get('symbol')}：{company.get('stance', 'neutral')} / {company.get('confidence', 'unknown')}，"
            f"{clip(company.get('thesis_view') or company.get('fundamental_view') or company.get('change_explanation') or '', 180)}"
        )
    for theme in themes[:3]:
        rows.append(
            f"{theme.get('theme')}：{theme.get('stance', 'neutral')} / {theme.get('confidence', 'unknown')}，"
            f"{clip(theme.get('theme_view') or theme.get('change_explanation') or '', 180)}"
        )
    if not rows:
        return "公司/主题记忆：暂无匹配记录。"
    return "公司/主题记忆：\n" + bullet_rows(rows)


def risk_summary(review: dict[str, Any], symbols: set[str], themes: set[str]) -> str:
    checks = review.get("risk_checks") or []
    rows = []
    for check in checks:
        if symbols or themes:
            if check.get("affected_symbol") not in symbols and check.get("affected_theme") not in themes:
                continue
        if check.get("status") in {"WARN", "FAIL"}:
            rows.append(f"{check.get('status')} {check.get('name')}：{check.get('reason')}")
    if not rows:
        return "风险提示：当前匹配范围内没有 WARN/FAIL 风险检查。"
    return "风险提示：\n" + bullet_rows(rows[:5])


def next_questions_summary(symbols: set[str], themes: set[str]) -> str:
    target = "、".join(sorted(symbols or themes)) or "组合"
    return (
        f"可以继续追问：{target} 的最新证据是否支持原 thesis、当前仓位是否过度集中、"
        "哪些信息会改变判断，以及下一步需要补哪条研究。"
    )


def bullet_rows(rows: list[str]) -> str:
    return "\n".join(f"- {row}" for row in rows if row)


def fmt_money(value: Any) -> str:
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "unknown"


def fmt_percent(value: Any) -> str:
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return "unknown"


def clip(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text or "无摘要"
    return text[:limit].rstrip() + "..."


def trading_profile_from_request(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "style": str(payload.get("trading_style") or "balanced"),
        "time_horizon": str(payload.get("time_horizon") or "swing_to_position"),
        "option_usage": str(payload.get("option_usage") or "hedge_or_defined_risk"),
        "risk_tolerance": str(payload.get("risk_tolerance") or "medium"),
        "notes": str(payload.get("trading_style_notes") or ""),
    }


def append_if_enabled(
    response: dict[str, Any],
    question: str,
    runs_root: str | Path,
    conversation_id: str,
    payload: dict[str, Any],
) -> None:
    if payload.get("persist_history", True) is False:
        return
    history = append_ai_chat_turn(question, response, Path(runs_root) / "ai_chat", conversation_id)
    response["history"] = {
        "conversation_id": conversation_id,
        "message_count": len(history.get("messages", [])),
    }


def numeric_sort(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
