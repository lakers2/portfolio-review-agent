from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, normalize_symbol, now_utc, to_jsonable


VALID_RESEARCH_STATUS = {"queued", "in_progress", "completed", "deferred", "cancelled"}


def build_research_task(
    question: str,
    target_type: str = "company",
    symbol: str = "",
    sector: str = "",
    priority: str = "medium",
    related_symbols: list[str] | None = None,
    research_mode: str = "local",
    deep_research_brief: str = "",
) -> dict[str, Any]:
    if research_mode not in {"local", "deep_research"}:
        raise ValueError(f"invalid research mode: {research_mode}")
    symbols = normalized_symbol_list(split_symbols(symbol) + list(related_symbols or []))
    primary_symbol = symbols[0] if symbols else normalize_symbol(symbol) if symbol else ""
    task = {
        "task_id": new_id("rtask"),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "target_type": target_type,
        "symbol": primary_symbol,
        "symbols": symbols or ([primary_symbol] if primary_symbol else []),
        "sector": sector,
        "question": question,
        "priority": priority,
        "research_mode": research_mode,
        "requested_tools": ["computer_use", "gpt_deep_research"] if research_mode == "deep_research" else [],
        "deep_research_brief": deep_research_brief,
        "deep_research_package": {},
        "status": "queued",
        "memo": {},
    }
    if research_mode == "deep_research":
        task["deep_research_package"] = build_deep_research_package(task)
    return task


def build_deep_research_package(task: dict[str, Any]) -> dict[str, Any]:
    target = task_target_label(task)
    question = str(task.get("question", "")).strip()
    brief = str(task.get("deep_research_brief", "")).strip()
    target_type = str(task.get("target_type") or "")
    symbols = [str(item) for item in task.get("symbols", []) if str(item)]
    sector = str(task.get("sector", "")).strip()
    research_template = build_deep_research_template(task)
    base_terms = [target]
    if sector:
        base_terms.append(sector)
    base_terms.extend(symbols)
    unique_terms = []
    for term in base_terms:
        if term and term not in unique_terms:
            unique_terms.append(term)
    query_base = " ".join(unique_terms + [question or brief]).strip()
    research_questions = [question or f"What has changed for {target}?"] + list(research_template["research_questions"])
    search_queries = list(research_template["search_queries"]) + [
        query_base,
        f"{query_base} earnings guidance valuation margin cash flow",
        f"{query_base} risks competition regulation policy",
        f"{query_base} industry demand supply chain market share",
    ]
    return {
        "status": "external_research_required",
        "target": target,
        "template_type": research_template["template_type"],
        "structured_output_contract": research_template["structured_output_contract"],
        "output_language": "zh-CN",
        "language_instructions": [
            "Deep Research 的研究笔记、阶段性判断、最终报告和 JSON 中的自然语言字段必须使用简体中文。",
            "股票代码、公司名、产品名、来源标题、财务指标和必要英文术语可以保留原文；首次出现的重要英文术语可以用中文解释。",
            "引用英文来源时，用中文概括其事实和影响，不要整段复制英文原文。",
            "最终输出仍需遵守 JSON contract，但 summary、content、rationale、risk、memo 等自然语言内容都写中文。",
        ],
        "brief": brief,
        "research_questions": dedupe_lines(research_questions),
        "search_queries": [query for query in search_queries if query.strip()],
        "source_targets": research_template["source_targets"],
        "evaluation_checklist": research_template["evaluation_checklist"],
        "research_template": research_template,
        "dynamic_expansion_rules": build_dynamic_expansion_rules(target_type),
        "decision_framework": {
            "supports_thesis": "consider add/hold/watch depending on account exposure and valuation risk",
            "weakens_thesis": "update thesis, review sizing, and defer new buying until evidence is resolved",
            "contradicts_thesis": "consider trim, hedge, or no-action with explicit invalidation review",
            "neutral": "archive as context or create research_more suggestion",
        },
        "requested_tools": list(task.get("requested_tools", [])),
        "live_trading": "forbidden",
    }


def build_deep_research_template(task: dict[str, Any]) -> dict[str, Any]:
    target_type = str(task.get("target_type") or "")
    if target_type in {"sector", "industry", "theme", "etf"}:
        return build_industry_deep_research_template(task)
    return build_company_deep_research_template(task)


