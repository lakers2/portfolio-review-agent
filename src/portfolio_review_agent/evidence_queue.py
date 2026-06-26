from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import normalize_symbol, now_utc, to_jsonable
from portfolio_review_agent.themes import normalize_theme_tags


VALID_EVIDENCE_STATUS = {"new", "accepted", "rejected", "deferred", "needs_research"}


def build_evidence_item(analysis: dict[str, Any]) -> dict[str, Any]:
    scope = analysis.get("instrument_scope") or {}
    analysis_id = str(analysis.get("analysis_id", ""))
    return {
        "evidence_id": analysis_id,
        "analysis_id": analysis_id,
        "created_at": str(analysis.get("created_at", now_utc())),
        "updated_at": now_utc(),
        "symbol": normalize_symbol(str(scope.get("primary_symbol") or "")) if scope.get("primary_symbol") else "",
        "related_symbols": [normalize_symbol(str(symbol)) for symbol in scope.get("related_symbols", [])],
        "sector_tags": normalize_theme_tags([str(tag) for tag in scope.get("sector_tags", [])]),
        "summary": str((analysis.get("research_brief") or {}).get("summary", "") or analysis.get("summary", "")),
        "impact_direction": str(analysis.get("impact_direction", "neutral")),
        "confidence": str(analysis.get("confidence", "unknown")),
        "impact_classification": analysis.get("impact_classification", {}),
        "classification_tags": list((analysis.get("impact_classification") or {}).get("tags", [])),
        "source_type": str(analysis.get("source_type", "")),
        "source_ref": str(analysis.get("source_ref", "")),
        "status": "new",
        "decision_note": "",
    }


def write_evidence_item(item: dict[str, Any], root: str | Path = "runs/evidence_queue") -> Path:
    evidence_id = str(item.get("evidence_id") or item.get("analysis_id") or "")
    if not evidence_id:
        raise ValueError("evidence_id is required")
    path = Path(root) / f"{evidence_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(item), indent=2, sort_keys=True), encoding="utf-8")
    return path


def upsert_evidence_item(analysis: dict[str, Any], root: str | Path = "runs/evidence_queue") -> dict[str, Any]:
    item = build_evidence_item(analysis)
    existing = load_evidence_item(str(item["evidence_id"]), root)
    if existing:
        item["status"] = existing.get("status", "new")
        item["decision_note"] = existing.get("decision_note", "")
    write_evidence_item(item, root)
    return item


def load_evidence_item(evidence_id: str, root: str | Path = "runs/evidence_queue") -> dict[str, Any]:
    path = Path(root) / f"{evidence_id}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def list_evidence_items(root: str | Path = "runs/evidence_queue") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    items = []
    for item_path in path.glob("*.json"):
        try:
            items.append(json.loads(item_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    items.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return items


def update_evidence_status(
    evidence_id: str,
    status: str,
    note: str = "",
    root: str | Path = "runs/evidence_queue",
) -> dict[str, Any]:
    if status not in VALID_EVIDENCE_STATUS:
        raise ValueError(f"invalid evidence status: {status}")
    item = load_evidence_item(evidence_id, root)
    if not item:
        raise KeyError(f"evidence not found: {evidence_id}")
    item["status"] = status
    item["decision_note"] = note
    item["updated_at"] = now_utc()
    write_evidence_item(item, root)
    return item
