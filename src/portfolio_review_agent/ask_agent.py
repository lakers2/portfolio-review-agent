from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from portfolio_review_agent.company_memory import list_company_summaries
from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.market_data import UnconfiguredMarketDataAdapter
from portfolio_review_agent.models import to_jsonable
from portfolio_review_agent.portfolio_review import summarize_reviews
from portfolio_review_agent.risk_analytics import build_latest_risk_analytics
from portfolio_review_agent.risk_policy import load_risk_policy
from portfolio_review_agent.strategy_portfolio_impact import load_latest_review_payload
from portfolio_review_agent.thesis import load_thesis_registry
from portfolio_review_agent.trade_journal import list_trade_journal_entries
from portfolio_review_agent.user_memory import build_memory_entry, load_user_memory, upsert_memory_entries


SESSION_DIR = "ask_sessions"
AUDIT_DIR = "ask_audit"


@dataclass(frozen=True)
class AskRuntime:
    runs_root: str = "runs"
    thesis_registry_path: str = "data/thesis_registry.json"
    risk_policy_path: str = "data/risk_policy.json"


def create_session_id() -> str:
    return f"ask_{int(time.time() * 1000)}_{uuid4().hex[:8]}"


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ask_chat(
    message: str,
    *,
    runtime: AskRuntime | None = None,
    mode: str = "qa",
    permission_mode: str = "yolo",
    session_id: str | None = None,
    company: str = "",
) -> dict:
    runtime = runtime or AskRuntime()
    session_id = session_id or create_session_id()
    context = build_ask_context(message, runtime=runtime, company=company)
    tool_results: list[dict] = []
    approvals: list[dict] = []
    for plan in plan_tools(message, context, mode=mode):
        if permission_mode == "confirm" or is_hard_gated(plan["tool"]):
            approvals.append(
                {
                    "approval_id": f"approval_{uuid4().hex[:10]}",
                    "tool": plan["tool"],
                    "input": plan["input"],
                    "reason": plan["reason"],
                    "status": "pending",
                }
            )
            append_audit(runtime, session_id, plan["tool"], permission_mode, plan["input"], {"approval": "pending"})
            continue
        output = execute_tool(plan, context, runtime=runtime, session_id=session_id, permission_mode=permission_mode)
        tool_results.append({"tool": plan["tool"], "output": output})

    answer = create_answer(message, mode=mode, context=context, tool_results=tool_results, approvals=approvals)
    if mode == "agent" and permission_mode == "yolo":
        memory = write_memory_candidate(runtime, session_id, message, answer["text"])
        tool_results.append({"tool": "write_memory", "output": memory})
        append_audit(runtime, session_id, "write_memory", permission_mode, {"source": "auto"}, memory)

    append_session_event(runtime, session_id, {"role": "user", "message": message, "mode": mode, "permission_mode": permission_mode})
    append_session_event(
        runtime,
        session_id,
        {
            "role": "assistant",
            "text": answer["text"],
            "provider": answer["provider"],
            "sources": context["sources"],
            "tool_results": summarize_tool_results(tool_results),
            "approvals": approvals,
        },
    )
    return {
        "session_id": session_id,
        "answer": answer["text"],
        "provider": answer["provider"],
        "sources": context["sources"],
        "tool_results": summarize_tool_results(tool_results),
        "approvals": approvals,
        "live_trading": "forbidden",
    }


def build_ask_context(message: str, *, runtime: AskRuntime, company: str = "") -> dict:
    root = Path(runtime.runs_root)
    latest_review = load_latest_review_payload(runtime.runs_root)
    review_summary = summarize_reviews(root / "portfolio_reviews", limit=5)
    user_memory = load_user_memory(root / "user_memory")
    risk_policy = load_risk_policy(runtime.risk_policy_path)
    risk_analytics = build_latest_risk_analytics(root / "portfolio_reviews")
    thesis = load_thesis_registry(runtime.thesis_registry_path)
    company_summaries = list_company_summaries(root / "company_memory")
    trade_journal = list_trade_journal_entries(root / "trade_journal")
    symbol = normalize_symbol(company or infer_symbol(message, latest_review, thesis))
    company_memory = [
        item for item in company_summaries if normalize_symbol(str(item.get("symbol", ""))) == normalize_symbol(symbol)
    ]
    return {
        "message": message,
        "symbol": symbol,
        "latest_review": latest_review,
        "review_summary": review_summary,
        "user_memory": user_memory,
        "risk_policy": to_jsonable(risk_policy),
        "risk_analytics": risk_analytics,
        "thesis": {key: to_jsonable(value) for key, value in thesis.items()},
        "company_memory": company_memory,
        "trade_journal": trade_journal[:20],
        "sources": [
            "runs/portfolio_reviews/latest.json",
            "runs/user_memory/",
            "runs/company_memory/",
            "runs/trade_journal/",
            runtime.thesis_registry_path,
            runtime.risk_policy_path,
        ],
        "live_trading": "forbidden",
    }


