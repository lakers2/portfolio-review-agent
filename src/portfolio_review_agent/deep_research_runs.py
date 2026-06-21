from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, now_utc, to_jsonable
from portfolio_review_agent.research_tasks import task_target_label


VALID_DEEP_RESEARCH_RUN_STATUS = {
    "queued",
    "instructions_ready",
    "external_running",
    "web_submitted",
    "results_ingested",
    "failed",
    "cancelled",
}


def build_deep_research_run(
    task: dict[str, Any],
    operator: str = "computer_use_gpt_deep_research",
) -> dict[str, Any]:
    if str(task.get("research_mode", "local")) != "deep_research":
        raise ValueError("task is not a deep_research task")
    package = dict(task.get("deep_research_package") or {})
    target = str(package.get("target") or task_target_label(task))
    task_id = str(task.get("task_id", ""))
    if not task_id:
        raise ValueError("task_id is required")
    created_at = now_utc()
    run_id = new_id("drun")
    result_endpoint = "/v1/portfolio-review/research-tasks/deep-research-results"
    return {
        "run_id": run_id,
        "task_id": task_id,
        "created_at": created_at,
        "updated_at": created_at,
        "status": "instructions_ready",
        "operator": operator,
        "target": target,
        "question": str(task.get("question", "")),
        "brief": str(package.get("brief") or task.get("deep_research_brief", "")),
        "output_language": str(package.get("output_language") or "zh-CN"),
        "language_instructions": list(package.get("language_instructions") or []),
        "research_questions": list(package.get("research_questions") or []),
        "search_queries": list(package.get("search_queries") or []),
        "source_targets": list(package.get("source_targets") or []),
        "evaluation_checklist": list(package.get("evaluation_checklist") or []),
        "template_type": str(package.get("template_type") or ""),
        "research_template": dict(package.get("research_template") or {}),
        "structured_output_contract": dict(package.get("structured_output_contract") or {}),
        "dynamic_expansion_rules": list(package.get("dynamic_expansion_rules") or []),
        "decision_framework": dict(package.get("decision_framework") or {}),
        "requested_tools": list(package.get("requested_tools") or task.get("requested_tools") or []),
        "execution_instructions": build_execution_instructions(target, result_endpoint, run_id, task_id),
        "result_endpoint": result_endpoint,
        "result_payload_template": {
            "task_id": task_id,
            "run_id": run_id,
            "title": f"深度调研结果：{target}",
            "summary": "",
            "report_markdown": "",
            "impact_direction": "neutral",
            "confidence": "unknown",
            "structured_analysis": build_structured_analysis_template(package),
            "sources": [
                {
                    "title": "",
                    "url": "",
                    "content": "",
                    "impact_direction": "neutral",
                    "confidence": "unknown",
                }
            ],
        },
        "status_history": [
            {
                "status": "instructions_ready",
                "changed_at": created_at,
                "note": "External research instructions created.",
            }
        ],
        "result_source_count": 0,
        "result_suggestion_count": 0,
        "result_refs": [],
        "notes": "",
        "live_trading": "forbidden",
    }


def build_operator_package(run: dict[str, Any], api_base: str = "http://127.0.0.1:8090") -> dict[str, Any]:
    result_endpoint = str(run.get("result_endpoint") or "/v1/portfolio-review/research-tasks/deep-research-results")
    status_endpoint = "/v1/portfolio-review/deep-research-runs/status"
    api_base = api_base.rstrip("/")
    return {
        "run_id": str(run.get("run_id", "")),
        "task_id": str(run.get("task_id", "")),
        "created_at": now_utc(),
        "operator": str(run.get("operator", "")),
        "target": str(run.get("target", "")),
        "question": str(run.get("question", "")),
        "output_language": str(run.get("output_language") or "zh-CN"),
        "prompt_markdown": build_operator_prompt(run, api_base=api_base),
        "result_endpoint_url": f"{api_base}{result_endpoint}",
        "status_endpoint_url": f"{api_base}{status_endpoint}",
        "status_payload_templates": {
            "external_running": {
                "run_id": str(run.get("run_id", "")),
                "status": "external_running",
                "note": "External GPT Deep Research workflow started.",
            },
            "failed": {
                "run_id": str(run.get("run_id", "")),
                "status": "failed",
                "note": "",
            },
            "web_submitted": {
                "run_id": str(run.get("run_id", "")),
                "status": "web_submitted",
                "note": "Submitted to ChatGPT Deep Research web app.",
                "conversation_url": "",
            },
            "cancelled": {
                "run_id": str(run.get("run_id", "")),
                "status": "cancelled",
                "note": "",
            },
        },
        "result_payload_template": dict(run.get("result_payload_template") or {}),
        "live_trading": "forbidden",
    }