def build_company_deep_research_template(task: dict[str, Any]) -> dict[str, Any]:
    target = task_target_label(task)
    symbols = [str(item) for item in task.get("symbols", []) if str(item)]
    symbol_text = ", ".join(symbols) if symbols else target
    return {
        "template_type": "company",
        "agent_behavior": [
            "Start from the user's question and brief, then identify the company's business model, industry, lifecycle, and current controversy before searching.",
            "Expand the template with company-specific modules when evidence suggests they matter; do not stop at the provided checklist.",
            "Treat the template as a repeatable question bank: apply the same core questions across companies so outputs can be compared over time.",
            "Actively look for both thesis-supporting and thesis-breaking evidence, including credible bear cases.",
            "Distinguish durable fundamental changes from short-term market narrative, sentiment, or price movement.",
            "Translate conclusions into Investment Suggestions only as reviewable advice; do not place, prepare, simulate, modify, or cancel broker orders.",
        ],
        "research_questions": [
            f"What is the current business story for {target}, and what has materially changed recently?",
            f"Which revenue segments, products, geographies, and customer groups drive {target}'s economics?",
            f"Does {target} have a durable moat, and where is competition weakening or strengthening it?",
            f"What do margins, cash flow, balance sheet, dilution, and capital allocation say about fundamental quality?",
            f"What expectations are already priced into valuation, and what would cause multiple expansion or compression?",
            f"What are the next 3-12 month catalysts, including earnings, product cycles, regulation, litigation, or macro sensitivity?",
            f"What evidence would invalidate the bullish case, and what evidence would invalidate the bearish case?",
            f"If {symbol_text} is already held or watchlisted, should the view become add, hold, trim, hedge, research_more, or no_action?",
        ],
        "search_queries": [
            f"{target} investor relations annual report latest earnings transcript guidance margins cash flow",
            f"{target} competitive position market share customer demand pricing power",
            f"{target} valuation expectations PE free cash flow multiple bull case bear case",
            f"{target} recent news regulation litigation product cycle risk",
        ],
        "source_targets": [
            "company filings, annual report, quarterly report, and investor relations presentations",
            "earnings-call transcripts, management guidance, and analyst Q&A summaries",
            "credible news coverage for recent thesis-changing events",
            "industry or customer-channel sources that validate demand, pricing, or competitive pressure",
            "bear-case commentary, short theses, or contradictory evidence",
            "valuation and financial data sources covering PE, revenue growth, margins, cash flow, debt, and dilution",
        ],
        "analysis_sections": [
            "1_narrative",
            "2_company_history",
            "3_products_and_customer_jobs",
            "4_business_model_and_revenue_engine",
            "5_how_it_works_operations_distribution",
            "6_value_proposition_and_uniqueness",
            "7_customer_decision_retention_and_unit_economics",
            "8_competition",
            "9_risks",
            "10_ai_or_technology_impact",
            "11_moat",
            "12_ceiling_growth_runway_and_tam",
            "13_disagreement_and_bear_case",
            "14_valuation_and_expectations",
            "15_portfolio_implications_and_watch_variables",
        ],
        "artifact_plan": [
            "1_Narrative.md",
            "2_Facts_Company_History.md",
            "3_Facts_Product.md",
            "4_Facts_Business_Model.md",
            "5_Facts_How_It_Works.md",
            "6_Facts_Value_Proposition_Uniqueness.md",
            "7_Facts_Customer_Decision_Retention.md",
            "8_Facts_Competition.md",
            "9_Facts_Risk.md",
            "10_AI_or_Technology_Impact.md",
            "11_Moat.md",
            "12_Ceiling_Growth_Runway.md",
            "13_Disagreement.md",
            "Final_Company_Memo.md",
        ],
        "context_controls": [
            "Define the research boundary first: company, ticker, date, market, and whether the task is initiation, update, or controversy check.",
            "Keep raw facts and conclusions separate; every important conclusion must reference at least one source summary.",
            "Prefer structured batches of questions over one giant open-ended prompt so future runs can be repeated and compared.",
            "Use consistent labels for source type, date, confidence, and impact_direction so the system can retrieve and reuse materials later.",
            "Call out missing evidence explicitly instead of filling gaps with speculation.",
        ],
        "evaluation_checklist": [
            "separate facts from interpretation",
            "identify whether each source supports, weakens, contradicts, or is neutral to the company thesis",
            "identify key variables that should be watched next",
            "explain whether the company narrative changed versus prior understanding",
            "note valuation, cash-flow, margin, balance-sheet, or dilution implications when present",
            "include both bull case and bear case with evidence quality",
            "turn the conclusion into an Investment Suggestion only if it changes actionability",
        ],
        "output_requirements": [
            "current_stance: constructive, neutral, cautious, or at_risk",
            "confidence: high, medium, low, or unknown",
            "updated_company_narrative",
            "bull_case",
            "bear_case",
            "key_variables_to_watch",
            "valuation_notes",
            "suggested_action_review: add, hold, trim, hedge, research_more, or no_action",
            "source_summaries with URLs and impact_direction",
            "report_markdown: complete final report in Simplified Chinese Markdown",
        ],
        "structured_output_contract": {
            "strictness": "required",
            "instructions": [
                "Final report must use these sections in this order; do not delete, rename, or merge required sections.",
                "For any section with insufficient evidence, write evidence_insufficient and explain what source is missing.",
                "Every material conclusion must cite at least one source summary or explicitly mark confidence as low.",
                "The final JSON payload must include structured_analysis.sections with the same section keys.",
            ],
            "required_sections": [
                {
                    "key": "business_story",
                    "title": "业务故事与当前争议",
                    "required_fields": ["conclusion", "what_changed", "supporting_evidence", "confidence", "open_questions"],
                },
                {
                    "key": "segment_economics",
                    "title": "收入结构、单位经济与增长驱动",
                    "required_fields": ["conclusion", "key_metrics", "supporting_evidence", "risks", "confidence"],
                },
                {
                    "key": "financial_quality",
                    "title": "利润率、现金流、资产负债表与稀释",
                    "required_fields": ["conclusion", "metrics", "supporting_evidence", "red_flags", "confidence"],
                },
                {
                    "key": "moat_and_competition",
                    "title": "护城河、竞争格局与替代风险",
                    "required_fields": ["conclusion", "competitors", "supporting_evidence", "bear_case", "confidence"],
                },
                {
                    "key": "valuation_expectations",
                    "title": "估值、预期与安全边际",
                    "required_fields": ["conclusion", "valuation_frame", "priced_in_expectations", "upside_downside", "confidence"],
                },
                {
                    "key": "catalysts_and_invalidation",
                    "title": "催化剂、风险与失效条件",
                    "required_fields": ["near_term_catalysts", "invalidation_signals", "monitoring_plan", "confidence"],
                },
                {
                    "key": "portfolio_action_review",
                    "title": "投资动作建议",
                    "required_fields": ["suggested_action_review", "rationale", "position_sizing_view", "hedge_or_option_review", "do_not_trade_notice"],
                },
            ],
            "final_json_required_fields": [
                "summary",
                "report_markdown",
                "impact_direction",
                "confidence",
                "structured_analysis.current_stance",
                "structured_analysis.one_sentence_decision",
                "structured_analysis.sections",
                "structured_analysis.watch_variables",
                "structured_analysis.source_summaries",
            ],
        },
    }