def plan_tools(message: str, context: dict, *, mode: str) -> list[dict]:
    text = message.lower()
    symbol = context.get("symbol") or "PORTFOLIO"
    plans = [
        {"tool": "read_portfolio_context", "input": {}, "reason": "回答需要读取最新组合复盘、风险和持仓上下文。"},
        {"tool": "read_user_memory", "input": {}, "reason": "回答需要结合用户长期记忆、风格和 guardrails。"},
    ]
    if symbol and symbol != "PORTFOLIO":
        plans.append({"tool": "read_company_memory", "input": {"symbol": symbol}, "reason": "回答涉及单个标的，需要读取公司记忆和 thesis。"})
    if any(token in text for token in ["价格", "行情", "quote", "加仓", "减仓", "买", "卖"]):
        plans.append({"tool": "get_market_quote", "input": {"symbol": symbol}, "reason": "投资建议需要行情状态；未配置 provider 时会明确降级。"})
    if mode == "agent" and any(token in text for token in ["交易计划", "加仓", "减仓", "买", "卖", "仓位"]):
        plans.append({"tool": "generate_trade_plan", "input": {"symbol": symbol}, "reason": "问题涉及仓位或交易动作，需要生成条件式交易计划。"})
    if mode == "agent" and any(token in text for token in ["组合", "风险", "集中", "仓位"]):
        plans.append({"tool": "generate_portfolio_risk_review", "input": {}, "reason": "问题涉及组合层面风险。"})
    if mode == "agent" and any(token in text for token in ["记住", "memory", "偏好"]):
        plans.append({"tool": "write_memory", "input": {"message": message}, "reason": "用户要求记录长期记忆。"})
    if mode == "agent" and any(token in text for token in ["真实下单", "下单", "place order", "real order"]):
        plans.append({"tool": "prepare_real_order", "input": {"symbol": symbol}, "reason": "真实下单属于 hard gate；只生成草稿且不提交。"})
    return plans


def execute_tool(plan: dict, context: dict, *, runtime: AskRuntime, session_id: str, permission_mode: str) -> dict:
    tool = plan["tool"]
    if tool == "read_portfolio_context":
        output = {
            "latest_review": context["latest_review"],
            "risk_analytics": context["risk_analytics"],
            "review_summary": context["review_summary"],
        }
    elif tool == "read_user_memory":
        output = context["user_memory"]
    elif tool == "read_company_memory":
        output = {"company_memory": context["company_memory"], "thesis": context["thesis"].get(context["symbol"], {})}
    elif tool == "get_market_quote":
        output = {"quote": UnconfiguredMarketDataAdapter().get_quote(str(plan["input"].get("symbol", "")))}
    elif tool == "generate_trade_plan":
        output = generate_trade_plan(context)
    elif tool == "generate_portfolio_risk_review":
        output = generate_portfolio_risk_review(context)
    elif tool == "write_memory":
        output = write_memory_candidate(runtime, session_id, str(plan["input"].get("message", "")), "User requested memory update.")
    elif tool == "prepare_real_order":
        output = {
            "status": "prepared_not_submitted",
            "hard_gated": True,
            "live_trading": "forbidden",
            "message": "Portfolio Review Agent forbids live trading. This is only an order-review draft.",
            "draft": {"symbol": context.get("symbol", ""), "action": "review_only"},
        }
    else:
        output = {"error": f"unknown tool {tool}"}
    append_audit(runtime, session_id, tool, permission_mode, plan.get("input", {}), summarize(output))
    return output