def build_operator_prompt(run: dict[str, Any], api_base: str = "http://127.0.0.1:8090") -> str:
    api_base = api_base.rstrip("/")
    result_endpoint = str(run.get("result_endpoint") or "/v1/portfolio-review/research-tasks/deep-research-results")
    status_endpoint = "/v1/portfolio-review/deep-research-runs/status"
    lines = [
        "# Deep Research Run",
        "",
        f"Run ID: {run.get('run_id', '')}",
        f"Task ID: {run.get('task_id', '')}",
        f"Target: {run.get('target', '')}",
        f"Question: {run.get('question', '')}",
        "",
        "## 输出语言 / Output Language",
        f"- output_language: {run.get('output_language') or 'zh-CN'}",
    ]
    language_instructions = list(run.get("language_instructions") or [])
    if not language_instructions:
        language_instructions = [
            "Deep Research 的研究笔记、阶段性判断、最终报告和 JSON 中的自然语言字段必须使用简体中文。",
            "股票代码、公司名、产品名、来源标题、财务指标和必要英文术语可以保留原文。",
            "引用英文来源时，用中文概括其事实和影响，不要整段复制英文原文。",
        ]
    lines.extend(f"- {item}" for item in language_instructions)
    lines.extend(
        [
            "",
            "## Web GPT Mode / 网页 GPT 模式",
            "- Before starting Deep Research in the ChatGPT web app, switch the web GPT mode/model to Pro.",
            "- Confirm Deep Research is selected after switching to Pro; if Pro mode is unavailable, stop and report the blocker instead of submitting.",
            "- Do not paste private portfolio/account data into ChatGPT unless the user has explicitly authorized that exact data transfer.",
            "",
        "## Brief",
        str(run.get("brief", "")),
        "",
        "## Research Questions",
        ]
    )
    lines.extend(f"- {item}" for item in run.get("research_questions", []) or [])
    lines.extend(["", "## Search Queries"])
    lines.extend(f"- {item}" for item in run.get("search_queries", []) or [])
    lines.extend(["", "## Source Targets"])
    lines.extend(f"- {item}" for item in run.get("source_targets", []) or [])
    research_template = dict(run.get("research_template") or {})
    if research_template:
        lines.extend(["", f"## Research Template: {run.get('template_type') or research_template.get('template_type') or 'general'}"])
        lines.extend(["", "### Agent Behavior"])
        lines.extend(f"- {item}" for item in research_template.get("agent_behavior", []) or [])
        lines.extend(["", "### Analysis Sections"])
        lines.extend(f"- {item}" for item in research_template.get("analysis_sections", []) or [])
        lines.extend(["", "### Artifact Plan"])
        lines.extend(f"- {item}" for item in research_template.get("artifact_plan", []) or [])
        lines.extend(["", "### Context Controls"])
        lines.extend(f"- {item}" for item in research_template.get("context_controls", []) or [])
        lines.extend(["", "### Output Requirements"])
        lines.extend(f"- {item}" for item in research_template.get("output_requirements", []) or [])
    structured_contract = dict(run.get("structured_output_contract") or {})
    if structured_contract:
        lines.extend(["", "## Required Structured Output / 强约束输出模板"])
        lines.extend(
            [
                "- 必须按照下面 required_sections 的顺序输出完整章节；不要删除、重命名、合并章节。",
                "- 每个章节都必须填写 required_fields；如果证据不足，字段值写 evidence_insufficient，并说明缺什么证据。",
                "- 每个重要结论必须至少连接一个 source_summaries 条目；不能只给观点。",
                "- 最终 POST 的 JSON 必须包含 structured_analysis，并且 sections 的 key 必须与 required_sections 完全一致。",
            ]
        )
        for item in structured_contract.get("instructions", []) or []:
            lines.append(f"- {item}")
        lines.extend(["", "### Required Sections"])
        for section in structured_contract.get("required_sections", []) or []:
            fields = ", ".join(section.get("required_fields", []) or [])
            lines.append(f"- {section.get('key', '')}: {section.get('title', '')} | required_fields: {fields}")
        lines.extend(["", "### Final JSON Required Fields"])
        lines.extend(f"- {item}" for item in structured_contract.get("final_json_required_fields", []) or [])
        lines.extend(["", "### Structured Output Contract JSON", "```json"])
        lines.append(json.dumps(to_jsonable(structured_contract), indent=2, sort_keys=True, ensure_ascii=False))
        lines.append("```")
    dynamic_rules = list(run.get("dynamic_expansion_rules") or [])
    if dynamic_rules:
        lines.extend(["", "## Dynamic Expansion Rules"])
        lines.extend(f"- {item}" for item in dynamic_rules)
    lines.extend(["", "## Evaluation Checklist"])
    lines.extend(f"- {item}" for item in run.get("evaluation_checklist", []) or [])
    lines.extend(
        [
            "",
            "## Safety",
            "- Do not place, prepare, simulate, modify, or cancel broker orders.",
            "- Return research conclusions only. The portfolio app is real-account read-only.",
            "",
            "## Result Contract",
            f"- Mark the run as started by POSTing to {api_base}{status_endpoint}.",
            f"- When complete, POST the structured result to {api_base}{result_endpoint}.",
            "- Use impact_direction as one of: supports_thesis, weakens_thesis, contradicts_thesis, neutral.",
            "- Use confidence as one of: high, medium, low, unknown.",
            "- Include report_markdown with the complete final Deep Research memo in Markdown so the app can preserve the original report.",
            "",
            "## Result Payload Template",
            "```json",
            json.dumps(to_jsonable(run.get("result_payload_template") or {}), indent=2, sort_keys=True),
            "```",
        ]
    )
    return "\n".join(lines).strip() + "\n"


