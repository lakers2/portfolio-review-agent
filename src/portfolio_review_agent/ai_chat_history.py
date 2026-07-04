from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import new_id, now_utc, to_jsonable


def load_ai_chat_history(
    root: str | Path = "runs/ai_chat",
    conversation_id: str = "default",
) -> dict[str, Any]:
    path = conversation_path(root, conversation_id)
    if not path.exists():
        return {"conversation_id": safe_conversation_id(conversation_id), "messages": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"conversation_id": safe_conversation_id(conversation_id), "messages": []}
    messages = payload.get("messages", [])
    if not isinstance(messages, list):
        messages = []
    return {"conversation_id": safe_conversation_id(conversation_id), "messages": messages}


def append_ai_chat_turn(
    question: str,
    response: dict[str, Any],
    root: str | Path = "runs/ai_chat",
    conversation_id: str = "default",
) -> dict[str, Any]:
    history = load_ai_chat_history(root, conversation_id)
    now = now_utc()
    history["messages"].append(
        {
            "message_id": new_id("msg"),
            "role": "user",
            "content": str(question),
            "created_at": now,
        }
    )
    history["messages"].append(
        {
            "message_id": new_id("msg"),
            "role": "assistant",
            "content": str(response.get("answer", "")),
            "created_at": now_utc(),
            "context": response.get("context", {}),
            "agent": response.get("agent", {}),
            "actions": response.get("actions", []),
        }
    )
    path = conversation_path(root, conversation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(history), indent=2, sort_keys=True), encoding="utf-8")
    return history


def recent_ai_chat_messages(
    root: str | Path = "runs/ai_chat",
    conversation_id: str = "default",
    limit: int = 8,
) -> list[dict[str, Any]]:
    return load_ai_chat_history(root, conversation_id).get("messages", [])[-limit:]


def conversation_path(root: str | Path, conversation_id: str) -> Path:
    return Path(root) / "conversations" / f"{safe_conversation_id(conversation_id)}.json"


def safe_conversation_id(conversation_id: str) -> str:
    text = str(conversation_id or "default").strip() or "default"
    safe = "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in text)
    return safe[:80] or "default"
