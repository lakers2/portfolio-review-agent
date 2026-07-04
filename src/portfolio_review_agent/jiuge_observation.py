from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from portfolio_review_agent.evidence_queue import upsert_evidence_item
from portfolio_review_agent.information_import import write_information_analysis
from portfolio_review_agent.information_inbox import build_account_information_impact
from portfolio_review_agent.investment_suggestions import suggestion_from_information_analysis, write_investment_suggestion
from portfolio_review_agent.models import to_jsonable
from portfolio_review_agent.source_ingestion import (
    build_source_item,
    source_to_information_analysis,
    write_source_item,
)
from portfolio_review_agent.strategy_portfolio_impact import load_latest_review_payload


DEFAULT_CAPTURE_ROOT = Path("/Users/welcome/Documents/auto-long-screenshot")
DEFAULT_JIUGE_SCHEDULE = [
    {"hour": 9, "minute": 30},
    {"hour": 11, "minute": 0},
    {"hour": 14, "minute": 30},
    {"hour": 21, "minute": 30},
    {"hour": 23, "minute": 0},
]
SOURCE_TYPE = "jiuge_observation"
SKILL_NAME = "capture-wechat-miniprogram-note"


@dataclass(frozen=True)
class JiugeMarkdownNote:
    path: Path
    title: str
    content: str
    raw_markdown: str
    captured_at: str
    screenshots: list[str]


def run_jiuge_observation_import(
    capture_root: str | Path = DEFAULT_CAPTURE_ROOT,
    runs_root: str | Path = "runs",
    capture_command: str = "",
) -> dict[str, Any]:
    root = Path(capture_root)
    runs = Path(runs_root)
    command_result = run_capture_command(capture_command, root) if capture_command else {}
    notes = discover_markdown_notes(root)
    imported = []
    skipped = []
    for note in notes:
        result = ingest_markdown_note(note, runs)
        if result.get("imported"):
            imported.append(result)
        else:
            skipped.append(result)
    return {
        "capture_root": str(root),
        "runs_root": str(runs),
        "skill": SKILL_NAME,
        "notes_found": len(notes),
        "imported": len(imported),
        "skipped": len(skipped),
        "command": command_result,
        "results": imported + skipped,
    }


def run_capture_command(command: str, cwd: Path) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=str(cwd) if cwd.exists() else None,
        shell=True,
        check=False,
        text=True,
        capture_output=True,
        timeout=1800,
    )
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout[-4000:],
        "stderr": completed.stderr[-4000:],
    }


def discover_markdown_notes(capture_root: str | Path) -> list[JiugeMarkdownNote]:
    root = Path(capture_root)
    if not root.exists():
        return []
    notes = []
    for path in sorted(root.glob("*.md"), key=lambda item: (item.stat().st_mtime, item.name)):
        if path.name.endswith("-ocr.md"):
            continue
        note = parse_markdown_note(path)
        if note.content:
            notes.append(note)
    return notes


def parse_markdown_note(path: str | Path) -> JiugeMarkdownNote:
    note_path = Path(path)
    raw = note_path.read_text(encoding="utf-8")
    title = extract_title(raw) or note_path.stem.replace("-", " ")
    content = extract_body_text(raw)
    captured_at = extract_captured_at(raw) or ""
    screenshots = extract_screenshots(raw)
    return JiugeMarkdownNote(
        path=note_path,
        title=title,
        content=content,
        raw_markdown=raw,
        captured_at=captured_at,
        screenshots=screenshots,
    )


def ingest_markdown_note(note: JiugeMarkdownNote, runs_root: str | Path) -> dict[str, Any]:
    runs = Path(runs_root)
    source = build_source_item(
        source_type=SOURCE_TYPE,
        title=note.title,
        content=note.content,
        published_at=note.captured_at,
        tags=["jiuge_observation", "wechat_miniprogram", SKILL_NAME],
        fetch_metadata={
            "capture_file": str(note.path),
            "capture_root": str(note.path.parent),
            "source_screenshots": note.screenshots,
            "skill": SKILL_NAME,
        },
    )
    source["raw_content"] = note.raw_markdown
    source["codex_analysis"] = "已通过微信小程序长截图 OCR 流程导入，并进入系统信息分析链路。"
    source_path = write_source_item(source, runs / "sources")
    if source.get("dedupe_status") != "unique":
        return {
            "imported": False,
            "reason": "duplicate",
            "source_id": source.get("source_id", ""),
            "source_path": str(source_path),
            "note_path": str(note.path),
        }

    latest_review = load_latest_review(runs)
    account_impact = build_account_information_impact(source, latest_review)
    analysis = source_to_information_analysis(
        source,
        primary_symbol=str(account_impact.get("primary_symbol") or ""),
        related_symbols=[str(item) for item in account_impact.get("related_symbols", [])],
        sector_tags=[str(item) for item in account_impact.get("matched_themes", [])],
        impact_direction="neutral",
        confidence="unknown",
    )
    analysis["account_impact"] = account_impact
    analysis["memory_policy"] = {
        "source_layer": "jiuge_observation_auto_capture",
        "memory_status": "not_promoted",
        "promote_to_company_memory": False,
        "promote_to_theme_memory": False,
    }
    written_analysis_path = write_information_analysis(analysis, runs / "information_analyses")
    evidence = upsert_evidence_item(analysis, runs / "evidence_queue")
    suggestion = suggestion_from_information_analysis(analysis, evidence=evidence)
    suggestion["source_origin"] = "jiuge_observation_auto_capture"
    if account_impact.get("summary"):
        suggestion["account_impact"] = account_impact
        suggestion["rationale"] = f"{suggestion.get('rationale', '')}\n\nAccount impact: {account_impact['summary']}".strip()
    suggestion_path = write_investment_suggestion(suggestion, runs / "investment_suggestions")
    return {
        "imported": True,
        "source": source,
        "source_path": str(source_path),
        "analysis": analysis,
        "analysis_path": str(written_analysis_path),
        "evidence": evidence,
        "investment_suggestion": to_jsonable(suggestion),
        "investment_suggestion_path": str(suggestion_path),
        "note_path": str(note.path),
    }


def load_latest_review(runs_root: Path) -> dict[str, Any]:
    return load_latest_review_payload(runs_root)


def extract_title(raw: str) -> str:
    match = re.search(r"(?m)^#\s+(.+?)\s*$", raw)
    return match.group(1).strip() if match else ""


def extract_captured_at(raw: str) -> str:
    match = re.search(r"(?mi)^>\s*Captured:\s*(.+?)\s*$", raw)
    return match.group(1).strip() if match else ""


def extract_screenshots(raw: str) -> list[str]:
    screenshots = []
    for match in re.finditer(r"\[[^\]]+\]\((screenshots/[^)]+)\)", raw):
        screenshots.append(match.group(1))
    return screenshots


def extract_body_text(raw: str) -> str:
    match = re.search(r"(?ms)^##\s+Text\s*\n(.+)$", raw)
    body = match.group(1) if match else raw
    body = re.sub(r"(?m)^>\s*Source:.*\n?", "", body)
    body = re.sub(r"(?m)^>\s*Captured:.*\n?", "", body)
    body = re.sub(r"(?m)^>\s*Note:.*\n?", "", body)
    body = re.sub(r"(?ms)^##\s+Source Screenshots\s*.*?(?=^##\s+|\Z)", "", body)
    body = re.sub(r"(?m)^#\s+.+\n?", "", body)
    return body.strip()