def build_industry_deep_research_template(task: dict[str, Any]) -> dict[str, Any]:
    target = task_target_label(task)
    symbols = [str(item) for item in task.get("symbols", []) if str(item)]
    symbol_text = ", ".join(symbols) if symbols else "relevant public companies and ETFs"
    return {
        "template_type": "industry",
        "agent_behavior": [
            "Start by defining the industry boundary, value chain, and investable universe before judging the user's thesis.",
            "Expand the template with industry-specific modules when evidence suggests they matter; do not stop at the provided checklist.",
            "Treat the template as a repeatable question bank that can be run across industries, ETFs, and peer groups.",
            "Map the narrative into winners, losers, bottlenecks, second-order beneficiaries, and crowded-expectation risks.",
            "Actively seek disconfirming evidence, including adoption friction, pricing pressure, policy changes, cyclicality, and valuation overreach.",
            "Translate conclusions into Investment Suggestions only as reviewable advice; do not place, prepare, simulate, modify, or cancel broker orders.",
        ],
        "research_questions": [
            f"What is the investable definition of {target}, and which subsectors are included or excluded?",
            f"What is the current market narrative for {target}, and what has changed recently?",
            f"What are the main demand drivers, adoption curves, budget sources, and end-customer constraints?",
            f"Where are supply bottlenecks, capacity constraints, cost curves, or margin pools in the value chain?",
            f"Which public companies, ETFs, or adjacent beneficiaries are most exposed to {target}, including {symbol_text}?",
            f"Which parts of the theme are already crowded or priced for perfection?",
            f"What policy, regulation, rates, geopolitics, commodity, or macro variables could change the industry view?",
            f"What should the portfolio do with this theme: add exposure, hold, rotate within theme, hedge, research_more, or no_action?",
        ],
        "search_queries": [
            f"{target} industry outlook demand supply market size margins valuation",
            f"{target} value chain public companies ETFs winners losers bottlenecks",
            f"{target} regulation policy macro risk competition pricing pressure",
            f"{target} latest news investment theme bull case bear case",
        ],
        "source_targets": [
            "credible industry research, market-size reports, and sector outlooks",
            "company filings or investor presentations from representative leaders and challengers",
            "ETF holdings, index methodology, and public-company exposure data when relevant",
            "primary data or credible channel checks about demand, supply, pricing, and adoption",
            "policy, regulation, macro, commodity, or geopolitical sources when relevant",
            "bear-case commentary or contradictory evidence that challenges the dominant narrative",
        ],
        "analysis_sections": [
            "industry_definition",
            "value_chain_and_profit_pools",
            "demand_drivers",
            "supply_constraints",
            "competitive_map",
            "public_market_exposure",
            "valuation_and_expectations",
            "policy_macro_and_cycle_risks",
            "catalysts",
            "portfolio_implications",
            "watch_variables",
            "disagreement_and_bear_case",
        ],
        "artifact_plan": [
            "1_Industry_Narrative.md",
            "2_Value_Chain_and_Profit_Pools.md",
            "3_Demand_Drivers.md",
            "4_Supply_Bottlenecks.md",
            "5_Public_Companies_and_ETFs.md",
            "6_Economics_and_Margins.md",
            "7_Policy_Macro_and_Cycle.md",
            "8_Valuation_Crowding.md",
            "9_Risks.md",
            "10_Disagreement.md",
            "11_Investment_Implications.md",
            "Final_Industry_Memo.md",
        ],
        "context_controls": [
            "Define the research boundary first: industry/theme, date, included and excluded subsectors, and investable universe.",
            "Keep raw materials, source summaries, and final judgments separate so later updates can reuse the evidence base.",
            "Prefer repeatable question batches over one giant open-ended prompt so different industries can be compared.",
            "Tag evidence by value-chain node, company exposure, source type, date, confidence, and impact_direction.",
            "Call out missing or low-quality evidence explicitly before making portfolio-level suggestions.",
        ],
        "evaluation_checklist": [
            "separate facts from interpretation",
            "identify whether each source supports, weakens, contradicts, or is neutral to the industry thesis",
            "identify key variables that should be watched next",
            "explain whether the industry narrative changed versus prior understanding",
            "separate first-order beneficiaries from second-order or derivative beneficiaries",
            "note valuation, crowding, cyclicality, policy, or supply-chain implications when present",
            "turn the conclusion into an Investment Suggestion only if it changes actionability",
        ],
        "output_requirements": [
            "current_stance: constructive, neutral, cautious, or at_risk",
            "confidence: high, medium, low, or unknown",
            "updated_industry_narrative",
            "bull_case",
            "bear_case",
            "related_companies_or_etfs",
            "key_variables_to_watch",
            "suggested_action_review: add_theme_exposure, hold, rotate, hedge, research_more, or no_action",
            "source_summaries with URLs and impact_direction",
            "report_markdown: complete final report in Simplified Chinese Markdown",
        ],
        "structured_output_contract": {
            "strictness": "required",
            "instructions": [
                "Final report must use these sections in this order; do not delete, rename, or merge required sections.",
                "For any section with insufficient evidence, write evidence_insufficient and explain what source is missing.",
                "Separate value-chain facts from investable conclusions; avoid treating all theme members as equal beneficiaries.",
                "The final JSON payload must include structured_analysis.sections with the same section keys.",
            ],
            "required_sections": [
                {
                    "key": "industry_boundary",
                    "title": "行业边界与可投资范围",
                    "required_fields": ["included_subsectors", "excluded_subsectors", "investable_universe", "confidence"],
                },
                {
                    "key": "value_chain_profit_pools",
                    "title": "价值链、利润池与瓶颈",
                    "required_fields": ["profit_pool_map", "bottlenecks", "winners", "losers_or_low_margin_links", "confidence"],
                },
                {
                    "key": "demand_drivers",
                    "title": "需求驱动、预算来源与持续性",
                    "required_fields": ["conclusion", "demand_sources", "supporting_evidence", "watch_variables", "confidence"],
                },
                {
                    "key": "supply_constraints",
                    "title": "供给约束、产能、成本曲线",
                    "required_fields": ["conclusion", "constraints", "supporting_evidence", "risks", "confidence"],
                },
                {
                    "key": "public_market_exposure",
                    "title": "代表公司、ETF 与暴露方式",
                    "required_fields": ["leaders", "challengers", "second_order_beneficiaries", "etfs", "avoid_or_watch"],
                },
                {
                    "key": "valuation_crowding",
                    "title": "估值、拥挤度与预期差",
                    "required_fields": ["conclusion", "priced_in_expectations", "crowding_signals", "upside_downside", "confidence"],
                },
                {
                    "key": "risks_and_invalidation",
                    "title": "风险、反证与失效条件",
                    "required_fields": ["bear_case", "invalidation_signals", "monitoring_plan", "confidence"],
                },
                {
                    "key": "portfolio_action_review",
                    "title": "投资动作建议",
                    "required_fields": ["suggested_action_review", "preferred_exposure", "rotation_or_hedge_review", "position_sizing_view", "do_not_trade_notice"],
                },
            ],
            "final_json_required_fields": [
                "summary",
                "report_markdown",
                "impact_direction",
                "confidence",
                "structured_analysis.current_stance",
                "structured_analysis.one_sentence_decision",
                "structured_analysis.sections",
                "structured_analysis.watch_variables",
                "structured_analysis.related_companies_or_etfs",
                "structured_analysis.source_summaries",
            ],
        },
    }