def build_structured_analysis_template(package: dict[str, Any]) -> dict[str, Any]:
    contract = dict(package.get("structured_output_contract") or {})
    sections = {}
    for section in contract.get("required_sections", []) or []:
        key = str(section.get("key", ""))
        if not key:
            continue
        fields = {str(field): "" for field in section.get("required_fields", []) or []}
        sections[key] = {
            "title": str(section.get("title", "")),
            **fields,
            "source_refs": [],
            "impact_direction": "neutral",
            "confidence": "unknown",
        }
    return {
        "template_type": str(package.get("template_type") or ""),
        "current_stance": "neutral",
        "confidence": "unknown",
        "one_sentence_decision": "",
        "sections": sections,
        "watch_variables": [],
        "related_companies_or_etfs": [],
        "source_summaries": [
            {
                "title": "",
                "url": "",
                "source_type": "",
                "published_at": "",
                "summary": "",
                "supports_section_keys": [],
                "impact_direction": "neutral",
                "confidence": "unknown",
            }
        ],
        "open_questions": [],
    }


def write_operator_package(
    run: dict[str, Any],
    root: str | Path = "runs/deep_research_operator_packages",
    api_base: str = "http://127.0.0.1:8090",
) -> dict[str, str]:
    run_id = str(run.get("run_id", ""))
    if not run_id:
        raise ValueError("run_id is required")
    package = build_operator_package(run, api_base=api_base)
    directory = Path(root) / run_id
    directory.mkdir(parents=True, exist_ok=True)
    prompt_path = directory / "prompt.md"
    template_path = directory / "result_payload_template.json"
    package_path = directory / "package.json"
    handoff_path = directory / "computer_use_handoff.md"
    prompt_path.write_text(str(package["prompt_markdown"]), encoding="utf-8")
    template_path.write_text(
        json.dumps(to_jsonable(package["result_payload_template"]), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    package_path.write_text(json.dumps(to_jsonable(package), indent=2, sort_keys=True), encoding="utf-8")
    handoff_path.write_text(build_computer_use_handoff(package), encoding="utf-8")
    return {
        "directory": str(directory),
        "prompt": str(prompt_path),
        "result_payload_template": str(template_path),
        "package": str(package_path),
        "computer_use_handoff": str(handoff_path),
    }


def build_execution_instructions(target: str, result_endpoint: str, run_id: str, task_id: str) -> list[str]:
    return [
        f"Run GPT Deep Research for {target} using the research questions and search queries in this package.",
        "Use the ChatGPT web app in Pro mode before selecting/submitting Deep Research.",
        "Prioritize credible primary or high-quality secondary sources; separate facts from interpretation.",
        "Identify whether the new evidence supports, weakens, contradicts, or is neutral to the thesis.",
        "Return concise conclusions plus source summaries; do not place, prepare, or simulate broker orders.",
        f"When complete, post the structured result to {result_endpoint} with task_id={task_id} and run_id={run_id}.",
    ]


def build_computer_use_handoff(package: dict[str, Any]) -> str:
    run_id = str(package.get("run_id", ""))
    task_id = str(package.get("task_id", ""))
    target = str(package.get("target", ""))
    result_url = str(package.get("result_endpoint_url", ""))
    status_url = str(package.get("status_endpoint_url", ""))
    template = json.dumps(to_jsonable(package.get("result_payload_template") or {}), indent=2, sort_keys=True)
    return f"""# Computer Use Deep Research Handoff

Run ID: {run_id}
Task ID: {task_id}
Target: {target}

## Boundary

- This workflow is research-only.
- Do not open, modify, submit, simulate, or cancel any broker order.
- If the operator must paste user portfolio or financial information into an external website, get explicit user confirmation first.

## Operator Steps

1. Open the user's preferred GPT Deep Research surface in an already authenticated browser session.
2. Switch the ChatGPT web app to Pro mode/model.
3. Select Deep Research after Pro mode is active.
4. Paste the prompt from `prompt.md`.
5. Start Deep Research only after confirming any sensitive-data transmission requirement is satisfied.
6. After the prompt is submitted, POST `status=web_submitted` plus the ChatGPT conversation URL to `{status_url}`.
7. When the external research is complete, convert the conclusion into the JSON contract below.
8. POST a status update to `{status_url}` if the run fails or is cancelled.
9. POST the completed result JSON to `{result_url}` or save it into `runs/deep_research_results_inbox/`.

## Result Payload Template

```json
{template}
```
"""


def write_deep_research_run(run: dict[str, Any], root: str | Path = "runs/deep_research_runs") -> Path:
    run_id = str(run.get("run_id", ""))
    if not run_id:
        raise ValueError("run_id is required")
    path = Path(root) / f"{run_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(run), indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_deep_research_run(run_id: str, root: str | Path = "runs/deep_research_runs") -> dict[str, Any]:
    path = Path(root) / f"{run_id}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def list_deep_research_runs(root: str | Path = "runs/deep_research_runs") -> list[dict[str, Any]]:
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


def update_deep_research_run_status(
    run_id: str,
    status: str,
    note: str = "",
    root: str | Path = "runs/deep_research_runs",
    result_source_count: int | None = None,
    result_suggestion_count: int | None = None,
    result_refs: list[str] | None = None,
    web_submission: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if status not in VALID_DEEP_RESEARCH_RUN_STATUS:
        raise ValueError(f"invalid deep research run status: {status}")
    run = load_deep_research_run(run_id, root)
    if not run:
        raise KeyError(f"deep research run not found: {run_id}")
    changed_at = now_utc()
    run["status"] = status
    run["updated_at"] = changed_at
    if note:
        run["notes"] = note
    if result_source_count is not None:
        run["result_source_count"] = result_source_count
    if result_suggestion_count is not None:
        run["result_suggestion_count"] = result_suggestion_count
    if result_refs is not None:
        run["result_refs"] = result_refs
    if web_submission is not None:
        existing = dict(run.get("web_submission") or {})
        existing.update({str(k): v for k, v in web_submission.items() if v is not None})
        run["web_submission"] = existing
    history = list(run.get("status_history") or [])
    history.insert(0, {"status": status, "changed_at": changed_at, "note": note})
    run["status_history"] = history
    write_deep_research_run(run, root)
    return run
