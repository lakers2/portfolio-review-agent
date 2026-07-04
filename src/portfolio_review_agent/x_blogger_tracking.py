from __future__ import annotations

import json
import plistlib
from pathlib import Path
from typing import Any

from portfolio_review_agent.x_blogger_monitor import DEFAULT_BLOGGER, normalize_blogger_handle


def build_x_blogger_tracking(runs_root: str | Path = "runs") -> dict[str, Any]:
    root = Path(runs_root)
    configured = configured_bloggers(root)
    latest = read_json(root / "x_blogger_monitor" / "latest.json")
    latest_bloggers = latest.get("bloggers") if isinstance(latest.get("bloggers"), list) else []
    latest_by_handle = {
        normalize_blogger_handle(str(item.get("handle") or item.get("blogger") or "")): item
        for item in latest_bloggers
        if isinstance(item, dict)
    }

    handles = unique_handles(configured + [str(item.get("handle") or item.get("blogger") or "") for item in latest_bloggers if isinstance(item, dict)])
    if not handles:
        handles = unique_handles([DEFAULT_BLOGGER])

    schedule = configured_schedule(root)
    return {
        "bloggers": [blogger_status(handle, latest_by_handle.get(handle, {})) for handle in handles],
        "count": len(handles),
        "last_run_id": latest.get("run_id", ""),
        "last_run_at": latest.get("created_at", ""),
        "last_run_status": latest.get("status", "not_run"),
        "schedule": schedule,
        "live_trading": "forbidden",
    }


def blogger_status(handle: str, latest: dict[str, Any]) -> dict[str, Any]:
    return {
        "handle": handle,
        "url": f"https://x.com/{handle}",
        "status": latest.get("status", "configured"),
        "fetched_posts": latest.get("fetched_posts", 0),
        "new_posts": latest.get("new_posts", 0),
        "duplicate_posts": latest.get("duplicate_posts", 0),
        "last_error": latest.get("error", ""),
        "latest_digest_source_path": latest.get("digest_source_path", ""),
        "latest_investment_suggestion_path": latest.get("investment_suggestion_path", ""),
        "latest_research_task_path": latest.get("research_task_path", ""),
    }


def configured_bloggers(runs_root: Path) -> list[str]:
    plist = read_plist(runs_root / "launchd" / "com.portfolio-review-agent.x-blogger-monitor.plist")
    args = plist.get("ProgramArguments") if isinstance(plist.get("ProgramArguments"), list) else []
    bloggers: list[str] = []
    for index, arg in enumerate(args):
        if str(arg) == "--blogger" and index + 1 < len(args):
            bloggers.append(str(args[index + 1]))
    return bloggers


def configured_schedule(runs_root: Path) -> dict[str, Any]:
    plist = read_plist(runs_root / "launchd" / "com.portfolio-review-agent.x-blogger-monitor.plist")
    interval = plist.get("StartCalendarInterval")
    if not isinstance(interval, dict):
        return {}
    return {
        "hour": interval.get("Hour"),
        "minute": interval.get("Minute"),
    }


def unique_handles(values: list[str]) -> list[str]:
    handles: list[str] = []
    seen: set[str] = set()
    for value in values:
        handle = normalize_blogger_handle(value)
        if handle and handle not in seen:
            handles.append(handle)
            seen.add(handle)
    return handles


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def read_plist(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("rb") as handle:
            payload = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}