def build_dynamic_expansion_rules(target_type: str) -> list[str]:
    common_rules = [
        "Before finalizing, infer the target's business/industry attributes and add any missing research modules that are material.",
        "If the target is highly regulated, add policy, regulator, litigation, and compliance checks.",
        "If the target is cyclical or commodity-linked, add cycle position, inventory, capacity, pricing, and cost-curve checks.",
        "If the target depends on supply chains or hardware, add supplier concentration, bottleneck, lead-time, and capex checks.",
        "If the target depends on platforms, networks, or ecosystems, add take rate, retention, switching cost, and ecosystem health checks.",
        "If the target is high-growth or valuation-sensitive, add expectations, duration, rates sensitivity, and multiple-compression checks.",
        "If the target has China, export-control, or geopolitics exposure, add sanctions, trade policy, localization, and demand substitution checks.",
        "If options strategies could be relevant, discuss only reviewable strategy implications such as hedge or income ideas; do not create or submit orders.",
    ]
    if target_type in {"sector", "industry", "theme", "etf"}:
        return common_rules + [
            "For industries, identify representative leaders, challengers, ETFs, and second-order beneficiaries before making portfolio suggestions.",
            "For ETFs, inspect holdings, concentration, overlap, index methodology, fees, liquidity, and whether the ETF actually expresses the intended theme.",
        ]
    return common_rules + [
        "For companies, identify segment mix, margin drivers, balance-sheet quality, management incentives, and whether recent news changes the company thesis.",
        "For financial companies, add credit quality, funding cost, capital ratio, duration, and liquidity checks.",
        "For biotech or healthcare companies, add pipeline, trial, approval, reimbursement, and patent checks.",
    ]


