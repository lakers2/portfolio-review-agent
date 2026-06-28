from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, now_utc, to_jsonable


ACTIVE_STATUSES = {"active", "needs_review"}
VALID_CATEGORIES = {"trading_style", "risk_preference", "focus_area", "guardrail", "lesson"}
CONFIDENCE_SCORE = {"low": 0.35, "medium": 0.65, "high": 0.9}


def build_memory_entry(
    category: str,
    text: str,
    source_type: str,
    source_ref: str = "",
    evidence: str = "",
    confidence: str = "medium",
    strength: float = 1.0,
    status: str = "active",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    if category not in VALID_CATEGORIES:
        raise ValueError(f"invalid memory category: {category}")
    if not text.strip():
        raise ValueError("memory text is required")
    return {
        "memory_id": new_id("umem"),
        "created_at": now_utc(),
        "updated_at": now_utc(),
        "category": category,
        "text": text.strip(),
        "source_type": source_type,
        "source_ref": source_ref,
        "evidence": evidence.strip(),
        "confidence": confidence if confidence in CONFIDENCE_SCORE else "medium",
        "strength": max(0.1, float(strength)),
        "status": status,
        "tags": [str(item) for item in tags or [] if str(item)],
        "observations": 1,
        "supersedes": [],
        "last_reinforced_at": now_utc(),
        "decay_reason": "",
    }


def load_user_memory(root: str | Path = "runs/user_memory") -> dict[str, Any]:
    latest_path = Path(root) / "latest.json"
    if not latest_path.exists():
        return empty_user_memory()
    try:
        payload = json.loads(latest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_user_memory()
    payload.setdefault("memory_entries", [])
    payload.setdefault("profile", {})
    payload.setdefault("maintenance", {})
    return payload


def write_user_memory(memory: dict[str, Any], root: str | Path = "runs/user_memory") -> dict[str, Path]:
    root_path = Path(root)
    versions_dir = root_path / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    memory = to_jsonable(memory)
    memory["updated_at"] = now_utc()
    version = int(memory.get("version", 0)) + 1
    memory["version"] = version
    payload = json.dumps(memory, indent=2, sort_keys=True)
    version_path = versions_dir / f"{version:04d}_{memory.get('memory_set_id', 'user_memory')}.json"
    latest_path = root_path / "latest.json"
    version_path.write_text(payload, encoding="utf-8")
    latest_path.write_text(payload, encoding="utf-8")
    return {"version": version_path, "latest": latest_path}


def upsert_memory_entries(
    entries: list[dict[str, Any]],
    root: str | Path = "runs/user_memory",
    max_entries_per_category: int = 12,
) -> dict[str, Any]:
    memory = load_user_memory(root)
    existing = list(memory.get("memory_entries") or [])
    added = 0
    reinforced = 0
    for entry in entries:
        match = find_similar_entry(existing, str(entry.get("category", "")), str(entry.get("text", "")))
        if match:
            reinforced += 1
            match["observations"] = int(match.get("observations", 1)) + 1
            match["strength"] = round(float(match.get("strength", 1.0)) + float(entry.get("strength", 1.0)) * 0.35, 3)
            match["confidence"] = stronger_confidence(str(match.get("confidence", "medium")), str(entry.get("confidence", "medium")))
            match["updated_at"] = now_utc()
            match["last_reinforced_at"] = now_utc()
            append_unique(match.setdefault("tags", []), *(entry.get("tags") or []))
            if entry.get("evidence"):
                match["evidence"] = str(entry["evidence"])
            if entry.get("source_ref"):
                refs = set(str(ref) for ref in match.get("source_refs", []) if str(ref))
                refs.add(str(entry["source_ref"]))
                match["source_refs"] = sorted(refs)
        else:
            added += 1
            existing.append(entry)
    maintenance = apply_memory_decay(existing, max_entries_per_category=max_entries_per_category)
    memory["memory_entries"] = existing
    memory["profile"] = build_user_profile(existing)
    memory["maintenance"] = {
        **maintenance,
        "added": added,
        "reinforced": reinforced,
        "policy": {
            "active_categories": sorted(VALID_CATEGORIES),
            "max_entries_per_category": max_entries_per_category,
            "soft_delete": "archived memories are retained but excluded from profile retrieval",
        },
        "best_practice_basis": [
            "Treat memory as a data system, not a raw chat-history store.",
            "Separate user preferences from market facts and task state.",
            "Keep source references, confidence, lifecycle status, and decay reasons.",
            "Prefer local maintenance over full rebuilds when only a subset changed.",
        ],
    }
    write_user_memory(memory, root)
    return memory


def refresh_user_memory_from_system(runs_root: str | Path = "runs") -> dict[str, Any]:
    root = Path(runs_root)
    entries: list[dict[str, Any]] = []
    review = load_latest_review(root)
    entries.extend(entries_from_review(review))
    entries.extend(entries_from_trade_journal(root / "trade_journal"))
    return upsert_memory_entries(entries, root / "user_memory")


def build_user_profile(entries: list[dict[str, Any]]) -> dict[str, Any]:
    active = [entry for entry in entries if entry.get("status") in ACTIVE_STATUSES]
    by_category = {category: [] for category in sorted(VALID_CATEGORIES)}
    for entry in sorted(active, key=memory_rank, reverse=True):
        by_category.setdefault(str(entry.get("category", "")), []).append(entry)
    return {
        "summary": profile_summary(by_category),
        "trading_style": [entry["text"] for entry in by_category.get("trading_style", [])[:5]],
        "risk_preferences": [entry["text"] for entry in by_category.get("risk_preference", [])[:5]],
        "focus_areas": [entry["text"] for entry in by_category.get("focus_area", [])[:8]],
        "guardrails": [entry["text"] for entry in by_category.get("guardrail", [])[:6]],
        "lessons": [entry["text"] for entry in by_category.get("lesson", [])[:6]],
        "profile_confidence": profile_confidence(active),
        "retrieval_policy": "Use these memories as preferences and guardrails; do not treat them as market facts.",
    }


def entries_from_review(review: dict[str, Any]) -> list[dict[str, Any]]:
    if not review:
        return []
    review_id = str(review.get("review_id", ""))
    entries: list[dict[str, Any]] = []
    exposure = review.get("exposure_summary") or {}
    theme_weights = exposure.get("theme_weights") or {}
    asset_weights = exposure.get("asset_class_weights") or {}
    cash_weight = exposure.get("cash_weight")
    option_weight = asset_weights.get("OPTION")
    if isinstance(cash_weight, (int, float)) and cash_weight >= 0.15:
        entries.append(
            build_memory_entry(
                "risk_preference",
                "User tends to keep meaningful cash liquidity before adding risk.",
                "portfolio_review",
                review_id,
                f"Cash weight was {cash_weight:.1%}.",
                confidence="medium",
                tags=["cash", "liquidity"],
            )
        )
    if isinstance(option_weight, (int, float)) and option_weight > 0:
        entries.append(
            build_memory_entry(
                "trading_style",
                "User uses options as part of the portfolio and needs expiry/premium risk checks.",
                "portfolio_review",
                review_id,
                f"Option exposure weight was {option_weight:.1%}.",
                confidence="medium",
                tags=["options"],
            )
        )
    for theme, weight in sorted(theme_weights.items(), key=lambda item: float(item[1]), reverse=True)[:4]:
        if float(weight) >= 0.08:
            entries.append(
                build_memory_entry(
                    "focus_area",
                    f"User pays attention to {theme} exposure.",
                    "portfolio_review",
                    review_id,
                    f"Theme weight was {float(weight):.1%}.",
                    confidence="medium",
                    tags=[str(theme)],
                )
            )
    for check in review.get("risk_checks") or []:
        if check.get("status") in {"WARN", "FAIL"}:
            target = check.get("affected_symbol") or check.get("affected_theme") or check.get("name")
            entries.append(
                build_memory_entry(
                    "guardrail",
                    f"Before increasing {target}, review {check.get('name')} risk.",
                    "portfolio_review",
                    review_id,
                    str(check.get("reason", "")),
                    confidence="medium",
                    tags=["risk_check", str(check.get("severity", ""))],
                )
            )
    return entries


def entries_from_trade_journal(root: str | Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for journal in list_json_files(root):
        journal_id = str(journal.get("journal_id", ""))
        text = " ".join(
            str(journal.get(key, ""))
            for key in ["user_rationale", "expected_outcome", "risk", "invalidation", "post_trade_review"]
        )
        lower = text.lower()
        if not text.strip():
            continue
        if any(token in lower for token in ["long term", "long-term", "长期", "中长期", "耐心"]):
            entries.append(
                build_memory_entry(
                    "trading_style",
                    "User prefers decisions anchored in medium- to long-term thesis quality.",
                    "trade_journal",
                    journal_id,
                    clip(text),
                    confidence="high",
                    tags=["time_horizon"],
                )
            )
        if any(token in lower for token in ["not day", "no day", "不做日内", "非日内"]):
            entries.append(
                build_memory_entry(
                    "guardrail",
                    "Do not frame recommendations as day-trading instructions.",
                    "trade_journal",
                    journal_id,
                    clip(text),
                    confidence="high",
                    tags=["time_horizon", "safety"],
                )
            )
        if any(token in lower for token in ["earnings", "财报", "event", "事件"]):
            entries.append(
                build_memory_entry(
                    "focus_area",
                    "User wants event-driven analysis to connect news, holdings, and position sizing.",
                    "trade_journal",
                    journal_id,
                    clip(text),
                    confidence="medium",
                    tags=["events"],
                )
            )
        if journal.get("post_trade_review"):
            entries.append(
                build_memory_entry(
                    "lesson",
                    f"Post-trade lesson for {journal.get('symbol') or 'portfolio'}: {clip(str(journal.get('post_trade_review')), 220)}",
                    "trade_journal",
                    journal_id,
                    clip(text),
                    confidence="medium",
                    tags=["post_trade_review"],
                )
            )
    return entries


def apply_memory_decay(entries: list[dict[str, Any]], max_entries_per_category: int = 12) -> dict[str, Any]:
    archived = 0
    needs_review = 0
    now = datetime.now(UTC)
    for entry in entries:
        if entry.get("status") == "archived":
            continue
        score = memory_rank(entry, now=now)
        age = age_days(str(entry.get("last_reinforced_at") or entry.get("updated_at") or entry.get("created_at")))
        if score < 0.32 and age > 45:
            entry["status"] = "archived"
            entry["decay_reason"] = "low score and not reinforced for more than 45 days"
            archived += 1
        elif score < 0.45 and age > 21:
            entry["status"] = "needs_review"
            entry["decay_reason"] = "weak or aging memory; confirm before relying on it"
            needs_review += 1
    for category in VALID_CATEGORIES:
        active = [entry for entry in entries if entry.get("category") == category and entry.get("status") in ACTIVE_STATUSES]
        active.sort(key=memory_rank, reverse=True)
        for entry in active[max_entries_per_category:]:
            entry["status"] = "needs_review"
            entry["decay_reason"] = f"category budget exceeded: keep top {max_entries_per_category} active memories"
            needs_review += 1
    return {"archived": archived, "needs_review": needs_review, "evaluated": len(entries)}


def memory_rank(entry: dict[str, Any], now: datetime | None = None) -> float:
    now = now or datetime.now(UTC)
    confidence = CONFIDENCE_SCORE.get(str(entry.get("confidence", "medium")), 0.65)
    strength = float(entry.get("strength", 1.0))
    observations = min(int(entry.get("observations", 1)), 8) * 0.08
    last = parse_time(str(entry.get("last_reinforced_at") or entry.get("updated_at") or entry.get("created_at")))
    age_penalty = min(max((now - last).days, 0) / 180, 0.8) if last else 0.5
    status_penalty = 0.25 if entry.get("status") == "needs_review" else 0
    return round(confidence * 0.52 + min(strength, 3.0) * 0.14 + observations - age_penalty - status_penalty, 4)


def find_similar_entry(entries: list[dict[str, Any]], category: str, text: str) -> dict[str, Any] | None:
    key = normalize_text(text)
    for entry in entries:
        if entry.get("category") == category and normalize_text(str(entry.get("text", ""))) == key:
            return entry
    return None


def empty_user_memory() -> dict[str, Any]:
    return {
        "memory_set_id": "user_memory",
        "version": 0,
        "updated_at": "",
        "memory_entries": [],
        "profile": build_user_profile([]),
        "maintenance": {},
    }


def load_latest_review(root: Path) -> dict[str, Any]:
    latest_path = root / "portfolio_reviews" / "latest.json"
    if latest_path.exists():
        try:
            return json.loads(latest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
    review_paths = sorted((root / "portfolio_reviews").glob("*/review.json"), reverse=True)
    for path in review_paths:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
    return {}


def list_json_files(root: str | Path) -> list[dict[str, Any]]:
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


def profile_summary(by_category: dict[str, list[dict[str, Any]]]) -> str:
    style = first_text(by_category.get("trading_style", []))
    risk = first_text(by_category.get("risk_preference", []))
    focus = ", ".join(entry["text"] for entry in by_category.get("focus_area", [])[:3])
    parts = [part for part in [style, risk, f"Focus: {focus}" if focus else ""] if part]
    return " ".join(parts) if parts else "No stable user memory yet."


def profile_confidence(entries: list[dict[str, Any]]) -> str:
    if len(entries) >= 8:
        return "high"
    if len(entries) >= 3:
        return "medium"
    return "low"


def stronger_confidence(left: str, right: str) -> str:
    order = {"low": 0, "medium": 1, "high": 2}
    return left if order.get(left, 1) >= order.get(right, 1) else right


def append_unique(values: list[str], *items: Any) -> None:
    for item in items:
        text = str(item)
        if text and text not in values:
            values.append(text)


def first_text(entries: list[dict[str, Any]]) -> str:
    return str(entries[0].get("text", "")) if entries else ""


def clip(text: str, limit: int = 360) -> str:
    clean = " ".join(str(text).split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "..."


def normalize_text(text: str) -> str:
    return " ".join(str(text).lower().split())


def parse_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def age_days(value: str) -> int:
    parsed = parse_time(value)
    if not parsed:
        return 999
    return max((datetime.now(UTC) - parsed).days, 0)