def generate_trade_plan(context: dict) -> dict:
    symbol = context.get("symbol", "PORTFOLIO")
    latest_review = context.get("latest_review") or {}
    positions = latest_review.get("positions", []) if isinstance(latest_review, dict) else []
    position = next((item for item in positions if normalize_symbol(str(item.get("symbol", ""))) == normalize_symbol(symbol)), {})
    weight = float(position.get("weight") or 0)
    max_weight = float((context.get("risk_policy") or {}).get("max_single_position_weight", 0.2) or 0.2)
    return {
        "symbol": symbol,
        "current_weight": weight,
        "max_weight": max_weight,
        "stance": "avoid_adding_until_risk_reviewed" if weight >= max_weight else "conditional_review_only",
        "add_conditions": [
            "Thesis is current and not contradicted by latest review evidence.",
            "Position remains below configured concentration guardrail.",
            "Write expected upside, invalidation, and post-trade review trigger before action.",
        ],
        "invalidations": [
            "Thesis record is stale or missing.",
            "Risk analytics flags concentration or option exposure that is not explained.",
            "New evidence weakens the original business or portfolio role.",
        ],
        "live_trading": "forbidden",
    }


def generate_portfolio_risk_review(context: dict) -> dict:
    risk = context.get("risk_analytics") or {}
    latest_review = context.get("latest_review") or {}
    positions = latest_review.get("positions", []) if isinstance(latest_review, dict) else []
    risk_notes = risk.get("risk_notes") or latest_review.get("risk_warnings") or []
    return {
        "position_count": len(positions),
        "risk_notes": risk_notes[:8],
        "option_contracts": risk.get("option_contracts", 0),
        "summary": first_text(risk_notes) or "No current risk note found. Run a fresh portfolio review if this looks stale.",
        "live_trading": "forbidden",
    }


def create_answer(message: str, *, mode: str, context: dict, tool_results: list[dict], approvals: list[dict]) -> dict:
    if os.environ.get("OPENAI_API_KEY"):
        try:
            return {"provider": "openai", "text": openai_answer(message, mode=mode, context=context, tool_results=tool_results)}
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError):
            pass
    return {"provider": "local_mock", "text": local_answer(mode=mode, context=context, tool_results=tool_results, approvals=approvals)}


def openai_answer(message: str, *, mode: str, context: dict, tool_results: list[dict]) -> str:
    payload = {
        "model": os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a local-first portfolio review Ask Agent. Answer in Chinese. "
                    "Live trading is forbidden. Provide research suggestions only. "
                    "Always include: 结论, 依据, 风险, 反证条件, 下一步."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"message": message, "mode": mode, "context": summarize(context, limit=20000), "tool_results": summarize(tool_results, limit=12000)},
                    ensure_ascii=False,
                ),
            },
        ],
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    return str(result["choices"][0]["message"]["content"]).strip()


def local_answer(*, mode: str, context: dict, tool_results: list[dict], approvals: list[dict]) -> str:
    symbol = context.get("symbol") or "PORTFOLIO"
    latest_review = context.get("latest_review") or {}
    positions = latest_review.get("positions", []) if isinstance(latest_review, dict) else []
    trade_plan = tool_output(tool_results, "generate_trade_plan")
    risk_review = tool_output(tool_results, "generate_portfolio_risk_review")
    quote = tool_output(tool_results, "get_market_quote")
    top_position = positions[0].get("symbol", "") if positions else "暂无最新持仓"
    return "\n".join(
        item
        for item in [
            "## 结论",
            (
                f"{symbol} 的回答基于当前本地复盘、用户记忆和风险规则。"
                "这是研究/复盘建议，不是下单指令；live trading 仍然 forbidden。"
            ),
            "## 依据",
            f"- 最新组合持仓数：{len(positions)}；第一持仓：{top_position}。",
            f"- 用户记忆条目：{len((context.get('user_memory') or {}).get('memory_entries', []))}。",
            f"- 行情状态：{json.dumps(quote, ensure_ascii=False)[:260] if quote else '本轮未读取行情。'}",
            f"- 交易计划：{trade_plan.get('stance')}，当前仓位 {trade_plan.get('current_weight')} / 上限 {trade_plan.get('max_weight')}。" if trade_plan else "",
            f"- 组合风险：{risk_review.get('summary')}" if risk_review else "",
            "## 风险",
            "- 如果还没有生成最新 portfolio review，回答会降级到已有 runs 数据。",
            "- 未配置行情 provider 时，价格相关问题只能作为框架讨论。",
            "- 系统禁止真实下单，只能生成复盘和行动条件。",
            "## 反证条件",
            *[f"- {item}" for item in (trade_plan.get("invalidations", []) if trade_plan else ["Thesis 缺失或过期。", "组合风险超出既定 guardrail。"])],
            "## 下一步",
            *[f"- {item}" for item in (trade_plan.get("add_conditions", []) if trade_plan else [])],
            "- 需要执行前，先补全 thesis、风险上限和交易日志草稿。",
            "- 可以在 Agent + Confirm 模式下逐项批准读取上下文或写入 memory。",
            f"- 待确认工具：{len(approvals)} 个。" if approvals else "",
        ]
        if item
    )