def dedupe_lines(items: list[str]) -> list[str]:
    rows = []
    for item in items:
        text = str(item).strip()
        if text and text not in rows:
            rows.append(text)
    return rows


def task_target_label(task: dict[str, Any]) -> str:
    target_type = str(task.get("target_type") or "")
    if target_type in {"sector", "industry", "theme"} and task.get("sector"):
        return str(task["sector"])
    if task.get("symbol"):
        return str(task["symbol"])
    if task.get("sector"):
        return str(task["sector"])
    symbols = [str(item) for item in task.get("symbols", []) if str(item)]
    if symbols:
        return ", ".join(symbols)
    return str(task.get("target_type", "portfolio"))


def split_symbols(symbol: str) -> list[str]:
    return [item.strip() for item in str(symbol or "").split(",") if item.strip()]


def normalized_symbol_list(symbols: list[str]) -> list[str]:
    rows = []
    for symbol in symbols:
        normalized = normalize_symbol(symbol)
        if normalized and normalized not in rows:
            rows.append(normalized)
    return rows


def write_research_task(task: dict[str, Any], root: str | Path = "runs/research_tasks") -> Path:
    task_id = str(task.get("task_id", ""))
    if not task_id:
        raise ValueError("task_id is required")
    path = Path(root) / f"{task_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(task), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_research_task(task_id: str, root: str | Path = "runs/research_tasks") -> dict[str, Any]:
    path = Path(root) / f"{task_id}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def list_research_tasks(root: str | Path = "runs/research_tasks") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for item_path in path.glob("*.json"):
        try:
            rows.append(json.loads(item_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows


def update_research_task(
    task_id: str,
    status: str,
    memo: dict[str, Any] | None = None,
    root: str | Path = "runs/research_tasks",
) -> dict[str, Any]:
    if status not in VALID_RESEARCH_STATUS:
        raise ValueError(f"invalid research status: {status}")
    task = load_research_task(task_id, root)
    if not task:
        raise KeyError(f"research task not found: {task_id}")
    task["status"] = status
    task["updated_at"] = now_utc()
    if memo is not None:
        task["memo"] = memo
    write_research_task(task, root)
    return task
