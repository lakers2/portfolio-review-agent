from __future__ import annotations

import json
from pathlib import Path

from portfolio_review_agent.models import ThesisRecord, normalize_symbol, now_utc, to_jsonable


def load_thesis_registry(path: str | Path = "data/thesis_registry.json") -> dict[str, ThesisRecord]:
    registry_path = Path(path)
    if not registry_path.exists():
        return {}
    payload = json.loads(registry_path.read_text(encoding="utf-8"))
    rows = payload.get("theses", payload if isinstance(payload, list) else [])
    registry = {}
    for row in rows:
        record = ThesisRecord(
            thesis_id=str(row.get("thesis_id") or f"thesis_{normalize_symbol(row.get('symbol', '')).replace('.', '_')}"),
            symbol=normalize_symbol(str(row.get("symbol", ""))),
            role=str(row.get("role", "unspecified")),
            status=str(row.get("status", "active")),
            time_horizon=str(row.get("time_horizon", "")),
            why_hold=str(row.get("why_hold", "")),
            business_story=str(row.get("business_story", "")),
            base_case=[str(item) for item in row.get("base_case", [])],
            bear_case=[str(item) for item in row.get("bear_case", [])],
            invalidation=[str(item) for item in row.get("invalidation", [])],
            review_frequency=str(row.get("review_frequency", "weekly")),
            last_reviewed_at=str(row.get("last_reviewed_at", "")),
            source_refs=[str(item) for item in row.get("source_refs", [])],
        )
        registry[record.symbol] = record
    return registry


def thesis_for_symbol(registry: dict[str, ThesisRecord], symbol: str) -> ThesisRecord | None:
    return registry.get(normalize_symbol(symbol))


def save_thesis_registry(registry: dict[str, ThesisRecord], path: str | Path = "data/thesis_registry.json") -> Path:
    registry_path = Path(path)
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"theses": [to_jsonable(record) for record in sorted(registry.values(), key=lambda item: item.symbol)]}
    registry_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return registry_path


def upsert_thesis(
    symbol: str,
    why_hold: str,
    path: str | Path = "data/thesis_registry.json",
    role: str = "unspecified",
    time_horizon: str = "",
    business_story: str = "",
    status: str = "active",
    base_case: list[str] | None = None,
    bear_case: list[str] | None = None,
    invalidation: list[str] | None = None,
    review_frequency: str = "",
    source_refs: list[str] | None = None,
) -> ThesisRecord:
    registry = load_thesis_registry(path)
    normalized = normalize_symbol(symbol)
    existing = registry.get(normalized)
    record = ThesisRecord(
        thesis_id=existing.thesis_id if existing else f"thesis_{normalized.replace('.', '_')}",
        symbol=normalized,
        role=role if role != "unspecified" or not existing else existing.role,
        status=status if status != "active" or not existing else existing.status,
        time_horizon=time_horizon or (existing.time_horizon if existing else ""),
        why_hold=why_hold or (existing.why_hold if existing else ""),
        business_story=business_story or (existing.business_story if existing else ""),
        base_case=merge_list(existing.base_case if existing else [], base_case),
        bear_case=merge_list(existing.bear_case if existing else [], bear_case),
        invalidation=merge_list(existing.invalidation if existing else [], invalidation),
        review_frequency=review_frequency or (existing.review_frequency if existing else "weekly"),
        last_reviewed_at=existing.last_reviewed_at if existing else "",
        source_refs=merge_list(existing.source_refs if existing else [], source_refs),
    )
    registry[normalized] = record
    save_thesis_registry(registry, path)
    return record


def merge_list(existing: list[str], incoming: list[str] | None) -> list[str]:
    if incoming is None:
        return list(existing)
    merged = list(existing)
    for item in incoming:
        text = str(item).strip()
        if text and text not in merged:
            merged.append(text)
    return merged


def mark_thesis_reviewed(symbol: str, path: str | Path = "data/thesis_registry.json") -> ThesisRecord:
    registry = load_thesis_registry(path)
    normalized = normalize_symbol(symbol)
    existing = registry.get(normalized)
    if not existing:
        raise KeyError(f"thesis not found: {normalized}")
    record = ThesisRecord(
        thesis_id=existing.thesis_id,
        symbol=existing.symbol,
        role=existing.role,
        status=existing.status,
        time_horizon=existing.time_horizon,
        why_hold=existing.why_hold,
        business_story=existing.business_story,
        base_case=existing.base_case,
        bear_case=existing.bear_case,
        invalidation=existing.invalidation,
        review_frequency=existing.review_frequency,
        last_reviewed_at=now_utc(),
        source_refs=existing.source_refs,
    )
    registry[normalized] = record
    save_thesis_registry(registry, path)
    return record