def list_ask_sessions(runs_root: str | Path) -> list[dict]:
    root = Path(runs_root) / SESSION_DIR
    if not root.exists():
        return []
    sessions = []
    for file in sorted(root.glob("*.jsonl"), reverse=True):
        first = first_jsonl(file)
        sessions.append(
            {
                "session_id": file.stem,
                "created_at": first.get("timestamp", file.stem),
                "preview": first.get("message") or first.get("text") or "",
            }
        )
    return sessions


def load_ask_session(runs_root: str | Path, session_id: str) -> list[dict]:
    file = safe_run_path(runs_root, SESSION_DIR, f"{session_id}.jsonl")
    if not file.exists():
        return []
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_session_event(runtime: AskRuntime, session_id: str, event: dict) -> None:
    append_jsonl(Path(runtime.runs_root) / SESSION_DIR / f"{session_id}.jsonl", {"timestamp": now_iso(), **event})


def append_audit(runtime: AskRuntime, session_id: str, tool: str, permission_mode: str, input_summary: Any, output_summary: Any) -> None:
    append_jsonl(
        Path(runtime.runs_root) / AUDIT_DIR / f"{time.strftime('%Y-%m-%d', time.gmtime())}.jsonl",
        {
            "timestamp": now_iso(),
            "session_id": session_id,
            "tool": tool,
            "permission_mode": permission_mode,
            "input": summarize(input_summary),
            "output": summarize(output_summary),
            "live_trading": "forbidden",
        },
    )


def list_ask_audit(runs_root: str | Path, limit: int = 50) -> list[dict]:
    root = Path(runs_root) / AUDIT_DIR
    rows = []
    for file in sorted(root.glob("*.jsonl"), reverse=True):
        rows.extend(json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip())
        if len(rows) >= limit:
            break
    return rows[-limit:][::-1]


def write_memory_candidate(runtime: AskRuntime, session_id: str, message: str, answer: str) -> dict:
    entry = build_memory_entry(
        category="focus_area",
        text=f"User asked: {message[:300]}\nAgent answer: {answer[:500]}",
        source_type="ask_agent",
        source_ref=session_id,
        evidence="Captured from Ask Agent conversation.",
        confidence="medium",
        strength=0.5,
        tags=["ask_agent"],
    )
    return upsert_memory_entries([entry], Path(runtime.runs_root) / "user_memory")


def is_hard_gated(tool: str) -> bool:
    return tool in {"prepare_real_order", "place_real_order", "run_shell", "delete_history"}


def infer_symbol(message: str, latest_review: dict, thesis: dict) -> str:
    upper = message.upper()
    for symbol in thesis:
        plain = symbol.split(".")[-1].upper()
        if plain and plain in upper:
            return symbol
    for position in latest_review.get("positions", []) if isinstance(latest_review, dict) else []:
        symbol = str(position.get("symbol", ""))
        if symbol and symbol.split(".")[-1].upper() in upper:
            return symbol
    return "PORTFOLIO"


def normalize_symbol(symbol: str) -> str:
    text = str(symbol or "").upper().strip()
    if not text or text == "PORTFOLIO":
        return "PORTFOLIO"
    return text if "." in text else f"US.{text}"


def tool_output(tool_results: list[dict], tool: str) -> dict:
    for result in tool_results:
        if result.get("tool") == tool and isinstance(result.get("output"), dict):
            return result["output"]
    return {}


def summarize_tool_results(results: list[dict]) -> list[dict]:
    return [{"tool": item.get("tool"), "output": summarize(item.get("output"))} for item in results]


def summarize(value: Any, limit: int = 1200) -> Any:
    text = json.dumps(to_jsonable(value), ensure_ascii=False, sort_keys=True)
    if len(text) <= limit:
        return value
    return text[:limit] + "..."


def first_text(items: list[Any]) -> str:
    for item in items:
        text = str(item).strip()
        if text:
            return text
    return ""


def first_jsonl(file: Path) -> dict:
    try:
        for line in file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                return json.loads(line)
    except (OSError, json.JSONDecodeError):
        return {}
    return {}


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(to_jsonable(row), ensure_ascii=False) + "\n")


def safe_run_path(runs_root: str | Path, *parts: str) -> Path:
    root = Path(runs_root).resolve()
    path = (root / Path(*parts)).resolve()
    if root != path and root not in path.parents:
        raise ValueError("path escapes runs root")
    return path
